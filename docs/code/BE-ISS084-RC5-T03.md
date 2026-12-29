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


2026-12-30 PR #93 评审收口：Devin Review 三项收口：物理显性服务锚点先完成层级判断再区分结构标题与独立短条款；与当前原文位置及实际矩阵条件豁免同时匹配的驻场义务保留审计状态，不伪造有效义务。 验证记录见 [RC5 验证](../testing/iss084-rc5-field-verification.md)，状态仍 in-review。

2026-12-30 PR #93 第二批评审修复：独立质保等无编号来源义务与其续行作为物理边界，防止前一驻场豁免段吞入；识别“需”动作而非“需求/需方”等名词，父级有独立职责时保留自身矩阵条款。 来源组合 100/100 通过，额外嵌套边界 1/1，仍 in-review。详见 [RC5 离线验证](../testing/iss084-rc5-field-verification.md)。
