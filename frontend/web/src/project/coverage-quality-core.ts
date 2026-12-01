// 为什么有这个文件：覆盖视图内嵌质量 8 条核对控制台的纯推导逻辑。
// 它解决什么问题：统一 pending/passing/warning 口径、章节命中归并、核验警示兜底提取与批量重生成请求构造。

import type { CoverageRow, TechnicalQuality, TechnicalQualityHit, TechnicalQualityRule } from '../shared/types.ts';

export const QUALITY_RULE_TOTAL = 8;

export type QualityCounts = { total: number; covered: number; passed: number; warning: number; pending: number };

export function qualityRuleStatus(rule: TechnicalQualityRule): 'passed' | 'warning' | 'pending' {
  if (rule.status === 'passed' || rule.status === 'warning' || rule.status === 'pending') return rule.status;
  if (rule.passed) return 'passed';
  if (rule.checked === false) return 'pending';
  return 'warning';
}

export function qualityCounts(quality: TechnicalQuality | null | undefined): QualityCounts {
  const rules = quality?.rules ?? [];
  const derivedTotal = rules.length || QUALITY_RULE_TOTAL;
  const covered = quality?.covered_count ?? rules.filter(rule => qualityRuleStatus(rule) !== 'pending').length;
  const passed = quality?.passed_count ?? rules.filter(rule => qualityRuleStatus(rule) === 'passed').length;
  const warning = quality?.warning_count ?? rules.filter(rule => qualityRuleStatus(rule) === 'warning').length;
  return { total: quality?.total_count ?? derivedTotal, covered, passed, warning, pending: Math.max(0, (quality?.total_count ?? derivedTotal) - covered) };
}

export function qualityOverview(quality: TechnicalQuality | null | undefined): { tone: 'success' | 'warning' | 'neutral'; text: string } {
  if (!quality) return { tone: 'neutral', text: '质量核对尚未生成，先完成正文生成。' };
  const counts = qualityCounts(quality);
  if (counts.warning === 0 && counts.covered >= counts.total) return { tone: 'success', text: `质量核对已通过 ${counts.passed}/${counts.total} 条` };
  if (counts.warning > 0) return { tone: 'warning', text: `已覆盖 ${counts.covered}/${counts.total} 条 · ${counts.warning} 条警示` };
  return { tone: 'neutral', text: `质量核对已覆盖 ${counts.covered}/${counts.total} 条` };
}

export function hitSectionKey(hit: Pick<TechnicalQualityHit, 'task_id' | 'section_key'>): string {
  return (hit.section_key || hit.task_id || '').trim();
}

export function canRegenerateQualityHit(hit: Pick<TechnicalQualityHit, 'task_id' | 'section_key'>): boolean {
  return !!hitSectionKey(hit);
}

export function qualityHitKey(rule: TechnicalQualityRule, hit: TechnicalQualityHit): string {
  return `${rule.id}:${hit.task_id}:${hit.outline_number}:${hit.outline_title}`;
}

export function qualityHitsForSection(quality: TechnicalQuality | null | undefined, sectionKey: string): Array<{ rule: TechnicalQualityRule; hit: TechnicalQualityHit }> {
  const wanted = sectionKey.trim();
  if (!wanted) return [];
  const result: Array<{ rule: TechnicalQualityRule; hit: TechnicalQualityHit }> = [];
  for (const rule of quality?.rules ?? []) {
    for (const hit of rule.affected_sections ?? []) {
      if (hitSectionKey(hit) === wanted) result.push({ rule, hit });
    }
  }
  return result;
}

function readWarnings(value: unknown): string[] {
  if (!value || typeof value !== 'object') return [];
  const warnings = (value as Record<string, unknown>).verify_warnings;
  return Array.isArray(warnings) ? warnings.filter((item): item is string => typeof item === 'string' && !!item.trim()) : [];
}

function responseTaskMap(responseTasks: unknown): Map<string, Record<string, unknown>> {
  const result = new Map<string, Record<string, unknown>>();
  if (Array.isArray(responseTasks)) {
    for (const item of responseTasks) {
      if (item && typeof item === 'object') {
        const key = String((item as Record<string, unknown>).task_id ?? '').trim();
        if (key) result.set(key, item as Record<string, unknown>);
      }
    }
  } else if (responseTasks && typeof responseTasks === 'object') {
    for (const [key, item] of Object.entries(responseTasks as Record<string, unknown>)) {
      if (item && typeof item === 'object') result.set(key, item as Record<string, unknown>);
    }
  }
  return result;
}

function verifySectionMap(technicalVerify: unknown): Map<string, string[]> {
  const result = new Map<string, string[]>();
  if (!technicalVerify || typeof technicalVerify !== 'object') return result;
  const sections = (technicalVerify as Record<string, unknown>).sections;
  const entries: Array<[string, unknown]> = Array.isArray(sections)
    ? sections.flatMap(item => item && typeof item === 'object' ? [[String((item as Record<string, unknown>).task_id ?? ''), item]] as Array<[string, unknown]> : [])
    : sections && typeof sections === 'object' ? Object.entries(sections as Record<string, unknown>) : [];
  for (const [key, item] of entries) {
    if (!key) continue;
    const warnings = readWarnings(item);
    if (warnings.length) result.set(key, warnings);
  }
  return result;
}

/** 覆盖行优先读自身 verify_warnings；旧契约漏字段时再从 response_tasks / technical_verify 按 task_id 兜底回填。 */
export function rowsWithDerivedWarnings(rows: CoverageRow[], responseTasks: unknown, technicalVerify: unknown): CoverageRow[] {
  const tasks = responseTaskMap(responseTasks);
  const sections = verifySectionMap(technicalVerify);
  return rows.map(row => {
    if (Array.isArray(row.verify_warnings) && row.verify_warnings.length) return row;
    const key = (row.task_id || '').trim();
    const warnings = readWarnings(tasks.get(key)).concat(sections.get(key) ?? []);
    return warnings.length ? { ...row, verify_warnings: [...new Set(warnings)] } : row;
  });
}

export function qualityInstruction(rule: TechnicalQualityRule, hit: TechnicalQualityHit): string {
  const hint = (hit.rewrite_hint || rule.suggestion || '').trim();
  const reason = (hit.reason || rule.detail || rule.name).trim();
  return `针对质量核对「${rule.name}」调整本节正文：${reason}${hint ? `。修改方向：${hint}` : ''}。不得新增未经招标要求或事实支持的承诺。`;
}

export function sectionStreamRequestBody(sectionKeys: string[]): Record<string, unknown> {
  const keys = [...new Set(sectionKeys.map(key => key.trim()).filter(Boolean))];
  if (keys.length === 1) return { section: keys[0] };
  return keys.length > 1 ? { sections: keys } : {};
}

export type BatchStreamProgress = { total: number; completed: number; failed: number };
export function emptyBatchProgress(count: number): BatchStreamProgress { return { total: count, completed: 0, failed: 0 }; }
export function reduceBatchProgress(progress: BatchStreamProgress, event: Record<string, unknown>): BatchStreamProgress {
  if (event.event === 'sections.fanout' && Array.isArray(event.section_ids)) return { ...progress, total: event.section_ids.length || progress.total };
  if (event.event === 'section.done') return { ...progress, completed: progress.completed + 1 };
  if (event.event === 'section.failed' || event.event === 'section.cancelled') return { ...progress, failed: progress.failed + 1 };
  return progress;
}

export type RegenerationOutcome = 'done' | 'failed' | 'skipped';
export type RegenerationFeedback = {
  key: string;
  beforeWarnings: number;
  afterWarnings: number;
  failed: boolean;
  generated: boolean;
  message: string;
};

/** 对比重生成前后的质量命中数，生成覆盖视图需要展示的复检结论。 */
export function buildRegenerationFeedback(
  sectionKeys: string[],
  beforeQuality: TechnicalQuality | null | undefined,
  afterQuality: TechnicalQuality | null | undefined,
  failures: Record<string, string> | string = {},
  outcomes: Record<string, RegenerationOutcome> = {},
): RegenerationFeedback[] {
  return [...new Set(sectionKeys.map(key => key.trim()).filter(Boolean))].map(key => {
    const beforeWarnings = qualityHitsForSection(beforeQuality, key).length;
    const afterWarnings = qualityHitsForSection(afterQuality, key).length;
    const failureMessage = typeof failures === 'string' ? failures : (failures[key] || '');
    const outcome = outcomes[key] ?? 'skipped';
    const failed = !!failureMessage || outcome === 'failed';
    const generated = !failed && outcome === 'done';
    const message = failed
      ? `本节重新生成失败：${failureMessage || '服务端返回失败终态'}`
      : !generated
        ? '本节未被服务端确认为重新生成目标，或未收到完成事件，未生成新正文'
        : afterWarnings === 0
          ? '本节已重新生成并完成复检：警示已消除'
          : `本节已重新生成并完成复检：仍余 ${afterWarnings} 项警示`;
    return { key, beforeWarnings, afterWarnings, failed, generated, message };
  });
}
