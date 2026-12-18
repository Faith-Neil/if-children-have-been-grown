为什么有这个文件：正式登记 ISSUE-083 经仓库所有者拍板修订后的架构与实施设计定稿，作为 PR-0～PR-3 四个实施阶段的唯一设计真源。

它解决什么问题：避免 RAG 选库失配、编造与越权承诺、覆盖视图失真与状态机绕行继续破坏跨行业标书主链路；同时防止实施时只凭记忆或评审稿截图改代码，把已拍板的拆分顺序、分层阻断与防误杀边界丢掉。

# ISSUE-083 架构与实施设计方案（定稿）

> 性质：外部只读源码核查 + 设计文档，经仓库所有者 2026-12-18 拍板修订后定稿落盘。评审原稿发表于 GitHub Issue #76（`ISSUE-083 架构设计评审`），由 Claude Code 只读核查撰写；本定稿严格保留原稿全部 8 节架构、SSOT 表、16 项减法清单与验收标准，并完整合入 4 项拍板决定与 5 条边界修正（见「拍板决策与边界修正记录」）。
>
> 基线：`Faith-Neil/if-children-have-been-grown` 的 `origin/main` = `760512e`（2026-12-18 11:32 +0800，Merge PR #75 / ISSUE-082）。.17 现网版本 `fddaa03`（PR #74）与 main 的差异只有 PR #75 的 8 个提交、25 个文件（+1073/-42）。
>
> 证据约定：
> - 【码】= 仓库源码，写作 `路径:函数` 或 `路径:行号`，路径均相对 `backend/bid-core/icg/`，前端相对 `frontend/web/src/`。
> - 【包】= 审计 zip（`icg-bid-delivery-20261216`）内文件，例如【包 05 §F-03】【包 17-workspace.json】【包 raw-paragraphs.txt:483】。审计 zip 为客户实证材料，不入库。
> - 报告与 main 代码不一致时，以 main 为准，并在 §0 单列。
>
> 关联：[ISSUE-083](../../../issues/ISSUE-083.md)；任务卡 [ISS083-SYSTEM-CONVERGENCE](../../tasks/ISS083-SYSTEM-CONVERGENCE.md)。

---

## 拍板决策与边界修正记录（2026-12-18，仓库所有者）

本节是定稿与原评审稿的唯一差异来源。下列决定与修正已就地合入对应章节正文；此处保留完整原文口径，冲突时以本节为准。

### 已拍板的 4 项决定

1. **拆分与顺序固定**：`PR-0（方案落盘 + 切节修复 S5）` → `PR-1（RAG 选库/标签/路由/净化）` 与 `PR-2（事实表 + 四层约束 + Evidence Gate + 承诺分级 + 跨章去重）` → `PR-3（状态机 + SSOT 回流 + 三分流 + 红线台 + 下线质量 8 条用户面）`；**全部合并进 `main` 后再统一发版 `.17`**。
2. **Evidence Gate 阻断范围**：按下文边界修正第 3 条执行分层阻断（内部评审稿与正式递交稿两级门禁）。
3. **批准新增拍板接口** `POST /api/v1/projects/{project_id}/commitments/{entry_id}/decision` 与错误码 `EVIDENCE_GATE_BLOCKED`、`COMMITMENT_DECISION_REQUIRED`；PR-2 落地时同步后端错误码表、OpenAPI 契约与前端 `codes.ts`。
4. **质量核对 8 条用户面在 PR-3 下线**（须待 PR-2 Evidence Gate 合并后执行），底层检测函数下沉给 L3 自愈与门禁复用，保证检测能力不出现空窗。

### 已拍板的 5 条边界修正（写死进设计与对应任务卡验收条件）

1. **修正 §3.7 / §4.4（防误杀正常运维技术标识符）**：报错码与异构工具净化（如 `ORA-\d+`/`AWR`/`OGG`、全大写下划线参数等）**仅作用于入 Prompt 前的跨产品 RAG 切片**，且严格限定为"不属于本标 `tech_route` 产品族"的专属工具与报错码；**严禁在 L3 正文自愈层一刀切删除全大写英文+下划线/数字组合或 `sql\w+`**（避免误删 `MON_GET_DATABASE`、`HADR_STATE`、`SQL0964C`、`APT_CONFIG_FILE` 等合法工程指令）。
2. **修正 §5.2（Evidence Gate 百分比区分承诺与监控阈值）**：Evidence Gate 仅校验承诺性/战绩性百分比（可用性/可用率、故障解决率、及时完成率、性能提升战绩等），**明确放行常规工程监控告警阈值上下文**（如 `CPU`/`内存`/`磁盘`/`连接池`/`表空间`/`队列`/`阈值`/`告警`/`预警` 等指标词旁的百分比），禁止误删或误阻断。
3. **修正 §5.2（导出阻断区分内部评审稿与正式递交稿）**：
   - **内部评审稿导出**：仅硬阻断 `T3 越权法律措辞` 与 `与招标/冻结账本直接冲突的 SLA 负偏离`；对已自愈为 `[资质占位符]` / `[待人工补充]` / T2 `[待商务确认]` 的缺口允许带提示导出并在红线台第 3 类汇总；
   - **正式定稿/递交导出**：执行全量 Evidence Gate 阻断（未补齐的资质/T2 拍板/关键缺口均拦截，保留逐条审计放行机制）。
4. **修正 §5.4（跨章 SimHash 去重防误删）**：跨章去重阈值提高为 **SimHash 相似度 ≥ 0.78 且段落长度 ≥ 120 字**（并可叠加词袋重合度双重校验）；**禁止替换包含 Markdown 表格、独立产品名或专属评分点的段落**；每次替换记录审计日志。
5. **修正 §3.3 & §6.1（存量标签回填闭环 + 状态机旧测试适配）**：
   - PR-1 的 `scripts/kb_tag_backfill_dryrun.py` 扩展支持 `--dry-run`（导出建议标签 CSV）与显式 `--apply --csv <file>`（人工审定 CSV 后批量调 `PATCH /api/v1/kb-admin/datasets/{kind}/documents/{id}` 回写，仍严禁自动连 `.19` 写入）；
   - PR-3 接入 `require_parse_confirmed` 时，必须同步清查并更新受影响的历史后端单测与 Playwright E2E 夹具，按正式顺序先调 `parse/confirm`，**严禁为迁就旧测试而放宽状态机守卫**；同时保留原设计附注要求：PR-2/PR-3 编码前先核查 `domain/compliance_rules.py` 与 `domain/chapter_generation.py` 的影响面。

---

## 0. 核查结论速览（报告与代码对照、纠偏）

| 编号 | 现象（报告） | 代码与快照核查结论 | 证据 |
|---|---|---|---|
| E1 | 覆盖视图 451/518 行、矩阵 517/653 行 response_type 为空，报告归因为"投影未回流" | **真因是节边界取正文的 bug**：`technical_response_distill.py` 的 `distill_response_types / refresh_distilled_types / coverage_response_type` 三处调用 `section_body(content, number, title)` **没有传 `outline_heading_markers(outline)`**；正文一开头就是带编号的子标题时，`_boundary` 用 `^(\d+(?:\.\d+)*)\s+` 识别为下一节，节正文被截成 0 字。用快照复算：18 个叶子节中 16 个取到 0 字，只有 3.1、9.1 两节非空；传入 markers 后 18 节全部取到 1626～2363 字。快照里也只有 2 个任务有 `distilled_response_types` | 【码】`domain/technical_response_distill.py:202/229/252`、`domain/technical_volume.py:992 outline_heading_markers`、`:1009 section_body`；对照正确用法 `technical_verifier.py:886`、`technical_blueprint.py:340`、`technical_quality.py:37`；【包 17-workspace.json】 |
| E2 | 报告 07 称 PR #75 给蒸馏加了"+2 行 guard" | 这 2 行**只是注释**；"无正文不投影 → 返回 None"的守卫在 PR #75 之前就已存在 | 【码】`git diff fddaa03 760512e -- domain/technical_response_distill.py`；【包 07 §A】 |
| E3 | 510/518 行告警、2272 条引用但只有 63 条唯一 | **放大器有两处**：后端 `coverage_rows` 把**任务级** `verify_warnings` 复制到该任务下的每一条需求行；前端 `coverage-quality-core.ts:96-104` 在行上为空时又按 `task_id` 回填一次 | 【码】`domain/technical_response_plan.py:368 coverage_rows`、`project/coverage-quality-core.ts:96`；【包 05 §2】 |
| E4 | 事实表把评分行"服务方案 10 分"当成 SLA 基线 | 链路：`technical_model_extract.py` 把模型返回的 `payload["sla"]` 原样写进 `tech_facts["响应时限"]` → `technical_fact_sheet.build_global_fact_sheet` 用 `_first_meaningful_nonempty` 取第一个非空值，**不校验来源是不是评分表行**。同一快照里 `sla_slots`（1 小时到场、应急响应不超过 5 分钟、一级 4 小时恢复）是对的，只是没被采用 | 【码】`domain/technical_model_extract.py`（`payload["sla"]` 写入处）、`domain/technical_fact_sheet.py:build_global_fact_sheet`、`domain/metric_slots.py:sla_slots`；【包 17-workspace.json `global_fact_sheet.sla_response`】 |
| E5 | "库存"被判为跨行业词 | `taxonomy/industry_lexicon.json` 的 `retail_commerce` 收录了"库存"，`generic_it` 没收录；`foreign_domain_terms` 只看招标原文是否出现该词，IT 运维的"备件库存"就被当成零售词 | 【码】`domain/industry_profile.py:foreign_domain_terms`、`taxonomy/industry_lexicon.json`；【包 05 §F-06】 |
| E6 | RAG 选库失配、资格条款污染检索 | ① 检索词来自 `task.response_points`（矩阵行原文，含资格/商务条款）；② `wants_fault_cases` 用要点文本做关键词命中，过宽；③ `retrieve_for_section` 把 materials（含故障案例）排在 history 前，`retrieve_dual` 跨库原始分直接混排；④ 检索侧不使用已入库的 `document_type / project_type / industry` 元数据；⑤ `_DOMAIN_VOCAB` 写死了 Oracle / DBA / 一体机 | 【码】`domain/technical_volume.py:_retrieve_one`、`domain/technical_rag.py:section_query / wants_fault_cases / retrieve_dual / retrieve_for_section`、`domain/technical_query_plan.py:_DOMAIN_VOCAB`、`infra/ragflow_pipelines.py`（元数据字段定义）；【包 06 §3～§7】 |
| E7 | `parse_confirmed=false` 而 `plan_confirmed=true` 且已有正文 | 两条大纲确认路径**都不检查** `parse_confirmed`：`outline_orchestrator.plan` 走 `technical_outline.confirm_directory`（直接置 `plan_confirmed=True`，line 598），以及 `outline_plan.confirm_outline_plan`（line 334）。只有非技术大纲分支（`outline_orchestrator.py:130`）和章节生成上下文（`generation_context.py:169`）检查 | 【码】见左；【包 05 §T-09】 |
| E8 | 章节循环 `not_started` 但 `has_content=true` | 技术分册整卷生成（`technical_volume.py`）**不调用** `record_loop`；`human_queue` 对没有 loop 记录的章节一律计为 `not_started` | 【码】`domain/human_queue.py:148`、`record_loop` 调用方仅 `chapter_generation.py:1331/2255`、`human_queue.py:325` |
| E9 | `routing_pending=644` 与已确认 643 差 1 | `matrix.py:76` 的 `routing_pending` 只看 `volume_confirmed_at`，与行状态 `confirmed` 是两套字段；有一行状态已确认但没写分卷确认时间 | 【码】`domain/matrix.py:76/331` |
| E10 | "我方应答：完全响应"机械前缀、"我方/乙方"混用、"不可撤销/已纳入承诺函" | 代码中**没有**拼这类前缀或法律措辞的模板，均为模型生成；`SECTION_SYSTEM_V2` 未约束自称与法律措辞，后处理也没有对应拦截 | 【码】`domain/technical_section_prompt.py:SECTION_SYSTEM_V2`、`domain/text_humanizer.py`；【包 raw-paragraphs.txt:483/485/492（我方…郑重承诺…已纳入合同附件…承诺函中明确签署）、:105（ISO20000/ISO9001）、:21（可用性不低于 99.9%）】 |

结论：五大问题域里，**P0 的 RAG 与编造问题需要"检索前选对 + 写作中约束 + 写后硬门禁"三段合力**；**P1 的覆盖视图失真有一半是确定性 bug（E1、E3、E7、E8、E9）**，修复成本低、收益最大，可在 PR-3 里优先落地；其中 E1 切节修复已在 PR-0 提前合入。

---

## 1. 架构总览与单一真源（SSOT）数据流图

### 1.1 分层与流水线

```
招标文件
  │ 解析（tender_orchestrator）
  ▼
[A] 招标原文页 workflow.files[*].pages ──────────────┐（Evidence Gate 证据源①）
  │ 条款抽取 / 评分表 / 废标摘要
  ▼
[B] 上游三分流（PR-3）
  ├─ 技术需求行（matrix rows）────────────────┐
  ├─ 评分点（scoring rows，带 volume=技术/商务/价格）
  └─ 废标/否决项（digest，带 triage=技术红线/商务/资格/格式/未分类）
  │                                             │
  ▼                                             ▼
[C] 全局事实表 global_fact_sheet（冻结，事实带 source_kind）  [D] 承诺账本 commitment_ledger（冻结，带 tier）
  │                                             │（Evidence Gate 证据源②）
  └──────────────┬──────────────────────────────┘
                 ▼
[E] 写作大纲 technical_outline + 蓝图 owned_themes（单点归属）
                 │
                 ▼  每节
[F] RAG（PR-1）：章节路由 → 净化 query → 选库加权 → 归一化排序 → 消费层净化
   企业知识库（${company_id}::history/manuals/fault_cases/products/materials，带四维标签）
   本标临时库（tender，隔离不变）
                 │
                 ▼
[G] L1 System Prompt + L2 Section Prompt（PR-2）→ 模型 → 节正文
                 │
                 ▼
[H] L3 写后静默自愈（确定性）→ chapter.content（唯一正文真源）
                 │
                 ├─→ [I] 派生投影：按大纲标记切节 → distilled_response_types / verify_warnings / 去重
                 ▼
[J] L3 导出前硬门禁：Evidence Gate（分层：内部评审稿 / 正式递交稿）+ 承诺分级门禁 + 既有 CHECK_BLOCKER_EXISTS / RULES_INCOMPLETE
                 │
                 ▼
[K] L4 覆盖视图红线台（只读聚合）：技术废标红线/负偏离 · 跨章核心数值冲突 · 人工补录与商务拍板清单
```

企业已登记档案（Evidence Gate 证据源③）= 企业知识库 materials/products 的文档元数据 + 证书库（`/api/v1/kb-admin/certificates/{document_id}/library-draft` 产出的证书条目）+ 后续登记的人员与案例。

### 1.2 SSOT 清单（每类数据只有一个真源）

| 数据 | 唯一真源（存放位置） | 唯一写入方 | 只读派生 / 投影 | 禁止的"第三轨" |
|---|---|---|---|---|
| 招标原文 | `workflow.files[*].pages` | 解析流程 | 本标临时 RAG 库（仅检索用） | 从评分表行、模型摘要回写"原文" |
| 技术需求行 | 矩阵行（`matrix.py`） | 解析 + 人工编辑 | 覆盖视图行 | 覆盖视图自建需求副本 |
| 行级响应类型 | 人工列 `row.response_type`（人工优先） | 人工 | `effective_response_type(row)` = 人工值 ?? 任务投影值；只读返回 | 把派生值写回人工列 |
| 节正文 | `chapter.content` | 生成 / 编辑 / L3 自愈 | 节切分统一走 `section_body_for(content, outline, heading)` 薄封装（内部固定传入 `outline_heading_markers(outline)`；PR-0 已落地） | 任何不带 markers 的切节 |
| 任务级响应投影 | `task.distilled_response_types`（键含 `distilled_body_hash`、`distilled_ledger_version`） | `refresh_distilled_types` | 覆盖视图、矩阵导出读取 | 覆盖视图读时另算 |
| 评分点 | 评分行（`scoring_table.py`），新增 `volume` | 评分解析 + 人工改分卷 | 大纲 L2 "本节必答要点" | 技术大纲直接吃价格/商务评分行 |
| 废标/否决项 | `technical_digest.build_digest`，新增 `triage` | digest + 人工改类 | 红线台第 1 类只取 `tech_redline` | 前端自行分类 |
| 全局事实 | `workflow.global_fact_sheet`（冻结） | `build/freeze_global_fact_sheet`，人工改经 `update_global_fact_sheet` | Prompt 事实块 | 模型自由文本直接成为事实 |
| 承诺 | `commitment_ledger`（冻结），新增 `tier` 与审批字段 | `freeze_commitment_ledger` + 商务拍板接口 | L2 账本块、Evidence Gate | 正文里出现账本外的新承诺 |
| 校验告警 | 任务级 `task.verify_warnings`（软告警）+ `evidence_gate` 结果（硬） | `technical_verifier.refresh_verification` / `evidence_gate.run` | 红线台按根因聚合 | 按需求行复制告警 |
| 章节循环状态 | `workflow.human_queue.loops` | `record_loop`（含技术分册生成） | 人工队列统计 | 用 `not_started` 代表"生成但未检查" |
| 流程阶段 | `parse_confirmed / plan_confirmed` + 派生函数 | 各确认接口（统一守卫） | `project_lifecycle` 阶段 | 绕过守卫直接置位 |
| 知识库文档标签 | RAGFlow 文档 `meta_fields`（按租户数据集） | 入库流水线 + `PATCH /kb-admin/datasets/{kind}/documents/{id}` | 检索加权、知识库元数据汇总 | 应用侧另存一份标签 |

### 1.3 确定性代码 vs Prompt 的分工

| 能力 | 归属 | 理由 |
|---|---|---|
| 选库、路由、加权、归一化、净化 | 代码 | 可复现、可测 |
| 写法、语气、四层结构、表格形态 | Prompt（L1/L2） | 属生成质量 |
| 自称统一、去机械前缀、伪标题降级、机器键剥离 | 代码（L3 自愈） | 模型不稳定，必须兜底 |
| Evidence Gate、承诺分级门禁 | 代码（L3 门禁） | 涉及造假与法律风险，不能交给模型自律 |
| 事实表防评分行、周期类型判定 | 代码 | 上游数据质量 |
| SSOT 回流、状态机守卫、告警聚合 | 代码 | 一致性 |

---

## 2. 旧逻辑废弃与单轨收口清单（减法清单）

处置说明：**删除** = 代码与入口一起去掉；**下沉** = 不再面向用户，只作为内部检测函数被新模块调用；**改读** = 保留功能但改为读 SSOT。

| # | 旧逻辑 | 位置【码】 | 处置 | 替代 / 新单轨 | PR |
|---|---|---|---|---|---|
| S1 | "质量八条"整套用户可见卡片、`confirm_reasons` 里的"质量八条未达标" | `domain/technical_quality.py:evaluate_quality / apply_quality_markers`；调用方 `technical_volume.py:1746`、`technical_outline.py:728`、`technical_assistant.py:259`、`api/selection_rewrite.py:106`；`technical_response_plan.py:422 confirm_reasons`；前端 `project/CoverageQualityPanel.tsx`、`project/coverage-quality-core.ts`、`editor/WritingPlanReview.tsx` | 删除用户面；8 条里的检测函数**下沉**为 L3 输入（`_broken_table_lines / _subheading_numbering_issues / _fake_name_hits / _metric_mentions / _unverified_contract_or_case_tokens / _same_section_duplicate / _AI_CERTIFICATION`） | §4 映射表：L1/L2 约束 + L3 自愈/门禁 + L4 红线台 | PR-3（删用户面，须待 PR-2 Evidence Gate 合并后执行）、PR-2（下沉检测） |
| S2 | `technical_quality.COMMERCIAL` 把"资质证书/业绩证明"判为商务灌水（团队章误判来源之一） | `domain/technical_quality.py:COMMERCIAL` | 删除 | 分卷由评分点 `volume` 决定（§6.5） | PR-3 |
| S3 | 覆盖行复制任务级 `verify_warnings` | `domain/technical_response_plan.py:368 coverage_rows` | 改读：行上只放行级告警，任务级告警挂到红线台分组 | `redline_board`（§6.6） | PR-3 |
| S4 | 前端按 `task_id` 回填 `verify_warnings` | `project/coverage-quality-core.ts:96-104` | 删除 | 同上 | PR-3 |
| S5 | 不带 markers 的切节 | `domain/technical_response_distill.py:202/229/252` | 改读：统一 `section_body(..., markers)`；新增 `section_body_for(content, outline, heading)` 薄封装，三处统一调用；`response_trace.py:103` 经核查已正确传入 markers（Devin Review 终板修复2），无需改动 | E1 | **PR-0（本 PR 已落地）** |
| S6 | 模型自由文本 `payload["sla"]` 直接成为 `tech_facts["响应时限"]` | `domain/technical_model_extract.py`、`domain/technical_fact_sheet.py:build_global_fact_sheet` | 改读：SLA 只取 `metric_slots.sla_slots` 与招标原文条款；模型文本只作候选，过评分行过滤器 | §5.1 | PR-2 |
| S7 | `_DOMAIN_VOCAB` 写死数据库/一体机词 | `domain/technical_query_plan.py:_DOMAIN_VOCAB` | 删除硬编码，改为 `taxonomy/tech_vocab.json`（按产品族通用词）+ 本标事实表 `tech_route` | §3.4 | PR-1 |
| S8 | 检索词直接用矩阵行原文前 3 条 | `domain/technical_rag.py:section_query`、`technical_query_plan.py:_rule_plan`、`technical_volume.py:_retrieve_one` | 改读：先过条款类别净化（`technical_clause_cleaning` 已有的 business_or_packaging / 资格类判定），只留技术意图词 | §3.4 | PR-1 |
| S9 | `wants_fault_cases` 用要点文本命中 | `domain/technical_rag.py:wants_fault_cases` | 删除要点 haystack，改由章节路由表决定 | §3.3 | PR-1 |
| S10 | materials 排在 history 前 + 跨库原始分混排 | `domain/technical_rag.py:retrieve_dual / retrieve_for_section` | 改为库内分位归一化 × 路由权重 × 标签加权 | §3.5 | PR-1 |
| S11 | 空库静默降级 | `domain/technical_rag.py:dataset_presence / rag_summary` | 改为显式状态 `dataset_empty`，进入 `rag_summary` 与红线台第 3 类"人工补录" | §3.1 | PR-1 |
| S12 | 词表把"库存"只放零售 | `taxonomy/industry_lexicon.json` | 数据修正：IT 运维通用词（备件库存、工单、调度、巡检等）进 `generic_it`；`foreign_domain_terms` 改为"短语级"匹配（见 §5.4） | E5 | PR-2 |
| S13 | 编造类检测只出软告警 | `domain/technical_verifier.py:_fabrication_warnings / _achievement_supported / _fake_person_name_warnings / _cross_domain_warnings` | 下沉：判定逻辑迁入 `domain/evidence_gate.py`，`technical_verifier` 改为调用 gate 并只保留软告警部分；**不并存两套判定** | §5.2 | PR-2 |
| S14 | 两条大纲确认路径不检查解析确认 | `domain/technical_outline.py:confirm_directory`、`domain/outline_plan.py:confirm_outline_plan` | 改为统一守卫 `require_parse_confirmed(workflow)` | §6.1 | PR-3 |
| S15 | 技术分册生成不记录循环 | `domain/technical_volume.py`（整卷装配处） | 生成后调用 `record_loop(kind="technical_volume")` | §6.2 | PR-3 |
| S16 | `routing_pending` 只看 `volume_confirmed_at` | `domain/matrix.py:76` | 改读统一派生 `routing_state(row)` | §6.3 | PR-3 |

**单轨原则落地检查**：PR 合并前跑一次 `grep`，确认 `section_body(` 的调用全部带 markers、`technical_quality.evaluate_quality` 无用户面调用、`coverage_rows` 不再写任务级告警；写进回归测试 `test_iss083_single_track.py`。

---

## 3. RAG 精准选库、四维标签、章节路由与净化设计（PR-1）

### 3.1 不越界的边界（铁律）

- 不改 `infra/ragflow_client.py` 的连接、鉴权与请求方式；只调整**检索参数、元数据条件和应用侧排序**。
- 数据集名仍由 `domain/knowledge_base.py:dataset_full_name(company_id, kind)` 生成，`${company_id}::` 租户前缀不变；任何新查询只在当前公司数据集内发生。
- 本标临时库（tender）的建库、检索与销毁流程不动；本标原文只作为"招标原文要点"块与 Evidence Gate 证据源①。
- 新增回归测试：跨租户检索返回 0 条、tender 库不进入 history 预算、空库不报错且显式标记。

### 3.2 空库与选库

现状：.19 上 `icg-material(1)` 0 文档、`icg-products` 0 文档，检索静默跳过【包 06 §2】。

设计：
- `dataset_presence()` 返回值扩展为 `{kind: {"exists": bool, "doc_count": int, "status": "ok|empty|missing"}}`。
- `rag_summary` 增加 `datasets_status`；某节路由需要的库为空时，节级记录 `degraded_reason="dataset_empty:products"`。
- 红线台第 3 类"人工补录"汇总一条"企业产品库为空，产品清单需人工补录"，按库去重，不按节重复。

### 3.3 四维标签（入库标签）

现有元数据已覆盖一部分【码 `infra/ragflow_pipelines.py` PipelineProfile.metadata_fields】：history 有 `document_type / project_type / industry / is_winner / section_type`；manuals 有 `product_line / model`；fault_cases 有 `product_model / fault_category`；products 有 `brand / product_name / model`。问题是**检索侧不用**。

统一四维（所有企业库通用，取值来自 taxonomy 文件，不写客户名）：

| 维度 | 字段名 | 取值（示例，均为通用类别） | 现有来源 |
|---|---|---|---|
| 文档类型 | `document_type` | service_plan（维保/服务方案）· implementation_plan · technical_proposal · product_manual · fault_case · project_case · qualification · other | history 已有；manuals/fault_cases/products 由 `kb_preprocess.DEFAULT_DOC_TYPE` 映射补齐 |
| 项目类型 | `project_type` | 运维服务 · 实施集成 · 迁移改造 · 软件开发 · 咨询 | history 已有 |
| 行业 | `industry` | 取 `taxonomy/industry_lexicon.json` 的键 | history 已有 |
| 产品族 | `product_family` | 数据库 · 中间件 · 操作系统 · 存储 · 网络 · 云平台 · 安全 · 应用（**族，不是品牌**） | 新增；manuals.product_line、fault_cases.product_model、products.model 经 `taxonomy/product_family.json` 映射 |

另加一个人工维护字段 `quality_tier`（benchmark / normal / deprecated），用来把审计中注入 0 块的 4 份同类服务方案这类**标杆文档**标出来【包 06 §4：这 4 份注入 0 块】。标杆由人工在知识库管理页标记，代码不写文档名。

写入方式：
- 新入库：入库流水线抽取 + `kb_admin.upload` 写 `meta_fields`（现有路径）。
- 存量回填（**已拍板闭环**，边界修正第 5 条）：`scripts/kb_tag_backfill_dryrun.py` 必须支持两种模式——`--dry-run`（默认，只读预演，输出建议标签 CSV，不写库）与显式 `--apply --csv <file>`（人工审定 CSV 后批量调 `PATCH /api/v1/kb-admin/datasets/{kind}/documents/{document_id}` 回写）；**严禁脚本自动连接 `.19` 或直接写库**，`--apply` 只经公开 API 且需要人工显式双重确认。本轮不对 .19 做任何回填。
- 标签缺失时按"未知"处理，权重为 1，不过滤，保证向后兼容。

### 3.4 query 净化（检索前）

现状：`_retrieve_one` 用 `task.response_points`（矩阵行原文）做 query，资格条款词（商业信誉、财务会计制度）混入【包 06 §5】。

设计 `domain/technical_query_plan.py`：
1. **条款净化**：对每个要点调用 `technical_clause_cleaning` 已有的类别判定，丢弃 business_or_packaging / 资格 / 格式类；保留技术动作词。
2. **评分行剥离**：要点文本若命中评分行特征（`technical_digest.is_score_table_row` 或"\d+分"+评分表头），只保留评分项名称，不带分值和评审说明。
3. **技术栈**：取冻结事实表 `tech_route`，不再用 `_DOMAIN_VOCAB`；通用运维动作词移到 `taxonomy/tech_vocab.json`。
4. 结果写入 `SectionQueryPlan.debug.dropped_terms`，便于验收统计"资格词进入 query 的次数 = 0"。

### 3.5 章节路由（检索中）

新增 `taxonomy/rag_routes.json`（数据，不是代码），键为 `infer_section_type()` 已有的节类型：

```json
{
  "service_process":   {"history": 1.0, "manuals": 0.6, "fault_cases": 0.0, "products": 0.3, "boost": {"document_type": {"service_plan": 2.5, "implementation_plan": 1.5}}},
  "emergency":         {"history": 1.0, "manuals": 0.6, "fault_cases": 0.6, "products": 0.2, "boost": {"document_type": {"service_plan": 2.0}}},
  "team_staffing":     {"history": 1.0, "manuals": 0.0, "fault_cases": 0.0, "products": 0.0, "boost": {"document_type": {"service_plan": 2.0}}},
  "product_tech":      {"history": 0.6, "manuals": 1.0, "fault_cases": 0.2, "products": 1.0},
  "default":           {"history": 1.0, "manuals": 0.5, "fault_cases": 0.0, "products": 0.3}
}
```

- `wants_fault_cases` 改为 `route[section_type]["fault_cases"] > 0`，只看节类型（由标题 + 蓝图 `owned_themes` 推断），**不再看要点文本**。
- 产品族过滤：本标 `tech_route` 映射出的产品族集合作为 manuals/fault_cases/products 的元数据条件（沿用 `_call_kb_search` 现有的元数据回退阶梯：有条件 → 宽松条件 → 无条件）；history 不过滤产品族，只加权。
- 行业：同行业 ×1.3，异行业 ×1.0（不惩罚，跨行业运维机制可复用，靠 §3.7 净化去事实）。

### 3.6 归一化与预算（排序）

现状：故障短切片相似度均值 0.655 高于 history 的 0.475，9/18 节 top-1 是故障笔记【包 06 §3】；原因是短文本在向量检索中天然偏高分，而 `retrieve_dual` 直接按原始分混排。

设计：
- **库内分位归一化**：每个数据集返回的结果按库内排名转成分位分 `q ∈ (0,1]`，再乘路由权重和 boost。
- **短切片惩罚**：正文 < 200 字的切片 ×0.6（阈值放 `taxonomy/rag_routes.json`）。
- **预算**：沿用 `technical_rag_consume.GROUP_CAPS`，新增比例约束：history（含标杆）占知识预算 ≥ 50%（有可用 history 时）；fault_cases ≤ 20% 且只在 `fault_cases>0` 的节；`retrieve_for_section` 的拼接顺序改为按最终分排序，不再固定 materials 在前。
- 标杆文档（`quality_tier=benchmark`）在同节同主题下优先入选，但仍受 `cooldown` 与跨节去重约束（`record_usage` 已有）。

### 3.7 消费层净化（入 Prompt 前）——含已拍板边界修正第 1 条

复用 `technical_rag_consume.select_for_prompt` 现有决策（fragment / cooldown / fault one-shot / cross_domain / theme gate / scrub），新增"事实性记号"净化 `scrub_fact_tokens()`。

**作用域红线（2026-12-18 拍板）**：本节净化**仅作用于入 Prompt 前的跨产品 RAG 切片**，且严格限定为"不属于本标 `tech_route` 产品族"的专属工具与报错码；**严禁**将本条规则下放到 L3 正文自愈层对投标文件正文做一刀切删除（见 §4.4 第 5 条）。本标 `tech_route` 产品族内的合法工程标识符——如 `MON_GET_DATABASE`、`HADR_STATE`、`SQL0964C`、`APT_CONFIG_FILE` 等全大写英文+下划线/数字组合——是运维技术正文的真实指令与参数，任何一层都不得误删。

| 记号类别 | 识别方式（通用规则） | 处理 |
|---|---|---|
| 认证、体系 | 复用 `technical_quality._AI_CERTIFICATION` 与新增通用模式（`ISO\s?\d{4,5}`、`CMMI`、`ITSS` 等写在 taxonomy） | 删除该短语，保留句子其余部分 |
| 外单位名 / 客户名 | 复用 `knowledge_anonymize.scrub_names`、`writing_knowledge_prompt.history_foreign_names` | 替换为"某客户" |
| 产品与工具名 | `taxonomy/product_family.json` 里登记的产品/工具名，且**不在本标 `tech_route`** | 替换为产品族通称（如"数据库性能报告工具"） |
| 报错码、内部参数 | 通用模式：全大写英文 + 下划线/数字组合、`sql\w+`、`ORA-\d+` 类，**且命中项不属于本标 `tech_route` 产品族**（本族指令与参数一律豁免） | 删除 |
| 年月日、数量战绩 | 复用 `scrub_foreign_entities_and_dates`、`technical_quality._metric_mentions` | 删除或泛化 |

参考块标题（`writing_knowledge_prompt.HISTORY_CONSUME_HEADING`）加一句："以下只借鉴写法和机制，不照抄任何名称、数字、认证和案例。"

---

## 4. 质量核对 8 条 → LLM 四层写作约束与文风升级设计（PR-2 落地约束，PR-3 删用户面）

### 4.1 8 条去向映射

| 原规则（`technical_quality.evaluate_quality`） | 新归属 | 具体落点 |
|---|---|---|
| 1 大纲覆盖与一一响应 | L2 + L4 | L2 单点归属（每个评分点/技术条款只归一个节）；L4 只显示"技术红线未覆盖" |
| 2 评分得分点有实质段落 | L1 + L2 | L1 四层写法；L2"本节必答要点"只放本节拥有的技术评分点 |
| 3 结合客户实际 | L2 | L2 全局事实只取招标原文来源（`source_kind=tender_clause`） |
| 4 目录层级 1～4 合理 | L3 自愈 | 复用 PR #75 `infra/docx_markdown.py:_demote_to_para / _official_heading / _renumber_headings` |
| 5 开收与图文总结 | L1 | 写作风格约束，不再检测 |
| 6 措施可落到招标场景 | L1 + L2 | 四层写法 + 本标技术栈 |
| 7 规范书条款体现 | L2 + L4 | L2 约束句保留 `[标:]`；L4 只显示未响应的技术废标条款 |
| 8 扣住项目核心 | L2 | "标题与定位"块 |

### 4.2 L1 System Prompt（`domain/technical_section_prompt.py:SECTION_SYSTEM_V2`）

在现有文本上**增改**以下约束（保留现有表格、占位符、防造假条款）：

1. **自称**："投标人一律自称'{bidder_self_name}'，不用'我方/本方/乙方'"`bidder_self_name` 默认"我公司"，按公司配置（导出设置），不写死。
2. **禁机械前缀**："不以'应答：''响应：''完全响应''满足'起句，直接写做法。"
3. **四层写法**："每个服务承诺按'承诺 → 机制与步骤 → 工具/台账/审批与回退 → 交付物与验收口径'展开；能列表的步骤用一张管道表格。"
4. **无负偏离**："不写'无法/暂不/另行协商'类负偏离；缺事实写 [待人工补充：…]。"
5. **法律措辞红线**："不写'不可撤销、无条件、关联方、已纳入合同附件、已签署承诺函、承担连带责任'等法律或资金措辞；需要时写 [待商务确认：…]。"
6. **数值来源**：保留"只能使用招标原文或冻结承诺账本登记的数值"，补一句"可用性百分比、认证、案例数量一律不写，除非输入里明确给出"。

### 4.3 L2 Section Prompt（`technical_section_prompt.build_section_prompt / assemble_section_prompt`）

块结构沿用 `PROMPT_BLOCK_CAPS / BLOCK_PRIORITY`，总预算 `USER_PROMPT_BUDGET=6500` 不变，改的是**块内容来源**：

| 块 | 变化 |
|---|---|
| 本节必答要点 | 只来自 `volume=technical` 且 `owner_section=本节` 的评分点与技术条款；分值和评审说明剥离 |
| 全局项目事实 | `_compact_fact_lines` 只输出 `source_kind ∈ {tender_clause, ledger, manual}` 的事实；`scoring_row` 来源直接丢弃 |
| 冻结承诺账本 | 复用 PR #75 `commitment_ledger.partition_for_section`；只输出 tier T0/T1，T2 输出为"待商务确认"提示，T3 不输出 |
| 企业资料 | 增"本公司可写的产品清单"（来自企业 products 库/证书库），为空则写"产品清单待人工补充" |
| 公司过往同类服务响应参考 | 标题改为"写法参考（只借鉴写法，不抄名称、数字、认证、案例）" |
| 他节详述 | 复用 `_other_outline_lines`，并加"本节不重写"的主题列表，配合 §5.4 去重 |

### 4.4 L3 写后静默自愈（确定性，模型输出后立即执行）

在现有 `export_sanitizer.sanitize_body`、`text_humanizer`、PR #75 的伪标题降级与机器键剥离之后，追加 `domain/section_selfheal.py`（新文件，≤400 行）：

1. **自称统一**：句首或主语位置的"我方/本方/我公司/本公司/乙方（指投标人时）"替换为 `bidder_self_name`；`[标:…]` 引文、引号内原文、合同条款引用不替换。
2. **去机械前缀**：`^(我方|我公司)?(应答|响应)[:：]\s*(完全响应|满足|响应)[。，,]?` 删除。
3. **占位符入表**：表格单元格内的长占位符缩短为 `[待人工补充：xx]`，复用 PR #75 的表格修复。
4. **伪标题降级 + 补句号**：复用 `_demote_to_para`，降级后无句末标点的补"。"
5. **硬污染词（含已拍板边界修正第 1 条）**：正文层只做 Evidence Gate 规则（§5.2）规定的处置，**不单独再造一套**；§3.7 的"报错码、内部参数"净化**不下放到本层**——严禁在 L3 正文自愈层一刀切删除全大写英文+下划线/数字组合或 `sql\w+`，`MON_GET_DATABASE`、`HADR_STATE`、`SQL0964C`、`APT_CONFIG_FILE` 等本标 `tech_route` 产品族合法工程指令必须原样保留。

### 4.5 L4 覆盖视图红线台

详见 §6.6。原 8 条卡片下线，界面只保留三类：技术废标红线/负偏离阻断、跨章核心数值冲突、人工补录与商务拍板汇总清单。

---

## 5. 事实表纠偏、硬 Evidence Gate、商务承诺分级与跨章去重设计（PR-2）

### 5.1 事实表纠偏

**问题**：`global_fact_sheet.sla_response` = "履约质量 | 服务方案 | 服务方案 | 10分 | 投标人须提供详细的服务方案…"【包 17-workspace.json】；"3 个月延保""两个月内制定预案"被误当成服务期冲突【包 05 §F-02/F-04】。

**设计**（全部为确定性代码）：

1. **事实带来源**：`build_global_fact_sheet` 输出的每个事实改为
   `{"value": "...", "source_kind": "tender_clause|ledger|manual|model_candidate|scoring_row", "source_ref": "页码/条款号/账本 id", "period_type": "..."}`。
   旧的字符串形态在读取时包装为 `{"value": 旧值, "source_kind": "legacy"}`，不做数据迁移。
2. **评分行过滤器** `is_scoring_row_text(text)`：复用 `technical_digest.is_score_table_row` 与 `scoring_table.parse_score`；命中"表格分隔符 + \d+分 + 评分表头词"即判为评分行，`source_kind=scoring_row`，**不进入事实表取值**，只进入审计日志。
3. **SLA 取值顺序**：`metric_slots.sla_slots`（原文句级解析） → 冻结账本 → 人工 → 模型候选（须过评分行过滤器且能在原文中找到 ≥8 字的连续片段）。`_first_meaningful_nonempty` 改为按上述来源优先级取值。
4. **周期类型**：`technical_fact_prefill.extract_service_profile` 对时间句打 `period_type`：`service_period`（服务期）· `warranty_extension`（延保/延续服务）· `plan_deadline`（"X 内制定/提交"类任务期限）· `delivery_deadline`。`technical_verifier._period_fact_conflicts` 只比较同类型，延保和预案期限不再与服务期冲突。
5. **跨行业词表**：§2 S12 的词表修正；`foreign_domain_terms` 改为短语级命中（例如"备件库存"整体先匹配 `generic_it`），避免单字词误杀。

### 5.2 硬 Evidence Gate（新模块 `domain/evidence_gate.py`）——含已拍板边界修正第 2、3 条

**输入**：节正文（按大纲 markers 切分）+ 三个证据源：
- ① 招标原文 `workflow.files[*].pages`；
- ② 冻结承诺账本 `commitment_ledger.ledger_entries` + 冻结事实表；
- ③ 企业已登记档案：证书库条目、products 库文档元数据（`brand/product_name/model`）、人员名册与案例库（新登记，空则视为无证据）。

**检测对象**（检测器复用现有函数，不重写）：

| 类别 | 复用检测器【码】 | 无证据时的处置 |
|---|---|---|
| 人名 | `technical_verifier._fake_person_name_warnings`、`technical_quality._fake_name_hits` | 自愈：替换为岗位角色 |
| 证书/体系认证（ISO、厂商认证等） | `technical_quality._AI_CERTIFICATION` + taxonomy 通用模式 | 自愈：替换为 `[资质占位符：类型=…]`；正式递交稿导出时仍未补齐 → 阻断 |
| 客户名、项目名、案例数量战绩（如"17 项瓶颈""23 个检查点"） | `technical_quality._unverified_contract_or_case_tokens`、`technical_verifier._achievement_supported` | 自愈：替换为 `[待人工补充：真实案例]` |
| 可用性百分比、SLA 时长（**仅限承诺性/战绩性口径**，见下方百分比边界） | `technical_quality._metric_mentions`、`metric_slots.compare` | 与账本/原文不一致 → 阻断；原文与账本都没有 → 删除该数值 |
| 人数 | `metric_slots.headcount_slots`、`technical_verifier._headcount_section_conflicts` | 不一致 → 进入红线台第 2 类 |
| 法律/资金措辞（不可撤销、关联方、已纳入合同附件、已签署承诺函、连带责任） | 新增通用词表 `taxonomy/legal_terms.json` | 不在招标原文引用内 → **阻断**（T3，见 §5.3） |
| 本标技术栈外的产品与工具 | `technical_verifier._stack_warnings` + §3.7 产品族表 | 自愈：替换为产品族通称 |

**百分比边界（2026-12-18 拍板，修正第 2 条）**：Evidence Gate 仅校验**承诺性/战绩性百分比**——可用性/可用率、故障解决率、及时完成率、性能提升战绩等对外承诺口径；**明确放行常规工程监控告警阈值上下文**：`CPU`/`内存`/`磁盘`/`连接池`/`表空间`/`队列`/`阈值`/`告警`/`预警` 等指标词旁的百分比属于正常工程写法（如"CPU 使用率超过 85% 触发告警"），禁止误删或误阻断。判定按指标词邻近窗口（同行或同句）确定，规则数据进 taxonomy，不在代码里写死指标清单。

**两个执行点**：
- 写后（L3）：`evidence_gate.run(mode="heal")`，能自愈的直接改正文，结果写入 `task.evidence_gate`（命中项、处置、证据缺口）。
- 导出前（硬门禁）：`evidence_gate.run(mode="block")` 接入 `check_orchestrator.run_check` 与 `volume_finalize.check_volume_blockers`。人工可逐条放行，复用 `check_orchestrator.release_key` 的放行机制，放行记录写审计。
- `technical_verifier` 中原编造类函数改为调用 gate 的判定结果，只保留跨节口径、条款引用等软告警，**避免两套判定**。

**导出阻断分层（2026-12-18 拍板，修正第 3 条）**：
- **内部评审稿导出**：仅硬阻断 ① `T3 越权法律措辞`、② `与招标原文/冻结账本直接冲突的 SLA 负偏离`；对已自愈为 `[资质占位符]` / `[待人工补充]` / T2 `[待商务确认]` 的缺口**允许带提示导出**，并在红线台第 3 类汇总，保证内部迭代不被门禁卡死。
- **正式定稿/递交导出**：执行**全量** Evidence Gate 阻断——未补齐的资质占位、未拍板的 T2 承诺、关键证据缺口均拦截，产生 `EVIDENCE_GATE_BLOCKED`（RFC 7807，`details.items` 列出节号、原文片段、类别、缺哪类证据）；保留逐条审计放行机制。内部稿/正式稿的口径由导出参数显式区分并写审计，默认从严（正式稿）。

### 5.3 商务承诺分级（扩展 `domain/commitment_ledger.py`）

在 PR #75 的量化门槛与 `missing_evidence` 基础上，给每个账本条目加 `tier`：

| 级别 | 含义 | 来源 | 正文处理 |
|---|---|---|---|
| T0 招标强制 | 招标原文要求的响应（服务期、到场时限等） | 原文 | 照写 |
| T1 已登记可承诺 | 账本里有量化值和证据 | 账本 | 照写 |
| T2 增值承诺 | 超出招标要求的让利，如延保、额外驻场 | 模型或人工提出 | 未拍板 → 正文写 `[待商务确认：xx]`，进红线台第 3 类；拍板后转 T1 |
| T3 法律/资金类 | 不可撤销、关联方、承诺函签署、保函、连带责任 | 只允许来自招标原文 | 模型不得生成；正文出现即阻断 |

拍板接口（**已拍板批准**，/api/v1）：`POST /api/v1/projects/{project_id}/commitments/{entry_id}/decision`，body `{"decision": "approve|reject", "note": "..."}`，只有项目负责人或商务角色可调用；写入 `approved_by / approved_at` 并让账本版本 +1（触发 `distilled_ledger_version` 失效重算）。PR-2 落地时同步后端错误码表、OpenAPI 契约与前端 `codes.ts`（新错误码 `EVIDENCE_GATE_BLOCKED`、`COMMITMENT_DECISION_REQUIRED`）。

报告中"3 个月延保 → 不可撤销 / 关联方 / 已纳入承诺函"【包 raw-paragraphs.txt:483-492】在新设计下的结果：延保句降为 T2 占位；"已纳入合同附件""承诺函中明确签署"命中 T3，导出阻断。

### 5.4 跨章去重——含已拍板边界修正第 4 条

- 复用 `technical_quality._same_section_duplicate`（节内）并扩展为跨节：对所有节的段落做字符 5-gram SimHash，**相似度 ≥ 0.78 且段落长度 ≥ 120 字**的段落对才进入去重（2026-12-18 拍板提高阈值，原稿 0.6 无长度门槛误杀风险过高）；实现时可叠加词袋重合度双重校验，两个条件同时满足才判定重复。
- **禁止替换的段落（拍板红线）**：包含 Markdown 表格、独立产品名或专属评分点的段落一律不得替换，即使相似度达标。
- **保留谁**：按蓝图 `owned_themes` 的单点归属，归属节保留原段；其他节替换为一句承接"相关机制见 X.Y 节"。
- **审计**：每次替换必须记录审计日志（节号、原文指纹、替换句、相似度、时间），可回查可撤销。
- 写前预防：L2"他节详述"块列出已归属其他节的主题；写后兜底：L3 去重。
- 数值类重复（同一 SLA 在多节写法不同）不去重，交 `metric_slots.compare` 判冲突，进红线台第 2 类。

---

## 6. 工作流状态机、SSOT 回流、上游三分流与覆盖视图聚合设计（PR-3）

### 6.1 状态机守卫——含已拍板边界修正第 5 条

- 新增 `domain/workflow_guards.py:require_parse_confirmed(workflow)`，抛 `DomainError(409, "PARSE_NOT_CONFIRMED", …)`（复用现有错误码）。
- 接入点：`technical_outline.confirm_directory`、`outline_plan.confirm_outline_plan`（E7 的两条绕过路径）、技术分册整卷生成入口。
- 存量数据（已出现 `parse_confirmed=false` 且 `plan_confirmed=true`）：**不改库**，读时用 `plan_confirmed_effective = parse_confirmed and plan_confirmed`；前端显示"解析待确认"，确认解析后自动恢复。现有失效链（`parse_decisions`、`post_process`、`parse_review` 等处把 `plan_confirmed` 置 False）不变。
- **测试适配（2026-12-18 拍板）**：接入 `require_parse_confirmed` 时，必须同步清查并更新受影响的历史后端单测与 Playwright E2E 夹具，按正式顺序先调 `parse/confirm` 再确认大纲；**严禁为迁就旧测试而放宽状态机守卫**。编码前先核查 `domain/compliance_rules.py` 与 `domain/chapter_generation.py` 的影响面（原设计附注要求保留）。

### 6.2 章节循环状态

- 技术分册整卷生成完成后对每章调用 `record_loop(kind="technical_volume")`；
- `human_queue` 对"有正文但无 loop 记录"的章节显示 `generated_unchecked`（新状态值，进入 `field_metadata.py` 的枚举与 OpenAPI），不再算 `not_started`。

### 6.3 路由确认口径

- `matrix.routing_state(row)` 唯一派生：`confirmed`（行已确认且分卷已确认）/ `pending`（其他）。
- 行确认接口在行状态置 `confirmed` 且已有分卷时，同事务补写 `volume_confirmed_at`；读侧用派生函数，消除 644 vs 643 的差 1。

### 6.4 SSOT 回流（响应类型）

1. 修 E1：蒸馏三处切节统一带 markers（§2 S5，**已随 PR-0 落地**）。
2. 蒸馏在三个时机触发：整卷生成后（现有）、单节重写/助手改写后（`technical_assistant.py` 已有 markers，补调用）、人工编辑保存后。
3. 矩阵 `GET /matrix` 行新增只读字段 `effective_response_type` 与 `response_type_source`（`manual | derived | none`）；`matrix.xlsx` 导出用 `effective_response_type`。人工列 `response_type` 语义不变（人工优先、无正文不投影）。
4. 覆盖视图与矩阵同调 `effective_response_type()`，不再各算各的。

### 6.5 上游三分流

| 对象 | 现状【码 / 包】 | 设计 |
|---|---|---|
| 评分点 | "报价公式 30 分"进了技术评分索引【包 05 §T-05】；`scoring_table` 已有 `objective_or_price_item` 与分部上下文 | 评分行增加 `volume ∈ {technical, business, price}`；价格公式检测器（评标基准价、偏差率、报价得分 = …）在 `verify_llm_scoring_items` 前判定为 price；技术大纲只消费 technical |
| 废标/否决项 | 138 条未分流，人工复核只有 30 条是真技术项【包 05 §4】 | `build_digest` 给每条打 `triage ∈ {tech_redline, business, qualification, format, unclassified}`，判定复用 `technical_clause_cleaning` 的类别与"投标人技术义务"正则；只有 `tech_redline` 进技术大纲与红线台第 1 类，其余进现有 `compliance_rules` 清单 |
| 团队章 | 被判为商务灌水【包 05 §F-07】 | 去掉 `technical_quality.COMMERCIAL`（S2）；团队与人员配置若对应技术部分评分点，即为技术内容 |

### 6.6 覆盖视图聚合（红线台）

新增只读计算 `domain/redline_board.py:build_redline_board(workflow, outline, content)`，随 `GET /api/v1/projects/{project_id}/outline/plan` 返回 `redline_board`：

- **分组键**：`(类别, 根因码, 规范化事实键, 章节)`。根因码来自告警族（事实冲突、人数口径、跨节口径、证据缺口…），规范化事实键如 `sla.response`、`headcount.onsite`。
- **三类**：
  1. 技术废标红线 / 负偏离阻断：`triage=tech_redline` 且未覆盖或响应为负偏离；Evidence Gate 阻断项。
  2. 跨章核心数值冲突：`metric_slots.compare` 结果，按事实键聚合，列出各节取值。
  3. 人工补录与商务拍板：`[待人工补充]`、`[资质占位符]`、T2 待拍板承诺、空库提示（内部评审稿允许带提示导出的缺口也在此类汇总）。
- 每组给出：受影响节、条数、一条代表原文、处理入口（跳转节 / 拍板 / 放行）。
- 覆盖行只保留行级告警（如该条款本身未被任何节覆盖）；任务级告警只出现在红线台。

预期效果：报告中 2272 条引用、63 条唯一告警【包 05 §2】，按根因聚合后应降到几十组以内，并且每组都能对应一个处理动作。

---

## 7. 前端 / OpenAPI 影响面与向后兼容策略

### 7.1 接口变化（全部在 /api/v1，`export_openapi.py --check` 零漂移）

| 接口 | 变化 | 兼容 | PR |
|---|---|---|---|
| `GET /api/v1/projects/{id}/outline/plan` | 新增 `redline_board`；`coverage[].verify_warnings` 只含行级告警；`technical_quality` 标 `deprecated`，返回 `null` | 字段保留一个版本，旧前端读到 null 不报错 | PR-3 |
| `GET /api/v1/projects/{id}/matrix` | 行新增只读 `effective_response_type`、`response_type_source`、`routing_state` | 纯新增 | PR-3 |
| `GET /api/v1/projects/{id}/matrix.xlsx` | 响应类型列改用 effective 值 | 列名不变 | PR-3 |
| `POST /api/v1/projects/{id}/outline/plan/confirm`、大纲目录确认 | 未确认解析时返回 409 `PARSE_NOT_CONFIRMED` | 复用现有错误码 | PR-3 |
| `POST /api/v1/projects/{id}/exports`、检查接口 | 新阻断码 `EVIDENCE_GATE_BLOCKED`、`COMMITMENT_DECISION_REQUIRED`（RFC 7807，**已拍板批准**；落地时同步后端错误码表、OpenAPI 与前端 `codes.ts`） | 新增错误码，旧前端按通用错误展示 | PR-2 |
| `POST /api/v1/projects/{id}/commitments/{entry_id}/decision` | 新接口（**已拍板批准**） | 新增 | PR-2 |
| `PATCH /api/v1/kb-admin/datasets/{kind}/documents/{document_id}` | 契约不变；文档化新增元数据键 `product_family`、`quality_tier` | 不变 | PR-1 |
| `POST /api/v1/kb-admin/retrieval-test` | 返回新增 `route_debug`（节类型、权重、归一化分、丢弃词） | 纯新增 | PR-1 |
| 人工队列接口 | 状态枚举新增 `generated_unchecked` | 前端未知枚举按"未开始"兜底显示 | PR-3 |
| `workflow_schemas.py` | `GlobalFactSheet` 事实值允许对象形态；`TechnicalQuality` 标弃用；新增 `RedlineBoard`、`EvidenceGateResult`、`CommitmentEntry.tier` | 读时兼容旧字符串 | PR-2/3 |

### 7.2 前端改动

| 文件【码】 | 改动 | PR |
|---|---|---|
| `project/CoverageQualityPanel.tsx`、`project/coverage-quality-core.ts` | 8 条卡片换成红线台三栏；删除 `task_id` 回填 | PR-3 |
| `project/CoverageView.tsx`、`project/coverage-qc.ts` | 显示 `effective_response_type` 与来源角标 | PR-3 |
| `editor/WritingPlanReview.tsx`、`editor/EditorPage.tsx` | 去掉 8 条入口；显示 Evidence Gate 节级命中 | PR-2/3 |
| `shared/types.ts` | 同步类型（由 OpenAPI 生成或手工同步） | 各 PR |
| 知识库管理页 | 文档元数据表单加"产品族""标杆"两个字段 | PR-1 |
| 新增承诺拍板抽屉 | 红线台第 3 类的"拍板"入口 | PR-2 |
| `e2e/iss064-workflow-qc.spec.ts` | 断言改为红线台 | PR-3 |

### 7.3 向后兼容原则

- workflow JSON 不做批量迁移；所有新字段**读时补默认**（事实对象化、`tier` 缺省为 T1、`volume` 缺省按现有分部上下文推断、`triage` 缺省 `unclassified`）。
- 不新增 alembic 迁移，除非落地时确认某字段在关系表中（届时单独评审）。
- 前后端部署顺序：后端先上（新增字段 + 旧字段保留），前端后上；回滚任一侧都不报错。
- PR-3 删除 8 条用户面之前，PR-2 必须已经上线 Evidence Gate，保证"检测能力不出现空窗"（已拍板决定第 4 条）。

---

## 8. 分 PR 实施路线图、风险点与跨行业验收标准

### 8.1 顺序与依赖（2026-12-18 拍板定稿）

```
PR-0 方案落盘 + 切节修复（S5）
   │
   ▼
PR-1 RAG 选库/标签/路由/净化 ──┐
                                ├──> PR-3 状态机 + SSOT 回流 + 三分流 + 红线台（删 8 条用户面）
PR-2 事实表 + 四层约束 + Evidence Gate + 承诺分级 + 去重 ──┘
```

PR-1 与 PR-2 相互独立，可并行；PR-3 依赖 PR-2（红线台第 1、3 类要用 gate 与 tier 结果，且 8 条用户面下线须待 Evidence Gate 合并后执行）。E1 的切节修复（S5）**已随 PR-0 提前落地**，立刻消除 451 行空类型。**全部 PR 合并进 `main` 后再统一发版 `.17`**，中途不对 `.17` / `.19` 做任何部署或写操作。

### 8.2 PR-1：RAG 精准选库、四维标签、章节路由与净化

- **范围**：§3 全部；S7～S11。
- **文件**：`domain/technical_rag.py`、`domain/technical_query_plan.py`、`domain/technical_rag_consume.py`、`domain/technical_volume.py:_retrieve_one`、`domain/writing_knowledge_prompt.py`、`domain/kb_preprocess.py`、`infra/ragflow_pipelines.py`（只加元数据字段）、`api/kb_admin.py`（retrieval-test 调试输出）、新增 `taxonomy/rag_routes.json`、`taxonomy/product_family.json`、`taxonomy/tech_vocab.json`、回填脚本 `scripts/kb_tag_backfill_dryrun.py`（**须支持 `--dry-run` 与显式 `--apply --csv <file>` 双模式**，边界修正第 5 条）；前端知识库管理页。
- **回归测试**：`tests/test_iss083_rag_route.py`（路由、故障库只进故障类节、归一化后短切片不压过 history）、`test_iss083_query_sanitize.py`（资格词不进 query）、`test_iss083_fact_token_scrub.py`（**含本标 `tech_route` 产品族合法标识符豁免用例**：`MON_GET_DATABASE`/`HADR_STATE`/`SQL0964C`/`APT_CONFIG_FILE` 类全大写工程指令不得被净化）、`test_iss083_tenant_isolation.py`（跨租户 0 条、tender 库隔离、空库显式标记）。
- **实机验收**（在同一份招标、同一知识库上重跑后只读统计，部署由人工负责）：
  - 标杆文档在匹配节类型中被注入（报告中 4 份标杆现为 0 块）；
  - 非故障类节的故障切片注入 = 0，故障切片占比 ≤ 20%，top-1 为故障笔记的节 ≤ 2/18（现 9/18）；
  - query 中资格/商务词出现 = 0；
  - 注入切片净化后，本标技术栈外的产品/工具名、外单位名、报错码 = 0；
  - 空库在 `rag_summary` 与红线台中 100% 显式提示。

### 8.3 PR-2：事实表纠偏 + 四层写作约束 + Evidence Gate + 承诺分级 + 跨章去重

- **范围**：§4.2～§4.4、§5 全部；S6、S12、S13。
- **文件**：`domain/technical_fact_sheet.py`、`domain/technical_model_extract.py`、`domain/technical_fact_prefill.py`、`domain/technical_verifier.py`、`domain/commitment_ledger.py`、`domain/technical_section_prompt.py`、`domain/text_humanizer.py`、`domain/export_sanitizer.py`、`domain/check_orchestrator.py`、`domain/volume_finalize.py`、`domain/industry_profile.py`、`taxonomy/industry_lexicon.json`、新增 `domain/evidence_gate.py`、`domain/section_selfheal.py`、`taxonomy/legal_terms.json`、`api/`（承诺拍板路由）、`domain/workflow_schemas.py`；前端拍板抽屉与节级 gate 显示。
- **回归测试**：`test_iss083_fact_source.py`（评分行不进事实、SLA 取 slots）、`test_iss083_period_type.py`（延保/预案期限不与服务期冲突）、`test_iss083_evidence_gate.py`（各类别自愈与阻断、三证据源、放行；**含监控阈值百分比放行用例**——`CPU`/`内存`/`磁盘`/`连接池`/`表空间`/`队列`/`阈值`/`告警`/`预警` 上下文百分比不得误删误阻断；**含内部评审稿/正式递交稿两级阻断差异用例**）、`test_iss083_commitment_tier.py`（T2 占位、T3 阻断、拍板后转 T1）、`test_iss083_selfheal.py`（自称统一但不改引文、去机械前缀；**含合法工程标识符保留用例**——L3 不得删除 `MON_GET_DATABASE`/`HADR_STATE`/`SQL0964C`/`APT_CONFIG_FILE`）、`test_iss083_cross_dedupe.py`（**含防误删用例**：相似度 < 0.78 或段落 < 120 字不去重；含 Markdown 表格/独立产品名/专属评分点的段落禁止替换；替换必留审计日志）；保留并通过 PR #75 的 `test_iss080_commitment_ledger.py`、`test_iss081_section_prompt.py`、`test_iss082_*`。
- **实机验收**：
  - 事实表任一字段来源为评分行 = 0；SLA 与 `sla_slots` 一致；
  - 导出稿中无证据的证书、人名、案例数量、可用性百分比 = 0；T3 法律措辞 = 0；
  - "应答/响应：完全响应"类机械前缀 = 0；自称只有一种；
  - 跨章相似度 ≥ 0.78 且 ≥ 120 字的重复段落对按要求去重且无豁免段落误删；
  - 延保、预案期限类误报的服务期冲突 = 0；"库存"类误判跨行业 = 0；
  - 监控告警阈值上下文百分比误删/误阻断 = 0。

### 8.4 PR-3：状态机 + SSOT 回流 + 上游三分流 + 覆盖视图红线台

- **范围**：§6 全部、§4.5；S1～S4、S14～S16（S5 已随 PR-0 落地）。
- **文件**：`domain/technical_response_distill.py`、`domain/response_trace.py`、`domain/technical_response_plan.py`、`domain/technical_outline.py`、`domain/outline_plan.py`、`domain/outline_orchestrator.py`、`domain/technical_volume.py`、`domain/human_queue.py`、`domain/field_metadata.py`、`domain/matrix.py`、`domain/scoring_table.py`、`domain/technical_digest.py`、`domain/technical_quality.py`（删除用户面，检测函数保留供 L3）、`api/selection_rewrite.py`、新增 `domain/workflow_guards.py`、`domain/redline_board.py`；前端覆盖视图、写作方案评审、e2e。
- **回归测试**：`test_iss083_section_boundary.py`（正文以编号子标题开头时节正文非空，直接复现 E1；**已随 PR-0 落地**）、`test_iss083_coverage_no_copy.py`、`test_iss083_parse_guard.py`（**含历史后端单测与 Playwright E2E 夹具同步适配**：按正式顺序先 `parse/confirm`，严禁放宽守卫迁就旧测试）、`test_iss083_loop_state.py`、`test_iss083_routing_state.py`、`test_iss083_scoring_volume.py`（价格公式不进技术）、`test_iss083_digest_triage.py`、`test_iss083_redline_board.py`、`test_iss083_single_track.py`（§2 末尾的单轨检查）；前端 `pnpm --dir frontend/web test`、lint；`node scripts/check-project-governance.cjs`。
- **实机验收**：
  - 已生成节的 effective 响应类型为空 = 0（现 451/518）；矩阵 `effective_response_type` 覆盖率与覆盖视图一致；
  - 覆盖行复制的任务级告警 = 0；红线台组数为几十组以内且每组可处理；
  - `parse_confirmed=false` 时能确认大纲的路径 = 0；
  - 有正文的章节循环状态为 `not_started` = 0；
  - `routing_pending` 与未确认行数一致；
  - 价格/商务评分点进入技术大纲 = 0；废标项技术类分流结果与人工复核（约 30 条）一致。

### 8.5 跨行业验收（PR-1/2/3 都要过）

1. **零硬编码检查**：新增治理测试，扫描 `domain/`、`taxonomy/` 下是否出现测试夹具中登记的客户名、具体数据库/中间件品牌名作为判定条件（taxonomy 的产品族映射表除外，且映射表只允许"品牌 → 族"的数据形态）。
2. **至少三份不同行业招标**回放：本轮的金融类运维标 + 一份制造/烟草类 + 一份政务或医疗类，各自统计上述指标；任一行业指标退化即不合入。
3. 行业判定只来自 `industry_lexicon.json` 与知识库 `industry` 标签，不在代码里出现行业名分支。

### 8.6 风险点与应对

| 风险 | 影响 | 应对 |
|---|---|---|
| 存量知识库标签缺失或不准 | 路由加权失效 | 缺失按权重 1 不过滤；回填 `--dry-run` 只出预演 CSV，人工审定后 `--apply --csv` 经 API 写回；验收按"有标签 / 无标签"两组分别统计 |
| RAGFlow 元数据条件在部分版本不生效 | 过滤退化 | 沿用 `_call_kb_search` 的元数据回退阶梯；应用侧再按标签重排 |
| Evidence Gate 误阻断 | 导出被卡 | 默认自愈优先；阻断项可逐条放行并留审计；内部评审稿只硬阻断 T3 与 SLA 负偏离两类（修正第 3 条）；上线首周统计放行率，> 30% 的类别回调阈值 |
| 净化误杀合法工程标识符 | 正文技术失真 | §3.7 净化限定跨产品 RAG 切片与本族豁免；L3 层严禁一刀切删除全大写组合（修正第 1 条），回归测试锁定 |
| 百分比门禁误伤监控阈值写法 | 误删误阻断 | 指标词邻近窗口放行（修正第 2 条），回归测试锁定 |
| 跨章去重误删 | 某节内容变薄 | 阈值 ≥ 0.78 且 ≥ 120 字双重门槛、表格/产品名/评分点段落禁止替换、逐条审计日志（修正第 4 条）；替换句带跳转 |
| 自称替换改坏引文 | 原文失真 | 引文、`[标:]`、引号内与合同条款不替换；测试覆盖 |
| 删除 8 条后检测空窗 | 质量回退 | PR-3 依赖 PR-2 先上线；检测函数下沉而非删除 |
| Prompt 预算超限 | 本节要点被裁 | 预算 6500 不变，新内容替换旧内容（如评分说明剥离），用 `assemble_section_prompt` 现有裁剪统计验收 |
| 前后端发布不同步 | 页面报错 | 字段只增不删一个版本；新枚举前端兜底 |
| 修复 E1 后大量历史项目投影突然出现 | 用户感知变化 | 属预期修正；发布说明中说明"响应类型由空变为实际值" |
| 状态机守卫堵死旧测试流程 | 测试大面积失败 | 按拍板修正第 5 条同步适配测试与 E2E 夹具，先 `parse/confirm` 再确认大纲，严禁反向放宽守卫 |

---

## 附：本轮核查边界（原稿保留）

- 原稿只读：未修改仓库代码，未建分支、提交、PR，未发表 Issue 评论；未连接 .17 / .19 的任何服务与数据库。
- 审计 zip 只解压阅读，未运行其中任何脚本。
- 未逐行精读的大文件：`domain/compliance_rules.py`（5369 行，仅确认与"不可撤销/关联方"相关的现有规则位置）、`domain/chapter_generation.py`（仅确认 `record_loop` 调用点）。**PR-2/PR-3 编码前需在这两处补一次影响面核查**（已拍板保留此要求）。
