// 为什么有这个文件：锁定写作助手三种写回方式的节边界、正文相对偏移、预览与错误提示契约。
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  applyErrorNotice,
  bodyRelativeOffset,
  buildRewriteBody,
  buildSectionApplyBody,
  previewSectionApply,
  sectionAtOffset,
  sectionRangeByKey,
  selectionWithinSection,
} from '../../src/editor/technical-section-apply-core.ts';

const headings = [
  { level: 1, number: '1', title: '服务方案' },
  { level: 2, number: '1.1', title: '健康检查', task_id: 'TASK-1' },
  { level: 2, number: '1.2', title: '应急响应', task_id: 'TASK-2' },
];
const content = '1 服务方案\n1.1 健康检查\n提供季度巡检。\n每月输出报告。\n\n1.2 应急响应\n30分钟响应。\n';

test('当前节只按确认目录整行标题识别，编号正文句子不成为边界', () => {
  const range = sectionRangeByKey(content, headings, 'TASK-1');
  assert.equal(range.body, '提供季度巡检。\n每月输出报告。');
  const caret = content.indexOf('每月');
  assert.equal(sectionAtOffset(content, headings, caret)?.key, 'TASK-1');
  const prose = `${content}\n正文提到 1.3 不是标题，因为不是目录行。`;
  assert.equal(sectionAtOffset(prose, headings, prose.length - 2)?.key, 'TASK-2');
});

test('正文偏移与选区偏移都换算为节正文相对偏移', () => {
  const range = sectionRangeByKey(content, headings, 'TASK-1');
  const start = content.indexOf('每月');
  const end = start + '每月输出报告。'.length;
  assert.equal(bodyRelativeOffset(range, start), range.body.indexOf('每月'));
  assert.deepEqual(selectionWithinSection(range, { text: '每月输出报告。', start, end }), {
    text: '每月输出报告。', start, end,
    bodyStart: range.body.indexOf('每月'), bodyEnd: range.body.indexOf('每月') + '每月输出报告。'.length,
  });
  assert.equal(selectionWithinSection(range, { text: '30分钟', start: content.indexOf('30分钟'), end: content.indexOf('30分钟') + 4 }), null);
});

test('rewrite/apply 请求体携带 mode、selected_text 与 body 相对 cursor_offset', () => {
  assert.deepEqual(buildRewriteBody({ section: 'TASK-1', instruction: '改写', mode: 'replace_selection', selectedText: '旧文' }), {
    section: 'TASK-1', instruction: '改写', mode: 'replace_selection', selected_text: '旧文',
  });
  assert.deepEqual(buildSectionApplyBody({
    section: 'TASK-1', mode: 'replace_selection', text: '新文', baseRevision: 7, selectedText: '旧文', cursorOffset: 3, leaseToken: 'lease',
  }), { section: 'TASK-1', mode: 'replace_selection', text: '新文', base_revision: 7, selected_text: '旧文', cursor_offset: 3, lease_token: 'lease' });
});

test('三种预览与后端写回口径一致', () => {
  const before = '第一段。\n第二段。';
  assert.equal(previewSectionApply({ beforeBody: before, mode: 'replace_section', text: '整节新文' }), '整节新文');
  assert.equal(previewSectionApply({ beforeBody: before, mode: 'replace_selection', text: '新句', selectedText: '第二段', cursorOffset: 0 }), '第一段。\n新句。');
  assert.equal(previewSectionApply({ beforeBody: before, mode: 'insert_at_cursor', text: '插入句', cursorOffset: 4 }), '第一段。\n\n插入句\n第二段。');
});

test('409 与 423 写回冲突有明确下一步提示', () => {
  assert.match(applyErrorNotice({ status: 409 }), /重新生成候选/);
  assert.match(applyErrorNotice({ status: 423 }), /其他成员编辑/);
  assert.equal(applyErrorNotice({ status: 500 }), '');
});

// ---- ISSUE-064 review 回归：候选绑定与撤销防覆盖 ----
import { bindingChanged, candidateMatchesBinding } from '../../src/editor/technical-section-apply-core.ts';

test('撤销请求携带 applied_revision 与 expected_current_body', () => {
  const body = buildSectionApplyBody({
    section: 'TASK-1', mode: 'replace_section', text: '原文', baseRevision: 5,
    leaseToken: 'lease', appliedRevision: 4, expectedCurrentBody: '助手写入后的正文',
  });
  assert.equal(body.applied_revision, 4);
  assert.equal(body.expected_current_body, '助手写入后的正文');
  const plain = buildSectionApplyBody({ section: 'TASK-1', mode: 'replace_section', text: 'x', baseRevision: 5 });
  assert.equal('applied_revision' in plain, false);
  assert.equal('expected_current_body' in plain, false);
});

test('生成模式/节/选区任一变化都使绑定失效，未变时保持有效', () => {
  const binding = { mode: 'replace_selection', sectionKey: 'TASK-1', selectedText: '每月巡检' };
  assert.equal(bindingChanged(binding, { mode: 'replace_selection', sectionKey: 'TASK-1', selectedText: '每月巡检' }), false);
  assert.equal(bindingChanged(binding, { mode: 'replace_section', sectionKey: 'TASK-1', selectedText: '每月巡检' }), true);
  assert.equal(bindingChanged(binding, { mode: 'replace_selection', sectionKey: 'TASK-2', selectedText: '每月巡检' }), true);
  assert.equal(bindingChanged(binding, { mode: 'replace_selection', sectionKey: 'TASK-1', selectedText: '每季度巡检' }), true);
  assert.equal(bindingChanged(binding, { mode: 'replace_selection', sectionKey: 'TASK-1', selectedText: undefined }), true);
  // 非选区模式下光标移动/选区变化不影响绑定
  const insert = { mode: 'insert_at_cursor', sectionKey: 'TASK-1' };
  assert.equal(bindingChanged(insert, { mode: 'insert_at_cursor', sectionKey: 'TASK-1', selectedText: '别的' }), false);
  assert.equal(bindingChanged(null, { mode: 'replace_section', sectionKey: 'TASK-1' }), true);
});

test('候选与绑定互验：跨模式或跨节候选不得写入', () => {
  const binding = { mode: 'replace_selection', sectionKey: 'TASK-1', selectedText: 'x' };
  assert.equal(candidateMatchesBinding({ apply_mode: 'replace_selection', section_key: 'TASK-1' }, binding), true);
  assert.equal(candidateMatchesBinding({ apply_mode: 'replace_section', section_key: 'TASK-1' }, binding), false);
  assert.equal(candidateMatchesBinding({ apply_mode: 'replace_selection', section_key: 'TASK-2' }, binding), false);
  assert.equal(candidateMatchesBinding(null, binding), false);
  assert.equal(candidateMatchesBinding({ apply_mode: 'replace_selection', section_key: 'TASK-1' }, null), false);
});

test('UNDO_CONFLICT 与 PARAGRAPH_LOCKED 有明确用户提示', () => {
  assert.match(applyErrorNotice({ status: 409, code: 'UNDO_CONFLICT' }), /撤销已取消/);
  assert.match(applyErrorNotice({ status: 409, code: 'PARAGRAPH_LOCKED' }), /锁定的段落/);
  assert.match(applyErrorNotice({ status: 423, code: 'LOCK_LOST' }), /编辑权已失效/);
  assert.match(applyErrorNotice({ status: 409, code: 'VERSION_CONFLICT' }), /正文或选区已变化/);
});

test('切到无小节章节后 replace_selection 残留不锁整章发送', async () => {
  const { selectionModeBlocked } = await import('../../src/editor/technical-section-apply-core.ts');
  // 小节页：选 replace_selection 且无选区 → 锁定
  assert.equal(selectionModeBlocked({ sectionMode: true, asking: false, applyMode: 'replace_selection', selectionAvailable: false }), true);
  // 小节页有选区 → 不锁
  assert.equal(selectionModeBlocked({ sectionMode: true, asking: false, applyMode: 'replace_selection', selectionAvailable: true }), false);
  // 切到无小节章节（整章模式）：applyMode 残留 replace_selection 也不锁
  assert.equal(selectionModeBlocked({ sectionMode: false, asking: false, applyMode: 'replace_selection', selectionAvailable: false }), false);
  // 问答输入态永不锁
  assert.equal(selectionModeBlocked({ sectionMode: true, asking: true, applyMode: 'replace_selection', selectionAvailable: false }), false);
});
