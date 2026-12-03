为什么有这个文件：记录 BE-ISS071-T01 实际完成内容、验收证据与限制。

它解决什么问题：交付可追溯；状态最高推至 in-review，由 QA/PD/PM 验收后收口。

# BE-ISS071-T01 交付：SSE 事件白名单全量对齐与熔断下发回归

| 项目 | 内容 |
|---|---|
| 状态 | in-review；分支 feat/iss-071-circuit-open-sse-retry，未合并未发布 |
| 关联 Issue | [ISSUE-071](../../issues/ISSUE-071.md) |
| 任务卡 | [ISS071-CIRCUIT-SSE-RETRY](../tasks/ISS071-CIRCUIT-SSE-RETRY.md) |

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS071-T01 |
| 代码解释 | [代码说明](../code/BE-ISS071-T01.md) |
| 验收 | `test_iss071_circuit_sse.py` 4/4；红绿实证（stash 修复后熔断格式化测试即红）；写卷流受影响套件定向 0 failed |
| 项目进度 | in-review。建议 PM 复核后按流程收口。 |
<!-- task-delivery:end -->

## 实际修改

1. `technical_volume.py::_SECTION_EVENTS` 补登 `volume.circuit_open`（唯一缺失项）。
2. 全量盘点实证：仓库级扫描 `technical_volume.py`/`technical_volume_sessions.py`/`api/workflow.py` 全部 `"event":` 字面量，本链路 namespaced 事件共 13 种（session.started/live、sections.fanout、section.started/delta/done/failed/cancelled、volume.done/cancelled/failed/circuit_open、task.patched）；裸事件名（error/started/delta/fallback/dropped/done/cancelled/queued）属 `assistant_qa.py`/`selection_rewrite.py` 独立 SSE 链，不经 `format_section_sse`，不在本白名单范围。
3. 新增 `tests/backend/test_iss071_circuit_sse.py` 4 项回归：
   - `test_circuit_open_formats_through_full_write`：DeadModel 三连败真实驱动 `write_volume`，全部事件过 `format_section_sse` 不抛 ValueError，熔断帧携带「检查模型服务后重新生成失败章节」明确原因；
   - `test_backlog_replay_with_circuit_open_does_not_crash`：积压含熔断事件时 `frames()` 重放完整下发不崩溃；
   - `test_emitted_events_within_whitelist_drift_guard`：静态扫描源码发射字面量 ⊆ `_SECTION_EVENTS` + 核心事件完整性，新增事件漏登记即红；
   - `test_every_whitelisted_event_formats`：白名单每项均可格式化。

## 验收证据

- 红绿实证：stash 掉 `technical_volume.py` 修复后 `test_circuit_open_formats_through_full_write` 立即失败（ValueError 重现），恢复后 4/4 绿——回归有效性不是假绿。
- 定向门禁：见 [验证记录](../testing/iss071-circuit-sse-retry-2026-12-04.md)。

## 限制与开放项

- 熔断阈值/重试策略、模型服务健康前置门禁不在本卡范围；内网 Ollama 恢复为运维侧处置。
