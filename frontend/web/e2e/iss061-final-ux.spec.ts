// 为什么有这个文件：上线前用真实 Chromium 复核 ISSUE-061 的工具栏、窄屏助手、覆盖质检台与指纹恢复闭环。
// 它解决什么问题：单元测试无法证明 1280/1440 不换行、抽屉真实可开、章节折叠消警与 409 恢复在浏览器里可连续操作。
import { expect, test, type Page } from '@playwright/test';
import { paper } from './paper.ts';

async function login(page: Page, path: string, username = 'alpha-manager') {
  await page.goto(path);
  const input = page.getByTestId('login-username-input');
  if (await input.isVisible({ timeout: 1500 }).catch(() => false)) {
    await input.fill(username);
    await page.getByTestId('login-password-input').fill('X_2026');
    await page.getByTestId('login-submit-button').click();
  }
  await expect(page.getByRole('button', { name: '退出' })).toBeVisible();
}

test('editor toolbar stays on one line at 1440 and 1280 without a duplicate generate action', async ({ page }) => {
  await login(page, '/projects/alpha-project/editor');
  await expect(page.getByTestId('paper-editor-held')).toBeVisible();
  for (const width of [1440, 1280]) {
    await page.setViewportSize({ width, height: 760 });
    await page.waitForTimeout(250);
    const geometry = await page.evaluate(() => {
      const toolbar = document.querySelector('[data-testid="technical-editor-toolbar"]');
      if (!toolbar) return { missing: true };
      const version = [...toolbar.querySelectorAll('button')].find(button => button.textContent?.includes('版本'));
      const save = toolbar.querySelector('[data-testid="toolbar-save-draft-btn"]');
      const commit = [...toolbar.querySelectorAll('button')].find(button => button.textContent?.includes('提交本节'));
      const top = (el: Element | null | undefined) => el?.getBoundingClientRect().top ?? -999;
      return {
        missing: false,
        toolbarText: toolbar.textContent || '',
        generateInToolbar: (toolbar.textContent || '').includes('开始生成'),
        rowTops: [top(version), top(save), top(commit)],
        saveLeft: save?.getBoundingClientRect().left ?? 0,
      };
    });
    expect(geometry.missing).toBe(false);
    expect(geometry.generateInToolbar).toBe(false);
    expect(Math.max(...geometry.rowTops) - Math.min(...geometry.rowTops), `toolbar wrapped at ${width}`).toBeLessThanOrEqual(3);
  }
});

test('narrow editor opens the writing assistant as a right drawer', async ({ page }) => {
  await page.setViewportSize({ width: 960, height: 720 });
  await login(page, '/projects/alpha-project/editor');
  await expect(page.getByTestId('paper-editor-held')).toBeVisible();
  await page.getByTestId('editor-assistant-collapsed-strip').getByTestId('toggle-assistant-btn').click();
  await expect(page.locator('.assistant-drawer')).toBeVisible();
  await expect(page.locator('.assistant-drawer')).toContainText('写作助手');
});

test('editor export guidance enters coverage quality dashboard, dismissal stays unconfirmed, then export page opens', async ({ page }) => {
  let dismissed = false;
  const warning = '正文缺少服务期限的量化指标';
  const rows = [
    { requirement_id: 'qc-r1', task_id: 'qc-task', text: '提供 7×24 小时驻场运维服务', risk_level: 'high', is_rejection_criterion: true, response_status: 'needs_confirm', generation_status: 'generated', response_type: 'comply', outline_number: '2.1', outline_title: '运维保障', verify_warnings: [warning], confirm_reasons: ['核验警示待确认'], kind: 'scoring', score: 10 },
    { requirement_id: 'qc-r2', task_id: 'qc-task', text: '每月开展一次巡检', risk_level: 'medium', is_rejection_criterion: false, response_status: 'generated', generation_status: 'generated', response_type: 'comply', outline_number: '2.1', outline_title: '运维保障', verify_warnings: [warning], confirm_reasons: [], kind: 'scoring', score: 4 },
  ];
  await page.route('**/api/v1/projects/alpha-project/workspace', async route => {
    const response = await route.fetch();
    const body = await response.json();
    body.technical_outline = {
      ...(body.technical_outline || {}),
      chapter_id: body.chapters?.[0]?.id || 'alpha-tech',
      headings: [{ level: 1, title: '运维保障', task_id: 'qc-task', requirement_ids: ['qc-r1', 'qc-r2'] }],
    };
    if (body.chapters?.[0]?.permissions) body.chapters[0].permissions.generate = true;
    // 消警只清除警示与待确认原因，绝不能替用户把本节标记为已人工确认。
    body.coverage_rows = rows.map(row => dismissed ? { ...row, verify_warnings: [], confirm_reasons: [] } : row);
    body.filtered_clause_rows = [{ requirement_id: 'qc-filtered', text: '投标文件的格式要求', requirement_scope: 'non_technical', source_filename: '招标文件.pdf', source_page: 3 }];
    await route.fulfill({ response, json: body });
  });
  await page.route('**/api/v1/projects/alpha-project/technical-tasks/qc-task/verify-warnings/dismiss', async route => {
    dismissed = true;
    await route.fulfill({ status: 200, json: { revision: 99, dismissed: [warning] } });
  });
  await login(page, '/projects/alpha-project/editor');
  await expect(page.getByTestId('main-path-export')).toBeVisible();
  await page.getByTestId('main-path-export').click();
  const exportGuideModal = page.getByTestId('export-qc-guide-modal').locator('.ant-modal');
  await expect(exportGuideModal).toBeVisible();
  await expect(exportGuideModal).toContainText('2 条覆盖质检提醒');
  await page.getByTestId('export-go-qc-btn').click();

  await expect(page).toHaveURL(/\/projects\/alpha-project\/analyze$/);
  await expect(page.getByTestId('coverage-view')).toBeVisible();
  await expect(page.getByTestId('coverage-focus-switch')).toContainText('待处理问题');
  await expect(page.getByTestId('filtered-clause-panel')).toContainText('已过滤的非技术与残句条款');
  await page.getByTestId('coverage-chapter-qc-task').click();
  await expect(page.getByTestId('coverage-warning-detail-qc-task')).toContainText(warning);
  await page.getByTestId('coverage-dismiss-qc-task').click();
  await expect(page.getByTestId('coverage-warning-detail-qc-task')).toHaveCount(0);
  await expect(page.getByTestId('coverage-confirm-qc-task')).toBeVisible();
  await expect(page.getByTestId('coverage-row-qc-r1')).not.toContainText('已人工确认');
  await expect(page.getByTestId('coverage-go-export')).toBeEnabled();
  await page.getByTestId('coverage-go-export').click();
  await expect(page).toHaveURL(/\/projects\/alpha-project\/export$/);
  await expect(page.getByTestId('export-generate-btn')).toBeVisible();
});

test('commit fingerprint 409 can recover, then editing can continue and save again', async ({ page }) => {
  await login(page, '/projects/alpha-project/editor');
  await expect(page.getByTestId('paper-editor-held')).toBeVisible();
  const conflict = page.getByTestId('conflict-discard-btn');
  if (await conflict.isVisible({ timeout: 1000 }).catch(() => false)) await conflict.click();
  let blocked = false;
  await page.route('**/api/chapters/*/versions', async route => {
    if (route.request().method() === 'POST' && !blocked) {
      blocked = true;
      await route.fulfill({ status: 409, json: { code: 'INPUT_FINGERPRINT_STALE', message: '复核用来源指纹已变化', traceId: 'iss061-fingerprint' } });
      return;
    }
    await route.continue();
  });
  await paper(page).click();
  await page.keyboard.press('Control+End');
  await page.keyboard.type('指纹恢复复核文字。');
  await page.getByRole('button', { name: '提交本节' }).click();
  await expect(page.getByTestId('fingerprint-recovery-alert')).toBeVisible();
  await page.getByTestId('fingerprint-recovery-btn').click();
  await expect(page.getByTestId('fingerprint-recovery-alert')).toHaveCount(0);
  await expect(page.getByText(/已提交正文 v/)).toBeVisible();
  await paper(page).click();
  await page.keyboard.press('Control+End');
  await page.keyboard.type('恢复后继续编辑。');
  await page.getByTestId('save-draft-btn').click();
  await expect(page.getByText(/草稿已保存/)).toBeVisible();
});
