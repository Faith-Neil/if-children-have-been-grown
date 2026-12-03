为什么有这个文件：记录 FE-ISS071-T02 实际完成内容、验收证据与限制。

它解决什么问题：交付可追溯；状态最高推至 in-review，由 QA/PD/PM 验收后收口。

# FE-ISS071-T02 交付：前端失败态显式感知与重试闭环核验补齐

| 项目 | 内容 |
|---|---|
| 状态 | in-review；分支 feat/iss-071-circuit-open-sse-retry，未合并未发布 |
| 关联 Issue | [ISSUE-071](../../issues/ISSUE-071.md) |
| 任务卡 | [ISS071-CIRCUIT-SSE-RETRY](../tasks/ISS071-CIRCUIT-SSE-RETRY.md) |

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | FE-ISS071-T02 |
| 代码解释 | [代码说明](../code/FE-ISS071-T02.md) |
| 验收 | `section-stream.test.mjs` 新增 3 项熔断闭环全绿；`pnpm test`/`lint`/`build` 实跑见验证记录 |
| 项目进度 | in-review。建议 PM 复核后按流程收口。 |
<!-- task-delivery:end -->

## 实际修改与核验结论

1. **目录失败态（核验结论：既有实现已完整，未重复造 UI）**：`OutlineRebuildNotice` 已接线于 EditorPage，`outlineFailureState` 严格按 `tree_model_failed`/`rule_fallback` 判失败、HTTP 200 但 `ok:false` 不冒充成功、「重新生成目录」按钮权限与后端一致；`outline-rebuild-core.test.mjs` 全覆盖。
2. **SSE 熔断失败态（补齐）**：
   - `section-stream.ts`：`volume.circuit_open` 入 `SectionEvent` 联合类型、`parseSectionEvent`（缺 message 兜底为明确模型中断提示）、reducer——收到即终结加载态（phase=failed）并以后端明确原因为失败提示，后续 section.failed/volume.done 不改写结论（熔断后剩余章节必然全部跳过，继续显示"生成中"是欺骗）；
   - `EditorPage.tsx` 失败路径：回读章节服务端真相（熔断前已写入的节不丢）+ reload workspace——「重试失败章节（N）」按钮按真实失败计数闭合重试入口；读不到章节退回生成前底稿，绝不把内存态当真源。
3. **单测**：`section-stream.test.mjs` 新增 3 项（解析含兜底/reducer 终结/端到端流 outcome）。
4. **Devin Review 修复（PR #66）**：失败回读不再覆盖生成前未保存的正文修改——`failedStreamContent` 在生成前 `dirty` 时保留底稿并提示「生成前未保存的修改已保留在编辑区」；`text-reveal.test.mjs` 新增 1 项。前端 `tsc` 通过，`node --test` 799/799。

## 验收证据与限制

见 [验证记录](../testing/iss071-circuit-sse-retry-2026-12-04.md)。页面层 React 集成行为以真机人工验收为准。
