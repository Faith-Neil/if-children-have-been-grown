# 为什么有这个文件：给示例主流程提供可生成接口契约的业务字段。
# 它解决什么问题：前后端使用真实且明确的数据结构，不靠猜字段或空响应接通页面。

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .schemas import ChapterSummaryResponse, DemoCompanyRole, RequestBody, ResponseBody, LockSummaryResponse, AccountResponse
from .project_settings_schemas import ProjectBasicInfo, ProjectStatusInfo
from .sla_schemas import ProjectSla

Volume = Literal["technical", "business"]
ReviewStatus = Literal["pending", "confirmed", "rejected"]
LibraryType = Literal["qualification", "personnel", "performance", "sla", "snippet", "history"]


class ProjectPartnerInput(RequestBody):
    partner_entity_id: str = Field(min_length=1, max_length=100)
    agreement_attachment_id: str | None = Field(default=None, max_length=100)
    relation_type: Literal["consortium", "subcontract"] | None = Field(default=None, description="联合体成员 / 分包方")
    work_share: str | None = Field(default=None, max_length=500, description="分工说明")


class ProjectPatch(RequestBody):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    tender_number: str | None = Field(default=None, max_length=100)
    deadline: str | None = Field(default=None, max_length=50)
    sensitive: bool | None = None
    project_partners: list[ProjectPartnerInput] | None = None
    basic_info: ProjectBasicInfo | None = Field(default=None, description="解析后带出、可人工修改的基本信息；修改处记“已人工修改”")
    volume_mode: Literal["both", "technical_only"] | None = Field(
        default=None, description="切换为只写技术标须商务分册尚无正文且未定稿；切回两册时补建商务分册")
    related_bid_reason: str | None = Field(
        default=None, max_length=2000,
        description="R19：集团内其他公司已对同一标段立项时，项目负责人确认无控股、管理关系或单位负责人相同的说明（至少 5 个字）；"
                    "有冲突而未填写时返回 409 RELATED_BID_CONFLICT，details 只含对方公司名称")


class RelatedBidAck(RequestBody):
    reason: str = Field(min_length=5, max_length=2000, description="确认无控股、管理关系或单位负责人相同的说明")


class RelatedBidStatus(ResponseBody):
    match: Literal["exact", "approximate"] | None = Field(description="exact：同招标编号同标段；approximate：编号或标段缺失时近似判断")
    companies: list[str] = Field(description="对方公司名称；不含对方项目任何内容")
    message: str
    statute: str
    needs_ack: bool
    acknowledged: dict | None = Field(description="已确认的说明：company_names、match、reason、by_name、at")


FileRole = Literal["tender", "clarification", "addendum", "tech_spec", "contract", "attachment"]
FILE_ROLE_DOC = "文件类型：tender 招标文件、clarification 澄清、addendum 补遗、tech_spec 技术规范书、contract 合同条款、attachment 附件；澄清和补遗按版本链修改更早文件的条款"


class FileUpload(RequestBody):
    filename: str = Field(min_length=1, max_length=180)
    content_base64: str = Field(min_length=1, description="base64 原件；大文件请用 /files/raw 直接上传二进制")
    file_role: FileRole = Field(default="tender", description=FILE_ROLE_DOC)


class FileRoleUpdate(RequestBody):
    file_role: FileRole = Field(description=FILE_ROLE_DOC + "；已解析的文件不能在补遗/澄清与其他类型之间切换")


class FileSupersede(RequestBody):
    replacement_file_id: str = Field(min_length=1, max_length=100, description="替代它的新版文件（同一类型、在其后上传）")
    reason: str = Field(min_length=1, max_length=2000)


class ConflictDecision(RequestBody):
    action: Literal["choose", "not_conflict", "revert", "assign_target", "confirm"] = Field(
        description="choose 选定一方；not_conflict 不构成冲突；revert 撤销补遗替代（原条目恢复）；"
                    "assign_target 为未定位的补遗条目指定被替代的原条款；confirm 核对“已按补遗处理”")
    selected_fact_id: str | None = Field(default=None, max_length=100, description="choose 事实冲突时必填")
    requirement_id: str | None = Field(default=None, max_length=100, description="choose 条款冲突或 assign_target 时必填")
    reason: str = Field(default="", max_length=2000, description="除 confirm 外必填")


class ItemSplit(RequestBody):
    item_ids: list[str] | None = Field(default=None, max_length=200, description="要拆出的被并入条目；不填则全部拆开")
    reason: str = Field(default="", max_length=2000)


class RequirementMerge(RequestBody):
    requirement_ids: list[str] = Field(min_length=1, max_length=50, description="并入本条（主条目）的条目")
    reason: str = Field(min_length=1, max_length=2000)


class MergeDismiss(RequestBody):
    reason: str = Field(min_length=1, max_length=2000)


class FileDelete(RequestBody):
    reason: str = Field(min_length=1, max_length=2000, description="说明误传或解析失败的原因；只允许无来源引用的未解析/失败文件")


class ParseRequest(RequestBody):
    file_ids: list[str] | None = None
    service: Literal["auto", "local", "ragflow"] = Field(
        default="auto", description="解析服务：auto 先本地提取文字、取不出时交 RAGFlow；local 只用本地；ragflow 直接用 RAGFlow DeepDOC（换服务重试）")


class RequirementPatch(RequestBody):
    text: str | None = Field(default=None, min_length=1, max_length=20_000)
    category: str | None = Field(default=None, min_length=1, max_length=60)
    volume: Volume | None = None
    chapter_id: str | None = None
    status: ReviewStatus | None = None
    response: str | None = Field(default=None, max_length=20_000)
    reason: str | None = Field(default=None, max_length=2000)
    evidence_ids: list[str] | None = None
    deviation_type: str | None = Field(default=None, max_length=50)
    deviation_reason: str | None = Field(default=None, max_length=2000)
    response_type: Literal["comply", "exceed", "deviate", "not_applicable"] | None = Field(
        default=None, description="响应方式：满足=无偏离、优于=正偏离、偏离=负偏离、不适用；星号/废标条款不能偏离或不适用")
    assignee_id: str | None = Field(default=None, max_length=80, description="本行负责人（须为本项目可编写成员）")
    shared_chapter_id: str | None = Field(default=None, max_length=80,
                                          description="跨分册共用行在另一分册对应的章节（只限项目负责人；行须已标跨分册共用）")


class MatrixMatchRequest(RequestBody):
    requirement_ids: list[str] = Field(min_length=1, max_length=50)


class MatrixRoutingRow(RequestBody):
    id: str = Field(min_length=1, max_length=80)
    volume: Volume | None = None
    is_cross_volume: bool = False


class MatrixRoutingRequest(RequestBody):
    rows: list[MatrixRoutingRow] = Field(min_length=1, max_length=500)


class FactPatch(RequestBody):
    value: str | None = Field(default=None, min_length=1, max_length=2000)
    status: ReviewStatus | None = None
    reason: str | None = Field(default=None, max_length=2000)


class ConflictPatch(RequestBody):
    selected_fact_id: str = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=1, max_length=2000)


class PlannedChapter(RequestBody):
    id: str | None = Field(default=None, max_length=100)
    title: str = Field(min_length=1, max_length=200)
    volume: Volume
    fact_ids: list[str] = Field(default_factory=list, max_length=500)
    writing_points: str = Field(default="", max_length=5000)
    target_length: int | None = Field(default=None, ge=1, le=100_000)
    assignee_id: str | None = Field(default=None, max_length=100)

    @field_validator("fact_ids")
    @classmethod
    def fact_identifiers(cls, values):
        if any(not value.strip() or len(value) > 100 for value in values):
            raise ValueError("事实标识必须完整且不超过100字")
        return values


RenderingGenre = Literal["narrative", "commitment_letter", "deviation_table", "structured_table"]
OutlineMode = Literal["scoring_mirror", "topic"]
FormGenre = Literal["deviation_table", "commitment_letter", "structured_form", "formal_deliverable", "signature_seal", "electronic_file"]
ColumnSemanticRole = Literal["seq", "clause_no", "tender_req", "bid_response", "deviation_status", "section_page_ref", "remark", "custom"]


class OutlineHeadingInput(RequestBody):
    level: int = Field(ge=1, le=4)
    title: str = Field(min_length=1, max_length=80)
    requirement_id: str | None = Field(default=None, max_length=80)
    task_id: str | None = Field(default=None, max_length=80)
    requirement_ids: list[str] = Field(default_factory=list)
    rendering_genre: RenderingGenre = Field(default="narrative", description="节体裁：叙述、承诺函、偏离表或结构化表格")
    form_template_id: str | None = Field(default=None, max_length=80, description="关联的招标形式要求模板 ID")
    scoring_item_id: str | None = Field(default=None, max_length=80, description="对应评分项标识（如 S-02 或 S-02.1）")
    score_weight: float | None = Field(default=None, description="本节占技术分百分比")
    word_budget: dict[str, int] | None = Field(default=None, description="分值与条款密度加权后的字数区间 {min_words, target_words, max_words}")


class GlobalFactSheetUpdate(RequestBody):
    project_name: str | None = Field(default=None, max_length=300)
    client_name: str | None = Field(default=None, max_length=300)
    service_period: str | None = Field(default=None, max_length=300)
    warranty_period: str | None = Field(default=None, max_length=300)
    sla_response: str | None = Field(default=None, max_length=300)
    on_site_staff: str | None = Field(default=None, max_length=300)
    project_manager: str | None = Field(default=None, max_length=300)
    target_models: list[str] | None = Field(default=None, max_length=30)
    tech_route: str | None = Field(default=None, max_length=300)
    sla_terms: dict[str, str] | None = Field(default=None, description="合同与 SLA 分级硬参数（故障响应/到场/修复/服务期）")
    asset_profile: dict[str, str] | None = Field(default=None, description="甲方真实资产画像（设备/系统/数据库分布）")
    scoring_decisions: dict[str, str] | None = Field(default=None, description="评分加分项决策（巡检频次/延保/驻场）")
    service_modules: list[dict[str, str]] | None = Field(default=None, description="分服务模块周期与范围，如原厂维保12个月、DBA服务6个月")
    asset_inventory: list[dict[str, str]] | None = Field(default=None, description="异构资产明细表（类别/数据库类型/数量）")
    scoring_rules: list[dict[str, str]] | None = Field(default=None, description="招标评分表逐项真实规则与投标决策")


class PlanRequest(RequestBody):
    chapters: list[PlannedChapter] = Field(min_length=1, max_length=100)
    scope: Literal["all", "technical", "business"] = "all"
    reason: str = Field(default="", max_length=2000)
    outline_title: str | None = Field(default=None, max_length=80)
    outline_headings: list[OutlineHeadingInput] | None = None
    confirm_outline: bool = False
    allow_unassigned: bool = Field(default=False, description="未挂载池非空时显式确认忽略")
    auto_mount_unassigned: bool = Field(default=False, description="未挂载池非空时自动归入最匹配章节并确认（不含用户删章退回项）")
    acknowledge_scoring_missing: bool = Field(default=False, description="评分表信号存在但评分项未抽出时显式确认继续")
    global_fact_sheet: GlobalFactSheetUpdate | None = Field(default=None, description="确认目录前同步保存的全局项目事实表")
    outline_mode: OutlineMode | None = Field(default=None, description="显式指定目录生成模式；不传按解析结果自动择优（评分镜像或主题模式）")


class ChapterPlanPatch(RequestBody):
    fact_ids: list[str] = Field(default_factory=list, max_length=500)
    writing_points: str = Field(default="", max_length=5000)
    target_length: int | None = Field(default=None, ge=1, le=100_000)


class TeamMemberInput(RequestBody):
    user_id: str = Field(min_length=1, max_length=100)
    project_role: Literal["lead", "writer", "readonly"]
    volumes: list[Volume] = Field(default_factory=list, max_length=2)


class VolumeOwnerInput(RequestBody):
    volume: Volume
    owner_id: str | None


class TeamUpdate(RequestBody):
    members: list[TeamMemberInput] = Field(min_length=1, max_length=500)
    volumes: list[VolumeOwnerInput] = Field(min_length=1, max_length=2)
    assembly_owner_id: str | None
    reason: str = Field(default="", max_length=2000)


class ChapterAssignment(RequestBody):
    assignee_id: str | None
    reason: str = Field(default="", max_length=2000)


class GenerateRequest(RequestBody):
    chapter_ids: list[str] | None = None
    section: str | None = Field(default=None, max_length=500, description="只重新生成这一节：节键（任务编号）或标题，节键优先；不填则按顺序写全部可写的节")
    retry_failed: bool = Field(default=False, description="只重试失败章节：已成功的节保持原样不重跑；与 section 同时传时以 section 为准")
    sections: list[str] | None = Field(default=None, max_length=100, description="批量重新生成指定的多个小节（节键 task_id 或标题列表）；保留其他章节正文")


class ProjectCheckRequest(RequestBody):
    volume: Literal["technical", "business", "all"] = "all"


class CheckReleaseRequest(RequestBody):
    reason: str = Field(min_length=1, max_length=500, description="放行理由（必填）")
    decision: Literal["keep", "accept"] = Field(default="keep", description="keep：确认保留（如额外数值承诺）；accept：确认无需修改")


class ProposedStaffEntry(RequestBody):
    id: str | None = Field(default=None, max_length=120)
    person_id: str = Field(min_length=1, max_length=120, description="资料库“人员”类资料 ID")
    role: str = Field(min_length=1, max_length=40, description="项目角色，如项目经理、技术负责人、驻场工程师")
    position: Literal["A", "B"] | None = Field(default=None, description="AB 角")
    is_key_person: bool = False


class ProposedStaffUpdate(RequestBody):
    staff: list[ProposedStaffEntry] = Field(max_length=100)


class ExportSettingsUpdate(RequestBody):
    internal_template: str | None = Field(default=None, max_length=200, description="内部稿命名模板；空为“{编写人}_{版本}_{日期}_{项目名称}”")
    submit_rule: str | None = Field(default=None, max_length=200, description="递交版命名规则；不得含 {编写人}；空为“{项目名称}_{分册名称}”")


class NamingVariable(ResponseBody):
    name: str
    description: str


class ExportSettings(ResponseBody):
    revision: int | None = None
    internal_template: str
    submit_rule: str
    updated_by: str | None = None
    updated_at: str | None = None
    variables: list[NamingVariable]


class ProjectExportRequest(RequestBody):
    check_id: str = Field(min_length=1, max_length=100)
    kind: Literal["internal", "submission", "internal_review"] = "internal"
    volume: Literal["all", "technical", "business"] = "all"
    template: Literal["auto", "company", "platform"] = Field(
        default="auto", description="Word 模板：auto 有公司模板用公司模板，否则平台默认；company 必须用公司模板；platform 平台默认")
    insert_attachments: bool = Field(default=True, description="是否插入条款挂接资料的附件扫描件")
    attachment_watermark: str | None = Field(default=None, max_length=60,
                                             description="敏感附件水印文字；不填为“仅用于{项目名称}投标”")


SourceTier = Literal["own", "partner", "reference"]


class LibraryCreate(RequestBody):
    name: str = Field(min_length=1, max_length=200)
    type: LibraryType
    content: str = Field(min_length=1, max_length=100_000)
    valid_until: str | None = Field(default=None, max_length=10)
    status: Literal["pending", "confirmed"] = "pending"
    reason: str = Field(default="", max_length=2000)
    valid_to: str | None = Field(default=None, max_length=10)
    is_long_term: bool = False
    source_tier: SourceTier = "own"
    partner_entity_id: str | None = Field(default=None, max_length=100)
    is_restricted: bool = False
    acl_user_ids: list[str] = Field(default_factory=list, max_length=500)
    submitted_on: str | None = Field(default=None, max_length=10, description="历史标书递交日期 YYYY-MM-DD（R29 比对年限）")


class LibraryPatch(RequestBody):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    type: LibraryType | None = None
    content: str | None = Field(default=None, min_length=1, max_length=100_000)
    valid_until: str | None = Field(default=None, max_length=10)
    status: Literal["pending", "confirmed", "rejected"] | None = None
    reason: str | None = Field(default=None, max_length=2000,
                               description="实质内容修改后同次重新确认必须填写本次核对依据")
    valid_to: str | None = Field(default=None, max_length=10)
    is_long_term: bool = False
    source_tier: SourceTier = "own"
    partner_entity_id: str | None = Field(default=None, max_length=100)
    is_restricted: bool = False
    acl_user_ids: list[str] = Field(default_factory=list, max_length=500)
    submitted_on: str | None = Field(default=None, max_length=10, description="历史标书递交日期 YYYY-MM-DD（R29 比对年限）")


class ProjectDetail(ResponseBody):
    id: str
    name: str
    company_id: str
    revision: int
    tender_number: str
    deadline: str
    sensitive: bool
    volume_mode: Literal["both", "technical_only"] = "both"


class Source(ResponseBody):
    file_id: str
    page: int
    quote: str
    source_span_id: str | None = Field(default=None, description="评分表源行稳定身份")
    scoring_physical_row: dict[str, Any] | None = Field(default=None, description="原始评分表行/列定位")


class FormColumnSpec(ResponseBody):
    """ISSUE-084 §2.2：招标形式要求表格列的语义角色映射。"""
    raw_header: str
    semantic_role: ColumnSemanticRole = "custom"
    required: bool = True


class FormRequirement(ResponseBody):
    """ISSUE-084 §2.2：招标形式要求与格式模板；只增不删、读时兼容。"""
    template_id: str = Field(description="稳定哈希 ID，如 form-<sha1[:10]>")
    genre: FormGenre
    title: str = ""
    origin: Literal["format_zone", "scoring_remark", "body_instruction"] = "format_zone"
    target_volume: Literal["technical", "business", "both", "packaging"] = "technical"
    placement: Literal["inline_section", "standalone_attachment", "business_volume", "packaging_check"] = "inline_section"
    columns: list[FormColumnSpec] = Field(default_factory=list)
    fill_rules: dict[str, Any] = Field(default_factory=dict)
    salutation: str = ""
    body_mandates: list[str] = Field(default_factory=list)
    closing_phrase: str = "特此承诺。"
    signature_block: list[str] = Field(default_factory=list)
    seal_rule: dict[str, Any] = Field(default_factory=dict)
    electronic_spec: dict[str, Any] = Field(default_factory=dict)
    linked_scoring_ids: list[str] = Field(default_factory=list)
    source_ref: Source


class TenderFile(ResponseBody):
    id: str
    filename: str
    size: int
    sha256: str
    media_type: str
    status: Literal["uploaded", "parsed", "failed", "parsing_remote"]
    page_count: int
    pagination: str
    warnings: list[str]
    download_url: str
    file_role: FileRole = "tender"
    file_role_label: str = "招标文件"
    version_no: int = 1
    supersedes_id: str | None = Field(default=None, description="本文件替代的旧版文件")
    superseded_by: str | None = Field(default=None, description="替代本文件的新版文件；非空时本文件条目已标“所在文件已被替代”")
    superseded_reason: str = ""
    uploaded_by: str | None = None
    uploaded_by_name: str = ""
    uploaded_at: str | None = None
    parse_service: str | None = Field(default=None, description="local-text 本地文字提取 / ragflow-deepdoc")
    parse_service_label: str = ""
    parse_started_at: str | None = None
    parse_finished_at: str | None = None
    parse_duration_ms: int | None = None
    reused: bool = Field(default=False, description="复用了本公司同指纹、同服务、同参数的解析结果（不跨公司）")
    reused_at: str | None = None
    batches: list[list[int]] = Field(default_factory=list, description="分批解析的页码范围 [[1,200],[201,…]]")


class TextRegion(ResponseBody):
    """扫描件识别出的一段文字及其在原件页面上的位置框 [x0, x1, top, bottom]（PDF 点，左上角为原点）。"""
    text: str
    boxes: list[list[float]]


class SourcePage(ResponseBody):
    page: int
    text: str
    regions: list[TextRegion] = Field(default_factory=list)


class FilePreview(ResponseBody):
    file_id: str
    filename: str
    pagination: str
    warnings: list[str]
    pages: list[SourcePage]


class Requirement(ResponseBody):
    id: str
    text: str
    category: str
    volume: Volume
    chapter_id: str | None
    status: ReviewStatus
    response: str
    reason: str
    evidence_ids: list[str]
    source: Source
    references: list[str]
    reference_status: Literal["none", "unresolved", "resolved"]
    manually_edited: bool = Field(default=False, description="人工改过原文；重新抽取时不覆盖")
    confidence: float | None = Field(default=None, description="0～1；低于公司阈值（默认 0.8）在解析页高亮；扫描件识别的条目最高 0.9")
    unreadable: bool = Field(default=False, description="原文不可读（识别乱码）：须对照原页补录文字后才能确认")
    unreadable_reason: str = ""
    merge_status: Literal["independent", "primary", "merged"] | None = Field(
        default=None, description="去重合并：primary 主条目（卡片显示“已合并 N 条”，可拆分）；被并入的条目不单列")
    merged_ids: list[str] = Field(default_factory=list)
    sources: list[dict[str, Any]] = Field(default_factory=list, description="主条目的全部来源（多位置切换）：file_id、page、quote、requirement_id")
    importance: str | None = Field(default=None, description="合并后取最高一档：star > disqualification > qualification > scoring")
    effective_status: Literal["effective", "superseded"] | None = Field(
        default=None, description="superseded：已被补遗或新版文件替代（不删除，状态记已忽略）")
    superseded_by: str | None = None
    amends: str | None = Field(default=None, description="补遗条目修改的原条款")
    source_stale: str | None = Field(default=None, description="重新解析后原句在新文字里找不到，请对照原件核对")
    technical_clause: bool = Field(default=False, description="技术分册按教程抽出的条款；同一件事只有一行")
    scoring_volume: str | None = Field(default=None, description="评分分类 technical/business/price；区别于物理卷 volume")
    source_span_id: str | None = Field(default=None, description="评分清册稳定源行标识")
    response_origin: Literal["", "history", "model", "retrieval_failed", "draft_failed", "no_evidence", "awaiting_generation", "generation_distilled", "manual"] = ""
    history_filename: str = ""
    history_quote: str = ""


class Fact(ResponseBody):
    id: str
    key: str
    value: str
    status: Literal["pending", "confirmed", "rejected", "needs_review"]
    reason: str
    source: Source | None
    source_type: str = "parsed"
    sla_var_key: str | None = None
    unit: str = ""
    required: bool = False
    label: str = ""
    variable_token: str | None = None

    @model_validator(mode="before")
    @classmethod
    def normalize_legacy_reason(cls, value: Any) -> Any:
        # Historic parsed facts may predate the optional explanation. Empty
        # means no recorded reason, not an invented confirmation rationale.
        # Copy at the response/read boundary: never rewrite the source record
        # or a previously stored historical candidate snapshot.
        if isinstance(value, dict) and value.get("reason") is None:
            return {**value, "reason": ""}
        return value


class ReviewedFact(Fact):
    """项目事实表与解析核对用：带解析置信度与补录标记（生成输入快照不含这些字段）。"""
    confidence: float | None = Field(default=None, description="0～1；低于公司阈值（默认 0.8）在解析页高亮")
    unreadable: bool = Field(default=False, description="原文不可读：须对照原页补录取值后才能确认")
    unreadable_reason: str = ""
    manually_edited: bool = False


class ChapterWritingInput(ResponseBody):
    id: str
    fact_ids: list[str]
    writing_points: str
    target_length: int | None
    confirmed_by: str | None = None
    confirmed_by_name: str | None = None
    confirmed_at: str | None = None
    confirmed_input_fingerprint: str | None = None
    is_current: bool = False

    @field_validator("writing_points", mode="before")
    @classmethod
    def normalize_legacy_writing_points(cls, value: Any) -> Any:
        # Old planning/storage stored ordered lists of strings. A newline is
        # the established paragraph/point separator accepted by generation.
        # Preserve the content and order verbatim. This read model does not
        # change the writing-request contract or the confirmed source hash.
        if isinstance(value, list) and all(isinstance(point, str) for point in value):
            return "\n".join(value)
        return value


class WritingPlan(ResponseBody):
    confirmed_by: str | None
    confirmed_by_name: str | None = None
    confirmed_at: str | None
    chapters: list[ChapterWritingInput]


class ConfirmedWritingInput(ChapterWritingInput):
    confirmed_by: str | None
    confirmed_by_name: str | None
    confirmed_at: str | None


class WritingFact(Fact):
    variable: str


class WritingEvidence(ResponseBody):
    id: str
    name: str
    revision: int
    type: LibraryType
    valid_until: str | None
    status: ReviewStatus
    content: str
    requirement_ids: list[str]
    tag: str = "[证]"


class OmittedInput(ResponseBody):
    kind: str
    id: str
    label: str
    reason: str


class WritingInputSnapshot(ResponseBody):
    scope: Literal["whole_chapter"]
    created_at: str
    input_fingerprint: str
    project: dict[str, Any]
    chapter: dict[str, Any]
    plan: ConfirmedWritingInput
    requirements: list[dict[str, Any]]
    evidence: list[WritingEvidence]
    facts: list[WritingFact]
    omitted_inputs: list[OmittedInput]
    official_content: str
    model_input: str | None = None
    model_instruction: str | None = None
    retrieved_evidence: list[dict[str, Any]] = Field(default_factory=list)


class WritingInputPreview(ResponseBody):
    source_scope: Literal["whole_chapter"]
    input_snapshot: WritingInputSnapshot
    ready: bool
    issues: list[dict[str, Any]]


class Conflict(ResponseBody):
    id: str
    key: str
    fact_ids: list[str]
    selected_fact_id: str | None
    status: Literal["pending", "resolved", "not_conflict", "by_addendum"] = Field(
        description="pending 待处理（阻断确认解析结果）、resolved 已选定、not_conflict 不构成冲突、by_addendum 已按补遗处理（不阻断）")
    reason: str
    conflict_type: Literal["field_value", "addendum_override", "addendum_unlocated"] = "field_value"
    requirement_ids: list[str] = Field(default_factory=list)
    chosen_requirement_id: str | None = None
    decided_by: str | None = None
    decided_by_name: str = ""
    decided_at: str | None = None
    created_at: str | None = None
    superseded_by: str | None = Field(default=None, description="出现新取值后另记的新冲突；本条决定保留作历史")
    obsolete_at: str | None = None


class ConflictValue(ResponseBody):
    fact_id: str | None = None
    requirement_id: str | None = None
    value: str
    file_id: str | None = None
    filename: str = ""
    page: int | None = None
    quote: str = ""
    status: str | None = None
    effective_status: str = Field(default="effective", description="effective 有效 / superseded 已被替代")
    canonical: str | None = Field(default=None, description="统一单位后的比较口径")


class ConflictView(Conflict):
    conflict_type_label: str
    status_label: str
    current: bool
    blocking: bool
    values: list[ConflictValue]
    candidates: list[ConflictValue] = Field(default_factory=list, description="未定位的补遗条目可指定的原条款候选")
    history: list[dict[str, Any]] = Field(default_factory=list)


class ConflictSummary(ResponseBody):
    pending: int
    by_addendum: int
    resolved: int
    not_conflict: int
    history: int


class ConflictList(ResponseBody):
    revision: int
    project_id: str
    can_handle: bool
    summary: ConflictSummary
    conflicts: list[ConflictView]


class AddendumDiffItem(ResponseBody):
    kind: Literal["modified", "added", "unlocated", "same"]
    requirement: ConflictValue
    target: ConflictValue | None = None
    amended_text: str | None = Field(default=None, description="补遗之后原条款应读作的文字（“原文‘甲’修改为‘乙’”时把甲换成乙；删除时为空）")
    diff: list[dict[str, str]] = Field(default_factory=list, description="原条款与 amended_text 逐字对照：op 为 equal / delete / insert")
    conflict_id: str | None = None
    conflict_status: str | None = None
    candidates: list[ConflictValue] = Field(default_factory=list)


class AddendumFactChange(ResponseBody):
    key: str
    new: ConflictValue
    old: list[ConflictValue]


class AddendumDiff(ResponseBody):
    revision: int
    file: TenderFile
    amending: bool
    summary: dict[str, int]
    items: list[AddendumDiffItem]
    facts: list[AddendumFactChange]
    replaced_items: list[ConflictValue] = Field(description="本文件作为新版替代旧版时，旧版中被标“所在文件已被替代”的条目")


class MergeSuggestion(ResponseBody):
    id: str
    requirement_ids: list[str]
    similarity: float
    status: str
    texts: list[str] = Field(default_factory=list)


class PostProcessSummary(ResponseBody):
    revision: int
    project_id: str
    conflicts_pending: int
    conflicts_by_addendum: int
    omissions_pending: int
    references_unresolved: int
    merged_groups: int
    merged_items: int
    superseded_items: int
    merge_suggestions: list[MergeSuggestion]
    scan_version: str
    last_run: dict[str, Any] | None = None


class Candidate(ResponseBody):
    id: str
    content: str
    base_revision: int
    input_fingerprint: str
    provider: str
    is_real_model: bool
    created_at: str
    source_scope: Literal["whole_chapter"]
    input_snapshot: WritingInputSnapshot
    status: Literal["valid", "stale"] = "valid"


class WorkflowChapter(ChapterSummaryResponse):
    content: str
    lock: LockSummaryResponse | None
    candidate: Candidate | None
    requirement_ids: list[str]
    writing_input: ChapterWritingInput
    assignee_id: str | None
    assignee_name: str | None
    permissions: dict[str, bool]
    needs_regeneration: bool = False


class ParagraphDetail(ResponseBody):
    id: str
    order: int
    text: str
    citations: list[dict[str, Any]] = Field(default_factory=list)
    created_at: str
    updated_at: str


class ChapterEditDetail(ResponseBody):
    id: str
    project_id: str
    title: str
    chapter_number: str
    outline_type: str
    is_mandatory: bool
    locked_by: str | None = None
    lock_expires_at: str | None = None
    revision: int
    paragraphs: list[ParagraphDetail] = Field(default_factory=list)
    volume: str | None = None
    can_edit: bool | None = None
    permissions: dict[str, bool] | None = None


class TeamMember(TeamMemberInput):
    name: str
    company_role: DemoCompanyRole


class VolumeOwner(VolumeOwnerInput):
    owner_name: str | None


class Handoff(ResponseBody):
    id: str
    actor_id: str
    at: str
    reason: str
    chapter_ids: list[str]
    previous_user_ids: list[str]
    preserved_draft_count: int
    revoked_lock_count: int


class Team(ResponseBody):
    members: list[TeamMember]
    volumes: list[VolumeOwner]
    volume_mode: Literal["both", "technical_only"] = "both"
    assembly_owner_id: str | None
    available_accounts: list[AccountResponse]
    handoffs: list[Handoff]


class TeamResult(Team):
    revision: int


class ProjectPermissions(ResponseBody):
    manage_team: bool
    manage_project: bool
    manage_structure: bool
    prepare_sources: bool
    manage_sla: bool
    edit_facts: bool
    confirm_facts: bool
    check_all: bool
    export_internal: bool
    check_volumes: list[Volume]
    export_volumes: list[Volume]


class JobError(ResponseBody):
    code: str
    message: str


class Job(ResponseBody):
    id: str
    project_id: str
    type: str
    status: str
    progress: int = 0
    message: str = ""
    created_at: str = ""
    completed_at: str | None = None
    error: JobError | None = None
    recoverable: Literal[False] = False
    duration_ms: int | None = None
    company_id: str | None = None
    masked_company: str | None = None
    summary: str | None = None
    masked_summary: str | None = None
    is_masked: bool | None = None
    error_code: str | None = None
    allowed_actions: list[str] | None = None
    allowedActions: list[str] | None = None


JobRunStatus = Literal["queued", "running", "completed", "failed", "cancelled"]


class StartGenerationRequest(RequestBody):
    """启动生成。长任务。If-Match 核对已确认大纲计划的 revision。没有 fingerprint 字段。"""

    chapter_ids: list[Annotated[str, Field(min_length=1)]] | None = Field(default=None, max_length=200)


class StatusChange(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    from_status: JobRunStatus = Field(alias="from")
    to: JobRunStatus


class ProgressPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    progress: int = Field(ge=0, le=100)
    message: str


class CompletedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["completed"]
    completed_at: str
    error: str | None
    message: str | None = None


class FailedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["failed"]
    completed_at: str
    error: str


class CancelledPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["cancelled"]
    completed_at: str
    error: None


class _EventCore(BaseModel):
    model_config = ConfigDict(extra="forbid")
    seq: int = Field(ge=1)
    id: str = Field(description="格式为 <job_id>:<seq>。")
    occurred_at: str


class ModelCallEvent(_EventCore):
    type: Literal["job.model_call"]
    provider: str
    model: str
    is_real_model: bool
    is_local: bool
    duration_ms: int = Field(ge=0)
    error_code: str | None


class StatusChangedEvent(_EventCore):
    type: Literal["job.status_changed"]
    payload: StatusChange


class ProgressEvent(_EventCore):
    type: Literal["job.progress"]
    payload: ProgressPayload


class CompletedEvent(_EventCore):
    type: Literal["job.completed"]
    payload: CompletedPayload


class FailedEvent(_EventCore):
    type: Literal["job.failed"]
    payload: FailedPayload


class CancelledEvent(_EventCore):
    type: Literal["job.cancelled"]
    payload: CancelledPayload


JobEvent = Annotated[
    ModelCallEvent | StatusChangedEvent | ProgressEvent | CompletedEvent | FailedEvent | CancelledEvent,
    Field(discriminator="type"),
]


class SectionTally(BaseModel):
    """技术卷生成会话的节计数：已写完、失败与本次总节数。"""
    model_config = ConfigDict(extra="forbid")
    done: int = Field(ge=0)
    total: int = Field(ge=0)
    failed: int = Field(ge=0)


class JobStatus(BaseModel):
    """独立的任务状态，不继承已实现的 Job。由 BE-M0-T06 实现。"""

    model_config = ConfigDict(extra="forbid", json_schema_extra={"x-aligned-with": "BE-M0-T06"}, populate_by_name=True)
    id: str
    project_id: str
    type: str
    status: JobRunStatus
    progress: int = Field(ge=0, le=100)
    message: str
    created_at: str
    completed_at: str | None
    error: JobError | None
    events: list[JobEvent]
    recoverable: bool
    allowed_actions: list[str] | None = None
    allowedActions: list[str] | None = None
    sections: SectionTally | None = Field(default=None, description="仅 technical_volume 任务：已完成 done/total 节，failed 为失败节数。")


class CheckIssue(ResponseBody):
    id: str
    code: str
    severity: Literal["blocking", "warning", "blocker", "info"]
    message: str
    requirement_id: str | None = None
    chapter_id: str | None = None
    evidence_id: str | None = None


class Coverage(ResponseBody):
    implemented_rules: list[str]
    unimplemented_rules: list[str]
    complete: Literal[False]


class ProjectCheck(ResponseBody):
    id: str
    volume: Literal["technical", "business", "all"]
    passed: bool
    status: Literal["passed", "failed", "stale"]
    issues: list[CheckIssue]
    coverage: Coverage
    fingerprint: str
    created_at: str


class ExportVolume(ResponseBody):
    volume: Volume
    filename: str
    download_url: str
    sha256: str | None = None
    format_metadata: dict[str, Any] | None = None
    batch_no: str | None = Field(default=None, description="导出批次号；同一次导出的各分册文件同号")
    docx_sha256: str | None = Field(default=None, description="导出时生成的 Word 快照文件摘要；过期后下载仍是这份文件")
    size_bytes: int | None = None
    template: dict[str, Any] | None = Field(default=None, description="本册所用 Word 模板：source=company/platform、filename、sha256")
    format_overrides: list[dict[str, Any]] | None = Field(default=None, description="按招标格式要求覆盖模板的项：项目、取值、依据原文、条款 ID")
    attachments: list[dict[str, Any]] | None = Field(default=None, description="插入本册的附件扫描件：资料名、文件名、页码范围、是否加水印")
    skipped_attachments: list[dict[str, Any]] | None = Field(default=None, description="未插入的附件与原因（如暗标分册不插带公司标识的附件）")


class BoundVolume(ResponseBody):
    is_finalized: bool
    finalized_by: str | None = None
    finalized_at: str | None = None
    snapshot_sha256: str | None = None


class ProjectExport(ResponseBody):
    id: str
    kind: Literal["internal", "submission", "internal_review"]
    check_id: str
    fingerprint: str
    created_at: str
    excludes_drafts: Literal[True]
    volumes: list[ExportVolume]
    status: Literal["valid", "stale", "failed"] = Field(
        description="valid 有效；stale 内容已改动或分册解锁（快照仍可下载）；failed 有分册生成失败，整批作废、无可下载文件")
    batch_no: str | None = Field(default=None, description="批次号：S（递交版）/ I（内部稿）+ 日期 + 当日序号")
    export_status: Literal["completed", "failed"] | None = None
    error_message: str | None = None
    failed_volume: Volume | None = None
    volume: Literal["technical", "business", "all"] | None = None
    created_by: str | None = None
    bound_volumes: dict[str, BoundVolume] | None = Field(default=None, description="本批次绑定的分册定稿记录")
    has_blockers: bool = False
    compliance_notice: str | None = None
    sha256: str | None = None
    format_metadata: dict[str, Any] | None = None
    is_submission: bool = False


class LibraryItem(ResponseBody):
    id: str
    company_id: str
    name: str
    type: LibraryType
    content: str
    valid_until: str | None
    status: ReviewStatus
    revision: int
    usable_as_evidence: bool
    reason: str
    source_tier: SourceTier = "own"
    is_restricted: bool = False
    is_long_term: bool = False
    valid_to: str | None = None
    partner_entity_id: str | None = None
    submitted_on: str | None = None


class TechnicalHeading(ResponseBody):
    level: int
    number: str
    title: str
    requirement_id: str | None = None
    task_id: str | None = None
    requirement_ids: list[str] = Field(default_factory=list)
    auto_mounted_ids: list[str] = Field(default_factory=list, description="初始编目确定性自动挂载归入本节的条款（允许用户可选微调）")
    constraint_ids: list[str] = Field(default_factory=list, description="节引用的约束，不计作重复主响应")
    digest_refs: list[str] = Field(default_factory=list, description="实际挂载的清单编号")
    rendering_genre: RenderingGenre = Field(default="narrative", description="节体裁：叙述、承诺函、偏离表或结构化表格")
    form_template_id: str | None = Field(default=None, description="关联的招标形式要求模板 ID")
    scoring_item_id: str | None = Field(default=None, description="对应评分项标识（如 S-02 或 S-02.1）")
    score_weight: float | None = Field(default=None, description="本节占技术分百分比")
    word_budget: dict[str, int] | None = Field(default=None, description="分值与条款密度加权后的字数区间 {min_words, target_words, max_words}")


class UnassignedRequirementItem(ResponseBody):
    requirement_id: str
    digest_id: str = ""
    kind: Literal["tech", "scoring"] = "tech"
    text: str = ""
    score_item: str = ""
    score: float | None = None
    source_page: int | None = None
    pool_origin: str = Field(default="", description="退回原因：user_removed=用户删章退回（自动挂载绝不再挂走）")


class FactValueObject(ResponseBody):
    """ISSUE-083 PR-2 §5.1：结构化事实条目；读时兼容旧字符串形态。"""
    value: str = ""
    source_kind: str = Field(default="", description="tender_clause|ledger|manual|model_candidate|scoring_row|legacy")
    source_ref: str = ""
    period_type: str = ""


ScalarFact = str | FactValueObject


class CommitmentEntry(ResponseBody):
    commitment_key: str = ""
    category: str = ""
    frozen_value: str = ""
    stance: str = ""
    tier: str = Field(default="T1", description="T0 招标强制 / T1 已登记可承诺 / T2 增值待拍板 / T3 法律资金类")
    evidence_status: str = ""
    owner_chapter_id: str = ""
    decision: str | None = None
    decision_note: str | None = None
    approved_by: str | None = None
    approved_at: str | None = None


class CommitmentDecisionRequest(RequestBody):
    decision: Literal["approve", "reject"]
    note: str = Field(default="", max_length=500, description="拍板意见")


class EvidenceGateItem(ResponseBody):
    section_key: str = ""
    section_number: str = ""
    category: str = ""
    quote: str = ""
    action: str = ""
    missing_sources: list[str] = Field(default_factory=list)
    release_key: str = ""


class EvidenceGateResult(ResponseBody):
    mode: str = ""
    items: list[EvidenceGateItem] = Field(default_factory=list)
    healed: int = 0
    blocked: int = 0


class GlobalFactSheet(ResponseBody):
    project_name: ScalarFact = ""
    client_name: ScalarFact = ""
    service_period: ScalarFact = ""
    warranty_period: ScalarFact = ""
    sla_response: ScalarFact = ""
    on_site_staff: ScalarFact = ""
    project_manager: ScalarFact = ""
    target_models: list[str] = Field(default_factory=list)
    tech_route: ScalarFact = ""
    sla_terms: dict[str, str] | None = None
    asset_profile: dict[str, str] | None = None
    scoring_decisions: dict[str, str] | None = None
    service_modules: list[dict[str, str]] | None = None
    asset_inventory: list[dict[str, str]] | None = None
    scoring_rules: list[dict[str, str]] | None = None
    frozen_at: str | None = None
    sla_slots: list[dict[str, Any]] = Field(default_factory=list, description="SLA/人数/频次量化承诺槽位（只读派生）")
    agency_name: str = Field(default="", description="角色锚定抽取的招标代理机构（只读派生）")
    identity_warnings: list[str] = Field(default_factory=list, description="采购人/项目名疑似代理特征的人工复核警示（只读派生）")
    commitment_ledger: dict[str, Any] | None = Field(default=None, description="冻结承诺账本（含 tier 分级）")
    fact_sources: dict[str, FactValueObject] | None = Field(default=None, description="事实条目来源元数据（只读派生，值域见 FactValueObject）")


class OutlineOrphanedContent(ResponseBody):
    number: str = Field(default="", description="旧目录编号；卷首内容为空")
    title: str = Field(description="未能匹配到新目录的旧标题")
    task_id: str = Field(default="", description="旧目录任务 ID（如有）")
    body: str = Field(description="已保留的原始正文，绝不静默丢弃")
    reason: str = Field(default="heading_not_in_new_outline", description="未匹配原因")


class TechnicalOutline(ResponseBody):
    title: str
    chapter_id: str
    outline_mode: OutlineMode = Field(default="topic", description="目录生成模式：scoring_mirror=评分镜像 / topic=主题模式；读时兼容旧快照")
    outline_mode_reason: str = Field(default="", description="选用该模式的透明原因（如回退主题模式的具体条件）")
    headings: list[TechnicalHeading]
    orphaned_content: list[OutlineOrphanedContent] = Field(default_factory=list, description="目录重排/模式切换后未匹配但已保留的原始正文；重建同名标题可回迁")
    missing: list[str] = Field(default_factory=list, description="还没有挂进目录的条款")
    unassigned_requirements: list[UnassignedRequirementItem] = Field(default_factory=list, description="未挂载池：删除或未分配到章节的评分点与技术要求")
    plan_validation: dict[str, Any] | None = None
    outline_source: str = Field(default="", description="model、rule 或 rule_fallback")
    tree_model_failed: bool = Field(default=False, description="编排目录的模型失败后用了规则替身")
    outline_reason: str = Field(default="", description="目录不是模型编的原因；模型目录为空")


class CoverageRow(ResponseBody):
    requirement_id: str
    task_id: str
    text: str
    risk_level: str = "medium"
    is_rejection_criterion: bool = False
    source_page: int | None = None
    source_filename: str | None = None
    outline_number: str | None = None
    outline_title: str | None = None
    response_status: str = "not_started"
    generation_status: str = "pending"
    response_type: Literal["comply", "exceed", "deviate", "not_applicable", "pending_review"] | None = None
    effective_response_type: Literal["comply", "exceed", "deviate", "not_applicable", "pending_review"] | None = Field(default=None, description="覆盖视图与矩阵同调的生效响应类型；人工优先，其次正文派生")
    response_type_source: Literal["manual", "derived", "none"] = Field(default="none", description="effective_response_type 来源")
    digest_id: str = Field(default="", description="清单编号：T-01 技术需求、S-01-1 评分要点")
    kind: Literal["tech", "scoring"] = "tech"
    score_item: str = ""
    score: float | None = None
    rag: dict[str, Any] | None = Field(default=None, description="本节检索摘要：status(hit/empty/skipped/failed)、query、history_hits、material_hits、tender_hits、top、error、searched_at")
    confirm_reasons: list[str] = Field(default_factory=list, description="需要人工确认的原因")
    verify_warnings: list[Any] = Field(default_factory=list, description="行级核验警示；任务级核验警示只在红线台聚合展示")
    dismissed_warnings_count: int = Field(default=0, description="已被人工忽略的核验警示条数")
    failure_reason: str = ""
    confirmed_at: str | None = None
    retryable: bool = False


class ResponseTask(ResponseBody):
    task_id: str
    title: str
    theme: str = ""
    requirement_ids: list[str] = Field(default_factory=list)
    response_strategy: str = "point_by_point"
    response_points: list[str] = Field(default_factory=list)
    rejection_requirement_ids: list[str] = Field(default_factory=list)
    generation_status: str = "pending"
    response_status: str = "not_started"
    verification_status: str = "unchecked"
    outline_number: str | None = None
    chapter_id: str | None = None
    rag: dict[str, Any] | None = None
    failure_reason: str = ""
    verify_warnings: list[Any] = Field(default_factory=list, description="本节核验警示（事实/SLA/跨章冲突），红线台聚合数据源")
    confirmed_by: str | None = None
    confirmed_at: str | None = None


class TechnicalKbLocalObservation(ResponseBody):
    source: Literal["local_registry"] = "local_registry"
    observed_at: str = ""
    local_state: str = ""
    local_count: int = 0
    local_synced_count: int = 0
    local_searchable_count: int = 0
    local_failed_count: int = 0
    local_disabled_count: int = 0
    local_pending_count: int = 0
    remote_status: str = "unverified"
    remote_count: int | None = None
    active_chunk_count: int | None = None


class TechnicalKbDataset(ResponseBody):
    name: str
    configured: bool
    doc_count: int | None = None
    status: str = ""
    observation: TechnicalKbLocalObservation | None = None


class TenderDatasetStatus(ResponseBody):
    name: str = ""
    configured: bool = False
    backend: str = ""


class TechnicalKbStatus(ResponseBody):
    history: TechnicalKbDataset
    material: TechnicalKbDataset
    tender: TenderDatasetStatus | None = None
    subkinds: dict[str, TechnicalKbDataset] = Field(default_factory=dict)
    datasets_status: dict[str, str] = Field(default_factory=dict)
    dataset_observations: dict[str, TechnicalKbLocalObservation] = Field(default_factory=dict)
    status_source: str = ""
    missing: list[str] = Field(default_factory=list)
    ready: bool = False


class TenderIndexStatus(ResponseBody):
    backend: str = ""
    dataset_name: str = ""
    chunk_count: int = 0
    skip_reason: str = ""


class WriterModelStatus(ResponseBody):
    name: str
    is_real: bool = False
    is_local: bool = False


class TechnicalRagAuditRow(ResponseBody):
    query: str = ""
    section: str = ""
    tender_searched: bool = False
    tender_hits: int = 0
    tender_dataset: str = ""
    history_searched: bool = False
    material_searched: bool = False
    history_hits: int = 0
    material_hits: int = 0
    skip_reason: str = ""
    top: list[dict[str, Any]] = Field(default_factory=list)
    product_scope: list[str] = Field(default_factory=list, description="当前小节经本标可信资产约束后的适用产品")
    product_scope_mode: str = ""
    product_scope_reason: str = ""
    consumed_handles: dict[str, dict[str, Any]] = Field(default_factory=dict, description="最终 Prompt 实际保留的来源句柄及字符数")
    prompt_consumed_counts: dict[str, int] = Field(default_factory=dict)
    candidate_counts: dict[str, int] = Field(default_factory=dict, description="入消费层前的实际候选数，不代表正文引用或已证实事实")
    routes: list[dict[str, Any]] = Field(default_factory=list, description="每路检索结果状态、已观测候选数及安全错误分类")
    dataset_observations: dict[str, TechnicalKbLocalObservation] = Field(default_factory=dict)
    local_registry_error: str = ""
    degraded_reason: str = ""
    degraded_datasets: list[str] = Field(default_factory=list)


class TechnicalQualitySectionHit(ResponseBody):
    task_id: str = ""
    outline_number: str = ""
    outline_title: str = ""
    reason: str = ""
    rewrite_hint: str = ""


class TechnicalQualityRule(ResponseBody):
    id: int
    name: str
    passed: bool
    status: Literal["passed", "warning", "pending"] = "passed"
    checked: bool = True
    detail: str = ""
    suggestion: str = ""
    affected_sections: list[TechnicalQualitySectionHit] = Field(default_factory=list)


class TechnicalQuality(ResponseBody):
    # deprecated：质量 8 条用户面自 ISSUE-083 PR-3 退役； schema 暂保留一个版本供旧客户端兼容。
    rules: list[TechnicalQualityRule] = Field(default_factory=list)
    passed: bool = False
    failed_count: int = 0
    review_titles: list[str] = Field(default_factory=list)
    warning: str = Field(default="", description="未达标可见警告；不恢复矩阵闸门，允许内部稿导出")
    total_count: int = 8
    covered_count: int = 0
    passed_count: int = 0
    warning_count: int = 0


class RedlineBoardSection(ResponseBody):
    key: str = ""
    number: str = ""
    title: str = ""


class RedlineBoardAction(ResponseBody):
    kind: str = ""
    label: str = ""
    target: str = ""


class RedlineBoardItem(ResponseBody):
    section: str = ""
    quote: str = ""
    detail: str = ""
    value: str = ""
    entry_id: str = ""
    task_id: str = ""
    warning: str = ""


class RedlineBoardGroup(ResponseBody):
    id: str
    category: str
    root_cause_code: str
    fact_key: str
    section: str = ""
    sections: list[RedlineBoardSection] = Field(default_factory=list)
    count: int = 0
    quote: str = ""
    action: RedlineBoardAction = Field(default_factory=RedlineBoardAction)
    items: list[RedlineBoardItem] = Field(default_factory=list)


class RedlineBoardCategory(ResponseBody):
    key: str
    title: str
    count: int = 0
    group_count: int = 0
    groups: list[RedlineBoardGroup] = Field(default_factory=list)


class RedlineBoard(ResponseBody):
    version: int = 1
    category_order: list[str] = Field(default_factory=list)
    categories: dict[str, RedlineBoardCategory] = Field(default_factory=dict)
    total_groups: int = 0
    total_items: int = 0


class FilteredClauseRow(ResponseBody):
    requirement_id: str
    text: str
    requirement_scope: Literal["non_technical", "fragment_filtered"]
    non_tech_category: str = ""
    fragment_reason: str = ""
    source_page: int | None = None
    source_filename: str | None = None


class Workspace(ResponseBody):
    revision: int
    input_fingerprint: str
    project: ProjectDetail
    stage: str
    files: list[TenderFile]
    requirements: list[Requirement]
    facts: list[ReviewedFact]
    conflicts: list[Conflict]
    chapters: list[WorkflowChapter]
    checks: list[ProjectCheck]
    exports: list[ProjectExport]
    jobs: list[Job]
    parse_confirmed: bool
    plan_confirmed: bool
    plan_confirmed_effective: bool = Field(default=False, description="读时派生：parse_confirmed 与 plan_confirmed 同时成立才有效；存量数据不批量迁移")
    source_fingerprint: str = ""
    parsed_source_fingerprint: str = ""
    technical_extract_empty: bool = Field(default=False, description="技术分册这次没有抽出技术条款")
    extract_degraded: bool = Field(default=False, description="抽取条款超过一半的块超时，结果不是完整抽取")
    scoring_extract_missing: bool = Field(default=False, description="原文含评分表但评分项疑似未抽出")
    scoring_fallback_truncated: bool = Field(default=False, description="评分表模型兜底输出被截断，评分项可能不完整")
    extract_timeout_count: int = Field(default=0, description="抽取条款超时的块数")
    extract_pages_read: int = Field(default=0, description="抽取条款成功读完的块数")
    extract_windows_attempted: int = Field(default=0, description="非空抽取窗口尝试数（区别于物理总页数）")
    outline_source: str = Field(default="", description="目录来源：model、rule 或 rule_fallback")
    tree_model_failed: bool = Field(default=False, description="编排目录的模型失败，目录为规则兜底")
    outline_reason: str = Field(default="", description="目录不是模型编的原因：模型编排中、未调用或失败；模型目录为空")
    outline_model_error: dict[str, Any] = Field(default_factory=dict, description="模型目录失败及逐批挂载诊断")
    technical_outline: TechnicalOutline | None = Field(default=None, description="技术分册的单章目录；创建时的技术方案不是这份目录")
    global_fact_sheet: GlobalFactSheet | None = Field(default=None, description="全书统一口径的全局项目事实表")
    technical_deviation_note: str = Field(default="", description="没有偏离表样表时的说明；有样表则为空")
    technical_needs_review: list[str] = Field(default_factory=list, description="正文偏离表述和矩阵不一致、或同一指标出现两个数字的小节")
    technical_kb: TechnicalKbStatus | None = Field(default=None, description="企业双库是否齐备")
    technical_quality: TechnicalQuality | None = Field(default=None, deprecated=True, description="deprecated：质量 8 条用户面已退役，恒为 null")
    response_tasks: list[ResponseTask] = Field(default_factory=list, description="响应任务（要求→章节映射）")
    coverage_rows: list[CoverageRow] = Field(default_factory=list, description="覆盖视图五行数据源")
    redline_board: RedlineBoard | None = Field(default=None, description="覆盖视图三栏红线台；任务级告警只在此聚合展示")
    form_requirements: list[FormRequirement] = Field(default_factory=list, description="ISSUE-084：招标形式要求与格式模板（偏离表、承诺函、固定样表、签署盖章、电子版）")
    form_compliance_checklist: list[dict[str, Any]] = Field(default_factory=list, description="ISSUE-084：商务/封装类形式要求检查清单（不塞入技术卷）")
    filtered_clause_rows: list[FilteredClauseRow] = Field(default_factory=list, description="已过滤的非技术/残句条款只读查阅区")
    tender_digest: dict[str, Any] | None = Field(default=None, description="三张清单：tech、scoring、rejection，带编号与原文页码")
    scoring_catalog: list[dict[str, Any]] = Field(default_factory=list, description="技术、商务、价格原始评分行清册（独立于技术目录）")
    scoring_catalog_audit: dict[str, Any] = Field(default_factory=dict, description="评分源行与分数核对：文件级观察值、声明总分、未解析行、冲突及 incomplete")
    plan_validation: dict[str, Any] | None = Field(default=None, description="生成计划确定性校验结果")
    technical_rag_audit: list[TechnicalRagAuditRow] = Field(default_factory=list, description="分节检索审计")
    tender_index: TenderIndexStatus | None = Field(default=None, description="本标索引状态，不含页正文")
    writer_model: WriterModelStatus | None = Field(default=None, description="正文模型名称与本地/真实标记")
    sla: ProjectSla | None = None
    writing_plan: WritingPlan
    team: Team
    permissions: ProjectPermissions
    human_queue_pending: int = Field(default=0, description="人工处理队列中待处理的问题数")
    omissions_pending: int = Field(default=0, description="兜底扫描中尚未处理的疑似遗漏数")
    project_status: ProjectStatusInfo | None = Field(default=None, description="项目状态；cancelled 时只读")


class StaffProfile(ResponseBody):
    degree: str | None = None
    major: str | None = None
    work_start: str | None = Field(default=None, description="参加工作年月（YYYY-MM-01）")
    years: int | None = None
    certificates: list[str] | None = Field(default=None, description="None 表示人员资料里没有证书信息")


class ProposedStaff(ResponseBody):
    id: str
    person_id: str
    person_name: str
    role: str
    position: Literal["A", "B"] | None = None
    is_key_person: bool = False
    profile: StaffProfile | None = Field(default=None, description="从人员资料正文读出的学历、专业、参加工作时间与证书")


class ProposedStaffResult(ResponseBody):
    revision: int | None = None
    staff: list[ProposedStaff]
    roles: list[str]
    r33: dict[str, Any] = Field(description="按当前拟派人员运行的 R33 结果（排人时即提示）")
    occupancy: list[dict[str, Any]] = Field(default_factory=list, description="同公司其他在投项目已拟派同一人（只提示，不锁定）")


class MutationResult(ResponseBody):
    revision: int
    deleted_file_id: str | None = None
    project: ProjectDetail | None = None
    file: TenderFile | None = None
    job: Job | None = None
    requirement: Requirement | None = None
    fact: ReviewedFact | None = None
    conflict: Conflict | None = None
    requirements: list[Requirement] | None = None
    facts: list[ReviewedFact] | None = None
    conflicts: list[Conflict] | None = None
    chapters: list[WorkflowChapter] | None = None
    check: ProjectCheck | None = None
    export: ProjectExport | None = None
    parse_confirmed: bool | None = None
    plan_confirmed: bool | None = None
    writing_plan: WritingPlan | None = None
    global_fact_sheet: GlobalFactSheet | None = None
    team: Team | None = None
    chapter: WorkflowChapter | None = None
    item: dict[str, Any] | None = Field(default=None, description="拆分后的主条目（条款或事实）")
    split_ids: list[str] | None = None
    merged_ids: list[str] | None = None
    suggestion: MergeSuggestion | None = None
    entry: CommitmentEntry | None = Field(default=None, description="承诺账本条目（拍板结果）")
    ledger_version: int | None = Field(default=None, description="承诺账本版本号")
    replacement: TenderFile | None = Field(default=None, description="设为被替代时的新版文件")
    rechecks: int | None = Field(default=None, description="旧版中人工改过、回到待确认由人核对的条目数")


class CheckList(ResponseBody):
    revision: int
    checks: list[ProjectCheck]


class JobsList(ResponseBody):
    jobs: list[Job]


class LibraryList(ResponseBody):
    revision: int
    items: list[LibraryItem]


class LibraryResult(ResponseBody):
    revision: int
    item: LibraryItem


SnippetSyncStatus = Literal["unsynced", "synced", "failed", "blocked"]
SnippetBlockCode = Literal[
    "real_report", "hardcoded_promise", "unknown_variable", "unpublished_body", "cross_company_reference"]


class SnippetPublicationCreate(RequestBody):
    product: str = Field(min_length=1, max_length=200)
    snippet_type: str = Field(min_length=1, max_length=200)
    variables: list[str] = Field(default_factory=list, max_length=100)
    source_group: str = Field(default="", max_length=200)
    boilerplate_group: str = Field(default="", max_length=200)
    draft_body: str = Field(default="", max_length=100_000)

    @field_validator("variables")
    @classmethod
    def variable_names(cls, values):
        if any(not value.strip() or len(value) > 80 or "{{" in value or "}}" in value for value in values):
            raise ValueError("变量名必须完整、不超过80字，且不能再包含变量括号")
        return values


class SnippetPublicationDraft(RequestBody):
    product: str | None = Field(default=None, min_length=1, max_length=200)
    snippet_type: str | None = Field(default=None, min_length=1, max_length=200)
    variables: list[str] | None = Field(default=None, max_length=100)
    source_group: str | None = Field(default=None, max_length=200)
    boilerplate_group: str | None = Field(default=None, max_length=200)
    draft_body: str | None = Field(default=None, max_length=100_000)

    @field_validator("variables")
    @classmethod
    def variable_names(cls, values):
        if values is not None and any(
                not value.strip() or len(value) > 80 or "{{" in value or "}}" in value for value in values):
            raise ValueError("变量名必须完整、不超过80字，且不能再包含变量括号")
        return values


class SnippetPublication(ResponseBody):
    id: str
    company_id: str
    product: str
    snippet_type: str
    variables: list[str]
    source_group: str
    boilerplate_group: str
    draft_body: str
    published_body: str
    draft_revision: int
    published_revision: int
    kb_sync_status: SnippetSyncStatus
    updated_at: str


class SnippetPublicationList(ResponseBody):
    items: list[SnippetPublication]


class SnippetBlockReason(ResponseBody):
    code: SnippetBlockCode
    message: str


class SnippetPublishResult(ResponseBody):
    item: SnippetPublication
    blocked: bool
    reasons: list[SnippetBlockReason]


class SnippetSyncResult(ResponseBody):
    item: SnippetPublication
    synced: bool


class SnippetMatchRequest(RequestBody):
    chapter_id: str | None = Field(default=None, description="可选关联合同章节 ID")
    chapter_title: str | None = Field(default=None, description="可选章节标题")
    scoring_points: list[str] = Field(default_factory=list, description="评分项要点或条款要求")
    query: str = Field(default="", description="检索补充查询词或上下文提示词")
    limit: int = Field(default=5, ge=1, le=20, description="最大召回数量")
    min_score: float = Field(default=0.05, ge=0.0, le=1.0, description="最低匹配相关度得分")
    model_config_id: str | None = Field(default=None, description="指定模型配置 ID，涉密项目校验")


class SnippetMatchItem(ResponseBody):
    snippet_id: str
    company_id: str
    product: str
    snippet_type: str
    source_group: str
    boilerplate_group: str
    published_revision: int
    original_body: str
    rendered_body: str
    variables: list[str]
    matched_variables: dict[str, str]
    missing_variables: list[str]
    score: float
    cite_tag: str
    citation_clause: str
    fingerprint: str
    cite_metadata: dict[str, Any]


class SnippetMatchResponse(ResponseBody):
    project_id: str
    chapter_id: str | None
    company_id: str
    total_matched: int
    items: list[SnippetMatchItem]
    extracted_fact_count: int
    has_missing_variables: bool


class V1Error(ResponseBody):
    code: str = Field(description="已冻结错误码；每个 code 只对应一个 HTTP 状态，见 OpenAPI components.x-error-status")
    message: str = Field(description="给用户阅读的中文说明")
    details: dict[str, Any] = Field(description="补充数据。current_revision 表示版本冲突时的当前版本；job_id 与 revision 表示失败任务；fields 是校验失败的字段位置；issues 是成组阻断项")
    traceId: str = Field(description="32 位十六进制请求编号，与响应头 X-Request-ID 相同；由服务端生成，不接受客户端传入")


def v1_error_responses(*statuses: int) -> dict:
    from .errors import STATUS_MEANING
    return {status: {"model": V1Error, "description": (
        f"{STATUS_MEANING[status]}。响应体为 code、message、details、traceId，traceId 与响应头 X-Request-ID 相同。"
        "code 与 HTTP 状态的唯一对应见 components.x-error-status。")}
        for status in statuses}


class TenderSearchRequest(RequestBody):
    query: str = Field(min_length=1, max_length=1000)
    enabled: bool | None = None
    top_k: int = Field(default=10, ge=1, le=50)
    clause_type: str | None = Field(default=None, max_length=50)


class TenderIndexingSwitchRequest(RequestBody):
    enabled: bool


class InjectTenderClausesRequest(RequestBody):
    slice_ids: list[str] | None = None
    slices: list[dict[str, Any]] | None = None


class AcceptAiSuggestionRequest(RequestBody):
    lease_token: str = Field(min_length=1, max_length=128, description="当前会话持有的独占编辑租约锁 Token")
    base_revision: int = Field(ge=1, description="客户端当前章节的版本号基准")
    suggested_text: str = Field(min_length=1, max_length=50_000, description="采纳并写入正文的 AI 润色建议改写内容")
    paragraph_id: str | None = Field(default=None, max_length=128, description="目标被润色/替换的段落编号，如 alpha-tech-p1")
    original_text: str | None = Field(default=None, max_length=50_000, description="被改写的段落/片段原文快照，用于一致性比对校验")
    citations: list[dict[str, Any]] | None = Field(default=None, description="本次润色建议所依据的公司证据或招标文件切片溯源引用")
    input_fingerprint: str | None = Field(default=None, max_length=128, description="输入上下文快照指纹")


class AcceptAiSuggestionResponse(ResponseBody):
    chapter_id: str
    project_id: str
    revision: int
    content: str
    paragraph_id: str | None = None
    updated_paragraph: dict[str, Any] | None = None
    paragraphs: list[dict[str, Any]]
    version_entry: dict[str, Any]
    incremental_check_status: str
    message: str


class ComplianceFinding(ResponseBody):
    finding_id: str
    paragraph_id: str
    claim_type: str = Field(description="声明类型：sla_metric、qualification、personnel、case_experience、general_promise")
    claim_text: str
    cited_evidence_id: str | None = None
    evidence_status: str = Field(default="valid", description="证据状态：valid、pending_verification、expired、missing_agreement、missing、cross_company")
    tender_clause_id: str | None = None
    document_id: str | None = Field(default=None, description="RAGFlow 原始文档 ID 或知识库来源文档 ID")
    chunk_id: str | None = Field(default=None, description="RAGFlow 原始分块 ID")
    is_discrepancy: bool = Field(default=False, description="是否判定为合规依据差距/异常项")
    discrepancy_type: str | None = Field(default=None, description="差距类型：cross_check_discrepancy 等")
    confidence_score: float = Field(ge=0.0, le=1.0, description="依据置信度得分 0.0 ~ 1.0")
    confidence_level: str = Field(description="置信度等级：high、medium、low、unsupported")
    risk_level: str = Field(description="风险等级：block（阻断）、warning（警告）、info（提示）")
    gap_description: str = Field(description="依据与声明差距诊断分析描述")
    suggestion: str = Field(description="针对性改进建议")


class ComplianceCrossCheckRequest(RequestBody):
    chapter_id: str | None = None
    model_config_id: str | None = None
    strict_mode: bool = True


class ComplianceCrossCheckResponse(ResponseBody):
    chapter_id: str
    project_id: str
    overall_confidence: float = Field(ge=0.0, le=1.0)
    compliance_status: str = Field(description="合规状态：compliant、warning、non_compliant")
    total_claims: int
    verified_claims: int
    warning_claims: int
    unsupported_claims: int
    discrepancy_count: int = Field(default=0, description="依据差距与异常项计数")
    findings: list[ComplianceFinding]
    checks_summary: dict[str, Any] = Field(default_factory=dict)
    checked_at: str
    message: str = "合规依据交叉核验与差距诊断完成"


class BatchGenerateChaptersRequest(RequestBody):
    chapter_ids: list[str] = Field(min_length=1, max_length=100)
    sync_execute: bool = False
    max_context_tokens: int | None = None
    snippet_matches_by_chapter: dict[str, list[dict[str, Any]]] | None = None




class MergeChecklistRow(ResponseBody):
    text: str
    source: str | None = None
    status: str | None = None


class MergeChecklistSection(ResponseBody):
    no: int
    item: str
    action: str
    rows: list[MergeChecklistRow]


class MergeChecklist(ResponseBody):
    export_id: str
    check_id: str | None = None
    project_name: str
    generated_at: str
    volumes: list[str]
    sections: list[MergeChecklistSection]


class MergeChecklistResponse(ResponseBody):
    checklist: MergeChecklist
    stale: bool


class BatchConfirmRequest(RequestBody):
    requirement_ids: list[str] = Field(min_length=1, max_length=500)


class ParseGate(ResponseBody):
    code: str
    label: str
    count: int
    blocking: bool = Field(description="false：只提示，不阻断确认")
    ok: bool


class ParseScoringGroup(ResponseBody):
    name: str
    score: float | None = None
    ids: list[str]
    pending: int


class ParseCategory(ResponseBody):
    no: int
    key: str
    label: str
    requirements: int
    facts: int
    total: int
    pending: int
    batch_allowed: bool = Field(description="星号、废标、资格三类为 false：必须逐条确认")
    groups: list[ParseScoringGroup] | None = Field(default=None, description="评分类：评分项及其得分要点")


class ParseReview(ResponseBody):
    categories: list[ParseCategory]
    requirement_categories: dict[str, str]
    fact_categories: dict[str, str]
    gates: list[ParseGate]
    can_confirm: bool
    parse_confirmed: bool
    confidence_threshold: float = Field(default=0.8, description="低于此置信度的条目高亮（公司设置 parse_confidence_threshold）")
    technical_extract_version: str | None = None
    current_extractor_version: str | None = None
    extract_degraded: bool = False
    scoring_extract_missing: bool = False
    scoring_fallback_truncated: bool = False
    reparse_hints: list[str] = Field(default_factory=list)
