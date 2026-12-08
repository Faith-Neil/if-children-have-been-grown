// 为什么有这个文件：编辑锁写入路径撞锁（409/423）时的接管决策，从 EditorPage 抽出以便独立测试。
// 它解决什么问题：撞锁时绝不依赖页面里可能过期的持锁人快照——必须先读取服务端最新锁状态再决策：
// 锁已释放（他人释放/租约到期）→ 直接重试普通取锁；持锁人是本人另一会话 → 用「同一账号回到本节」自动接管；
// 持锁人是他人 → 原样报错，由用户显式填写理由接管。

export type TakeoverPlan = 'plain' | 'same-account' | 'foreign';

export interface LockSnapshot {
  owner_id?: string | null;
  expires_at?: number | string | null;
}

function expirySeconds(value: number | string | null | undefined): number {
  if (typeof value === 'number') return value;
  if (typeof value === 'string' && value) {
    const parsed = Date.parse(value);
    return Number.isFinite(parsed) ? parsed / 1000 : NaN;
  }
  return NaN;
}

// 决策纯函数：freshLock 为服务端刚拉取的实时锁状态（null/undefined 表示无锁）。
// expires_at 为 Unix 秒；已过期视同无锁。无法解析过期时间时保守按持有处理（后端会做最终裁决）。
export function resolveTakeoverPlan(freshLock: LockSnapshot | null | undefined, userId: string | null | undefined, nowSeconds?: number): TakeoverPlan {
  if (!freshLock || !freshLock.owner_id) return 'plain';
  const expires = expirySeconds(freshLock.expires_at);
  if (Number.isFinite(expires) && nowSeconds !== undefined && expires <= nowSeconds) return 'plain';
  return freshLock.owner_id === userId ? 'same-account' : 'foreign';
}

export const SAME_ACCOUNT_REASON = '同一账号回到本节';

/** 页面初次自动取锁的预决策：快照已显示锁属于同一账号时直接带接管理由，
 * 避免先发一次必然 409 的普通取锁再在异常路径补救；快照无锁、过期或属于他人时仍按普通取锁，
 * 服务端始终是最终仲裁者。 */
export function initialLockAcquireReason(lock: LockSnapshot | null | undefined, userId: string | null | undefined, nowSeconds?: number): string | null {
  return resolveTakeoverPlan(lock, userId, nowSeconds) === 'same-account' ? SAME_ACCOUNT_REASON : null;
}

// 撞锁错误是否值得进入刷新重判流程：409 接管需理由 / 423 锁被持有。
export function isLockConflict(error: unknown): boolean {
  const code = (error as { code?: string } | null)?.code ?? '';
  return code === 'TAKEOVER_REASON_REQUIRED' || code === 'LOCK_HELD';
}
