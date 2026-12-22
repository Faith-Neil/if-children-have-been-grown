// 为什么有这个文件：验证三栏红线台的聚合展示口径、未知类别兜底与批量重生成请求契约。
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  buildRegenerationFeedback,
  emptyBatchProgress,
  redlineCategories,
  redlineCounts,
  redlineGroupSections,
  redlineOverview,
  redlineRootCauseLabel,
  reduceBatchProgress,
  sectionStreamRequestBody,
} from '../../src/project/coverage-quality-core.ts';

const group = (id, extra = {}) => ({
  id, category: 'technical_redline', root_cause_code: 'redline_unaddressed', fact_key: '售后服务期限',
  count: 1, quote: '售后服务期限不少于三年', sections: [{ key: 't1', number: '2.1', title: '售后服务' }],
  action: { kind: 'jump_section', label: '去本节修改', target: 't1' }, items: [], ...extra,
});

test('三栏固定顺序完整，后端未知类别追加且不丢失', () => {
  const board = { categories: {
    technical_redline: { key: 'technical_redline', title: '技术废标红线 / 负偏离阻断', count: 2, group_count: 1, groups: [group('g1')] },
    numeric_conflict: { key: 'numeric_conflict', title: '跨章核心数值冲突', count: 0, group_count: 0, groups: [] },
    manual_completion: { key: 'manual_completion', title: '人工补录与商务拍板', count: 1, group_count: 1, groups: [] },
    future_kind: { key: 'future_kind', title: '', count: 3, group_count: 1, groups: [] },
  }, total_groups: 3, total_items: 6 };
  assert.deepEqual(redlineCategories(board).map(item => item.key), ['technical_redline', 'numeric_conflict', 'manual_completion', 'future_kind']);
  assert.equal(redlineCategories(board)[3].title, 'future_kind');
  assert.deepEqual(redlineCounts(board), {
    items: 6, groups: 3,
    byCategory: { technical_redline: 2, numeric_conflict: 0, manual_completion: 1, future_kind: 3 },
  });
  assert.equal(redlineOverview(board).tone, 'warning');
});

test('空红线台是成功态；无数据时不误导为已清零', () => {
  const empty = { categories: {
    technical_redline: { key: 'technical_redline', title: '技术废标红线 / 负偏离阻断', count: 0, group_count: 0, groups: [] },
    numeric_conflict: { key: 'numeric_conflict', title: '跨章核心数值冲突', count: 0, group_count: 0, groups: [] },
    manual_completion: { key: 'manual_completion', title: '人工补录与商务拍板', count: 0, group_count: 0, groups: [] },
  }, total_groups: 0, total_items: 0 };
  assert.equal(redlineOverview(empty).tone, 'success');
  assert.equal(redlineOverview(null).tone, 'neutral');
  assert.equal(redlineCategories(undefined).length, 3);
});

test('根因标签、章节截断与批量流式请求保持稳定', () => {
  assert.equal(redlineRootCauseLabel('commitment_t2_pending'), '商务拍板');
  assert.equal(redlineRootCauseLabel('evidence_gate.certification'), '证据门禁');
  assert.equal(redlineRootCauseLabel('scoring_phrase_missing'), '评分要素缺失');
  assert.equal(redlineRootCauseLabel('scoring_visual_buried'), '评分要素埋没');
  assert.equal(redlineRootCauseLabel('form_compliance_invalid'), '形式合规缺口');
  assert.equal(redlineRootCauseLabel('form_seal_packaging'), '签章与封装提醒');
  const sections = redlineGroupSections(group('g2', { sections: [
    { key: 'a', number: '1', title: '一' }, { key: 'b', number: '2', title: '二' }, { key: 'c', number: '3', title: '三' }, { key: 'd', number: '4', title: '四' },
  ] }));
  assert.equal(sections.shown.length, 3);
  assert.equal(sections.rest, 1);
  assert.deepEqual(sectionStreamRequestBody(['t1']), { section: 't1' });
  assert.deepEqual(sectionStreamRequestBody(['t1', 't2', 't1', ' ']), { sections: ['t1', 't2'] });
  let progress = emptyBatchProgress(2);
  progress = reduceBatchProgress(progress, { event: 'section.done' });
  progress = reduceBatchProgress(progress, { event: 'section.failed' });
  assert.deepEqual(progress, { total: 2, completed: 1, failed: 1 });
});

test('重新生成反馈只陈述生成事实，不复活质量 8 条复检口径', () => {
  const [cleared] = buildRegenerationFeedback(['TASK-1'], {}, { 'TASK-1': 'done' });
  assert.equal(cleared.failed, false);
  assert.equal(cleared.generated, true);
  assert.equal(cleared.message, '本节已重新生成；请按刷新后的红线台继续核对剩余风险');
  assert.equal('afterWarnings' in cleared, false);

  const [failed] = buildRegenerationFeedback(['TASK-1'], { 'TASK-1': '模型服务连接中断' }, { 'TASK-1': 'failed' });
  assert.equal(failed.failed, true);
  assert.equal(failed.message, '本节重新生成失败：模型服务连接中断');

  const [skipped] = buildRegenerationFeedback(['TASK-X'], {}, { 'TASK-X': 'skipped' });
  assert.equal(skipped.generated, false);
  assert.equal(skipped.message, '本节未被服务端确认为重新生成目标，或未收到完成事件，未生成新正文');
});
