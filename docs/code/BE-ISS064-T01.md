为什么有这个文件：说明 BE-ISS064-T01 目录骨架调用档案、模型错误链、熔断识别与重跑目录权限修改的原因、运行过程和限制。

它解决什么问题：避免只看到若干配置值和权限判断，却不知道骨架/挂载两阶段如何调用、错误如何上浮、哪些验证仍未覆盖。

# BE-ISS064-T01：代码解释

- 对应任务、Issue、交付文档：[BE-ISS064-T01](../tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t01)、[ISSUE-064](../../issues/ISSUE-064.md)、[交付说明](../delivery/BE-ISS064-T01.md)
- 日期、实际代码路径、提交 / PR：2026-11-30；`backend/bid-core/icg/infra/openai_model.py`、`backend/bid-core/icg/domain/technical_digest_outline.py`、`backend/bid-core/icg/domain/tender_orchestrator.py`、关联消费点 `backend/bid-core/icg/domain/technical_volume.py` 与前端 `frontend/web/src/project/outline-rebuild-core.ts`、`frontend/web/src/project/OutlineRebuildNotice.tsx`；分支 `feat/iss-064-workflow-qc-rag-writing`，实现仍为未提交工作区改动，PR 未创建。

## 改了什么以及为什么

原行为有三类缺陷：

1. 目录骨架阶段没有独立调用档案，直接沿用 `TREE_CALL`；旧 `TREE_CALL` 超时为 300 秒且 token 预算面向完整树输出。30B 本地模型冷加载时，骨架阶段容易被较短超时或不适配的 token 档案误伤。
2. 非流式与流式调用重试耗尽后只抛出泛化的 `openai-compatible model call failed`，底层 timeout/transport 类型不进文案；流式包装后底层 `RetryableModelError` 只在 `__cause__` 链，旧熔断判断只看顶层异常类型，因而对服务器 `ReadError` 这类故障失聪。
3. `POST /api/v1/projects/{project_id}/technical-outline/rebuild-model` 的领域层只允许平台管理员或同公司公司管理员，项目负责人无法在目录模型编排失败后从主流程恢复。

目标行为与实现：

- [openai_model.py](../../backend/bid-core/icg/infra/openai_model.py) 第 223 行新增 `SKELETON_CALL`：`timeout_seconds=420`、`max_tokens=4096`、`json_mode=True`；第 222 行 `TREE_CALL` 当前同为 420 秒（由旧 300 秒上调）、`max_tokens=8192`。同一 diff 还把 `JSON_CALL` 从 20 秒调到 60 秒、`EXTRACT_CALL` 从 60 秒调到 120 秒，但本卡验收焦点仍是骨架/树调用。
- [technical_digest_outline.py](../../backend/bid-core/icg/domain/technical_digest_outline.py) 第 654 行 `_call_json` 新增可选 `profile` 参数，第 679 行骨架阶段传 `SKELETON_CALL`；要点挂载阶段不传 profile，继续走 `TREE_CALL`。
- [openai_model.py](../../backend/bid-core/icg/infra/openai_model.py) 第 298～312 行和第 387～407 行：可重试错误耗尽后抛出 `ModelCallError(f"...({last_error})") from last_error`，同时保留文案与 `__cause__`。真实 HTTP 路径（未注入测试 transport）在重试间使用 `min(3.0, 1.5 * (attempt + 1))` 的短 backoff；单元测试注入 transport 时不 sleep。
- 超时/传输异常不再只写 `timeout` 或 `transport`，而是写成 `timeout: <httpx异常类型>`、`transport: <httpx异常类型>`，便于区分冷加载超时、读响应中断和其他连接失败。
- [technical_volume.py](../../backend/bid-core/icg/domain/technical_volume.py) 第 565 行新增 `is_model_infra_failure`：沿 `__cause__` / `__context__` 最多 6 层查找 `RetryableModelError`，识别其中包含 `transport` 或 `timeout` 的基础设施故障；第 982 行把它用于单节失败标记，第 1098 行用于连续失败后的 `volume.circuit_open`。
- [tender_orchestrator.py](../../backend/bid-core/icg/domain/tender_orchestrator.py) 第 687～721 行把重跑目录授权改为 `project_access.lead`：平台管理员、同公司公司管理员、项目负责人可以调用；编写人、只读成员、外公司账号不能调用。
- 前端 [outline-rebuild-core.ts](../../frontend/web/src/project/outline-rebuild-core.ts) 第 52～61 行除角色判断外消费后端 `workspace.permissions` 的 `prepare_sources/manage_project`；[OutlineRebuildNotice.tsx](../../frontend/web/src/project/OutlineRebuildNotice.tsx) 第 29 行传入该权限。前端只控制入口展示，后端仍是最终授权门禁。

## 入口和调用顺序

1. **人工重跑目录入口**：`POST /api/v1/projects/{project_id}/technical-outline/rebuild-model`（[workflow.py](../../backend/bid-core/icg/api/workflow.py) 第 767～777 行，路由在基线已存在且 `include_in_schema=False`）→ `rebuild_technical_outline_model`。
2. **授权与模型门禁**：`rebuild_technical_outline_model` 先读取状态并调用 `project_access.lead`；无权限抛 403 `FORBIDDEN`。随后要求项目已有 `technical_outline`，解析 `technical_structure` 任务模型，并经 `usable_local_model` 确认真实本地模型可用；模型不可用不会用规则目录冒充重跑成功。
3. **锁外目录编排**：`_refresh_technical_outline_unlocked` 复制 requirements/files/sidecars/facts/promises 等草稿，调用 `plan_technical_outline`。
4. **两阶段模型调用**：`plan_technical_outline` → `outline_two_stage` → `_stage_skeleton` 使用 `SKELETON_CALL` 生成章节骨架；骨架成功后 `_stage_mount` 使用默认 `TREE_CALL` 分批挂载全部有效 T/S 编号；任何阶段重试耗尽仍失败时写入 `_outline_model_error`，不生成假目录。
5. **短事务写回**：编排成功后短事务更新 `response_tasks`、`plan_validation` 与 `technical_outline`；失败时保留旧可见目录，只上浮 `tree_model_failed/outline_reason/outline_model_error`。写回事务本身失败时还会尝试补写失败记录，避免停在“模型正在编排目录”的假中间态。
6. **模型调用与错误链**：`call_with_profile` 调用 provider 的 `suggest`；HTTP 请求在 `trust_env=False` 客户端中发出。可重试错误按配置重试，耗尽后 `ModelCallError` 带底层错误并保留 cause 链。流式输出一旦已经向页面发出部分内容就不再重试，避免拼接两段不同正文。
7. **生成期熔断**：分节生成调用模型失败后，`is_model_infra_failure` 沿 cause 链识别 transport/timeout；连续达到熔断上限后发出 `volume.circuit_open`，后续节标记失败而不是继续空转。
8. **前端恢复入口**：工作台返回 `permissions` → `OutlineRebuildNotice` 判断是否展示“重新生成目录”→ 点击后仍调用同一 API → 根据响应中的 `ok/tree_model_failed/outline_reason` 如实显示成功或仍失败。

## 数据与状态

- 目录编排在草稿副本上读取 `requirements/files/technical_sidecars/response_tasks/technical_facts/technical_promises`，不在长模型调用期间持有写锁。
- 成功时写回 `response_tasks`、`plan_validation`、`technical_outline.headings/text`、`outline_source=model`；失败时旧目录不覆盖，`tree_model_failed` 与错误原因写入工作流供前端重试。
- `ModelCallError.__cause__` 是内存异常链，用于当前进程内的诊断与熔断判断；用户可见错误仍走统一错误响应，不把堆栈或凭据暴露给前端。
- 模型 HTTP 客户端始终 `trust_env=False`，不读取系统代理；本卡没有放宽内网零外泄、涉密项目本地模型或租户隔离约束。
- 前端 `permissions` 来自服务端工作台事实源；按钮禁用或隐藏不是安全边界，直接调用 API 仍由 `project_access.lead` 判定。

## 关键判断与异常

- `project_access.lead` 的语义：平台超级管理员可访问存在项目；同公司公司管理员视同负责人；普通成员必须是该项目 `project_role=lead` 且具备写权限。编写人、只读成员和外公司账号不满足条件。
- 无目录时返回 409 `TECHNICAL_OUTLINE_MISSING`；模型配置异常返回 502 `MODEL_CONFIG_UNAVAILABLE`；真实本地模型不可用返回 409 `TECHNICAL_OUTLINE_MODEL_UNAVAILABLE`。
- 骨架阶段和挂载阶段最多 3 次尝试（1 次首调 + 2 次自动重试）；失败原因记录 stage、attempts、invalid_output、timeout、type、message 与最多 4 层异常 chain。
- `RetryableModelError` 不只代表 transport 错误，也可能来自可重试 HTTP 状态或空流；短 backoff 作用于真实 HTTP 路径中的这些可重试错误。单元测试使用注入 transport 时不 sleep，因此测试耗时不能代表真机等待时间。
- 已经产生部分流式输出后断流会直接失败，不重试；这是防止前后两段正文拼接的既有安全边界。
- API 路由当前 `include_in_schema=False`，本卡没有改变 OpenAPI 暴露口径；若未来要把重跑目录作为正式契约，需要单独评估契约登记。

## 验证与限制

- 2026-11-30 复跑：`PYTHONIOENCODING=utf-8 .venv/Scripts/python.exe -m pytest tests/backend/test_iss064_workflow_qc_rag_writing.py tests/backend/test_technical_rag.py -q -p no:cacheprovider`，结果 27 passed、1 个 StarletteDeprecationWarning、0 failed。
- 本卡直接相关用例：
  - [test_model_profiles_and_retry_error_cause](../../tests/backend/test_iss064_workflow_qc_rag_writing.py) 第 43 行：调用档案与 `__cause__`；
  - [test_project_lead_can_rebuild_outline_but_writer_readonly_foreign_cannot](../../tests/backend/test_iss064_workflow_qc_rag_writing.py) 第 60 行：项目负责人/编写人/只读/外公司直调 API；
  - [test_circuit_breaker_opens_on_wrapped_transport_errors](../../tests/backend/test_iss064_workflow_qc_rag_writing.py) 第 251 行：包装后的 transport 错误触发熔断，限制真实模型调用次数。
- 真机背景证据为 `.audit/覆盖视图-生成中断诊断-重庆中烟五标段-2026-11-29-project-e666473.md`（运行证据不入库）：20:24 后持续 `ReadError` 是生成中断根因；该证据不能替代本轮修复后的 8710 冷加载复验。
- 未覆盖/限制：8710 重启与真实 30B 冷加载未执行；公司管理员、平台管理员正例没有独立聚焦 API 用例；前端入口可见性未做浏览器验证；本解释只对应当前未提交工作区实现。
