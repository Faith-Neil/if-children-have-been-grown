为什么有这个文件：说明 BE-ISS068-T05 代码结构。

# BE-ISS068-T05 代码说明

三路冷却、门控、去事实化、碎片过滤、rule query、injected_counts 审计与用量账本。

核心实现位于 `backend/bid-core/icg/domain/` 或 `frontend/web/src/`（按任务边界），测试见 `tests/backend/test_iss068_*` 与前端权威套件。状态最高 in-review。
