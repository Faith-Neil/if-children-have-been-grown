为什么有这个文件：向后续维护者解释 FE-ISS071-T02 的代码改动与原因。

它解决什么问题：读懂熔断失败态为什么必须在事件层立即终结而不是等流尾。

# FE-ISS071-T02 代码说明：熔断失败态显式感知与重试闭环

| 项目 | 内容 |
|---|---|
| 任务 | [FE-ISS071-T02](../tasks/ISS071-CIRCUIT-SSE-RETRY.md#fe-iss071-t02) |
| 关联 Issue | [ISSUE-071](../../issues/ISSUE-071.md) |

## 改动

1. `frontend/web/src/editor/section-stream.ts`：`volume.circuit_open` 全链路补齐——联合类型、解析（缺 message 有兜底）、reducer 终结态。
2. `frontend/web/src/editor/EditorPage.tsx`：流式失败路径回读章节 + reload workspace；生成前有未保存修改时保留在编辑区（Devin Review 修复）。
3. `frontend/web/src/editor/text-reveal.ts`：`failedStreamContent` 决定失败回读后编辑区内容（本地未保存修改优先，读不到服务端退回底稿）。

## 设计要点

1. **为什么 circuit_open 在 reducer 里直接终结 phase**：熔断开路后剩余章节全部走 circuit_skip（不再发模型调用），不存在"再等就会好"；继续显示"生成中"是欺骗。终结后后续事件不改写结论——终态以第一个确定性结论为准。TypeScript 联合类型 + reducer default 分支 never 穷尽检查保证未来新增事件必须显式处理。
2. **为什么失败路径要 reload**：「重试失败章节」按钮计数来自 workspace.response_tasks 的 generation_status——熔断跳过时每节已按 failed 落库，但只有 reload 后前端才看得到；不重读等于重试入口隐形。章节内容同理：熔断前已写入的节在服务端，回读才不丢。
3. **目录侧未改动的原因**：核验发现 `OutlineRebuildNotice` 已完整实现 AC-03 全部要求（含 HTTP 200 但失败的诚实判定），遵循"已有处理则仅补单测锁定，不重复造 UI"的任务卡约束。
4. **为什么失败回读不能直接覆盖编辑区**：开始生成不要求先保存，生成请求也不携带底稿；未保存修改只存在页面状态中。回读后若直接替换为服务端正文，这些修改无法找回。故生成前 `dirty` 时保留底稿并提示，章节元数据与 workspace 仍按服务端刷新，重试计数不受影响；之后自动保存把保留的修改存为草稿。
