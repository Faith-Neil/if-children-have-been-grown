// 为什么有这个文件：锁定 ISSUE-068 目录主题撞车告警在覆盖视图中的非阻断展示契约。
import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';

test('目录主题告警使用独立 info Alert，不影响 plan validation passed 语义', () => {
  const view = readFileSync(new URL('../../src/project/CoverageView.tsx', import.meta.url), 'utf8');
  const types = readFileSync(new URL('../../src/shared/types.ts', import.meta.url), 'utf8');
  assert.ok(types.includes('warnings?: string[]'));
  assert.ok(view.includes('data-testid="plan-theme-warning"'));
  assert.ok(view.includes('message="目录主题提示"'));
  assert.ok(view.includes('type="info"'));
  assert.ok(view.includes('(validation.warnings || []).join'));
  const validationAt = view.indexOf('data-testid="plan-validation-warning"');
  const validationBlock = view.slice(validationAt, validationAt + 500);
  assert.ok(validationBlock.includes('(validation.issues || []).join'));
  assert.ok(!validationBlock.includes('(validation.warnings || []).join'));
});
