// 为什么有这个文件：锁定导出前质检台的问题判定、三类聚焦视图和按章聚合口径。
import assert from 'node:assert/strict';
import test from 'node:test';
import {
  coverageIssueRows,
  coverageQcCounts,
  groupCoverageRows,
  rejectionPending,
  rowAttentionReasons,
  rowsForFocus,
} from '../../src/project/coverage-qc.ts';

function row(extra = {}) {
  return {
    requirement_id: 'r1', task_id: 't1', text: '提供健康检查服务', risk_level: 'medium',
    is_rejection_criterion: false, response_status: 'not_started', generation_status: 'pending',
    response_type: null, outline_number: '2.1', outline_title: '运维保障', ...extra,
  };
}

test('负偏离、生成失败、废标待核和未消警都会进入待处理问题', () => {
  assert.deepEqual(rowAttentionReasons(row({ generation_status: 'generated', response_type: 'deviate' })), ['负偏离']);
  assert.deepEqual(rowAttentionReasons(row({ generation_status: 'failed' })), ['生成失败']);
  assert.deepEqual(rowAttentionReasons(row({ verify_warnings: ['正文缺少服务期限'] })), ['核验警示']);
  assert.equal(rejectionPending(row({ is_rejection_criterion: true, generation_status: 'generated', response_status: 'needs_confirm' })), true);
  assert.equal(coverageIssueRows([row(), row({ generation_status: 'failed' })]).length, 1);
});


test('生效响应类型优先于原始响应类型参与问题聚焦与章节排序', () => {
  const effective = row({ generation_status: 'generated', response_type: 'comply', effective_response_type: 'deviate' });
  assert.deepEqual(rowAttentionReasons(effective), ['负偏离']);
  const groups = groupCoverageRows([
    row({ requirement_id: 'pending-clean', task_id: 'chapter-1', outline_number: '1', outline_title: '无问题待生成', generation_status: 'pending' }),
    row({ requirement_id: 'negative-effective', task_id: 'chapter-2', outline_number: '2', outline_title: '生效负偏离', generation_status: 'generated', response_type: 'comply', effective_response_type: 'deviate' }),
  ]);
  assert.deepEqual(groups.map(group => group.taskId), ['chapter-2', 'chapter-1']);
});

test('高分评分点视图按分值降序且全部视图保留原顺序', () => {
  const rows = [
    row({ requirement_id: 'low', kind: 'scoring', score: 2, text: '低分点' }),
    row({ requirement_id: 'plain', text: '普通要求' }),
    row({ requirement_id: 'high', kind: 'scoring', score: 12, text: '高分点' }),
  ];
  assert.deepEqual(rowsForFocus(rows, 'scoring').map(item => item.requirement_id), ['high', 'low']);
  assert.deepEqual(rowsForFocus(rows, 'all').map(item => item.requirement_id), ['low', 'plain', 'high']);
});

test('同一章节多行聚合成一张卡片并去重核验警示', () => {
  const warning = '第 2 段缺少量化指标';
  const groups = groupCoverageRows([
    row({ requirement_id: 'r1', verify_warnings: [warning], confirm_reasons: ['核验警示待确认'] }),
    row({ requirement_id: 'r2', verify_warnings: [warning], response_type: 'deviate', generation_status: 'generated' }),
    row({ requirement_id: 'r3', task_id: 't2', outline_number: '2.2', outline_title: '培训服务', generation_status: 'generated', response_status: 'confirmed' }),
  ]);
  assert.equal(groups.length, 2);
  const first = groups.find(group => group.taskId === 't1');
  assert.equal(first.rows.length, 2);
  assert.deepEqual(first.warnings, [warning]);
  assert.equal(first.issueRows.length, 2);
  assert.equal(first.confirmed, false);
});

test('顶部统计使用未筛选的全量覆盖行', () => {
  const rows = [
    row({ requirement_id: 'r1', generation_status: 'failed' }),
    row({ requirement_id: 'r2', kind: 'scoring', score: 10 }),
    row({ requirement_id: 'r3' }),
  ];
  assert.deepEqual(coverageQcCounts(rows), { total: 3, issues: 1, issueChapters: 1, scoring: 1, highScore: 1 });
});

test('章节状态排序让失败与负偏离章节排在已完成章节前', () => {
  const groups = groupCoverageRows([
    row({ requirement_id: 'done', task_id: 'done-task', outline_number: '1', outline_title: '已完成', generation_status: 'generated', response_status: 'confirmed' }),
    row({ requirement_id: 'failed', task_id: 'failed-task', outline_number: '2', outline_title: '失败章节', generation_status: 'failed' }),
    row({ requirement_id: 'negative', task_id: 'negative-task', outline_number: '3', outline_title: '负偏离章节', generation_status: 'generated', response_type: 'deviate' }),
  ]);
  assert.deepEqual(groups.map(group => group.taskId), ['failed-task', 'negative-task', 'done-task']);
});


test('含负偏离的已生成章节排在无问题的待生成章节之前', () => {
  const groups = groupCoverageRows([
    row({ requirement_id: 'pending-clean', task_id: 'chapter-1', outline_number: '1', outline_title: '无问题待生成', generation_status: 'pending' }),
    row({ requirement_id: 'negative-generated', task_id: 'chapter-2', outline_number: '2', outline_title: '已生成负偏离', generation_status: 'generated', response_type: 'deviate' }),
  ]);
  assert.deepEqual(groups.map(group => group.taskId), ['chapter-2', 'chapter-1']);
});
