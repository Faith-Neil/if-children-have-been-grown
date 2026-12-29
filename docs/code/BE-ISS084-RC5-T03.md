# BE-ISS084-RC5-T03 代码说明：来源清册与显性需求锚点

- Issue：[ISSUE-084](../../issues/ISSUE-084.md)
- 交付：[交付记录](../delivery/BE-ISS084-RC5-T03.md)
- 验证：[离线记录](../testing/iss084-rc5-field-verification.md)

## 调用顺序及职责
从有效解析页构建 exact file/page/line/span/quote/hash，源编号表/清单、独立强制义务、矩阵及 digest 链接；防止结构标题和选择性句误作强制条款，保留不同物理行，阻止近似合并吞掉独立源义务。来源无法回溯时标 unresolved。

## 实际变更入口
- `backend/bid-core/icg/domain/technical_source_map.py`
- `backend/bid-core/icg/domain/technical_clause_extract.py`
- `backend/bid-core/icg/domain/technical_clause_cleaning.py`
- `backend/bid-core/icg/domain/technical_digest.py`
- `backend/bid-core/icg/domain/parse_postprocess.py`
- `backend/bid-core/icg/domain/form_template_extract.py`

## 验证与限制
来源清册新增合成回归含实际 DOCX upload/parse/workspace；定向 form 62/62、受影响 API/grounding 63/63（阶段数据，完整集成另见 QA）。
同源旧版本受保护的重新解析尚不自动启用；现有解析重建矩阵路径需先设计事务化留存，真实四样本 gold 仍待。
