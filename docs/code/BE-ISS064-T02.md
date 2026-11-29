为什么有这个文件：说明 BE-ISS064-T02 RAGFlow 检索调优的入库、Query、三路检索、过滤、脱敏、降权、重排与自适应降阈代码如何运行，以及真机证据没有覆盖的边界。

它解决什么问题：避免只看到若干过滤函数就误以为检索相关性已全面提升，也避免把运行时脱敏影子、审计或 materials 重试机制理解错。

# BE-ISS064-T02：代码解释

- 对应任务、Issue、交付文档：[BE-ISS064-T02](../tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t02)、[ISSUE-064](../../issues/ISSUE-064.md)、[交付说明](../delivery/BE-ISS064-T02.md)
- 日期、实际代码路径、提交 / PR：2026-11-30；`backend/bid-core/icg/domain/technical_rag.py`、`technical_query_plan.py`、`knowledge_base.py`、`kb_preprocess.py`、`technical_tender_index.py`、`backend/bid-core/icg/infra/ragflow_client.py`、`backend/bid-core/icg/infra/ragflow_pipelines.py`；分支 `feat/iss-064-workflow-qc-rag-writing`，实现仍为未提交工作区改动，PR 未创建。
- 真机验证：[ISSUE-064 RAGFlow 检索调优真机前后对比](../testing/iss064-ragflow-retrieval-tuning-2026-11-30.md)。

## 改了什么以及为什么

原行为的主要问题：

1. Query 常把节标题、挂载要点甚至招标原文句式直接拼接，query plan 还会追加“技术服务方案/操作流程”等程序性套话，导致 Query 冗长、重复、噪声高。
2. RAGFlow raw top-K 中 TOC、标题壳、短碎片和跨版本重复块占据候选；history 还会出现负分或弱相关切片进入 Prompt。
3. 外项目专名命中使用简单减分，可能变成负分；运行时先脱敏又会遮掉 content-only 专名，导致外项目检测漏检。
4. materials 默认阈值 0.45 容易出现零命中悬崖；初版自适应重试用 `not result.skipped` 判断，但真实 RAGFlow 客户端把零命中也返回为 `skipped=True, skip_reason="zero hits"`，所以重试逻辑恒不触发。
5. history/materials 切块层级与 token 上限偏大，tender 临时索引没有过滤 TOC，也没有按 Query 词面重排；历史标书 DOCX 的 Word 自动目录行会进入切块。

目标行为与实现：

- [technical_rag.py](../../backend/bid-core/icg/domain/technical_rag.py) 第 26～47 行定义停用词、高信号词正则、碎片端部修剪字符与泛化单词表；第 54 行 `extract_search_keywords` 抽取英文/型号/SLA/时间承诺与中文技术短语，去掉程序性套话；第 103 行 `section_query` 用标题与前 3 条挂载要点组合不超过 60 字且不重复拼接的 query。
- [technical_query_plan.py](../../backend/bid-core/icg/domain/technical_query_plan.py) 第 139～166 行 `_rule_plan` 改为用关键词核心生成 history/product/manual/fault query，tender query 回到 `section_query` 的 base query，不再强行拼接程序性套话。
- [technical_rag.py](../../backend/bid-core/icg/domain/technical_rag.py) 第 118～171 行新增 `is_toc_chunk`、`is_heading_stub`、`dedupe_similar_chunks`、`rerank_chunks_by_query`；第 351 行 `_filter_history_hits` 在应用层执行排他元数据过滤、负分剔除和 TOC/标题壳过滤。
- [technical_rag.py](../../backend/bid-core/icg/domain/technical_rag.py) 第 522～585 行在 history 内容运行时脱敏前把原文片段暂存到局部 `raw_history_shadows`，仅用于检测外项目专名；随后用 `desensitize_history_text` 改写进入后续链路的内容，审计只写 `foreign_names` 专名清单。
- [technical_rag.py](../../backend/bid-core/icg/domain/technical_rag.py) 第 644 行 `_demote_foreign_history` 将外项目命中封顶到干净命中之后且保持正分；无干净命中时只做 0.85 乘性降权。
- [knowledge_base.py](../../backend/bid-core/icg/domain/knowledge_base.py) 第 177 行把默认阈值调整为 0.35，第 435 行 history 阈值保持 0.32；第 963～972 行只在 materials 相关检索真实执行但零命中时以 0.25 自适应重试一次。
- [ragflow_client.py](../../backend/bid-core/icg/infra/ragflow_client.py) 第 465 行明确把零命中标记为 `skipped=True, skip_reason="zero hits"`；第 504～526 行 `create_dataset` 支持 `parser_config`。
- [technical_tender_index.py](../../backend/bid-core/icg/domain/technical_tender_index.py) 第 133 行为新建项目级 tender 数据集传 `chunk_token_size=640/overlapped_percent=15/table_context_size=2`；第 215～219 行过滤 tender TOC 命中并按 query 词面重排。
- [kb_preprocess.py](../../backend/bid-core/icg/domain/kb_preprocess.py) 第 171 行在历史标书 DOCX 预处理时清空 Word 自动目录行的文本节点；该逻辑位于 `preprocess_history_upload` 调用链，不能扩大解释为所有 materials 文件都已同样清理。
- [ragflow_pipelines.py](../../backend/bid-core/icg/infra/ragflow_pipelines.py) 第 171～235 行将 `history_bid` 与 `materials` profile 调整为 `hierarchy=2`、`chunk_token_cap=900`。

## 入口和调用顺序

### 入库/索引路径

1. 公司管理员上传历史标书或资料文件后，`kb_admin` 调用 `preprocess_history_upload` 或 `preprocess_material_upload`；历史 DOCX 先经 `_scrub_docx_zip` 去实体化并清理自动目录行，然后再进入 Word→PDF 转换与 RAGFlow 上传。
2. `KnowledgeBaseService.ensure_pipeline` 按 `KIND_PROFILE` 选择 `history_bid/materials/manuals/products` 等 profile，保证 RAGFlow dataflow 存在且 DSL 指纹一致；`ensure_dataset` 将数据集绑定到对应 pipeline。
3. `history_bid` 与 `materials` 的新 profile 使用 `hierarchy=2/chunk_token_cap=900`。该变化只影响后续重建或新摄入；已解析旧文档不会自动重切块。
4. tender 临时索引由 `index_current_tender` 建立：本地 `workflow.pages` 始终保留兜底；有 RAGFlow 时新建或复用 `${company_id}::<project-suffix>` 项目级数据集，上传本标切片并触发解析。检索时强制绑定当前 `document_id`，防止同项目旧文档或异常文档混入。

### 分节生成检索路径

1. [technical_volume.py](../../backend/bid-core/icg/domain/technical_volume.py) 第 928 行先用 `section_query(title, points=section_points)` 生成去噪 query。
2. 第 929 行调用 `retrieve_for_section`；其内部先读取 Global Fact Sheet 的 target models，并可用 `plan_section_queries` 生成分路 query plan。
3. `retrieve_for_section` 先走 `retrieve_tender` 检索本标切片；若分路 tender query 无命中且与 base query 不同，再用 base query 兜底重查一次。随后调用 `retrieve_dual` 并发检索 history 与 materials 子库。
4. `retrieve_dual` 对 history 使用超额召回（top_k 18、回收后最多保留 6 条），在应用侧执行排他元数据、负分、TOC/标题壳过滤；对 materials/products/manuals/fault_cases 按配置分路检索并记录 route 审计。
5. `KnowledgeBaseService.search` 每次先按默认阈值调用 RAGFlow。只有检索目标是 materials 或其子库、结果为空且属于真实执行后的 `zero hits` 时，才用 0.25 补一次；history 独立阈值 0.32 不受该 materials 重试影响。
6. `retrieve_for_section` 先由 `allowed_identity_names` 组成本标业主/项目名允许清单，再以 `deid_allow` 传给 history 运行时脱敏，避免误遮本标身份。history 命中转 chunk 时先保存局部 raw shadow，再运行时脱敏内容。`history_foreign_names` 用 raw shadow 检测外项目专名，专名清单写入 audit；原始 shadow 不写入 audit、不随函数返回。
7. 候选合并前执行噪声过滤、近似重复去重和词面重排；外项目 history 命中再按“干净命中最低分 × 0.9”封顶，或在没有干净命中时乘 0.85。
8. 最终 merged 结果包含 tender、materials 与至多 3 条 history；`knowledge_prompt_block` 按预算截断并渲染 Prompt。生成阶段还会把 audit 中的外项目专名合并给正文遮罩逻辑，降低生成正文泄漏风险。

## 数据与状态

- 公司知识库数据集仍按 `${company_id}::` 命名空间隔离；tender 使用项目级临时数据集，不写入 history/materials 公司库。
- `raw_history_shadows` 是 `retrieve_dual` 内的局部列表，生命周期只覆盖当次检索；它不写入数据库、不写入审计文件、不返回给调用方。可以持久化的只有专名清单、文档名、分数、命中数等审计元数据。
- `technical_rag_audit` 记录 query、query_plan_source、tender/history/materials 命中数、routes、skip_reason、foreign_names 与 top 来源摘要；这些字段用于覆盖视图与复核，不包含原始外项目正文影子。
- history 内容进入 Prompt 前经过两层保护：检索侧运行时脱敏，以及 Prompt 渲染侧对检测到的外项目专名再遮罩。真机报告仍发现部分 history 文件名带旧客户名，说明对象级匿名尚未完全达成。
- RAGFlow HTTP 客户端在 [ragflow_client.py](../../backend/bid-core/icg/infra/ragflow_client.py) 第 340～345 行使用 `trust_env=False`，避免系统代理/VPN 劫持内网请求；本卡没有引入公网外部服务，也没有改变涉密项目强制本地模型边界。
- 近似重复去重使用“数据集类型 + 去空白正文前 160 字”签名，按输入顺序保留第一条。上游 `KnowledgeBaseService.search` 已按分数降序返回，因此通常表现为高分优先，但函数本身不重新排序；签名使用的是业务数据集类型而不是物理 dataset_id，且 materials/products/manuals/fault_cases 在渲染口径上会归并为 materials，因此不能把它夸大为完整语义级相似去重或严格的跨物理子库保护。

## 关键判断与异常

- 停用词分两类：多字程序性套话可做子串切除；“服务/系统/项目”等泛化短词只做精确剔除，避免误伤“服务器/系统巡检/项目名称”等复合词。
- 数字时间词先作为高信号词保留，再从中文短语中剥离，避免生成“小时现场值守”这类度量残片；端部虚字迭代修剪只处理碎片边缘，不按字数硬截词条。
- TOC 判断依据制表符页码、点线页码和章标题密度；标题壳只在短文本内识别，带实质措施/证据内容的短句不应被误删。
- history 排他安全底线在应用侧执行：`reusability=not_reusable` 或 `content_role=buyer_requirement` 的命中直接丢弃，负分命中也直接丢弃，不依赖 RAGFlow 1.0 的负向 metadata 算子。
- 外项目命中不删除，因为历史标书本来就是“写法参考”；正确行为是降权、脱敏、标注仅供参考，而不是把命中有意清零。
- materials 的 0.25 重试只发生一次，且只针对本次 query；它不是默认阈值变更，也不影响 history 阈值。
- 子库“尚未同步文档”只是该 route 的局部状态，不提升为顶层 `skip_reason` 去掩盖其他分路的正常命中。
- fault_cases 只对故障/应急/预案类章节启用，并有全书一次性配额；这不是本轮真机可验证收益，因为真机 fault_cases 库为空。

## 验证与限制

- 2026-11-30 复跑：`PYTHONIOENCODING=utf-8 .venv/Scripts/python.exe -m pytest tests/backend/test_iss064_workflow_qc_rag_writing.py tests/backend/test_technical_rag.py -q -p no:cacheprovider`，结果 27 passed、1 个 StarletteDeprecationWarning、0 failed。
- 直接相关单测包括：[test_rag_keyword_extraction_and_query_are_denoised](../../tests/backend/test_iss064_workflow_qc_rag_writing.py) 第 83 行、[test_rag_noise_filters_dedupe_positive_demote_and_rerank](../../tests/backend/test_iss064_workflow_qc_rag_writing.py) 第 93 行、[test_materials_zero_hit_adaptive_threshold_retry_matches_real_client_semantics](../../tests/backend/test_iss064_workflow_qc_rag_writing.py) 第 313 行，以及 [test_history_reference_drops_foreign_names_and_keeps_hits](../../tests/backend/test_technical_rag.py) 第 486 行。
- 真机报告的关键数字必须按原文理解：Query 平均长度第二轮下降 35.3%（第一轮 47.7%，差异原因与碎片卫生口径变化有关）；tender/history/materials 调优后有效命中均 8/8；history 最终合并负分样本 0/8；外项目专名正文残留 0/22；history 宽口径 raw 噪声 32.4%→35.2%，窄口径碎片/TOC 16.4%→14.8%；materials 0.25 重试机制触发但没有稳定救回样本。
- 44.5% 碎片块基线因旧 raw chunk 快照不完整无法同分母复算；报告只保留该既定基线与可复核的重放口径，不伪造复算。
- 未覆盖/限制：未执行正文生成、Prompt 最终渲染人工审读、两卷导出或端到端质量评分；样本只有 1 个真实项目、1 个租户、8 条条款；products/manuals/fault_cases 为空；profile 与 tender parser 参数需要重建索引或新摄入后才能单独评估。
- 总体解释：本实现提高了候选清洁度、安全性与 materials 零命中重试可靠性，但真机证据不支持“检索相关性全面提升”的结论。解释只对应当前未提交工作区实现。
