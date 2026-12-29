// 为什么有这个文件：提取编辑锁失锁冻结与恢复编辑的纯决策逻辑（lock-recovery）。
// 它解决什么问题：把「页面初次打开自动取锁」与「编辑中被另一会话接管导致心跳失锁」明确分开，
// 失锁后严禁静默抢回锁、严禁用过时本地正文覆盖服务端更新草稿；逻辑保持纯函数便于回归测试。
// PRD v1.8 §5.11.9：同一账号多窗口编辑时，后接管窗口持有编辑权，先前窗口必须暂停而不是回抢。

/** 自动取锁门禁：失锁冻结期间严禁静默重新抢锁——只有用户显式点击恢复才能再取锁。 */
export function shouldAutoAcquireLock(input: {
  canEdit: boolean;
  held: boolean;
  loading: boolean;
  lockLost: boolean;
}): boolean {
  return input.canEdit && !input.held && !input.loading && !input.lockLost;
}

/** 目录操作不能与首次正文加载/自动取锁争用。读取失败时保持不可写；
 * 自动取锁被拒后无需反复尝试，仍由真实项目权限和目录门禁决定能否准备来源。 */
export function directoryPreparationPending(input: {
  chapterLoaded: boolean;
  canEdit: boolean;
  held: boolean;
  loading: boolean;
  lockLost: boolean;
  autoAcquireAttempted: boolean;
}): boolean {
  return !input.chapterLoaded || input.loading ||
    (!input.autoAcquireAttempted && shouldAutoAcquireLock(input));
}

/** 失锁冻结提示文案（与页面提示、恢复按钮配套）。 */
export const LOCK_LOST_NOTICE = '当前章节已在另一窗口接管，编辑已暂停。';

export const RESUME_ACTION_LABEL = '重新接管并加载最新草稿';

/** 恢复编辑时的草稿决策：服务端草稿更新或内容不同 → 一律加载服务端最新版本，
 * 绝不把本地过时正文配上新草稿序号自动保存覆盖掉服务端草稿；完全一致才保留本地。 */
export function planResumeRecovery(input: {
  localSequence: number;
  localContent: string;
  serverDraftSequence: number | null;
  serverDraftContent: string | null;
  serverContent: string;
}): { action: 'load-server' | 'keep-local'; content: string; sequence: number } {
  const serverContent = input.serverDraftContent ?? input.serverContent;
  const serverSequence = input.serverDraftSequence ?? 0;
  const serverIsNewer = serverSequence > input.localSequence;
  const contentDiffers = serverContent !== input.localContent;
  if (serverIsNewer || contentDiffers) {
    return { action: 'load-server', content: serverContent, sequence: serverSequence };
  }
  return { action: 'keep-local', content: input.localContent, sequence: input.localSequence };
}

/** 恢复编辑的完整同步计划：planResumeRecovery 只决定编辑区正文，本函数额外统一裁决
 * 章节版本/草稿序号同步、来源指纹来源与过期草稿处置——
 * 无论保留本地还是加载服务端，章节状态都必须同步到服务端最新 revision 与最新草稿序号。 */
export function planResumeSync(input: {
  localSequence: number;
  localContent: string;
  revision: number;
  content: string;
  draft: { sequence: number; content: string; base_revision: number; input_fingerprint?: string | null } | null;
}): {
  action: 'load-server' | 'keep-local';
  content: string;
  sequence: number;
  fingerprintSource: 'draft' | 'project';
  draftFingerprint: string | null;
  staleDraft: boolean;
} {
  const draft = input.draft ?? null;
  const staleDraft = !!draft && draft.base_revision !== input.revision;
  const draftValid = !!draft && !staleDraft;
  // 过期草稿绝不参与正文抉择：只看正式正文，过期草稿走既有「核对并恢复」入口。
  const decision = planResumeRecovery({
    localSequence: input.localSequence,
    localContent: input.localContent,
    serverDraftSequence: draftValid ? draft!.sequence : null,
    serverDraftContent: draftValid ? draft!.content : null,
    serverContent: input.content,
  });
  return {
    action: decision.action,
    content: decision.content,
    // 始终同步到服务端最新草稿序号（无草稿时保留本地计数），绝不沿用过期序号。
    sequence: draft ? draft.sequence : input.localSequence,
    // 采用有效草稿正文时用该草稿的来源指纹；加载正式正文（或无草稿）时刷新项目最新指纹。
    fingerprintSource: draftValid ? 'draft' : 'project',
    draftFingerprint: draftValid ? (draft!.input_fingerprint ?? null) : null,
    staleDraft,
  };
}
