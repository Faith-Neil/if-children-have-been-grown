为什么有这个文件：登记熔断事件 SSE 白名单缺失导致流 500 崩溃、前端失败态感知待核验的精准修复 Issue。

它解决什么问题：把 2026-12-04 真机项目（project-1ee039e1e3a1405f98ca499603361984）目录/正文生成失败的根因分析结论纳入变更链，避免熔断设计意图被格式化层缺陷架空。

# ISSUE-071：熔断事件 SSE 白名单根治与前端失败态重试闭环

| 项目 | 内容 |
|---|---|
| Issue ID | ISSUE-071 |
| 类型 | bug |
| 优先级 | P0 |
| 状态 | in-review |
| 登记日期 | 2026-12-04 |
| 最后更新日期 | 2026-12-04 |
| revision | circuit-sse-retry-r1 |
| 关联 Task | [BE-ISS071-T01](../docs/tasks/ISS071-CIRCUIT-SSE-RETRY.md#be-iss071-t01)、[FE-ISS071-T02](../docs/tasks/ISS071-CIRCUIT-SSE-RETRY.md#fe-iss071-t02) |
| 关联 PR | 未创建 |
| 本地验收 | 未执行 |
| 合入 | 未合入 |
| 发布 | 未发布 |
| 交付说明 | [T01](../docs/delivery/BE-ISS071-T01.md)、[T02](../docs/delivery/FE-ISS071-T02.md) |
| 代码 / 流程解释 | [T01](../docs/code/BE-ISS071-T01.md)、[T02](../docs/code/FE-ISS071-T02.md) |
| 验证记录 | [iss071-circuit-sse-retry-2026-12-04](../docs/testing/iss071-circuit-sse-retry-2026-12-04.md) |

## 现象与证据

2026-12-04 真机项目 project-1ee039e1e3a1405f98ca499603361984（重庆中烟应用系统运维服务）目录生成与正文生成同时失败。根因分析（实证取自 MySQL workflow 落库与 `C:\icg-ops\logs` 服务日志，不入库）：

1. **主因——内网模型服务硬故障**：解析萃取（`skip_reason=ModelCallError`）、目录两阶段规划（skeleton 阶段 `RemoteProtocolError`，重试 2 次全败）、正文写作（连续传输失败触发熔断）三阶段同一传输层错误签名；现场探测 `http://192.168.0.246:11434` 4/4 次 `Empty reply from server`（TCP 可连但空响应断连），服务持续硬故障。模型客户端 `trust_env=False` 配置正确，排除代理劫持。
2. **放大缺陷（本 Issue 修复对象）——熔断事件未登记 SSE 白名单**：熔断器（ISSUE-063）设计意图为「事件流下发明确原因，前端提示用户检查模型服务后重试」，但 `volume.circuit_open` 不在 `technical_volume.py::_SECTION_EVENTS` 白名单，`format_section_sse` 对未登记事件 `raise ValueError` → SSE 流 500 崩溃（8710 err.log 两次流式请求均死于此）；重放积压事件同样必崩，用户永远看不到「请检查模型服务状态」的诚实提示与重试引导。
3. **待核验——前端失败态感知**：目录 `rebuild-model` 返回 HTTP 200 + `ok:false/tree_model_failed` 的诚实契约、SSE 消费端对 `volume.circuit_open` 的处理，前端是否显式展示失败与重试入口未核验。

写作进程本身未被崩溃杀死（订阅者模式，31 个任务失败状态已诚实持久化），故本 Issue 范围严格限定为事件下发链路与前端感知闭环，不动熔断器语义与模型重试策略。

## 影响与分流

- 影响范围：`backend/bid-core/icg/domain/technical_volume.py`（`_SECTION_EVENTS`）、`technical_volume_sessions.py`（积压重放）、前端 SSE 消费与目录重建入口。
- 本次处理范围：白名单全量对齐 + 前端失败态显式感知与重试闭环 + 两侧回归。
- 不纳入：内网 Ollama 服务运维恢复（用户侧处置）；熔断阈值/重试策略调优；模型服务健康检查前置门禁（如需要另立 Issue）。

## 实施任务与互链

- [BE-ISS071-T01](../docs/tasks/ISS071-CIRCUIT-SSE-RETRY.md#be-iss071-t01)：SSE 事件白名单全量对齐与熔断下发回归；
- [FE-ISS071-T02](../docs/tasks/ISS071-CIRCUIT-SSE-RETRY.md#fe-iss071-t02)：前端失败态显式感知与重试闭环核验补齐。

## 验收条目

- AC-01：`volume.circuit_open` 及全部已发射 `volume.*`/`section.*`/`session.*` 事件 100% 登记于 `_SECTION_EVENTS`；防漂移断言（发射集 ⊆ 白名单）入回归。
- AC-02：连续 3 节传输失败触发熔断场景下，`format_section_sse` 正常下发 `volume.circuit_open` 不抛 `ValueError`；积压重放不崩溃。
- AC-03：前端 SSE 消费端收到 `volume.circuit_open` 后结束加载态、展示后端明确错误提示并保留重试入口；失败回读服务端正文时不得覆盖生成前未保存的正文修改（PR #66 Devin Review）；目录 `tree_model_failed` 展示「模型生成目录失败，当前为规则兜底骨架」提示与重试按钮，不静默呈现成功。
- AC-04：定向后端测试与受影响前端 tsc/test/build 全绿；治理检查与 `git diff --check` 通过。
