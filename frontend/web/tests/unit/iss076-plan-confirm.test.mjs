import assert from 'node:assert/strict';
import test from 'node:test';
import { isScoringExtractMissing, sortUnassignedPool, userRemovedRequirementIds, withAcknowledgeScoringMissing } from '../../src/project/iss076-plan-confirm.ts';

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
