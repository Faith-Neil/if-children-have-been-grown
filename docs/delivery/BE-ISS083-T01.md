为什么有这个文件：记录 BE-ISS083-T01（PR-1 RAG 精准选库、四维标签、章节路由与净化）的实际交付、验收证据、项目进度与同步记录。

它解决什么问题：避免 RAG 选库失配、空库静默降级与跨产品事实记号污染缺少可追溯交付闭环，防止后续 PR-2/PR-3 偏离已拍板定稿。

# BE-ISS083-T01 交付说明

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS083-T01 |
| 代码解释 | [BE-ISS083-T01](../code/BE-ISS083-T01.md) |
| 验收 | 定稿 §3 / S7～S11 全部落地；新增 4 套 26 例合成测试全绿、受影响回归 136 例 0 failed、smoke/OpenAPI/前端/治理门禁实跑；详见[验证记录](../testing/iss083-pr1-rag-routing-sanitization-2026-12-21.md) |
| 项目进度 | PR-1 本地实现与验证完成，最高 in-review；T02/T03 保持 planned；建议 PM 暂不定 done，待 QA/PD/CI 复核 |
<!-- task-delivery:end -->

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS083-T01 |
| 状态 | in-review |
| 关联 Issue | [ISSUE-083](../../issues/ISSUE-083.md) |
| 实际修改 | Taxonomy 三数据文件与加载器、query 净化、路由权重/库内分位归一/预算配比、四维标签与空库显式状态、消费层 `scrub_fact_tokens`、retrieval-test `route_debug`、回填脚本、前端知识库管理页表单 |
| 验收证据 | `tests/backend/test_iss083_*.py` 26 例全绿；受影响套件 136 例 0 failed；`export_openapi.py --check`、`pnpm test/lint`、`smoke_t06.py`、治理检查 exit 0；详见验证记录 |
| 项目进度 | 本地实现与验证完成，最高 in-review；待 PR CI 与人工复核 |
| 代码解释 | [BE-ISS083-T01](../code/BE-ISS083-T01.md) |
| 验证记录 | [ISSUE-083 PR-1 验证记录](../testing/iss083-pr1-rag-routing-sanitization-2026-12-21.md) |

## 关联与状态

- 日期：2026-12-21；里程碑：ISSUE-083 四阶段收敛 PR-1；任务卡：[ISS083-SYSTEM-CONVERGENCE](../tasks/ISS083-SYSTEM-CONVERGENCE.md#be-iss083-t01)
- 分支 `feat/iss-083-pr1-rag-routing-and-sanitization`，基线 `origin/main @ e300397`（PR #77 合入后）
- 本地验收状态：通过；合入/发布状态：未合入、未发布

## 完成内容与变更文件

**Taxonomy 数据驱动（S7，§3.1）**：

1. `backend/bid-core/icg/taxonomy/product_family.json`（新增）：纯数据「品牌/产品/专属工具 → 通用产品族」映射，覆盖数据库、中间件、操作系统、存储、网络、云平台、安全、应用等跨行业族；并含消费层净化所需的专属工具映射与专属报错码形态声明（`scrub` 节），代码零业务事实。
2. `backend/bid-core/icg/taxonomy/rag_routes.json`（新增）：按 `infer_section_type()` 节类型声明 history/manuals/fault_cases/products 路由权重、document_type boost、短切片惩罚（`short_chunk_chars=200` × `0.6`）、同行业加成 ×1.3、标杆加成 ×1.5。
3. `backend/bid-core/icg/taxonomy/tech_vocab.json`（新增）：通用运维/工程动作词表；`technical_query_plan.py` 中的 `_DOMAIN_VOCAB` 硬编码已删除，改经 `domain/taxonomy_data.py`（新增加载器）统一读取。

**四维元数据标签与空库显式状态（§3.2/§3.3，S11）**：

4. `domain/kb_preprocess.py`、`infra/ragflow_pipelines.py`：上传与切片统一补齐 `document_type`/`project_type`/`industry`/`product_family`/`quality_tier`（`benchmark|normal|deprecated`）；缺省标签按未知权重 1 处理、绝不用于过滤，向后兼容存量文档。
5. `domain/technical_rag.py`：`dataset_presence`/`rag_summary` 显式输出 `datasets_status`（`ok|empty|missing`）与节级 `degraded_reason="dataset_empty:<kind>"`；`audit["routes"]` 逐路记录状态。
6. `scripts/kb_tag_backfill_dryrun.py`（新增）：`--dry-run` 只读导出建议标签 CSV；`--apply --csv <file>` 按人工审定 CSV 调 `PATCH /api/v1/kb-admin/datasets/{kind}/documents/{document_id}` 回写；本卡仅跑单测与 mock，未连接 `.19`。

**Query 净化（§3.4，S8）**：

7. `technical_query_plan.py`：`clean_retrieval_points` 丢弃资格/商务/格式条款、评分表分值细则（评分行仅保留评分项名称与技术动作词），丢弃词写入 `SectionQueryPlan.debug.dropped_terms`；`technical_rag.py:section_query` 与 `technical_volume.py:_retrieve_one`（经 `section_query` + `retrieve_raw_for_section` 链路）同一净化通道；技术栈词取冻结事实表 `tech_route`。

**章节路由、库内分位归一与预算（§3.5/§3.6，S9/S10）**：

8. `wants_fault_cases` 改为仅由 `rag_routes.json` 按节类型决定，要点文本 haystack 判定彻底删除；manuals/fault_cases/products 叠加本标 `tech_route` 映射的产品族元数据条件（保留元数据回退阶梯），history 只加权不过滤。
9. `retrieve_dual` 实现库内分位归一化（库内排名转分位 × 路由权重 × document_type boost × 同行业加成 × 短切片惩罚），标杆文档抬到本路归一化最高分之上优先入选；`retrieve_for_section` 按最终分排序，不再固定 materials 居前；消费层预算配比：可用 history 占知识预算 ≥50%、fault_cases ≤20% 且仅路由允许节。

**消费层跨产品事实记号净化（§3.7 + 边界修正 #1）**：

10. `technical_rag_consume.py`：新增 `scrub_fact_tokens()`，仅作用于入 Prompt 前的 RAG 参考切片——清除认证/体系声明、外单位名/客户名、年月日与战绩数字；不属于本标 `tech_route` 产品族的异构产品/专属工具替换为产品族通称或删除，异构专属报错码泛化；本标产品族的合法工程标识符（`MON_GET_DATABASE`/`HADR_STATE`/`SQL0964C`/`APT_CONFIG_FILE` 类）严格保留；不作用于正文自愈与 L3。
11. `HISTORY_CONSUME_HEADING`（位于 `technical_rag_consume.py`）追加"只借鉴写法和机制，不照抄名称、数字、认证和案例"。

**API、前端与契约同步（§7）**：

12. `api/kb_admin.py`、`domain/kb_admin.py`：`POST /api/v1/kb-admin/retrieval-test` 返回只读 `route_debug`（节类型、路由权重、库内归一化分、丢弃词）；文档 PATCH 支持 `product_family`/`quality_tier`。
13. `frontend/web/src/library/kb-admin-core.ts`、`KnowledgeBaseAdminPage.tsx`、`shared/types.ts`：元数据表单增加「产品族」「标杆」字段，类型声明同步 `datasets_status`/`route_debug`；`spec/openapi/demo-v1.json` 重新导出，`--check` exit 0。

**测试**：新增 `test_iss083_rag_route.py`（7 例：路由、非故障节 0 故障切片、分位归一、短块不压长块、预算配比、标杆优先等）、`test_iss083_query_sanitize.py`（5 例）、`test_iss083_fact_token_scrub.py`（6 例，含工程标识符豁免）、`test_iss083_tenant_isolation.py`（8 例：跨租户 0 条、tender 不进 history 预算、空库 `dataset_empty`、回填脚本 dry-run/apply mock），合计 26 例。

## 验收结果

逐项见[验证记录](../testing/iss083-pr1-rag-routing-sanitization-2026-12-21.md)；摘要：

- §3.1 Taxonomy 数据驱动：通过（三 JSON 落盘，`_DOMAIN_VOCAB` 删除，代码零业务事实）。
- §3.2/§3.3 四维标签 + 空库显式状态：通过（五维元数据统一、缺省权重 1 不过滤、`datasets_status`/`degraded_reason` 落审计）。
- §3.4 Query 净化：通过（资格/商务/格式与评分分值不进 query，`dropped_terms` 可审计）。
- §3.5/§3.6 路由 + 分位归一 + 预算：通过（故障案例仅路由允许节、产品族过滤带阶梯、history ≥50%/fault_cases ≤20%）。
- §3.7 边界修正 #1：通过（净化仅作用于入 Prompt 前参考切片，合法工程标识符豁免用例落盘）。
- 边界修正 #5 回填闭环：通过（dry-run 只读、apply 走人工 CSV + PATCH，mock 验证）。
- 红线核查：通过（`ragflow_client.py` 与本标临时库逻辑未动、`dataset_full_name` 租户前缀不变、无硬编码客户/行业/品牌分支、`technical_section_prompt.py`/`evidence_gate.py` 未触碰）。

## 项目进度

- 本卡（PR-1）完成本地实现与验证；BE-ISS083-T02（PR-2）/ T03（PR-3）保持 planned，PR-3 依赖 PR-2。
- PR-0 已经 PR #77 合入 main（基线 `e300397`）；按拍板顺序 PR-1 与 PR-2 可并行推进。

## 文档与 Issue 同步

| 对象 | 更新或无影响的理由 |
|---|---|
| PRD | 无影响：本卡为 RAG 检索/净化内部机制与知识库管理元数据能力，不改 PRD 范围、页面或验收口径 |
| ROADMAP | 无影响：四阶段拆分属 ISSUE-083 内部实施顺序，不改里程碑出口与统一发版 `.17` 拍板 |
| ARCHITECTURE | 有影响：RAG 检索路由改为 taxonomy 数据驱动并新增 `taxonomy_data.py` 加载层与四维标签，模块边界未动；定稿设计文档仍为准绳，本卡按其实施 |
| Issue 看板/详情 | ISSUE-083 保持 in-review；T01 行状态与交付/代码/验证链接已同步 |
| TASK_BOARD / PROJECT_STATUS | 已同步：T01 in-review，T02/T03 planned |
| DOCUMENT_INDEX | 已登记 D-1287～D-1289 |

## 风险与后续

- 存量文档无四维标签时按未知权重 1 参与检索，行为兼容；建议标签回填走 `kb_tag_backfill_dryrun.py --dry-run` → 人工审定 → `--apply --csv` 闭环，本卡未执行真实回写。
- `quality_tier=benchmark` 为人工维护字段；标杆优先只抬归一化分，仍受消费层 cooldown 与跨节去重约束，不会产生跨节复读。
- 真实 RAGFlow/内网模型连通性测试受 `ICG_RUN_REAL_RAGFLOW_TESTS`/`ICG_RUN_REAL_MODEL_TESTS` 门控，本卡全部为合成数据与 mock；未连接、未部署 `.17`/`.19`。
- 本卡最高 in-review，不建议 PM 标 done；待 QA 签署、PD 产品验收与 CI 复核。
