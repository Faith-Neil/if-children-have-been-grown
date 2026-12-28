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


def test_long_ocr_row_retains_a_second_independent_score():
    from icg.domain.technical_clause_extract import extract_scoring_rows

    criteria = "按评审细则核验巡检计划的完整性和可执行性。" * 24 + "完整提供应急联络清单（3分），一般（1分）"
    page = f"|评分因素|评分标准|\n|巡检方案（4分）|{criteria}|应急预案（5分）|按预案可执行性评分|"
    rows = extract_scoring_rows([page])
    assert [(row.text, row.extra["score"]) for row in rows] == [
        ("巡检方案", 4), ("应急预案", 5)
    ]
    assert rows[1].extra["criteria"] == "按预案可执行性评分"


def test_same_physical_row_keeps_model_volume_when_rule_volume_is_defaulted():
    from icg.domain.technical_clause_extract import apply_technical_extract

    quote = "|人员服务组织（4分）|按服务团队证明材料评分|"
    page = "|评分因素|评分标准|\n" + quote
    extracted = _extract_scoring_rows_state_machine([page])
    assert len(extracted) == 1
    assert extracted[0].extra["volume_defaulted"] is True
    assert extracted[0].extra["volume"] == "technical"

    workflow = {"requirements": {}, "files": {}}
    payload = {"items": [{
        "text": "人员服务组织", "score_item": "人员服务组织", "kind": "scoring",
        "score": 4, "page": 1, "quote": quote, "volume": "business",
    }]}
    apply_technical_extract(workflow, "synthetic", [page], set(), model_payload=payload)
    rows = [row for row in workflow["requirements"].values() if row.get("score_item") == "人员服务组织"]
    assert len(rows) == 1
    assert rows[0]["volume"] == "business"


def test_explicit_technical_section_overrides_same_row_model_misclassification():
    from icg.domain.technical_clause_extract import apply_technical_extract

    quote = "|人员服务组织（4分）|按服务团队证明材料评分|"
    page = "评分表\n技术部分（4分）\n|评分因素|评分标准|\n" + quote
    extracted = _extract_scoring_rows_state_machine([page])
    assert len(extracted) == 1
    assert extracted[0].extra["volume_defaulted"] is False
    assert extracted[0].extra["volume"] == "technical"

    workflow = {"requirements": {}, "files": {}}
    payload = {"items": [{
        "text": "人员服务组织", "score_item": "人员服务组织", "kind": "scoring",
        "score": 4, "page": 1, "quote": quote, "volume": "business",
    }]}
    apply_technical_extract(workflow, "synthetic", [page], set(), model_payload=payload)
    rows = [row for row in workflow["requirements"].values() if row.get("score_item") == "人员服务组织"]
    assert len(rows) == 1
    assert rows[0]["volume"] == "technical"


def test_long_ocr_row_does_not_split_full_score_condition_cell():
    from icg.domain.technical_clause_extract import extract_scoring_rows

    criteria = "完整提供巡检计划（4分），一般（1分）。" + "按评审细则核验巡检计划的完整性和可执行性。" * 24
    page = f"|评分因素|评分标准|\n|巡检方案（4分）|{criteria}|"
    rows = extract_scoring_rows([page])
    assert [(row.text, row.extra["score"]) for row in rows] == [("巡检方案", 4)]
    assert "完整提供巡检计划（4分）" in rows[0].extra["criteria"]


def test_long_ocr_pair_keeps_primary_and_secondary_standards_separate():
    from icg.domain.technical_clause_extract import extract_scoring_rows

    criteria = "结合业务响应要求评估应急机制。" * 32
    page = f"|评分因素|评分标准|\n|巡检方案（4分）|完整提供巡检计划（4分），一般（1分）|应急预案（5分）|{criteria}|"
    rows = extract_scoring_rows([page])
    assert [(row.text, row.extra["score"]) for row in rows] == [("巡检方案", 4), ("应急预案", 5)]
    assert rows[0].extra["criteria"] == "完整提供巡检计划（4分），一般（1分）"
    assert rows[1].extra["criteria"] == criteria[:400]


def test_long_ocr_rows_with_remark_column_use_header_width_and_roles():
    from icg.domain.technical_clause_extract import extract_scoring_rows

    first = "完整提供巡检计划（4分），一般（1分）"
    second = "结合业务响应要求评估应急机制。" * 32
    page = f"|评分因素|评分标准|备注|\n|巡检方案（4分）|{first}|无|应急预案（5分）|{second}|无|"
    rows = extract_scoring_rows([page])
    assert [(row.text, row.extra["score"]) for row in rows] == [("巡检方案", 4), ("应急预案", 5)]
    assert rows[0].extra["criteria"] == first
    assert rows[1].extra["criteria"] == second[:400]


def test_short_ocr_rows_with_remark_column_and_score_bearing_remarks():
    from icg.domain.technical_clause_extract import extract_scoring_rows

    first = "完整提供巡检计划（4分），一般（1分）"
    second = "核验应急演练内容"
    page = f"|编号|评分因素|评分标准|备注|\n|1|巡检方案（4分）|{first}|提供原件（2分）|2|应急预案（5分）|{second}|无|"
    rows = extract_scoring_rows([page])
    assert [(row.text, row.extra["score"]) for row in rows] == [("巡检方案", 4), ("应急预案", 5)]
    assert rows[0].extra["criteria"] == first
    assert rows[1].extra["criteria"] == second


def test_long_ocr_standard_and_remark_award_conditions_are_not_factors():
    from icg.domain.technical_clause_extract import extract_scoring_rows

    criteria = "完整提供巡检计划（4分），一般（1分）"
    remark = "提供原件（2分）。" + "补充核验附件完整性和有效性。" * 36
    page = f"|评分因素|评分标准|备注|\n|巡检方案（4分）|{criteria}|{remark}|"
    rows = extract_scoring_rows([page])
    assert [(row.text, row.extra["score"]) for row in rows] == [("巡检方案", 4)]
    assert rows[0].extra["criteria"] == criteria


def test_long_ocr_missing_primary_standard_keeps_factor_and_next_row():
    from icg.domain.technical_clause_extract import extract_scoring_rows

    remark = "须提供承诺函，否则不得分。" + "补充核验附件完整性和有效性。" * 32
    # OCR omitted the standard cell entirely, including its closing delimiter.
    page = f"|评分因素|备注|评分标准|\n|巡检方案（4分）|{remark}\n|应急预案（5分）|无|核验演练记录|"
    rows = extract_scoring_rows([page])
    assert [(row.text, row.extra["score"]) for row in rows] == [("巡检方案", 4), ("应急预案", 5)]
    assert rows[0].extra["criteria"] == ""
    assert rows[1].extra["criteria"] == "核验演练记录"


def test_long_ocr_blank_primary_standard_does_not_use_remark_as_criteria():
    from icg.domain.technical_clause_extract import extract_scoring_rows

    remark = "须提供承诺函，否则不得分。" + "补充核验附件完整性和有效性。" * 32
    page = f"|评分因素|备注|评分标准|\n|巡检方案（4分）|{remark}||"
    rows = extract_scoring_rows([page])
    assert [(row.text, row.extra["score"]) for row in rows] == [("巡检方案", 4)]
    assert rows[0].extra["criteria"] == ""


def test_ocr_repeated_last_factor_kept_if_standard_missing():
    from icg.domain.technical_clause_extract import extract_scoring_rows

    page = "|评分因素|备注|评分标准|\n|巡检方案（4分）|无|核验巡检记录|应急预案（5分）|须提供承诺函"
    rows = extract_scoring_rows([page])
    assert [(row.text, row.extra["score"]) for row in rows] == [("巡检方案", 4), ("应急预案", 5)]
    assert rows[0].extra["criteria"] == "核验巡检记录"
    assert rows[1].extra["criteria"] == ""


def test_short_ocr_missing_primary_standard_does_not_borrow_remark():
    from icg.domain.technical_clause_extract import extract_scoring_rows

    page = "|评分因素|备注|评分标准|\n|巡检方案（4分）|须提供承诺函"
    rows = extract_scoring_rows([page])
    assert [(row.text, row.extra["score"]) for row in rows] == [("巡检方案", 4)]
    assert rows[0].extra["criteria"] == ""
