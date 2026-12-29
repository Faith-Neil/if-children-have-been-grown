import assert from 'node:assert/strict';
import test from 'node:test';
import { isScoringExtractMissing, scoringMissingNotice, sortUnassignedPool, userRemovedRequirementIds, withAcknowledgeScoringMissing } from '../../src/project/iss076-plan-confirm.ts';

test('detects scoring extract missing and builds explicit acknowledgement payload', () => {
  const err = { status: 409, code: 'SCORING_EXTRACT_MISSING', details: { signal_pages: [3] } };
  assert.equal(isScoringExtractMissing(err), true);
  assert.equal(isScoringExtractMissing({ status: 409, code: 'MATRIX_MAPPING_MISSING' }), false);
  assert.deepEqual(withAcknowledgeScoringMissing({ confirm_outline: true }), { confirm_outline: true, acknowledge_scoring_missing: true });
});

test('extracts user removed ids only from conflict details', () => {
  assert.deepEqual(userRemovedRequirementIds({ status: 409, details: { user_removed_requirement_ids: ['r2', 'r1'] } }), ['r2', 'r1']);
  assert.deepEqual(userRemovedRequirementIds({ status: 422, details: { user_removed_requirement_ids: ['r2'] } }), []);
});

test('user removed pool items stay first without reordering other items', () => {
  const rows = [
    { requirement_id: 'a' }, { requirement_id: 'b', pool_origin: 'user_removed' },
    { requirement_id: 'c' }, { requirement_id: 'd', pool_origin: 'user_removed' },
  ];
  assert.deepEqual(sortUnassignedPool(rows).map(item => item.requirement_id), ['b', 'd', 'a', 'c']);
});

test('partial scoring warning describes incomplete rows, safe audit counts and formal gate', () => {
  const message = scoringMissingNotice({ details: { scoring_extract_audit: { table_rows: 5, scoring_rows: 3, technical_scoring_rows: 2, files: { 'do-not-render': { internal: 'detail' } } } } });
  assert.match(message, /部分评分行或分值/);
  assert.match(message, /候选评分表行 5 条，已提取评分行 3 条/);
  assert.match(message, /正式递交稿仍需完整评分检查/);
  assert.doesNotMatch(message, /do-not-render|internal|没有抽出技术评分项/);
  assert.match(scoringMissingNotice({}), /核对招标原表/);
});

test('new catalog audit describes unresolved rows, real score mismatches and original page hints without source identifiers', () => {
  const message = scoringMissingNotice({ details: {
    scoring_extract_audit: { table_rows: 99 },
    scoring_catalog_audit: { incomplete: true, files: {
      'private-file-id': {
        unresolved_rows: [{ page: 5, quote: 'private-source-text' }, { page: 7 }],
        score_mismatches: [{ volume: 'business', declared: [10], observed: 4 }],
        declared_totals: [{ page: 6, volume: 'business', score: 10 }],
        conflicts: [{ reason: 'private-code' }],
      },
    } },
  } });
  assert.match(message, /待核对评分行 2 条，分值合计不一致 1 处，评分候选冲突 1 处/);
  assert.match(message, /商务分原表 10、已识别 4/);
  assert.match(message, /原表第 5、6、7 页/);
  assert.doesNotMatch(message, /private-|99/);
});
