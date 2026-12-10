# ISSUE-078 验证记录（2026-12-10）

| 项目 | 结果 |
|---|---|
| 状态 | in-review |
| 分支 | `feat/iss-078-parse-granularity-and-truncation-split` |
| 基线 | `origin/main @ dd68d9e` |

## 实跑结果

| 验证 | 命令 / 证据 | 结果 |
|---|---|---|
| 新增回归 | `python -m pytest tests/backend/test_iss078_parse_granularity.py -q` | 11 passed |
| ISS076/077/078 回归 | `python -m pytest tests/backend/test_iss076_*.py tests/backend/test_iss077_*.py tests/backend/test_iss078_*.py -q` | 179 passed |
| 其他受影响套件 | 评分、身份、清洗、挂载、digest、response_plan、coverage 受影响套件 | 174 passed |
| 冒烟 | `python backend/bid-core/smoke_t06.py` | exit 0 |
| OpenAPI | `python backend/bid-core/export_openapi.py --check` | exit 0，契约一致 |
| 空白符 | `git diff --check` | exit 0 |
| 离线对照 | `C:\tmp\icg-validation-dd68d9e\iss078-offline-comparison.json` | 重庆两条目录残片重清洗均为 `fragment_filtered/toc_line` |

## 离线快照对照摘要

- 重庆：`运维服务范围... 39`、`运维服务期...` 新清洗结果均为 `fragment_filtered/toc_line`；评分子点按 `score_item+score` 投影为代表行，不再按子点重复计分；旧快照投影为 3 行/16 分，其中 4 分断行项因快照缺上一行原文无法离线补全。
- HSZC：快照未保存完整逐页原文，不能伪造完整重跑；合成表单回归证明 `项目编号` 不会再作为 `project_name`，纵向表头/值行可恢复真实项目名与代理机构，评分说明行与客观业绩行被过滤，快照行投影收敛为 2 行/60 分。
- 德阳：快照只保存 chunk failure 摘要，未保存原始 page 10 文本；对半拆分恢复行为由合成高密度截断测试覆盖。两半成功时 `truncated_chunks=0`、`extract_degraded=false`；仍失败路径保留 `chunk_failures` 的 `finish_reason/completion_tokens/raw_chars` 字段。

## 未覆盖与诚实限制

未写生产库、未重新部署、未跑真实招标文件完整解析、未重启重庆中烟全量生成。当前结论仅限本地合成回归、受影响存量套件和快照离线对照。
