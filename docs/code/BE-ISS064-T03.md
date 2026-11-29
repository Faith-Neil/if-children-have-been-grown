为什么有这个文件：说明 BE-ISS064-T03 后端质量评估与批量节重生成代码的实际运行过程。

它解决什么问题：避免复核者只看到字段和函数名，却无法判断数据从哪里来、哪些边界被保护、哪些场景尚未验证。

# BE-ISS064-T03：代码解释

- 对应任务、Issue、交付文档：[BE-ISS064-T03](../tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t03)、[ISSUE-064](../../issues/ISSUE-064.md)、[交付文档](../delivery/BE-ISS064-T03.md)。
- 日期、实际代码路径、提交 / PR：2026-11-30；`backend/bid-core/icg/domain/technical_quality.py`、`backend/bid-core/icg/domain/technical_volume.py`、`backend/bid-core/icg/domain/generation_orchestrator.py`、`backend/bid-core/icg/domain/workflow_schemas.py`、`spec/openapi/demo-v1.json`；工作区未提交，PR 待创建。

## 改了什么以及为什么

原行为有三类断点：质量 8 条只有静态 passed/detail，前端无法定位“哪一节为什么需要怎么改”；质检叶子只认 `requirement_id`，只挂 `task_id` 的叶子生成后不会被质检；节边界用任意编号标题正则，正文内成功生成的 `1.1.1` 小标题会被误当下一节边界；生成接口只能整卷或单节，不能勾选多节批量重生成。

目标行为是：

1. `evaluate_quality` 输出可消费的动态结构：每条规则带 `status/checked/suggestion/affected_sections`，命中带 `task_id/outline_number/outline_title/reason/rewrite_hint`，整体带覆盖统计。
2. 节目录边界只认确认目录真实标题行 `{number} {title}`。
3. `GenerateRequest.sections` 支持一次重生成多个指定叶子，未指定节沿用当前正文。
4. OpenAPI 明确声明质量命中、警示和批量请求字段。

## 入口和调用顺序

1. API 生成请求进入既有 `/api/v1` 生成链。`GenerateRequest.sections` 在 [workflow_schemas.py](../../backend/bid-core/icg/domain/workflow_schemas.py) 第 231～236 行声明，最多 100 个节键或标题。
2. 流式入口先走 [generation_orchestrator.py](../../backend/bid-core/icg/domain/generation_orchestrator.py) 第 551～576 行 `prepare_technical_stream`：目录必须已确认；单节仍按 `section` 校验；多节时至少匹配一个确认目录叶子，否则 404。
3. 流式第 636～750 行 `iter_technical_stream` 与非流式第 752～783 行 `_draft_technical_volume` 都把 `sections` 透传给 `write_volume`。
4. [technical_volume.py](../../backend/bid-core/icg/domain/technical_volume.py) 第 1014～1040 行 `write_volume` 先取全部叶子：有 `section` 时单节优先；否则有 `sections` 时按 `task_id`、叶 key 或标题过滤；找不到任何目标节抛 404。
5. 第 1064～1069 行先以当前章节正文初始化所有叶子的 `bodies`。这是保留未指定节正文的关键：即使本次只生成一部分，最终仍按完整目录重新装配，未命中节使用旧 body。
6. 目标节逐节检索、生成、应用补丁；第 1200～1206 行只在整卷生成时更新章级 running summary，批量节重生成不把局部重跑伪装成全卷摘要刷新。
7. 第 1231～1237 行重新装配全章，运行 `evaluate_quality`、写入“需要核对”标记并再评估一次；随后 constraint check 和 verifier 在第 1254～1280 行刷新任务状态。
8. `_apply_technical_volume` 第 785～809 行把生成结果提交到正式状态，response task 采用 live/drafted 合并，chapter revision 以实时版本单调递增。

质量评估自身入口是 [technical_quality.py](../../backend/bid-core/icg/domain/technical_quality.py) 第 74～262 行 `evaluate_quality`：

- 第 14～17 行叶子口径与生成侧一致：`task_id` 或 `requirement_id` 任一存在即是叶子。
- 第 137～156 行合并 `technical_verify.sections` 与 `response_tasks.verify_warnings`，把核验警示联动到规则 3/6/8。
- 第 131～136 行识别空泛口号和评分点缺量化指标；第 121～123 行识别商务灌水；第 126～130 行识别未结合项目场景。
- 第 230～249 行统一补 `status/checked/suggestion/affected_sections` 并按 `(task_id, outline_title, reason)` 去重，最多保留 20 条命中。
- 第 252～262 行返回 `total_count=8`、已检查数、通过数和警示数。

## 数据与状态

- 目录叶子、任务与 requirement 都来自 workflow 内存快照；正式提交由 generation orchestrator 的事务链完成。
- `outline_heading_markers` 在 [technical_volume.py](../../backend/bid-core/icg/domain/technical_volume.py) 第 658～665 行生成确认目录整行标题集合；`section_body` 第 675～683 行只在这些标记处截节，并过滤“需要核对”标记；`replace_section_body` 第 686～701 行按同一边界原位替换。
- 批量生成时 `bodies` 是全叶子正文缓存，目标节补丁只覆盖对应 key；失败节如果已有正文则不覆盖现有 body，只有原本为空才写失败占位。
- `workflow["technical_quality"]` 是重新装配后的质量结果；`response_tasks[*].verify_warnings` 是 verifier 写入的主要跨节警示状态。
- `CoverageRow/ResponseTask/TechnicalQuality` 的 schema 字段在 [workflow_schemas.py](../../backend/bid-core/icg/domain/workflow_schemas.py) 第 1013～1133 行正式声明，OpenAPI 文件同步更新。

## 关键判断与异常

- 单节 `section` 优先于批量 `sections`；`retry_failed` 只在无 `section` 时介入。
- 批量键为空字符串会被过滤；全部找不到时抛 404 `NOT_FOUND`，不静默整卷重跑。
- 目录边界传入 `markers` 后不再用通用编号正则判断边界；因此正文内的 `1.1.1 内部步骤` 不会截断上一节。没有传 `markers` 的旧调用仍回退通用标题正则，属于兼容路径。
- 质量规则在正文尚未生成时对规则 2/3/5/6/8 标 `pending`，`checked=false`；结构类规则仍可检查。pending 不算 warning。
- 命中去重不是跨规则去重，而是同一规则内同节同因去重；同一节可因不同原因在多条规则出现。

## 验证与限制

已验证：

- `tests/backend/test_iss064_workflow_qc_rag_writing.py` 全套 10 passed / 0 failed；其中第 114～143 行覆盖动态质量统计、命中字段和内部小标题，第 145～176 行覆盖批量节重生成保留其他节。
- `backend/bid-core/export_openapi.py --check`：100% consistent。
- 命令和完整结果见 [交付文档](../delivery/BE-ISS064-T03.md)。

限制：

- 聚焦测试使用内存/合成工作流与模型替身，不代表真实内网模型、RAGFlow、MySQL 3407 或 8710 服务已验收。
- `write_volume` 当前把 `workflow["technical_verify"]` 写为 verifier summary，详细 warnings 主要落在 response task；`technical_assistant.apply` 又会维护 `technical_verify.sections`。两种形态需要在 QA/PD 收口时核对契约消费是否一致。
- 批量重生成局部失败、取消与模型熔断的组合场景没有真实模型实证；不能因为单测通过就声称生产全链路完成。
