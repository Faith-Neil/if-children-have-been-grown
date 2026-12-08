// 为什么有这个文件：编辑锁写入路径撞锁后的接管决策回归（ISSUE-067 Review 收尾）。
// 覆盖持锁人变更场景：他人已释放 → 普通重试；本人另一会话持有 → 同账号自动接管；他人持有 → 原样报错。
import assert from 'node:assert/strict';
import test from 'node:test';
import { initialLockAcquireReason, isLockConflict, resolveTakeoverPlan, SAME_ACCOUNT_REASON } from '../../src/editor/lock-takeover.ts';

const NOW = 1_800_000_000;

test('锁已释放（无锁或锁无持有人）→ plain 普通重试', () => {
  assert.equal(resolveTakeoverPlan(null, 'u1', NOW), 'plain');
  assert.equal(resolveTakeoverPlan(undefined, 'u1', NOW), 'plain');
  assert.equal(resolveTakeoverPlan({}, 'u1', NOW), 'plain');
  assert.equal(resolveTakeoverPlan({ owner_id: null }, 'u1', NOW), 'plain');
});

test('租约已过期 → plain 普通重试（不等页面刷新）', () => {
  assert.equal(resolveTakeoverPlan({ owner_id: 'other', expires_at: NOW - 10 }, 'u1', NOW), 'plain');
  assert.equal(resolveTakeoverPlan({ owner_id: 'u1', expires_at: NOW - 1 }, 'u1', NOW), 'plain');
});

test('持锁人变更为本人另一会话 → same-account 自动接管', () => {
  // 场景：页面快照里持锁人是他人，但服务端实时状态已是本人另一会话接手 → 必须自动接管而非报错
  assert.equal(resolveTakeoverPlan({ owner_id: 'u1', expires_at: NOW + 600 }, 'u1', NOW), 'same-account');
});

test('持锁人是他人且租约活跃 → foreign 原样报错', () => {
  assert.equal(resolveTakeoverPlan({ owner_id: 'other', expires_at: NOW + 600 }, 'u1', NOW), 'foreign');
});

test('过期时间无法解析时保守按持有处理（后端最终裁决）', () => {
  assert.equal(resolveTakeoverPlan({ owner_id: 'u1' }, 'u1', NOW), 'same-account');
  assert.equal(resolveTakeoverPlan({ owner_id: 'other' }, 'u1', NOW), 'foreign');
});

test('409 与 423 撞锁错误都进入刷新重判流程', () => {
  assert.equal(isLockConflict({ code: 'TAKEOVER_REASON_REQUIRED' }), true);
  assert.equal(isLockConflict({ code: 'LOCK_HELD' }), true);
  assert.equal(isLockConflict({ code: 'VALIDATION_ERROR' }), false);
  assert.equal(isLockConflict(new Error('x')), false);
  assert.equal(isLockConflict(null), false);
});

test('同账号接管理由文案固定', () => {
  assert.equal(SAME_ACCOUNT_REASON, '同一账号回到本节');
});
test('ISO 字符串过期时间正确解析（服务端实际返回格式）', () => {
  const futureIso = new Date((NOW + 600) * 1000).toISOString();
  const pastIso = new Date((NOW - 10) * 1000).toISOString();
  assert.equal(resolveTakeoverPlan({ owner_id: 'u1', expires_at: futureIso }, 'u1', NOW), 'same-account');
  assert.equal(resolveTakeoverPlan({ owner_id: 'other', expires_at: pastIso }, 'u1', NOW), 'plain');
});

test('初次自动取锁：本人另一会话持锁时直接带同账号理由，避免必然 409 噪音', () => {
  assert.equal(initialLockAcquireReason({ owner_id: 'u1', expires_at: NOW + 600 }, 'u1', NOW), SAME_ACCOUNT_REASON);
  assert.equal(initialLockAcquireReason({ owner_id: 'u1', expires_at: NOW - 1 }, 'u1', NOW), null);
  assert.equal(initialLockAcquireReason({ owner_id: 'other', expires_at: NOW + 600 }, 'u1', NOW), null);
  assert.equal(initialLockAcquireReason(null, 'u1', NOW), null);
});
