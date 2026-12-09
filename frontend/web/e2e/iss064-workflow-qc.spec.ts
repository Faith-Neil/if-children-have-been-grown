// 为什么有这个文件：在真实浏览器里端到端核验 ISSUE-064 技术分册工作流收口（QA-ISS064-T08）：
// 页签顺序、招标文件页「下一步」、编辑台「下一步」、覆盖视图质量核对台（命中跳转 / 单节与批量重生成）、
// 写作助手「替换当前节正文」预览写入与撤销、覆盖视图「前往检查与导出」按钮。
// 它解决什么问题：主链路曾经静默跳页、编辑台直达导出、质量核对无闭环；这些行为只能在真实后端 + 真实浏览器里证明。
// 实现策略：在本机起一个 OpenAI 兼容假模型服务（按提示词类型返回固定但合法的抽取 / 骨架 / 挂载 / 正文 / 改写结果），
// 通过模型配置接口绑定到用例自建的技术分册项目，解析 → 目录确认 → 生成 → 质量核对全部走真实后端管线，
// 浏览器端不做任何接口 Mock（仅监听请求体以核对批量重生成载荷）。

import { createServer, type Server } from 'node:http';
import type { AddressInfo } from 'node:net';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { expect, test, type APIRequestContext, type Page } from '@playwright/test';
import { paper } from './paper.ts';

test.describe.configure({ mode: 'serial' });
test.setTimeout(300_000);

// ---------------------------------------------------------------- 假模型服务
// 生成正文故意带「完全满足 / 全力配合」套话，让质量核对规则 6（空泛口号）稳定命中；
// 表格、量化指标（30分钟 / 每月1次）覆盖量化与表格类规则。
const GENERATION_BODY = [
  '本项目为星河科技数据库维保服务，团队按招标要求提供巡检服务。',
  '完全满足招标全部要求，全力配合业主各项工作安排。',
  '| 巡检项 | 深度 | 频次 | 输出物 |',
  '| --- | --- | --- | --- |',
  '| 数据库状态检查 | 实例级 | 每月1次 | 巡检报告 |',
  '服务团队按月度执行巡检并提交报告，重大故障响应不超过30分钟。',
].join('\n');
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
  rejections: [],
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
      else if (kind === 'section') content = GENERATION_BODY;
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
  const fixture = readFileSync(join(dirname(fileURLToPath(import.meta.url)), 'fixtures', 'tender-text-layer.pdf'));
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
test('招标文件解析成功并拟出目录草稿后出现下一步按钮，解析过程不自动跳页', async ({ page }) => {
  await page.goto(`/projects/${sharedProjectId}/tender`);
  await uiLogin(page);
  if (!(await page.getByTestId('technical-outline-ready').isVisible().catch(() => false))) {
    await expect(page.getByTestId('parse-start-button')).toBeEnabled({ timeout: 30_000 });
    await page.getByTestId('parse-start-button').click();
  }
  // 真实管线：抽取 → 骨架 → 挂载全部经过假模型，等待目录草稿就绪
  await expect(page.getByTestId('technical-outline-ready')).toBeVisible({ timeout: 120_000 });
  // 解析完成后不静默跳页：仍停留在招标文件页
  expect(page.url()).toContain('/tender');
  await expect(page.getByTestId('tender-next-editor')).toHaveText('下一步：进入编辑台撰写');
  await page.getByTestId('tender-next-editor').click();
  await expect(page).toHaveURL(new RegExp(`/projects/${sharedProjectId}/editor`));
});

// ---------------------------------------------------------------- 3. 编辑台：确认目录后出现「下一步：进入覆盖视图质检」，无直达导出按钮
test('编辑台确认目录后显示下一步进入覆盖视图质检，编辑台不再有直达导出按钮', async ({ page }) => {
  await page.goto(`/projects/${sharedProjectId}/editor`);
  await uiLogin(page);
  await expect(page.getByTestId('technical-main-path')).toBeVisible({ timeout: 30_000 });
  const confirmButton = page.getByRole('button', { name: '确认目录', exact: true });
  if (await confirmButton.isVisible().catch(() => false)) {
    await confirmButton.click();
    await expect(page.getByRole('button', { name: '目录已确认' })).toBeVisible({ timeout: 30_000 });
  }
  await expect(page.getByTestId('editor-next-coverage')).toHaveText('下一步：进入覆盖视图质检');
  // ISSUE-064 收口：编辑台不再提供直达导出的主路径按钮
  await expect(page.getByTestId('main-path-export')).toHaveCount(0);
  await page.getByTestId('editor-next-coverage').click();
  await expect(page).toHaveURL(new RegExp(`/projects/${sharedProjectId}/analyze`));
});

// ---------------------------------------------------------------- 4. 生成 + 覆盖视图质量核对台
test('生成完成后覆盖视图质量核对台可展开8条规则，命中可跳编辑台预填指令，单节与批量重生成载荷正确', async ({ page, request }) => {
  await page.goto(`/projects/${sharedProjectId}/editor`);
  await uiLogin(page);
  await expect(page.getByTestId('technical-main-path')).toBeVisible({ timeout: 30_000 });
  // 触发真实生成（假模型写正文，后端真实装配与质量评估）
  const generateButton = page.getByTestId('main-path-generate');
  await expect(generateButton).toBeEnabled({ timeout: 30_000 });
  await generateButton.click();
  // 流式生成进行中按钮变为停止态，完成后恢复
  await expect(page.getByTestId('main-path-generate')).toBeVisible({ timeout: 180_000 });
  await expect(paper(page)).toContainText('完全满足招标全部要求', { timeout: 60_000 });

  // 进入覆盖视图，核对质量台
  await page.goto(`/projects/${sharedProjectId}/analyze`);
  await expect(page.getByTestId('coverage-quality-console')).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId('coverage-quality-overview')).toContainText(/已覆盖 \d+\/8 条|质量核对已通过 8\/8 条/);
  await expect(page.getByTestId('coverage-quality-overview')).toContainText('条警示');

  // 展开控制台与全部规则，8 条规则齐备
  await page.locator('.coverage-quality-summary').click();
  const ruleHeaders = page.locator('.coverage-quality-body .ant-collapse-header');
  await expect(ruleHeaders).toHaveCount(8);
  for (let index = 0; index < 8; index += 1) {
    await ruleHeaders.nth(index).click();
  }
  // 套话正文让规则命中稳定存在
  const hitRows = page.getByTestId('quality-hit-row');
  await expect(hitRows.first()).toBeVisible({ timeout: 15_000 });
  expect(await hitRows.count()).toBeGreaterThan(0);

  // 命中行「去编辑台调整」：跳编辑台并预填写作助手
  const firstHitLabel = (await hitRows.first().locator('strong').innerText()).trim();
  await hitRows.first().getByRole('button', { name: '去编辑台调整' }).click();
  await expect(page).toHaveURL(new RegExp(`/projects/${sharedProjectId}/editor`), { timeout: 30_000 });
  await expect(page.getByTestId('editor-assistant-panel')).toBeVisible({ timeout: 30_000 });
  // 助手面板选中对应小节（antd Select 显示小节标题）
  const sectionSelect = page.getByTestId('assistant-section');
  await expect(sectionSelect).toBeVisible({ timeout: 15_000 });
  const selectedTitle = (firstHitLabel.match(/\s(.+)$/)?.[1] ?? firstHitLabel).trim();
  await expect(sectionSelect.locator('.ant-select-selection-item')).toContainText(selectedTitle, { timeout: 15_000 });
  // 预填指令落在「标书修改」输入框（切换到该模式验证状态已预填）
  await page.getByTestId('assistant-modes').getByRole('button', { name: '标书修改' }).click();
  const instructionBox = page.getByLabel('标书修改要求');
  await expect(instructionBox).not.toHaveValue('', { timeout: 10_000 });

  // 回到覆盖视图：单节重生成发送 {section}
  await page.goto(`/projects/${sharedProjectId}/analyze`);
  await expect(page.getByTestId('coverage-quality-console')).toBeVisible({ timeout: 30_000 });
  await page.locator('.coverage-quality-summary').click();
  const headersAgain = page.locator('.coverage-quality-body .ant-collapse-header');
  for (let index = 0; index < 8; index += 1) {
    await headersAgain.nth(index).click();
  }
  const singleRequest = page.waitForRequest(req => req.url().includes('technical-volume/stream') && req.method() === 'POST', { timeout: 30_000 });
  await page.getByTestId('quality-hit-row').first().getByRole('button', { name: '重新生成本节' }).click();
  const singleBody = (await singleRequest).postDataJSON() as Record<string, unknown>;
  expect(typeof singleBody.section).toBe('string');
  expect(singleBody.sections).toBeUndefined();
  // 等单节流式重生成结束（按钮恢复）
  await expect(page.getByTestId('quality-hit-row').first().getByRole('button', { name: '重新生成本节' })).toBeEnabled({ timeout: 60_000 });

  // 勾选两条命中 → 批量重生成发送 {sections:[...]}
  const checkboxes = page.getByTestId('quality-hit-row').locator('.ant-checkbox-input');
  expect(await checkboxes.count()).toBeGreaterThanOrEqual(2);
  await checkboxes.nth(0).check();
  await checkboxes.nth(1).check();
  await expect(page.getByTestId('coverage-quality-batch-regenerate')).toHaveText('批量重新生成所选章节（2）');
  const batchRequest = page.waitForRequest(req => req.url().includes('technical-volume/stream') && req.method() === 'POST', { timeout: 30_000 });
  await page.getByTestId('coverage-quality-batch-regenerate').click();
  const batchBody = (await batchRequest).postDataJSON() as Record<string, unknown>;
  expect(Array.isArray(batchBody.sections)).toBeTruthy();
  expect((batchBody.sections as string[]).length).toBe(2);
  // 等待批量流式重生成结束（busy 清除后命中行操作恢复可用；勾选清空后批量按钮回到禁用态属正常）
  await expect(page.getByTestId('quality-hit-row').first().getByRole('button', { name: '重新生成本节' })).toBeEnabled({ timeout: 120_000 });
  //  sanity：整个生命周期模型调用链完整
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
test('写作助手候选替换当前节正文经预览写入，撤销后正文恢复', async ({ page }) => {
  await page.goto(`/projects/${sharedProjectId}/editor`);
  await uiLogin(page);
  await expect(page.getByTestId('paper-editor-held')).toBeVisible({ timeout: 30_000 });
  const box = paper(page);
  await expect(box).toContainText('完全满足招标全部要求', { timeout: 30_000 });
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
  await page.getByTestId('confirm-section-apply').click();
  await expect(box).toContainText(REWRITE_MARKER, { timeout: 30_000 });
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
