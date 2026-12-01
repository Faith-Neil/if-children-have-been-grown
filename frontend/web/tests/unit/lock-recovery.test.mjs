// lock-recovery 失锁冻结与恢复编辑决策的回归测试。
// 覆盖双会话场景：窗口 A 保存草稿 seq5 → 窗口 B 接管保存 seq6 → 窗口 A 心跳失锁 →
// A 不得自动抢锁、不得用 seq5 的过时正文覆盖服务端 seq6。
import test from 'node:test';
import assert from 'node:assert/strict';
import { LOCK_LOST_NOTICE, planResumeRecovery, RESUME_ACTION_LABEL, shouldAutoAcquireLock } from '../../src/editor/lock-recovery.ts';

test('shouldAutoAcquireLock: 初次打开（未失锁、无锁、可编辑）允许自动取锁', () => {
  assert.equal(shouldAutoAcquireLock({ canEdit: true, held: false, loading: false, lockLost: false }), true);
});

test('shouldAutoAcquireLock: 失锁冻结期间严禁静默重新抢锁', () => {
  assert.equal(shouldAutoAcquireLock({ canEdit: true, held: false, loading: false, lockLost: true }), false);
});

test('shouldAutoAcquireLock: 持有锁/加载中/无权限时均不取锁', () => {
  assert.equal(shouldAutoAcquireLock({ canEdit: true, held: true, loading: false, lockLost: false }), false);
  assert.equal(shouldAutoAcquireLock({ canEdit: true, held: false, loading: true, lockLost: false }), false);
  assert.equal(shouldAutoAcquireLock({ canEdit: false, held: false, loading: false, lockLost: false }), false);
});

test('失锁提示与恢复按钮文案成对存在', () => {
  assert.ok(LOCK_LOST_NOTICE.includes('另一窗口'));
  assert.ok(LOCK_LOST_NOTICE.includes('暂停'));
  assert.ok(RESUME_ACTION_LABEL.includes('接管'));
  assert.ok(RESUME_ACTION_LABEL.includes('最新草稿'));
});

test('planResumeRecovery 双会话场景：服务端 seq6 更新于本地 seq5 → 强制加载服务端，绝不覆盖', () => {
  const decision = planResumeRecovery({
    localSequence: 5,
    localContent: '窗口A的过时正文 v5',
    serverDraftSequence: 6,
    serverDraftContent: '窗口B接管后的新草稿 v6',
    serverContent: '正式正文',
  });
  assert.equal(decision.action, 'load-server');
  assert.equal(decision.content, '窗口B接管后的新草稿 v6');
  assert.equal(decision.sequence, 6);
});

test('planResumeRecovery：序号相同但内容不同（他人已写）仍加载服务端', () => {
  const decision = planResumeRecovery({
    localSequence: 5,
    localContent: '本地内容',
    serverDraftSequence: 5,
    serverDraftContent: '服务端不同内容',
    serverContent: '正式正文',
  });
  assert.equal(decision.action, 'load-server');
});

test('planResumeRecovery：服务端无草稿时对比正式正文', () => {
  const decision = planResumeRecovery({
    localSequence: 3,
    localContent: '本地草稿',
    serverDraftSequence: null,
    serverDraftContent: null,
    serverContent: '正式正文',
  });
  assert.equal(decision.action, 'load-server');
  assert.equal(decision.content, '正式正文');
});

test('planResumeRecovery：内容与服务端完全一致才保留本地，不触发覆盖', () => {
  const decision = planResumeRecovery({
    localSequence: 5,
    localContent: '完全一致的内容',
    serverDraftSequence: 5,
    serverDraftContent: '完全一致的内容',
    serverContent: '正式正文',
  });
  assert.equal(decision.action, 'keep-local');
});
