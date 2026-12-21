import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import { coverageLabel, parseTaskPatched } from '../../src/project/coverage-live.ts';

const row = { generation_status: 'generated', response_status: 'generated', response_type: 'pending_review' };

test('pending_review is accepted and labelled as pending verification', () => {
  assert.equal(coverageLabel(row), '已响应(待核)');
  const patch = parseTaskPatched({ event: 'task.patched', task_id: 't1', generation_status: 'generated', response_types: { r1: 'pending_review' } });
  assert.equal(patch.response_types.r1, 'pending_review');
});

test('coverage color mapping keeps pending gold and null non-green', () => {
  const source = readFileSync(new URL('../../src/project/CoverageView.tsx', import.meta.url), 'utf8');
  assert.match(source, /effectiveResponseType\(row\)/);
  assert.match(source, /type === 'pending_review'\) return 'gold'/);
  assert.match(source, /!type\) return 'default'/);
});
