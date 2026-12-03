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

覆盖 T01 边界三项、T02 `<br>` 与告警、T03 事实预填、T04 蓝图/记忆/预算/质检/白名单、T05 RAG 消费；history 已调整为“公司过往同类服务响应参考”，materials 未用额度可动态让渡且 prompt 保留 500 字机制参考底线。限制：本文件随门禁复跑更新；以下为合前验证证据，合后收口状态见文末。

## PR #64 合前 review 修复复跑（2026-12-03）

| 门禁 | 结果 |
|---|---|
| ISSUE-068 专项 | 33 passed, 0 failed |
| ISSUE-068 + 受影响存量合并套件 | 149 passed, 0 failed |
| OpenAPI `--check` | 通过，契约 100% 一致 |
| 前端 `tsc` / test / build | 通过 / 795 passed, 0 failed / 通过 |
| 治理检查 | 通过，981 Markdown / 549 tasks / 68 issues |
| `git diff --check` | 无输出 |

新增回归覆盖：表格负值/小数、上下文化“形成互补”、生产路径本节废标约束优先级、完整评分细则、跨节移交溢出/去重、9～11 字挂载条款、SLA 占位回落、DMZ 边界、history 别名保底顺序、最小预算不超限。本地服务已重启，`/health` 返回 `healthy: true`、`persistent: true`、`repository: mysql`。

最终后端全量：`82 failed, 1679 passed, 58 skipped`。与 `main` 基线 `83 failed, 1645 passed, 58 skipped` 逐项按 nodeid 对照，`new_on_branch=0`；分支少 1 个基线失败 `tests/backend/test_technical_coverage_view.py::test_rag_summary_status_follows_hits_and_errors`。82 个失败均为 main 存量失败，不构成本次 review 修复新增回归。

## PR #64 二次 review 修复复跑（2026-12-03）

| 门禁 | 结果 |
|---|---|
| ISSUE-068 专项 | 35 passed, 0 failed |
| ISSUE-068 + 受影响存量合并套件 | 163 passed, 0 failed |
| 新增评分/必答与 Oracle 定向 | 24 passed, 0 failed（包含于上项） |
| 服务重启与 `/health` | `Restart-Icg8710.ps1` exit 0；`healthy: true`、`persistent: true`、`repository: mysql` |

新增回归覆盖：默认 6500 预算下 3 条长评分细则不挤掉当前节与跨节承接必答点；1800 字紧缩预算下必答块只整条取舍且核心必答不裁空；`Oracle19c` / `Oracle 19c` / `Oracle12c` / `Oracle11G` 正向识别，`DMZ` / `OracleLinux` 反向不误报。最终后端全量：`82 failed, 1682 passed, 58 skipped`；与 `main` 基线 `83 failed` 按 nodeid 对照 `new_on_branch=0`，分支仍只少 1 个基线失败 `tests/backend/test_technical_coverage_view.py::test_rag_summary_status_follows_hits_and_errors`。

## PR #64 三轮 review 封板修复复跑（2026-12-03）

| 门禁 | 结果 |
|---|---|
| ISSUE-068 专项 | 35+ passed, 0 failed（新增后随合并套件复跑） |
| ISSUE-068 + 受影响存量合并套件 | 167 passed, 0 failed |
| 服务重启与 `/health` | `Restart-Icg8710.ps1` exit 0；`healthy: true`、`persistent: true`、`repository: mysql` |

新增回归覆盖：产品化字母版本后缀边界、历史参考 span 精准净化大小写/空白变体、紧缩预算必答点+评分细则可行组合、必答块压缩后完整事实行恢复。最终后端全量：`82 failed, 1686 passed, 58 skipped`；与 `main` 基线 83 failed 按 nodeid 对照 `new_on_branch=0`。

## PR #64 封板补丁复跑（2026-12-03）

新增回归覆盖：历史参考净化不跨行吞掉下一行编号；`Oracle  19c`、`Oracle19c`、`DM8` 识别保持；4 条长评分细则触发 1800 字紧缩预算时完整事实行恢复且审计同步。按要求本轮仅跑本 Issue 专项与直接受影响套件，不触发后端全量 pytest。合并套件最终结果：168 passed, 0 failed。

## 合后收口记录（2026-12-03）

PR #64 已合入 main（merge commit `ed7dcd3`）。按用户/PM 本轮明确指示，ISSUE-068 closed，BE-ISS068-T01、FE-ISS068-T02、BE-ISS068-T03、BE-ISS068-T05、BE-ISS068-T04 均为 done；未发布。本轮合后仅运行治理检查与 `git diff --check`，不触发后端全量 pytest。
