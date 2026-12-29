# BE-ISS084-RC4-T03：来源评分清册、三分流与形式要求代码说明

关联 [ISSUE-084](../../issues/ISSUE-084.md)、[交付](../delivery/BE-ISS084-RC4-T03.md)、[验证](../testing/iss084-rc4-t03-verification.md)。

## 入口与数据流

核心模块：scoring_table / technical_clause_extract / technical_model_extract / parse_postprocess / technical_digest / tender_orchestrator / form_template_extract。

全卷物理来源清册区分技术、商务、价格评分与物理分册；无坐标老数据同父项仅计一次分值，独立源行保留，普通技术义务与评分同源证据不重复主责。声明/观察分值/未抽行/冲突审计；失败目录仍保存摘要，恢复模型核对源页且遍历窗口；报价不进技术写作。形式角色与必需性有来源。

## 局限

开发 105 项受影响测试通过、新增合成源行等正反例；真实 PDF/OCR 与人类逐页原表标注仍待核。

## 二轮审查补充

同名源评分行必须物理 row/cell 或唯一可核实源摘录匹配；不重复计分。 见 [二轮验证](../testing/iss084-rc4-review-repair-verification.md)。

第三轮评审：评分 block 明确开启和结束词一致，技术/验收标题阻断恢复，跨页有效评分仍保留。 [验证记录](../testing/iss084-rc4-review-repair-verification.md)。
