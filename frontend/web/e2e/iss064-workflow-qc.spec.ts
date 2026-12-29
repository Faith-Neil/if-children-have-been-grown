// 为什么有这个文件：在真实浏览器里端到端核验 ISSUE-064 技术分册工作流收口（QA-ISS064-T08）：
// 页签顺序、招标文件页「下一步」、编辑台「下一步」、覆盖视图三栏红线台（聚合展示与跳章节处理）、
// 写作助手「替换当前节正文」预览写入与撤销、覆盖视图「前往检查与导出」按钮。
// 它解决什么问题：主链路曾经静默跳页、编辑台直达导出、红线风险无闭环；这些行为只能在真实后端 + 真实浏览器里证明。
// 实现策略：在本机起一个 OpenAI 兼容假模型服务（按提示词类型返回固定但合法的抽取 / 骨架 / 挂载 / 正文 / 改写结果），
// 通过模型配置接口绑定到用例自建的技术分册项目，解析确认 → 目录确认 → 生成 → 红线台聚合全部走真实后端管线，
// 浏览器端不做任何接口 Mock（仅监听请求体以核对批量重生成载荷）。

import { createServer, type Server } from 'node:http';
import type { AddressInfo } from 'node:net';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { expect, test, type APIRequestContext, type Page } from '@playwright/test';
import { paper, replacePaper } from './paper.ts';

test.describe.configure({ mode: 'serial' });
test.setTimeout(300_000);

// ---------------------------------------------------------------- 假模型服务
// 生成正文保留可辨识套话与占位符；故障响应节故意使用无依据的 60 分钟，
// 先验证生成准入拦截，再用人工编辑链路独立构造真实的跨章冲突。
function generationBody(user: string): string {
  // 生成提示会在“全卷写作章节规划”中列出兄弟章节标题；只能按首行当前章节标题分流，不能全文 includes。
  const firstLine = (user.split(String.fromCharCode(10))[0] || '').trim();
  const responseTime = firstLine.includes('故障响应') ? '60分钟' : '30分钟';
  return [
    '本项目为星河科技数据库维保服务，团队按招标要求提供巡检服务。',
    '完全满足招标全部要求，全力配合业主各项工作安排。',
    '| 巡检项 | 深度 | 频次 | 输出物 |',
    '| --- | --- | --- | --- |',
    '| 数据库状态检查 | 实例级 | 每月1次 | 巡检报告 |',
    `服务团队按月度执行巡检并提交报告，重大故障响应不超过${responseTime}。`,
    '本项目安排[待人工补充：项目经理姓名]负责。',
  ].join(String.fromCharCode(10));
}
// 改写候选与生成正文必须不同，预览对比才有意义；保留可辨识标记便于断言写入与撤销。
const REWRITE_MARKER = '改写后约定每季度至少完成一次深度巡检';
const REWRITE_BODY = [
  `本项目为星河科技数据库维保服务，${REWRITE_MARKER}，巡检报告由服务经理复核后交付。`,
  '团队按月度执行巡检并提交报告，重大故障响应不超过30分钟，驻场人员不少于2名。',
].join('\n');

const EXTRACT_PAYLOAD = {
  who: '星河科技', what: '数据库维保服务', period: '12个月',
  warranty: '', sla: '30分钟', on_site: '2名驻场', team: '',
  models: [], format_order: [],
  requirements: [
    { text: '提供数据库日常巡检每月提交巡检报告', quote: '提供数据库日常巡检，每月提交巡检报告', star: true, page: 1 },
    { text: '重大故障响应不超过30分钟', quote: '重大故障响应不超过30分钟', star: false, page: 1 },
    { text: '提供7×24小时驻场服务驻场人员不少于2名', quote: '提供7×24小时驻场服务，驻场人员不少于2名', star: false, page: 1 },
  ],
  scoring: [
    { item: '巡检服务方案', score: 10, criteria: '巡检方案完整性', points: ['巡检频次与深度安排合理'], quote: '', page: 1 },
  ],
  rejections: [
    { text: '未提供7×24小时驻场服务或驻场人员少于2名的，作废标处理', quote: '未提供7×24小时驻场服务或驻场人员少于2名的，作废标处理', category: '技术', page: 1 },
  ],
};

const SKELETON_PAYLOAD = {
  nodes: [
    { level: 1, title: '总体服务方案' },
    { level: 2, title: '巡检服务实施' },
    { level: 2, title: '故障响应保障' },
    { level: 2, title: '驻场服务安排' },
  ],
};

/** 挂载阶段提示词里叶子节点行形如「1.1 巡检服务实施（叶子）」，要求把 T/S 编号全部挂到叶子。 */
function mountPayload(user: string): { mounts: { node: string; refs: string[] }[] } {
  const leaves: string[] = [];
  for (const line of user.split('\n')) {
    const match = line.match(/^\s*(\d+(?:\.\d+)*)\s+\S.*（叶子）\s*$/);
    if (match) leaves.push(match[1]);
  }
  const refs = [...new Set(user.match(/(?<![\w-])[TS]-\d+(?:-\d+)?(?![\w-])/g) ?? [])];
  const buckets = new Map<string, string[]>();
  refs.forEach((ref, index) => {
    if (!leaves.length) return;
    const node = leaves[index % leaves.length];
    buckets.set(node, [...(buckets.get(node) ?? []), ref]);
  });
  return { mounts: [...buckets].map(([node, refs]) => ({ node, refs })) };
}

/** 注意分类顺序：挂载提示词内嵌「目录骨架」字样，必须先判挂载。 */
function classifyModelCall(system: string, user: string): string {
  if (system.includes('你在读一份招标文件')) return 'extract';
  if (system.includes('挂载响应要点')) return 'mount';
  if (system.includes('目录骨架')) return 'skeleton';
  if (system.includes('知识库检索规划器')) return 'query';
  if (system.includes('按服务方案写本节') || system.includes('按本节要点写正文')) return user.includes('【修改要求】') ? 'rewrite' : 'section';
  if (system.includes('技术偏离表')) return 'deviation';
  return 'unknown';
}

let server: Server;
let modelBaseUrl = '';
const modelCalls: string[] = [];

test.beforeAll(async () => {
  server = createServer((req, res) => {
    let raw = '';
    req.on('data', chunk => { raw += chunk; });
    req.on('end', () => {
      const body = JSON.parse(raw || '{}') as { messages?: { role: string; content: string }[] };
      const system = body.messages?.find(m => m.role === 'system')?.content ?? '';
      const user = body.messages?.find(m => m.role === 'user')?.content ?? '';
      const kind = classifyModelCall(system, user);
      modelCalls.push(kind);
      let content = '（替身未识别的调用）';
      if (kind === 'extract') content = JSON.stringify(EXTRACT_PAYLOAD);
      else if (kind === 'skeleton') content = JSON.stringify(SKELETON_PAYLOAD);
      else if (kind === 'mount') content = JSON.stringify(mountPayload(user));
      else if (kind === 'section') content = generationBody(user);
      else if (kind === 'rewrite') content = REWRITE_BODY;
      else if (kind === 'query') content = JSON.stringify({ section_type: 'operation_maintenance', tender_query: '数据库巡检', history_queries: [], product_queries: [], manual_queries: [], fault_case_queries: [] });
      else if (kind === 'deviation') content = JSON.stringify({ rows: [] });
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ choices: [{ message: { role: 'assistant', content } }] }));
    });
  });
  await new Promise<void>(resolve => server.listen(0, '127.0.0.1', resolve));
  modelBaseUrl = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
});

test.afterAll(async () => { await new Promise(resolve => server.close(resolve)); });

// ---------------------------------------------------------------- API 播种与登录
async function apiAuth(request: APIRequestContext, username: string): Promise<Record<string, string>> {
  const login = await request.post('/api/v1/auth/login', { data: { username, password: 'X_2026' } });
  expect(login.ok(), await login.text()).toBeTruthy();
  return { Authorization: `Bearer ${(await login.json()).access_token}` };
}

async function uiLogin(page: Page) {
  await expect(page.getByTestId('login-username-input')).toBeVisible({ timeout: 15_000 });
  await page.getByTestId('login-username-input').fill('alpha-manager');
  await page.getByTestId('login-password-input').fill('X_2026');
  await page.getByTestId('login-submit-button').click();
  await expect(page.getByRole('button', { name: '退出' })).toBeVisible({ timeout: 15_000 });
}

/** 播种一个技术分册项目：绑定假模型、上传 PDF 招标文件，但先不解析（留给用例走真实界面解析）。 */
async function seedTechnicalProject(request: APIRequestContext, name: string): Promise<{ projectId: string; auth: Record<string, string> }> {
  const auth = await apiAuth(request, 'alpha-manager');
  const admin = await apiAuth(request, 'platform-admin');
  const created = await request.post('/api/v1/projects', { headers: auth, data: { name, volume_mode: 'technical_only' } });
  expect(created.ok(), await created.text()).toBeTruthy();
  const projectId = (await created.json()).id as string;
  const config = await request.post('/api/v1/model-configs', { headers: admin, data: {
    id: `e2e-iss064-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    name: '用例假模型', provider: 'openai-compatible', base_url: modelBaseUrl, model: 'fake-iss064',
    is_local: true, allow_sensitive: true, stream_enabled: false, timeout_seconds: 15 } });
  expect(config.ok(), await config.text()).toBeTruthy();
  const bound = await request.post(`/api/v1/projects/${projectId}/model-config`, { headers: auth, data: { model_config_id: (await config.json()).id } });
  expect(bound.ok(), await bound.text()).toBeTruthy();
  // RC5: this legacy topic smoke must use a truthful unnumbered source
  // matching the fake extraction quotes. Explicit numbered service lists
  // deliberately select the new source-anchored mirror instead of skeleton.
  // The original locator PDF remains unchanged; source-mirror behavior has
  // independent ISS084 RC5 backend/API coverage.
  const fixture = readFileSync(join(dirname(fileURLToPath(import.meta.url)), 'fixtures', 'iss064-topic-tender.pdf'));
  const workspace = await (await request.get(`/api/v1/projects/${projectId}/workspace`, { headers: auth })).json();
  const uploaded = await request.post(`/api/v1/projects/${projectId}/files/raw?filename=tender.pdf&file_role=tender`, {
    headers: { ...auth, 'If-Match': String(workspace.revision), 'Idempotency-Key': crypto.randomUUID(), 'Content-Type': 'application/octet-stream' },
    data: fixture,
  });
  expect(uploaded.ok(), await uploaded.text()).toBeTruthy();
  return { projectId, auth };
}

async function workspaceOf(request: APIRequestContext, projectId: string, auth: Record<string, string>) {
  return (await request.get(`/api/v1/projects/${projectId}/workspace`, { headers: auth })).json();
}

/** 按正式顺序补齐矩阵人工确认，再显式调用 parse/confirm。
 * 技术分册解析在低降质时会自动置 parse_confirmed；E2E 不能依赖这个捷径，
 * 逐条确认条款/事实后重新确认解析，覆盖状态机守卫要求的真实顺序。
 */
async function confirmParseFormally(request: APIRequestContext, projectId: string, auth: Record<string, string>) {
  // A committed draft outline is not the terminal parse job. The final job
  // transaction can advance the project revision even after a draft exists.
  // Wait for a successful job, then use a fresh authorized snapshot; keep
  // every If-Match assertion rather than retrying VERSION_CONFLICT blindly.
  await expect.poll(async () => {
    const current = await workspaceOf(request, projectId, auth);
    const parses = (current.jobs ?? []).filter((job: { type: string; status: string }) => job.type === 'parse');
    return parses.length > 0 && parses.some((job: { status: string }) => job.status === 'completed')
      && !parses.some((job: { status: string }) => ['queued', 'running'].includes(job.status));
  }, { timeout: 30_000, message: '必须等真实解析任务完成后才确认矩阵' }).toBe(true);
  let workspace = await workspaceOf(request, projectId, auth);
  for (const row of workspace.requirements ?? []) {
    if (row.status !== 'pending') continue;
    // As a real reviewer would, explicitly reject factual title/name labels
    // if legacy extraction lists them as independent response obligations.
    // They are retained as project facts; don't invent a compliant response.
    const metadataOnly = /^(?:合成)?招标文件[：:]|^项目名称[：:]/.test(String(row.text || ''))
      && !row.star && !row.is_rejection_criterion && !row.score_item;
    const confirmed = await request.patch(`/api/v1/projects/${projectId}/requirements/${row.id}`, {
      headers: { ...auth, 'If-Match': String(workspace.revision), 'Idempotency-Key': crypto.randomUUID() },
      data: metadataOnly ? { status: 'rejected', reason: '合成项目名称/文件标题属于事实字段，并非独立履约响应义务。' }
        : { status: 'confirmed' },
    });
    expect(confirmed.ok(), await confirmed.text()).toBeTruthy();
    workspace = await workspaceOf(request, projectId, auth);
  }
  for (const fact of workspace.facts ?? []) {
    if (!['pending', 'needs_review'].includes(fact.status)) continue;
    const confirmed = await request.patch(`/api/v1/projects/${projectId}/facts/${fact.id}`, {
      headers: { ...auth, 'If-Match': String(workspace.revision), 'Idempotency-Key': crypto.randomUUID() },
      data: { status: 'confirmed' },
    });
    expect(confirmed.ok(), await confirmed.text()).toBeTruthy();
    workspace = await workspaceOf(request, projectId, auth);
  }
  // 星号/废标兜底扫描是正式确认前的独立闸门。合成原文里的命中已由抽取条款覆盖，
  // 但扫描行与抽取 quote 不完全同字时仍须逐条写明理由排除，不能绕开该人工审计步骤。
  const omissionsResponse = await request.get(`/api/v1/projects/${projectId}/parse/omissions`, { headers: auth });
  expect(omissionsResponse.ok(), await omissionsResponse.text()).toBeTruthy();
  const omissions = await omissionsResponse.json();
  for (const hit of omissions.hits ?? []) {
    if (hit.state !== 'suspected') continue;
    workspace = await workspaceOf(request, projectId, auth);
    const excluded = await request.post(`/api/v1/projects/${projectId}/parse/omissions/${hit.id}/exclude`, {
      headers: { ...auth, 'If-Match': String(workspace.revision), 'Idempotency-Key': crypto.randomUUID() },
      data: { reason: '合成用例对应星号/废标条款已抽取并逐条确认，此行是同一要求的兜底扫描重复命中。' },
    });
    expect(excluded.ok(), await excluded.text()).toBeTruthy();
  }
  workspace = await workspaceOf(request, projectId, auth);
  const parsed = await request.post(`/api/v1/projects/${projectId}/parse/confirm`, {
    headers: { ...auth, 'If-Match': String(workspace.revision), 'Idempotency-Key': crypto.randomUUID() },
    data: {},
  });
  expect(parsed.ok(), await parsed.text()).toBeTruthy();
}

// 共享项目：全部用例按真实生命周期顺序推进同一个项目（串行）。
let sharedProjectId = '';
let sharedAuth: Record<string, string> = {};

test.beforeAll(async ({ request }) => {
  const seeded = await seedTechnicalProject(request, `e2e-iss064-工作流-${Date.now()}`);
  sharedProjectId = seeded.projectId;
  sharedAuth = seeded.auth;
});

// ---------------------------------------------------------------- 1. 页签顺序
test('页签顺序固定为 概览→招标文件→编辑台→覆盖视图→检查与导出→项目设置', async ({ page }) => {
  await page.goto(`/projects/${sharedProjectId}/overview`);
  await uiLogin(page);
  const tabs = page.getByTestId('project-header-tabs');
  await expect(tabs).toBeVisible();
  await expect(tabs.locator('.ant-tabs-tab')).toHaveText(['概览', '招标文件', '编辑台', '覆盖视图', '检查与导出', '项目设置']);
});

// ---------------------------------------------------------------- 2. 招标文件页：解析后不静默跳页，「下一步」显式推进
test('招标文件解析成功并拟出目录草稿后出现下一步按钮，解析过程不自动跳页', async ({ page, request }) => {
  await page.goto(`/projects/${sharedProjectId}/tender`);
  await uiLogin(page);
  if (!(await page.getByTestId('technical-outline-ready').isVisible().catch(() => false))) {
    await expect(page.getByTestId('parse-start-button')).toBeEnabled({ timeout: 30_000 });
    await page.getByTestId('parse-start-button').click();
  }
  // 真实管线：抽取 → 骨架 → 挂载全部经过假模型，等待目录草稿就绪
  await expect(page.getByTestId('technical-outline-ready')).toBeVisible({ timeout: 120_000 });
  // 解析完成后不静默跳页：仍停留在招标文件页；状态机要求先显式确认解析结果
  expect(page.url()).toContain('/tender');
  // 夹具按正式顺序先完成矩阵确认并调用 parse/confirm；页面按钮只是该事实的反映。
  await confirmParseFormally(request, sharedProjectId, sharedAuth);
  await page.reload();
  await expect(page.getByTestId('tender-next-editor')).toBeEnabled({ timeout: 30_000 });
  await expect(page.getByTestId('tender-next-editor')).toHaveText('下一步：进入编辑台撰写');
  await page.getByTestId('tender-next-editor').click();
  await expect(page).toHaveURL(new RegExp(`/projects/${sharedProjectId}/editor`));
});

// ---------------------------------------------------------------- 3. 编辑台：确认目录后出现「下一步：进入覆盖视图质检」，无直达导出按钮
test('编辑台确认目录后显示下一步进入覆盖视图质检，编辑台不再有直达导出按钮', async ({ page }) => {
  // Observe the brief initial render as well as the settled UI. The first
  // authorized chapter read and automatic lease acquisition form one readiness
  // boundary: a click must not be offered and then swallowed by the lock action.
  await page.addInitScript(() => {
    const state = { lockStarted: false, premature: false };
    (window as any).__directoryReadiness = state;
    const fetchImpl = window.fetch;
    window.fetch = function(input, init) {
      const url = new URL(typeof input === 'string' ? input : input instanceof URL ? input.href : input.url, location.href);
      if (/^\/api\/chapters\/[^/]+\/lock$/.test(url.pathname) && (init?.method ?? 'GET') === 'POST') state.lockStarted = true;
      return fetchImpl.call(this, input, init);
    };
    const inspect = () => {
      const toolbar = document.querySelector('[data-testid="technical-main-path"]');
      const button = Array.from(toolbar?.querySelectorAll('button') ?? []).find(item => item.textContent?.trim() === '确认目录');
      if (button && !button.disabled && !state.lockStarted) state.premature = true;
    };
    new MutationObserver(inspect).observe(document, { childList: true, subtree: true, attributes: true, attributeFilter: ['disabled'] });
  });
  let lockRequests = 0;
  let confirmRequests = 0;
  let releaseLock!: () => void;
  const lockGate = new Promise<void>(resolve => { releaseLock = resolve; });
  await page.route('**/api/chapters/*/lock', async route => {
    if (route.request().method() !== 'POST') return route.continue();
    lockRequests += 1;
    const response = await route.fetch();
    await lockGate;
    await route.fulfill({ response });
  });
  page.on('request', request => {
    if (request.method() === 'POST' && new URL(request.url()).pathname === `/api/v1/projects/${sharedProjectId}/plan`) confirmRequests += 1;
  });
  await page.goto(`/projects/${sharedProjectId}/editor`);
  await uiLogin(page);
  await expect(page.getByTestId('technical-main-path')).toBeVisible({ timeout: 30_000 });
  const confirmButton = page.getByRole('button', { name: '确认目录', exact: true });
  try {
    await expect.poll(() => lockRequests).toBe(1);
    await expect(confirmButton).toBeDisabled();
  } finally {
    releaseLock();
  }
  await expect(confirmButton).toBeEnabled({ timeout: 30_000 });
  expect(await page.evaluate(() => (window as any).__directoryReadiness.premature), 'confirm must never be offered before its initial lock attempt').toBe(false);
  await confirmButton.click();
  await expect(page.getByRole('button', { name: '目录已确认' })).toBeVisible({ timeout: 30_000 });
  expect(confirmRequests, 'one user click must issue one plan confirmation').toBe(1);
  await expect(page.getByTestId('editor-next-coverage')).toHaveText('下一步：进入覆盖视图质检');
  // ISSUE-064 收口：编辑台不再提供直达导出的主路径按钮
  await expect(page.getByTestId('main-path-export')).toHaveCount(0);
  await page.getByTestId('editor-next-coverage').click();
  await expect(page).toHaveURL(new RegExp(`/projects/${sharedProjectId}/analyze`));
});

// ---------------------------------------------------------------- 4. 生成 + 覆盖视图三栏红线台
test('生成完成后覆盖视图展示三栏红线台，跳章节动作预填写作助手且质量 8 条用户面不再出现', async ({ page, request }) => {
  await page.goto(`/projects/${sharedProjectId}/editor`);
  await uiLogin(page);
  await expect(page.getByTestId('technical-main-path')).toBeVisible({ timeout: 30_000 });
  // 触发真实生成（假模型写正文，后端真实装配、红线分流与红线台聚合）
  const generateButton = page.getByTestId('main-path-generate');
  await expect(generateButton).toBeEnabled({ timeout: 30_000 });
  const regenerate = (await generateButton.innerText()).includes('重新生成整卷');
  await generateButton.click();
  if (regenerate) await page.getByRole('dialog').getByRole('button', { name: '重新生成整卷' }).click();
  await expect(page.getByTestId('main-path-generate')).toBeVisible({ timeout: 180_000 });
  await expect(paper(page)).toContainText('完全满足招标全部要求', { timeout: 60_000 });

  // rc3 事实准入：假模型的 60 分钟没有招标依据，必须在正式正文写回前被替成待确认。
  // 不再要求生成链路故意漏过它来制造跨章冲突。通过真实 API 读取已提交正文，而非流式预览。
  const commitmentGap = '重大故障响应不超过[待商务确认：服务时限]';
  const validCommitment = '重大故障响应不超过30分钟';
  const unsupportedCommitment = '重大故障响应不超过60分钟';
  const readTechnical = async () => {
    const workspace = await workspaceOf(request, sharedProjectId, sharedAuth);
    const chapterId = workspace.technical_outline?.chapter_id as string;
    expect(chapterId).toBeTruthy();
    const response = await request.get(`/api/chapters/${chapterId}`, { headers: sharedAuth });
    expect(response.ok(), await response.text()).toBeTruthy();
    return { workspace, chapterId, detail: await response.json() };
  };
  await expect.poll(async () => (await readTechnical()).detail.content, { timeout: 120_000 }).toContain(commitmentGap);
  const generated = await readTechnical();
  expect(generated.detail.content).toContain(validCommitment);
  expect(generated.detail.content).not.toContain(unsupportedCommitment);

  // 手工编辑是真实风险入口：用户可录入数值，本次仍走编辑锁、revision、输入指纹与普通版本提交。
  // 这与生成准入是独立契约，不 Mock 红线台，也不篡改仓储。进入覆盖视图前保留其他节的 30 分钟。
  await page.goto(`/projects/${sharedProjectId}/analyze`);
  const lock = await request.post(`/api/v1/chapters/${generated.chapterId}/lock`, {
    headers: { ...sharedAuth, 'Idempotency-Key': crypto.randomUUID() },
    data: { same_account_only: true },
  });
  expect(lock.ok(), await lock.text()).toBeTruthy();
  const leaseToken = (await lock.json()).lease_token as string;
  try {
    const current = await readTechnical();
    expect(current.detail.content).toContain(commitmentGap);
    const manuallyEdited = current.detail.content.replace(commitmentGap, unsupportedCommitment);
    const commit = await request.post(`/api/chapters/${current.chapterId}/versions`, {
      headers: sharedAuth,
      data: {
        lease_token: leaseToken, base_revision: current.detail.revision,
        input_fingerprint: current.workspace.input_fingerprint,
        content: manuallyEdited, idempotency_key: crypto.randomUUID(),
      },
    });
    expect(commit.ok(), await commit.text()).toBeTruthy();
    const saved = (await readTechnical()).detail.content;
    expect(saved).toContain(unsupportedCommitment);
    expect(saved).toContain(validCommitment);
  } finally {
    const released = await request.post(`/api/v1/chapters/${generated.chapterId}/lock/release`, {
      headers: { ...sharedAuth, 'Idempotency-Key': crypto.randomUUID() },
      data: { lease_token: leaseToken },
    });
    expect(released.ok(), await released.text()).toBeTruthy();
  }

  // 进入覆盖视图：红线台取代质量 8 条控制台，固定三栏都在。
  await page.goto(`/projects/${sharedProjectId}/analyze`);
  await expect(page.getByTestId('redline-board')).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId('redline-board-overview')).toBeVisible();
  await expect(page.getByTestId('redline-category-technical_redline')).toBeVisible();
  await expect(page.getByTestId('redline-category-numeric_conflict')).toBeVisible();
  await expect(page.getByTestId('redline-category-manual_completion')).toBeVisible();
  await expect(page.getByTestId('coverage-quality-console')).toHaveCount(0);
  await expect(page.getByTestId('quality-hit-row')).toHaveCount(0);

  // 技术废标红线、跨章数值冲突、人工补录分别形成聚合组；每组只暴露一个处理入口。
  const technicalLane = page.getByTestId('redline-category-technical_redline');
  await expect(technicalLane).toContainText('技术废标红线未在正文中形成实质响应', { timeout: 30_000 });
  await expect(technicalLane).toContainText('7×24小时驻场服务');
  const numericLane = page.getByTestId('redline-category-numeric_conflict');
  await expect(numericLane).toContainText('跨章数值冲突', { timeout: 30_000 });
  const conflictGroup = numericLane.locator('article').filter({ hasText: '跨节口径冲突' }).first();
  const dismissButtons = conflictGroup.locator('[data-testid^="redline-dismiss-"]');
  await expect(dismissButtons.first()).toBeVisible({ timeout: 30_000 });
  const dismissCountBefore = await dismissButtons.count();
  expect(dismissCountBefore).toBeGreaterThan(0);
  await dismissButtons.first().click();
  await expect(conflictGroup.locator('[data-testid^="redline-dismiss-"]')).toHaveCount(dismissCountBefore - 1, { timeout: 30_000 });
  const manualLane = page.getByTestId('redline-category-manual_completion');
  await expect(manualLane).toContainText('项目经理姓名', { timeout: 30_000 });

  // 技术红线组「跳到对应章节处理」：回编辑台并预填写作助手，不回退到质量 8 条来源。
  await technicalLane.getByTestId('redline-action-jump_section').first().click();
  await expect(page).toHaveURL(new RegExp(`/projects/${sharedProjectId}/editor`), { timeout: 30_000 });
  await expect(page.getByTestId('editor-assistant-panel')).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId('assistant-section')).toBeVisible({ timeout: 15_000 });
  await page.getByTestId('assistant-modes').getByRole('button', { name: '标书修改' }).click();
  const instructionBox = page.getByLabel('标书修改要求');
  await expect(instructionBox).toHaveValue(/处理红线台/, { timeout: 10_000 });

  // sanity：整个生命周期模型调用链完整
  expect(modelCalls).toContain('extract');
  expect(modelCalls).toContain('skeleton');
  expect(modelCalls).toContain('mount');
  expect(modelCalls).toContain('section');
  void request;
});

// ---------------------------------------------------------------- 5. 写作助手：光标跟随小节、候选生成与三种写入入口
test('写作助手光标跟随当前节，生成候选后展示替换当前节正文等三种写回入口', async ({ page }) => {
  await page.goto(`/projects/${sharedProjectId}/editor`);
  await uiLogin(page);
  await expect(page.getByTestId('paper-editor-held')).toBeVisible({ timeout: 30_000 });
  const box = paper(page);
  await expect(box).toContainText('完全满足招标全部要求', { timeout: 30_000 });
  // 光标定位到某节正文 → 助手面板小节选择跟随当前节
  await box.getByText('完全满足招标全部要求').first().click();
  const selectionItem = page.getByTestId('assistant-section').locator('.ant-select-selection-item');
  await expect(selectionItem).toBeVisible({ timeout: 15_000 });
  const followedSection = (await selectionItem.innerText()).trim();
  expect(followedSection.length).toBeGreaterThan(0);
  expect(followedSection).toMatch(/巡检服务实施|故障响应保障|驻场服务安排/);

  // 标书修改模式 → 发送修改要求 → 假模型真实返回候选（rewrite 调用到达假模型）
  await page.getByTestId('assistant-modes').getByRole('button', { name: '标书修改' }).click();
  await page.getByLabel('标书修改要求').fill('把空泛口号改成具体的巡检频次与责任安排');
  await page.getByTestId('assistant-edit-btn').click();
  await expect(page.getByTestId('apply-candidate')).toBeVisible({ timeout: 60_000 });
  expect(modelCalls).toContain('rewrite');
  // review 后契约：写入模式在生成前选定，候选只提供与生成模式一致的单一写入入口
  await expect(page.getByTestId('assistant-apply-mode')).toBeVisible();
  await expect(page.getByTestId('apply-candidate')).toHaveText('替换当前节正文');
  await expect(page.getByTestId('apply-replace-selection')).toHaveCount(0);
  await expect(page.getByTestId('apply-insert-cursor')).toHaveCount(0);
});

// 写入预览闭环：节键/标题不匹配缺陷已在本分支修复——rewrite 候选回传 section_key
// （backend/bid-core/icg/domain/technical_assistant.py），前端 openApplyPreview 优先按节键定位
// （frontend/web/src/editor/EditorPage.tsx），契约断言见 tests/backend/test_technical_assistant.py。
test('写作助手候选替换当前节正文经预览写入，撤销后正文恢复', async ({ page, request }) => {
  await page.goto(`/projects/${sharedProjectId}/editor`);
  await uiLogin(page);
  await expect(page.getByTestId('paper-editor-held')).toBeVisible({ timeout: 30_000 });
  const box = paper(page);
  await expect(box).toContainText('完全满足招标全部要求', { timeout: 30_000 });
  const auth = await apiAuth(request, 'alpha-manager');
  const workspace = await (await request.get(`/api/v1/projects/${sharedProjectId}/workspace`, { headers: auth })).json();
  const chapterId = workspace.technical_outline.chapter_id;
  const issueUrl = `/api/v1/projects/${sharedProjectId}/chapters/${chapterId}/issues`;
  const oldChapter = await (await request.get(`/api/chapters/${chapterId}`, { headers: auth })).json();
  // Seed a unique actual loop finding in a later paragraph via the normal edit/recheck path.
  const laterText = '后续独立核查项：项目资料见【待补：合成证据编号】。';
  await replacePaper(page, oldChapter.content.trimEnd() + '\n\n' + laterText);
  await page.getByRole('button', { name: '提交本节' }).click();
  await expect(page.getByText(/已提交正文 v\d+/)).toBeVisible();
  const release = page.waitForResponse(response => response.url().endsWith(`/api/chapters/${chapterId}/lock/release`) && response.ok());
  await page.getByTestId('project-header-tabs').getByText('概览', { exact: true }).click();
  await release;
  const freshWorkspace = await (await request.get(`/api/v1/projects/${sharedProjectId}/workspace`, { headers: auth })).json();
  const recheck = await request.post(`/api/v1/projects/${sharedProjectId}/chapters/${chapterId}/loop/recheck`, { headers: {
    ...auth, 'If-Match': String(freshWorkspace.revision), 'Idempotency-Key': crypto.randomUUID(),
  }, data: {} });
  expect(recheck.ok(), await recheck.text()).toBeTruthy();
  await page.getByTestId('project-header-tabs').getByText('编辑台', { exact: true }).click();
  await expect(page.getByTestId('paper-editor-held')).toBeVisible();
  await box.getByText('完全满足招标全部要求').first().click();
  await expect(page.getByTestId('assistant-section').locator('.ant-select-selection-item')).toBeVisible({ timeout: 15_000 });
  await page.getByTestId('assistant-modes').getByRole('button', { name: '标书修改' }).click();
  await page.getByLabel('标书修改要求').fill('把空泛口号改成具体的巡检频次与责任安排');
  await page.getByTestId('assistant-edit-btn').click();
  await expect(page.getByTestId('apply-candidate')).toBeVisible({ timeout: 60_000 });
  if (await page.getByTestId('candidate-numbers').isVisible().catch(() => false)) {
    await page.getByTestId('candidate-numbers').getByRole('checkbox').check();
  }
  await page.getByTestId('apply-candidate').click();
  // antd Modal 根节点是零尺寸 portal 容器，可见性断言落在实质预览内容上。
  await expect(page.getByTestId('apply-before-body')).toBeVisible();
  await expect(page.getByTestId('apply-before-body')).toContainText('完全满足招标全部要求');
  await expect(page.getByTestId('apply-after-body')).toContainText(REWRITE_MARKER);
  const before = await (await request.get(issueUrl, { headers: auth })).json();
  await page.getByTestId('confirm-section-apply').click();
  await expect(box).toContainText(REWRITE_MARKER, { timeout: 30_000 });
  const after = await (await request.get(issueUrl, { headers: auth })).json();
  const relocated = after.items.find((item: any) => item.open && !item.stale && item.paragraph_key && before.items.some(
    (old: any) => old.paragraph_key === item.paragraph_key && old.line_start !== item.line_start
  ));
  expect(relocated, 'the real assistant write must shift a later preserved issue').toBeTruthy();
  const current = await (await request.get(`/api/chapters/${chapterId}`, { headers: auth })).json();
  const relocatedText = current.content.split('\n').slice(relocated.line_start, relocated.line_end + 1).join('\n');
  await page.getByRole('tab', { name: /问题/ }).click();
  // The anchor uses the current issue range rather than the stale pre-write paragraph snapshot.
  const anchor = box.locator(`[data-paragraph-key="${relocated.paragraph_key}"]`).first();
  await expect(anchor).toContainText(relocatedText.trim());
  await page.getByTestId('editor-issue-panel').locator(`[data-paragraph-key="${relocated.paragraph_key}"]`).first().getByTestId('issue-locate').click();
  await expect(anchor).toHaveClass(/paragraph-focused/);

  await page.getByRole('tab', { name: /写作助手/ }).click();
  await expect(page.getByTestId('undo-section-apply')).toBeVisible({ timeout: 15_000 });
  await page.getByTestId('undo-section-apply').click();
  await expect(box).not.toContainText(REWRITE_MARKER, { timeout: 30_000 });
  await expect(box).toContainText('完全满足招标全部要求', { timeout: 30_000 });
});

// ---------------------------------------------------------------- 6. 覆盖视图「前往检查与导出」文案恒定
test('覆盖视图下一步按钮恒为「下一步：前往检查与导出」并进入检查与导出页', async ({ page }) => {
  await page.goto(`/projects/${sharedProjectId}/analyze`);
  await uiLogin(page);
  const button = page.getByTestId('coverage-go-export');
  await expect(button).toBeVisible({ timeout: 30_000 });
  await expect(button).toHaveText('下一步：前往检查与导出');
  await button.click();
  await expect(page).toHaveURL(new RegExp(`/projects/${sharedProjectId}/export`));
});
