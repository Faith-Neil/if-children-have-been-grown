为什么有这个文件：记录 ISSUE-071 的验证方式、实跑结果与局限。

它解决什么问题：验收可追溯，局限如实登记。

# ISSUE-071 验证记录（2026-12-04，in-review）

## 后端（BE-ISS071-T01）

- `tests/backend/test_iss071_circuit_sse.py`：**4/4 绿**（熔断全链格式化、积压重放、防漂移、白名单可格式化）。
- 红绿实证：stash 修复 → 熔断格式化测试即失败（ValueError 重现）→ 恢复后全绿。
- 受影响定向套件：`test_iss064_workflow_qc_rag_writing`（含既有熔断回归）、`test_section_stream`、`test_generation_session`、`test_iss068_*` 四文件——实跑结果见下方门禁汇总。

## 前端（FE-ISS071-T02）

- SSE 消费端补齐：`volume.circuit_open` 入 `SectionEvent` 联合/`parseSectionEvent`/reducer——收到即终结加载态（phase=failed）并以后端明确原因为失败提示，后续事件不改写结论；`EditorPage` 失败路径回读章节服务端真相并 reload workspace，「重试失败章节」按钮按真实失败计数闭合。
- 目录失败态核验结论：**既有实现已完整**——`OutlineRebuildNotice`（接线于 EditorPage:1253）+ `outlineFailureState`/`runOutlineRebuild` 纯逻辑 + `outline-rebuild-core.test.mjs` 全覆盖（rule_fallback/tree_model_failed 判定、HTTP 200 但失败不冒充成功、重跑顺序与权限），本卡不重复造 UI，仅补 SSE 侧缺口。
- `frontend/web/tests/unit/section-stream.test.mjs` 新增 3 项：解析（含缺 message 兜底）、reducer 终结加载态且后续事件不改写、端到端流 outcome 为 failed 且提示含明确原因。
- 门禁：`pnpm --dir frontend/web test`/`lint`（tsc）/`build` 实跑结果见下方汇总。

## 局限

- 真机熔断场景复现依赖内网模型故障窗口，本卡以 DeadModel 合成传输错误（与真实 `RemoteProtocolError` 同型包装链）驱动，未在真机上复演熔断；恢复后真机重试属用户侧验收。
- EditorPage 失败路径的回读/重试按钮联动为 React 集成层行为，单测覆盖核心流逻辑（reducer/解析/终结），页面层以人工真机验收为准。
