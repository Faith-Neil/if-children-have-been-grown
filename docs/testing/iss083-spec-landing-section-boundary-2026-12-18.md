为什么有这个文件：记录 ISSUE-083 / BE-ISS083-T00 的验证方式、结果与局限。

它解决什么问题：让 QA/PD/PM 复核时能核对实际跑过什么、没跑过什么。

# ISSUE-083 验证记录（2026-12-18）

| 项目 | 内容 |
|---|---|
| 关联 | [ISSUE-083](../../issues/ISSUE-083.md) / [BE-ISS083-T00](../delivery/BE-ISS083-T00.md) |
| 分支 | `feat/iss-083-spec-landing-and-section-boundary-fix`（基线 origin/main @ 760512e，PR #75 合入后） |
| 测试环境 | 系统 Python 3.12 真实依赖（python-docx 等全量安装；`.venv` 缺依赖不可用，沿用 ISSUE-082 验证同一环境） |

## 新增测试

`tests/backend/test_iss083_section_boundary.py`：9 例，全部通过（0.78s）。

| # | 用例 | 覆盖点 | 来源 |
|---|---|---|---|
| 1 | `test_section_body_with_markers_keeps_numbered_subheadings` | 节正文以 `1.1.1` 编号小标题开头时，带 markers 切节保留全部正文、不带 markers 复现截空（负向断言） | 评审补丁 6 例之一 |
| 2 | `test_section_body_for_wrapper_always_applies_markers` | 薄封装与显式传 markers 的 `section_body` 输出逐字一致 | 封装直接覆盖（本卡追加） |
| 3 | `test_distill_projects_sections_that_start_with_subheadings` | 蒸馏投影对编号小标题开头的节产出 `comply` 而非空 | 评审补丁 |
| 4 | `test_refresh_hash_matches_real_section_body` | `refresh_distilled_types` 写入的哈希与真实节正文一致 | 评审补丁 |
| 5 | `test_coverage_reads_stored_projection_after_refresh` | 覆盖视图读取口径与落盘投影一致 | 评审补丁 |
| 6 | `test_manual_response_type_still_wins` | 人工列值优先于投影，契约不变 | 评审补丁 |
| 7 | `test_missing_body_still_projects_nothing` | 无正文不投影，契约不变 | 评审补丁 |
| 8 | `test_replace_outline_preserves_bodies_starting_with_subheadings` | 目录重排后，以编号小标题开头的旧节正文完整迁移不丢失（python-docx 级端到端夹具） | 单轨清查第四处回归（本卡追加） |
| 9 | `test_trace_locates_paragraph_in_section_starting_with_subheadings` | 追溯表在编号小标题开头的节内正确定位段落 | `response_trace.py:103` 回归锁定（用户要求） |

## 单轨清查证据

- `technical_response_distill.py` 内 `section_body(` 直接调用已清零（3 处全部改调 `section_body_for`）。
- 全库扫描 `section_body(` 调用点：`technical_verifier`/`technical_blueprint`/`technical_quality`/`technical_assistant`/`technical_volume` 内部均显式传 markers；`response_trace.py:103` 外层预计算 `trace_markers` 逐行传入（Devin Review 终板修复2），未改动；新发现 `technical_outline.py` `replace_outline` 正文保留提取为同类第四处漏传，已一并修复并登记范围偏差。

## 回归与门禁实跑记录

| 门禁 | 命令 | 结果 |
|---|---|---|
| 后端全量套件 | `python -m pytest tests/backend`（系统 Python 3.12 真实依赖） | **2210 passed, 58 skipped, 0 failed**，2595.61s，exit 0 |
| 新增切节测试 | `python -m pytest tests/backend/test_iss083_section_boundary.py` | 9 passed，0.78s，exit 0 |
| 受影响回归（先行） | 蒸馏/覆盖/账本/导出/大纲/追溯相关 71 例 | 71 passed，14.21s，exit 0 |
| OpenAPI 契约零漂移 | `python backend/bid-core/export_openapi.py --check` | 契约 100% 一致，exit 0 |
| 端到端冒烟 | `python backend/bid-core/smoke_t06.py` | exit 0（`real_model_called: false`，本地模型替身属预期） |
| 治理检查 | `node scripts/check-project-governance.cjs` | exit 0（验证记录落盘后复跑，见下方收尾记录） |
| 治理检查程序自测 | `node --test tests/governance/*.test.cjs` | 12 pass / 0 fail，exit 0 |
| 前端权威单元测试 | `pnpm --dir frontend/web test` | 810 pass / 0 fail，exit 0（本卡未改前端，验证无连带破坏） |
| 前端类型检查 | `pnpm --dir frontend/web lint`（tsc -b --noEmit） | exit 0 |
| 空白与冲突标记 | `git diff --check` | exit 0 |

## 设计文档落盘核对（AC-01）

- 定稿 557 行，原稿 8 节（§0 核查结论、§1 SSOT、§2 减法清单、§3 RAG 选库、§4 写作约束、§5 Evidence Gate 与去重、§6 状态机与接口、§8 路线图与验收）与附录全部保留；16 项减法清单（S1～S16）逐项在卷。
- 4 项拍板决定（PR 顺序固定与统一发版、分层阻断、拍板接口与错误码、8 条用户面 PR-3 下线）与 5 条边界修正（防误杀运维标识符、监控阈值百分比放行、导出阻断分层、SimHash ≥ 0.78 且 ≥ 120 字去重防误删、标签回填闭环与状态机测试适配）逐字记录于文首决策节，并就地合入 §3.3/§3.7/§4.4/§5.2/§5.4/§6.1/§8 正文。
- 5 条边界修正同步写死进 BE-ISS083-T01/T02/T03 任务卡验收条件。

## 边界与局限

- 全部为合成样本与单元/组件级验证；未连真实 RAGFlow、真实内网模型或生产 MySQL。
- 未重启未部署 `192.168.35.17` / `192.168.35.19`；发版按拍板在 PR-1～PR-3 全部合入 main 后统一进行。
- 修复生效后历史项目覆盖视图投影由空变为实际值属预期修正（设计文档 §8.6），需待各项目下次刷新蒸馏自然生效，不批量迁移旧数据。
- 前端测试与 lint 为防连带破坏的例行核验；本卡 diff 不含任何前端文件。
- 系统永不自动产出 `deviate` 的红线保持；人工列 `response_type` 语义不变。
