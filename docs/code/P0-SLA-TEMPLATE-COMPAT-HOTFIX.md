为什么有这个文件：说明历史 SLA 模板兼容热修的代码路径、归一化边界与限制。

它解决什么问题：让复核者判断兼容发生在领域读写入口，而不是只在 API 表面绕过响应校验。

# P0-SLA-TEMPLATE-COMPAT-HOTFIX：代码解释

- 对应任务、Issue、交付文档：[P0-SLA-TEMPLATE-COMPAT-HOTFIX](../tasks/P0-HOTFIX.md#p0-sla-template-compat-hotfix)、[ISSUE-062](../../issues/ISSUE-062.md)、[交付说明](../delivery/P0-SLA-TEMPLATE-COMPAT-HOTFIX.md)
- 日期、实际代码路径、提交 / PR：2026-11-29；`backend/bid-core/icg/domain/sla.py`、`backend/bid-core/icg/domain/attachments.py`、`tests/backend/test_sla.py`、`tests/backend/test_export_template_attachments.py`、`tests/backend/test_iss059_backend_hotfix.py`；分支 `fix/pre-release-hotfix`，PR 未创建。

## 改了什么以及为什么

原实现把 `state.sla_templates` 中的字典直接放进 `GET /api/v1/sla/templates` 响应。历史条目缺少当前契约必填字段时，FastAPI 在 `SlaTemplateList` 响应模型校验阶段抛出 `ResponseValidationError`，接口变成 500。

本次在 SLA 领域服务增加 `normalize_sla_template_record`：

- `revision` 非整数或缺失时回退为 1；
- `version_no` 缺失或空白时优先使用 `revision` 的字符串形式；
- `edition` 缺失时回退 `standard`；
- `service_hours` 缺失时回退 `h7x24`；
- `body_text` 与 `reason` 缺失或为空值时只补空字符串，不编造业务承诺；
- `variables` 不是数组时回退为空数组。

该归一化应用于模板列表、写入口的历史值合并、项目选择、项目服务承诺读取、取值指纹和承诺函生成入口。这样同一 `demo_state_entry` 真相源的读写路径看到一致的兼容形状，而不是只修一个 GET 装饰层。

附件链路的同类问题在 `attachments.py` 处理：`normalize_attachment_record` 只在读取/组装时补安全默认值。缺失的 `filename`、`uploaded_by`、`uploaded_at` 使用空字符串，`kind` 使用 `unknown`，`size_bytes` 回退 0，页码范围至少保持从第 1 页到已声明结束页，`revision` 回退 1；缺失的敏感/带公司标识字段按更安全的 `True` 处理，但明确保存的 `False` 不覆盖。`public` 与 `for_library` 都使用同一归一化，避免附件列表先因排序键缺失失败，再在响应模型前暴露不完整形状。

## 入口和调用顺序

- 列表：`GET /api/v1/sla/templates` → `SlaService.templates` → 归一化后的 `items` → `SlaTemplateList` 响应校验。
- 附件列表：`GET /api/v1/library/{item_id}/attachments` → `AttachmentService.list` → `for_library` 归一化并排序 → `public` 投影 → `AttachmentList` 响应校验。
- 写入：PATCH/POST → `write_template` → 先归一化历史 `previous` → 合并用户显式提交字段 → 原有 `validate_template` 继续拒绝空正文模板被确认或保存为有效模板。
- 项目链路：选择模板、`public_sla`、取值与承诺函读取同一归一化形状，避免字段缺失造成键错误或契约分裂。

## 数据与状态

归一化发生在读取/组装内存对象时，不做隐式数据库迁移，也不把空正文伪造成有效承诺。用户显式 PATCH 时仍必须提供符合现有创建/确认规则的正文、变量与依据。

`test_iss059_backend_hotfix.py` 的 MySQL 热路径用例补了 `finally` 清理：无论断言成败，都移除该用例播种的 `zz-order / aa-order / sla-hot / att-hot` 合成条目。

## 验证与限制

- `tests/backend/test_sla.py`：44 passed；`test_iss059_backend_hotfix.py` 非 MySQL 用例：9 passed；附件旧记录聚焦回归：1 passed。
- 真实 8710 在 `sla-hot` 未删除时 GET SLA 列表 200；在 `att-hot` 未删除时 GET `zz-order` 附件列表 200；授权删除四条合成残留后资料库与 SLA 列表仍 200。
- MySQL 标记热路径用例实跑时清理逻辑生效，两个测试库中的四个合成条目均为空；该用例自身仍因既有 `MATRIX_RESPONSE_MISSING` 失败，详见验证登记。
- 解释只对应当前实现；未创建 PR，未合并。
