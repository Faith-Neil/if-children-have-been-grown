// 为什么有这个测试：ISSUE-084 前端集成分布在多个页面，纯函数绿灯不足以证明已接线。
// 它解决什么问题：用轻量静态契约锁定模式切换、体裁元数据透传、形式要求折叠组、卷首跳转与整卷展示不回退。
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const read = path => readFileSync(new URL(path, import.meta.url), 'utf8');

test('editor wires outline mode switch through /plan without resaving headings', () => {
  const source = read('../../src/editor/EditorPage.tsx');
  assert.ok(source.includes('data-testid="outline-mode-switch"'));
  assert.ok(source.includes("{ value: 'scoring_mirror', label: '评分镜像' }"));
  assert.ok(source.includes("{ value: 'topic', label: '主题编排' }"));
  assert.ok(source.includes('outline_mode: nextMode'));
  const modeBody = source.slice(source.indexOf('async function changeOutlineMode'), source.indexOf('async function saveFactSheet'));
  assert.ok(!modeBody.includes('outline_headings'), '模式切换只重建目录，不把旧目录当人工编排保存');
  assert.ok(source.includes('outlineModeFallbackNotice'));
  assert.ok(source.includes('data-testid="outline-mode-reason"'));
});

test('directory save path preserves mirror genre and scoring anchors', () => {
  const source = read('../../src/editor/EditorPage.tsx');
  assert.ok(source.includes('outline_headings: payload.headings.map(item => ({'));
  assert.ok(source.includes('...item'));
  assert.ok(source.includes("outlineHeadingPayload, type ChapterOutlineNode"));
  assert.ok((source.match(/headings: generatedDirectory\.headings\.map\(outlineHeadingPayload\)/g) ?? []).length >= 3);
});

test('both parsed-project routes reuse the same form requirement disclosures', () => {
  const parse = read('../../src/project/ParseTab.tsx');
  const workspace = read('../../src/app/ProjectWorkspaceContent.tsx');
  const group = read('../../src/project/FormRequirementsGroup.tsx');
  assert.ok(parse.includes('<FormRequirementsGroup requirements={workspace.form_requirements} />'));
  assert.match(workspace, /technicalOnly\(workspace\) \? \(\s*<>\s*<FormRequirementsGroup requirements=\{workspace.form_requirements\} \/>\s*<MatrixPage/);
  assert.ok(group.includes("import { formRequirementSummaries } from './form-requirements-core.ts'"));
  assert.ok(group.includes('<details open'));
  assert.ok(group.includes('data-testid="form-requirements-group"'));
  assert.ok(group.includes('形式与格式要求'));
  assert.ok(group.includes('签章/封装'));
});

test('preamble redline jumps carry locate hint and editor scrolls to document start', () => {
  const coverage = read('../../src/project/CoverageView.tsx');
  const editor = read('../../src/editor/EditorPage.tsx');
  const paper = read('../../src/editor/PaperEditor.tsx');
  const panel = read('../../src/editor/EditorAssistantPanel.tsx');
  assert.ok(coverage.includes("locate: sectionKey === 'document:preamble' ? 'preamble' : undefined"));
  assert.ok(editor.includes('paperRef.current?.scrollToDocumentStart()'));
  assert.ok(editor.includes('setTechSection(assistantSectionForPrefill(prefill))'));
  assert.ok(!editor.includes("preamble ? (sectionsOf(technicalOutline)[0]?.key ?? prefill.section)"));
  assert.ok(editor.includes('preambleNavigation={preambleNavigation}'));
  assert.ok(panel.includes('data-testid="preamble-navigation-hint"'));
  assert.ok(panel.includes('disabled={preambleNavigation || combinedBusy'));
  assert.ok(paper.includes('scrollToDocumentStart: () =>'));
});

test('editor surfaces preserved unmatched outline body instead of hiding data loss', () => {
  const editor = read('../../src/editor/EditorPage.tsx');
  assert.ok(editor.includes('data-testid="outline-orphaned-content"'));
  assert.ok(editor.includes('data-testid="view-outline-orphans"'));
  assert.ok(editor.includes('data-testid="outline-orphans-modal"'));
  assert.ok(editor.includes('orphanedOutlineContent.map'));
});

test('manual queue uses whole-volume label instead of paragraph arithmetic for null scope', () => {
  const source = read('../../src/project/ManualQueuePage.tsx');
  assert.ok(source.includes('paragraphScopeLabel(issue.paragraph_index)'));
  assert.ok(source.includes('issue.paragraph_index != null'));
  assert.ok(!source.includes('issue.paragraph_index + 1'));
});
