// 为什么有这个文件：覆盖视图在技术卷生成会话中按 task.patched 实时更新行状态。
// 它解决什么问题：行状态不必等整卷写完再刷新；同一补丁重放多次结果不变，已结束的节不会被迟到的「生成中」改回去。

import type { CoverageRag, CoverageRow } from '../shared/types.ts';

export type GenerationStatus = 'pending' | 'generating' | 'generated' | 'failed';
export type ResponseType = NonNullable<CoverageRow['response_type']>;
export type CoverageState = 'pending' | 'generating' | 'responded' | 'failed';

export type TaskPatch = {
  generation_status?: GenerationStatus;
  response_status?: string;
  response_types?: Record<string, ResponseType>;
  rag?: CoverageRag;
  failure_reason?: string;
};
export type TaskPatched = TaskPatch & { task_id: string; generation_status: GenerationStatus };
export type CoveragePatches = Readonly<Record<string, TaskPatch>>;

export function effectiveResponseType(row: Pick<CoverageRow, 'response_type' | 'effective_response_type'>): ResponseType | null {
  return row.effective_response_type ?? row.response_type ?? null;
}

export function responseTypeSourceLabel(source: CoverageRow['response_type_source'] | string | null | undefined): string {
  if (source === 'manual') return '人工';
  if (source === 'derived') return '派生';
  if (!source || source === 'none') return '';
  // 未知枚举不阻断页面；按系统派生来源兜底展示。
  return '派生';
}

const DEVIATION_LABEL: Record<ResponseType, string> = {
  comply: '无偏离',
  exceed: '正偏离',
  deviate: '负偏离',
  not_applicable: '',
  pending_review: '待核',
};

const STATE_LABEL: Record<CoverageState, string> = {
  pending: '未响应',
  generating: '生成中',
  responded: '已响应',
  failed: '生成失败',
};

/** 同一会话里生成状态只前进不后退：重放的「生成中」不会盖掉已写完或失败的节。 */
const RANK: Record<GenerationStatus, number> = { pending: 0, generating: 1, generated: 2, failed: 2 };
const RESPONDED: ReadonlySet<string> = new Set(['generated', 'needs_confirm', 'confirmed']);

function isGenerationStatus(value: unknown): value is GenerationStatus {
  return typeof value === 'string' && value in RANK;
}

function isRag(value: unknown): value is CoverageRag {
  if (typeof value !== 'object' || value === null) return false;
  const status = (value as { status?: unknown }).status;
  return status === 'hit' || status === 'empty' || status === 'skipped' || status === 'failed';
}

function isResponseType(value: unknown): value is ResponseType {
  return typeof value === 'string' && value in DEVIATION_LABEL;
}

export function coverageState(row: Pick<CoverageRow, 'generation_status' | 'response_status'>): CoverageState {
  if (row.generation_status === 'failed') return 'failed';
  if (row.generation_status === 'generating') return 'generating';
  if (row.generation_status === 'generated' || RESPONDED.has(row.response_status)) return 'responded';
  return 'pending';
}

export function coverageLabel(row: Pick<CoverageRow, 'generation_status' | 'response_status' | 'response_type' | 'effective_response_type'>): string {
  const state = coverageState(row);
  const type = effectiveResponseType(row);
  const deviation = type ? DEVIATION_LABEL[type] : '';
  return state === 'responded' && deviation ? `已响应(${deviation})` : STATE_LABEL[state];
}

/** 事件 JSON 在边界收成任务补丁；不是 task.patched 或缺字段时丢弃。 */
export function parseTaskPatched(raw: unknown): TaskPatched | null {
  if (typeof raw !== 'object' || raw === null) return null;
  const record = raw as Record<string, unknown>;
  if (record.event !== 'task.patched' || typeof record.task_id !== 'string' || !record.task_id) return null;
  if (!isGenerationStatus(record.generation_status)) return null;
  const patch: TaskPatched = { task_id: record.task_id, generation_status: record.generation_status };
  if (typeof record.response_status === 'string') patch.response_status = record.response_status;
  if (typeof record.failure_reason === 'string') patch.failure_reason = record.failure_reason;
  if (isRag(record.rag)) patch.rag = record.rag;
  if (typeof record.response_types === 'object' && record.response_types !== null) {
    const types: Record<string, ResponseType> = {};
    for (const [id, value] of Object.entries(record.response_types)) {
      if (isResponseType(value)) types[id] = value;
    }
    patch.response_types = types;
  }
  return patch;
}

/** 合并一条任务补丁。结果与已有状态相同时返回原对象。 */
export function mergeTaskPatch(patches: CoveragePatches, event: TaskPatched): CoveragePatches {
  const previous = patches[event.task_id] ?? {};
  const current = previous.generation_status;
  if (current && RANK[event.generation_status] < RANK[current]) return patches;
  const next: TaskPatch = {
    ...previous,
    generation_status: event.generation_status,
    ...(event.response_status !== undefined ? { response_status: event.response_status } : {}),
    ...(event.rag ? { rag: event.rag } : {}),
    ...(event.failure_reason !== undefined ? { failure_reason: event.failure_reason } : {}),
    ...(event.response_types ? { response_types: { ...previous.response_types, ...event.response_types } } : {}),
  };
  const same = next.generation_status === previous.generation_status
    && next.response_status === previous.response_status
    && next.rag === previous.rag
    && next.failure_reason === previous.failure_reason
    && JSON.stringify(next.response_types) === JSON.stringify(previous.response_types);
  return same ? patches : { ...patches, [event.task_id]: next };
}

/** 把会话补丁叠到工作区行上。没有补丁的行原样返回。 */
export function patchRows(rows: CoverageRow[], patches: CoveragePatches): CoverageRow[] {
  if (Object.keys(patches).length === 0) return rows;
  return rows.map(row => {
    const patch = patches[row.task_id];
    if (!patch) return row;
    return {
      ...row,
      generation_status: patch.generation_status ?? row.generation_status,
      response_status: patch.response_status ?? row.response_status,
      response_type: patch.response_types?.[row.requirement_id] ?? row.response_type,
      effective_response_type: patch.response_types?.[row.requirement_id] ?? row.effective_response_type ?? row.response_type,
      rag: patch.rag ?? row.rag,
      failure_reason: patch.failure_reason ?? row.failure_reason,
      retryable: patch.generation_status === 'failed' || patch.generation_status === 'generated' ? true : row.retryable,
    };
  });
}

const RAG_LABEL: Record<CoverageRag['status'], string> = { hit: '有依据', empty: '无命中', skipped: '未检索', failed: '检索失败' };

/** 检索来源标签：与后端 dataset_kind 真相源对齐 —— materials/products/manuals/fault_cases 都是企业资料库族，
 * 只有 history 是历史标书、tender/空是本标切片；复数 materials 不得兜底错标成本标。 */
export function ragSourceLabel(kind: string | null | undefined): string {
  if (kind === 'history') return '历史标书';
  if (kind === 'products') return '资料库·产品';
  if (kind === 'manuals') return '资料库·手册';
  if (kind === 'fault_cases') return '资料库·故障案例';
  if (kind === 'materials' || kind === 'material') return '资料库';
  return '本标';
}

/** 检索列文案：历史 n · 资料 n（有四库细分命中时附 产/手/案）；没检索时给原因。 */
export function ragLabel(rag: CoverageRag | null | undefined): string {
  if (!rag) return '未检索';
  if (rag.status === 'hit' || rag.status === 'empty') {
    const parts: string[] = [];
    if (rag.product_hits) parts.push(`产${rag.product_hits}`);
    if (rag.manual_hits) parts.push(`手${rag.manual_hits}`);
    if (rag.fault_case_hits) parts.push(`案${rag.fault_case_hits}`);
    const detail = parts.length > 0 ? `(${parts.join('/')})` : '';
    return `历史 ${rag.history_hits} · 资料 ${rag.material_hits}${detail}`;
  }
  return rag.error ? `${RAG_LABEL[rag.status]}（${rag.error}）` : RAG_LABEL[rag.status];
}

/** 后端失败原因的白话转译：界面只告诉用户发生了什么、下一步怎么处理。 */
export function failureReasonLabel(reason: string | null | undefined): string {
  const code = String(reason || '').trim();
  const table: Record<string, string> = {
    filtered_empty: '知识库没有筛到可用依据，请先检查本项目招标文件或补充知识库资料',
    rule_fallback: '模型目录编排不可用，系统先按规则生成；请检查模型服务后重试',
    placeholder_dataset: '知识库数据集还是占位配置，请先到知识库管理完成真实数据集配置',
    model_unavailable: '模型服务暂时不可用，请检查模型配置后重试',
    timeout: '生成超时，请稍后重试或拆小本节范围',
  };
  return table[code] || (code ? '本节生成没有完成，请查看任务中心错误信息后重试' : '');
}

export function coverageStats(rows: CoverageRow[]) {
  const stats = { total: rows.length, rejection: 0, responded: 0, generating: 0, failed: 0, confirm: 0 };
  for (const row of rows) {
    if (row.is_rejection_criterion) stats.rejection += 1;
    if ((row.confirm_reasons ?? []).length) stats.confirm += 1;
    const state = coverageState(row);
    if (state !== 'pending') stats[state] += 1;
  }
  return stats;
}
