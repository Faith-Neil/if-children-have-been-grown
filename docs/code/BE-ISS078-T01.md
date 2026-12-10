# BE-ISS078-T01 代码说明

| 状态 | in-review |
|---|---|
| 关联 | [ISSUE-078](../../issues/ISSUE-078.md) |

## 代码路径

- `backend/bid-core/icg/domain/technical_clause_cleaning.py`：扩展目录残行模式并把 `toc_line` 纳入硬残片信号，多来源条款不再豁免目录行。
- `backend/bid-core/icg/domain/technical_chapter_tree.py`：规则兜底目录对高密度同主题挂载做叶子聚合，防止逐条款碎片化。
- `backend/bid-core/icg/domain/tender_identity.py`：新增表单字段标签黑名单、邻格标签拒收和纵向表头/值行读取。
- `backend/bid-core/icg/domain/technical_model_extract.py`：评分项单一代表行、说明/客观项拒收、断行短名归并、截断块一层对半拆分重试。
- `backend/bid-core/icg/domain/scoring_table.py`：评分行归一化、说明行/客观项过滤、`分贝`排除。
- `backend/bid-core/icg/domain/technical_clause_extract.py`：响应拆点不再重复承载评分，状态机残缺短名优先结合上一行补全、补不出则过滤，评分项短名前缀归并，`分贝`排除。
- `tests/backend/test_iss078_parse_granularity.py`：合成跨行业回归。

未触碰冻结面文件，未新增外部依赖。
