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
