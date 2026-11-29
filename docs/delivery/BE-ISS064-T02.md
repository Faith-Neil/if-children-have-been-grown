为什么有这个文件：记录 BE-ISS064-T02 RAGFlow 检索全链调优的实际改动、聚焦测试与真机前后对比证据，并保留“部分有效而非全面提升”的诚实结论。

它解决什么问题：防止把假服务绿灯、相似度表象或单点命中改善写成检索相关性已全面提升，也防止遗漏外项目专名、脱敏与内网零外泄边界。

# BE-ISS064-T02：RAGFlow 检索全链调优与真机实证交付

| 项 | 内容 |
|---|---|
| 状态 | in-review；QA 签署、PD 产品验收、主 Agent 确认与人类 PM 核准前不标 done |
| Issue | [ISSUE-064](../../issues/ISSUE-064.md) |
| 任务卡 | [BE-ISS064-T02](../tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t02) |
| 代码说明 | [BE-ISS064-T02 代码解释](../code/BE-ISS064-T02.md) |
| 真机对比报告 | [ISSUE-064 RAGFlow 检索调优真机前后对比](../testing/iss064-ragflow-retrieval-tuning-2026-11-30.md) |

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS064-T02 |
| 代码解释 | [BE-ISS064-T02 代码解释](../code/BE-ISS064-T02.md) |
| 验收 | 2026-11-30 复跑 `PYTHONIOENCODING=utf-8 .venv/Scripts/python.exe -m pytest tests/backend/test_iss064_workflow_qc_rag_writing.py tests/backend/test_technical_rag.py -q -p no:cacheprovider`：27 passed、1 个 StarletteDeprecationWarning、0 failed。真机报告登记了真实 MySQL 3407 与真实 RAGFlow 的 8 条款两轮对照：tender/history/materials 调优后有效命中均为 8/8，history 最终合并负分样本 0/8，外项目专名正文残留 0/22，materials 0.25 自适应重试真实触发；但 Query 碎片未清零、raw 噪声未根治、tender 相关性不稳定。结论只能是安全性、候选清洁度与 materials 零命中重试机制的改进，不能写成检索相关性全面提升。 |
| 项目进度 | ISSUE-064 八张卡均为 in-review；本交付只是复核材料，不代表 QA/PD/PM 已签署。真机报告自身建议 QA 对 BE-ISS064-T02 只给部分通过；正式 QA/PD 结论仍待 QA-ISS064-T08 与产品验收。 |
<!-- task-delivery:end -->

## 关联与状态

- 日期、里程碑、Issue、任务卡：2026-11-30；无里程碑变更；[ISSUE-064](../../issues/ISSUE-064.md)；[BE-ISS064-T02 任务卡](../tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t02)。
- 分支、提交、PR：分支 `feat/iss-064-workflow-qc-rag-writing`；被说明的实现是相对于 PR #59 合入基线 `4bf1a568dc9b32ead7ed0673225a50ab0c527204` 的未提交工作区改动；本轮未创建提交、未创建 PR。
- 本地验收状态：聚焦后端测试 27 passed；真机检索链已有 [对比报告](../testing/iss064-ragflow-retrieval-tuning-2026-11-30.md)，但未执行正文生成、Prompt 最终渲染人工审读、两卷导出或模型端到端质量评分。
- 合入 / 发布状态：未合入、未发布。

## 完成内容与变更文件

1. **Query 降噪与碎片卫生**。[technical_rag.py](../../backend/bid-core/icg/domain/technical_rag.py) 第 54 行新增 `extract_search_keywords`：剔除“甲方/投标人/技术服务方案”等程序性套话，保留 IBM/AIX/Oracle/SLA/ITSS/7×24/5*8/2小时等高信号词；第 38～47 行的端部虚字迭代修剪与泛化单词精确剔除用于减少“内涉/器为/小时现场值守”类碎片。第 103 行 `section_query` 改为用标题与前 3 条挂载要点生成不超过 60 字、去重后的检索词，不把招标原文整句拼进 query。[technical_query_plan.py](../../backend/bid-core/icg/domain/technical_query_plan.py) 第 139～166 行的规则 query plan 也改为围绕关键词核心，不再追加“技术服务方案/操作流程”等套话。
2. **TOC/标题残块识别、过滤与近似重复去重**。[technical_rag.py](../../backend/bid-core/icg/domain/technical_rag.py) 第 118 行 `is_toc_chunk`、第 130 行 `is_heading_stub`、第 140 行 `dedupe_similar_chunks`、第 351 行 `_filter_history_hits` 共同在应用层过滤目录/标题壳并按“数据集类型 + 归一化正文前缀”签名去重；短但有实质措施或证据内容的切片不按标题壳误删。
3. **词面重叠重排且分数不为负**。[technical_rag.py](../../backend/bid-core/icg/domain/technical_rag.py) 第 154 行 `rerank_chunks_by_query` 对命中按 query 关键词重叠小幅加分，对“甲方应向乙方提供/招标代理机构/项目采购流程”等程序性套话降权，并将结果钳制为非负分。
4. **外项目专名正分封顶式降权**。[technical_rag.py](../../backend/bid-core/icg/domain/technical_rag.py) 第 644 行 `_demote_foreign_history`：含外项目专名的 history 命中不删除；有干净命中时封顶到最低干净命中分数的 0.9 倍以下，无干净命中时只做 0.85 乘性轻度降权；最低保持 0.01，不产生负分、不清零。
5. **运行时脱敏与仅内存 raw history shadow**。[technical_rag.py](../../backend/bid-core/icg/domain/technical_rag.py) 第 522～585 行在 history 内容进入后续 Prompt 前执行运行时脱敏；脱敏前的原文影子只保存在本函数局部 `raw_history_shadows` 内存列表中，用于外项目专名检测，审计只写专名清单，不写原文影子。
6. **materials 阈值与零命中自适应重试**。[knowledge_base.py](../../backend/bid-core/icg/domain/knowledge_base.py) 第 177 行把默认相似度阈值调整为 0.35，第 435 行 history 独立阈值保持 0.32；第 963～972 行在 materials 真实执行但零命中（`skip_reason=="zero hits"`）时仅本次以 0.25 重试。初版用 `not result.skipped` 判定导致永不触发的 bug 已修复，因为 [ragflow_client.py](../../backend/bid-core/icg/infra/ragflow_client.py) 第 465 行会把零命中也返回为 `skipped=True, skip_reason="zero hits"`。
7. **切块 profile、tender 临时索引与入库前目录行清理**。[ragflow_pipelines.py](../../backend/bid-core/icg/infra/ragflow_pipelines.py) 第 171～235 行将 history_bid 与 materials profile 调整为 `hierarchy=2`、`chunk_token_cap=900`；[technical_tender_index.py](../../backend/bid-core/icg/domain/technical_tender_index.py) 第 133 行为新建项目级 tender 数据集传 `chunk_token_size=640` 等 parser config，第 215～219 行对 tender 命中过滤 TOC 并按 query 词面重排；[kb_preprocess.py](../../backend/bid-core/icg/domain/kb_preprocess.py) 第 171 行在历史标书 DOCX 入库前剥离 Word 自动目录行；[ragflow_client.py](../../backend/bid-core/icg/infra/ragflow_client.py) 第 504～526 行支持创建数据集时传 `parser_config`。
8. **真机对比证据已登记**。[真机报告](../testing/iss064-ragflow-retrieval-tuning-2026-11-30.md)覆盖 1 个真实项目、1 个租户、8 条条款，说明测量口径、数据集实况、第二轮修复复测、三路命中、外项目专名、materials 自适应重试与限制。报告明确：现有 RAGFlow 文档在调优前已解析入库，profile/tender parser 调整主要影响后续重建或新摄入，不能把本次检索结果全部归因于切块参数。

范围偏差：本卡没有扩大到 products/manuals/fault_cases 的真实覆盖验证；真机环境中这三个子库为空。正文生成、Prompt 最终渲染人工审读、两卷导出与端到端质量评分不在本轮实测范围内。

## 代码解释

详见 [BE-ISS064-T02 代码解释](../code/BE-ISS064-T02.md)：包含入库、Query 构造、三路检索、过滤/去重/重排、外项目专名降权、脱敏影子、materials 降阈与审计数据流。

## 验收结果

| 验收条目 | 执行方式 | 结果与证据 |
|---|---|---|
| 对指定句子抽取 terms 保留 IBM/AIX/Oracle/SLA/7×24，剔除甲方/投标人/技术服务方案；section query 不超过 60 字且不重复拼接 | `test_rag_keyword_extraction_and_query_are_denoised`（[test_iss064_workflow_qc_rag_writing.py](../../tests/backend/test_iss064_workflow_qc_rag_writing.py) 第 83 行）及 `test_section_query_*`（[test_technical_rag.py](../../tests/backend/test_technical_rag.py) 第 25、32 行） | 本地通过。真机第二轮 history route query 平均缩短 35.3%（第一轮曾测 47.7%，差异原因见报告）；但 `每年对项目内`、`应及时对故障`、`内到达用户服务需求地点` 等边缘碎片仍存在，IBM 案 AIX/Power 仍受 60 字预算限制，不能宣称碎片清零或型号保留可靠 |
| 典型 TOC 行与标题壳被识别过滤；短但有实质措施/证据内容的切片不被误删 | `test_rag_noise_filters_dedupe_positive_demote_and_rerank` 第 93 行 | 本地通过：典型 TOC、`二、平台架构概览` 被识别，含“数据库备份核对/巡检记录/归档交付”的短实质句不判标题壳。真机应用层 history 过滤合计 raw/post/drop 为 39/30/9，但 drop 不能全部等同噪声 |
| 同库同内容近似重复块只保留高分/首条；不同数据集或不同内容不误并 | 同一测试第 99～104 行 + 真机报告 | 本地通过：同 history 同内容两条只保留一条，不同内容保留。实现按输入顺序保留首条，上游检索通常已按分数排序；真机最终 merged 三路重复签名为 0。函数本身不再额外排序，且签名使用业务数据集类型而非物理 dataset_id，“不同物理子库不误并”未被该用例直接证明，这一点不得夸大 |
| 词面重叠重排能把含 IBM/AIX/巡检等关键词的实质块排在程序性套话块前；所有分数不为负 | 同一测试第 106～111 行 | 本地通过：含 IBM/AIX/巡检的实质块排前，所有重排分数非负。真机 tender 相关性仍不稳定，不能把单测排序等同于检索相关性全面提升 |
| 含外项目专名的历史命中不被删除，但分数封顶在干净命中之后且保持正分；无干净命中时只轻度降权，不清零 | 代码核对 + 真机报告 + `test_history_reference_drops_foreign_names_and_keeps_hits`（[test_technical_rag.py](../../tests/backend/test_technical_rag.py) 第 486 行） | 本地确认历史命中仍计数且干净命中排前；真机外项目专名检测 24 次，8/8 案例封顶降权通过。无干净命中时实现为 0.85 乘性降权且最低 0.01，不产生负分 |
| 运行时脱敏后进入 Prompt/审计的内容不含原始外项目正文；审计最多记录专名清单与文档名，原始影子不落库 | 单测 + 代码核对 + 真机报告 | 本地通过：Prompt 与正文不抄入甘肃农信/乐山医院等外项目名，本标业主保留。真机最终合并 history 行旧客户完整专名正文残留 0/22；但 history `chunk.name` 文件名仍有 14/22 行带旧客户名，若目标是对象级完全匿名仍需后续改进。raw shadow 只在函数局部内存使用，审计写专名清单而非原文 |
| materials 首次按 0.35 检索，零命中时仅本次自适应重试 0.25；history 阈值不被误改 | `test_materials_zero_hit_adaptive_threshold_retry_matches_real_client_semantics`（[test_iss064_workflow_qc_rag_writing.py](../../tests/backend/test_iss064_workflow_qc_rag_writing.py) 第 313 行）+ 真机报告 | 本地通过：materials 调用阈值为 `[0.35, 0.25]` 且只重试一次，history 不触发该重试。真机 3 个 zero-hit 探针均观察到 `[0.35, 0.25]`；但未找到“0.35 零命中、0.25 有命中”的稳定样本，只能证明机制触发，不能证明救回有效命中 |
| history 与 materials profile 为 `hierarchy=2`、`chunk_token_cap=900`；tender 临时索引过滤 TOC 并按 query 重排 | 代码核对 + 真机报告边界说明 | 已实现；真机报告明确既有文档在调优前已解析入库，本轮不能把检索收益归因于该 profile，需重建索引或新摄入后单独评估 |
| 真机前后对比报告包含 44.5% 碎片块基线、调优后碎片/TOC 占比、有效命中率、零命中率、负例误召与限制；受阻时诚实记录 blocked | [真机对比报告](../testing/iss064-ragflow-retrieval-tuning-2026-11-30.md) | 已登记且诚实保留限制：44.5% 是任务卡既定基线但因旧 raw 快照不完整无法同分母独立复算；调优前 noisy-route 重放 history 宽口径噪声 32.4%、本轮 35.2%，窄口径碎片/TOC 16.4%、本轮 14.8%；tender/history/materials 调优后有效命中 8/8/8，materials 零命中 1/8→0/8，history 最终合并负分样本 0/8 |
| 专属交付、代码说明与测试报告存在，且明确内网零外泄边界未削弱 | 本文、[代码解释](../code/BE-ISS064-T02.md)、真机报告 | 已补齐。RAGFlow 与模型 HTTP 客户端仍使用 `trust_env=False`，数据集仍按 `${company_id}::` 命名空间隔离；未引入公网外部服务。正式 QA/PD/PM 签署未完成 |

## 项目进度

ISSUE-064 的八张卡（BE-ISS064-T01～QA-ISS064-T08）当前均为 in-review。本文补齐 BE-ISS064-T02 的交付与代码说明草稿，但不改变状态，不代表 QA 签署、PD 产品验收或人类 PM 核准。真机报告建议 QA 只给部分通过；后续必须把 Query 边缘碎片/型号预算、外项目名检测过宽、materials 覆盖薄、tender 相关性不稳定列入 QA/PD 复核与后续改进。

## 文档与 Issue 同步

| 对象 | 更新或无影响的理由 |
|---|---|
| PRD | 无影响：本卡不新增产品角色、主流程环节或业务承诺，只改进既有知识检索链的安全性、候选清洁度与零命中恢复机制；检索质量限制不写成 PRD 能力已全面达成 |
| ROADMAP | 无影响：不改变里程碑顺序或发布门禁，属于当前写标主路径质量收口 |
| ARCHITECTURE | 有实现细节影响但未改架构基线：检索 query plan、应用层过滤、profile 与 tender 索引参数发生变化；是否回填 ARCHITECTURE 留待 ISSUE-064 收口统一复核，本文先以代码说明记录真实数据流 |
| Issue 看板/详情 | 部分已同步：[issues/index.md](../../issues/index.md) 已登记 ISSUE-064 为 in-review；[ISSUE-064](../../issues/ISSUE-064.md) 中交付说明与验证记录仍写待补，需在后续治理同步时回填本文、代码说明与真机报告链接 |
| TASK_BOARD / PROJECT_STATUS | 状态已同步：[TASK_BOARD](../TASK_BOARD.md) 与 [PROJECT_STATUS](../PROJECT_STATUS.md) 已登记八卡 in-review；TASK_BOARD 中本卡交付列仍写“待补”，需在后续治理同步时替换为本文链接 |
| DOCUMENT_INDEX | 部分已登记：真机报告已登记为 D-1136；本文与代码说明是新文件，尚需登记 DOCUMENT_INDEX。本次按任务要求未修改治理索引 |

## 风险与后续

- 本轮调优不是检索相关性全面提升：raw RAGFlow top-32 噪声未整体下降，history 宽口径噪声 32.4%→35.2%，优化主要发生在应用层过滤与合并。
- Query 碎片未清零，型号/高信号词仍可能受 60 字预算挤出；需要后续改进预算分配与边缘裁剪规则。
- tender 命中常落通用服务要求、培训或故障段，相关性仍不稳定；不能因 tender 8/8 有命中就判定命中正确。
- materials 只命中同一份产品简介，products/manuals/fault_cases 为空，事实覆盖很薄；0.25 自适应重试只证明触发，未证明在当前库中救回有效命中。
- 44.5% 碎片基线缺少完整旧 raw chunk 快照，不能同分母复算；报告已诚实说明，后续基准评测必须先冻结 raw 快照。
- history 文件名仍可能带旧客户名；若产品要求对象级完全匿名，需要另起改进，不得把本轮 0/22 正文残留写成文件名也已清零。
- 近似重复去重签名按业务数据集类型而非物理 dataset_id 计算，且只按输入顺序保留首条；跨物理子库保护与严格高分优先仍需 QA 增补直接用例。
- profile 与 tender parser 调整需重建索引或新摄入后才能验证收益；本轮真实样本和租户数量有限，不能外推到所有招标类型。
