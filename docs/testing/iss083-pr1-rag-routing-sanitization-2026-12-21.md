为什么有这个文件：记录 ISSUE-083 / BE-ISS083-T01（PR-1）的验证方式、结果与局限。

它解决什么问题：让 QA/PD/PM 复核时能核对实际跑过什么、没跑过什么。

# ISSUE-083 PR-1 验证记录（2026-12-21）

| 项目 | 内容 |
|---|---|
| 关联 | [ISSUE-083](../../issues/ISSUE-083.md) / [BE-ISS083-T01](../delivery/BE-ISS083-T01.md) |
| 分支 | `feat/iss-083-pr1-rag-routing-and-sanitization`（基线 `origin/main @ e300397`，PR #77 合入后） |
| 测试环境 | 系统 Python 3.12 真实依赖；Node + pnpm 前端测试链；全程合成数据 |

## 新增测试

四套 `tests/backend/test_iss083_*.py`，合计 26 例，全部通过。

### `test_iss083_rag_route.py`（7 例）

| # | 用例 | 覆盖点 |
|---|---|---|
| 1 | `test_fault_cases_only_for_emergency_sections` | 故障节召回 fault_cases；非故障节 0 故障切片 |
| 2 | `test_wants_fault_cases_driven_by_route_table` | 要点文本出现"故障"字样不再触发 fault_cases（haystack 删除） |
| 3 | `test_quantile_normalization_keeps_long_doc_above_short_chunk` | 库内分位归一 + <200 字短块 ×0.6，短块不凭原始向量分压过长块 |
| 4 | `test_document_type_boost_and_industry_boost` | document_type boost × 同行业 ×1.3 生效 |
| 5 | `test_benchmark_tier_prioritized` | `quality_tier=benchmark` 文档优先入选 |
| 6 | `test_fault_budget_cap_twenty_percent_in_consume` | 消费层 fault_cases ≤ 知识预算 20% |
| 7 | `test_route_weights_recorded_in_audit` | `audit["routes"]` 逐路记录 route_weight 与状态 |

### `test_iss083_query_sanitize.py`（5 例）

| # | 用例 | 覆盖点 |
|---|---|---|
| 1 | `test_qualification_clause_dropped_from_query` | 资格审查条款要点不进 query |
| 2 | `test_business_and_format_clauses_dropped` | 商务/格式条款要点不进 query |
| 3 | `test_scoring_row_stripped_to_item_name` | 评分行剥离"N 分/评分标准"，只留评分项名称 |
| 4 | `test_scoring_points_do_not_leak_score_into_plan` | query 计划不含分值细则 |
| 5 | `test_dropped_terms_audited` | 丢弃词写入 `SectionQueryPlan.debug.dropped_terms` |

### `test_iss083_fact_token_scrub.py`（6 例）

| # | 用例 | 覆盖点 |
|---|---|---|
| 1 | `test_foreign_product_replaced_by_family_generic` | 异构专属工具替换为产品族通称 |
| 2 | `test_bid_family_tools_and_codes_preserved` | `MON_GET_DATABASE`/`HADR_STATE`/`SQL0964C`/`APT_CONFIG_FILE` 类标识符保留（边界修正 #1） |
| 3 | `test_foreign_error_codes_scrubbed` | 异构专属报错码泛化 |
| 4 | `test_certification_phrases_removed` | 认证/体系声明清除 |
| 5 | `test_unknown_uppercase_tokens_not_scrubbed` | 未知全大写标识符不误删 |
| 6 | `test_bid_product_families_from_workflow` | `tech_route` 映射产品族驱动保留/替换判定 |

### `test_iss083_tenant_isolation.py`（8 例）

| # | 用例 | 覆盖点 |
|---|---|---|
| 1 | `test_cross_tenant_returns_zero` | `company_b` 检索 `alpha` 数据集 0 命中（`${company_id}::` 前缀） |
| 2 | `test_tenant_dataset_names_isolated` | `dataset_full_name` 租户前缀隔离 |
| 3 | `test_dataset_presence_explicit_empty_status` | 空库 `dataset_presence` 显式 `empty` |
| 4 | `test_rag_summary_explicit_empty_dataset` | `rag_summary` 输出 `datasets_status`/`degraded_reason` |
| 5 | `test_tender_not_in_history_budget` | 本标 tender 切片不进 history 预算 |
| 6 | `test_backfill_dry_run_suggests_tags` | 回填脚本 `--dry-run` 只读输出建议标签 CSV |
| 7 | `test_backfill_apply_via_public_api` | `--apply --csv` 经 mock 调 PATCH 端点 |
| 8 | `test_backfill_apply_requires_confirm` | 人工未确认行不回写 |

## 回归与门禁实跑记录

| 门禁 | 命令 | 结果 |
|---|---|---|
| 新增四套件 | `python -m pytest tests/backend/test_iss083_*.py` | 26 passed，exit 0 |
| 受影响后端回归 | `test_technical_rag`、`test_tv_m0_t25_query_plan_rag`、`test_iss068_rag_consumption`、`test_iss076_kb_anonymize`、`test_kb_admin`、`test_chapter_generation_rag_flow`、`test_iss064_workflow_qc_rag_writing`、`test_direct_query_fallback`、`test_iss083_section_boundary`、`test_kb_company_dataset_isolation`（与新增四套件合并跑） | **136 passed，0 failed**，154.2s，exit 0 |
| OpenAPI 契约 | `python backend/bid-core/export_openapi.py`（重新导出）+ `--check` | demo-v1.json 100% 一致，exit 0 |
| 前端单元测试 | `pnpm --dir frontend/web test` | **810 passed，0 failed**，exit 0 |
| 前端 lint | `pnpm --dir frontend/web lint`（`tsc -b --noEmit`） | exit 0 |
| 冒烟 | `python backend/bid-core/smoke_t06.py` | exit 0（真实模型/Word 版式项如实标记未验证） |
| 治理检查 | `node scripts/check-project-governance.cjs` | 1085 份 Markdown、576 项任务、83 项 Issue，通过 |
| 治理测试 | `node --test tests/governance/*.test.cjs` | 12 pass，exit 0 |
| 空白检查 | `git diff --check` | exit 0 |

## 红线核查

- `git diff` 确认 `backend/bid-core/icg/infra/ragflow_client.py`、tender 临时库建/查/销毁逻辑、`technical_section_prompt.py` 零改动；无 `evidence_gate.py`。
- `dataset_full_name(company_id, kind)` 的 `${company_id}::` 前缀未动；跨租户 0 条有测试锁定。
- 品牌/产品族映射与通用词表全部位于 `taxonomy/*.json` 数据文件；grep 代码无客户名/行业分支/品牌硬编码。
- 未连接、未写入、未部署 `192.168.35.17` / `192.168.35.19`；回填脚本仅经 mock 验证 PATCH 调用形态。

## 局限

- 全部为合成样本与 FakeRagflowV1/mock；真实 RAGFlow 召回质量、分位分布与净化效果需真机回放（`ICG_RUN_REAL_RAGFLOW_TESTS=1`）后在 `.17` 发布前复核。
- 标杆优先只覆盖"归一化后抬分"语义；真机上标杆权重是否过度压制更高相关度文档，待实机验收指标（§8.2）复核。
- 存量文档四维标签为空，回填脚本本轮只验证流程，未执行真实回写；标签覆盖率不足时产品族过滤主要靠回退阶梯兜底。
