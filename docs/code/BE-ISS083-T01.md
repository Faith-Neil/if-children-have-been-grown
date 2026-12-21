为什么有这个文件：解释 BE-ISS083-T01（PR-1）RAG 精准选库、四维标签、章节路由与净化的实现要点与关键路径，供复核对照。

它解决什么问题：让复核者不用翻全量 diff 就能理解 taxonomy 数据驱动、库内分位归一化、预算配比与跨产品事实记号净化的落点与边界。

# BE-ISS083-T01 代码说明

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS083-T01 |
| 关联 Issue | [ISSUE-083](../../issues/ISSUE-083.md) |
| 分支 | `feat/iss-083-pr1-rag-routing-and-sanitization`（基线 `origin/main @ e300397`，PR #77 合入后） |
| 设计真源 | [2026-12-18 ISSUE-083 架构与实施设计方案（定稿）](../superpowers/specs/2026-12-18-iss083-architecture-design.md) §3、§2 S7～S11、§7、§8.2、§8.5 |

## 数据驱动 Taxonomy（S7）

- `taxonomy/product_family.json`：两层结构——`families` 节声明「品牌/产品/专属工具 → 通用产品族」别名索引（数据库、中间件、操作系统、存储、网络、云平台、安全、应用等跨行业族），`scrub` 节声明消费层净化用的专属工具映射与专属报错码形态（正则形态数据化）。全部为数据，代码零客户/行业/品牌事实。
- `taxonomy/rag_routes.json`：`sections` 按 `infer_section_type()` 节类型给出四库路由权重与 `document_type` boost；`settings` 给出 `short_chunk_chars=200`、`short_chunk_penalty=0.6`、`same_industry_boost=1.3`、`benchmark_boost=1.5`。
- `taxonomy/tech_vocab.json`：通用运维/工程动作词表，替代 `technical_query_plan.py` 中被删除的 `_DOMAIN_VOCAB`。
- `domain/taxonomy_data.py`（新增）：统一加载器——`product_family_data`/`families_for_terms`/`route_for`/`route_allows_fault_cases`/`route_settings`/`dedicated_tool_terms`/`tech_vocab`，JSON 只解析一次（lru_cache），业务模块只读数据不内嵌事实。

## Query 净化（§3.4 / S8）

`technical_query_plan.py`：

- `clean_retrieval_points(points)`：逐要点分类——资格/商务/格式条款整行丢弃（`qualification`），评分表行（`scoring_row`）经 `scoring_item_name` 剥离分值与评分说明词、只留评分项名称与技术动作词；丢弃项以 `{term, reason}` 进 `SectionQueryPlan.debug.dropped_terms`，可审计。
- `is_scoring_point_text`/`_SCORE_HEADER_RE`/`_SCORE_VALUE_RE` 识别「N 分/评分标准/评审细则/评标办法」形态；分值细则、扣罚金额与比例不进 query。

`technical_rag.py:section_query` → `clean_query_points`（同通道），`technical_volume.py:_retrieve_one` 经 `section_query` + `retrieve_raw_for_section` 链接受同一净化；技术栈词经 `retrieve_for_section` 从冻结 `prompt_fact_sheet_json` 的 `tech_route` 提取。

## 章节路由与库内分位归一（§3.5/§3.6 / S9/S10）

`technical_rag.py`：

- `wants_fault_cases(title, points, blueprint, section_type)`：blueprint `assigned_cases` 优先 → `infer_section_type` → `route_allows_fault_cases`；要点文本 haystack 判定已删除。
- `_product_family_condition`/`_merge_meta_conditions`：本标 `tech_route`（+target_models）经 `families_for_terms` 得产品族集合，并入 manuals/fault_cases/products 的 `metadata_condition`（`product_family is <family>`，OR 连接）；命中为零时 `_call_kb_search` 既有回退阶梯（精确条件 → 变体 OR → doc_type 级 → 不过滤）兜底，保证缺标签文档不被卡死；history 只加权不过滤。
- `_normalize_route_hits`：每路命中按库内原始分排名转分位 `q = (total-index)/total ∈ (0,1]`，`final = q × route_weight × doc_type_boost × industry_boost × benchmark_boost × short_penalty × raw`；`KnowledgeHit` 为 frozen dataclass，用 `dataclasses.replace` 生成新实例（stub 对象直接改属性）；标杆文档（`quality_tier=benchmark`，人工维护）在本路归一化后抬到本路最高分之上，优先入选但受消费层 cooldown 约束。
- `retrieve_dual` 各路并发后按最终分排序合并，不再固定 materials 居前；`audit["routes"]` 逐路记录 `status/raw_hits/post_filter_hits/top_score/error_detail/route_weight`。

## 四维标签与空库显式状态（§3.2/§3.3 / S11）

- `kb_preprocess.py`/`ragflow_pipelines.py`：上传元数据规范化补 `document_type`/`project_type`/`industry`/`product_family`/`quality_tier`；未知值不参与过滤、权重按 1。
- `dataset_presence`/`rag_summary`：输出 `datasets_status`（`ok|empty|missing`，由各路状态映射：`empty→empty`、`error→missing`、`filtered_empty/ok→ok`）与 `degraded_reason="dataset_empty:<kind>"`；空库不再静默当作成功检索。
- `scripts/kb_tag_backfill_dryrun.py`：`--dry-run` 走只读接口按启发规则建议标签输出 CSV；`--apply --csv` 读人工审定 CSV 调 `PATCH /api/v1/kb-admin/datasets/{kind}/documents/{document_id}`；脚本本身不直连 RAGFlow，仅经 API。

## 消费层事实记号净化（§3.7 + 边界修正 #1）

`technical_rag_consume.py`：

- `scrub_fact_tokens(text, bid_families)`：复用 `writing_knowledge_prompt`/`knowledge_anonymize` 的实体与日期清洗底座，叠加——认证/体系声明行、外单位名/客户名、年月日与战绩数字清除；`dedicated_tool_terms` 中不属于 `bid_families` 的专属工具/产品替换为其产品族通称，无法归族的删除；异构专属报错码按 `scrub` 节声明形态泛化为族名错误码占位。
- 合法工程标识符豁免：属于本标产品族的 `MON_GET_DATABASE`/`HADR_STATE`/`SQL0964C`/`APT_CONFIG_FILE` 类全大写工程指令、视图名与报错码严格保留（测试锁定）。
- 仅作用于 `knowledge_prompt_block` 入 Prompt 前的 RAG 参考切片；正文自愈/L3 不引入该净化（边界修正 #1）。
- 预算配比：可用 history（含标杆）≥ 知识预算 50%、fault_cases ≤20% 且仅路由允许节；`HISTORY_CONSUME_HEADING` 追加"只借鉴写法和机制，不照抄名称、数字、认证和案例"。

## API 与前端（§7）

- `route_debug(query, items, title)`（technical_rag）：返回节类型、四库权重、逐命中 `quantile/final_score`、query 净化 `dropped_terms`；`POST /api/v1/kb-admin/retrieval-test` 响应新增只读 `route_debug` 字段。
- 文档 PATCH 白名单补 `product_family`/`quality_tier`；前端知识库管理页元数据表单增加「产品族」「标杆」两项，`shared/types.ts` 同步 `datasets_status`/`route_debug`/`dropped_terms` 结构。
- `spec/openapi/demo-v1.json` 经 `export_openapi.py` 重新导出，`--check` exit 0。

## 关键判断与边界

- `ragflow_client.py` 连接/鉴权/请求零改动；`dataset_full_name(company_id, kind)` 的 `${company_id}::` 租户隔离与本标 tender 临时库建/查/销毁逻辑未动（tender 仍走 `retrieve_tender` 独立通道，不进四库预算）。
- 短切片惩罚发生在归一化后比较，短块不会仅凭原始向量分压过长块；标杆优先不改变"同节同主题"以外的排序。
- `technical_volume.py` 未改动：`_retrieve_one` 原本即经 `section_query`（已净化）与 `retrieve_raw_for_section`（已接路由），任务卡点名的行为经该链路传递落地，无需重复代码。
- 系统永不自动产出 `deviate`；无 workflow JSON 结构迁移。

## 验证与限制

- 验证记录：[ISSUE-083 PR-1 验证记录](../testing/iss083-pr1-rag-routing-sanitization-2026-12-21.md)。
- 全部为合成样本与 FakeRagflowV1/mock 验证；真实 RAGFlow 与内网模型连通性仍受环境门控；未触碰 `.17`/`.19`。
- 存量文档缺标签时按未知权重 1 参与（不过滤），回填脚本落地前不批量迁移。
