为什么有这个文件：正式登记 ISSUE-084 经只读源码核查后定稿的架构设计与多智能体并行实施计划，作为 PR-0～PR-5 六个实施阶段的唯一设计真源。

它解决什么问题：避免评分细则扁平化丢失层级要素、评委纸质翻评找不到得分点、招标形式要求（偏离表/承诺函/签署盖章）与技术正文混轨，以及多智能体并行开发在共享契约与治理索引上的合并冲突。

# ISSUE-084 架构设计与多智能体并行实施计划（只读核查与代码级规划稿）

> **模式与边界声明**：本方案在只读源码核查模式（Plan Mode）下基于已合入 PR #80（`ISSUE-083` PR-3，`headRefOid=af121f8` / `mergeCommit=4501d26`）的最新 `origin/main` 编制。本轮未修改任何受控仓库代码、未新建任何分支或提交、未连接 `192.168.35.17` / `192.168.35.19` 任何服务与数据库。
>
> **工程可移植性约定**：文内所有源码位置一律使用相对仓库根路径（后端缩写相对 `backend/bid-core/icg/`，前端缩写相对 `frontend/web/src/`），不含任何盘符或用户目录路径。

> 关联：[ISSUE-084](../../../issues/ISSUE-084.md)；任务卡 [ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE](../../tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md)。

---

## 1. 现状代码核查与全链路数据流（内容 / 结构 / 形式三层统一归口 SSOT）

### 1.1 基于最新 `origin/main`（`af121f8`）的三层现状与痛点核查

经过 `ISSUE-083` 四阶段（PR #77～#80）收敛，系统已解决 RAG 选库失配、事实表来源污染、Evidence Gate 编造拦截、状态机绕行与三栏红线台问题；但在真实评委**拿着纸质标书或数百页 PDF 对照评分表与格式要求逐项评审**的场景下，源码核查暴露出“结构层、形式层与边界尾项”三大类断点：

| 维度 | 现行代码锚点与真实行为 | 真实评标痛点 / 缺陷根因 |
|---|---|---|
| **上游评分解析（扁平细则）** | `domain/scoring_table.py:35-45` `ScoringRow` 仅存扁平 `criteria[:400]`、`volume`、`response_mode`；`domain/technical_clause_extract.py:525` 与 `domain/technical_digest.py:268` 只拆 `S-xx-y` 短要点 | 单格内嵌 `(1)/(2)/(3)`、`（一）/（二）` 层级子项未结构化；父段总述限定词易丢失；评分备注中的“须提供某承诺函并加盖公章否则不得分”未与形式管线打通；缺四档/扣分阶梯（`grading_rubric`）与举证形式（`evidence_format`） |
| **上游格式区（只遮罩未分流）** | `domain/technical_clause_extract.py:65-111` `format_zone_offsets` + `mask_format_zones` 识别格式附录后直接置空白剔除；`domain/technical_volume.py:26,143` 仅用 `SAMPLE_TITLE = re.compile(r"偏离(?:说明)?表\|偏差(?:说明)?表")` 扫表名 | 遮罩格式区虽防止了样表占位值污染技术矩阵，但格式区内的《需求点对点应答表》《技术规格响应一览表》（不含“偏离”二字）、专项承诺函范本、固定样表、逐页盖章/骑缝章规则、电子版要求全部被丢弃或漏检 |
| **目录与体裁（主题归纳错位）** | `domain/technical_digest_outline.py:20-35` `SKELETON_SYSTEM` 让模型自创 10～14 个主题章名再分批挂 `T/S`；叶子节全部按同一种方案叙述体生成 | 章节名称和顺序与招标评分表脱节，评委需全书翻找评分项；评分备注要求独立出具《XX承诺函》时仍写成普通技术方案段落，缺少致送抬头、`特此承诺` 与签章落款导致直接扣 0 分 |
| **目视可达性与动态引用** | `domain/technical_section_prompt.py:670` 只列 `本节必答要点` 未做首段/子标题位置锚定；`domain/cross_dedupe.py:14,201` 写死静态字符串 `"相关机制见 1.2 节。"`；`infra/docx_style.py:364` 仅写行号书签 `_Toc000001` | 得分关键词埋在 2000 字长段中部，评委 3 秒扫读漏看；人工在编辑台重排目录后（`1.2` 变 `2.3`），去重承接句与偏离表章节号瞬间变成死链；卷首缺少带实时 `PAGEREF` 动态页码的《评标索引表》 |
| **PR #80 遗留 7 处边界尾项** | ① `scoring_table.py:358` 去重键不含 `volume`；② `scoring_table.py:489` `row.category or part_context` 丢商务分部；③ `human_queue.py:315` `recheck_chapter` 冲掉 `R31` 整卷缺口；④ `evidence_gate.py:496` 未绑定租户工商全称；⑤ `evidence_gate.py:440` `len(partners)==1` 按条目算而非按实体算；⑥ `technical_fact_sheet.py:459` 保存事实表不失效 `technical_verify`；⑦ `technical_verifier.py:828` 跨节 SLA 未复用 `metric_slots.compare` | 双分部同名同分项被吞、带细分类别的商务评分行误入技术卷、重检洗白未修红线、本企业工商全称持证误报缺口、单合作方多证书泛指误拦、改事实表后核验红标不消、等价单位（`1小时` vs `60分钟`）跨节误报冲突 |

---

### 1.2 内容 / 结构 / 形式三层统一 SSOT 全链路数据流

```text
招标文件 / 技术规范书 / 补遗澄清
  │ DeepDOC / 本地解析（tender_orchestrator.parse）
  ▼
[L0 原文真源] workflow.files[*].pages + format_zone_offsets(pages)
  │
  ├──► [通道 1：内容层] mask_format_zones 隔离样表污染
  │      ├─ 技术条款矩阵 workflow.requirements（matrix.py / technical_clause_cleaning.py）
  │      ├─ 废标五分流 tender_digest.rejection（triage ∈ {tech_redline, business, qualification, format, unclassified}）
  │      └─ 全局事实表 global_fact_sheet + 承诺账本 commitment_ledger（T0/T1/T2/T3）
  │
  ├──► [通道 2：结构层] 评分表五件套层级树（scoring_table.py -> technical_digest.scoring）
  │      ├─ volume ∈ {technical, business, price}（保留 part_name，跨分部去重不互吞）
  │      ├─ response_mode ∈ {narrative, evidentiary, hybrid}
  │      └─ 五件套：score + sub_items + required_phrases（父总述+子项）+ remarks_constraints + cross_references + evidence_format + grading_rubric
  │                   │（备注识别出形式约束时自动关联写入 form_requirements）
  │                   ▼
  └──► [通道 3：形式层] 格式区切片 + 全文形式句 + 评分备注 -> form_template_extract.py
         └─ 唯一形式真源 workflow.form_requirements（6 类通用 genre + 列语义角色 Schema + target_volume）
                      │
                      ▼
[规划层] 评分镜像大纲（outline_mode="scoring_mirror" 默认，无细分表优雅回退 "topic"）
  ├─ technical_outline.headings（绑定 scoring_item_id、rendering_genre、form_template_id、word_budget）
  ├─ document_blueprint & writing_blueprints（owned_themes + 分值/条款密度加权篇幅预算，预留 15% 结构余量）
  └─ 商务/封装类形式要求归入 form_compliance_checklist（绝不强塞技术卷）
                      │
                      ▼
[生成与确定性装配层] 按 rendering_genre 分流执行 -> 唯一正文真源 chapter.content
  ├─ narrative / structured_table：L2 注入【评分目视锚点】（标题/首段前160字/顶置表必现 required_phrases）
  ├─ commitment_letter：信函体裁 Prompt（称呼 + 逐条承诺 + 特此承诺 + 签章栏，受 T0~T3 & Evidence Gate 保护）
  ├─ deviation_table：不走自由长文生成，由 deviation_renderer 基于 Schema + SSOT 确定性装配（含 [[ref:task_id]]）
  └─ cross_dedupe：跨章重复段替换为动态锚点「相关机制详见第 [[ref:task_id]] 节。」
                      │
                      ▼
[L4 质检与原子导出层]
  ├─ redline_board.py（只读聚合）：扩展「评分目视可达性」「信函/偏离表形式合规」「内部节号断链」根因组
  ├─ Word 导出（docx_style.py + scoring_index_docx.py）：
  │    正式章节写稳定书签 _Sec_<id> -> 目录后自动合成《评标索引表》（实时章号 + PAGEREF 动态页码 / 商务分册双链）
  │    全文解析 [[ref:task_id]] 为实时章号 + 超链接，`w:updateFields=true`
  └─ 导出前结构 QA（export_qa.py + blob_store.py）：
       标题连续性防跳号/防丢标题 + 表格禁长占位符 + 孤立非技术拉丁词检查（豁免全大写技术符/工具词/常见缩写）
       本地落盘严格走「.tmp 写入 -> fsync -> 结构 QA 校验 -> os.replace 原子转正」
```

---

### 1.3 《旧逻辑复用与单轨收口说明》（严禁并存两套机制）

为严守单轨 SSOT 红线，以下 9 处存量机制明确执行**原地演进或单轨收口**，绝不制造“第三轨”：

1. **评分解析与清单单轨**：评分树五件套直接在 `domain/scoring_table.py`（`ScoringRow`）与 `domain/technical_clause_extract.py`、`domain/technical_digest.py`（`tender_digest.scoring`）上原地扩充字段，不新建平行 `scoring_tree` 表或第二套评分抽取器。
2. **格式区定位单轨**：`domain/form_template_extract.py` 直接调用 `technical_clause_extract.format_zone_offsets(pages)` 提取格式区文本块；`apply_technical_extract` 与 `technical_fact_prefill` 继续沿用同一 `format_zone_offsets` / `mask_format_zones` 阻断样表污染，不维护第二套格式区起止正则。
3. **偏离表样表发现与渲染单轨**：`domain/technical_volume.py:find_samples` 收口为兼容读取函数——优先从 `workflow["form_requirements"]` 读取 `genre == "deviation_table"` 记录并转换为渲染契约；仅当历史项目无 `form_requirements` 字段时回退旧扫描。若 `technical_outline` 已挂载 `rendering_genre == "deviation_table"` 正本节，`export_parts` 自动跳过文末重复拼接内嵌偏离表。
4. **卷首评分对照补丁退役收口**：`domain/export_sanitizer.py:73` `inject_scoring_scorecard`（旧版写死只认“评分对照”章名且只塞前 4 条规则的局部补丁）在启用卷首自动《评标索引表》后自动旁路跳过（仅对不含《评标索引表》的旧快照保留空安全兼容），彻底统一到 `domain/scoring_index_docx.py`。
5. **正文切节单轨**：全链路（蓝图记忆、蒸馏回流、偏离表提炼、目视可达性检查、红线台、导出 QA）切取小节正文 100% 调用 `technical_volume.section_body_for(content, outline, heading)`，严禁新增任何不传 `outline_heading_markers` 的裸正则切节。
6. **承诺与防编造门禁单轨**：`commitment_letter` 信函节与 `deviation_table` 偏离表响应完全复用 `domain/commitment_ledger.py`（T0～T3 分级与商务拍板）和 `domain/evidence_gate.py`（`scan_body` / `run_heal` / `gate_issues`），不另设“承诺函专用豁免白名单”。
7. **跨章引用单轨**：`domain/cross_dedupe.py`、蓝图跨节承接与确定性偏离表统一产出 `[[ref:task_id]]`，由共享纯函数模块 `domain/section_refs.py` 唯一负责解析与断链扫描。
8. **红线台聚合单轨**：目视可达性、形式合规与断链告警统一汇入 `domain/redline_board.py` 既有三栏（`technical_redline` / `numeric_conflict` / `manual_completion`），前端 `CoverageQualityPanel.tsx` 仅新增 `redlineRootCauseLabel` 文案映射，不增设独立弹窗或新质量面板。
9. **工作流门面零膨胀**：`domain/workflow_orchestrator.py` 当前为 349 行（门禁 `<= 350` 行），本轮**对 `workflow_orchestrator.py` 零行修改**；新增工作区字段统一走 `technical_outline.workspace_fields`，草稿持久化白名单统一走 `generation_orchestrator.VOLUME_DRAFT_KEYS`。

---

## 2. 关键数据结构与契约设计

### 2.1 评分树五件套 Schema（`domain/scoring_table.py` & `domain/workflow_schemas.py`）

```python
# domain/scoring_table.py — 原地扩展 ScoringRow，全部新字段带默认值，旧调用方 100% 兼容
@dataclass
class ScoringSubItem:
    sub_id: str                        # 稳定子项局部标识，如 "1", "2"（入 digest 后映射为 "S-01.1"）
    marker: str                        # 原文序号标记，如 "(1)", "（一）", "①", "1."
    title: str                         # 提炼的 4~24 字子项短标题（用于二级镜像小节标题）
    score: float | None = None         # 子项独立分值；原文仅父项给总分时为 None
    criteria: str = ""                 # 子项细则原文
    required_phrases: list[str] = field(default_factory=list)
    grading_rubric: dict[str, Any] = field(default_factory=dict)

@dataclass
class ScoringRow:
    item: str
    score: float | None
    criteria: str
    category: str
    page: int
    quote: str
    source: str = "table"              # table / flat / heuristic / llm
    volume: str = "technical"          # technical / business / price
    response_mode: str = "narrative"   # narrative / evidentiary / hybrid
    # ---- ISSUE-084 新增（默认空值，向后兼容） ----
    part_name: str = ""                # 显式来源分部：技术部分 / 商务部分 / 价格部分（防细分类别覆盖）
    parent_summary: str = ""           # 剥离子项序号前的父段总述要求
    sub_items: list[dict[str, Any]] = field(default_factory=list)
    required_phrases: list[str] = field(default_factory=list)      # 父段总述要素 + 子项要素去重保序合集
    remarks_constraints: list[dict[str, Any]] = field(default_factory=list)  # 备注形式硬约束（如须附承诺函/盖章）
    cross_references: list[dict[str, str]] = field(default_factory=list)     # 跨章节/跨评分项引用
    evidence_format: list[str] = field(default_factory=list)       # scheme_narrative / commitment_letter / certificate_scan / contract_invoice / test_report / screenshot_architecture / table_ledger
    grading_rubric: dict[str, Any] = field(default_factory=dict)   # {"mode": "tiered|deduction|binary|holistic", "tiers": [...], "deductions": [...], "zero_redlines": [...]}
```

### 2.2 招标形式要求与格式模板 Schema（`workflow["form_requirements"]`）

```python
FormGenre = Literal[
    "deviation_table",     # 应答/偏离/符合性对照表（按列结构语义识别，不限表名）
    "commitment_letter",   # 专项承诺函/保证书/声明函
    "structured_form",     # 固定列结构的资料/团队/设备/业绩样表
    "formal_deliverable",  # 检测报告/公证书/审计报告/原厂授权等书面形式交付要求
    "signature_seal",      # 签署盖章规则（法定代表人签章、逐页盖章、骑缝章、正副本鲜章）
    "electronic_file",     # 电子版介质、格式（Word/PDF）、命名与一致性要求
]

ColumnSemanticRole = Literal[
    "seq",                 # 序号
    "clause_no",           # 招标条款号/章节号
    "tender_req",          # 招标文件要求/技术参数原文
    "bid_response",        # 投标文件响应内容/应答详述
    "deviation_status",    # 偏离/响应状态枚举（无偏离/正偏离/负偏离/满足/响应）
    "section_page_ref",    # 投标文件对应章节号/页码
    "remark",              # 备注/说明/证明材料索引
    "custom",              # 其他行业特定扩展列（保留原表头名安全留白或按事实表映射）
]

class FormColumnSpec(ResponseBody):
    raw_header: str
    semantic_role: ColumnSemanticRole = "custom"
    required: bool = True

class FormRequirement(ResponseBody):
    template_id: str                   # 稳定哈希 ID：form-<sha1[:10]>
    genre: FormGenre
    title: str                         # 原文标题（仅用于展示/导出标题，不作硬匹配依据）
    origin: Literal["format_zone", "scoring_remark", "body_instruction"] = "format_zone"
    target_volume: Literal["technical", "business", "both", "packaging"] = "technical"
    placement: Literal["inline_section", "standalone_attachment", "business_volume", "packaging_check"] = "inline_section"
    columns: list[FormColumnSpec] = Field(default_factory=list)
    fill_rules: dict[str, Any] = Field(default_factory=dict)
    # fill_rules 标准键：scope_mode(all|deviations_only), comply_label(无偏离|满足|完全响应), exceed_label(正偏离|优于), deviate_label(负偏离|偏离), notes(list[str])
    salutation: str = ""               # 信函称呼，如 "致：{client_name}"
    body_mandates: list[str] = Field(default_factory=list)  # 信函必含承诺点
    closing_phrase: str = "特此承诺。"
    signature_block: list[str] = Field(default_factory=list)
    seal_rule: dict[str, Any] = Field(default_factory=dict)
    # seal_rule 标准键：official_seal(bool), legal_rep_sign(bool), every_page_seal(bool), paging_seal(bool), detail(str)
    electronic_spec: dict[str, Any] = Field(default_factory=dict)
    linked_scoring_ids: list[str] = Field(default_factory=list)
    source_ref: Source
```

### 2.3 大纲、蓝图体裁与篇幅预算字段扩展

- **`TechnicalOutline`（`workflow_schemas.py:1056`）扩展字段**：
  - `outline_mode: Literal["scoring_mirror", "topic"] = "scoring_mirror"`
  - `outline_mode_reason: str = ""`（如回退至 `"topic"` 时的透明说明）
- **`TechnicalHeading` & `OutlineHeadingInput`（`workflow_schemas.py:164, 964`）扩展字段**：
  - `rendering_genre: Literal["narrative", "commitment_letter", "deviation_table", "structured_table"] = "narrative"`
  - `form_template_id: str | None = None`
  - `scoring_item_id: str | None = None`（如 `"S-02"` 或 `"S-02.1"`）
  - `score_weight: float | None = None`（本节占技术分百分比）
  - `word_budget: dict[str, int] | None = None`（`{"min_words": 1200, "target_words": 1800, "max_words": 2300}`）
- **`PlanRequest`（`workflow_schemas.py:190`）扩展字段**：
  - `outline_mode: Literal["scoring_mirror", "topic"] | None = None`（允许前端一键切换镜像模式/主题模式重建草稿）

### 2.4 动态锚点协议 `[[ref:task_id]]` 与向后兼容策略

- **锚点语法**：`[[ref:<task_id>]]`（纯 ASCII 标记，不会与中文书名号、`{{fact:...}}` 变量或 `[标:...]` 引用冲突）。
- **解析规则（`domain/section_refs.py`）**：
  - `format_section_ref(task_id: str) -> str`：返回 `f"[[ref:{task_id}]]"`。
  - `resolve_section_refs(text: str, outline: dict, *, for_docx_hyperlink: bool = False) -> tuple[str, list[dict]]`：
    1. 建立 `task_id -> heading` 实时索引；
    2. 命中有效 `task_id` 时替换为实时 `heading["number"]`（自动折叠相邻重复的 `"第"` / `"节"`，保证 `"详见第 [[ref:task_1]] 节"` 渲染为 `"详见第 2.3 节"`）；当 `for_docx_hyperlink=True` 时生成内部标记供 `docx_markdown` / `docx_style` 渲染为指向 `_Sec_<task_id>` 书签的 Word 原生跳转超链接；
    3. 当 `task_id` 被删节不存在时，安全替换为 `"相关章节"`（绝不在导出稿裸露 `[[ref:...]]`），同时追加断链审计 `{"kind": "dangling_anchor", "task_id": task_id}` 供红线台展示。
- **零迁移向后兼容保证**：
  - 不新增任何 Alembic 数据库表迁移；`demo_state_entry` / `workflow` JSON 读时缺省补默认：
    * 存量已生成或已确认项目缺 `outline_mode` 时，读时推断为 `"topic"`，绝不强行重排覆盖用户已确认的旧目录；新执行 `parse` 的项目默认走 `"scoring_mirror"`；
    * 存量 `heading` 缺 `rendering_genre` 时默认 `"narrative"`；
    * 存量 `ScoringRow` / `tender_digest.scoring` 缺 `sub_items` / `required_phrases` 时，读时由 `criteria` 即时轻量派生基础短语，保证红线台与《评标索引表》在存量快照上零报错运行。

---

## 3. 上游解析链路设计（评分树 + 形式模板语义分流 + PR #80 评分尾项）

### 3.1 评分表五件套层级树演进（`domain/scoring_table.py` + `domain/technical_clause_extract.py`）

1. **单格内嵌层级子项解析器 `parse_criteria_hierarchy(criteria: str, total_score: float | None)`**：
   - 支持四族常见同级序号模式（按优先级择一匹配，防止跨层误切）：
     * 族 A：中文括号序号 `（一）（二）...` / `(一)(二)...`
     * 族 B：阿拉伯括号序号 `（1）（2）...` / `(1)(2)...`
     * 族 C：带圈数字 `①②③...`
     * 族 D：行首/分号后点顿号 `1. / 2.` 或 `1、/ 2、`（**防误拆硬守卫**：要求至少连续命中 `1` 和 `2` 两个递增序号，且序号后紧跟非数字中文词，彻底排除 `1.5倍`、`7×24`、`2.2.4条` 等数值/条号干扰）。
   - 切分结果：
     * 首个序号之前的文本清洗为 `parent_summary`（例如 `"围绕系统架构高可用设计、容灾切换演练及监控告警体系进行评审："`）；
     * 各序号切片构造 `ScoringSubItem`：自动抽取子项内嵌小分（如 `（1）监控体系（2分）：...` -> `score=2.0`）与短标题 `title`（取冒号/逗号前名词主干，控制在 4～22 字）。
2. **五件套抽取器 `build_scoring_five_pack(row: ScoringRow)`**：
   - **`required_phrases`**：从 `parent_summary`（提取 `"围绕/包含/涵盖/针对……等"` 中的并列宾语词组）+ 各 `sub_items` 的 `title` 及关键受控名词短语合并去重；剔除 `"方案合理/内容完整/得满分/酌情扣分/横向对比/优/良/中/差"` 等打分套话。
   - **`grading_rubric`**：结构化识别四类赋分逻辑：
     * `tiered`：提取档位词（如一档/优、二档/良、三档/中、四档/差）及对应分值区间与定性差异词；
     * `deduction`：提取 `"每缺一项扣 X 分"`、`"每有一处不满足扣 X 分"`、`"扣完为止"`；
     * `zero_redlines`：提取 `"未提供……不得分/计 0 分"` 一票归零条件。
   - **`remarks_constraints` & 自动桥接 `form_requirements`**：
     * 识别评分标准或表格备注列中出现的硬形式要求（通用句式正则 + 模型 `scoring` 辅助字段）：如 `"须提供/出具……承诺函/声明书/保证书"`、`"加盖投标人公章/鲜章"`、`"附检测报告/截图/架构图"`；
     * 在 `technical_clause_extract.apply_technical_extract` 阶段调用 `sync_scoring_remark_forms(workflow, final_scoring_rows, file_id)`，将评分备注中的承诺函/固定证明形式自动注册或合并到 `workflow["form_requirements"]`（`origin="scoring_remark"`, `linked_scoring_ids=[S-id]`），实现「评分表备注要求承诺函 → 形式库有记录 → 蓝图自动排承诺函节 → 红线台核验落款盖章」的全自动闭环！
   - **`cross_references` & `evidence_format`**：识别 `"详见第X章第Y节"` 等条款映射关系，以及 `scheme_narrative` / `commitment_letter` / `certificate_scan` / `contract_invoice` / `test_report` / `screenshot_architecture` 举证形式枚举。

### 3.2 PR #80 遗留 2 处 `scoring_table.py` 边界尾项精准修复

1. **尾项 #1：双分部同名同分去重保留来源分部**
   - **定位**：`domain/scoring_table.py:349-363` `normalize_scoring_rows`、`domain/technical_clause_extract.py:585-623, 1417-1479`、`domain/technical_digest.py:292-302`。
   - **修改方案**：
     * `normalize_scoring_rows` 去重键改为 `key = (row.volume, _scoring_item_key(row.item), row.score)`；
     * `parse_scoring_tables:491` 不再在解析阶段直接丢弃 `商务部分/价格部分` 的评分行（审计计数 `skipped_business` 改为 `non_technical_rows` 统计），而是携带准确的 `row.volume ∈ {"business", "price"}` 完整保留输出；下游由 `technical_scope.scoring_volume_allows_mount`（PR #80 已落地！）统一拦截商务/价格评分行不进技术挂载，同时让卷首《评标索引表》能拿到完整的技术 + 商务 + 价格全量评分清单！
     * `technical_clause_extract.py` 合并去重增加分部同源判断：`scoring_volume` 不同的同名评分行（如技术部分 `团队配置（4分）` 与商务部分 `团队配置（4分）`）绝不合并互吞。
2. **尾项 #2：带细分类别的商务评分行不丢失商务分部**
   - **定位**：`domain/scoring_table.py:290-295, 486-494`。
   - **修改方案**：
     * `_row_from_cells` 返回未过早定性 `volume` 的原始行；在 `parse_scoring_tables` 第 489 行设置 `row.part_name = part_context`，若 `part_context` 非空且不在 `row.category` 内，拼合为 `row.category = f"{part_context}·{row.category}" if row.category else part_context`；
     * 随后再调用 `annotate_scoring_row(row)`；`scoring_volume()` 置顶判断 `row.part_name`（`"商务部分"` -> `"business"`，`"价格部分"` -> `"price"`），即便细分类别列写的是 `"服务保障"`、`"综合实力"` 等中性或主观词，也 100% 锁定 `volume="business"`，绝不漂移进技术分册。

### 3.3 形式要求与格式模板语义提取（新增 `domain/form_template_extract.py`）

**核心铁律**：**0 样本硬编码、0 固定表名匹配**，100% 依靠「结构拓扑特征 + 列角色语义 + LLM JSON 语义分类（无模型时确定性结构分类兜底）」，跨 IT、医疗、工程、制造、政务全行业通用。

1. **输入分流采集（三源合一，不碰技术矩阵）**：
   - 源 A：调用 `technical_clause_extract.format_zone_offsets(pages)` 精确切出招标文件「投标文件格式 / 响应文件格式」区域内的全部文本与 Markdown 管道表，按二级样表标题/附件边界切分为独立候选模板单元（Candidate Blocks）；
   - 源 B：扫描格式区外的投标人须知前附表、编制要求、封装签署章节中命中签署盖章/份数/电子版/装订顺序的形式指令段；
   - 源 C：汇入 `3.1` 评分表 `remarks_constraints` 识别出的备注形式要求。
2. **结构特征识别器（无标题依赖）**：
   - **表格列角色分类器 `classify_table_columns(headers: list[str], sample_rows: list[list[str]], nearby_notes: str)`**：
     * 对任意管道表的每个表头格映射 `ColumnSemanticRole`：
       - `seq`：序号/编号/No.
       - `clause_no`：条款号/章节号/原条号/指标项号
       - `tender_req`：招标要求/采购需求/技术规格/招标参数/评审内容/功能要求
       - `bid_response`：投标响应/响应内容/投标参数/应答说明/实现方式/投标规格
       - `deviation_status`：偏离/偏差/响应情况/符合性/是否满足/偏离程度
       - `section_page_ref`：对应页码/所在章节/索引位置/证明文件位置
       - `remark`：备注/说明/佐证说明
     * **通用 `deviation_table` 判定准则**：只要一张表同时具备 `tender_req`（或 `clause_no`）+ `bid_response` + `deviation_status`（或表注含正负偏离/逐条响应填写规则），**无论其表名叫《技术要求响应表》《规格点对点应答表》《偏离一览表》还是《附件五》**，一律判定为 `genre="deviation_table"`！
     * 若表格具备 ≥2 个业务属性列（如姓名/职务/资质、项目名称/金额/业主、设备名称/数量/产地）且不含 `deviation_status` 列，判定为 `genre="structured_form"`。
   - **信函特征识别器 `detect_letter_structure(block_text: str)`**：
     * 命中「致送称呼行（`致：/敬启者`）+ 第一人称承诺/声明引导语 + 结语（`特此承诺/特此声明/谨此保证`）+ 签署盖章块」四要素中 ≥2 项（且非授权委托书/投标函报价主函，或若是投标函则标 `target_volume="business"`），判定为 `genre="commitment_letter"`，抽取 `salutation`、`body_mandates`、`closing_phrase`、`signature_block`。
   - **`signature_seal` / `electronic_file` / `formal_deliverable` 提取器**：
     * 结构化解析 `every_page_seal`（每页盖章/逐页加盖公章）、`paging_seal`（骑缝章）、正副本份数、U盘/电子版格式（PDF 签章扫描件 + Word 可编辑版）及第三方检测报告/公证书交付形式。
3. **LLM 语义精修与 `target_volume` 分卷裁决**：
   - 在 `tender_orchestrator.parse` 事务外（与 `extract_with_model` 同级，使用 `EXTRACT_CALL` 关闭思考模式、`json_mode=True`），将候选模板摘要块批量送入本地模型做单次轻量语义校验：补全复杂合并表头的 `semantic_role`、`fill_rules`（如正偏离/无偏离枚举字面值）及 `target_volume ∈ {technical, business, both, packaging}`；
   - 无本地模型或超时时，100% 由上述确定性结构分类器独立完成，记录 `form_extract_audit`，绝不吞错。

---

## 4. 大纲、蓝图、分体裁生成与确定性渲染设计

### 4.1 评分镜像大纲设计（新增 `domain/scoring_mirror_outline.py`，接入 `domain/technical_digest_outline.py` & `domain/technical_outline.py`）

1. **模式选择与优雅回退 `select_outline_mode(workflow, requested_mode=None)`**：
   - 从 `build_digest(workflow)["scoring"]` 筛选 `volume == "technical"` 且 `response_mode in ("narrative", "hybrid")` 的技术可写评分项列表 `tech_scoring`；
   - 若 `requested_mode == "topic"`：走既有 `plan_technical_outline` 主题模式；
   - 若 `requested_mode in (None, "scoring_mirror")`：
     * 当 `len(tech_scoring) >= 2`（或 `len(tech_scoring) == 1` 且 `len(tech_scoring[0]["sub_items"]) >= 2`）且非 `non_detailed_scoring_method` 时，采用 `outline_mode = "scoring_mirror"`；
     * 否则自动回退至 `outline_mode = "topic"`，写入 `outline_mode_reason = "本项目无细分技术评分表（最低价法或单一综合项），已自动回退主题目录模式"`。
2. **评分镜像树生成算法 `build_scoring_mirror_tree(workflow, digest, model=None)`**：
   - **Step 1（主干严格镜像评分表原顺序）**：
     * 按 `tech_scoring` 在招标评标办法中的原始页码与行序遍历每项 `S_i`：
       - 生成一级章 `L1`：标题为规范化后的 `S_i.item`（剥离分值括号、序号前缀，保留评委熟悉的评分项原词，不再触发主题模式的 `_title_copies_point` 误杀拦截！），记录 `scoring_item_id = S_i.id`；
       - 若 `S_i.sub_items` 数量 `>= 2`：按原顺序将每个子项映射为 `L2` 叶子节（`scoring_item_id = S_i.sub_id`）；
       - 若 `S_i.sub_items` 为空：检查挂载至该评分领域的 `T-xx` 条款是否含明确分产品/分模块层级（≥2 个并列子模块），有则拆为 `L2` 模块子节，无则在该 `L1` 下创建 `1～2` 个结构化 `L2` 执行节（严格遵守 `technical_outline.enforce_leaf_mounts`“父章不直接挂任务，全部写作任务落在叶子节”的不变量）。
   - **Step 2（非评分技术条款 `T-xx` 精准归位）**：
     * 优先按 `S_i.cross_references` 明示条号直接挂载到对应评分镜像节；
     * 剩余 `T-xx` 若存在本地模型，仅调用原阶段二 `MOUNT_SYSTEM`（骨架已由评分表 100% 确定锁定，模型只做 `T-xx -> 镜像叶子` 语义归类，耗时减半且骨架零幻觉！）；无模型时调用 `outline_auto_mount.auto_mount_remaining` 按词袋/主题确定性挂载；
     * 确实不属于任何评分项的强制性技术条款（如独立保密移交或验收交付），收束为评分章之后的独立技术保障章；若首章非总体理解且存在大量项目背景/资产范围条款，前置「项目理解与总体实施方案」章。
   - **Step 3（形式体裁节挂载）**：
     * 遍历 `workflow["form_requirements"]`：
       - 若某技术评分项绑定了 `genre == "commitment_letter"` 且 `target_volume in ("technical", "both")`：在对应评分一级章末尾追加 `L2` 叶子节 `《{form.title}》`（`rendering_genre="commitment_letter"`, `form_template_id=form.template_id`），原技术方案小节保持 `rendering_genre="narrative"` 专注阐述可执行机制；
       - 若存在 `genre == "deviation_table"` 且 `target_volume == "technical"` 且 `placement == "inline_section"`：按招标 `format_order` 位置（首章或末章）挂载独立节点（`rendering_genre="deviation_table"`, `form_template_id=form.template_id`）；
       - `target_volume in ("business", "packaging")` 的文书一律不入技术大纲，记入 `workflow["form_compliance_checklist"]`。

### 4.2 蓝图体裁调度与分值加权篇幅预算（`domain/technical_blueprint.py`）

1. **体裁调度字段**：`build_document_blueprint` 为每个 `sections[key]` 输出 `rendering_genre`、`form_template_id`、`scoring_item_id`、`required_phrases`、`grading_rubric`。
2. **篇幅预算公式（总目标取合理区间中部，预留 15% 结构余量）**：
   - 设招标页数硬上限为 `P_max`（未限定时按全卷叶子节规模取基准容量）：
     * 版式结构预留系数 `RESERVE_RATIO = 0.15`（预留 15% 给封面、目录、卷首《评标索引表》、标题段前段后间距、Markdown 表格行高膨胀）；
     * 可用正文总字符目标 `W_usable = round(W_cap * (1 - 0.15))`，定位于合理区间中部；
   - 非叙述节先行锁定配额：
     * `deviation_table` 节：由确定性渲染行数决定，不占模型生成预算（`target_words = 0`）；
     * `commitment_letter` 节：固定精炼区间 `{"min_words": 400, "target_words": 650, "max_words": 900}`；
   - 剩余叙述节 `i ∈ NarrativeLeaves` 按**「65% 评分分值权重 + 35% 挂载条款密度（平方根阻尼防堆叠节爆炸）」**分配：
     * 分值权重 `s_i = leaf_score_i / max(1.0, sum_tech_scores)`（无分值的前导/保障节给保底权重 `0.35 / N`）；
     * 密度权重 `d_i = sqrt(max(1, len(req_ids_i))) / sum_j sqrt(max(1, len(req_ids_j)))`；
     * 合成权重 `w_i = normalize(0.65 * s_i + 0.35 * d_i)`；
     * 单节目标字数 `target_i = clamp(round(W_remaining * w_i / 50) * 50, 800, 3200)`，`min_words = round(target_i * 0.8)`，`max_words = round(target_i * 1.15)`；
     * 联动 `technical_volume._section_profile`：`target_i >= 2200` 用 `SECTION_CORE_CALL (max_tokens=4096)`，`1300 <= target_i < 2200` 用 `SECTION_NORMAL_CALL (max_tokens=2048)`，`target_i < 1300` 或 `commitment_letter` 用 `SECTION_BRIEF_CALL (max_tokens=1200)`。

### 4.3 L2 分体裁 Prompt 与评委目视可达性锚定（`domain/technical_section_prompt.py`）

1. **`narrative` / `structured_table` 节 —— 新增 P1 必保块 `【评分目视锚点】`**：
   - 在 `BLOCK_PRIORITY` 中注册 `"评分目视锚点": 1`（最高优先级，`PROMPT_BLOCK_CAPS["评分目视锚点"] = 450`，`DROP_STAGES` 永不丢弃）：
   - 当本节存在 `required_phrases` 时，构造指令：
     ```text
     【评分目视锚点】
     本节对应评分项（权重 X%），评委将在纸质/PDF 标书中快速扫读定位以下必备要素短语：
     - 必备露出要素：{phrase_1}、{phrase_2}、{phrase_3}...
     位置硬约束：上述每个要素短语必须直接出现在【本节编号子标题（如 {section_no}.1 {phrase_1}实施方案）】或【本节第一自然段前 120 字的核心结论句（关键短语用 **加粗** 标出）】或【节首顶置摘要表首列】，严禁深埋在长段中间！
     高分档落实要求：{rubric_action_guidance}
     ```
   - **注意与导出净化的配合**：检视 `domain/export_sanitizer.py:187,218` 发现当前 `sanitize_body` 第 218 行调用了 `strip_literal_stars(out)` 会把所有 `**加粗**` 剥成纯文本！在 `ISSUE-084` 中修正这一细节：`sanitize_body` 对**成对闭合的合法 `**短语**`** 保留给 `infra/docx_markdown.py:37` `runs()` 转为原生 Word `<w:b/>` 加粗，仅剥离**未闭合孤立星号**和**行首伪标题星号**，让首段核心句在导出的 Word 里真正呈现黑体/加粗目视高亮！
2. **`commitment_letter` 节 —— 专用信函 System Prompt `COMMITMENT_LETTER_SYSTEM`**：
   - 新增 `section_system_for_genre(bidder_self_name: str, rendering_genre: str = "narrative") -> str`：
   - 当 `rendering_genre == "commitment_letter"` 时启用 `COMMITMENT_LETTER_SYSTEM`：
     * 严禁输出技术 SOP 流程图或架构表；
     * 严格按正式投标承诺函四段结构输出：
       1. 顶格致送称呼：`致：{client_name}`（未定业主名时写 `[待人工补充：采购人名称]`）；
       2. 承诺导语：围绕 `{project_name}` 及对应条款/评分要求郑重承诺；
       3. 编号承诺正文（`一、/ 二、/ 三、` 或 `1. / 2. / 3.`）：逐条落实本节挂载要求及 `commitment_ledger` 中 `T0/T1` 冻结值；**严守 `ISSUE-083` 边界**：`T2` 未拍板增值项必须写 `[待商务确认：具体增值项]`，严禁擅自生成 `"不可撤销/无条件/无限连带赔偿/放弃抗辩"` 等 `T3` 越权法律措辞；
       4. 独立结语行：`特此承诺。`；
       5. 规范签署盖章栏（按提取模板 `signature_block` / `seal_rule` 渲染投标人盖章位、法定代表人/授权代表签章位与日期留空槽）。

### 4.4 偏离表确定性装配引擎（新增 `domain/deviation_renderer.py`）

- **`deviation_table` 节绕过自由写作大模型**：在 `technical_volume.py:_draft_one` / `write_volume` 中：
  1. 先并发/顺序完成所有 `narrative` 与 `commitment_letter` 叶子节的正文生成；
  2. 最后对 `rendering_genre == "deviation_table"` 叶子节（及导出时的独立偏离表附件）调用 `deviation_renderer.render_deviation_table(workflow, content, form_template, model=provider)` 确定性装配：
     - **列精确路由**：严格按 `form_template.columns[*].semantic_role` 填列，彻底消除旧 `_cell` 因表头出现“偏离说明表条款”而误判列类型的历史顽疾；
     - **SSOT 数据源**：偏离状态列取自 `effective_response_type(row)` 映射为 `fill_rules` 规定的枚举词（如 `"无偏离"` 或 `"完全响应"`），**零负偏离自动产出**；应答简述列单向提炼自本标已生成小节正文 + `commitment_ledger` 冻结值（仅未命中子集走既有带全通过缓存保护的 `technical_deviation_llm.refine_deviation_fallbacks`）；
     - **动态章节与页码引用**：`section_page_ref` 列统一填入 `"详见第 [[ref:{task_id}]] 节"`，导出 Word 时自动转成实时章号 + `PAGEREF` 动态页码。

### 4.5 Word 导出自动《评标索引表》+ `PAGEREF` 动态页码 + 动态锚点（`domain/scoring_index_docx.py`、`infra/docx_style.py`、`infra/docx_markdown.py`）

1. **正式章节稳定书签（`infra/docx_style.py` & `infra/docx_markdown.py`）**：
   - `Block` 数据类新增可选字段 `bookmark_id: str = ""` 与 `cell_xml_runs` 支持；
   - 当渲染确认目录正式章节标题（`level <= 3`）时，除目录使用的 `_Toc000001` 外，按章节号稳定生成书签 `_Sec_1`、`_Sec_1_1`（如 `1.2` -> `_Sec_1_2`，合法 Word 书签名：字母下划线开头、仅含字母数字下划线、长度 `<= 40`），写入双书签起止标签。
2. **目录后自动合成卷首《评标索引表》（`domain/scoring_index_docx.py`）**：
   - 在 `docx_style.build_docx` 中新增可选参数 `scoring_index_xml: str = ""`：插入在 `toc` 分节之后、`body` 正文第一章之前（共享正文阿拉伯数字页码节或位于正文首页顶部）；
   - 遍历全项目评分项（含 `technical`、`business`、`price` 全三分流项，确保评委手拿一份索引表即可看清整套评分去向）：
     * **叙述型技术项（`volume="technical", response_mode="narrative"`）**：对应章节列填实时 `"第 X.Y 节 {title}"`（带 `w:hyperlink w:anchor="_Sec_X_Y"`），页码列写入复合域 `PAGEREF _Sec_X_Y \h`；若有多个子项映射到 `X.1 ~ X.3`，按子项分行精确指到二级小节页码！
     * **混合型技术项（`volume="technical", response_mode="hybrid"`）**：**双链标注**——对应章节列写 `"技术方案详见本册第 X.Y 节；客观业绩/证书原件详见《商务分册》对应证明材料节"`，页码列输出本册 `PAGEREF _Sec_X_Y \h` + `" / 商务分册"`；
     * **纯举证项 / 商务项（`response_mode="evidentiary"` 或 `volume="business"`）**：对应章节列填 `"详见《商务分册》资信及证明材料相关章节"`，页码列填 `"详见商务分册"`；
     * **价格项（`volume="price"`）**：对应章节列填 `"详见《报价文件 / 开标一览表》"`，页码列填 `"详见报价文件"`；
   - `word/settings.xml` 保持 `<w:updateFields w:val="true"/>`（`docx_style.py:428` 已具备），Word / WPS 打开文档时自动计算并填入真实物理页码。
3. **`[[ref:task_id]]` 解析与自由正文断链扫描（`domain/section_refs.py`）**：
   - `cross_dedupe.py:14,201` 将 `_REFERENCE_TEMPLATE` 升级为 `"相关机制详见第 [[ref:{task_key}]] 节。"`（回退无 `task_id` 时用节号）；
   - 导出前统一调用 `resolve_section_refs` 替换为最新章号；
   - `scan_internal_section_refs(content, outline)` 扫描自由正文中的 `"第 X.Y 节"` / `"见 X.Y.Z 节"`：
     * **外部文献前置词豁免白名单（前视窗口 20 字）**：`招标文件|采购文件|磋商文件|询价文件|比选文件|技术规范|需求书|任务书|合同|协议|附件|附表|前附表|须知|评标办法|评分表|标准|规范|GB|ISO|IEC|法|条例|规定` —— 命中任一前置词即判定为外部引用，100% 放行；
     * 命中 `"本方案/本册/前文/后文/上文/下文/详见第"` 等内部指向语境且目标节号不在当前 `outline` 正式标题与该节内嵌合法子标题集合中时，记录为内部断链。

---

## 5. 红线台扩展、导出结构 QA 与 PR #80 5 处尾项收口设计

### 5.1 L4 红线台扩展（`domain/redline_board.py` + `project/coverage-quality-core.ts`）

严守**按根因聚合、绝不刷屏**原则，在既有三栏下扩展 4 个高信噪比根因码：

| 归属栏位 | 新增 `root_cause_code` | 前端标签 | 判定口径与聚合粒度 | 处理动作 `action` |
|---|---|---|---|---|
| `technical_redline` | `scoring_phrase_missing` | `评分要素缺失` | 绑定评分项的 `narrative/hybrid` 节，其 `required_phrases` 在整节标题与正文中完全未出现（经去虚词词干归一比对）；按**小节**聚合为 1 组 | `jump_section` 跳到该节补写 |
| `manual_completion` | `scoring_visual_buried` | `评分要素埋没` | `required_phrases` 在正文后部出现，但未出现在**本节标题 / 编号子标题 / 首段前 160 字 / 节首顶置表首列**；按**小节**聚合为 1 组 | `jump_section` 跳到该节提炼首段加粗锚点 |
| `technical_redline` | `form_compliance_invalid` | `形式合规缺口` | ① `commitment_letter` 节缺称呼/承诺正文/`特此承诺`/签章栏四要素之一；② `deviation_table` 列结构不匹配、枚举越界或出现负偏离；③ 自由正文存在内部断链章节号 `broken_internal_section_ref` | `jump_section` 定位修复 |
| `manual_completion` | `form_seal_packaging` | `签章与封装提醒` | `form_requirements` 检出逐页盖章/骑缝章/公证原件/商务卷必交函件等线下封装硬约束，全书聚合为 **1 条**核对提示 | `jump_section` / 查看形式清单 |

### 5.2 导出前结构 QA 与本地原子落盘（新增 `domain/export_qa.py` + `infra/blob_store.py`）

1. **`verify_docx_structure(docx_bytes: bytes, outline: dict | None, workflow: dict | None) -> dict`**：
   - **Check 1（标题编号树连续性 / 防跳号 / 防丢标题 — 硬阻断）**：
     * 解析 `word/document.xml` 提取全部 `Heading1～Heading4` 段落文本；
     * 对照 `outline.headings` 核验：① 确认目录中每一个正式章节标题 100% 按序出现，0 丢失；② 同父级下的正式章节与内部编号子标题均从 `1` 开始连续递增，0 跳号（如 `2.1 -> 2.3` 立即报错）、0 跨级悬空（如无 `2` 直接出 `2.1.1`）；违反时抛 `ExportRenderError("technical", "导出结构 QA 未通过：章节标题缺失或编号跳号")` 阻断坏包落盘。
   - **Check 2（表格单元格禁长占位符 & 禁裸露内部锚点 — 渲染前收敛 + 渲染后硬核验）**：
     * 核验所有 `<w:tc>` 单元格内无 `> 16` 字的未收敛占位符（`[表格占位符...]` 等已在导出净化层收敛为 `[待人工补充]`），且全篇 `.docx` 正文与表格 `0` 处残留 `[[ref:`、`[标:`、`[片:`、`[证:`。
   - **Check 3（中文叙述区孤立非技术拉丁词检查 — 精准防误杀提示）**：
     * 在中文句子上下文（左右紧邻汉字 `[\u4e00-\u9fff]`）提取孤立拉丁词 token `[A-Za-z][A-Za-z0-9_$\-./]*`；
     * **四层硬豁免白名单（命中任一层即 100% 放行，绝不误杀工程指令）**：
       1. **全大写技术标识符 / 报错码 / 系统参数**：匹配 `^[A-Z][A-Z0-9_$]{1,60}$` 或含 `_`、`$`、`-`+数字、大写+数字组合（如 `MON_GET_DATABASE`、`HADR_STATE`、`SQL0964C`、`APT_CONFIG_FILE`、`ORA-01555`、`v$session`、`SHA-256`、`ISO27001`）；
       2. **Taxonomy 产品与运维工具词表**：大小写不敏感匹配 `taxonomy_data.product_terms_index()` 与 `dedicated_tool_terms()`（覆盖 `DB2`、`OceanBase`、`WebLogic`、`sqlplus`、`rman`、`kubectl`、`docker`、`nmon`、`topas` 等全部软硬件与命令行工具）；
       3. **通用技术缩写与度量单位词表**：从 `taxonomy/tech_vocab.json` 新增的 `"allowed_latin_abbreviations"` 数据数组加载（覆盖 `SLA`/`VPN`/`CMDB`/`RTO`/`RPO`/`ISO`/`ITSS`/`CMMI`/`CPU`/`RAM`/`IOPS`/`SQL`/`API`/`HTTP`/`HTTPS`/`TCP`/`IP`/`SSH`/`TLS`/`DNS`/`RAID`/`SAN`/`NAS`/`SOP`/`RACI`/`DBA`/`OS`/`VM`/`PDF`/`WPS`/`GB`/`TB`/`MB`/`ms`/`min` 等）；
       4. **本标原文自带词汇**：动态收集 `workflow.files[*].pages` 与 `global_fact_sheet.target_models` 出现过的全部拉丁词（不区分大小写）。
     * 仅对四层白名单之外的纯小写普通英语残留词（如模型幻觉夹杂的 `"provide"`、`"ensure"`、`"management"`、`"according"`）产出 `export_qa.isolated_latin_warnings` 审计提示（不阻断导出，供复核润色）。
2. **本地落盘「`.tmp` -> QA -> `os.replace`」原子替换（`infra/blob_store.py` & `domain/export_batch.py`）**：
   - 在 `infra/blob_store.py:26` 扩展 `put_blob(data: bytes, *, validator: Callable[[Path], None] | None = None) -> str`：
     * 写入同目录临时文件 `.tmp-*`，执行 `handle.flush(); os.fsync(handle.fileno())`；
     * 若传入 `validator`（导出 `.docx` 时传入 `export_qa.validate_docx_file`），直接对磁盘上的 `.tmp-*` 文件重新打开 ZipFile 校验 `testzip() is None` + `verify_docx_structure` 通过；
     * 校验全部通过后执行 `os.replace(temp, target)` 原子替换；任一步骤抛错在 `finally` 中 `os.unlink(temp)` 清理残骸，确保目标路径永远只有 100% 合法完整的 `.docx` 快照。

### 5.3 PR #80 遗留 5 处 `ISSUE-083` 边界尾项精准收口设计

| 尾项编号 | 目标文件与函数锚点 | 缺陷根因（`origin/main@af121f8` 实证） | 代码级修复方案 |
|---|---|---|---|
| **尾项 #3** | `domain/human_queue.py:276-345` `recheck_chapter` | `recheck_chapter` 只跑段落级 `run_chapter_loop`，随后 `record_loop` 把所有 `fp not in seen` 的 open 问题置 `resolved`，导致整卷级 `R31\|TECH_CONSTRAINT_*` 未修复红线被静默洗白 | 当目标章为 `technical_outline.chapter_id` 时，先用最新 `chapter.content` 重跑 `evaluate_volume` 更新 `workflow["constraint_check"]`，再将 `_constraint_loop_findings(workflow)` 追加进 `outcome["issues"]`（非空时若原 `stop_reason == "ALL_RESOLVED"` 则修正为 `"NEED_HUMAN"`），再交 `record_loop` 记账 |
| **尾项 #4** | `domain/evidence_gate.py:171-254, 496-515` `enterprise_materials_view` & `certification_hits` | `own_aliases` 仅从资料条目的 `holder` 字段提取；当资料未填 `holder` 而正文使用租户完整工商名称（如 `"甲辰科技有限公司持有ISO27001认证"`）时，被 `_company_like_subject` 误判为外部合作方声明，查空合作方库误报缺口；反之 `own` 条目若填了外单位 `holder` 未拦截 | ① `EvidenceMaterials` 增加 `company_aliases` 属性，由 `enterprise_materials_view` 注入 `company_display_name(state, company_id)`；② `own` 层级条目若显式 `holder` 非空且不匹配本租户别名/自称词，不并入 `own_materials`；③ `certification_hits` 将 `materials.company_aliases` 并入 `own_aliases` |
| **尾项 #5** | `domain/evidence_gate.py:423-442` `_partner_materials_for` | 第 440 行 `len(partners) == 1` 按资料库**条目数**判断；当唯一合作方实体挂了 ≥2 张证书条目时，`len(partners) >= 2`，导致泛指 `"合作方持有..."` 误返回空串 | 按归一化实体标识 `entity_id = _norm_entity(item.get("partner_entity_id") or item.get("holder")) or item["id"]` 分组聚合为 `partner_groups: dict[str, list[dict]]`；指名命中某实体时合并该实体全部证书文本，泛指合作方时按 `len(partner_groups) == 1` 判定唯一合作实体 |
| **尾项 #6** | `domain/technical_fact_sheet.py:503-516` `update_global_fact_sheet` & `domain/technical_verifier.py:922,947-954` | 保存全局事实表只更新 `global_fact_sheet(_snapshot)`，未清理 `workflow["technical_verify"]` 与 `task["verify_body_hash"]`；`effective_verify_warnings` 只比对正文哈希，改完事实表仍返回旧冲突红标 | ① `update_global_fact_sheet` 主动 `workflow.pop("technical_verify", None)`、清除各任务 `verify_body_hash` 并清空 `technical_deviation_llm_cache`；② `technical_verifier.py` 将 `verify_body_hash` 升级为 `_verify_cache_hash(body, sheet)`（含事实表规范化摘要），读时双保险自动失效 |
| **尾项 #7** | `domain/technical_verifier.py:806-845` `verify_sections` | 跨节 `sla_map` / `cadence_map` 直接对 `(low, high, unit)` 裸元组做集合差 `all_values - values`，未调用 `metric_slots.compare`，导致 `"1小时内"` vs `"60分钟内"` 等兼容区间误报任务级跨节冲突 | `sla_map` 与 `cadence_map` 改为存储 `Slot` 代表对象，复用 `metric_slots.compare(local_slot, other_slot) != "ok" or compare(other_slot, local_slot) != "ok"` 判定真冲突（与 `redline_board._collect_numeric_conflicts` 100% 同口径） |

---

## 6. 多智能体并行执行 DAG 与文件互斥矩阵（核心提效方案）

### 6.1 并行拓扑设计理念：为什么采用「1 极速串行底座 + 4 智能体零冲突并行 + 1 轻量前端与终验合龙」

仓库真实依赖核查表明，多智能体并行最大的冲突源集中在 5 个共享热点文件：
1. `domain/workflow_schemas.py`
2. `spec/openapi/demo-v1.json`
3. `frontend/web/src/shared/types.ts`
4. `docs/DOCUMENT_INDEX.md` / `docs/TASK_BOARD.md` / `issues/ISSUE-084.md`（多人同时在文件末尾追加必出 Git 冲突）
5. `domain/technical_volume.py`（若不把偏离表渲染与导出 QA 拆出独立模块，结构组与导出组会撞车）

为此，本方案采用 **「PR-0 契约与治理预分配冻结 → Wave 1 四个 Devin 智能体 100% 文件互斥并行开发 → Wave 2 单个联调与前端 PR 收口」** 的三波次 DAG，将原本串行需 8～10 小时的工程量压缩至 **约 2.5～3 小时墙钟时间（节省约 65% 等待耗时）**。

### 6.2 多智能体执行 DAG 图与各波次预计耗时

```text
[Wave 0 · 串行底座 · 1 个 Devin · 预计 25~35 分钟]
  └── PR-0 (CONTRACT-ISS084-T00)
        ├─ 冻结 workflow_schemas.py + demo-v1.json + shared/types.ts 全部新增可选字段
        ├─ 落盘共享纯函数小模块 domain/section_refs.py（[[ref:task_id]] 解析与断链扫描协议）
        ├─ 扩充 taxonomy/tech_vocab.json 的 allowed_latin_abbreviations 数据段
        └─ 登记 ISSUE-084 + 任务卡 T00~T05 + 预创建 T01~T05 交付/代码说明骨架并预注册 DOCUMENT_INDEX.md
               │
               │ (PR-0 合入 main 后，4 个 Devin 同时从最新 main 切独立分支并发启动！)
               ▼
[Wave 1 · 四智能体完全并行波次 · 4 个 Devin 并发 · 预计墙钟 45~65 分钟]
  ├──► Agent A: PR-1 (BE-ISS084-T01) 上游解析：评分五件套层级树 + 形式模板语义分流 + PR #80 评分 2 尾项
  ├──► Agent B: PR-2 (BE-ISS084-T02) 结构与生成：评分镜像大纲 + 蓝图体裁与篇幅预算 + L2 分体裁目视锚定 Prompt
  ├──► Agent C: PR-3 (BE-ISS084-T03) 渲染与导出 QA：确定性偏离表 + Word《评标索引表》PAGEREF + 导出结构 QA 与 .tmp 原子落盘
  └──► Agent D: PR-4 (BE-ISS084-T04) 质检与尾项收口：红线台目视/形式/断链扩展 + PR #80 其余 5 处尾项收口
               │
               │ (PR-1 ~ PR-4 互无生产代码重叠，可按任意完成先后顺序独立过 CI 并合入 main！)
               ▼
[Wave 2 · 前后端接通与全链路收口 · 1 个 Devin · 预计 35~45 分钟]
  └── PR-5 (FE-INT-ISS084-T05)
        ├─ 前端大纲模式切换（评分镜像 / 主题模式）、节点体裁徽标、红线台新根因标签与形式要求查阅展示
        ├─ 全链路端到端集成测试（解析 -> 镜像大纲 -> 分体裁生成 -> 红线台 -> 导出《评标索引表》.docx 结构 QA）
        └─ 统一刷新 TASK_BOARD.md / PROJECT_STATUS.md / ISSUE-084.md 状态至 in-review
               │
               ▼
[Wave 3 · 统一发版 .17 与三行业真机终验]
```

### 6.3 《多智能体文件互斥与冲突热点矩阵》

#### （A）Wave 1 四智能体独占文件清单（生产文件两两交集严格为 `∅`）

| 并行分支 / 智能体 | 任务卡 ID | 独占修改的已有文件（他组禁碰） | 独占新增的模块与测试文件 |
|---|---|---|---|
| **Agent A (`PR-1`)**<br>上游评分树 + 形式分流 | `BE-ISS084-T01` | `domain/scoring_table.py`<br>`domain/technical_clause_extract.py`<br>`domain/technical_model_extract.py`<br>`domain/technical_digest.py`<br>`domain/tender_orchestrator.py`<br>`docs/delivery/BE-ISS084-T01.md`<br>`docs/code/BE-ISS084-T01.md` | `domain/form_template_extract.py`<br>`tests/backend/test_iss084_scoring_five_pack.py`<br>`tests/backend/test_iss084_form_template_extract.py`<br>`docs/testing/iss084-t01-verification.md` |
| **Agent B (`PR-2`)**<br>镜像大纲 + 蓝图预算 + 分体裁 Prompt | `BE-ISS084-T02` | `domain/technical_outline.py`<br>`domain/technical_digest_outline.py`<br>`domain/outline_orchestrator.py`<br>`domain/technical_blueprint.py`<br>`domain/technical_section_prompt.py`<br>`domain/technical_volume.py`<br>`domain/generation_orchestrator.py`<br>`docs/delivery/BE-ISS084-T02.md`<br>`docs/code/BE-ISS084-T02.md` | `domain/scoring_mirror_outline.py`<br>`tests/backend/test_iss084_scoring_mirror_outline.py`<br>`tests/backend/test_iss084_genre_prompt_and_budget.py`<br>`docs/testing/iss084-t02-verification.md` |
| **Agent C (`PR-3`)**<br>偏离表 + 评标索引 `PAGEREF` + 导出 QA | `BE-ISS084-T03` | `domain/cross_dedupe.py`<br>`domain/export_service.py`<br>`domain/export_batch.py`<br>`domain/export_sanitizer.py`<br>`infra/docx_style.py`<br>`infra/docx_markdown.py`<br>`infra/blob_store.py`<br>`docs/delivery/BE-ISS084-T03.md`<br>`docs/code/BE-ISS084-T03.md` | `domain/deviation_renderer.py`<br>`domain/scoring_index_docx.py`<br>`domain/export_qa.py`<br>`tests/backend/test_iss084_deviation_and_index_docx.py`<br>`tests/backend/test_iss084_export_qa_atomic.py`<br>`docs/testing/iss084-t03-verification.md` |
| **Agent D (`PR-4`)**<br>红线台扩展 + PR #80 5 尾项 | `BE-ISS084-T04` | `domain/redline_board.py`<br>`domain/evidence_gate.py`<br>`domain/human_queue.py`<br>`domain/technical_fact_sheet.py`<br>`domain/technical_verifier.py`<br>`docs/delivery/BE-ISS084-T04.md`<br>`docs/code/BE-ISS084-T04.md` | `tests/backend/test_iss084_redline_visual_and_form.py`<br>`tests/backend/test_iss084_pr80_leftovers.py`<br>`docs/testing/iss084-t04-verification.md` |

#### （B）共享冲突热点防冲突硬策略

| 共享冲突热点文件 | 风险原因 | 防冲突强制执行策略 |
|---|---|---|
| `domain/workflow_schemas.py`<br>`spec/openapi/demo-v1.json`<br>`frontend/web/src/shared/types.ts` | 任何后端 Schema 改动都会导致 `export_openapi.py --check` 重算 JSON，多分支必冲突 | **PR-0 一次性契约冻结**：所有新增响应/请求字段全部设为带默认值的可选字段在 `PR-0` 一次性写入并导出 OpenAPI；Wave 1 四个分支**严禁修改这三个文件**（CI `export_openapi.py --check` 直接零漂移通过） |
| `docs/DOCUMENT_INDEX.md`<br>`docs/TASK_BOARD.md`<br>`issues/ISSUE-084.md`<br>`docs/tasks/ISS084-*.md` | `check-project-governance.cjs` 要求所有 `docs/` 下的 `.md` 必须在 `DOCUMENT_INDEX.md` 注册，若 4 个分支各自往文件末尾追加行，合并第 2 个 PR 起 100% 冲突 | **PR-0 预建文档桩与预注册编号**：在 `PR-0` 中预先创建 `T01~T05` 的 `delivery/`、`code/`、`testing/` 初始 Markdown 桩文件并一次性在 `DOCUMENT_INDEX.md` 与 `TASK_BOARD.md` 登记完毕；Wave 1 各智能体**只覆写自己专属的 `BE-ISS084-T0x.md` 内容**，不触碰 `DOCUMENT_INDEX.md` 与 `TASK_BOARD.md`；状态由 `PR-5` 统一收口至 `in-review` |
| `domain/technical_volume.py` vs `domain/deviation_renderer.py` | 整卷生成需触发 `deviation_table` 渲染，导出层也需调偏离表 | **接口鸭子类型软解耦**：`Agent B` 在 `technical_volume.py` 中通过 `try: from icg.domain.deviation_renderer import render_deviation_section_markdown` 调用，若 `PR-2` 早于 `PR-3` 合入则自动回退已有 `markdown_table`；`PR-3` 合入后无缝接管，两分支互不阻塞合入顺序 |
| `domain/workflow_orchestrator.py` | 现已 349 行（门禁 `<= 350` 行），且是全局门面 | **全波次禁改红线**：任何智能体严禁修改 `workflow_orchestrator.py` |

---

## 7. OpenAPI / 前端影响面、风险点与跨行业验收标准

### 7.1 OpenAPI 与前端影响面（严格遵循只增不删、Layout First 原则）

1. **OpenAPI 契约增量（零破坏性变更，无需新增路由端点，全部复用既有 `/workspace` 与 `/plan`）**：
   - `GET /api/v1/projects/{project_id}/workspace`：
     * `Workspace` 新增可选字段 `form_requirements: list[FormRequirement] = []`、`form_compliance_checklist: list[dict] = []`；
     * `Workspace.technical_outline` 新增 `outline_mode`（`"scoring_mirror" | "topic"`）、`outline_mode_reason`；
     * `TechnicalHeading` 新增 `rendering_genre`、`form_template_id`、`scoring_item_id`、`score_weight`、`word_budget`；
     * `Workspace.tender_digest.scoring[*]` 携带 `sub_items`、`required_phrases`、`remarks_constraints`、`grading_rubric`。
   - `POST /api/v1/projects/{project_id}/plan`：
     * `PlanRequest` 新增可选 `outline_mode: Literal["scoring_mirror", "topic"] | None = None`；
     * `OutlineHeadingInput` 新增可选 `rendering_genre`、`form_template_id`、`scoring_item_id`（防止前端保存目录时冲掉体裁与评分项绑定！）。
   - **错误码核查**：复用已冻结错误码（`VALIDATION_ERROR`、`EXPORT_FAILED`、`EVIDENCE_GATE_BLOCKED`、`MATRIX_MAPPING_MISSING`），**无需修改 `frozen_error_codes.py`**。
2. **前端精确受影响文件清单（归口 Wave 2 `PR-5`，严守 Layout First 克制表达）**：
   - `frontend/web/src/shared/types.ts`（已在 `PR-0` 冻结同步）；
   - `frontend/web/src/editor/EditorPage.tsx`（目录编排顶栏增加简洁 Segmented 切换 `评分镜像 | 主题编排`；`saveDirectory` 透传保留 `rendering_genre` / `form_template_id` / `scoring_item_id`；目录行右侧轻量展示分值徽标与 `承诺函` / `应答表` 体裁标签，不堆砌说明文字）；
   - `frontend/web/src/project/ParseTab.tsx`（解析页只读分类树增加「形式与格式要求」折叠组，直观展示识别到的应答表列结构、承诺函要求与签章规则）；
   - `frontend/web/src/project/coverage-quality-core.ts`（`redlineRootCauseLabel` 补充 `scoring_phrase_missing`、`scoring_visual_buried`、`form_compliance_invalid`、`form_seal_packaging` 四个中文根因短标签）。

### 7.2 核心风险点与工程缓解措施

1. **风险 1：编辑台 `saveDirectory` 往返保存丢失节点新增元数据**
   - **隐患**：`EditorPage.tsx:810` 当前构造 `outline_headings` 时只挑了 `{level, title, requirement_id, task_id, requirement_ids}`，若用户改了一个标题保存，后端 `replace_outline` 若不继承原节点属性会把 `rendering_genre`、`form_template_id`、`scoring_item_id` 洗空。
   - **缓解**：后端 `technical_outline.py:replace_outline` 按 `task_id`（优先）或标题从上一版 `previous_outline.headings` 自动继承未显式传入的 `rendering_genre` / `form_template_id` / `scoring_item_id`（前端 `PR-5` 同步显式透传，后端先做兜底保护，保证 Wave 1 期间旧前端保存也零丢失！）。
2. **风险 2：`export_sanitizer.py:strip_literal_stars` 误剥首段目视锚点粗体**
   - **隐患**：`sanitize_body` 第 218 行当前一刀切剥掉了成对 `**...**`，导致模型按要求写的首段核心加粗句进入 `docx_markdown` 前失去粗体标记。
   - **缓解**：仅剥离孤立未配对 `*` 与行首伪标题 `*短语：*`，保留正文自然段内合法闭合的 `**核心短语**`（长度 `2～45` 字且不含换行/管道符）交由 `docx_markdown.runs()` 渲染为原生 Word `<w:b/>` 粗体，并断言导出 `.docx` XML 文本中字面 `*` 字符残留仍为 `0`。
3. **风险 3：评分表无细分项或纯客观/价格评分时的过度镜像退化**
   - **缓解**：当技术可写评分项 `< 2`（例如最低评标价法，或技术分只有 1 行笼统“技术方案 40 分”且无内嵌序号子项）时，确定性触发回退 `outline_mode="topic"`，绝不产出只有 1 个巨型叶子节的畸形目录。
4. **风险 4：导出结构 QA 拉丁词检查误伤合法运维命令与技术参数**
   - **缓解**：严格实施 `5.2` 四层白名单（全大写/含下划线数字标识符正则 + `product_family.json` + `tech_vocab.json` 缩写表 + 招标原文动态词表），且该检查定级为 QA 审计提示而非导出硬阻断，单测强制覆盖 `MON_GET_DATABASE`、`SQL0964C`、`APT_CONFIG_FILE`、`SLA`、`CMDB`、`RTO/RPO` 零误报。

### 7.3 CI 提速分工与各 PR 本地定向门禁清单（单轮本地实跑严格 `< 5 分钟`）

遵循**“本地跑秒级定向套件 + 契约/治理快检（< 5 分钟），全量 1000+ 用例与 MySQL 容器回归交 GitHub Actions 离线并发矩阵”**：

- **每个 PR 必跑的公共极速门禁（合计 ~25 秒）**：
  1. `python backend/bid-core/export_openapi.py --check`
  2. `node scripts/check-project-governance.cjs && node --test tests/governance/*.test.cjs`
  3. `git diff --check`
- **各 PR 本地定向 Pytest / Vitest 清单（各自控制在 60～180 秒内）**：
  - **`PR-0`**：公共门禁 + `pnpm --dir frontend/web lint` + `pytest tests/backend/test_iss084_section_refs.py`
  - **`PR-1`**：`pytest tests/backend/test_iss084_scoring_five_pack.py tests/backend/test_iss084_form_template_extract.py tests/backend/test_iss083_scoring_volume.py tests/backend/test_iss076_identity_scoring.py`
  - **`PR-2`**：`pytest tests/backend/test_iss084_scoring_mirror_outline.py tests/backend/test_iss084_genre_prompt_and_budget.py tests/backend/test_iss068_volume_blueprint_prompt.py tests/backend/test_iss083_section_boundary.py`
  - **`PR-3`**：`pytest tests/backend/test_iss084_deviation_and_index_docx.py tests/backend/test_iss084_export_qa_atomic.py tests/backend/test_iss083_cross_dedupe.py tests/backend/test_iss065_writing_quality_and_sanitizer.py` + `python backend/bid-core/smoke_t06.py`
  - **`PR-4`**：`pytest tests/backend/test_iss084_redline_visual_and_form.py tests/backend/test_iss084_pr80_leftovers.py tests/backend/test_iss083_redline_board.py tests/backend/test_iss083_evidence_gate.py tests/backend/test_human_queue.py`
  - **`PR-5`**：`pnpm --dir frontend/web lint && pnpm --dir frontend/web test` + `pytest tests/backend/test_iss084_*.py`

### 7.4 全部合入 `main` 后 `.17` 三行业真机终验量化指标

待 `PR-0 ~ PR-5` 全部通过 GitHub CI 并合入 `main` 后，统一部署至 `.17`（连接 `.19` 真实 RAGFlow 与内网本地 Qwen 模型，`VITE_DEMO=0`、`ICG_REQUIRE_MYSQL=1`），选取 **3 份跨行业真实/高保真招标样本（① 金融/国企 IT 基础设施运维服务标、② 医疗/政务软件平台建设实施标、③ 工程/制造设备采购及伴随维保标）** 执行端到端真机回放，必须同时满足以下 8 项硬性量化指标：

1. **评分五件套与分流准确率**：技术/商务/价格评分行三分流准确率 **100%**（双分部同名项 0 互吞，带细分类别的商务项 0 混入技术卷）；单格内嵌层级子项拆解召回率 **>= 95%**，评分备注中的承诺函/盖章约束 **100%** 自动进入 `form_requirements`。
2. **形式模板跨命名通用识别率**：不依赖“偏离表”固定表名，对《需求点对点应答表》《技术规格响应表》《专项承诺函》等结构化模板识别准确率 **>= 95%**，列角色（`tender_req` / `bid_response` / `deviation_status` / `section_page_ref`）映射准确率 **100%**，格式区样表值污染技术事实表为 **0 处**。
3. **评分镜像结构对齐度**：有细分技术评分表的项目默认启用 `scoring_mirror`，大纲一级章/二级节与技术评分树顺序一致率 **100%**；无细分评分表样本 **100%** 自动平滑回退 `topic` 模式且页面理由透明。
4. **评委 3 秒目视可达率**：`narrative` 评分节的 `required_phrases` 在「章节标题 / 子标题 / 首段前 160 字加粗核心句 / 顶置表首列」的露出率 **>= 92%**；未露出项在红线台 100% 按节聚合提示。
5. **分体裁渲染与零越权承诺**：`commitment_letter` 节四要素（称呼、分条承诺、`特此承诺`、签署盖章栏）齐备率 **100%**，`T3` 越权法律措辞残留 **0 处**；`deviation_table` 节及附件 **0 模型自由幻觉、0 自动负偏离、0 列错位**。
6. **卷首《评标索引表》与动态跨章引用**：导出 `.docx` 100% 包含目录后卷首《评标索引表》，叙述项带有效 `_Sec_*` 书签与 `PAGEREF` 动态页码域（Word/WPS 打开更新域后页码 100% 指向真实页）、混合项双链标注、商务/价格项分册指引清晰；目录重排后全文 `[[ref:task_id]]` 残留 **0 处**、内部节号断链 **0 处**。
7. **导出结构 QA 与工程符号零误杀**：导出 `.docx` 正式标题丢失 **0 处**、编号跳号 **0 处**、单元格超长裸占位符 **0 处**、字面星号 `*` 残留 **0 处**；`MON_GET_DATABASE` / `SQL0964C` / `APT_CONFIG_FILE` / `SLA` / `RTO` 等合法工程标识符与缩写误报率 **0%**。
8. **PR #80 7 处尾项回归清零**：重检章节后未修复 `R31` 红线保留率 **100%**，租户工商全称自有证书与单合作方多证书佐证准确率 **100%**，修改保存事实表后旧核验告警即时刷新延迟 **0 次缓存滞留**。
