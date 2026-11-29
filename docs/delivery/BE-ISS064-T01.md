为什么有这个文件：记录 BE-ISS064-T01 目录骨架冷加载韧性、模型错误链与重跑目录权限放开的实际改动、验收证据和未验证限制。

它解决什么问题：防止把聚焦单测通过或诊断推断写成 8710 真机冷加载已验收，也防止权限放开绕过后端授权复核。

# BE-ISS064-T01：目录骨架冷加载韧性与重跑目录权限放开交付

| 项 | 内容 |
|---|---|
| 状态 | in-review；QA 签署、PD 产品验收、主 Agent 确认与人类 PM 核准前不标 done |
| Issue | [ISSUE-064](../../issues/ISSUE-064.md) |
| 任务卡 | [BE-ISS064-T01](../tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t01) |
| 代码说明 | [BE-ISS064-T01 代码解释](../code/BE-ISS064-T01.md) |

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS064-T01 |
| 代码解释 | [BE-ISS064-T01 代码解释](../code/BE-ISS064-T01.md) |
| 验收 | 2026-11-30 复跑 `PYTHONIOENCODING=utf-8 .venv/Scripts/python.exe -m pytest tests/backend/test_iss064_workflow_qc_rag_writing.py tests/backend/test_technical_rag.py -q -p no:cacheprovider`：27 passed、1 个 StarletteDeprecationWarning、0 failed；其中本卡直接聚焦 3 项（模型档案/错误链、重跑目录权限、熔断 cause 链识别）。8710 或真实内网 30B 冷加载端到端验证尚未执行，留给 QA-ISS064-T08 收口。 |
| 项目进度 | ISSUE-064 八张卡均为 in-review；本交付只是复核材料，不代表 QA/PD/PM 已签署。下一步是 QA-ISS064-T08 独立复跑、8710 真机验证与 PD 产品对照。 |
<!-- task-delivery:end -->

## 关联与状态

- 日期、里程碑、Issue、任务卡：2026-11-30；无里程碑变更；[ISSUE-064](../../issues/ISSUE-064.md)；[BE-ISS064-T01 任务卡](../tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t01)。
- 分支、提交、PR：分支 `feat/iss-064-workflow-qc-rag-writing`；被说明的实现是相对于 PR #59 合入基线 `4bf1a568dc9b32ead7ed0673225a50ab0c527204` 的未提交工作区改动；本轮未创建提交、未创建 PR。
- 本地验收状态：聚焦后端测试 27 passed；真实 30B 冷加载、8710 重启后与浏览器端联调未验证。
- 合入 / 发布状态：未合入、未发布。

## 完成内容与变更文件

1. **目录骨架独立调用档案已落地**。[openai_model.py](../../backend/bid-core/icg/infra/openai_model.py) 第 223 行定义 `SKELETON_CALL`：`timeout_seconds=420`、`max_tokens=4096`、`json_mode=True`；同文件第 222 行 `TREE_CALL` 当前同为 `timeout_seconds=420`（由旧 300 秒上调），没有回流到较短超时。[technical_digest_outline.py](../../backend/bid-core/icg/domain/technical_digest_outline.py) 第 654 行让 `_call_json` 接收调用档案，第 679 行骨架阶段显式传入 `SKELETON_CALL`；要点挂载阶段未传档案时仍走 `TREE_CALL`。
2. **重试与错误原因链上浮**。[openai_model.py](../../backend/bid-core/icg/infra/openai_model.py) 第 298～312 行（非流式）与第 387～407 行（流式）在可重试错误耗尽后抛出带底层错误文案的 `ModelCallError`，并用 `from last_error` 保留 `__cause__`；真实 HTTP 路径在未注入测试 transport 时使用最长 3 秒的短 backoff。超时/传输异常现在带具体 httpx 异常类型进入 `RetryableModelError` 文案。
3. **熔断识别与流式包装失聪修复联动**。[technical_volume.py](../../backend/bid-core/icg/domain/technical_volume.py) 第 565 行 `is_model_infra_failure` 沿 `__cause__` / `__context__` 链识别 transport 与 timeout，第 982 行用于单节失败判定，第 1098 行发出 `volume.circuit_open`；这是为了修复 ISSUE-063 既有熔断器在流式路径把 `RetryableModelError` 包装成普通 `ModelCallError` 后只看顶层类型而失聪的问题。该文件还包含其他 ISSUE-064 卡片改动，本卡只认领错误链/熔断联动部分。
4. **重跑目录权限放开但仍由后端强制授权**。[tender_orchestrator.py](../../backend/bid-core/icg/domain/tender_orchestrator.py) 第 687～721 行的 `rebuild_technical_outline_model` 改用 [project_access.py](../../backend/bid-core/icg/domain/project_access.py) 第 168 行 `lead`：平台管理员、同公司公司管理员、项目负责人可用；编写人、只读成员与外公司账号仍拒绝。[workflow.py](../../backend/bid-core/icg/api/workflow.py) 第 767～777 行的 `POST /api/v1/projects/{project_id}/technical-outline/rebuild-model` 路由在本次 diff 中未变化，仍调用同一领域方法。
5. **前端提示消费真实权限结果**。[OutlineRebuildNotice.tsx](../../frontend/web/src/project/OutlineRebuildNotice.tsx) 第 29 行把 `workspace.permissions` 传入权限判断；[outline-rebuild-core.ts](../../frontend/web/src/project/outline-rebuild-core.ts) 第 52～61 行在平台管理员/同公司公司管理员之外，消费后端下发的 `prepare_sources` 或 `manage_project` 权限。按钮仍只是入口展示判断，最终权限由后端 API 再判定。
6. **真机诊断背景**。`.audit/覆盖视图-生成中断诊断-重庆中烟五标段-2026-11-29-project-e666473.md`（不入库运行证据，故不作为 Markdown 链接）记载：2026-11-29 20:24:48 起模型服务器持续 `ReadError`，生成阶段 38 次 SECTION 请求零成功，根因是模型服务器故障而不是单纯冷加载超时；同证据说明失败写回链路已生效。该诊断是本轮错误链与熔断修复的输入，不等于冷加载复验完成。

范围偏差：`backend/bid-core/icg/api/workflow.py` 没有本分支 diff，因为端点已在基线注册；本卡实际权限变化在领域层。8710 或真实内网模型冷加载复核未执行，不能写成已验证。

## 代码解释

详见 [BE-ISS064-T01 代码解释](../code/BE-ISS064-T01.md)：包含调用入口、两阶段目录编排、权限矩阵、错误链、重试 backoff、熔断识别与数据写回边界。

## 验收结果

| 验收条目 | 执行方式 | 结果与证据 |
|---|---|---|
| `SKELETON_CALL.timeout_seconds == 420`，骨架阶段实际使用该档案；`TREE_CALL` 不回流到较短超时 | 代码核对 + `test_model_profiles_and_retry_error_cause`（[test_iss064_workflow_qc_rag_writing.py](../../tests/backend/test_iss064_workflow_qc_rag_writing.py) 第 43 行） | 本地通过：`SKELETON_CALL.timeout_seconds == 420` 且 `max_tokens == 4096`；`TREE_CALL.timeout_seconds == 420`；骨架调用点显式传 `profile=SKELETON_CALL` |
| 注入底层 `RetryableModelError("timeout")` 时，`ModelCallError` 文案包含底层原因，`__cause__` 保留原异常 | 同一测试第 49～57 行注入 `RetryableModelError("timeout")` | 本地通过：断言 `"timeout" in str(raised.value)`，且 `isinstance(raised.value.__cause__, RetryableModelError)` |
| 项目负责人调用重跑目录不被 403；公司管理员、平台管理员按项目归属可用；编写人/只读 403，外公司账号 403 或 404 | `test_project_lead_can_rebuild_outline_but_writer_readonly_foreign_cannot`（同文件第 60 行）+ `project_access.lead` 代码核对 | 部分验证：项目负责人非 403、编写人/只读 403、外公司 403/404 均有测试；公司管理员与平台管理员能力由 `project_access.lead` 的平台超管/同公司公司管理员分支实现，但本次聚焦测试没有单独覆盖这两个角色的正例，需 QA 补核 |
| 无权限用户看不到或不能使用重跑入口；即使绕过前端直接调用 API 也被后端拒绝 | 后端 API 测试 + 前端权限消费代码核对 | 部分验证：直接 POST 的编写人/只读/外公司拒绝已测；前端仅按 `workspace.permissions` 与角色预判展示入口，最终仍由后端拒绝。本轮未运行前端权威单测或浏览器场景，入口可见性需 FE/QA 复核 |
| 8710 或真实内网模型冷加载验证如实记录成功、失败与耗时；未执行时交付必须写明限制 | 未执行 | 未验证/限制：8710 重启与真实 30B 冷加载端到端验证尚未执行，不能声称冷加载问题已在真机消除；QA-ISS064-T08 收口 |
| 专属交付与代码说明存在，验证命令、结果和局限完整 | 本文与 [代码解释](../code/BE-ISS064-T01.md) | 已补齐；验证命令、27 passed 结果、警告与未验证范围均如实记录 |

补充验证：`test_circuit_breaker_opens_on_wrapped_transport_errors`（同测试文件第 251 行）通过，证明包装后的 transport 错误能沿 cause 链触发熔断；熔断上限设为 2 时只真实调用模型 2 次，后续节直接失败而不空转。

## 项目进度

ISSUE-064 的八张卡（BE-ISS064-T01～QA-ISS064-T08）当前均为 in-review。本文补齐 BE-ISS064-T01 的交付与代码说明草稿，但不改变状态，不代表 QA 签署、PD 产品验收或人类 PM 核准。下一任务是由 QA-ISS064-T08 独立复跑测试、执行 8710/真实模型验证，并由 PD 对照 PRD 与产品红线验收。

## 文档与 Issue 同步

| 对象 | 更新或无影响的理由 |
|---|---|
| PRD | 无影响：本卡不新增业务角色、主流程环节或产品范围，只恢复目录生成韧性并校正既有项目负责人/管理员恢复入口的授权执行 |
| ROADMAP | 无影响：不改变里程碑顺序或发布门禁，属于当前写标主路径缺陷收口 |
| ARCHITECTURE | 无结构影响：未新增服务、上下文分包或 API 路由；仅调整既有模型调用档案、错误链与既有端点的授权判定。是否在架构文档补充调用档案口径，留待 ISSUE-064 收口时统一复核 |
| Issue 看板/详情 | 部分已同步：[issues/index.md](../../issues/index.md) 已登记 ISSUE-064 为 in-review；[ISSUE-064](../../issues/ISSUE-064.md) 中交付说明仍写待补，需在后续治理同步时回填本文与代码说明链接 |
| TASK_BOARD / PROJECT_STATUS | 状态已同步：[TASK_BOARD](../TASK_BOARD.md) 与 [PROJECT_STATUS](../PROJECT_STATUS.md) 已登记八卡 in-review；TASK_BOARD 中本卡交付列仍写“待补”，需在后续治理同步时替换为本文链接 |
| DOCUMENT_INDEX | 将同步：本文与代码说明是新文件，尚需登记 DOCUMENT_INDEX；本次按任务要求未修改治理索引 |

## 风险与后续

- 8710 或真实内网 30B 冷加载未验证；`SKELETON_CALL=420s` 只是避免普通短超时误杀的配置与单测证据，不能证明真实服务器冷加载一定成功。
- 真机诊断证明 2026-11-29 的中断根因是模型服务器持续 `ReadError` 崩溃；本卡改善错误链、重试与熔断识别，但不能修复模型服务器内存/进程崩溃本身。
- 公司管理员与平台管理员的正例权限由共享 `project_access.lead` 逻辑实现，但本次聚焦测试未分别调用两类账号验证；QA 应补齐授权矩阵。
- 前端按钮可见性未做浏览器复验；即便前端误判展示，后端仍会拒绝无权限调用，但产品体验仍需 FE/QA 核验。
- 重试 backoff 只在未注入测试 transport 的真实 HTTP 路径执行；单元测试注入 transport 时不等待，不能用单测耗时推断真机重试总耗时。
