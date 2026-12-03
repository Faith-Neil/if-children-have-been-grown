为什么有这个文件：说明 BE-ISS068-T01 代码结构。

# BE-ISS068-T01 代码说明

finish_reason 续写门控、末尾闭合、元说明/占位符/表格格式缺陷检测、DOCX Heading 去自动编号。

核心实现位于 `backend/bid-core/icg/domain/` 或 `frontend/web/src/`（按任务边界），测试见 `tests/backend/test_iss068_*` 与前端权威套件。状态最高 in-review。
