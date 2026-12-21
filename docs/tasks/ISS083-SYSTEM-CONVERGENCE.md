为什么有这个文件：把 ISSUE-083 已拍板定稿的架构设计拆成 PR-0～PR-3 四张可验收任务卡，明确各卡范围、依赖、边界修正验收条件与禁止事项。

它解决什么问题：避免实施时偏离定稿设计、提前写后续 PR 的业务代码、或为迁就旧测试放宽状态机守卫；保证 5 条拍板边界修正在对应 PR 落地时可验收。

# ISS083-SYSTEM-CONVERGENCE：RAG 精准选库、四层写作约束、Evidence Gate 与覆盖视图收口任务卡

| 项目 | 内容 |
|---|---|
| 关联 Issue | [ISSUE-083](../../issues/ISSUE-083.md) |
| 登记日期 | 2026-12-18 |
| 版本 | spec-landing-section-boundary-r1 |
| 基线 | origin/main @ 760512e（PR #75 合入后） |
| 分支 | `feat/iss-083-spec-landing-and-section-boundary-fix`（PR-0） |
| 设计真源 | [2026-12-18 ISSUE-083 架构与实施设计方案（定稿）](../superpowers/specs/2026-12-18-iss083-architecture-design.md) |

通用约束：100% 跨行业通用，严禁真实客户/项目专名、行业分支硬编码进代码；不改 `ragflow_client.py` 连接/鉴权/请求方式与 `${company_id}::` 租户前缀；接口只增不删一个版本，`export_openapi.py --check` 零漂移；逐文件暂存；各卡状态最高 `in-review`，`done` 须 QA 签署 + PD 验收 + PM 确认；不提交 `.audit/`、`nul`、`probe_state.json`、`frontend/web/test-results/`；严禁触碰或部署 `192.168.35.17` / `192.168.35.19`；全部 PR 合入 main 后统一发版 `.17`；系统永不自动产出 `deviate`；PR-2/PR-3 编码前先核查 `domain/compliance_rules.py` 与 `domain/chapter_generation.py` 影响面。

<a id="be-iss083-t00"></a>
## BE-ISS083-T00：PR-0 方案落盘与切节修复（S5）

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS083-T00 |
| 状态 | in-review |
| 输入 | origin/main @ 760512e；GitHub Issue #76 评审原稿；2026-12-18 仓库所有者 4 项拍板决定与 5 条边界修正 |
| 目标 | 定稿设计文档正式落盘 `docs/superpowers/specs/`；Issue/任务卡/看板/索引治理同步；`technical_volume.py` 新增 `section_body_for` 薄封装，`technical_response_distill.py` 三处切节统一改调，修复 E1（编号子标题开头时节正文被截空） |
| 涉及路径 | `docs/superpowers/specs/2026-12-18-iss083-architecture-design.md`、`issues/ISSUE-083.md`、`docs/tasks/ISS083-SYSTEM-CONVERGENCE.md`、`backend/bid-core/icg/domain/technical_volume.py`、`backend/bid-core/icg/domain/technical_response_distill.py`、`backend/bid-core/icg/domain/technical_outline.py`（单轨清查发现的同类第四处，范围偏差已在交付文档显式登记）、`tests/backend/test_iss083_section_boundary.py` |
| 验收 | AC-01～AC-08（见 Issue）；新增与受影响套件 0 failed；OpenAPI、治理门禁实跑 |
| 依赖 | ISSUE-082（已合入 main@760512e 的账本/标题/核验基线） |
| 对应提交 | Commit 1 方案落盘与治理同步；Commit 2 切节修复与回归测试 |

边界与禁令（本卡专属）：
- 除切节修复（S5）外，严禁提前写 PR-1/PR-2/PR-3 的业务代码。
- `response_trace.py:103` 切节调用经核查已正确传入 `outline_heading_markers`（Devin Review 终板修复2），本卡仅补回归测试锁定，不改其生产代码。
- 严禁修改 ISSUE-073～082 状态；本卡最高 `in-review`。

<a id="be-iss083-t01"></a>
## BE-ISS083-T01：PR-1 RAG 精准选库、四维标签、章节路由与净化

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS083-T01 |
| 状态 | in-review |
| 输入 | 定稿设计 §3 全部、§2 S7～S11；BE-ISS083-T00 合入 main |
| 目标 | 四维标签（文档类型/项目类型/行业/产品族）+ 标杆标记、章节路由表、query 净化、库内归一化与预算、消费层事实记号净化；不改 RAGFlow 连接、租户前缀与本标临时库 |
| 涉及路径 | `domain/technical_rag.py`、`domain/technical_query_plan.py`、`domain/technical_rag_consume.py`、`domain/technical_volume.py:_retrieve_one`、`domain/writing_knowledge_prompt.py`、`domain/kb_preprocess.py`、`infra/ragflow_pipelines.py`（只加元数据字段）、`api/kb_admin.py`、新增 `taxonomy/rag_routes.json`、`taxonomy/product_family.json`、`taxonomy/tech_vocab.json`、`scripts/kb_tag_backfill_dryrun.py`；前端知识库管理页 |
| 验收 | 设计 §8.2 回归测试与实机验收指标；含拍板边界修正验收条件（见下） |
| 依赖 | BE-ISS083-T00 |

拍板边界修正验收条件（本卡）：
1. §3.7 净化**仅作用于入 Prompt 前的跨产品 RAG 切片**，且严格限定为不属于本标 `tech_route` 产品族的专属工具与报错码；`test_iss083_fact_token_scrub.py` 必须包含合法工程标识符豁免用例（`MON_GET_DATABASE`/`HADR_STATE`/`SQL0964C`/`APT_CONFIG_FILE` 类全大写工程指令不得被净化）。
2. `scripts/kb_tag_backfill_dryrun.py` 必须支持 `--dry-run`（默认，导出建议标签 CSV，不写库）与显式 `--apply --csv <file>`（人工审定 CSV 后批量调 `PATCH /api/v1/kb-admin/datasets/{kind}/documents/{id}` 回写）；严禁脚本自动连接 `.19` 或直接写库。

<a id="be-iss083-t02"></a>
## BE-ISS083-T02：PR-2 事实表纠偏、四层写作约束、Evidence Gate、承诺分级与跨章去重

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS083-T02 |
| 状态 | in-review |
| 输入 | 定稿设计 §4.2～§4.4、§5 全部、§2 S6/S12/S13；BE-ISS083-T00 合入 main |
| 目标 | 事实表带来源与周期类型；L1/L2 写作约束；L3 写后自愈；硬 Evidence Gate（三证据源、分层阻断）；承诺分级 T0～T3 与商务拍板接口；跨章去重 |
| 涉及路径 | `domain/technical_fact_sheet.py`、`domain/technical_model_extract.py`、`domain/technical_fact_prefill.py`、`domain/technical_verifier.py`、`domain/commitment_ledger.py`、`domain/technical_section_prompt.py`、`domain/text_humanizer.py`、`domain/export_sanitizer.py`、`domain/check_orchestrator.py`、`domain/volume_finalize.py`、`domain/industry_profile.py`、`taxonomy/industry_lexicon.json`、新增 `domain/evidence_gate.py`、`domain/section_selfheal.py`、`taxonomy/legal_terms.json`、承诺拍板路由、`domain/workflow_schemas.py`；前端拍板抽屉与节级 gate 显示 |
| 验收 | 设计 §8.3 回归测试与实机验收指标；含拍板边界修正验收条件（见下） |
| 依赖 | BE-ISS083-T00 |

拍板边界修正验收条件（本卡）：
1. **L3 正文自愈层严禁一刀切删除**全大写英文+下划线/数字组合或 `sql\w+`；`test_iss083_selfheal.py` 必须含合法工程标识符保留用例。
2. Evidence Gate 仅校验承诺性/战绩性百分比；**明确放行** `CPU`/`内存`/`磁盘`/`连接池`/`表空间`/`队列`/`阈值`/`告警`/`预警` 等监控告警阈值上下文百分比；`test_iss083_evidence_gate.py` 必须含监控阈值放行与两级导出阻断差异用例。
3. 导出阻断分层：**内部评审稿**仅硬阻断 T3 越权法律措辞与招标/冻结账本直接冲突的 SLA 负偏离，已自愈缺口允许带提示导出并进红线台第 3 类；**正式定稿/递交稿**执行全量阻断并保留逐条审计放行；口径由导出参数显式区分并写审计，默认从严。
4. 跨章去重阈值 **SimHash 相似度 ≥ 0.78 且段落长度 ≥ 120 字**（可叠加词袋重合度双重校验）；**禁止替换**含 Markdown 表格、独立产品名或专属评分点的段落；每次替换记录审计日志。
5. 新错误码 `EVIDENCE_GATE_BLOCKED`、`COMMITMENT_DECISION_REQUIRED` 落地时同步后端错误码表、OpenAPI 契约与前端 `codes.ts`。
6. 编码前先核查 `domain/compliance_rules.py` 与 `domain/chapter_generation.py` 影响面并记录结论。

<a id="be-iss083-t03"></a>
## BE-ISS083-T03：PR-3 状态机、SSOT 回流、上游三分流、红线台与下线质量 8 条用户面

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS083-T03 |
| 状态 | in-review |
| 输入 | 定稿设计 §6 全部、§4.5、§2 S1～S4/S14～S16；BE-ISS083-T02 合入 main（Evidence Gate 必须先上线，检测能力不留空窗） |
| 目标 | `require_parse_confirmed` 统一守卫、章节循环状态、路由确认口径、`effective_response_type` SSOT 回流、评分点/废标项/团队章三分流、覆盖视图聚合红线台、质量 8 条用户面下线（检测函数下沉保留） |
| 涉及路径 | `domain/technical_response_plan.py`、`domain/technical_outline.py`、`domain/outline_plan.py`、`domain/outline_orchestrator.py`、`domain/technical_volume.py`、`domain/human_queue.py`、`domain/field_metadata.py`、`domain/matrix.py`、`domain/scoring_table.py`、`domain/technical_digest.py`、`domain/technical_quality.py`、`api/selection_rewrite.py`、新增 `domain/workflow_guards.py`、`domain/redline_board.py`；前端覆盖视图、写作方案评审、e2e |
| 验收 | 设计 §8.4 回归测试与实机验收指标；含拍板边界修正验收条件（见下） |
| 依赖 | BE-ISS083-T02 |

拍板边界修正验收条件（本卡）：
1. 接入 `require_parse_confirmed` 时必须同步清查并更新受影响的历史后端单测与 Playwright E2E 夹具，按正式顺序先调 `parse/confirm`；**严禁为迁就旧测试而放宽状态机守卫**。
2. 质量 8 条用户面下线必须发生在 PR-2 Evidence Gate 合并之后；底层检测函数下沉给 L3 自愈与门禁复用，不得物理删除检测能力。
3. 编码前先核查 `domain/compliance_rules.py` 与 `domain/chapter_generation.py` 影响面并记录结论。
4. 性能优化要点（PR-0 实测登记）：实现 SSOT 回流时按 `section_body_hash` 对 `sla_slots` 做节级记忆化，压降存量/手工编辑后的现算耗时（PR-0 实测坏情形基准约 24ms/行，节体未变时可整节跳过重算，预计削约一半以上成本；详见 `docs/testing/iss083-spec-landing-section-boundary-2026-12-18.md` 性能核查节）。

## 交付与门禁（各卡通用）

1. 新增 `tests/backend/test_iss083_*.py`（跨行业合成用例），并实跑 ISS076～082 受影响回归。
2. 实跑 `smoke_t06.py`、OpenAPI check、治理检查、治理测试、`git diff --check`；前端受影响时实跑 `pnpm --dir frontend/web test` 与 lint。
3. 补齐 delivery/code/testing、看板/状态/索引，最高 `in-review`。
4. 普通推送并创建 PR，不自动合并；严禁触碰或部署 `192.168.35.17` / `192.168.35.19`。
