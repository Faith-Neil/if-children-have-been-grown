// 为什么有这个文件：验证质量 8 条核对台的计数口径、警示兜底与批量重生成请求契约。
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  buildRegenerationFeedback,
  canRegenerateQualityHit,
  emptyBatchProgress,
  qualityCounts,
  hitSectionKey,
  qualityHitsForSection,
  qualityOverview,
  reduceBatchProgress,
  rowsWithDerivedWarnings,
  sectionStreamRequestBody,
} from '../../src/project/coverage-quality-core.ts';

const rule = (id, extra = {}) => ({ id, name: `规则${id}`, passed: false, status: 'warning', checked: true, affected_sections: [], ...extra });

test('质量总览 pending 不计入通过或警示，折叠行保留 8 条覆盖口径', () => {
  const quality = { passed: false, failed_count: 1, review_titles: [], warning: '', rules: [
    rule(1, { passed: true, status: 'passed' }),
    rule(2),
    rule(3, { status: 'pending', checked: false }),
  ] };
  assert.deepEqual(qualityCounts(quality), { total: 3, covered: 2, passed: 1, warning: 1, pending: 1 });
  assert.equal(qualityOverview(quality).text, '已覆盖 2/3 条 · 1 条警示');
  assert.deepEqual(qualityCounts({ passed: false, failed_count: 0, review_titles: [], warning: '', rules: [] }).total, 8);
});

test('命中章节按 task_id 绑定并携带规则与修改提示', () => {
  const hit = { task_id: 'TASK-1', outline_number: '2.1', outline_title: '健康检查', reason: '服务期限冲突', rewrite_hint: '按事实表统一' };
  const quality = { passed: false, failed_count: 1, review_titles: [], warning: '', rules: [rule(4, { affected_sections: [hit] })] };
  assert.deepEqual(qualityHitsForSection(quality, 'TASK-1'), [{ rule: quality.rules[0], hit }]);
  assert.deepEqual(qualityHitsForSection(quality, 'TASK-2'), []);
});

test('覆盖行优先自身警示，缺失时兼容 response_tasks 数组/对象和 technical_verify.sections', () => {
  const rows = [
    { requirement_id: 'r1', task_id: 't1', verify_warnings: ['自有'] },
    { requirement_id: 'r2', task_id: 't2' },
    { requirement_id: 'r3', task_id: 't3' },
  ];
  const fromArray = rowsWithDerivedWarnings(rows, [{ task_id: 't2', verify_warnings: ['任务警示'] }], null);
  assert.equal(fromArray[0].verify_warnings[0], '自有');
  assert.deepEqual(fromArray[1].verify_warnings, ['任务警示']);
  const fromObjects = rowsWithDerivedWarnings(rows, { t3: { verify_warnings: ['对象警示'] } }, { sections: { t3: { verify_warnings: ['节警示'] } } });
  assert.deepEqual(fromObjects[2].verify_warnings, ['对象警示', '节警示']);
});

test('批量重生成单节沿用 section，多节使用 sections 且去重', () => {
  assert.deepEqual(sectionStreamRequestBody(['t1']), { section: 't1' });
  assert.deepEqual(sectionStreamRequestBody(['t1', 't2', 't1', ' ']), { sections: ['t1', 't2'] });
  let progress = emptyBatchProgress(2);
  progress = reduceBatchProgress(progress, { event: 'section.done' });
  progress = reduceBatchProgress(progress, { event: 'section.failed' });
  assert.deepEqual(progress, { total: 2, completed: 1, failed: 1 });
});


test('重新生成完成后按前后质量结果生成复检结论，失败时展示明确原因', () => {
  const hit = { task_id: 'TASK-1', outline_number: '2.1', outline_title: '健康检查', reason: '服务期限冲突' };
  const before = { passed: false, failed_count: 1, review_titles: [], warning: '', rules: [rule(4, { affected_sections: [hit] })] };
  const after = { passed: true, failed_count: 0, review_titles: [], warning: '', rules: [rule(4, { passed: true, status: 'passed', affected_sections: [] })] };
  const [cleared] = buildRegenerationFeedback(['TASK-1'], before, after, {}, { 'TASK-1': 'done' });
  assert.equal(cleared.beforeWarnings, 1);
  assert.equal(cleared.afterWarnings, 0);
  assert.equal(cleared.failed, false);
  assert.equal(cleared.message, '本节已重新生成并完成复检：警示已消除');

  const stillWarning = { ...after, rules: [rule(4, { affected_sections: [hit] })] };
  const [remaining] = buildRegenerationFeedback(['TASK-1'], before, stillWarning, {}, { 'TASK-1': 'done' });
  assert.equal(remaining.message, '本节已重新生成并完成复检：仍余 1 项警示');

  const [failed] = buildRegenerationFeedback(['TASK-1'], before, after, { 'TASK-1': '模型服务连接中断' }, { 'TASK-1': 'failed' });
  assert.equal(failed.failed, true);
  assert.equal(failed.message, '本节重新生成失败：模型服务连接中断');
});


test('未挂载质量命中没有可重生成目标，跳过项不会被标为已生成', () => {
  const mounted = { task_id: 'TASK-1', outline_number: '2.1', outline_title: '健康检查', reason: '正文过薄' };
  const unmounted = { task_id: '', outline_number: '', outline_title: '甲方要求每月巡检', reason: '技术条款未挂载到目录' };
  assert.equal(hitSectionKey(mounted), 'TASK-1');
  assert.equal(hitSectionKey(unmounted), '');
  assert.equal(canRegenerateQualityHit(mounted), true);
  assert.equal(canRegenerateQualityHit(unmounted), false);

  const quality = { passed: false, failed_count: 1, review_titles: [], warning: '', rules: [rule(1, { affected_sections: [unmounted] })] };
  assert.deepEqual(qualityHitsForSection(quality, '甲方要求每月巡检'), [], '未挂载条款不得用标题冒充 section_key');

  const [skipped] = buildRegenerationFeedback(['甲方要求每月巡检'], quality, quality, {}, { '甲方要求每月巡检': 'skipped' });
  assert.equal(skipped.generated, false);
  assert.equal(skipped.message, '本节未被服务端确认为重新生成目标，或未收到完成事件，未生成新正文');
});
