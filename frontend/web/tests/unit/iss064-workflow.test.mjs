// 为什么有这个文件：锁定 ISSUE-064 主流程页签顺序与三处显式“下一步”入口。
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { PROJECT_HEADER_TABS, projectHeaderTabs } from '../../src/project/project-header-core.ts';

test('项目页签顺序为概览、招标文件、编辑台、覆盖视图、检查导出、设置且键名不变', () => {
  assert.deepEqual(PROJECT_HEADER_TABS.map(item => item.key), ['overview', 'tender', 'editor', 'analyze', 'export', 'settings']);
  const tabs = projectHeaderTabs(true);
  assert.equal(tabs.find(item => item.key === 'analyze')?.label, '覆盖视图');
});

test('三处下一步入口使用显式固定文案并指向主流程下一页', () => {
  const tender = readFileSync(new URL('../../src/project/TenderTab.tsx', import.meta.url), 'utf8');
  assert.ok(tender.includes('data-testid="tender-next-editor"'));
  assert.ok(tender.includes('下一步：进入编辑台撰写'));
  assert.ok(!tender.includes("if (!next?.technical_extract_empty && next?.technical_outline) navigate('editor')"), '解析完成不再静默跳页');

  const editor = readFileSync(new URL('../../src/editor/EditorPage.tsx', import.meta.url), 'utf8');
  assert.ok(editor.includes('data-testid="editor-next-coverage"'));
  assert.ok(editor.includes('下一步：进入覆盖视图质检'));
  assert.ok(!editor.includes('main-path-export'), '编辑台不再提供直接导出按钮');
  assert.ok(!editor.includes('export-continue-btn'), '编辑台不再提供导出引导弹窗');

  const coverage = readFileSync(new URL('../../src/project/CoverageView.tsx', import.meta.url), 'utf8');
  assert.ok(coverage.includes('data-testid="coverage-go-export"'));
  assert.ok(coverage.includes('下一步：前往检查与导出'));
  assert.ok(!coverage.includes('前往导出页（内部稿可导出）'));
});

test('导出页移除质量八条未通过的旧硬编码提示', () => {
  const page = readFileSync(new URL('../../src/project/ProjectPages.tsx', import.meta.url), 'utf8');
  assert.ok(!page.includes('technical-quality-export-warning'));
  assert.ok(!page.includes('质量八条未全部通过'));
});
