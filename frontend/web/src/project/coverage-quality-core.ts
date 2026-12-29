// 为什么有这个文件：覆盖视图三栏红线台的纯推导逻辑，以及章节重生成流式进度/反馈的共享构造。
// 它解决什么问题：任务级告警只在红线台按根因聚合展示；覆盖行不再从 response_tasks 或 technical_verify 复制任务告警。

import type { RedlineBoard, RedlineBoardCategory, RedlineBoardGroup, RedlineBoardSection } from '../shared/types.ts';

export const REDLINE_CATEGORY_ORDER = ['technical_redline', 'numeric_conflict', 'manual_completion'] as const;
export const REDLINE_CATEGORY_TITLES: Record<string, string> = {
  technical_redline: '技术废标红线 / 负偏离阻断',
  numeric_conflict: '跨章核心数值冲突',
  manual_completion: '人工补录与商务拍板',
};
export const REDLINE_CATEGORY_COLORS: Record<string, string> = {
  technical_redline: 'red',
  numeric_conflict: 'orange',
  manual_completion: 'gold',
};

export type RedlineCounts = { items: number; groups: number; byCategory: Record<string, number> };

function categoryRows(board: RedlineBoard | null | undefined): RedlineBoardCategory[] {
  const categories = board?.categories ?? {};
  const ordered = (board?.category_order?.length ? board.category_order : REDLINE_CATEGORY_ORDER)
    .map(key => categories[key])
    .filter((item): item is RedlineBoardCategory => !!item);
  const known = new Set(ordered.map(item => item.key));
  // 后端新增未知类别时前端不丢数据：追加在固定三栏之后，标题退回机器键。
  for (const [key, item] of Object.entries(categories)) {
    if (!known.has(key) && item) ordered.push({ ...item, title: item.title || key });
  }
  return ordered;
}

export function redlineCategories(board: RedlineBoard | null | undefined): RedlineBoardCategory[] {
  const rows = categoryRows(board);
  if (rows.length) return rows;
  return REDLINE_CATEGORY_ORDER.map(key => ({ key, title: REDLINE_CATEGORY_TITLES[key], count: 0, group_count: 0, groups: [] }));
}

export function redlineCounts(board: RedlineBoard | null | undefined): RedlineCounts {
  const rows = redlineCategories(board);
  const byCategory = Object.fromEntries(rows.map(item => [item.key, item.count ?? 0]));
  const groups = board?.total_groups ?? rows.reduce((sum, item) => sum + (item.group_count ?? item.groups?.length ?? 0), 0);
  const items = board?.total_items ?? rows.reduce((sum, item) => sum + (item.count ?? 0), 0);
  return { items, groups, byCategory };
}

export function redlineOverview(board: RedlineBoard | null | undefined): { tone: 'success' | 'warning' | 'neutral'; text: string } {
  if (!board) return { tone: 'neutral', text: '红线台尚未生成，先完成正文生成。' };
  const counts = redlineCounts(board);
  if (!counts.items) return { tone: 'success', text: '三栏红线台当前无未闭环事项' };
  return { tone: 'warning', text: `${counts.items} 项红线或缺口 · 聚合为 ${counts.groups} 组` };
}

export function redlineSectionLabel(section: RedlineBoardSection | undefined): string {
  if (!section) return '全卷';
  return [section.number, section.title].filter(Boolean).join(' ') || section.key || '全卷';
}

export function redlineGroupSections(group: RedlineBoardGroup, limit = 3): { shown: RedlineBoardSection[]; rest: number } {
  const sections = group.sections ?? [];
  return { shown: sections.slice(0, limit), rest: Math.max(0, sections.length - limit) };
}

export function redlineRootCauseLabel(code: string | undefined): string {
  const labels: Record<string, string> = {
    redline_unaddressed: '红线未响应',
    negative_deviation: '负偏离阻断',
    redline_conflict: '红线口径冲突',
    cross_section_numeric_conflict: '跨章数值冲突',
    placeholder_gap: '人工补录',
    commitment_t2_pending: '商务拍板',
    dataset_empty: '旧检索缺口',
    rag_local_registry: '知识库同步待核',
    rag_no_eligible: '适用依据缺失',
    rag_no_hits: '知识检索无结果',
    rag_retrieval_failed: '知识检索异常',
    fact_sheet_conflict: '事实表冲突',
    internal_response_target: '内部响应目标',
    staffing_numeric_conflict: '人数口径冲突',
    scoring_response_gap: '评分点未落实',
    scoring_phrase_missing: '评分要素缺失',
    scoring_visual_buried: '评分要素埋没',
    form_compliance_invalid: '形式合规缺口',
    form_seal_packaging: '签章与封装提醒',
    vague_commitment: '空泛承诺',
    unregistered_stack: '未登记技术栈',
    clause_reference_mismatch: '条款引用错配',
    internal_reference_leak: '内部资料泄露',
    foreign_entity_residue: '外项目实体残留',
    unverified_claim: '佐证待复核',
    content_missing: '正文缺失',
    verify_warning: '核验警示',
    verify_warning_unavailable: '核验链路待复核',
  };
  if (!code) return '待处理';
  if (code.startsWith('evidence_gate.')) return '证据门禁';
  return labels[code] ?? code;
}

export type BatchStreamProgress = { total: number; completed: number; failed: number };
export function emptyBatchProgress(count: number): BatchStreamProgress { return { total: count, completed: 0, failed: 0 }; }
export function reduceBatchProgress(progress: BatchStreamProgress, event: Record<string, unknown>): BatchStreamProgress {
  if (event.event === 'sections.fanout' && Array.isArray(event.section_ids)) return { ...progress, total: event.section_ids.length || progress.total };
  if (event.event === 'section.done') return { ...progress, completed: progress.completed + 1 };
  if (event.event === 'section.failed' || event.event === 'section.cancelled') return { ...progress, failed: progress.failed + 1 };
  return progress;
}

export function sectionStreamRequestBody(sectionKeys: string[]): Record<string, unknown> {
  const keys = [...new Set(sectionKeys.map(key => key.trim()).filter(Boolean))];
  if (keys.length === 1) return { section: keys[0] };
  return keys.length > 1 ? { sections: keys } : {};
}

export type RegenerationOutcome = 'done' | 'failed' | 'skipped';
export type RegenerationFeedback = {
  key: string;
  failed: boolean;
  generated: boolean;
  message: string;
};

/** 重新生成反馈只陈述生成事实；风险是否消除以刷新后的红线台为准，避免复活质量 8 条口径。 */
export function buildRegenerationFeedback(
  sectionKeys: string[],
  failures: Record<string, string> | string = {},
  outcomes: Record<string, RegenerationOutcome> = {},
): RegenerationFeedback[] {
  return [...new Set(sectionKeys.map(key => key.trim()).filter(Boolean))].map(key => {
    const failureMessage = typeof failures === 'string' ? failures : (failures[key] || '');
    const outcome = outcomes[key] ?? 'skipped';
    const failed = !!failureMessage || outcome === 'failed';
    const generated = !failed && outcome === 'done';
    const message = failed
      ? `本节重新生成失败：${failureMessage || '服务端返回失败终态'}`
      : !generated
        ? '本节未被服务端确认为重新生成目标，或未收到完成事件，未生成新正文'
        : '本节已重新生成；请按刷新后的红线台继续核对剩余风险';
    return { key, failed, generated, message };
  });
}
