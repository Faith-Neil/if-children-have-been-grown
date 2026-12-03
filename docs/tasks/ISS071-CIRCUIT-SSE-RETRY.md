为什么有这个文件：把 ISSUE-071 的两张修复卡拆成可独立验收的任务卡。

它解决什么问题：让每张卡有明确输入、精确路径、验收口径与回归断言，避免治理割裂。

# ISS071-CIRCUIT-SSE-RETRY：熔断事件 SSE 白名单与前端失败态重试闭环任务卡

| 项目 | 内容 |
|---|---|
| 关联 Issue | [ISSUE-071](../../issues/ISSUE-071.md) |
| 登记日期 | 2026-12-04 |
| 版本 | r1 |

<a id="be-iss071-t01"></a>
## BE-ISS071-T01：SSE 事件白名单全量对齐与熔断下发回归

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS071-T01 |
| 状态 | in-review |
| 输入 | 取证：`volume.circuit_open` 不在 `_SECTION_EVENTS`，`format_section_sse` raise ValueError 致流 500；8710 err.log 两次崩溃实证 |
| 目标 | 白名单与全部实际发射事件 100% 对齐；熔断事件正常下发不崩流；积压重放不崩；防漂移断言入回归 |
| 涉及路径 | `backend/bid-core/icg/domain/technical_volume.py`、`backend/bid-core/icg/domain/technical_volume_sessions.py`、`tests/backend/` |
| 验收 | AC-01、AC-02 |
| 依赖 | 无 |

实施要点：
1. `volume.circuit_open` 加入 `_SECTION_EVENTS`。
2. 全量盘点 emit/on_event 发射到 SSE/积压队列的 `volume.*`/`section.*`/`session.*`/`task.*` 事件名，与白名单对齐（只补白名单不删事件语义，发现多余白名单项保留兼容）。
3. 回归测试：熔断三连败场景事件可格式化下发且不抛错；积压含 `volume.circuit_open` 时 `frames()` 重放不崩溃；发射事件集 ⊆ `_SECTION_EVENTS` 静态防漂移断言。

<a id="fe-iss071-t02"></a>
## FE-ISS071-T02：前端失败态显式感知与重试闭环核验补齐

| 项目 | 内容 |
|---|---|
| Task ID | FE-ISS071-T02 |
| 状态 | in-review |
| 输入 | 后端契约：SSE `volume.circuit_open`（含 message）、`section.failed`（transport_error）；rebuild-model HTTP 200 + `ok:false`/`tree_model_failed`/`outline_reason` |
| 目标 | 生成中加载态正确终结、明确错误提示可见、重试入口可用；目录失败不静默呈现成功 |
| 涉及路径 | `frontend/web/src`（editor/project 域 SSE 消费与目录重建入口）、`frontend/web/tests/` |
| 验收 | AC-03、AC-04 |
| 依赖 | BE-ISS071-T01（契约事件可下发后方有前端可消费对象） |

实施要点：
1. 核验 SSE 消费端事件分发：`volume.circuit_open` 是否被识别；未识别则补齐——结束加载态、展示后端 message、保留/启用重试入口。
2. 核验目录重建入口对 `ok:false`/`tree_model_failed` 的处理；静默成功则补齐提示与「重试生成目录」按钮。
3. 已有处理则仅补单测锁定，不重复造UI；遵循 Layout First，不堆砌次级说明文字。
4. 前端单测覆盖两种失败态的加载终结/提示/重试呈现。
