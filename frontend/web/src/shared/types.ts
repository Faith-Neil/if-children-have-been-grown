// 为什么有这个文件：把后台主链路的数据字段集中说明。
// 它解决什么问题：页面之间传递同一项目、条款、章节和检查状态。
import type { SystemRole } from './roles.ts';
import type { ParagraphKey } from '../editor/paragraph-keys.ts';

export type Volume = 'technical' | 'business';

export interface VolumeStatus {
  volume_id: Volume;
  project_id: string;
  is_finalized: boolean;
  finalized_by?: string | null;
  finalized_at?: string | null;
  unlocked_by?: string | null;
  unlocked_at?: string | null;
  unlock_reason?: string | null;
  cross_review?: CrossReview | null;
  pending_human_issues?: number;
}

export type CrossReviewStatus = 'none' | 'pending' | 'approved' | 'returned';
export interface CrossReview {
  status: CrossReviewStatus;
  stale: boolean;
  reviewer_id?: string | null;
  reviewer_name?: string | null;
  assigned_by?: string | null;
  assigned_at?: string | null;
  decided_at?: string | null;
  decision_note?: string;
  history?: { at: string; action: string; actor_id: string; note?: string; reviewer_id?: string }[];
}

export type HumanIssueStatus = 'pending_fix' | 'pending_human' | 'resolved' | 'human_handled' | 'rejected' | 'void';
export interface HumanIssue {
  id: string; number: string; chapter_id: string; volume: Volume; code: string; rule: string;
  source: 'rule' | 'model_review'; level: 'blocker' | 'warning' | 'hint'; severity: 'high' | 'medium' | 'low';
  status: HumanIssueStatus; route: 'auto_fix' | 'direct_human' | 'escalated_human';
  human_reason?: string | null; human_reason_label: string; paragraph_index: number | null; quote: string;
  message: string; suggestion: string; fix_count: number; loop_no: number;
  paragraph_text?: string;
  permissions: { resolve: boolean; reject: boolean; edit?: boolean };
}
export interface ChapterLoopState {
  chapter_id: string; loop_no: number; kind: string; status: 'generated_unchecked' | 'completed' | 'pending_human' | 'human_handled' | 'interrupted';
  status_label: string; stop_reason: string; stop_reason_label: string; max_rounds: number; rolled_back: boolean;
  started_at: string; stale: boolean; loop_count: number;
  started_by?: string | null; checked_revision?: number | null; result_revision?: number | null;
  meta?: ChapterLoopMeta;
  rounds: LoopRound[];
}
export interface LoopRound {
  round: number; found: number; new: number; resolved: number; modified_paragraphs: number[]; conclusion: string;
  codes?: string[]; fixes?: { paragraph_index: number; by: 'model' | 'rule'; codes: string[] }[];
}
export interface SummaryRelay {
  status: 'used' | 'missing' | 'not_applicable' | 'not_recorded'; chapter_id?: string; title?: string;
  summary?: string; message?: string; revision?: number;
}
export interface ChapterLoopMeta {
  task?: string; task_label?: string; model?: string | null; is_real_model?: boolean; model_config_id?: string | null;
  model_name?: string | null; fixer?: string; base_revision?: number | null; context_fingerprint?: string | null;
  inputs?: Partial<Record<'requirements' | 'evidence' | 'snippets' | 'facts' | 'omitted' | 'truncated', number>> & { critical?: boolean };
  summary_relay?: SummaryRelay;
  error?: { code: string; type?: string; message?: string; at?: string };
  retry_count?: number;
}
export interface ChapterLoopHistoryEntry {
  loop_no: number; kind: string; stop_reason: string; stop_reason_label?: string; rounds: LoopRound[]; rolled_back: boolean;
  started_at: string; started_by?: string | null; checked_revision?: number | null; result_revision?: number | null; meta?: ChapterLoopMeta;
}
export interface ChapterLoopRow {
  chapter_id: string; title: string; volume: Volume; number: number; chapter_revision: number; has_content: boolean;
  assignee_name?: string | null; volume_finalized: boolean; can_recheck: boolean; loop: ChapterLoopState | null;
  pending: number; resolved: number;
}
export interface ChapterLoopList {
  revision: number; project_id: string; volume: Volume | 'all';
  totals: Record<'chapters' | 'not_started' | 'generated_unchecked' | 'completed' | 'pending_human' | 'human_handled' | 'interrupted' | 'stale', number>;
  chapters: ChapterLoopRow[];
}
export interface ChapterLoopDetail {
  revision: number; chapter_id: string; title: string; volume: Volume; chapter_revision: number;
  loop: ChapterLoopState | null; history: ChapterLoopHistoryEntry[];
  counts: Record<HumanIssueStatus, number>; issues: HumanIssue[];
}
export interface HumanQueueChapter {
  chapter_id: string; title: string; volume: Volume; number: number; chapter_revision?: number; assignee_id?: string | null;
  assignee_name?: string | null; volume_finalized: boolean; can_recheck: boolean; loop: ChapterLoopState | null;
  issues: HumanIssue[];
}
export interface HumanQueue {
  revision: number; project_id: string; volume: Volume | 'all'; deadline: string;
  summary: { pending: number; chapters: number; by_reason: { reason: string; label: string; count: number }[] };
  chapters: HumanQueueChapter[];
}
export type ScanHitState = 'suspected' | 'covered' | 'added' | 'excluded';
export interface ScanHit {
  id: string; file_id: string; filename: string; page: number; quote: string; terms: string[];
  status: 'open' | 'added' | 'excluded'; state: ScanHitState; covered_by?: string | null; reason: string; scan_version: string;
}
export interface ScanHitList {
  revision: number; project_id: string; scan_version: string; can_handle: boolean; hits: ScanHit[];
  summary: { total: number; suspected: number; covered: number; added: number; excluded: number; too_many: boolean };
}

export interface VolumeFinalizeRequest {
  check_id?: string | null;
}

export interface VolumeUnlockRequest {
  reason: string;
}

export interface VolumeFinalizeResponse {
  revision: number;
  project_id: string;
  volume_id: string;
  is_finalized: boolean;
  finalized_by?: string | null;
  finalized_at?: string | null;
  volume?: VolumeStatus | null;
}

export interface VolumeStatusResponse {
  revision: number;
  project_id: string;
  volume_id: string;
  is_finalized: boolean;
  finalized_by?: string | null;
  finalized_at?: string | null;
  unlocked_by?: string | null;
  unlocked_at?: string | null;
  unlock_reason?: string | null;
  volume?: VolumeStatus | null;
}

export interface VolumeListResponse {
  revision: number;
  project_id: string;
  volumes: VolumeStatus[];
}
export type AuthMode = 'authenticated';
export type RoleMode = 'rbac-3roles';
export type AccountRole = SystemRole | 'editor' | 'manager' | 'viewer' | 'readonly' | 'reviewer' | 'writer' | 'lead';
export type Account = { id: string; name: string; company_id: string; role: AccountRole; leads_project?: boolean };
// 支持合成演示模式与正式八角色会话；导航与动作采用后台返回值。
export type ApplicationSession = {
  auth_mode: AuthMode; role_mode: RoleMode;
  user: Account & { roles: string[]; primary_role: string };
  scope: { kind: 'company' | 'system'; active_company_id: string; allowed_company_ids: string[] };
  navigation: { route_id: string; path: string; access: 'read' | 'write' }[];
  allowedActions: string[]; home_path: string;
  session: { expires_at: string | null; renew_supported: boolean };
  project_access?: { id: string; revision: number; route_permissions: string[]; permissions: ProjectPermissions; chapters: { id: string; volume: Volume; permissions: ChapterPermissions }[] };
};
export type VolumeMode = 'both' | 'technical_only';
export type Project = {
  id: string;
  volume_mode?: VolumeMode;
  name: string;
  company_id: string;
  revision?: number;
  tender_number?: string;
  deadline?: string | null;
  sensitive?: boolean;
  target_amount?: number | string;
  status?: 'preparing' | 'writing' | 'reviewing' | 'completed' | string;
  stage?: string;
  volumes_status?: { technical?: string; business?: string };
  description?: string;
  created_at?: string;
  updated_at?: string;
  last_accessed_at?: string | null;
};

export type ProjectListQuery = {
  page: number;
  page_size: number;
  sort?: 'last_accessed_at' | 'updated_at' | 'created_at';
  keyword?: string;
  status?: string;
  sensitive?: 'sensitive' | 'normal' | '';
};

export type ProjectListResult = {
  projects: Project[];
  total?: number;
  page?: number | null;
  page_size?: number | null;
};
export type ProjectRole = 'lead' | 'writer' | 'readonly';
export type ProjectMember = { user_id: string; name: string; company_role: Account['role']; project_role: ProjectRole; volumes: Volume[] };
export type ProjectTeam = { volume_mode?: VolumeMode;
  members: ProjectMember[]; volumes: { volume: Volume; owner_id: string | null; owner_name: string | null }[];
  assembly_owner_id: string | null; available_accounts: Account[];
  handoffs: { id: string; actor_id: string; at: string; reason: string; chapter_ids: string[]; previous_user_ids: string[]; preserved_draft_count: number; revoked_lock_count: number }[];
};
export type ProjectPermissions = { manage_team: boolean; manage_project: boolean; manage_structure: boolean; prepare_sources: boolean; manage_sla: boolean; edit_facts: boolean; confirm_facts: boolean; check_all: boolean; export_internal: boolean; check_volumes: Volume[]; export_volumes: Volume[] };
export type ChapterPermissions = { edit: boolean; confirm_plan: boolean; generate: boolean; manage_structure: boolean; assign: boolean; takeover: boolean };
export type LockAcquireRequest = { takeover_reason?: string | null; same_account_only?: boolean };
export type Source = { file_id: string; page: number; quote: string; source_span_id?: string | null; scoring_physical_row?: Record<string, unknown> | null; filename?: string; sha256?: string; pagination?: string };
export type Requirement = { id: string; text: string; category: string; volume: Volume; chapter_id: string | null; status: 'pending' | 'confirmed' | 'rejected'; response: string; reason: string; evidence_ids: string[]; source: Source; technical_clause?: boolean; scoring_volume?: string | null; source_span_id?: string | null; response_origin?: '' | 'history' | 'model' | 'retrieval_failed' | 'draft_failed' | 'no_evidence'; response_type?: 'comply' | 'exceed' | 'deviate' | 'not_applicable' | 'pending_review' | null; effective_response_type?: 'comply' | 'exceed' | 'deviate' | 'not_applicable' | 'pending_review' | null; response_type_source?: 'manual' | 'derived' | 'none'; routing_state?: 'confirmed' | 'pending' | string; history_filename?: string; history_quote?: string; material_sources?: { filename: string; quote: string }[]; permissions?: { edit: boolean; response: boolean; route: boolean }; proof_requirements?: string; section_path?: string[]; section_kind?: string; score?: number | null; volume_confirmed_at?: string | null; is_cross_volume?: boolean; shared_chapter_id?: string | null; references?: string[]; reference_status?: 'none' | 'unresolved' | 'resolved'; manually_edited?: boolean; out_of_scope?: boolean; confidence?: number | null; unreadable?: boolean; unreadable_reason?: string; merge_status?: 'independent' | 'primary' | 'merged' | null; merged_ids?: string[]; sources?: RequirementSource[]; importance?: string | null; effective_status?: 'effective' | 'superseded' | null; superseded_by?: string | null; amends?: string | null; source_stale?: string | null };
export type RequirementSource = { file_id?: string; page?: number; quote?: string; requirement_id?: string; filename?: string };
export type Fact = { id: string; key: string; value: string; status: 'pending' | 'confirmed' | 'rejected' | 'needs_review'; reason: string; source: Source | null; source_type?: string; sla_var_key?: string; unit?: string; required?: boolean; confidence?: number | null; unreadable?: boolean; unreadable_reason?: string; manually_edited?: boolean };
export type SlaScalar = string | number | null;
export type SlaVariable = { var_key: string; label: string; group: string; value_type: 'integer' | 'decimal' | 'text'; default_value: SlaScalar; unit: string; compare_direction: 'lower_better' | 'higher_better' | 'exact'; best_committable_value: SlaScalar };
export type SlaTemplate = { id: string; company_id: string; revision: number; version_no: string; name: string; edition: string; service_hours: string; body_text: string; status: string; reason?: string; variables: SlaVariable[] };
export type SlaRow = SlaVariable & { project_value: SlaScalar; project_unit: string; tender_required_value: SlaScalar; tender_unit: string; requirement_id: string | null; source: Source | null; source_stale: boolean; judgment: 'satisfied' | 'not_satisfied' | 'exceeds_capability' | 'missing' | 'manual' | 'not_required' | 'unquantified'; judgment_label: string; message: string; exceeds_capability: boolean; review: { actor_id?: string; reviewer_id?: string; reviewed_by?: string; reviewed_at?: string; created_at?: string; at?: string; actor_name?: string; reason: string } | null; fact_status: Fact['status']; variable_token: string };
export type ProjectSla = { template_id: string; template_name: string; template_revision: number; template_stale: boolean; rows: SlaRow[]; commitments?: { id: string; filename: string; download_url: string; status: 'valid' | 'stale'; created_at: string }[] };
export type Conflict = { id: string; key: string; fact_ids: string[]; selected_fact_id: string | null; status: 'pending' | 'resolved' | 'not_conflict' | 'by_addendum'; reason: string; conflict_type?: ConflictType; requirement_ids?: string[]; chosen_requirement_id?: string | null };
export type ConflictType = 'field_value' | 'addendum_override' | 'addendum_unlocated';
export type FileRole = 'tender' | 'clarification' | 'addendum' | 'tech_spec' | 'contract' | 'attachment';
export type ConflictValue = { fact_id?: string | null; requirement_id?: string | null; value: string; file_id?: string | null; filename: string; page?: number | null; quote: string; status?: string | null; effective_status: string; canonical?: string | null };
export type ConflictView = Conflict & { conflict_type: ConflictType; conflict_type_label: string; status_label: string; current: boolean; blocking: boolean; values: ConflictValue[]; candidates: ConflictValue[]; decided_by_name: string; decided_at?: string | null; history: Record<string, unknown>[] };
export type ConflictList = { revision: number; project_id: string; can_handle: boolean; summary: { pending: number; by_addendum: number; resolved: number; not_conflict: number; history: number }; conflicts: ConflictView[] };
export type ConflictDecisionBody = { action: 'choose' | 'not_conflict' | 'revert' | 'assign_target' | 'confirm'; selected_fact_id?: string; requirement_id?: string; reason: string };
export type AddendumDiffItem = { kind: 'modified' | 'added' | 'unlocated' | 'same'; requirement: ConflictValue; target?: ConflictValue | null; amended_text?: string | null; diff: { op: 'equal' | 'delete' | 'insert'; text: string }[]; conflict_id?: string | null; conflict_status?: string | null; candidates: ConflictValue[] };
export type AddendumDiff = { revision: number; file: TenderFile; amending: boolean; summary: Record<string, number>; items: AddendumDiffItem[]; facts: { key: string; new: ConflictValue; old: ConflictValue[] }[]; replaced_items: ConflictValue[] };
export type MergeSuggestion = { id: string; requirement_ids: string[]; similarity: number; status: string; texts: string[] };
export type PostProcessSummary = { revision: number; project_id: string; conflicts_pending: number; conflicts_by_addendum: number; omissions_pending: number; references_unresolved: number; merged_groups: number; merged_items: number; superseded_items: number; merge_suggestions: MergeSuggestion[]; scan_version: string };
export type TenderFile = { id: string; filename: string; size: number; sha256: string; media_type: string; status: string; page_count: number; pagination: string; warnings: string[]; download_url: string; text?: string; pages?: unknown[]; extraction?: TenderExtractionSummary; file_role?: FileRole; file_role_label?: string; version_no?: number; supersedes_id?: string | null; superseded_by?: string | null; superseded_reason?: string; uploaded_by?: string | null; uploaded_by_name?: string; uploaded_at?: string | null; parse_service?: string | null; parse_service_label?: string; parse_started_at?: string | null; parse_finished_at?: string | null; parse_duration_ms?: number | null; reused?: boolean; reused_at?: string | null; batches?: number[][] };
export type TenderExtractionSummary = { structured: boolean; sections: number; extracted: number; mandatory: number; by_section_kind: Record<string, number>; skipped_items: Record<string, number> };
export type Preview = { file_id: string; filename: string; pagination: string; warnings: string[]; pages: { page: number; text: string; regions?: { text: string; boxes: number[][] }[] }[] };
export type ChapterWritingInput = { fact_ids: string[]; writing_points: string; target_length: number | null; confirmed_by?: string | null; confirmed_by_name?: string | null; confirmed_at?: string | null; is_current?: boolean };
export type WritingPlan = { confirmed_by: string | null; confirmed_by_name?: string | null; confirmed_at: string | null; chapters: (ChapterWritingInput & { id: string })[] };
export type WritingInputSnapshot = {
  scope: 'whole_chapter'; created_at: string; input_fingerprint: string;
  project: { id: string; name: string; tender_number?: string; deadline?: string | null; sensitive?: boolean };
  chapter: { id: string; title: string; volume: Volume; base_revision: number };
  plan: ChapterWritingInput & { confirmed_by: string | null; confirmed_at: string | null };
  requirements: Pick<Requirement, 'id' | 'text' | 'response' | 'status' | 'source' | 'evidence_ids'>[];
  evidence: { id: string; name: string; revision: number; type: string; valid_until: string | null; status: string; content: string; requirement_ids: string[] }[];
  facts: (Pick<Fact, 'id' | 'key' | 'value' | 'status' | 'source' | 'source_type' | 'sla_var_key'> & { unit: string; required: boolean; variable: string; label?: string })[];
  omitted_inputs: { kind: string; id: string; label: string; reason: string }[];
  /** 公司知识库检索候选：只是写作参考，引用写 cite_tag（[片:id]）；挂到响应矩阵后才是 [证]。 */
  retrieved_evidence?: RetrievedEvidence[];
  official_content: string;
};
export type WritingInputPreview = { source_scope: 'whole_chapter'; input_snapshot: WritingInputSnapshot; ready: boolean; issues: { code: string; message: string }[] };
export type SectionPrecheck = { status: string; missing: string[]; conflicts: string[]; notice?: string };
export type SectionNumberCheck = { status: string; mismatched_requirements: string[]; unsupported: string[] };
export type SectionApplyMode = 'replace_section' | 'replace_selection' | 'insert_at_cursor';
export type Candidate = { id?: string; content: string; base_revision: number; input_fingerprint: string; provider: string; is_real_model: boolean; source_scope?: 'whole_chapter' | 'section' | null; section?: string; section_key?: string; section_body?: string; original_body?: string; apply_mode?: SectionApplyMode; precheck?: SectionPrecheck; numbers?: SectionNumberCheck; rag?: CoverageRag; sources?: { name: string; dataset_kind: string; score: number }[]; input_snapshot?: WritingInputSnapshot | null; status?: 'valid' | 'stale' };
export type Chapter = { id: string; title: string; volume: Volume; revision: number; content: string; input_fingerprint?: string; needs_regeneration?: boolean; lock: { owner_id: string; owner_name?: string | null; expires_at: string } | null; paragraphs?: ParagraphKey[]; draft?: { sequence: number; content: string; base_revision: number; input_fingerprint?: string | null } | null; candidate?: Candidate | null; requirement_ids?: string[]; writing_input?: ChapterWritingInput; assignee_id?: string | null; assignee_name?: string | null; permissions?: ChapterPermissions };
export type CheckRelease = { reason: string; by: string; by_name?: string; at: string; decision?: 'keep' | 'accept' };
export type CheckIssue = {
  id: string; code: string; severity: string; message: string; requirement_id?: string; chapter_id?: string; evidence_id?: string;
  rule_id?: string; release_key?: string; released?: CheckRelease | null;
  details?: { paragraph_index?: number; quote?: string; fragments?: string[]; targets?: { kind: string; name: string; submitted_on?: string | null }[]; values?: string[] };
};
export type Check = { id: string; volume: Volume | 'all'; passed: boolean; status: string; issues: CheckIssue[]; coverage: { implemented_rules: string[]; unimplemented_rules: string[]; complete: boolean }; fingerprint: string; created_at: string };
export type MergeChecklistSection = { no: number; item: string; action: string; rows: { text: string; source?: string | null; status?: string | null }[] };
export type MergeChecklist = { export_id: string; check_id?: string | null; project_name: string; generated_at: string; volumes: Volume[]; sections: MergeChecklistSection[] };
export type Export = {
  id: string;
  kind: string;
  merge_checklist?: MergeChecklist;
  merge_checklist_url?: string;
  check_id: string;
  created_at: string;
  excludes_drafts: boolean;
  status: string;
  volumes: {
    volume: Volume; filename: string; download_url: string; file_size?: number; size_bytes?: number; sha256?: string; fingerprint?: string; batch_no?: string; docx_sha256?: string;
    template?: { source: 'company' | 'platform'; filename: string | null; sha256: string | null };
    attachments?: { attachment_id: string; name: string; filename: string; page_from: number; page_to: number; watermarked: boolean }[];
    skipped_attachments?: { attachment_id: string; name: string; filename: string; reason: string }[];
  }[];
  batch_no?: string;
  export_status?: 'completed' | 'failed';
  error_message?: string;
  failed_volume?: Volume;
  volume?: Volume | 'all';
  created_by?: string;
  operator_name?: string;
  file_size?: number;
  size_bytes?: number;
  sha256?: string;
  fingerprint?: string;
  deviation_download_url?: string;
  compliance_notice?: string | null;
};
export type Job = { id: string; project_id: string; type: string; status: string; progress: number; message: string; created_at: string; completed_at: string; error: { code: string; message: string } | null; recoverable: boolean };
export type EvidenceAttachment = {
  id: string;
  name: string;
  size: number;
  sha256?: string;
  download_url?: string;
  uploaded_at?: string;
  content_type?: string;
};

export type Evidence = {
  id: string; name: string; type: string; content: string; valid_until: string | null; status: string; company_id?: string;
  usable_as_evidence?: boolean; reason?: string; revision?: number; match_score?: number;
  source_tier?: 'own' | 'partner' | 'reference'; agreement_present?: boolean; restricted?: boolean; is_restricted?: boolean; partner_entity_id?: string | null;
  source?: { filename?: string; page?: number; quote?: string };
  system_key?: string;
  id_card?: string;
  phone?: string;
  bank_account?: string;
  attachments?: EvidenceAttachment[];
  referenced_project_count?: number;
  last_modified_by?: string;
  created_at?: string;
};
export type UnassignedRequirementItem = {
  requirement_id: string;
  digest_id?: string;
  kind?: 'tech' | 'scoring';
  text: string;
  score_item?: string;
  score?: number | null;
  source_page?: number | null;
  pool_origin?: string;
};
export type SlaSlot = {
  kind?: string;
  dimension?: string;
  severity?: string;
  scope?: string;
  direction?: string;
  raw?: string;
  value?: { low?: number | null; high?: number | null; unit?: string; raw?: string };
};

// ISSUE-083 PR-2：事实表条目结构化 {"value","source_kind","source_ref","period_type"}；
// 兼容旧字符串（读时不做批量迁移）。
export type FactValueObject = {
  value: string;
  source_kind?: 'tender_clause' | 'ledger' | 'manual' | 'model_candidate' | 'scoring_row' | 'legacy' | string;
  source_ref?: string;
  period_type?: 'service_period' | 'warranty_extension' | 'plan_deadline' | 'delivery_deadline' | 'warranty_period' | string;
};
export type FactScalar = string | FactValueObject;
export type GlobalFactSheet = {
  project_name: FactScalar;
  client_name: FactScalar;
  service_period: FactScalar;
  warranty_period: FactScalar;
  sla_response: FactScalar;
  on_site_staff: FactScalar;
  project_manager: FactScalar;
  target_models: string[];
  tech_route: FactScalar;
  frozen_at?: string | null;
  agency_name?: FactScalar;
  identity_warnings?: string[];
  sla_slots?: SlaSlot[];
  sla_terms?: Record<string, FactScalar>;
  fact_audit?: Array<Record<string, unknown>>;
};
/** 事实标量取值：结构化对象取 .value，旧字符串原样。 */
export function factScalar(value: FactScalar | null | undefined): string {
  if (value && typeof value === 'object') return String(value.value ?? '');
  return String(value ?? '');
}
export type CommitmentEntry = {
  commitment_key: string;
  category?: string;
  tier?: 'T0' | 'T1' | 'T2' | 'T3';
  frozen_value?: string;
  stance?: string;
  evidence_status?: string;
  owner_chapter_id?: string;
  decision?: 'approve' | 'reject';
  decision_note?: string;
  approved_by?: string;
  approved_at?: string;
  tender_baseline?: { value?: string; page?: number | null; quote?: string };
};
export type EvidenceGateHit = {
  category: string;
  excerpt?: string;
  message?: string;
  missing_evidence?: string;
  action?: string;
};
export type EvidenceGateReport = {
  mode?: string;
  hits?: EvidenceGateHit[];
  healed?: EvidenceGateHit[];
  gaps?: EvidenceGateHit[];
};
export type TechnicalHeading = {
  level: number;
  number: string;
  title: string;
  requirement_id?: string | null;
  task_id?: string | null;
  requirement_ids?: string[];
  auto_mounted_ids?: string[];
  constraint_ids?: string[];
  digest_refs?: string[];
  rendering_genre?: RenderingGenre;
  form_template_id?: string | null;
  scoring_item_id?: string | null;
  score_weight?: number | null;
  word_budget?: { min_words?: number; target_words?: number; max_words?: number } | null;
};
export type OutlineOrphanedContent = {
  number?: string;
  title: string;
  task_id?: string;
  body: string;
  reason?: string;
};
export type TechnicalOutline = {
  title: string;
  chapter_id: string;
  outline_mode?: OutlineMode;
  outline_mode_reason?: string;
  headings: TechnicalHeading[];
  orphaned_content?: OutlineOrphanedContent[];
  missing?: string[];
  unassigned_requirements?: UnassignedRequirementItem[];
  plan_validation?: PlanValidation | null;
  outline_source?: string;
  tree_model_failed?: boolean;
  outline_reason?: string;
};
export type CoverageRow = {
  requirement_id: string;
  task_id: string;
  text: string;
  risk_level: string;
  is_rejection_criterion: boolean;
  source_page?: number | null;
  source_filename?: string | null;
  outline_number?: string | null;
  outline_title?: string | null;
  response_status: string;
  generation_status: string;
  response_type?: 'comply' | 'exceed' | 'deviate' | 'not_applicable' | 'pending_review' | null;
  effective_response_type?: 'comply' | 'exceed' | 'deviate' | 'not_applicable' | 'pending_review' | null;
  response_type_source?: 'manual' | 'derived' | 'none';
  digest_id?: string;
  kind?: 'tech' | 'scoring';
  score_item?: string;
  score?: number | null;
  rag?: CoverageRag | null;
  confirm_reasons?: string[];
  verify_warnings?: string[];
  dismissed_warnings_count?: number;
  failure_reason?: string;
  confirmed_at?: string | null;
  retryable?: boolean;
};
export type FilteredClauseRow = {
  requirement_id: string;
  text: string;
  requirement_scope: 'non_technical' | 'fragment_filtered';
  non_tech_category?: string;
  fragment_reason?: string;
  source_page?: number | null;
  source_filename?: string | null;
};
export type CoverageRag = {
  status: 'hit' | 'empty' | 'skipped' | 'failed';
  query: string;
  history_hits: number;
  material_hits: number;
  product_hits?: number;
  manual_hits?: number;
  fault_case_hits?: number;
  tender_hits?: number;
  error?: string;
  top?: { name?: string | null; dataset_kind?: string | null; score?: number | null }[];
  searched_at?: string;
};
export type RenderingGenre = 'narrative' | 'commitment_letter' | 'deviation_table' | 'structured_table';
export type OutlineMode = 'scoring_mirror' | 'topic';
export type FormGenre = 'deviation_table' | 'commitment_letter' | 'structured_form' | 'formal_deliverable' | 'signature_seal' | 'electronic_file';
export type ColumnSemanticRole = 'seq' | 'clause_no' | 'tender_req' | 'bid_response' | 'deviation_status' | 'section_page_ref' | 'remark' | 'custom';
export type FormColumnSpec = {
  raw_header: string;
  semantic_role?: ColumnSemanticRole;
  required?: boolean;
};
export type FormRequirement = {
  template_id: string;
  genre: FormGenre;
  title?: string;
  origin?: 'format_zone' | 'scoring_remark' | 'body_instruction';
  target_volume?: 'technical' | 'business' | 'both' | 'packaging';
  placement?: 'inline_section' | 'standalone_attachment' | 'business_volume' | 'packaging_check';
  columns?: FormColumnSpec[];
  fill_rules?: Record<string, unknown>;
  salutation?: string;
  body_mandates?: string[];
  closing_phrase?: string;
  signature_block?: string[];
  seal_rule?: Record<string, unknown>;
  electronic_spec?: Record<string, unknown>;
  linked_scoring_ids?: string[];
  source_ref?: { file_id: string; page: number; quote: string };
};
export type DigestRejection = { id: string; text: string; quote?: string; page?: number | null; category?: string; triage?: 'tech_redline' | 'business' | 'qualification' | 'format' | 'unclassified' | string };
export type DigestScoringItem = { id: string; item: string; score?: number | null; volume?: 'technical' | 'business' | 'price' | string; response_mode?: 'narrative' | 'evidentiary' | 'hybrid' | string; part_name?: string; parent_summary?: string; sub_items?: Array<{ sub_id?: string; marker?: string; title?: string; score?: number | null; criteria?: string; required_phrases?: string[]; grading_rubric?: Record<string, unknown> }>; required_phrases?: string[]; remarks_constraints?: Array<Record<string, unknown>>; cross_references?: Array<Record<string, string>>; evidence_format?: string[]; grading_rubric?: Record<string, unknown> };
export type TenderDigest = { source?: string; tech?: { id: string; text: string }[]; scoring?: DigestScoringItem[]; rejection?: DigestRejection[] };
export type ResponseTask = {
  task_id: string;
  title: string;
  theme?: string;
  requirement_ids: string[];
  response_strategy?: string;
  response_points?: string[];
  rejection_requirement_ids?: string[];
  generation_status?: string;
  response_status?: string;
  verification_status?: string;
  outline_number?: string | null;
  chapter_id?: string | null;
  evidence_gate?: EvidenceGateReport;
  section_selfheal?: Record<string, unknown>;
};
export type PlanValidation = {
  passed?: boolean;
  issues?: string[];
  warnings?: string[];
  unmapped_requirement_ids?: string[];
  missing_rejection_ids?: string[];
  duplicate_titles?: string[];
  capacity?: { passed?: boolean; leaf_limit?: number; obligations?: number; narrative_leaves?: number; loads?: Array<Record<string, unknown>>; overloaded_leaves?: Array<Record<string, unknown>>; duplicate_requirement_ids?: string[]; explicit_output_budget_conflict?: boolean };
};
export type KbDatasetPresenceStatus = 'ok' | 'empty' | 'missing' | string;
export type TechnicalKbLocalObservation = {
  source: 'local_registry';
  observed_at: string;
  local_state: string;
  local_count: number;
  local_synced_count: number;
  local_searchable_count: number;
  local_failed_count: number;
  local_disabled_count: number;
  local_pending_count: number;
  remote_status: string;
  remote_count: number | null;
  active_chunk_count: number | null;
};
export type TechnicalKbStatus = {
  history: { name: string; configured: boolean; doc_count?: number | null; status?: KbDatasetPresenceStatus; observation?: TechnicalKbLocalObservation | null };
  material: { name: string; configured: boolean; doc_count?: number | null; status?: KbDatasetPresenceStatus; observation?: TechnicalKbLocalObservation | null };
  subkinds?: Record<string, { name: string; configured: boolean; doc_count?: number | null; status?: KbDatasetPresenceStatus; observation?: TechnicalKbLocalObservation | null }>;
  dataset_observations?: Record<string, TechnicalKbLocalObservation>;
  status_source?: string;
  tender?: { name: string; configured: boolean; backend?: string; status?: KbDatasetPresenceStatus; doc_count?: number };
  datasets_status?: Record<string, KbDatasetPresenceStatus>;
  missing: string[];
  ready: boolean;
};
export type TechnicalRagAuditRow = {
  query?: string;
  section?: string;
  section_type?: string;
  tender_searched?: boolean;
  tender_hits?: number;
  tender_dataset?: string;
  history_searched?: boolean;
  material_searched?: boolean;
  history_hits?: number;
  material_hits?: number;
  skip_reason?: string;
  degraded_reason?: string;
  degraded_datasets?: string[];
  dropped_terms?: Array<{ term?: string; reason?: string }>;
  datasets_status?: Record<string, KbDatasetPresenceStatus>;
  top?: Array<{ name?: string; dataset_kind?: string; score?: number }>;
  product_scope?: string[];
  product_scope_mode?: string;
  product_scope_reason?: string;
  consumed_handles?: Record<string, Record<string, unknown>>;
  prompt_consumed_counts?: Record<string, number>;
  candidate_counts?: Record<string, number>;
  routes?: Array<Record<string, unknown>>;
  dataset_observations?: Record<string, TechnicalKbLocalObservation>;
  local_registry_error?: string;
};
export type TenderIndexStatus = {
  backend?: string;
  dataset_name?: string;
  chunk_count?: number;
  skip_reason?: string;
};
export type WriterModelStatus = {
  name: string;
  is_real?: boolean;
  is_local?: boolean;
};
export type RedlineBoardSection = { key: string; number?: string; title?: string };
export type RedlineBoardAction = { kind: string; label: string; target?: string };
export type RedlineBoardItem = { section?: string; quote?: string; detail?: string; value?: string; entry_id?: string; task_id?: string; warning?: string };
export type RedlineBoardGroup = {
  id: string;
  category: string;
  root_cause_code: string;
  fact_key: string;
  section?: string;
  sections?: RedlineBoardSection[];
  count: number;
  quote?: string;
  action?: RedlineBoardAction;
  items?: RedlineBoardItem[];
};
export type RedlineBoardCategory = { key: string; title: string; count: number; group_count: number; groups: RedlineBoardGroup[] };
export type RedlineBoard = {
  version?: number;
  category_order?: string[];
  categories: Record<string, RedlineBoardCategory>;
  total_groups?: number;
  total_items?: number;
};
export type TechnicalQualityHit = { task_id: string; section_key?: string | null; outline_number: string; outline_title: string; reason: string; rewrite_hint?: string | null };
export type TechnicalQualityRule = { id: number; name: string; passed: boolean; status?: 'passed' | 'warning' | 'pending'; checked?: boolean; detail?: string; suggestion?: string; affected_sections?: TechnicalQualityHit[] };
export type TechnicalQuality = {
  rules: TechnicalQualityRule[];
  passed: boolean;
  failed_count: number;
  review_titles: string[];
  warning: string;
  total_count?: number;
  covered_count?: number;
  passed_count?: number;
  warning_count?: number;
};
export type TechnicalSectionApplyResult = { chapter_id: string; chapter_revision: number; project_revision: number; input_fingerprint: string; section: string; section_key: string; mode: SectionApplyMode; before_body: string; after_body: string; content: string; technical_quality?: TechnicalQuality | null };
export type Workspace = { commitment_ledger?: { entries?: CommitmentEntry[]; version?: number; frozen_at?: string } | null; revision: number; input_fingerprint: string; source_fingerprint?: string; parsed_source_fingerprint?: string; technical_extract_empty?: boolean; extract_degraded?: boolean; scoring_extract_missing?: boolean; scoring_fallback_truncated?: boolean; extract_timeout_count?: number; extract_pages_read?: number; outline_source?: string; tree_model_failed?: boolean; outline_reason?: string; technical_outline?: TechnicalOutline | null; global_fact_sheet?: GlobalFactSheet | null; technical_deviation_note?: string; technical_needs_review?: string[]; technical_kb?: TechnicalKbStatus | null; technical_quality?: TechnicalQuality | null; technical_verify?: unknown; response_tasks?: ResponseTask[]; coverage_rows?: CoverageRow[]; redline_board?: RedlineBoard | null; form_requirements?: FormRequirement[]; form_compliance_checklist?: Array<Record<string, unknown>>; filtered_clause_rows?: FilteredClauseRow[]; tender_digest?: TenderDigest | null; scoring_catalog?: Array<Record<string, unknown>>; scoring_catalog_audit?: Record<string, unknown>; plan_validation?: PlanValidation | null; technical_rag_audit?: TechnicalRagAuditRow[]; tender_index?: TenderIndexStatus | null; writer_model?: WriterModelStatus | null; project: Project; stage: string; files: TenderFile[]; requirements: Requirement[]; facts: Fact[]; conflicts: Conflict[]; chapters: Chapter[]; checks: Check[]; exports: Export[]; jobs: Job[]; parse_confirmed: boolean; plan_confirmed: boolean; plan_confirmed_effective?: boolean; sla?: ProjectSla | null; writing_plan?: WritingPlan; team?: ProjectTeam; permissions?: ProjectPermissions; volumes?: VolumeStatus[]; human_queue_pending?: number; omissions_pending?: number; project_status?: { status: string; label: string; read_only: boolean; registered: boolean; result?: string | null; result_label?: string | null; history: Array<Record<string, unknown>> } };

export type SnippetSyncStatus = 'synced' | 'unsynced' | 'failed' | 'sync_failed' | string;
export type SnippetPublication = {
  id: string;
  company_id: string;
  title?: string;
  product: string;
  snippet_type: string;
  variables: string[];
  source_group?: string;
  boilerplate_group?: string;
  draft_body?: string;
  published_body: string;
  draft_revision?: number;
  published_revision: number;
  kb_sync_status: SnippetSyncStatus;
  updated_at: string;
};

export type ForbiddenWordSeverity = 'blocker' | 'warning' | 'suggestion';
export type ForbiddenWordCategory = 'exaggeration' | 'buyer_tone' | 'competitor' | 'cliche' | string;

export interface ForbiddenWord {
  id: string;
  word: string;
  category: ForbiddenWordCategory;
  severity: ForbiddenWordSeverity;
  replacement_suggestion: string;
  reason: string;
}

export interface TypographyRule {
  id: string;
  category: string;
  rule_name: string;
  standard: string;
  bad_case?: string;
  good_case?: string;
}

export interface QualitySample {
  id: string;
  title: string;
  volume: Volume;
  chapter_name: string;
  scoring_dimension: string;
  word_count: number;
  tags: string[];
  excerpt: string;
  full_content: string;
  revision: number;
  updated_at: string;
}

export interface CompanyWritingProfile {
  company_id: string;
  company_name: string;
  self_reference: string;
  tenderer_reference: string;
  tone_preference: string;
  summary_sentence_strategy: string;
  style_token_budget?: number;
  typography_rules: TypographyRule[];
  forbidden_words: ForbiddenWord[];
  quality_samples: QualitySample[];
}

export const HISTORY_KB_HEADING = '历史技术方案参考：过去项目中的优秀技术表述和实施方法。';
export const MATERIALS_KB_HEADING = '企业权威资料：产品说明书、技术参数、企业实际能力等事实依据。';

export interface RetrievedEvidence {
  id: string;
  path: string;
  tag: string;
  cite_tag?: string;
  name?: string;
  source_type?: string;
  score?: number;
  chunk_id?: string;
  document_id?: string;
  content: string;
  attachable: boolean;
  reference_only: boolean;
  dataset_kind?: string;
  content_role?: string;
  technical_domain?: string;
}


export type SlaReasonCode = 'TEMPLATE_STALE' | 'SOURCE_STALE' | 'NEEDS_REVIEW' | 'UNCONFIRMED' | 'VALUE_INVALID' | 'RISK_UNREVIEWED';
export interface SlaPropagationRow {
  var_key: string; label: string; group: string; judgment: SlaRow['judgment']; judgment_label: string; fact_status: string;
  reasons: { code: SlaReasonCode; label: string }[]; needs_review: boolean; chapters: { chapter_id: string; title: string; volume: Volume }[];
}
export interface SlaPropagation {
  revision: number; project_id: string; selected: boolean; template_name: string; template_stale: boolean;
  summary: { total: number; by_judgment: Record<string, number>; needs_review: number; unconfirmed: number; risk_unreviewed: number; invalid: number; stale_commitments: number; affected_chapters: number };
  rows: SlaPropagationRow[];
  chapters: { chapter_id: string; title: string; volume: Volume; var_keys: string[]; issues: { code: string; message: string }[] }[];
}
