# ISSUE-078 验证记录（2026-12-10）

| 项目 | 结果 |
|---|---|
| 状态 | in-review |
| 分支 | `feat/iss-078-parse-granularity-and-truncation-split` |
| 基线 | `origin/main @ dd68d9e` |

## 实跑结果

| 验证 | 命令 / 证据 | 结果 |
|---|---|---|
| 新增回归 | `python -m pytest tests/backend/test_iss078_parse_granularity.py -q` | 30 passed |
| ISS076/077/078 回归 | `python -m pytest tests/backend/test_iss076_*.py tests/backend/test_iss077_*.py tests/backend/test_iss078_*.py -q` | 198 passed |
| 受影响合并套件 | `python -m pytest tests/backend/test_iss076_*.py tests/backend/test_iss077_*.py tests/backend/test_iss078_*.py tests/backend/test_technical_digest.py tests/backend/test_iss069_scoring_extract.py tests/backend/test_parse_postprocess.py tests/backend/test_parse_quality.py tests/backend/test_parse_review.py tests/backend/test_tender_extraction.py tests/backend/test_tender_remote_parse.py tests/backend/test_tv_m0_t22_table_parse.py tests/backend/test_tv_m0_t31_clause_cleaning.py tests/backend/test_tv_m0_t32_outline_two_stage.py tests/backend/test_technical_response_plan.py tests/backend/test_technical_coverage_view.py tests/backend/test_technical_assistant.py -q` | 280 passed |
| 冒烟 | `python backend/bid-core/smoke_t06.py` | exit 0 |
| OpenAPI | `python backend/bid-core/export_openapi.py --check` | exit 0，契约一致 |
| 治理检查 | `node scripts/check-project-governance.cjs` | exit 0 |
| 治理测试 | `node --test tests/governance/*.test.cjs` | exit 0 |
| 空白符 | `git diff --check` | exit 0 |
| 离线对照 | `C:\tmp\icg-validation-dd68d9e\iss078-offline-comparison.json` | 重庆目录残片过滤、HSZC 2 行/60 分、第 26 页双轨 4 项/30 分 |

## 本轮 Review 修复覆盖

| 缺陷 | 回归证据 |
|---|---|
| 状态机提前丢弃独立分值格与合法两字评分项 | `培训方案` 5 分可从相邻名称列回退；独立 `培训` 2 分保留；不可恢复的 `的理解` 残片仍拒绝 |
| 前缀归并吞并独立评分项 | `巡检方案` 2 分与 `巡检方案及报告` 1 分同源相邻保留为两条；宽松归并限跨源、同页、分值兼容、quote 同位置 |
| 有效 `points` 丢失或重复计分 | 服务方案 15 分保留巡检计划/应急预案两个无分值挂载要点并进入同一 S 组，总分仍 15；扣分说明不独立成行 |
| 截断重试丢首轮 salvage / 无重叠上下文 | 首轮恢复的跨切分线要求在两半漏抽时仍保留；第二半携带页锚、活跃表头与中点重叠，重复项不入库 |
| OCR 格内断字/跨列导致核验误拒 | 有序高覆盖 quote 近似定位接受真实评分项；分区总分不能冒充评分项分值 |
| 客观人员/业绩/报价混入技术矩阵 | 人员年限/人数类加分、投标人业绩、投标总报价均以 `objective_or_price_item` 拒绝 |


## 第二轮 Review 收口覆盖（167dccb 之后）

| 缺陷 | 回归证据 |
|---|---|
| `build_digest` 把父项分值回填到 `score_point=True` 子要点 | 集成链 `extract_with_model → requirement 构造 → build_digest → scoring_criteria` 使用带序号表格 quote；巡检计划/应急预案 digest 后 `score=None`，同挂父项 S 组，总分 15，criteria 只有 1 条；历史污染分值也会清回空 |
| 纵向表头覆盖行内显式身份 | `项目名称：数据中心升级` 行保留行内值，下一行采购内容不覆盖；纯裸表头纵向提取回归继续通过 |
| 未核验 `points` 污染已核验 `criteria` | `每漏一次扣2分` 与无原文支撑的 `灾难恢复演练` 既不生成挂载行，也不进入 `criteria` / `scoring_criteria` |
| `finish_reason="length"` 闭合 JSON 误标完整 | 首轮 length + 第 1 半 length/第 2 半 stop 仍降质；首轮闭合 length 且拆分失败仍保留 `truncated_chunks`、`extract_degraded=True` 与 length 元数据 |
| 代表行前缀吞并 `score_point` 子要点 | `应急响应方案` 10 分与 `应急响应方案需覆盖故障升级流程` 同时保留，后者经 requirement 构造仍 `is_mount_candidate=True` |


## 第三轮 Review 回归收口（9169e53 之后）

| 缺陷 | 回归证据 |
|---|---|
| 合并代表行被子要点标记导致 `build_digest` 清空总分 | 健康检查合并用例串联 `extract_with_model → apply_technical_extract → build_digest → scoring_criteria`；合并行 `score=8.0`、`score_point=False`，digest 组总分 8，`scoring_criteria` 完整包含健康检查；纯子要点无分值回归继续通过 |
| HTML 表格值行右侧空尾格裁短导致纵向身份漏抽 | `pages_from_chunks` 渲染 `项目名称 | 项目编号 | 预算金额` + `数据中心升级项目 | SYN-001 | [空尾格]`，`extract_identity` 取得 `project_name=数据中心升级项目`；过宽值行与值格为字段标签的错位行仍拒绝 |


## 最终副作用收口（bbfbe63 之后）

| 缺陷 | 回归证据 |
|---|---|
| 不同评分项的同文本子要点/代表行精确合并 | 运维方案 10 分的子要点 `应急响应方案` 与独立 `应急响应方案` 5 分经 `extract_with_model → apply_technical_extract → build_digest → scoring_criteria` 分别保留；criteria 各 1 条且不重复为两条运维方案 |
| 非身份列含 `联系电话：值` 误拒整行 | `项目名称 | 项目编号 | 联系电话` 下一行含 `联系电话：028-12345678` 仍取得 `数据中心升级项目` |
| 相邻 HTML 表跨表推断顶掉真实项目名 | `pages_from_chunks` 保留表间空行；空表单 + 设备表 + 显式 `项目名称：办公楼设施改造` 最终项目名为办公楼设施改造 |

## 离线快照对照摘要

- 重庆目录残片：`运维服务范围... 39`、`运维服务期...` 新清洗结果均为 `fragment_filtered/toc_line`。
- 重庆编目：旧快照 `outline_source=rule`、`tree_model_failed=true`，`outline_reason` 为“模型目录编排已失败，当前目录是规则草稿；请点击「重新生成目录」重试。”；旧快照 63 个标题 / 53 个任务，用最新规则兜底重放为 24 个标题 / 13 个任务（一级 11、二级 13）。目录验证仍提示少量人工复核事项，但不影响碎片化收敛统计。
- 重庆第 26 页纯规则：2 行 / 9 分，无 `的理解` 残片；纯规则不再强解跨列交错 OCR。
- 重庆第 26 页双轨：真实 Qwen 只读探测 `finish_reason=stop`、`completion_tokens=2245`；7 条候选经核验与过滤后接受 4 条技术评分项，总分 30（14 + 4 + 5 + 7），人员配置实力、投标人业绩、投标总报价均拒绝。最终收口复跑仍为 4 项 / 30 分；可溯源 points 数分别为 7、3、0、5。
- HSZC：评分快照行投影仍为 2 行/60 分；合成表单回归证明 `项目编号` 不会再作为 `project_name`，纵向表头/值行可恢复真实项目名与代理机构。
- 德阳：快照只保存 chunk failure 摘要，未保存原始 page 10 文本；对半拆分恢复行为由合成高密度截断测试覆盖。两半成功时 `truncated_chunks=0`、`extract_degraded=false`；仍失败路径保留 `chunk_failures` 的 `finish_reason/completion_tokens/raw_chars` 字段。

## 未覆盖与诚实限制

未写生产库、未重新部署、未跑三份真实招标文件完整解析、未重启重庆中烟全量生成。第 26 页结论是真实 OCR + 真实只读模型探测的离线后处理；HSZC / 德阳仍受快照缺完整逐页原文限制，不能伪报为真实全文重跑。
