为什么有这个文件：登记 BE-ISS064-T04 写作助手选中改写与正式 Apply 写回事务的实际交付和验收证据。

它解决什么问题：明确本卡实现的是“预览、锁/版本校验、事务写回、重检、审计”的服务端闭环，而不是把 409/423 或浏览器冒烟错误地写成已由 QA 收口。

# BE-ISS064-T04：写作助手改写 Apply 事务交付

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS064-T04 |
| 代码解释 | [BE-ISS064-T04 代码解释](../code/BE-ISS064-T04.md) |
| 验收 | 已执行后端聚焦套件 `tests/backend/test_iss064_workflow_qc_rag_writing.py`：10 passed / 0 failed / 1 warning（19.62s）；Apply 相关单测通过；OpenAPI check 100% consistent。浏览器闭环存在已知前端节键/标题匹配缺陷，`test.fixme` 于 `frontend/web/e2e/iss064-workflow-qc.spec.ts` 如实挂起；并发冲突也未形成端到端证据。 |
| 项目进度 | ISSUE-064 八张卡均保持 in-review，0/8 done；本记录只是交付草稿与本地证据，不代表 QA/PD/PM 签署通过。 |
<!-- task-delivery:end -->

## 关联与状态

- 日期、里程碑、Issue、任务卡：2026-11-30；写标主流程与质检收口；[ISSUE-064](../../issues/ISSUE-064.md)；[BE-ISS064-T04](../tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t04)。
- 分支、提交、PR：分支 `feat/iss-064-workflow-qc-rag-writing`；改动仍在工作区未提交，基线合并提交为 `4bf1a568dc9b32ead7ed0673225a50ab0c527204`；PR 待创建。
- 本地验收状态：后端聚焦测试和契约检查通过；锁冲突与端到端并发仍待 QA-ISS064-T08。
- 合入 / 发布状态：未合入、未发布。

## 完成内容与变更文件

1. [technical_assistant.py](../../backend/bid-core/icg/domain/technical_assistant.py)：`rewrite` 校验三种 mode；`replace_selection` 必须带选中文字，且选中文字必须仍在当前节正文内；模型改写期间正文或输入指纹变化时拒绝返回过期候选。
2. 同文件新增 `TechnicalSectionAssistant.apply`：在同一事务中校验项目/章节写入权限、编辑锁、`base_revision`、节存在、选区位置；按 `replace_section/replace_selection/insert_at_cursor` 写回正文。
3. 同事务内完成章节 revision 与项目 revision 单调递增、追加 `version_origin=assistant_edit`/`edit_mode=technical_section_apply` 的版本快照、清理过期本地草稿、重新计算质量 8 条、对本节运行 verifier 并更新 `task.verify_warnings` 与 `technical_verify`、写入 `technical_section.applied` 审计。
4. [selection_rewrite.py](../../backend/bid-core/icg/api/selection_rewrite.py)：新增正式 `/api/v1` 应用端点 `POST /projects/{project_id}/technical-sections/apply`，operationId 为 `applyTechnicalSection`；路由不接受 query/body 重复参数，遵循契约单一参数来源。
5. [workflow_schemas.py](../../backend/bid-core/icg/domain/workflow_schemas.py)：新增 `TechnicalSectionApplyRequest` 与 `TechnicalSectionApplyResponse`；请求含 `section/mode/text/base_revision/selected_text/cursor_offset/lease_token`，响应含 `before_body/after_body/content/technical_quality`，支撑预览核对与撤销。
6. [demo-v1.json](../../spec/openapi/demo-v1.json)：契约同步更新，重新生成并通过一致性检查。
7. [test_iss064_workflow_qc_rag_writing.py](../../tests/backend/test_iss064_workflow_qc_rag_writing.py)：覆盖成功应用、审计字段、质量刷新和过期 `base_revision` 409。

前端候选卡、diff 预览与 conflict hint 由 FE-ISS064-T07 交付；这里是服务端契约与事务写回。

## 代码解释

实现入口、事务顺序、锁/版本/选区判断和异常语义见 [BE-ISS064-T04 代码解释](../code/BE-ISS064-T04.md)。

## 验收结果

| 验收项 | 本地结果与证据 |
|---|---|
| 支持三种 mode | 已实现：`replace_section`、`replace_selection`、`insert_at_cursor` 都在 rewrite/apply 校验并接受；非法 mode 返回 422。 |
| 权限、编辑锁、base_revision、选区位置同一事务校验 | 已实现：事务 closure 内先项目/章节权限，再锁、再 revision、再节和选区位置；他人持锁返回 423 `EDIT_LOCKED`；过期版本返回 409 `VERSION_CONFLICT`；选中文字消失返回 409 `REVISION_CONFLICT`。 |
| 同事务完成版本快照、质量重算、verify、审计 | 已实现并通过 Apply 聚焦测试：审计包含 `version_origin=assistant_edit`、`mode=replace_section`，质量命中计数增加，`technical_verify.summary` 更新。 |
| 返回 before/after 支持撤销与预览核对 | 已实现：响应返回 `before_body/after_body/content/technical_quality`；前端撤销消费归 FE-ISS064-T07。 |
| 浏览器 Apply 闭环 | 不足：`frontend/web/e2e/iss064-workflow-qc.spec.ts` 的“写作助手候选替换当前节正文经预览写入，撤销后正文恢复”用例被 `test.fixme` 挂起；注释记录的阻断是后端 rewrite 返回 `section=小节标题`，前端却把它当节 key 查 `sectionRangeByKey`，导致预览无法打开。 |
| 并发冲突 | 不足：后端实现并单测覆盖过期 `base_revision` 409，但没有双浏览器/双用户 409/423 端到端证据；必须在 QA-ISS064-T08 或后续修复窗口补跑后再结论。 |

已执行命令：

- `PYTHONIOENCODING=utf-8 .venv/Scripts/python.exe -m pytest tests/backend/test_iss064_workflow_qc_rag_writing.py -q -p no:cacheprovider`：10 passed / 0 failed / 1 warning。
- `PYTHONIOENCODING=utf-8 .venv/Scripts/python.exe backend/bid-core/export_openapi.py --check`：`[OK] ... 100% consistent`。

未验证范围：未执行真实内网模型改写、8710 服务冒烟、MySQL 3407 生产持久化门禁或双浏览器锁冲突复测；这些归 QA-ISS064-T08。

## 项目进度

ISSUE-064 当前八张卡（BE-ISS064-T01～T04、FE-ISS064-T05～T07、QA-ISS064-T08）均为 in-review，0/8 done。本卡的服务端实现证据与交付草稿已补齐，但 QA 签署、PD 产品验收、主 Agent 确认和人类 PM 核准尚未完成；下一任务是 QA-ISS064-T08 独立复验。

## 文档与 Issue 同步

| 对象 | 更新或无影响的理由 |
|---|---|
| PRD | 未更新：本卡实现既有“编辑锁定→检查拦截→可追溯版本”主路径能力，不新增产品需求；写作助手交互是否需回写实施视图待 ISSUE-064 收口统一核对。 |
| ROADMAP | 无影响：不改变里程碑顺序或发布计划。 |
| ARCHITECTURE | 有影响但本轮未改架构文档：新增正式 Apply 契约与事务写回链已在代码解释中记录，架构同步待主 Agent/QA 收口统一处理。 |
| Issue 看板/详情 | 未更新状态：[ISSUE-064](../../issues/ISSUE-064.md) 已登记本卡 in-review；本文仅补交付证据。 |
| TASK_BOARD / PROJECT_STATUS | 未更新：按纪律八卡仍 in-review；交付链接与进度由主 Agent 统一同步。 |
| DOCUMENT_INDEX | 未更新：本轮按指令只起草交付与代码解释文档，不修改治理索引；索引登记待主 Agent 收口。 |

## 风险与后续

- `test.fixme` 的浏览器 Apply 预览/撤销场景是当前明确缺口，暴露前端节键/标题匹配缺陷；它不是后端单测能覆盖的问题。
- 并发旧版本与其他成员持锁没有双客户端端到端证据，不能以单测 409 或 423 代码分支替代。
- 锁续租/锁令牌错误路径依赖 `_lease` 既有异常语义，尚未用 8710 双用户场景复核。
- Apply 使用内存仓储单元测试验证事务顺序；生产 MySQL 落盘一致性仍待 `ICG_REQUIRE_MYSQL=1` 冒烟。
- 本卡未合入、未发布，不能写成真实服务上线。
