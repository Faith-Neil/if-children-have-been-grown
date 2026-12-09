// 为什么有这个文件：把 ISSUE-076 确认目录 409 分支与未挂载池排序抽成纯逻辑。
// 它解决什么问题：EditorPage 只负责交互，关键判断可在 node:test 中确定性验证。
import type { UnassignedRequirementItem } from '../shared/types.ts';

export type PlanConfirmErrorLike = {
  status?: number;
  code?: string;
  details?: Record<string, unknown> | undefined;
};

export function isScoringExtractMissing(error: unknown): boolean {
  const err = error as PlanConfirmErrorLike;
  return err?.status === 409 && err?.code === 'SCORING_EXTRACT_MISSING';
}

export function userRemovedRequirementIds(error: unknown): string[] {
  const err = error as PlanConfirmErrorLike;
  if (err?.status !== 409) return [];
  const raw = err.details?.user_removed_requirement_ids;
  return Array.isArray(raw) ? raw.map(String).filter(Boolean) : [];
}

export function withAcknowledgeScoringMissing<T extends Record<string, unknown>>(payload: T): T & { acknowledge_scoring_missing: true } {
  return { ...payload, acknowledge_scoring_missing: true };
}

export function sortUnassignedPool<T extends Pick<UnassignedRequirementItem, 'pool_origin'>>(items: T[]): T[] {
  return items
    .map((item, index) => ({ item, index }))
    .sort((left, right) => {
      const removed = Number(right.item.pool_origin === 'user_removed') - Number(left.item.pool_origin === 'user_removed');
      return removed || left.index - right.index;
    })
    .map(entry => entry.item);
}
