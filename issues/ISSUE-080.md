为什么有这个文件：登记解析链路仍需单轨化收口、废标红线闭环盲区与写前承诺口径分裂的共性缺陷，并跟踪第一阶段架构收口。

它解决什么问题：避免跨行业招标书在解析、评分仲裁、目录挂载、废标核验与写作承诺口径上继续依赖样本补丁或双写竞争，确保后续写作 Prompt 与导出修复有统一事实真源。

# ISSUE-080：解析单轨化、废标真闭环与写前承诺对照表

| 项目 | 内容 |
|---|---|
| Issue ID | ISSUE-080 |
| 类型 | bug |
| 优先级 | P0 |
| 状态 | in-review |
| 登记日期 | 2026-12-14 |
| 最后更新日期 | 2026-12-14 |
| revision | parse-unification-commitment-ledger-r1 |
| 关联 Task | [BE-ISS080-T01](../docs/tasks/ISS080-PARSE-UNIFICATION-COMMITMENT-LEDGER.md#be-iss080-t01) |
| 关联 PR | [#73](https://github.com/Faith-Neil/if-children-have-been-grown/pull/73)（分支 `feat/iss-080-parse-unification-commitment-ledger`） |
| 本地验收 | 已完成（418 项定向测试 0 failed；全套离线门禁 exit 0） |
| 合入 | 未合入 |
| 发布 | 未发布 |
| 交付说明 | [BE-ISS080-T01](../docs/delivery/BE-ISS080-T01.md) |
| 代码 / 流程解释 | [BE-ISS080-T01](../docs/code/BE-ISS080-T01.md) |
| 验证记录 | [ISSUE-080 验证记录](../docs/testing/iss080-parse-unification-commitment-ledger-2026-12-14.md) |

## 现象与证据

基于 `origin/main`（`b2aa86b`）与用户提供的只读全景盘点结论，当前主链路仍存在以下跨行业共性风险：

1. 廉政、反商业贿赂、商务与程序条款分流仍可能只依赖清洗后文本或窄词表；清洗改写一旦弱化关键词，非技术义务会漏进技术范围。行业写作指南按“先命中先采用”，容易被顺带出现的技术词误判行业。
2. 评分解析存在模型审计与确定性规则/启发式回退双写竞争；混排评分行拆分时可能丢失细则上下文，已被模型拒绝的客观人员或业绩加分项仍可能被补回技术评分代表行。
3. 上传新版招标文件执行 `supersede` 重解析时，旧版语境中的 `user_removed` 标记可能永久阻塞新版目录自动挂载；目录模型编排失败的原始输出摘要与失败原因缺少可排障落盘观测。
4. `L0/L1` 技术废标红线目前偏重“写反/数值放宽”检测，存在完全没写也被静默判通过的盲区；对“不提供、无法满足、需另行收费、部分响应”等明确否定/退让语义缺少跨行业确定性检测，同时必须避免误报正常双重否定承诺。
5. SLA、人数、频次、质保、交付物、资质业绩等承诺在招标基线、矩阵响应、历史标书证据、企业档案与写作事实表之间缺少写前自动冻结的单一真源，后续写作容易多节重造数值、无据正偏离或缺私有事实仍硬写。

## 最高设计红线

1. 100% 跨行业通用：生产代码与测试严禁针对任何单一样本、甲方、行业专名或窄词表枚举写特例；逻辑必须对 IT/信息化、医疗健康、建筑工程、制造业、物流、咨询等跨行业招标书通用。
2. 严守冻结面：不修改 `icg/api/knowledge_base.py`、`kb_admin.py`、`kb_preprocess.py`、`icg/infra/ragflow_client.py`、`ragflow_pipelines.py`，并完整保留 `technical_rag.py` 分节写作核心检索阶梯。
3. 保持前端与 OpenAPI 向后兼容：不删除 `workflow` / `workspace` 既有顶层只读投影键；`python backend/bid-core/export_openapi.py --check` 必须 exit 0；不新增前端阻塞弹窗或额外确认步骤。
4. 本阶段只做解析单轨化、目录挂载解耦、废标真闭环与写前自动冻结承诺对照表；写作 Prompt 改写、`other_outline` 接线、假人名形态合并、`text_humanizer` 与 Word 导出修复留给 ISSUE-081。
5. 不提交 `.audit/`、`nul`、`probe_state.json`、`frontend/web/test-results/`；逐文件暂存，严禁裸 `git add -A`、强推或自动合并；Issue 与任务卡最高 `in-review`，不改 ISSUE-073～079 状态。

## 影响与分流

- 影响范围：条款清洗分流、行业识别、评分抽取仲裁、重解析挂载、目录审计、废标约束核验、矩阵响应事实蒸馏、事实表、蓝图卡与编排链路。
- 本次处理范围：用户指定的三笔干净提交、跨行业合成单测、受影响回归、全套离线门禁、治理文档与 PR 创建。
- 不涉及部分：写作 Prompt 改写、`other_outline` 接线、假人名形态合并、`text_humanizer`、Word 导出修复、生产部署、真实全量重生成；冻结面文件不修改。
- 依赖与阻塞解除条件：无外部输入依赖；真实 RAGFlow/真实模型验证仍受内网与门控环境限制，不能冒充已完成。

## 实施任务与互链

| Task ID | 输入与目标 | 涉及路径 | 验收 | 当前状态 |
|---|---|---|---|---|
| [BE-ISS080-T01](../docs/tasks/ISS080-PARSE-UNIFICATION-COMMITMENT-LEDGER.md#be-iss080-t01) | 三笔提交完成第一阶段架构收口 | `technical_clause_cleaning.py`、`industry_writing_guide.py`、`technical_clause_extract.py`、`scoring_table.py`、`technical_outline.py`、`technical_digest_outline.py`、`technical_constraint_check.py`、`commitment_ledger.py`（新增）、`technical_matrix.py`、`technical_fact_sheet.py`、`technical_response_distill.py`、`technical_blueprint.py`、`tender_orchestrator.py`、`technical_volume.py`、`tests/backend/test_iss080_*.py` | AC-01～AC-12 | in-review |

## 验收条目

| 编号 | 可检查的完成条件 | 结果与证据 |
|---|---|---|
| AC-01 | 廉政/商务程序分流同时检查清洗后 `text` 与原始 `quote`，并以通用行为约束句型识别廉洁纪律类条款；保密、信息安全与知识产权归属等正当技术/合规条款不误分流 | 通过：`tests/backend/test_iss080_parse_unification.py` 跨行业正反例覆盖；418 项定向回归 0 failed |
| AC-02 | 行业识别改为按关键词命中数/权重置信度计分；医疗、建筑、制造等文本顺带提到数据库时不被 `it_ops` 抢先误判，多行业回归通过 | 通过：合成多行业置信计分回归通过，包含医疗/建筑/制造文本顺带技术词场景 |
| AC-03 | `_embedded_rows_from_entries` 拆分混排评分项保留完整 `criteria`；主模型审计明确拒绝的同页/同主题客观人员或业绩加分项不被规则/启发式回退补回，主观团队评审项不受影响 | 通过：评分仲裁与混排 criteria 合成回归通过；ISS076～079 既有评分套件 0 failed |
| AC-04 | `supersede` 新版重解析仅清理旧文件/旧目录语境的 `user_removed` 历史包袱并写审计，同一活跃文件版本内手动删节防漏响保护不变；目录模型失败落盘脱敏输出摘要与原因；保留 `extract_pages_read` 并新增 `extract_windows_attempted` 观测 | 通过：本轮封板补充端到端回归，旧行 rejected/superseded 后新版同 matter_key 新建活跃行并进入未挂载池；旧行历史与 reset 审计保留 |
| AC-05 | `L0` 与已挂载 `L1` 技术硬约束在对应章节及全卷正文完全未响应时显式 `missing` / `unaddressed` 告警或阻断；仅针对 `tech_hard`，纯商务/资质条款不误入技术卷 | 通过：实质覆盖判定升级为主体 + 动作/交付 + 英文指标/型号 + 量化门槛，主体词单独命中不再放行；约束套件 29 项通过 |
| AC-06 | `_violates` 增加明确否定/退让语义检测，同时正常承诺与双重否定（如不得发生、不会侵犯、无偏离）零误报 | 通过：明确否定、退让、部分响应、另行收费与双重否定正反回归通过 |
| AC-07 | 新增通用 `commitment_ledger` 后台自动刷新/冻结，整合招标硬指标/红线、既有矩阵 RAG 判定证据与企业/项目事实，不触碰冻结面、不重复发冗余 RAG 检索、不需要人工逐条弹窗确认 | 通过：`commitment_ledger.py` 已接线目录确认与写卷前自动冻结；合成 IT/医疗/建筑类场景回归通过 |
| AC-08 | 承诺记录包含 `commitment_key`、`category`、`tender_baseline`、`frozen_value`、`stance`、`evidence_status`、`owner_chapter_id`、`source_requirement_ids`；向后兼容投影进 `workflow["technical_facts"]["commitment_ledger"]`、`global_fact_sheet` 与 `prompt_fact_sheet_json` | 通过：本轮封板修复 Prompt 读取 live ledger；人工改 30→15 分钟后标量与账本均为 15 分钟，旧 30 分钟仅存 tender baseline |
| AC-09 | 无偏离优先、有据才正偏离；严禁系统自动产出 `deviate` 负偏离；私有事实缺失自动标 `missing_evidence`；人工修改事实表后重新冻结优先尊重人工值 | 通过：历史严格更优才 exceed；missing_evidence 与人工优先回归通过；全部派生路径无自动 deviate |
| AC-10 | `technical_matrix.py`、`technical_fact_sheet.py` 与 `technical_response_distill.py` 优先级理顺；冻结账本为写作/覆盖统一真源，`refresh_distilled_types` 尊重冻结立场且不自动降为 `deviate`，既有 `response_type` 投影与 UI/OpenAPI 兼容 | 通过：本轮封板将账本限定为写前计划立场；写后必须先核验正文实质命中和冻结量化值，60 分钟替代 30 分钟、冲突或 missing_evidence 均 pending_review；OpenAPI check exit 0 |
| AC-11 | `build_section_blueprint` 注入 `owned_commitments` 与 `referenced_commitments`；`confirm_directory` 后与 `write_volume` 前确保账本最新冻结，章节归属唯一且不重复重造数值 | 通过：蓝图归属绑定与引用承诺合成回归通过；目录确认/写卷前自动冻结链路保留 |
| AC-12 | 新增 `tests/backend/test_iss080_*.py`、ISS076～079 回归、受影响清洗/评分/目录/约束/矩阵/事实表/蓝图/技术卷套件、`smoke_t06.py`、OpenAPI check、治理检查、治理测试、`git diff --check` 全部实跑并诚实记录 | 通过：418 项定向回归 0 failed；smoke_t06 / OpenAPI / 治理检查 / 12 项治理测试 / diff check 全部 exit 0 |

## 六份基线 impact 与同步表

| 基线 | impact：有影响 / 无影响 / 待评估及原因 | 更新路径 / 章节 | revision / Issue ID / 日期 | 同步状态 |
|---|---|---|---|---|
| PRD | 无影响；缺陷修复与架构收口不改变产品范围、主流程或验收口径 | `docs/PRD.md` 无需变更 | parse-unification-commitment-ledger-r1 / ISSUE-080 / 2026-12-14 | 已复核 |
| ROADMAP | 无影响；不改变阶段、依赖、优先级或发布顺序 | `docs/ROADMAP.md` 无需变更 | 同上 | 已复核 |
| ARCHITECTURE | 有影响；新增承诺账本领域模块、实质覆盖判定模块与写作前事实冻结数据流 | `docs/ARCHITECTURE.md` 无需改动目录结构；实现细节见 `docs/code/BE-ISS080-T01.md` | 同上 | 已复核，架构骨架无新增应用/微服务 |
| TASK_BOARD | 有影响；新增 BE-ISS080-T01 并跟踪状态 | `docs/TASK_BOARD.md` 总看板 | 同上 | 已登记，最高 in-review |
| PROJECT_STATUS | 有影响；新增 ISSUE-080 当前进展、门禁与限制 | `docs/PROJECT_STATUS.md` | 同上 | 已收尾更新 |
| DOCUMENT_INDEX | 有影响；登记 Issue、任务书及后续交付/代码/验证文档 | `docs/DOCUMENT_INDEX.md` | 同上 | 已登记交付、代码与验证文档 |

## 处理与复核记录

| 日期 | revision / 状态 | 完成事实、问题与下一步 | 证据 / 复核人 |
|---|---|---|---|
| 2026-12-14 | parse-unification-commitment-ledger-r1 / in-review | 已完成三笔实现提交、PR #73 与本轮 4 项 Devin Review P0 封板修复；最高仍保持 in-review，待 QA/PD/PM 复核 | 本地门禁与 `docs/testing/iss080-parse-unification-commitment-ledger-2026-12-14.md` |

## 本地验收与后续合入发布

- 本地验收结论与日期：2026-12-14 通过；418 项定向测试 0 failed，离线门禁全部 exit 0。
- 验证方式、通过及失败项、未覆盖范围：见验证记录；真实 RAGFlow/真实内网模型与生产重部署不在本阶段范围内，未作生产宣称。
- 六份基线同步与互链复核：已执行；PRD/ROADMAP 无影响，ARCHITECTURE 无骨架变更，TASK_BOARD/PROJECT_STATUS/DOCUMENT_INDEX 已同步。
- PR 状态：#73 已创建，待 CI 全绿后由人类流程合并；本 Issue 不自动关闭。
- 合入提交与日期：未合入。
- 发布版本与日期：未发布。

关闭只表示本地验收和同步已完成。本 Issue 最高只能推进到 in-review；done/closed 必须由 QA、PD、主 Agent 与人类 PM 按流程核准。
