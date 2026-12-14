为什么有这个文件：把 ISSUE-080 第一阶段架构收口集中成一张可验收的后端任务卡，明确三笔干净提交、冻结面、跨行业通用红线、输入、验收与禁止事项。

它解决什么问题：避免解析分流、评分仲裁、目录挂载、废标核验与写前承诺事实继续依赖样本补丁、双写竞争或人工口径拼接。

# ISS080-PARSE-UNIFICATION-COMMITMENT-LEDGER：解析单轨化、废标真闭环与承诺账本任务卡

| 项目 | 内容 |
|---|---|
| 关联 Issue | [ISSUE-080](../../issues/ISSUE-080.md) |
| 登记日期 | 2026-12-14 |
| 版本 | parse-unification-commitment-ledger-r1 |
| 基线 | origin/main @ b2aa86b |
| 分支 | `feat/iss-080-parse-unification-commitment-ledger` |

通用约束：

1. 100% 跨行业通用：生产代码与测试严禁样本硬适配、真实项目专名、窄词表枚举或单一行业特例；测试使用合成跨行业样本。
2. 冻结面：不得修改 `backend/bid-core/icg/api/knowledge_base.py`、`backend/bid-core/icg/domain/kb_admin.py`、`backend/bid-core/icg/domain/kb_preprocess.py`、`backend/bid-core/icg/infra/ragflow_client.py`、`backend/bid-core/icg/infra/ragflow_pipelines.py`，并完整保留 `technical_rag.py` 分节写作核心检索阶梯（尤其 `retrieve_raw_for_section`）。
3. 向后兼容：不删除 `workflow` / `workspace` 既有顶层只读投影键（如 `outline_source`、`unassigned_requirements`、`technical_promises`、`rag_injection_usage` 等）；OpenAPI check 必须 exit 0；不新增前端阻塞弹窗或额外确认步骤。
4. 范围边界：本卡只做解析单轨化、目录挂载解耦、废标真闭环与写前自动冻结承诺对照表；写作 Prompt 改写、`other_outline` 接线、假人名形态合并、`text_humanizer` 与 Word 导出修复留 ISSUE-081。
5. 逐文件 `git add`，严禁裸 `git add -A`、强推或自动合并 PR；状态最高 `in-review`；不提交 `.audit/`、`nul`、`probe_state.json`、`frontend/web/test-results/`。

<a id="be-iss080-t01"></a>
## BE-ISS080-T01：解析单轨化、废标真闭环与写前承诺对照表（三笔提交）

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS080-T01 |
| 状态 | in-progress |
| 输入 | origin/main @ b2aa86b；用户提供的只读全景盘点结论；ISSUE-080 AC-01～AC-12 |
| 目标 | 第一阶段收口解析与事实承诺架构：跨行业通用分流与行业识别、评分单轨仲裁、`supersede` 挂载解耦、废标红线漏写/否定真闭环、后台自动冻结 Commitment Ledger 并接入蓝图与编排链路 |
| 涉及路径 | `backend/bid-core/icg/domain/technical_clause_cleaning.py`、`industry_writing_guide.py`、`technical_clause_extract.py`、`scoring_table.py`、`technical_outline.py`、`technical_digest_outline.py`、`technical_constraint_check.py`、`commitment_ledger.py`（新增）、`technical_matrix.py`、`technical_fact_sheet.py`、`technical_response_distill.py`、`technical_blueprint.py`、`tender_orchestrator.py`、`technical_volume.py`、`tests/backend/test_iss080_*.py` 及受影响既有测试 |
| 验收 | AC-01～AC-12；新增单测与受影响存量套件 0 failed；冒烟、OpenAPI、治理门禁实跑 |
| 依赖 | 无 |
| 对应提交 | Commit 1 解析去硬适配、评分单轨仲裁与 `supersede` 挂载解耦；Commit 2 废标项全卷真闭环；Commit 3 后台全自动冻结 Commitment Ledger |

### Commit 1：解析去硬适配、评分单轨仲裁与 `supersede` 挂载解耦

1. `technical_clause_cleaning.py`：廉政与商务程序分流同时检查清洗后的 `text` 与原始 `quote`；将廉政/反商业贿赂识别升级为通用行为约束句型（如禁止性谓语与受贿、利益输送、礼品现金回扣、私人便利、宴请娱乐、亲属利害关系人、廉洁纪律等语义类组合），同时保留正当的保密协议、信息安全与知识产权归属条款。
2. `industry_writing_guide.py`：把 `_INDUSTRY_RULES` 的“先命中先采用”升级为按关键词命中数/权重计算的置信度计分，避免跨行业文本顺带提到数据库时被 `it_ops` 抢先误判；补多行业回归。
3. `technical_clause_extract.py`、`scoring_table.py`：修复 `_embedded_rows_from_entries` 拆分混排评分项丢失 `criteria`；建立评分单轨仲裁，主模型评分审计已按 `objective_or_price_item` 拒绝的同页/同主题客观人员或业绩加分项不得被确定性 `scoring_rule` / 启发式回退补回，主观团队评审项不受影响。
4. `technical_clause_extract.py`、`technical_outline.py`、`technical_digest_outline.py`：`supersede` 新版重解析时，旧文件/旧目录语境下的 `user_removed` 回归正常可自动挂载池并写审计；同一活跃文件版本内手动删节保护不变；`tree_model_failed=True` 落盘脱敏模型输出摘要与失败原因；保留 `extract_pages_read` 并新增 `extract_windows_attempted`。

### Commit 2：废标项（`L0/L1`）全卷真闭环

1. `technical_constraint_check.py` 的 `evaluate_volume` 对 `L0` 与已挂载 `L1` 技术硬约束增加实质回应覆盖检测；对应章节及全卷正文完全未响应时显式记为 `missing` / `unaddressed` 告警或阻断，不再静默 `passed`；仅限 `tech_hard`，纯商务/资质条款不误入技术卷。
2. `_violates` 在保留数值放宽比对基础上增加明确否定/退让语义检测（如不提供、无法满足、难以达到、暂不支持、需另行收费、部分响应等），并做正反语义防护，避免正常承诺中的双重否定（不得发生、不会侵犯、无偏离等）误报。
3. 补跨行业单测：漏写红线检出、数值放宽检出、语义否定检出、正常承诺与双重否定零误报、非技术红线不误拦。

### Commit 3：后台全自动冻结「写前内置承诺对照表（Commitment Ledger）」

1. 新增 `backend/bid-core/icg/domain/commitment_ledger.py`：后台在解析/矩阵判定完成、目录确认及技术卷生成前自动刷新并冻结，无需人工逐条点击确认弹窗；整合招标硬指标与废标红线、既有矩阵响应层 RAG 判定事实证据、企业档案与项目事实；不触碰冻结面，不重复发冗余 RAG 检索。
2. 产出结构化 `commitment_ledger`：写入 `workflow["technical_facts"]["commitment_ledger"]`，并向后兼容投影进 `global_fact_sheet` 与 `prompt_fact_sheet_json`；每条包含 `commitment_key`、`category`、`tender_baseline`、`frozen_value`、`stance`、`evidence_status`、`owner_chapter_id`、`source_requirement_ids`。
3. 确立单一真源与安全偏离：无偏离优先、有据才正偏离；严禁系统自动产出 `deviate`；私有事实缺失冻结为 `missing_evidence`；重新冻结优先尊重人工修改值。
4. 理顺 `technical_matrix.py`、`technical_fact_sheet.py` 与 `technical_response_distill.py` 优先级：`refresh_distilled_types` 尊重冻结立场且不自动降为 `deviate`，保持既有 `response_type` 外部投影与 UI/OpenAPI 兼容。
5. `technical_blueprint.py`、`tender_orchestrator.py`、`technical_volume.py`：蓝图卡注入 `owned_commitments` 与 `referenced_commitments`；`confirm_directory` 后与 `write_volume` 前确保账本最新冻结。

## 交付与门禁

1. 新增 `tests/backend/test_iss080_*.py`；实跑该批、`test_iss076/077/078/079` 回归与清洗、评分、目录、约束核验、矩阵响应、事实表、蓝图、技术卷相关受影响套件。
2. 实跑 `python backend/bid-core/smoke_t06.py`、`python backend/bid-core/export_openapi.py --check`、`node scripts/check-project-governance.cjs`、`node --test tests/governance/*.test.cjs`、`git diff --check`。
3. 补齐 `docs/delivery/BE-ISS080-T01.md`、`docs/code/BE-ISS080-T01.md`、`docs/testing/iss080-parse-unification-commitment-ledger-2026-12-14.md`、看板/状态/索引，最高 `in-review`。
4. 普通 `git push` 后创建 PR，不自动合并。
