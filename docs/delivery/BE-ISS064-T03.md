为什么有这个文件：登记 BE-ISS064-T03 质量 8 条动态化与批量节重生成的实际交付和验收证据。

它解决什么问题：帮助复核者区分本卡已经实现的后端契约、已验证范围，以及仍需 QA/PD/PM 签署收口的限制。

# BE-ISS064-T03：质量 8 条动态化与批量节重生成交付

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS064-T03 |
| 代码解释 | [BE-ISS064-T03 代码解释](../code/BE-ISS064-T03.md) |
| 验收 | 已执行后端聚焦套件 `tests/backend/test_iss064_workflow_qc_rag_writing.py`：10 passed / 0 failed / 1 warning（19.62s）；已执行 `python backend/bid-core/export_openapi.py --check`：100% consistent。未执行真实模型、8710、MySQL 3407 或浏览器端到端冒烟，收口归 QA-ISS064-T08。 |
| 项目进度 | ISSUE-064 八张卡均保持 in-review，0/8 done；本记录只是交付草稿与本地证据，不代表 QA/PD/PM 签署通过。 |
<!-- task-delivery:end -->

## 关联与状态

- 日期、里程碑、Issue、任务卡：2026-11-30；写标主流程与质检收口；[ISSUE-064](../../issues/ISSUE-064.md)；[BE-ISS064-T03](../tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t03)。
- 分支、提交、PR：分支 `feat/iss-064-workflow-qc-rag-writing`；改动仍在工作区未提交，基线合并提交为 `4bf1a568dc9b32ead7ed0673225a50ab0c527204`；PR 待创建。
- 本地验收状态：后端聚焦测试与 OpenAPI 契约检查通过；整卡仍是 in-review。
- 合入 / 发布状态：未合入、未发布。

## 完成内容与变更文件

1. [technical_quality.py](../../backend/bid-core/icg/domain/technical_quality.py)：`evaluate_quality` 对 8 条规则输出 `status`、`checked`、`detail`、`suggestion`、`affected_sections`，并汇总 `total_count`、`covered_count`、`passed_count`、`warning_count`；命中项携带 `task_id`、`outline_number`、`outline_title`、`reason`、`rewrite_hint`。
2. 同文件将质检叶子口径与生成侧对齐为 `task_id or requirement_id`，修复只有 `task_id` 的叶子可生成但永远进不了质检覆盖的问题；`verify_warnings`、套话（完全满足/全力配合/保质保量等）、缺少量化指标、商务灌水和项目结合不足会联动相关规则并按 `(task_id, outline_title, reason)` 去重。
3. [technical_volume.py](../../backend/bid-core/icg/domain/technical_volume.py)：新增/使用 `outline_heading_markers`、`section_body`、`replace_section_body` 的确认目录整行标题边界，正文内部的 `1.1.1` 等编号小标题不再被当成节目录边界截断；`write_volume` 新增 `sections` 批量小节参数，按 task_id/叶 key/标题筛选目标节。
4. [generation_orchestrator.py](../../backend/bid-core/icg/domain/generation_orchestrator.py)：流式与非流式生成链路透传 `sections`；流式预检至少能匹配一个指定节，找不到时返回 404。
5. [workflow_schemas.py](../../backend/bid-core/icg/domain/workflow_schemas.py)：`GenerateRequest.sections` 正式入契约；`CoverageRow.verify_warnings`、`CoverageRow.dismissed_warnings_count`、`ResponseTask.verify_warnings`、`TechnicalQualityRule` 命中结构与 `TechnicalQuality` 汇总字段正式声明，不再依赖宽松额外字段透传。
6. [demo-v1.json](../../spec/openapi/demo-v1.json)：OpenAPI 契约已随 schema 更新并重新校验。
7. [test_iss064_workflow_qc_rag_writing.py](../../tests/backend/test_iss064_workflow_qc_rag_writing.py)：新增动态质量、内部编号小标题保留、批量节重生成等聚焦回归。

范围偏差：`backend/bid-core/icg/api/workflow.py` 相对 `4bf1a56` 没有额外未提交差异；本卡契约变化集中在 schema、领域编排和生成编排文件。前端消费属于 FE-ISS064-T06。

## 代码解释

实现入口、调用链、数据状态与限制见 [BE-ISS064-T03 代码解释](../code/BE-ISS064-T03.md)。核心路径是：前端或 API 调用生成请求 → `GenerateRequest.sections` 解析 → `GenerationOrchestrator` 预检并透传 → `write_volume` 只重生成目标叶子 → 已存在正文先按确认目录边界读入 `bodies` → 全卷重新装配后运行 `evaluate_quality`、constraint check 与 verifier。

## 验收结果

| 验收项 | 本地结果与证据 |
|---|---|
| 每条规则输出状态、检查标记、建议与受影响章节 | 已实现；`evaluate_quality` 为 8 条规则统一补 `status/checked/suggestion/affected_sections`，命中含章节定位与改写提示。 |
| 覆盖统计与警示数 | 已实现；聚焦测试断言 `total_count == covered_count == 8` 且 `warning_count >= 1`。 |
| `verify_warnings` 联动与去重 | 已实现：`response_tasks.verify_warnings` 与 `technical_verify.sections` 进入规则 3/6/8 命中；同节同因去重。真实持久化链中 `technical_verify` 主要保存 summary，主要数据源仍是 response task 上的警示，见代码解释限制。 |
| 套话与缺量化指标命中 | 已实现：口号正则与评分点量化指标正则会产生 `affected_sections` 和 `rewrite_hint`。 |
| 内部编号小标题不误截 | 已通过 `test_evaluate_quality_dynamic_counts_hits_and_inner_subheading_preserved` 与 `test_batch_sections_regeneration_preserves_other_sections_and_inner_headings` 验证。 |
| 批量重生成只替换指定节 | 已通过聚焦测试：`sections=["t1"]` 后 `t1` 旧正文消失，`t2` 正文及其 `2.1.1` 内部标题保留。并发失败节与真实模型部分失败场景未单独真机复验。 |
| OpenAPI 契约 | `PYTHONIOENCODING=utf-8 .venv/Scripts/python.exe backend/bid-core/export_openapi.py --check` 输出 `[OK] ... 100% consistent`。 |
| 后端聚焦回归 | `PYTHONIOENCODING=utf-8 .venv/Scripts/python.exe -m pytest tests/backend/test_iss064_workflow_qc_rag_writing.py -q -p no:cacheprovider`：10 passed / 0 failed / 1 warning。 |

未验证范围：未用真实内网模型、真实 RAGFlow、MySQL 3407、8710 服务或 Playwright 浏览器验证；这些由 QA-ISS064-T08 统一收口。

## 项目进度

ISSUE-064 当前八张卡（BE-ISS064-T01～T04、FE-ISS064-T05～T07、QA-ISS064-T08）均为 in-review，0/8 done。本卡的实现证据与交付草稿已补齐，但 QA 签署、PD 产品验收、主 Agent 确认和人类 PM 核准尚未完成；下一任务是 QA-ISS064-T08 独立复验，而非直接标 done。

## 文档与 Issue 同步

| 对象 | 更新或无影响的理由 |
|---|---|
| PRD | 未更新：本卡按既有主路径“分节生成→质检→导出”修复实现，不新增产品需求；动态质检是否需回写前端实施视图，待 ISSUE-064 收口统一核对。 |
| ROADMAP | 无影响：不改变里程碑顺序、范围分层或发布门禁。 |
| ARCHITECTURE | 有影响但本轮未改架构文档：质量结果结构、批量节重生成与契约字段已在代码解释中记录，待主 Agent/QA 收口时统一核对架构表述。 |
| Issue 看板/详情 | 未更新状态：[ISSUE-064](../../issues/ISSUE-064.md) 已登记本卡 in-review；本文仅补交付证据，不把状态推进为 done。 |
| TASK_BOARD / PROJECT_STATUS | 未更新：按纪律八卡仍 in-review；交付链接与进度由主 Agent 统一同步。 |
| DOCUMENT_INDEX | 未更新：本轮按指令只起草交付与代码解释文档，不修改治理索引；索引登记待主 Agent 收口。 |

## 风险与后续

- 动态质量规则仍是最短路径抽检，不等于完整评审；`RULES_INCOMPLETE` / `CHECK_BLOCKER_EXISTS` 导出门禁不由本卡替代。
- 批量重生成的真实模型局部失败、并发与取消恢复未在 8710 真机复验；QA-ISS064-T08 必须如实记录。
- `verify_warnings` 后端真相主要以 response task 字段参与质检；`technical_verify.sections` 的持久化形态与前端兜底消费仍需 QA/PD 对照契约复核。
- 本卡未合入、未发布，不能把本地测试通过写成真实服务上线。
