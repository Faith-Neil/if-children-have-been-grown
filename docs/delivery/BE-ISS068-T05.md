为什么有这个文件：记录 BE-ISS068-T05 实际完成内容、验收证据与限制。

# BE-ISS068-T05 交付：RAG 消费契约

| 项目 | 内容 |
|---|---|
| 状态 | done；PR #64 已合入 main（`ed7dcd3`），按用户/PM 本轮明确指示收口；未发布 |
| 关联 Issue | [ISSUE-068](../../issues/ISSUE-068.md) |
| 任务卡 | [ISS068-VOLUME-COHERENCE-RAG-DOCX](../tasks/ISS068-VOLUME-COHERENCE-RAG-DOCX.md) |
| 验证记录 | [iss068-volume-coherence-rag-docx-2026-12-03](../testing/iss068-volume-coherence-rag-docx-2026-12-03.md) |

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS068-T05 |
| 代码解释 | [代码说明](../code/BE-ISS068-T05.md) |
| 验收 | RAG 三路消费、冷却、去事实化、history span 净化与 usage 账本回归通过；最终封板受影响套件 168 passed, 0 failed。 |
| 项目进度 | done。PR #64 已合入 main（merge commit `ed7dcd3`），按用户/PM 本轮明确指示收口；未发布。 |
<!-- task-delivery:end -->

## 实际修改

1. `technical_query_plan.py`：默认 rule 查询拆解，模型拆解仅显式 `ICG_SECTION_QUERY_PLAN=model` 启用，审计记录 `query_plan_source`。
2. `technical_rag.py`：新增 `retrieve_raw_for_section` 超额召回；`rag_summary` 增加 `injected_counts`，检索 hit 语义和覆盖视图 top 均衡展示保持兼容。
3. 新增 `technical_rag_consume.py`：tender/materials/history 三路碎片过滤、主题门控、chunk/document 冷却、故障案例一次性配额、history 项目专属事实剥离和预算裁剪；每次丢弃记录 `decision`。
4. `writing_knowledge_prompt.py`：history 作为公司过往同类服务响应参考，优先提供成熟响应方案、服务流程与保障机制；旧项目专属实体与指标仍以本标事实为准，数值、日期和越界平台词项目专属事实剥离，不带 chunk/document ID 或逐条免责尾巴。
5. 写卷主线程使用持久化 `rag_usage_ledger`；整卷清空，单节/多节重生成只剔除目标节记录。

## 验收证据

- `test_iss068_rag_consumption.py`、`test_technical_rag.py`、`test_tv_m0_t25_query_plan_rag.py`、`test_chapter_generation_rag_flow.py`、`test_iss067_review_closure.py` 定向及联动合计 45 passed。
- 最终 ISSUE-068 与受影响存量合并回归 106 passed, 0 failed。

## 基线同步结论

PRD/ROADMAP 无影响：本卡实现既有知识库依据可追溯、租户隔离和不编造要求，不新增业务入口。OpenAPI 只增加既有 dict 内部审计 key，契约文件零漂移。

## 限制

RAGFlow 真实内网连通性不在本卡伪造证明；离线测试使用合成数据与替身，生产真实检索仍需真机验证。
