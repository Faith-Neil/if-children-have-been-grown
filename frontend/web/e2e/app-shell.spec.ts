// 为什么有这个文件：在真实浏览器验证APP-M2-T001的布局断点、地址路由和未保存离开保护。
// 它解决什么问题：纯函数测试不能证明浏览器返回、刷新和弹窗确实保留地址与文字；只用合成账号和内存数据。
import { expect, test, type Page } from '@playwright/test';
import { paper } from './paper.ts';
import { mkdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const shots = process.env.E2E_SCREENSHOT_DIR || join(tmpdir(), 'icg-e2e', 'screens');
const editor = '/projects/alpha-project/editor';
const marker = '未保存的E2E输入-合成';

async function login(page: Page, path = '/', username = 'alpha-manager', password = 'X_2026') {
  await page.goto(path);
  const usernameInput = page.getByTestId('login-username-input');
  if (await usernameInput.isVisible({ timeout: 2000 }).catch(() => false)) {
    await usernameInput.fill(username);
    await page.getByTestId('login-password-input').fill(password);
    await page.getByTestId('login-submit-button').click();
  } else {
    const legacyBtn = page.getByRole('button', { name: '进入工作台' });
    if (await legacyBtn.isVisible({ timeout: 2000 }).catch(() => false)) {
      await legacyBtn.click();
    }
  }
  await expect(page.getByRole('button', { name: '退出' })).toBeVisible();
}

async function tab(page: Page, name: string) {
  // Ant Design在焦点回到页签后会给可访问名称加“Tab n of m”前缀，故按结尾匹配。
  await page.getByRole('tab', { name: new RegExp(`${name}$`) }).click();
}

async function dirtyEditor(page: Page) {
  await expect(page).toHaveURL(new RegExp(`${editor}$`));
  const conflict = page.getByTestId('conflict-discard-btn');
  if (await conflict.waitFor({ state: 'visible', timeout: 1_500 }).then(() => true).catch(() => false)) {
    await conflict.click();
    await expect(conflict).toBeHidden();
  }
  await expect(page.getByTestId('paper-editor-held')).toBeVisible();
  const box = paper(page);
  await box.click();
  await page.keyboard.press('Control+End');
  await page.keyboard.type(marker);
  await expect(box).toContainText(marker);
  return box;
}

const dialog = (page: Page) => page.locator('.ant-modal-confirm:not(.ant-zoom-leave)').filter({ hasText: '当前页面还有未保存的修改' });

async function cancelLeave(page: Page) {
  await page.getByRole('button', { name: '继续编辑' }).click();
  await expect(page.locator('.ant-modal-confirm').filter({ hasText: '当前页面还有未保存的修改' })).toHaveCount(0);
}

test('core pages render at 1280/1440/1680 after login', async ({ page }) => {
  mkdirSync(shots, { recursive: true });
  for (const width of [1280, 1440, 1680]) {
    await page.setViewportSize({ width, height: 900 });
    await login(page, '/workbench');
    for (const [name, path] of [['workbench', '/workbench'], ['overview', '/projects/alpha-project/overview'],
      ['matrix', '/projects/alpha-project/matrix'], ['editor', editor], ['export', '/projects/alpha-project/export']] as const) {
      await page.evaluate(p => { window.history.pushState({}, '', p); window.dispatchEvent(new PopStateEvent('popstate')); }, path);
      await expect(page).toHaveURL(new RegExp(`${path}$`));
      await page.waitForLoadState('networkidle');
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      expect(overflow, `${name}@${width} horizontal overflow`).toBeLessThanOrEqual(1);
      await page.screenshot({ path: join(shots, `${name}-${width}.png`), fullPage: true });
    }
    await page.getByRole('button', { name: '退出' }).click();
  }
});

test('in-app navigation: cancel keeps URL/page/text, confirm leaves', async ({ page }) => {
  await login(page, editor);
  const box = await dirtyEditor(page);
  await tab(page, '概览');
  await expect(dialog(page)).toBeVisible();
  await cancelLeave(page);
  await expect(page).toHaveURL(new RegExp(`${editor}$`));
  await expect(box).toContainText(marker);
  await tab(page, '概览');
  await page.getByRole('button', { name: '离开页面' }).click();
  await expect(page).toHaveURL(/\/projects\/alpha-project\/overview$/);
});

async function editorWithHistory(page: Page) {
  // 历史：overview → editor → export，再返回editor，使editor前后都有记录。
  await login(page, '/projects/alpha-project/overview');
  await tab(page, '编辑台');
  await tab(page, '导出');
  await expect(page).toHaveURL(/\/export$/);
  await page.goBack();
  return dirtyEditor(page);
}

test('browser back: cancel keeps state, confirm leaves to previous page', async ({ page }) => {
  const box = await editorWithHistory(page);
  await page.goBack();
  await expect(dialog(page)).toBeVisible();
  await cancelLeave(page);
  await expect(page).toHaveURL(new RegExp(`${editor}$`));
  await expect(box).toContainText(marker);
  await page.goBack();
  await expect(dialog(page)).toBeVisible();
  await page.getByRole('button', { name: '离开页面' }).click();
  await expect(page).toHaveURL(/\/projects\/alpha-project\/overview$/);
});

test('browser forward: cancel keeps URL/page/text', async ({ page }) => {
  const box = await editorWithHistory(page);
  await page.goForward();
  await expect(dialog(page)).toBeVisible();
  await cancelLeave(page);
  await expect(page).toHaveURL(new RegExp(`${editor}$`));
  await expect(box).toContainText(marker);
});

test('browser forward: confirm leaves to next page', async ({ page }) => {
  await editorWithHistory(page);
  await page.goForward();
  await expect(dialog(page)).toBeVisible();
  await page.getByRole('button', { name: '离开页面' }).click();
  await expect(page).toHaveURL(/\/projects\/alpha-project\/export$/);
});

async function keepDirty(page: Page) {
  // 停止输入约 2 秒会自动保存，离开保护随之消失。下一步导航前再输入，保持未保存。
  const box = paper(page);
  await box.click();
  await page.keyboard.press('Control+End');
  await page.keyboard.type('。');
  await expect(page.getByTestId('dirty-status-tag')).toBeVisible();
  return box;
}

test('forward history remains after cancelling a forward', async ({ page }) => {
  await editorWithHistory(page);
  await page.goForward();
  await cancelLeave(page);
  await keepDirty(page);
  await page.goForward();
  await expect(dialog(page)).toBeVisible({ timeout: 3_000 });
});

test('back after a cancelled forward confirms to the previous page', async ({ page }) => {
  await editorWithHistory(page);
  await page.goForward();
  await cancelLeave(page);
  await keepDirty(page);
  await page.goBack();
  await expect(dialog(page)).toBeVisible();
  await page.getByRole('button', { name: '离开页面' }).click();
  await expect(page).toHaveURL(/\/projects\/alpha-project\/overview$/, { timeout: 3_000 });
});

test('reload: dismiss keeps text; autosave keeps it as a personal draft after reload', async ({ page, request }) => {
  await login(page, editor);
  const box = await dirtyEditor(page);
  let seen = 0;
  page.once('dialog', d => { seen += d.type() === 'beforeunload' ? 1 : 0; void d.dismiss(); });
  await page.reload({ timeout: 5_000 }).catch(() => undefined);
  expect(seen).toBe(1);
  await expect(page).toHaveURL(new RegExp(`${editor}$`));
  await expect(box).toContainText(marker);
  // 停止输入后自动保存为本人草稿（PRD §5.11.9，APP-M2-T172）：之后刷新不再丢字
  await expect(page.getByTestId('editor-saved-at')).toContainText('自动', { timeout: 15_000 });
  page.once('dialog', d => { void d.accept(); });
  await page.reload();
  await expect(page).toHaveURL(new RegExp(`${editor}$`));
  // 会话保留在 sessionStorage：刷新后通常仍在编辑台，不必再登；仅在退回登录页时补登。
  const usernameInput = page.getByTestId('login-username-input');
  if (await usernameInput.isVisible({ timeout: 2000 }).catch(() => false)) {
    await usernameInput.fill('alpha-manager');
    await page.getByTestId('login-password-input').fill('X_2026');
    await page.getByTestId('login-submit-button').click();
  } else {
    const legacyBtn = page.getByRole('button', { name: '进入工作台' });
    if (await legacyBtn.isVisible({ timeout: 1000 }).catch(() => false)) await legacyBtn.click();
  }
  await expect(page.getByRole('button', { name: '退出' })).toBeVisible();
  await expect(page).toHaveURL(new RegExp(`${editor}$`));
  await expect(paper(page)).toContainText(marker);
  // 草稿只是本人草稿，不是正式正文；用例结束删除，避免影响其他用例
  const auth = { Authorization: `Bearer ${(await (await request.post('/api/v1/auth/login', { data: { username: 'alpha-manager', password: 'X_2026' } })).json()).access_token}` };
  const workspace = await (await request.get('/api/v1/projects/alpha-project/workspace', { headers: auth })).json();
  for (const chapter of workspace.chapters as { id: string }[]) {
    const detail = await (await request.get(`/api/chapters/${chapter.id}`, { headers: auth })).json();
    expect(detail.content).not.toContain(marker);
    if (detail.draft) await request.delete(`/api/chapters/${chapter.id}/draft`, { headers: auth, data: { sequence: detail.draft.sequence } });
  }
});

test('back/forward routing across global and project pages', async ({ page }) => {
  await login(page, '/workbench');
  await expect(page.getByTestId('enter-project-btn-alpha-project')).toBeVisible();
  const sider = page.locator('.ant-pro-sider').first();
  if (await sider.evaluate(element => element.classList.contains('ant-layout-sider-collapsed'))) {
    await page.getByRole('button', { name: '收起或展开导航' }).click();
    await expect(sider).not.toHaveClass(/ant-layout-sider-collapsed/);
  }
  await page.locator('.ant-pro-sider a[href="/knowledge"]').click();
  await expect(page).toHaveURL(/\/knowledge$/);
  await page.locator('.ant-pro-sider a[href="/workbench"]').click();
  await expect(page).toHaveURL(/\/workbench$/);
  await page.getByTestId('enter-project-btn-alpha-project').click();
  await expect(page).toHaveURL(/\/projects\/alpha-project\/[a-z]+$/);
  const projectUrl = page.url();
  await tab(page, '覆盖视图');
  await expect(page).toHaveURL(/\/analyze$/);
  await page.goBack();
  await expect(page).toHaveURL(projectUrl);
  await page.goBack();
  await expect(page).toHaveURL(/\/workbench$/);
  await page.goBack();
  await expect(page).toHaveURL(/\/knowledge$/);
  await page.goForward();
  await page.goForward();
  await page.goForward();
  await expect(page).toHaveURL(/\/analyze$/);
  await expect(page.getByRole('tab', { name: '覆盖视图', selected: true })).toBeVisible();
});

test('rapid history return to a project supersedes delayed global authorization and data', async ({ page }) => {
  await login(page, '/workbench');
  await expect(page.getByTestId('enter-project-btn-alpha-project')).toBeVisible();
  const sider = page.locator('.ant-pro-sider').first();
  if (await sider.evaluate(element => element.classList.contains('ant-layout-sider-collapsed'))) {
    await page.getByRole('button', { name: '收起或展开导航' }).click();
    await expect(sider).not.toHaveClass(/ant-layout-sider-collapsed/);
  }
  await page.locator('.ant-pro-sider a[href="/knowledge"]').click();
  await expect(page).toHaveURL(/\/knowledge$/);
  await page.locator('.ant-pro-sider a[href="/workbench"]').click();
  await expect(page).toHaveURL(/\/workbench$/);
  await page.getByTestId('enter-project-btn-alpha-project').click();
  await tab(page, '覆盖视图');
  await expect(page.getByRole('tab', { name: /覆盖视图$/, selected: true })).toBeVisible();

  // Hold old global authorization requests at a known boundary; they are neither failed nor
  // mocked and can return valid responses after browser history has moved to the project again.
  let globalReads = 0;
  let releasedGlobal = 0;
  let releaseGlobal!: () => void;
  const globalGate = new Promise<void>(resolve => { releaseGlobal = resolve; });
  await page.route('**/api/v1/session', async route => {
    globalReads += 1;
    await globalGate;
    const response = await route.fetch();
    await route.fulfill({ response });
    releasedGlobal += 1;
  });
  let projectReads = 0;
  page.on('request', request => {
    const address = new URL(request.url());
    if (address.pathname === '/api/v1/session' && address.searchParams.get('project_id') === 'alpha-project') projectReads += 1;
  });
  try {
    await page.goBack(); // project overview
    await page.goBack(); // workbench (held)
    await expect(page).toHaveURL(/\/workbench$/);
    await expect.poll(() => globalReads).toBe(1);
    await page.goBack(); // knowledge (held)
    await expect(page).toHaveURL(/\/knowledge$/);
    await expect.poll(() => globalReads).toBe(2);
    await page.goForward(); // workbench (held)
    await expect(page).toHaveURL(/\/workbench$/);
    await expect.poll(() => globalReads).toBe(3);
    await page.goForward(); // project overview
    await page.goForward(); // project coverage
    await expect(page).toHaveURL(/\/projects\/alpha-project\/analyze$/);
  } finally {
    releaseGlobal();
  }
  await expect.poll(() => releasedGlobal).toBe(3);
  await page.waitForLoadState('networkidle');
  await expect(page.getByRole('tab', { name: /覆盖视图$/, selected: true })).toBeVisible();
  await expect(page.getByTestId('project-header')).toBeVisible();
  await expect(page.getByTestId('enter-project-btn-alpha-project')).toHaveCount(0);
  expect(projectReads, 'return from an interrupted global route must revalidate project authority').toBeGreaterThan(0);
});

test('a late forbidden global session cannot revoke a newly loaded project route', async ({ page }) => {
  const target = '/projects/alpha-project/analyze';
  await login(page, target);
  await expect(page.getByRole('tab', { name: /覆盖视图$/, selected: true })).toBeVisible();
  const sider = page.locator('.ant-pro-sider').first();
  if (await sider.evaluate(element => element.classList.contains('ant-layout-sider-collapsed'))) {
    await page.getByRole('button', { name: '收起或展开导航' }).click();
    await expect(sider).not.toHaveClass(/ant-layout-sider-collapsed/);
  }
  let pending = 0;
  let released = 0;
  let release!: () => void;
  const gate = new Promise<void>(resolve => { release = resolve; });
  await page.route('**/api/v1/session', async route => {
    pending += 1;
    await gate;
    await route.fulfill({ status: 403, json: { code: 'FORBIDDEN', message: '合成旧页面访问拒绝' } });
    released += 1;
  });
  try {
    await page.locator('.ant-pro-sider a[href="/workbench"]').click();
    await expect(page).toHaveURL(/\/workbench$/);
    await expect.poll(() => pending).toBe(1);
    await page.goBack();
    await expect(page).toHaveURL(new RegExp(`${target}$`));
    await expect(page.getByRole('tab', { name: /覆盖视图$/, selected: true })).toBeVisible();
  } finally {
    release();
  }
  await expect.poll(() => released).toBe(1);
  await page.waitForLoadState('networkidle');
  await expect(page.getByRole('tab', { name: /覆盖视图$/, selected: true })).toBeVisible();
  await expect(page.getByTestId('project-header')).toBeVisible();
  await expect(page.getByText('合成旧页面访问拒绝')).toHaveCount(0);
  await expect(page.getByRole('button', { name: '退出' })).toBeVisible();
});

test('a settled intra-project tab switch neither duplicates nor drops a pending persisted reload', async ({ page, request }) => {
  const authResult = await request.post('/api/v1/auth/login', { data: { username: 'alpha-manager', password: 'X_2026' } });
  expect(authResult.ok()).toBeTruthy();
  const auth = { Authorization: `Bearer ${(await authResult.json()).access_token}` };
  const suffix = String(Date.now()).slice(-6);
  const original = `路由保存前${suffix}`;
  const changed = `路由保存后${suffix}`;
  const created = await request.post('/api/v1/projects', { headers: auth, data: { name: original } });
  expect(created.ok()).toBeTruthy();
  const id = (await created.json()).id;
  await login(page, `/projects/${id}/settings`);
  const name = page.locator('#project-setting-basic #name');
  const breadcrumb = page.getByTestId('topbar-breadcrumb-nav');
  await expect(name).toHaveValue(original);
  await expect(breadcrumb).toContainText(original);

  let workspaceReads = 0;
  let projectSessionReads = 0;
  let release!: () => void;
  const gate = new Promise<void>(resolve => { release = resolve; });
  page.on('request', req => {
    const address = new URL(req.url());
    if (address.pathname === '/api/v1/session' && address.searchParams.get('project_id') === id) projectSessionReads += 1;
  });
  await page.route(`**/api/v1/projects/${id}/workspace`, async route => {
    workspaceReads += 1;
    const response = await route.fetch();
    await gate;
    await route.fulfill({ response });
  });
  try {
    await name.fill(changed);
    await page.getByRole('button', { name: '保存基本信息' }).click();
    await expect.poll(() => workspaceReads).toBe(1);
    await tab(page, '概览');
    await expect(page.getByRole('tab', { name: /概览$/, selected: true })).toBeVisible();
    await expect(breadcrumb).toContainText(original);
  } finally {
    release();
  }
  await expect(breadcrumb).toContainText(changed);
  await expect(page.getByRole('tab', { name: /概览$/, selected: true })).toBeVisible();
  expect(workspaceReads, 'settled tab switches must not re-read workspace').toBe(1);
  expect(projectSessionReads, 'only the mutation reload should revalidate scope').toBe(1);
});

test('light content keeps readable card backgrounds', async ({ page }) => {
  await login(page, '/workbench');
  const bg = await page.locator('.ant-card').first().evaluate(e => getComputedStyle(e).backgroundColor);
  expect(bg).not.toBe('rgb(20, 20, 20)');
});

test('logout stays in the top header', async ({ page }) => {
  await login(page, '/workbench');
  const box = await page.getByRole('button', { name: '退出' }).boundingBox();
  expect(box && box.y).toBeLessThan(80);
});

test('collapsed sidebar expand control opens the menu at 1280/1440/1680 in light and dark', async ({ page }) => {
  const label = () => page.locator('.ant-pro-sider .ant-menu-title-content', { hasText: '工作台' });
  for (const scheme of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme: scheme });
    for (const width of [1280, 1440, 1680]) {
      await page.setViewportSize({ width, height: 900 });
      await page.addInitScript(() => {
        try { localStorage.removeItem('icg_sidebar_collapsed'); } catch {}
      });
      await login(page, '/workbench');
      await page.evaluate(() => {
        try { localStorage.removeItem('icg_sidebar_collapsed'); } catch {}
      }).catch(() => undefined);
      const sider = page.locator('.ant-pro-sider');
      const siderWidth = () => sider.evaluateAll(elements => Math.max(...elements.map(element => element.getBoundingClientRect().width)));
      await expect(sider.first()).toHaveClass(/ant-layout-sider-collapsed/);
      expect(await siderWidth()).toBeLessThan(80);
      const toggle = page.getByRole('button', { name: '收起或展开导航' });
      const hit = await toggle.evaluate(element => {
        const box = element.getBoundingClientRect();
        const top = document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2);
        return element === top || element.contains(top);
      });
      expect(hit, `${scheme}@${width} expand control is covered`).toBe(true);
      await toggle.click();
      await expect(sider.first()).not.toHaveClass(/ant-layout-sider-collapsed/);
      await expect.poll(siderWidth).toBeGreaterThan(200);
      await expect(label()).toBeVisible();
      await expect(page.getByRole('menuitem', { name: '知识库' })).toBeVisible();
      await expect(page.getByRole('menuitem', { name: '企业资料库' })).toHaveCount(0);
      await expect(page.getByRole('menuitem', { name: '写作档案' })).toHaveCount(0);
      await page.getByRole('button', { name: '退出' }).click();
    }
  }
});

test('overview steps, pending mark and editor meta meet 4.5:1', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page, '/projects/alpha-project/overview');
  const contrast = (element: Element) => {
    const parsed = (value: string) => {
      const match = value.match(/rgba?\(([^)]+)\)/);
      if (!match) return null;
      const parts = match[1].split(',').map(part => Number(part.trim()));
      return { r: parts[0], g: parts[1], b: parts[2], a: parts.length === 4 ? parts[3] : 1 };
    };
    const linear = (channel: number) => {
      const value = channel / 255;
      return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
    };
    const luminance = (color: { r: number; g: number; b: number }) => 0.2126 * linear(color.r) + 0.7152 * linear(color.g) + 0.0722 * linear(color.b);
    const layers = [];
    let node: Element | null = element;
    while (node) {
      const background = parsed(getComputedStyle(node).backgroundColor);
      if (background && background.a > 0) layers.push(background);
      node = node.parentElement;
    }
    let mixed = { r: 255, g: 255, b: 255 };
    for (const layer of layers.reverse()) {
      mixed = {
        r: mixed.r * (1 - layer.a) + layer.r * layer.a,
        g: mixed.g * (1 - layer.a) + layer.g * layer.a,
        b: mixed.b * (1 - layer.a) + layer.b * layer.a,
      };
    }
    const foreground = parsed(getComputedStyle(element).color);
    if (!foreground) return 0;
    const left = luminance(foreground);
    const right = luminance(mixed);
    const [lighter, darker] = left > right ? [left, right] : [right, left];
    return (lighter + 0.05) / (darker + 0.05);
  };
  const read = new Function('element', `return (${contrast.toString()})(element);`) as (element: Element) => number;
  const readAll = new Function('elements', `const contrast = ${contrast.toString()}; return elements.map(element => contrast(element));`) as (elements: Element[]) => number[];
  const circle = page.locator('.todo-circle').first();
  await expect(circle).toBeVisible();
  expect(await circle.evaluate(read)).toBeGreaterThanOrEqual(4.5);
  const pendingMark = page.locator('.ant-steps-item-title').first();
  await expect(pendingMark).toBeVisible();
  expect(await pendingMark.evaluate(read)).toBeGreaterThanOrEqual(4.5);
  const steps = page.locator('.ant-steps-icon');
  expect(await steps.count()).toBeGreaterThan(0);
  const stepRatios = await steps.evaluateAll(readAll);
  expect(Math.min(...stepRatios)).toBeGreaterThanOrEqual(4.5);
  await tab(page, '编辑台');
  const meta = page.getByTestId('word-count-text').first();
  await expect(meta).toBeVisible();
  expect(await meta.evaluate(read)).toBeGreaterThanOrEqual(4.5);
});
