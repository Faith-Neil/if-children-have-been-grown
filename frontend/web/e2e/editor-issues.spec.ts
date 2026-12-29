// 为什么有这个文件：在真实浏览器里走一遍编辑台问题标注与侧栏联动（APP-M2-T166）：
// 重新检查查出两段问题 → 正文段落标问题数 → 问题页签列出、定位到段落高亮 → 点段落标记只看这一段 →
// 取得编辑权后定位，编辑框选中整段。用例自己建项目，不改动共用的示例项目。
import { expect, test, type APIRequestContext } from '@playwright/test';
import { paper, replacePaper } from './paper.ts';

const TENDER = '合成招标文件：问题联动验收\n招标编号：E2E-ISSUE\n第三章 技术要求\n1. 提供7×24小时驻场服务。\n';
const BODY = ['第一段：每月安排巡检并提交巡检报告。', '', '第二段：我司无法提供全天候驻场。', '第三段：项目业绩见【待补：同类业绩】。'].join('\n');

async function seed(request: APIRequestContext, body = BODY) {
  const login = await request.post('/api/v1/auth/login', { data: { username: 'alpha-manager', password: 'X_2026' } });
  const auth = { Authorization: `Bearer ${(await login.json()).access_token}` };
  const projectId = (await (await request.post('/api/v1/projects', { headers: auth, data: { name: `问题联动-${Date.now()}` } })).json()).id as string;
  const workspace = async () => (await request.get(`/api/v1/projects/${projectId}/workspace`, { headers: auth })).json();
  const write = async () => ({ ...auth, 'If-Match': String((await workspace()).revision), 'Idempotency-Key': crypto.randomUUID() });
  const up = await request.post(`/api/v1/projects/${projectId}/files/raw?filename=tender.txt`, {
    headers: { ...(await write()), 'Content-Type': 'application/octet-stream' }, data: Buffer.from(TENDER, 'utf-8') });
  expect(up.ok(), await up.text()).toBeTruthy();
  const parsed = await request.post(`/api/v1/projects/${projectId}/parse`, { headers: await write(), data: {} });
  expect(parsed.ok(), await parsed.text()).toBeTruthy();
  const current = await workspace();
  const chapter = current.chapters.find((c: { volume: string }) => c.volume === 'technical');
  const lock = await (await request.post(`/api/chapters/${chapter.id}/lock`, { headers: auth, data: {} })).json();
  const committed = await request.post(`/api/chapters/${chapter.id}/versions`, { headers: auth, data: {
    lease_token: lock.lease_token, base_revision: chapter.revision, content: body, idempotency_key: crypto.randomUUID(),
    input_fingerprint: current.input_fingerprint } });
  expect(committed.ok(), await committed.text()).toBeTruthy();
  await request.post(`/api/chapters/${chapter.id}/lock/release`, { headers: auth, data: { lease_token: lock.lease_token } });
  const recheck = await request.post(`/api/v1/projects/${projectId}/chapters/${chapter.id}/loop/recheck`, { headers: await write(), data: {} });
  expect(recheck.ok(), await recheck.text()).toBeTruthy();
  return { projectId, chapterId: chapter.id as string, inputFingerprint: String((await workspace()).input_fingerprint) };
}

test('issues are marked on paragraphs, listed in the side panel and located both ways', async ({ page, request }) => {
  const { projectId, chapterId } = await seed(request);
  await page.goto(`/projects/${projectId}/editor/${chapterId}`);
  await page.getByTestId('login-username-input').fill('alpha-manager');
  await page.getByTestId('login-password-input').fill('X_2026');
  await page.getByTestId('login-submit-button').click();

  const text = paper(page);
  await expect(page.getByTestId('paper-editor')).toBeVisible();
  await expect(page.getByTestId('unheld-editor-text').getByTestId('paragraph-issue-marker')).toHaveCount(0);
  await expect(text.getByTestId('paragraph-issue-marker')).toHaveCount(2);
  await expect(text.getByTestId('paragraph-issue-marker').first()).toHaveAttribute('aria-label', /本段.*待处理问题/);
  await page.getByRole('tab', { name: /问题/ }).click();
  const panel = page.getByTestId('editor-issue-panel');
  await expect(panel.getByTestId('issue-item')).toHaveCount(2);

  // 侧栏 → 正文：定位后该段高亮
  const deviation = panel.getByTestId('issue-item').filter({ hasText: '无法提供' });
  const key = await deviation.getAttribute('data-paragraph-key');
  expect(key).toBeTruthy();
  await deviation.getByTestId('issue-locate').click();
  await expect(text.locator(`p[data-paragraph-key="${key}"]`)).toHaveClass(/paragraph-focused/);
  await expect(text.locator(`p[data-paragraph-key="${key}"]`)).toContainText('无法提供');

  // 正文 → 侧栏：点段落标记只看这一段的问题
  await text.locator(`p[data-paragraph-key="${key}"]`).getByTestId('paragraph-issue-marker').click();
  await expect(panel.getByTestId('issue-paragraph-filter')).toBeVisible();
  await expect(panel.getByTestId('issue-item')).toHaveCount(1);
  await expect(panel.getByTestId('issue-item')).toContainText('无法提供');

  // 编辑台打开即可写，定位时编辑框选中整段
  await expect(page.getByTestId('paper-editor-held')).toBeVisible();
  await expect(paper(page)).toContainText('无法提供');
  await panel.getByTestId('issue-locate').click();
  await expect.poll(() => page.evaluate(() => window.getSelection()?.toString() ?? '')).toBe('第二段：我司无法提供全天候驻场。');

  // Editing invalidates the checked source range; never mark a different paragraph.
  await replacePaper(page, '新增草稿内容。\n' + BODY);
  await expect(text.getByTestId('paragraph-issue-marker')).toHaveCount(0);
  await expect(panel.getByTestId('issue-locate')).toBeDisabled();
});

test('submitting a chapter refreshes the authorized project once, without unrelated company collections', async ({ page, request }) => {
  const { projectId, chapterId } = await seed(request);
  await page.goto(`/projects/${projectId}/editor/${chapterId}`);
  await page.getByTestId('login-username-input').fill('alpha-manager');
  await page.getByTestId('login-password-input').fill('X_2026');
  await page.getByTestId('login-submit-button').click();
  await expect(page.getByTestId('paper-editor-held')).toBeVisible();
  await expect(paper(page)).toHaveAttribute('contenteditable', 'true');
  await expect(paper(page).getByTestId('paragraph-issue-marker')).toHaveCount(2);
  const reads: string[] = [];
  page.on('request', req => { if (req.method() === 'GET') reads.push(new URL(req.url()).pathname); });
  await replacePaper(page, '已核对：' + BODY);
  await page.getByRole('button', { name: '提交本节' }).click();
  await expect(page.getByText(/已提交正文 v\d+/)).toBeVisible();
  await expect(paper(page)).toContainText('已核对：第一段');
  expect(reads.filter(path => path === `/api/v1/projects/${projectId}/workspace`), reads.join('\n')).toHaveLength(1);
  expect(reads.filter(path => ['/api/v1/library', '/api/v1/sla/templates', '/api/v1/projects'].includes(path)), reads.join('\n')).toHaveLength(0);
});

test('a chapter snapshot fingerprint avoids loading a second full workspace for editor entry', async ({ page, request }) => {
  const { projectId, chapterId, inputFingerprint } = await seed(request);
  // On a server implementing the new field, use the real same-state value. Older servers can
  // exercise the new UI integration with a deterministic synthetic fixture instead.
  await page.route(`**/api/chapters/${chapterId}`, async route => {
    if (route.request().method() !== 'GET') return route.continue();
    const response = await route.fetch();
    const chapter = await response.json();
    return route.fulfill({ response, json: { ...chapter, input_fingerprint: chapter.input_fingerprint ?? inputFingerprint } });
  });
  const reads: string[] = [];
  page.on('request', req => { if (req.method() === 'GET') reads.push(new URL(req.url()).pathname); });
  await page.goto(`/projects/${projectId}/editor/${chapterId}`);
  await page.getByTestId('login-username-input').fill('alpha-manager');
  await page.getByTestId('login-password-input').fill('X_2026');
  await page.getByTestId('login-submit-button').click();
  await expect(page.getByTestId('paper-editor-held')).toBeVisible();
  await expect(paper(page).getByTestId('paragraph-issue-marker')).toHaveCount(2);
  expect(reads.filter(path => path === `/api/v1/projects/${projectId}/workspace`), reads.join('\n')).toHaveLength(1);
});

test('regeneration asks before replacing formal text; cancel submits nothing, confirm sends one request', async ({ page, request }) => {
  const { projectId, chapterId } = await seed(request);
  await page.route(`**/api/v1/projects/${projectId}/workspace`, async route => {
    const response = await route.fetch();
    const workspace = await response.json();
    workspace.plan_confirmed = true;
    workspace.plan_confirmed_effective = true;
    workspace.tree_model_failed = false;
    workspace.jobs = [];
    workspace.technical_outline = {
      chapter_id: chapterId, title: '技术方案', headings: [
        { level: 1, number: '1', title: '总体响应' },
        { level: 2, number: '1.1', title: '巡检服务', task_id: 'sample-task' },
      ], missing: [], unassigned_requirements: [],
    };
    return route.fulfill({ response, json: workspace });
  });
  let writes = 0;
  await page.route(`**/api/v1/projects/${projectId}/technical-volume/stream`, route => {
    writes += 1;
    return route.fulfill({ status: 200, contentType: 'text/event-stream', body:
      'event: volume.failed\ndata: {"event":"volume.failed","message":"合成任务停止"}\n\n' });
  });
  await page.goto(`/projects/${projectId}/editor/${chapterId}`);
  await page.getByTestId('login-username-input').fill('alpha-manager');
  await page.getByTestId('login-password-input').fill('X_2026');
  await page.getByTestId('login-submit-button').click();
  await expect(page.getByTestId('paper-editor-held')).toBeVisible();
  const generate = page.getByTestId('main-path-generate');
  await expect(generate).toHaveText('重新生成整卷');
  await generate.click();
  const dialog = page.getByRole('dialog').filter({ hasText: '确认重新生成整卷？' });
  await expect(dialog).toBeVisible();
  await dialog.getByRole('button', { name: /取\s*消/ }).click();
  await expect(dialog).toHaveCount(0);
  expect(writes).toBe(0);
  await expect(paper(page)).toContainText('第一段：每月安排巡检');
  await generate.click();
  await dialog.getByRole('button', { name: '重新生成整卷' }).click();
  await expect.poll(() => writes).toBe(1);
  await expect(page.getByText(/生成失败：合成任务停止/)).toBeVisible();
});

test('quality summary distinguishes read failure and stale empty results from current scoped check', async ({ page, request }) => {
  const { projectId, chapterId } = await seed(request);
  let state: 'error' | 'stale' | 'current' = 'error';
  const checkId = 'synthetic-current-check';
  await page.route(`**/api/v1/projects/${projectId}/workspace`, async route => {
    const response = await route.fetch();
    const workspace = await response.json();
    workspace.checks = [{ id: checkId, volume: 'technical', passed: true, status: 'passed',
      fingerprint: workspace.input_fingerprint, created_at: '2026-01-01T00:00:00Z',
      coverage: { complete: true, implemented_rules: [], unimplemented_rules: [] }, issues: [] }];
    return route.fulfill({ response, json: workspace });
  });
  await page.route(`**/api/v1/projects/${projectId}/chapters/${chapterId}/issues`, async route => {
    if (state === 'error') return route.fulfill({ status: 422, json: { code: 'REQUEST_FAILED', message: '合成读取失败' } });
    const response = await route.fetch();
    const data = await response.json();
    return route.fulfill({ response, json: { ...data, items: [], counts: { open: 0, blocker: 0, unlocated: 0 },
      check: { id: checkId, volume: 'technical', stale: state === 'stale', passed: true, created_at: '2026-01-01T00:00:00Z' } } });
  });
  await page.goto(`/projects/${projectId}/editor/${chapterId}`);
  await page.getByTestId('login-username-input').fill('alpha-manager');
  await page.getByTestId('login-password-input').fill('X_2026');
  await page.getByTestId('login-submit-button').click();
  const card = page.getByTestId('assistant-quality-card');
  await expect(card).toHaveAttribute('data-check-state', 'error');
  await expect(card).toContainText('读取失败');
  await card.click();
  state = 'stale';
  await page.getByRole('button', { name: '刷新问题' }).click();
  await expect(page.getByTestId('issue-check-stale')).toBeVisible();
  await page.getByRole('tab', { name: '写作助手' }).click();
  await expect(card).toHaveAttribute('data-check-state', 'stale');
  await expect(card).toContainText('检查结果已过期');
  await card.click();
  state = 'current';
  await page.getByRole('button', { name: '刷新问题' }).click();
  await expect(page.getByTestId('issue-check-stale')).toHaveCount(0);
  await page.getByRole('tab', { name: '写作助手' }).click();
  await expect(card).toHaveAttribute('data-check-state', 'clear');
  await expect(card).toContainText('本章当前检查未发现待处理项');
});

test('rejoining generation before chapter load defers initial lease until stream settles', async ({ page, request }) => {
  const { projectId, chapterId } = await seed(request);
  const jobId = 'synthetic-rejoin-job';
  let finished = false;
  let leaseRequests = 0;
  let chapterLoaded = false;
  let releaseStream!: () => void;
  const streamGate = new Promise<void>(resolve => { releaseStream = resolve; });
  await page.route(`**/api/v1/projects/${projectId}/workspace`, async route => {
    const response = await route.fetch();
    const workspace = await response.json();
    workspace.jobs = finished ? [] : [{
      id: jobId, project_id: projectId, type: 'technical_volume', status: 'running', progress: 25,
      message: '合成生成会话', created_at: new Date().toISOString(), completed_at: '', error: null, recoverable: true,
    }];
    workspace.technical_outline = {
      chapter_id: chapterId, title: '技术方案',
      headings: [{ level: 1, number: '1', title: '合成节', task_id: 'synthetic-rejoin-section' }],
      missing: [], unassigned_requirements: [],
    };
    return route.fulfill({ response, json: workspace });
  });
  await page.route(`**/api/chapters/${chapterId}`, async route => {
    if (!finished) await new Promise(resolve => setTimeout(resolve, 250));
    const response = await route.fetch();
    await route.fulfill({ response });
    chapterLoaded = true;
  });
  await page.route(`**/api/chapters/${chapterId}/lock`, async route => {
    if (route.request().method() === 'POST') leaseRequests += 1;
    return route.continue();
  });
  await page.route(`**/api/v1/jobs/${jobId}/section-events`, async route => {
    await streamGate;
    finished = true;
    return route.fulfill({ status: 200, contentType: 'text/event-stream', body: [
      { event: 'session.started', job_id: jobId },
      { event: 'session.live' },
      { event: 'volume.done', chapter_id: chapterId, revision: 1, failed: [], replay: false },
    ].map(event => `event: ${event.event}\ndata: ${JSON.stringify(event)}\n\n`).join('') });
  });
  await page.goto(`/projects/${projectId}/editor/${chapterId}`);
  await page.getByTestId('login-username-input').fill('alpha-manager');
  await page.getByTestId('login-password-input').fill('X_2026');
  await page.getByTestId('login-submit-button').click();
  try {
    await expect.poll(() => chapterLoaded).toBe(true);
    expect(leaseRequests).toBe(0);
  } finally {
    releaseStream();
  }
  await expect(page.getByTestId('paper-editor-held')).toBeVisible();
  await expect(paper(page)).toHaveAttribute('contenteditable', 'true');
  expect(leaseRequests).toBe(1);
  await replacePaper(page, '重新连接后可编辑。\n' + BODY);
  await page.getByRole('button', { name: '提交本节' }).click();
  await expect(page.getByText(/已提交正文 v\d+/)).toBeVisible();
});

test('ordered formatted heading boundaries ignore an earlier reference in continuation scope', async ({ page, request }) => {
  test.setTimeout(120_000);
  const { projectId, chapterId } = await seed(request);
  const login = await request.post('/api/v1/auth/login', { data: { username: 'alpha-manager', password: 'X_2026' } });
  const auth = { Authorization: `Bearer ${(await login.json()).access_token}` };
  const current = await (await request.get(`/api/v1/projects/${projectId}/workspace`, { headers: auth })).json();
  const chapter = await (await request.get(`/api/chapters/${chapterId}`, { headers: auth })).json();
  const lock = await (await request.post(`/api/chapters/${chapterId}/lock`, { headers: auth, data: {} })).json();
  const content = '1 总体\n## **1.1 已完成节**\n**1.3 未完成节**\n人工确认的既有正文。\n## 1.2 保障节\n人工确认的后续正文。\n## **1.3 未完成节**\n';
  const committed = await request.post(`/api/chapters/${chapterId}/versions`, { headers: auth, data: {
    lease_token: lock.lease_token, base_revision: chapter.revision, content, idempotency_key: crypto.randomUUID(), input_fingerprint: current.input_fingerprint,
  } });
  expect(committed.ok(), await committed.text()).toBeTruthy();
  await request.post(`/api/chapters/${chapterId}/lock/release`, { headers: auth, data: { lease_token: lock.lease_token } });
  await page.route(`**/api/v1/projects/${projectId}/workspace`, async route => {
    const response = await route.fetch();
    const workspace = await response.json();
    workspace.plan_confirmed = true;
    workspace.plan_confirmed_effective = true;
    workspace.tree_model_failed = false;
    workspace.jobs = [];
    workspace.technical_outline = { chapter_id: chapterId, title: '技术方案', headings: [
      { level: 1, number: '1', title: '总体' },
      { level: 2, number: '1.1', title: '已完成节', task_id: 'written-task' },
      { level: 2, number: '1.2', title: '保障节', task_id: 'written-task-2' },
      { level: 2, number: '1.3', title: '未完成节', task_id: 'pending-task' },
    ], missing: [], unassigned_requirements: [] };
    workspace.response_tasks = {
      'pending-task': { task_id: 'pending-task', generation_status: 'pending' },
      'written-task': { task_id: 'written-task', generation_status: 'generated' },
      'written-task-2': { task_id: 'written-task-2', generation_status: 'generated' },
    };
    return route.fulfill({ response, json: workspace });
  });
  let selected: unknown;
  await page.route(`**/api/v1/projects/${projectId}/technical-volume/stream`, route => {
    selected = route.request().postDataJSON();
    return route.fulfill({ status: 200, contentType: 'text/event-stream', body:
      'event: volume.failed\ndata: {"event":"volume.failed","message":"合成范围探针完成"}\n\n' });
  });
  await page.goto(`/projects/${projectId}/editor/${chapterId}`);
  await page.getByTestId('login-username-input').fill('alpha-manager');
  await page.getByTestId('login-password-input').fill('X_2026');
  await page.getByTestId('login-submit-button').click();
  await expect(page.getByTestId('paper-editor-held')).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId('main-path-continue-pending')).toHaveText('继续未完成（1 节）', { timeout: 30_000 });
  await page.getByTestId('main-path-continue-pending').click();
  await expect.poll(() => selected).toEqual({ sections: ['pending-task'] });
  await expect(paper(page)).toContainText('人工确认的既有正文。');
  await expect(paper(page)).toContainText('人工确认的后续正文。');
  // A second candidate within the valid target window is ambiguous, not complete.
  await expect(page.getByTestId('paper-editor-held')).toBeVisible({ timeout: 30_000 });
  await replacePaper(page, content.replace('## **1.3 未完成节**', '**1.3 未完成节**\n## **1.3 未完成节**'));
  await page.getByRole('button', { name: '提交本节' }).click();
  await expect(page.getByTestId('outline-boundary-warning')).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId('main-path-continue-pending')).toHaveCount(0);
});

test('initial lease refusal does not retry on its own busy-state cleanup', async ({ page, request }) => {
  const { projectId, chapterId } = await seed(request);
  let attempts = 0;
  await page.route(`**/api/chapters/${chapterId}/lock`, route => {
    if (route.request().method() !== 'POST') return route.continue();
    attempts += 1;
    return route.fulfill({ status: 403, json: { code: 'FORBIDDEN', message: '合成租约拒绝' } });
  });
  await page.goto(`/projects/${projectId}/editor/${chapterId}`);
  await page.getByTestId('login-username-input').fill('alpha-manager');
  await page.getByTestId('login-password-input').fill('X_2026');
  await page.getByTestId('login-submit-button').click();
  await expect.poll(() => attempts).toBe(1);
  await expect(page.getByText('当前尚未取得正文编辑权', { exact: false })).toBeVisible();
  await expect(paper(page)).toHaveAttribute('contenteditable', 'false');
  // Allow time for the acquire's own busy -> idle transition and render.
  await page.waitForTimeout(500);
  expect(attempts).toBe(1);
});


test('noncanonical committed Markdown stays clean on load and lease acquisition, real edits preserve untouched source', async ({ page, request }) => {
  const original = [
    '##   服务方案   ',
    '',
    '',
    '3、 每月巡检。',
    '8)  提交巡检报告。',
    '|巡检事项|结果|',
    '|:---|---:|',
    '|记录|**正常**|',
    '',
    '',
    ...BODY.split('\n'),
  ].join('\n');
  const { projectId, chapterId } = await seed(request, original);
  const draftWrites: string[] = [];
  page.on('request', req => {
    if (req.method() === 'PUT' && new URL(req.url()).pathname === `/api/chapters/${chapterId}/draft`) {
      draftWrites.push(String(req.postDataJSON()?.content ?? ''));
    }
  });
  await page.goto(`/projects/${projectId}/editor/${chapterId}`);
  await page.getByTestId('login-username-input').fill('alpha-manager');
  await page.getByTestId('login-password-input').fill('X_2026');
  await page.getByTestId('login-submit-button').click();
  const box = paper(page);
  await expect(page.getByTestId('paper-editor-held')).toBeVisible();
  await expect(box).toHaveAttribute('contenteditable', 'true');
  await expect(box.getByTestId('paragraph-issue-marker')).toHaveCount(2);
  await expect(page.getByTestId('dirty-status-tag')).toHaveCount(0);
  await expect(page.getByTestId('toolbar-save-draft-btn')).toBeDisabled();
  await expect(page.getByRole('button', { name: '提交本节' })).toBeEnabled();
  await expect(page.getByTestId('assistant-quality-card')).not.toHaveAttribute('data-check-state', 'draft');
  // Wait past the 2s idle autosave trigger: a lease transition or marker transaction must not create a draft.
  await page.waitForTimeout(2300);
  expect(draftWrites).toHaveLength(0);
  await page.reload();
  await expect(box).toHaveAttribute('contenteditable', 'true');
  await expect(box.getByTestId('paragraph-issue-marker')).toHaveCount(2);
  await expect(page.getByTestId('dirty-status-tag')).toHaveCount(0);
  expect(draftWrites).toHaveLength(0);

  await page.getByRole('tab', { name: /问题/ }).click();
  const issue = page.getByTestId('editor-issue-panel').getByTestId('issue-item').filter({ hasText: '无法提供' });
  await issue.getByTestId('issue-locate').click();
  await expect.poll(() => page.evaluate(() => window.getSelection()?.toString())).toBe('第二段：我司无法提供全天候驻场。');

  // Actual user typing, not the test-only full-document setContent hook.
  await page.keyboard.press('ArrowRight');
  await page.keyboard.insertText('追加说明');
  await expect(page.getByTestId('dirty-status-tag')).toBeVisible();
  await expect(box.getByTestId('paragraph-issue-marker')).toHaveCount(0);
  await expect(issue.getByTestId('issue-locate')).toBeDisabled();
  await page.keyboard.press('ControlOrMeta+z');
  await expect(page.getByTestId('dirty-status-tag')).toHaveCount(0);
  await expect(box.getByTestId('paragraph-issue-marker')).toHaveCount(2);
  await page.keyboard.press('ControlOrMeta+Shift+z');
  await expect(page.getByTestId('dirty-status-tag')).toBeVisible();
  // Saving really writes the user's edit, with original noncanonical table/list/blank-line bytes untouched.
  await page.getByTestId('toolbar-save-draft-btn').click();
  await expect.poll(() => draftWrites.length).toBeGreaterThan(0);
  expect(draftWrites.at(-1)).toBe(original.replace('第二段：我司无法提供全天候驻场。', '第二段：我司无法提供全天候驻场。追加说明'));
  await expect(page.getByTestId('dirty-status-tag')).toHaveCount(0);
  await expect(page.getByTestId('word-count-text')).toContainText('与已提交正文不一致');
  const savedWrites = draftWrites.length;
  await page.reload();
  await expect(box).toHaveAttribute('contenteditable', 'true');
  await expect(box).toContainText('全天候驻场。追加说明');
  await expect(page.getByTestId('dirty-status-tag')).toHaveCount(0);
  await expect(page.getByTestId('assistant-quality-card')).toHaveAttribute('data-check-state', 'draft');
  await expect(box.getByTestId('paragraph-issue-marker')).toHaveCount(0);
  await page.waitForTimeout(2300);
  expect(draftWrites).toHaveLength(savedWrites);

  // Editing within the noncanonical rich blocks cannot rewrite another item's number or table syntax.
  await box.getByText('每月巡检。', { exact: true }).click();
  await page.keyboard.press('End');
  await page.keyboard.insertText('更正');
  await expect(page.getByTestId('dirty-status-tag')).toBeVisible();
  await page.getByTestId('toolbar-save-draft-btn').click();
  await expect.poll(() => draftWrites.length).toBeGreaterThan(savedWrites);
  const amendedList = original.replace('3、 每月巡检。', '3、 每月巡检。更正')
    .replace('第二段：我司无法提供全天候驻场。', '第二段：我司无法提供全天候驻场。追加说明');
  expect(draftWrites.at(-1)).toBe(amendedList);
  await expect(page.getByTestId('dirty-status-tag')).toHaveCount(0);
  const beforeCell = draftWrites.length;
  await box.getByText('记录', { exact: true }).click();
  await page.keyboard.press('End');
  await page.keyboard.insertText('核验');
  await expect(page.getByTestId('dirty-status-tag')).toBeVisible();
  await page.getByTestId('toolbar-save-draft-btn').click();
  await expect.poll(() => draftWrites.length).toBeGreaterThan(beforeCell);
  expect(draftWrites.at(-1)).toBe(amendedList.replace('|记录|**正常**|', '|记录核验|**正常**|'));
});


test('actual formatting, paste and table commands publish edits and remain undoable', async ({ page, request }) => {
  const { projectId, chapterId } = await seed(request);
  await page.goto(`/projects/${projectId}/editor/${chapterId}`);
  await page.getByTestId('login-username-input').fill('alpha-manager');
  await page.getByTestId('login-password-input').fill('X_2026');
  await page.getByTestId('login-submit-button').click();
  const box = paper(page);
  const dirty = page.getByTestId('dirty-status-tag');
  await expect(box).toHaveAttribute('contenteditable', 'true');
  await box.getByText('第一段：每月安排巡检并提交巡检报告。').click();
  await page.keyboard.press('Home');
  for (let i = 0; i < '第一段'.length; i += 1) await page.keyboard.press('Shift+ArrowRight');
  await page.getByTestId('toolbar-bold').click();
  await expect(box.locator('strong')).toContainText('第一段');
  await expect(dirty).toBeVisible();
  await page.keyboard.press('ControlOrMeta+z');
  await expect(box.locator('strong')).toHaveCount(0);
  await expect(dirty).toHaveCount(0);

  await box.getByText('第三段：项目业绩见【待补：同类业绩】。').click();
  await page.keyboard.press('End');
  await box.evaluate(node => {
    const clipboard = new DataTransfer();
    clipboard.setData('text/plain', '粘贴的说明。');
    node.dispatchEvent(new ClipboardEvent('paste', { bubbles: true, cancelable: true, clipboardData: clipboard }));
  });
  await expect(box).toContainText('粘贴的说明。');
  await expect(dirty).toBeVisible();
  await page.keyboard.press('ControlOrMeta+z');
  await expect(box).not.toContainText('粘贴的说明。');
  await expect(dirty).toHaveCount(0);

  await page.getByTestId('toolbar-table').click();
  await expect(box.locator('table')).toHaveCount(1);
  await expect(dirty).toBeVisible();
  await page.keyboard.press('ControlOrMeta+z');
  await expect(box.locator('table')).toHaveCount(0);
  await expect(dirty).toHaveCount(0);
});
