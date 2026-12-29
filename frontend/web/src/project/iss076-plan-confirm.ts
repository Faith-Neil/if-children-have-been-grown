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

/** 评分抽取缺失可能是部分商务/报价行，不能再向用户声称没有技术评分项。 */
export function scoringMissingNotice(error: unknown): string {
  const details = (error as PlanConfirmErrorLike | undefined)?.details;
  const object = (value: unknown): Record<string, unknown> | null => value && typeof value === 'object' && !Array.isArray(value)
    ? value as Record<string, unknown> : null;
  const list = (value: unknown): Record<string, unknown>[] => Array.isArray(value)
    ? value.map(object).filter((item): item is Record<string, unknown> => item !== null) : [];
  const audit = object(details?.scoring_extract_audit);
  const summary: string[] = [];
  let catalogSummary = '';
  const files = object(object(details?.scoring_catalog_audit)?.files);
  if (files) {
    let unresolved = 0, mismatched = 0, conflicts = 0;
    const pages = new Set<number>();
    const examples: string[] = [];
    const volumeLabels: Record<string, string> = { technical: '技术分', business: '商务分', price: '报价分', all: '总分' };
    const number = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value) && value >= 0;
    const addPage = (value: unknown) => { if (number(value) && Number.isInteger(value) && value > 0) pages.add(value); };
    for (const entry of Object.values(files)) {
      const file = object(entry);
      if (!file) continue;
      const rows = list(file.unresolved_rows), mismatches = list(file.score_mismatches);
      unresolved += rows.length; mismatched += mismatches.length; conflicts += list(file.conflicts).length;
      rows.forEach(row => addPage(row.page));
      for (const mismatch of mismatches) {
        const label = typeof mismatch.volume === 'string' ? volumeLabels[mismatch.volume] : undefined;
        const declared = Array.isArray(mismatch.declared) ? mismatch.declared.filter(number) : [];
        if (label && declared.length && number(mismatch.observed) && examples.length < 3) {
          examples.push(`${label}原表 ${declared.slice(0, 3).join('/') }、已识别 ${mismatch.observed}`);
        }
        list(file.declared_totals).filter(total => total.volume === mismatch.volume).forEach(total => addPage(total.page));
      }
    }
    if (unresolved || mismatched || conflicts) {
      if (unresolved) summary.push(`待核对评分行 ${unresolved} 条`);
      if (mismatched) summary.push(`分值合计不一致 ${mismatched} 处`);
      if (conflicts) summary.push(`评分候选冲突 ${conflicts} 处`);
      const shownPages = [...pages].sort((a, b) => a - b);
      catalogSummary = (examples.length ? examples.join('；') + '。' : '')
        + (shownPages.length ? `请检查各文件原表第 ${shownPages.slice(0, 5).join('、')} 页${shownPages.length > 5 ? '等' : ''}。` : '');
    }
  }
  if (!summary.length && audit) {
    for (const [key, label] of [['table_rows', '候选评分表行'], ['scoring_rows', '已提取评分行']] as const) {
      const value = audit[key];
      if (typeof value === 'number' && Number.isInteger(value) && value >= 0) summary.push(`${label} ${value} 条`);
    }
  }
  return '部分评分行或分值尚未完成核对。' + (summary.length ? `${summary.join('，')}。` : '') + catalogSummary
    + '请核对招标原表后再继续内部目录；正式递交稿仍需完整评分检查。';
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
