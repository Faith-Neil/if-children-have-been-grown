# BE-ISS078-T01 代码说明

| 状态 | in-review |
|---|---|
| 关联 | [ISSUE-078](../../issues/ISSUE-078.md) |

## 代码路径

- `backend/bid-core/icg/domain/technical_clause_cleaning.py`：扩展目录残行模式并把 `toc_line` 纳入硬残片信号；`score_point=True` 的无分值评分要点与带分值评分行一样享受评分要点清洗豁免。
- `backend/bid-core/icg/domain/technical_chapter_tree.py`：规则兜底目录对高密度同主题挂载做叶子聚合，防止逐条款碎片化。
- `backend/bid-core/icg/domain/tender_remote.py`：HTML 表格扁平化保留表间空行边界。
- `backend/bid-core/icg/domain/tender_identity.py`：表单字段标签黑名单、邻格标签拒收和纵向表头/值行读取；纵向表头只接受裸标签，行内键值不覆盖，取值前校验列形；允许右侧空尾格裁短，空行终止跨表扫描，显式行内身份优先，拒绝过宽或裸字段标签错位的值行。
- `backend/bid-core/icg/domain/technical_model_extract.py`：
  - 每个评分项输出一条带总分的 representative scoring row；仅能在同页证据中有序定位的有效 `points` 另作 `score_point=True` 的无分值可挂载行，`scoring_count` 只统计带分值行，已核验 `criteria` 不拼接 points；
  - 说明性要点、客观业绩/报价项和具备证书、人数、年限等客观证据的人员加分项拒绝进入技术评分矩阵；
  - 截断块一层对半拆分重试，第二半继承最近页锚、活跃表头和中点重叠；成功路径合并首轮 salvage 与两半结果。每轮调用均读取 `finish_reason`，任一半 length 即不得清除降质；带分值代表行与同前缀无分值要点不做前缀吞并；不同 `score_item` 的同文本代表行/子要点也不跨项合并。合并或构造后只要存在有效 score，即作为代表行并强制 `score_point=False`。
- `backend/bid-core/icg/domain/scoring_table.py`：评分行归一化、说明行/客观项过滤、`分贝`排除；quote 精确匹配失败后增加有序高覆盖 OCR 近似定位；分区总分不作为评分项分值证据。
- `backend/bid-core/icg/domain/technical_digest.py`：`score_point=True` 的无分值业务要点进入父评分项同一 S 组；跳过父表格 quote 的名称/分值/细则回填并清除纯要点历史污染分值；带有效 score 的合并行按代表行保留总分，`scoring_criteria` 只跳过无分值要点。
- `backend/bid-core/icg/domain/technical_clause_extract.py`：状态机先执行同行名称列回退再做残片过滤，合法两字评分项保留；跨源、同页、同分值/一方无分值且 quote 位置一致时才允许宽松归并；`score_point` 元数据贯穿合并与 requirement row。
- `tests/backend/test_iss078_parse_granularity.py`：合成跨行业回归，覆盖两轮 Review 缺陷、OCR 近似核验、客观项过滤、points 溯源、score_point 分值隔离、纵向身份表头与截断上下文。

未触碰冻结面文件，未新增外部依赖，未修改 `openai_model.py`（本轮复查确认观测字段已在应用层透传；修复重点是重试过程不覆盖这些字段）。
