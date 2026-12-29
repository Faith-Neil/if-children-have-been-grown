// lock-recovery 失锁冻结与恢复编辑决策的回归测试。
// 覆盖双会话场景：窗口 A 保存草稿 seq5 → 窗口 B 接管保存 seq6 → 窗口 A 心跳失锁 →
// A 不得自动抢锁、不得用 seq5 的过时正文覆盖服务端 seq6。
import test from 'node:test';
import assert from 'node:assert/strict';
import { directoryPreparationPending, LOCK_LOST_NOTICE, planResumeRecovery, planResumeSync, RESUME_ACTION_LABEL, shouldAutoAcquireLock } from '../../src/editor/lock-recovery.ts';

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

// ---- planResumeSync：恢复编辑后的版本/指纹/过期草稿同步（三场景回归）----

test('场景① 另一窗口提交相同文字 v3→v4：恢复后底稿版本同步到 v4，立即保存无冲突', () => {
  const plan = planResumeSync({
    localSequence: 5,
    localContent: '相同的正文',
    revision: 4,           // 正式正文已到 v4
    content: '相同的正文',  // 另一窗口提交的就是这段文字
    draft: null,            // 提交后草稿已消费
  });
  assert.equal(plan.action, 'keep-local');         // 内容一致无需替换编辑区
  assert.equal(plan.sequence, 5);                  // 无草稿时保留本地计数
  assert.equal(plan.fingerprintSource, 'project'); // 正式正文来源 → 刷新项目指纹
  assert.equal(plan.staleDraft, false);
});

test('场景② 另一窗口提交不同文字 v3→v4：恢复加载 v4 正式正文并使用最新项目指纹', () => {
  const plan = planResumeSync({
    localSequence: 5,
    localContent: '本窗口 v3 时代的旧文字',
    revision: 4,
    content: '另一窗口提交的 v4 新正文',
    draft: null,
  });
  assert.equal(plan.action, 'load-server');
  assert.equal(plan.content, '另一窗口提交的 v4 新正文');
  assert.equal(plan.fingerprintSource, 'project');
  assert.equal(plan.draftFingerprint, null);
});

test('场景③ 存在 v3 过期草稿且正式正文已 v4：加载 v4 正式正文并保留过期草稿核对入口', () => {
  const staleDraft = { sequence: 7, content: '基于 v3 的旧草稿', base_revision: 3, input_fingerprint: 'fp-stale' };
  const plan = planResumeSync({
    localSequence: 5,
    localContent: '本地旧文字',
    revision: 4,
    content: 'v4 正式正文',
    draft: staleDraft,
  });
  assert.equal(plan.staleDraft, true);             // 过期草稿核对入口保留
  assert.equal(plan.action, 'load-server');
  assert.equal(plan.content, 'v4 正式正文');       // 绝不用过期草稿替换新版正式正文
  assert.equal(plan.fingerprintSource, 'project'); // 正式正文 → 项目指纹而非草稿旧指纹
  assert.equal(plan.sequence, 7);                  // 序号仍同步到服务端最新草稿序号
});

test('有效草稿恢复：采用草稿正文并保留该草稿的来源指纹', () => {
  const validDraft = { sequence: 8, content: '另一窗口的有效草稿', base_revision: 4, input_fingerprint: 'fp-draft' };
  const plan = planResumeSync({
    localSequence: 5,
    localContent: '本地旧文字',
    revision: 4,
    content: 'v4 正式正文',
    draft: validDraft,
  });
  assert.equal(plan.staleDraft, false);
  assert.equal(plan.action, 'load-server');
  assert.equal(plan.content, '另一窗口的有效草稿');
  assert.equal(plan.fingerprintSource, 'draft');
  assert.equal(plan.draftFingerprint, 'fp-draft');
  assert.equal(plan.sequence, 8);
});

test('directory preparation stays gated from hydration through the first auto-acquire attempt', () => {
  const base = { chapterLoaded: true, canEdit: true, held: false, loading: false, lockLost: false, autoAcquireAttempted: false };
  assert.equal(directoryPreparationPending({ ...base, chapterLoaded: false }), true);
  assert.equal(directoryPreparationPending({ ...base, loading: true }), true);
  assert.equal(directoryPreparationPending(base), true);
  // Once the attempt starts the component retains its existing busy gate;
  // failure/foreign ownership must not leave directory preparation waiting forever.
  assert.equal(directoryPreparationPending({ ...base, autoAcquireAttempted: true }), false);
  assert.equal(directoryPreparationPending({ ...base, held: true }), false);
  assert.equal(directoryPreparationPending({ ...base, canEdit: false }), false);
  assert.equal(directoryPreparationPending({ ...base, lockLost: true }), false);
  assert.equal(directoryPreparationPending({ ...base, chapterLoaded: false, canEdit: false }), true);
});
