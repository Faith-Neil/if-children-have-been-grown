// 为什么有这个文件：验证技术分册降质解析的人工复核入口可见性逻辑与 ParseTab 按钮契约。
// 它解决什么问题：确保降质未确认时同时出现同源重试与人工确认入口，正常解析不叠加干扰操作。
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { technicalDegradedParse } from '../../src/project/parse-review-core.ts';

const degradedWorkspace = {
  parse_confirmed: false,
  extract_degraded: true,
  scoring_fallback_truncated: true,
};
const degradedReview = {
  categories: [], requirement_categories: {}, fact_categories: {}, gates: [], can_confirm: true,
  parse_confirmed: false, extract_degraded: true, scoring_fallback_truncated: true,
  reparse_hints: ['评分表模型兜底输出被截断，评分项可能不完整，请核对或重新解析。'],
};

test('technical degraded unconfirmed parse exposes reparse and manual confirm actions with reason', () => {
  const state = technicalDegradedParse(degradedWorkspace, degradedReview, true);
  assert.equal(state.active, true);
  assert.equal(state.showReparse, true);
  assert.equal(state.showConfirm, true);
  assert.ok(state.reasons.some(reason => reason.includes('评分表模型兜底输出被截断')));
});

test('confirmed, non-technical, or non-degraded parse does not expose degraded actions', () => {
  assert.equal(technicalDegradedParse({ ...degradedWorkspace, parse_confirmed: true }, { ...degradedReview, parse_confirmed: true }, true).active, false);
  assert.equal(technicalDegradedParse(degradedWorkspace, degradedReview, false).active, false);
  assert.equal(technicalDegradedParse({ parse_confirmed: false }, null, true).active, false);
});

test('ParseTab wires degraded alert, reparse action and existing confirm_parse endpoint', () => {
  const source = readFileSync(new URL('../../src/project/ParseTab.tsx', import.meta.url), 'utf8');
  assert.ok(source.includes('data-testid="technical-parse-degraded-alert"'));
  assert.ok(source.includes('data-testid="technical-parse-reparse-button"'));
  assert.ok(source.includes('data-testid="technical-parse-confirm-button"'));
  assert.ok(source.includes('我已核对，确认解析结果'));
  assert.ok(source.includes('/parse/jobs'));
  assert.ok(source.includes('/parse/confirm'));
  assert.ok(!source.includes('Dropdown.Button'), 'Antd 5 implementation must not use deprecated Dropdown.Button');
});
