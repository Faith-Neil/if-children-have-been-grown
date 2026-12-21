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

## Devin Review 封板轮（2026-12-21，PR #78 复审 7 项）

单笔精准封板提交清零 7 个问题，新增 8 例回归测试（`test_iss083_rag_route.py` +5、`test_iss083_tenant_isolation.py` +2 净增用例见下表）。

| # | 问题 | 修复 | 回归用例 |
|---|---|---|---|
| 1 | `kb_tag_backfill_dryrun.py` CSV 公式注入（CWE-1236） | 全部单元格经 `_csv_safe`：去前导空白后以 `=`/`+`/`-`/`@`/Tab/CR 开头前置 `'`；`--apply` 仍只消费 `document_id`+5 个受控标签字段 | `test_dry_run_csv_escapes_formula_injection` |
| 2 | 文档 PATCH 元数据整覆盖清空既有字段 | `kb_admin.update_document` 改局部合并：显式传入键覆写、空值清空、未传入键保留，同步写回远端与本地索引 | `test_patch_document_merges_partial_metadata`（真实处理器：model/version 保留 + product_family 更新） |
| 3 | 多型号+多产品族合成同一 AND 首轮零命中 | 不再把 `product_family` 并入请求条件（RAGFlow v1.0 无嵌套协议）；只下发扁平元数据条件，召回后 `_family_allowed` 应用侧核对，未标注文档保留 | `test_multi_model_multi_family_first_round_hit`（2 型号×2 族首轮命中两份规格，协议扁平） |
| 4 | 故障案例路由被要点文本/祖先章/泛安全关键词误判 | 新增 `section_type_for`：仅小节标题 + 蓝图 owned_themes，应急/故障标题正则优先；`wants_fault_cases` 忽略 points；`retrieve_for_section` 新增 `section_title`（`_retrieve_one` 传入），蓝图配额与检索路由共用同一函数 | `test_fault_routing_uses_section_title_not_points`（「日常运维」+故障要点 0 查询；「网络故障应急预案」归 emergency 并查 fault_cases） |
| 5 | 故障案例限额先占资料名额再删，资料可归零 | `select_for_prompt` 改非案例资料 → history → 故障案例顺序；故障按分降序挑选、剩余额度放不下即跳过，绝不优先删高分 | `test_fault_pick_after_materials_small_case_fits`（手册注入、小案例递补、占比 ≤20%） |
| 6 | 历史切片整块丢弃达不到 50% 配额 | 按实际入选资料字数动态算历史最低目标；整块超上限时在剩余预算内按句末/换行安全截断补足 | `test_history_truncated_to_fill_half_share`（资料 700 字 + 两条 600 字历史 → 截断保留，占比 ≥50%） |
| 7 | 启用子库后综合 `materials` 库被零权重跳过 | `rag_routes.json` 各节补 `materials` 兼容权重，代码在权重检查前确定兼容权重；兼容分路只认 `dataset_kind=="materials"` 切片，不与子库重复 | `test_comprehensive_materials_route_with_subkinds`（综合库+manuals 双召回，manuals 只查 1 次） |

### 封板轮门禁实跑

| 门禁 | 结果 |
|---|---|
| `test_iss083_rag_route.py` + `test_iss083_tenant_isolation.py` | 22 passed，exit 0 |
| 其余新增套件 + RAG/KB/ISS064/068/076/082/TV-M0-T25/T28/切节/租户隔离回归 | 145 passed，0 failed，exit 0 |
| `export_openapi.py --check` | exit 0（契约零漂移） |
| `smoke_t06.py` | exit 0 |
| `pnpm --dir frontend/web test` | 810 passed，0 failed |
| `pnpm --dir frontend/web lint` | exit 0 |
| 治理检查 + 治理测试 | 通过 / 12 pass |
| `git diff --check` | exit 0 |

## Devin Review 最终止损轮（2026-12-21，PR #78 三审 5 项 + R636 核查）

单笔极简修补提交清零 5 处真实回归并复核综合库权重顺序，新增 5 例回归测试。

| # | 问题 | 修复 | 回归用例 |
|---|---|---|---|
| 1 | PATCH 只写 user_meta，本地索引 `meta_fields` 陈旧值在检索合并时把新标签顶回 | `kb_admin.update_document` 同一次索引更新同步 `meta_fields`：覆写新值、删除显式清空键，提取器派生字段原样保留 | `test_patch_document_syncs_local_meta_fields`（middleware→database 即时生效；清空后两侧同步删除、model 保留） |
| 2 | 产品族过滤在固定 top_k=3 候选池内执行，前列全异族即归零；回退阶梯以过滤前结果为准提前终止 | 启用 `_family_allowed` 时候选上限放大到 `max(top_k×4, 12)`（仍在 RAGFlow 页大小限制内）；`post_filter` 传入 `_call_kb_search`，阶梯回退以过滤后非空为准，先过滤再截断 | `test_candidate_pool_expanded_before_family_filter`（前 3 条异族 + 第 4 条本标族 → 成功召回 db-1） |
| 3 | 前端清空标签后省略该键，被后端当作「未传入」保留旧值 | 抽取纯函数 `documentTagPayload`：清空字段显式提交空串，与后端空串删除语义对齐 | `kb-admin-core.test.mjs` 新增用例（清空提交 `""`、既有 model 保留、系统键剔除） |
| 4 | 写作助手检索缺省标题，混合要点关键词的 query 被当作标题分类，「日常运维+容灾要点」误判 emergency | `technical_assistant.rewrite` 显式传 `section_title` 与 `section_key`（`_leaf_key`）；`retrieve_for_section` 分类不再回退到 query，缺标题仅凭蓝图 owned_themes | `test_rewrite_passes_real_section_title_and_key`（端点级捕获传参）+ `test_mixed_query_never_classified_as_section_title` |
| 5 | 追加故障案例把 history 占比挤到 50% 以下 | 由 H/(H+M+F) ≥ share 推得非历史字数余额 `H×(1-share)/share − M`，与 20% 上限取较小值；零历史入选时不约束 | `test_fault_cap_preserves_history_share`（700 手册 + 798 历史（两片，单块上限 600）+ 140 故障 → 故障拒收，占比双合规） |
| 6 | R636 综合 materials 权重顺序核查 | 已确认 `9e27db5` 在零权重跳过前为兼容分路确定权重；本轮补一处修正：materials 兼容过滤（`dataset_kind=="materials"`）仅在子库模式生效——legacy 无子库时不存在展开重复，products 兼容标签切片必须保留，否则产品简介抑制统计失真（`test_iss066` 回归锁定） | `test_comprehensive_materials_route_with_subkinds` + `test_product_intro_is_suppressed_for_irrelevant_sections_and_prompt_has_redlines` |

### 最终止损轮门禁实跑

| 门禁 | 结果 |
|---|---|
| 4 个 ISS083 套件 + RAG/KB/写作助手/ISS066～082/切节/体积卷回归（25 个套件） | 270 passed, 1 skipped（真机门控）, 0 failed，exit 0 |
| `export_openapi.py --check` | exit 0（无 API 字段变化，契约零漂移） |
| `smoke_t06.py` | exit 0 |
| `pnpm --dir frontend/web test` | 811 passed，0 failed（+1 新用例） |
| `pnpm --dir frontend/web lint` | exit 0 |
| 治理检查 + 治理测试 | 通过 / 12 pass |
| `git diff --check` | exit 0 |

## 红线核查

- `git diff` 确认 `backend/bid-core/icg/infra/ragflow_client.py`、tender 临时库建/查/销毁逻辑、`technical_section_prompt.py` 零改动；无 `evidence_gate.py`。
- `dataset_full_name(company_id, kind)` 的 `${company_id}::` 前缀未动；跨租户 0 条有测试锁定。
- 品牌/产品族映射与通用词表全部位于 `taxonomy/*.json` 数据文件；grep 代码无客户名/行业分支/品牌硬编码。
- 未连接、未写入、未部署 `192.168.35.17` / `192.168.35.19`；回填脚本仅经 mock 验证 PATCH 调用形态。

## 局限

- 全部为合成样本与 FakeRagflowV1/mock；真实 RAGFlow 召回质量、分位分布与净化效果需真机回放（`ICG_RUN_REAL_RAGFLOW_TESTS=1`）后在 `.17` 发布前复核。
- 标杆优先只覆盖"归一化后抬分"语义；真机上标杆权重是否过度压制更高相关度文档，待实机验收指标（§8.2）复核。
- 存量文档四维标签为空，回填脚本本轮只验证流程，未执行真实回写；标签覆盖率不足时产品族过滤主要靠回退阶梯兜底。
