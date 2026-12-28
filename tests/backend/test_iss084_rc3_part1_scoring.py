from icg.domain.form_template_extract import _title_or_heading, detect_letter_structure
from icg.domain.technical_clause_extract import _extract_scoring_rows_state_machine


def test_embedded_scores_keep_merged_section_and_classify_price():
    criteria = "综合评价岗位配置与实际履约能力。" * 32 + "最高得4分。"
    page = f"""|条款号|评分因素|评分标准|
|2.2.4(1)|技术部分（30分）|运维系统理解（4分）|按完整程度评分|
|||方案完整性（14分）|按方案质量评分|
|||服务承诺（5分）|按承诺内容评分|
|||服务质量保证措施（7分）|按措施实用性评分|
|2.2.4(2)|商务部分（10分）|人员配置实力（4分）|{criteria}|
|||类似业绩（6分）|按照有效业绩计分|
|2.2.4(3)||投标总报价（60分）|按报价计算|
"""
    rows = _extract_scoring_rows_state_machine([page])
    assert [(row.text, row.extra["volume"], row.extra["score"]) for row in rows] == [
        ("运维系统理解", "technical", 4),
        ("方案完整性", "technical", 14),
        ("服务承诺", "technical", 5),
        ("服务质量保证措施", "technical", 7),
        ("人员配置实力", "business", 4),
        ("类似业绩", "business", 6),
        ("投标总报价", "price", 60),
    ]


def test_template_title_rejects_fields_and_credential_is_not_letter():
    units = [
        {"kind": "text", "lines": ["技术偏离表", "日期"]},
        {"kind": "table", "title": "1.2.3"},
    ]
    assert _title_or_heading(units, 1) == "技术偏离表"
    assert not detect_letter_structure("营业执照\n致：采购人\n投标人盖章：")["is_letter"]


def test_distinct_physical_scoring_rows_can_share_a_label():
    rows = _extract_scoring_rows_state_machine([
        "|条款号|评分因素|评分标准|\n"
        "|2.2.4(1)|技术部分（4分）|团队配置（4分）|评估方案职责|\n"
        "|2.2.4(2)|商务部分（4分）|团队配置（4分）|评估证明材料|\n"
    ])
    assert [row.extra["volume"] for row in rows] == ["technical", "business"]
    assert rows[0].extra["scoring_physical_row"] != rows[1].extra["scoring_physical_row"]
