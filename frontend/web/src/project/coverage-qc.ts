// 为什么有这个文件：把覆盖视图的三类聚焦、问题判定和按章聚合并成纯函数。
// 它解决什么问题：页面、编辑台导出引导和单元测试使用同一套质检口径，不再逐行重复判断。

import type { CoverageRow } from '../shared/types.ts';
import { coverageState, effectiveResponseType } from './coverage-live.ts';

export type CoverageFocus = 'issues' | 'scoring' | 'all';

export type CoverageChapterGroup = {
  key: string;
  taskId: string;
  outlineNumber: string;
  outlineTitle: string;
  rows: CoverageRow[];
  issueRows: CoverageRow[];
  warnings: string[];
  negativeCount: number;
  failedCount: number;
  rejectionPendingCount: number;
  confirmPendingCount: number;
  respondedCount: number;
  confirmed: boolean;
  maxScore: number | null;
};

const REJECTION_REVIEW = '废标约束待核';

export function rowVerifyWarnings(row: Pick<CoverageRow, 'verify_warnings'>): string[] {
  return Array.from(new Set((row.verify_warnings ?? []).filter(Boolean)));
}

export function rejectionPending(row: CoverageRow): boolean {
  const reasons = row.confirm_reasons ?? [];
  if (reasons.includes(REJECTION_REVIEW)) return true;
  return row.is_rejection_criterion === true && coverageState(row) === 'responded' && row.response_status !== 'confirmed';
}

export function rowAttentionReasons(row: CoverageRow): string[] {
  const reasons: string[] = [];
  if (effectiveResponseType(row) === 'deviate') reasons.push('负偏离');
  if (coverageState(row) === 'failed') reasons.push('生成失败');
  if (rejectionPending(row)) reasons.push('废标待核');
  if (rowVerifyWarnings(row).length > 0) reasons.push('核验警示');
  return reasons;
}

export function rowNeedsAttention(row: CoverageRow): boolean {
  return rowAttentionReasons(row).length > 0;
}

export function coverageIssueRows(rows: CoverageRow[]): CoverageRow[] {
  return rows.filter(rowNeedsAttention);
}

export function rowsForFocus(rows: CoverageRow[], focus: CoverageFocus): CoverageRow[] {
  if (focus === 'issues') return coverageIssueRows(rows);
  if (focus === 'scoring') {
    return rows
      .filter(row => row.kind === 'scoring' || row.score != null || row.score_item)
      .slice()
      .sort((a, b) => (b.score ?? -1) - (a.score ?? -1) || a.text.localeCompare(b.text, 'zh-CN'));
  }
  return rows;
}

function stateRank(row: CoverageRow): number {
  const state = coverageState(row);
  if (state === 'failed') return 4;
  if (state === 'generating') return 3;
  if (state === 'pending') return 2;
  return row.response_status === 'confirmed' ? 0 : 1;
}

function qualityRiskRank(row: CoverageRow): number {
  if (coverageState(row) === 'failed') return 4;
  if (effectiveResponseType(row) === 'deviate') return 3;
  if (rejectionPending(row)) return 2;
  if (rowVerifyWarnings(row).length > 0) return 1;
  return 0;
}

export function groupCoverageRows(rows: CoverageRow[]): CoverageChapterGroup[] {
  const groups = new Map<string, CoverageChapterGroup>();
  for (const row of rows) {
    const key = row.task_id || `unassigned:${row.outline_number || ''}:${row.outline_title || '未挂目录'}`;
    let group = groups.get(key);
    if (!group) {
      group = {
        key,
        taskId: row.task_id || '',
        outlineNumber: row.outline_number || '',
        outlineTitle: row.outline_title || '未挂目录',
        rows: [],
        issueRows: [],
        warnings: [],
        negativeCount: 0,
        failedCount: 0,
        rejectionPendingCount: 0,
        confirmPendingCount: 0,
        respondedCount: 0,
        confirmed: true,
        maxScore: null,
      };
      groups.set(key, group);
    }
    group.rows.push(row);
    if (rowNeedsAttention(row)) group.issueRows.push(row);
    for (const warning of rowVerifyWarnings(row)) {
      if (!group.warnings.includes(warning)) group.warnings.push(warning);
    }
    if (effectiveResponseType(row) === 'deviate') group.negativeCount += 1;
    if (coverageState(row) === 'failed') group.failedCount += 1;
    if (rejectionPending(row)) group.rejectionPendingCount += 1;
    if ((row.confirm_reasons ?? []).length > 0) group.confirmPendingCount += 1;
    if (coverageState(row) === 'responded') group.respondedCount += 1;
    if (row.response_status !== 'confirmed') group.confirmed = false;
    if (row.score != null && (group.maxScore == null || row.score > group.maxScore)) group.maxScore = row.score;
  }
  return Array.from(groups.values()).sort((a, b) => {
    const aRisk = Math.max(...a.rows.map(qualityRiskRank));
    const bRisk = Math.max(...b.rows.map(qualityRiskRank));
    if (aRisk !== bRisk) return bRisk - aRisk;
    const aState = Math.max(...a.rows.map(stateRank));
    const bState = Math.max(...b.rows.map(stateRank));
    if (aState !== bState) return bState - aState;
    return a.outlineNumber.localeCompare(b.outlineNumber, 'zh-CN', { numeric: true }) || a.outlineTitle.localeCompare(b.outlineTitle, 'zh-CN');
  });
}

export function coverageQcCounts(rows: CoverageRow[]) {
  const issues = coverageIssueRows(rows);
  const scoring = rowsForFocus(rows, 'scoring');
  return {
    total: rows.length,
    issues: issues.length,
    issueChapters: new Set(issues.map(row => row.task_id || row.outline_title || '未挂目录')).size,
    scoring: scoring.length,
    highScore: scoring.filter(row => (row.score ?? 0) >= 10).length,
  };
}

const FOCUS_KEY_PREFIX = 'icg.coverage-focus.';

export function storeCoverageFocus(projectId: string, focus: CoverageFocus): void {
  try {
    window.sessionStorage.setItem(`${FOCUS_KEY_PREFIX}${projectId}`, focus);
  } catch {
    // sessionStorage 不可用时退化为默认视图，不影响导航。
  }
}

export function consumeCoverageFocus(projectId: string): CoverageFocus | null {
  try {
    const key = `${FOCUS_KEY_PREFIX}${projectId}`;
    const value = window.sessionStorage.getItem(key);
    if (value === 'issues' || value === 'scoring' || value === 'all') {
      window.sessionStorage.removeItem(key);
      return value;
    }
  } catch {
    // 同上：存储不可用时使用默认视图。
  }
  return null;
}
