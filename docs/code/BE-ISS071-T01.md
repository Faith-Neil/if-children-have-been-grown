为什么有这个文件：向后续维护者解释 BE-ISS071-T01 的代码改动与原因。

它解决什么问题：读懂熔断事件下发链路的单点格式化闸门设计。

# BE-ISS071-T01 代码说明：SSE 事件白名单全量对齐

| 项目 | 内容 |
|---|---|
| 任务 | [BE-ISS071-T01](../tasks/ISS071-CIRCUIT-SSE-RETRY.md#be-iss071-t01) |
| 关联 Issue | [ISSUE-071](../../issues/ISSUE-071.md) |

## 改动

`backend/bid-core/icg/domain/technical_volume.py`：`_SECTION_EVENTS` 元组补登 `"volume.circuit_open"`，一行修复。

## 为什么一行缺失会造成整体失败

1. 技术卷写卷 SSE 链有两个订阅出口：`api/workflow.py` 的 `iter_technical_stream` 直推与 `technical_volume_sessions.py` 的积压重放/实时跟随，二者共用唯一格式化闸门 `format_section_sse`。
2. 闸门按设计拒绝未知事件（防把别的 JSON 冒充节流），因此事件白名单必须与实际发射集严格一致——任何新事件漏登记都会把「诚实降级」变成「流 500」。
3. ISSUE-063 引入熔断器时发射了 `volume.circuit_open`，但未同步白名单：熔断一触发，格式化层 `raise ValueError`，SSE 流崩溃，用户看不到「请检查模型服务状态后重试」；积压重放同样必崩，熔断期间任何订阅/重试 100% 复现。
4. 写作进程本身不受影响（订阅者模式，生成在后台线程），失败任务状态照常持久化——所以这纯粹是事件下发链路的登记缺口，一行补登即根治。

## 防漂移设计

`test_emitted_events_within_whitelist_drift_guard` 静态扫描两个发射源文件的 `"event": "<name>"` 字面量（限 `volume./section./sections./session./task.` 命名空间），断言子集关系；今后任何人新增发射事件而忘登记，测试即红。裸事件名属对话助手/选区改写独立链路，各自有独立格式化层，不在本守卫范围。
