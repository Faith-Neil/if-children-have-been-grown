为什么有这个文件：说明 FE-ISS064-T06 覆盖视图质量核对台的纯逻辑、组件交互和流式调用顺序。

它解决什么问题：帮助复核者判断前端是否忠实消费后端质量契约，而不是在 UI 层重造一套不一致的通过/警示口径。

# FE-ISS064-T06：代码解释

- 对应任务、Issue、交付文档：[FE-ISS064-T06](../tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#fe-iss064-t06)、[ISSUE-064](../../issues/ISSUE-064.md)、[交付文档](../delivery/FE-ISS064-T06.md)。
- 日期、实际代码路径、提交 / PR：2026-11-30；`frontend/web/src/project/coverage-quality-core.ts`、`frontend/web/src/project/CoverageQualityPanel.tsx`、`frontend/web/src/project/CoverageView.tsx`、`frontend/web/tests/unit/coverage-quality.test.mjs`；工作区未提交，PR 待创建。

## 改了什么以及为什么

原覆盖视图只有矩阵行层面的失败/确认/警示，不能消费后端新增的质量 8 条动态命中；用户不知道哪一节因为什么原因需要怎样修改，也不能把多个质量命中节一次性送回重生成。

目标行为是：覆盖视图出现质量核对台，折叠时先看总体状态，展开后按规则看命中章节、原因和改写提示；每个命中可以跳编辑台调整或重生成，勾选的多个命中可以批量重生成；请求契约为单节 `section`、多节 `sections`。

## 入口和调用顺序

1. [CoverageView.tsx](../../frontend/web/src/project/CoverageView.tsx) 第 321～327 行把 `workspace.technical_quality`、运行态和回调传入 `CoverageQualityPanel`。
2. [coverage-quality-core.ts](../../frontend/web/src/project/coverage-quality-core.ts) 是纯逻辑入口：
   - `qualityCounts` 汇总总规则数、已覆盖数、通过数、警示数和 pending 数；pending 只表示正文未生成或暂不适用，不算失败。
   - `qualityOverview` 生成折叠行可读摘要。
   - `qualityHitsForSection` 用 hit 的 `task_id` 精确查找，避免同标题节混淆。
   - `rowsWithDerivedWarnings` 把 coverage rows 与 `response_tasks`/`technical_verify.sections` 的 verify warnings 归并。
   - `sectionStreamRequestBody` 生成后端请求体；单个目标仍走旧 `section` 字段，多目标走新 `sections` 字段并去重。
   - `reduceBatchProgress` 只响应批量事件，普通流事件不会误导进度。
3. [CoverageQualityPanel.tsx](../../frontend/web/src/project/CoverageQualityPanel.tsx) 渲染规则列表。每条命中提供“去编辑台调整”和“重新生成本节”；勾选多个命中后底部按钮显示“批量重新生成所选章节（N）”。
4. 点击调整后回到 `CoverageView.tsx` 第 176～188 行 `adjustQualityHit`：取 `hit.task_id || hit.outline_title` 作为 section，调用 `qualityInstruction` 生成带规则、原因和改写提示的 instruction，再通过 `storePrefill` 写入会话存储并 `navigate('editor')`。
5. 点击单节或批量重生成进入第 153～169 行 `regenerateSections`：先清洗去重 keys，设置 `runningKeys` 与初始 batch progress，然后调用技术卷流式端点 `technicalVolumeStreamPath`；头部带 `If-Match: workspace.revision` 和新的 `Idempotency-Key`。
6. 流事件进入 `reduceBatchProgress` 更新计数；流结束后 `reload()` 取得正式章节、任务与质量状态；finally 清空 running/progress，面板随之清空选择。
7. 覆盖行列表第 210～219 行先用 `rowsWithDerivedWarnings` 补齐警示，再叠加进行中的 `task.patched` 流补丁，保证生成中状态与核验警示同时可见。

## 数据与状态

- 质量数据真相源是后端 `workspace.technical_quality`；前端不重新判断规则是否通过，只统一展示和计数。
- 覆盖行警示真相优先 row 自身；兼容合并是为了应对后端 transition 形态，不改变真相源优先级。
- `runningKeys` 是本次发起重生成的节 key 列表，用于禁用/标记运行中；它不是后端锁。
- `batchProgress` 只在本组件生命周期内存在；浏览器刷新后以 workspace/jobs 的真实生成会话为准。
- 选择去重使用 hit 的 `task_id || outline_title`；没有可用节标识的命中不能调整或重生成。

## 关键判断与异常

- 无 quality 或 rules 为空时，面板仍按 8 条总数口径显示待覆盖，避免把“没有数据”伪装成全部通过。
- `checked=false`/`status=pending` 不参与 warning 计数。
- 批量流中 `section.failed` 增加失败计数，`section.cancelled` 增加完成/取消计数；失败不阻止其余事件计数，但最终错误与正式状态由 reload 后 workspace 决定。
- 请求失败进入统一 `report(error)`；不会伪造成功提示。
- 只有在生成结束或失败后才清空 running；这能防止用户并发发起多个批量请求。

## 验证与限制

已验证：

- `coverage-quality.test.mjs` 四个用例覆盖计数、命中绑定、警示兼容和请求体/进度 reducer。
- `iss064-workflow.test.mjs` 静态断言质量台接线、prefill、批量按钮与重生成调用存在。
- 前端权威套件 746 passed / 0 failed；类型检查 exit 0；生产构建成功。

限制：

- 单元测试没有真实 SSE 连接，也没有真实 8710 后端；流式服务端事件兼容性需要 QA 端到端复验。
- 面板视觉与交互自然度需 PD 在浏览器实际验收。
- 当前 reducer 只按事件计数，不保留逐节错误消息；若产品需要逐节失败原因，后续要扩展事件消费。
