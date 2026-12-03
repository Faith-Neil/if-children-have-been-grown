# ISSUE-068 验证记录（2026-12-03）

| 门禁 | 结果 |
|---|---|
| ISSUE-068 专项 + 受影响存量 | 167 passed, 0 failed |
| 后端全量 pytest | 82 failed / 1,667 passed / 58 skipped；与 main 基线逐项对照 0 个新增失败 |
| OpenAPI `--check` | 0，契约 100% 一致 |
| 前端 `tsc` / build / test | 0 / 0 / 0（795 passed） |
| 治理检查与 `git diff --check` | 0 / 无输出 |
| `test_iss068_volume_blueprint_prompt.py` | 6 passed |
| `test_section_stream.py` | 9 passed |

覆盖 T01 边界三项、T02 `<br>` 与告警、T03 事实预填、T04 蓝图/记忆/预算/质检/白名单、T05 RAG 消费；history 已调整为“公司过往同类服务响应参考”，materials 未用额度可动态让渡且 prompt 保留 500 字机制参考底线。限制：本文件随门禁复跑更新，状态不代表 PM done。
