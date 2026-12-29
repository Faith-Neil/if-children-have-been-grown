"""Synthetic all-volume scoring completeness and physical identity regressions."""
from icg.domain.technical_digest import build_digest, build_scoring_catalog, preflight_scoring_coverage
from icg.domain.technical_clause_extract import extract_scoring_rows
from icg.domain.form_template_extract import extract_form_requirements, extract_formal_deliverables

SCORE_PAGE = """评标办法
技术部分（30分）
| 评分因素 | 分值 | 评分标准 |
| 设备方案 | 14 | 提供设备方案，完整得14分 |
| 质量措施 | 7 | 提供质量控制措施，完整得7分 |
| 人员安排 | 4 | 提供人员计划，完整得4分 |
| 交付方案 | 5 | 提供交付方案，完整得5分 |
商务部分（10分）
| 评分因素 | 分值 | 评分标准 |
| 企业资质 | 4 | 具有资格证书得4分 |
| 类似业绩 | 6 | 提供业绩证明得6分 |
价格部分（60分）
| 评分因素 | 分值 | 评分标准 |
| 投标报价 | 60 | 报价按照评标基准价计算得分 |
总分（100分）"""


def test_all_volume_physical_catalog_and_technical_digest():
    workflow = {"files": {"tender": {"file_role": "tender", "pages": [SCORE_PAGE]},
                          "sample": {"file_role": "attachment", "pages": [SCORE_PAGE]}}, "requirements": {}}
    digest = build_digest(workflow)
    catalog = workflow["scoring_catalog"]
    assert len(catalog) == 7
    assert len({row["id"] for row in catalog}) == 7
    assert all(row["file_id"] == "tender" and row["source"]["scoring_physical_row"]["line"] for row in catalog)
    assert {row["volume"] for row in catalog} == {"technical", "business", "price"}
    price, = [row for row in catalog if row["volume"] == "price"]
    assert (price["score"], price["document_volume"], price["response_mode"]) == (60, "business", "evidentiary")
    assert sum(row["score"] for row in digest["scoring"]) == 30
    assert preflight_scoring_coverage([SCORE_PAGE])["observed_totals"] == {"technical": 30, "business": 10, "price": 60, "all": 100}
    assert not preflight_scoring_coverage([SCORE_PAGE])["incomplete"]


def test_partial_score_not_masked_by_one_technical_hit():
    incomplete = SCORE_PAGE.replace("| 类似业绩 | 6 | 提供业绩证明得6分 |\n", "")
    audit = preflight_scoring_coverage([incomplete])
    assert audit["incomplete"]
    assert {entry["volume"] for entry in audit["score_mismatches"]} == {"business", "all"}
    assert audit["observed_totals"]["technical"] == 30


def test_same_title_and_score_independent_criteria_not_collapsed():
    text = """评标办法
技术部分（8分）
| 评分因素 | 分值 | 评分标准 |
| 安全方案 | 4 | 访问控制措施完整得4分 |
| 安全方案 | 4 | 现场消防措施完整得4分 |
| 安全方案 | 4 | 现场消防措施完整得4分 |"""
    workflow = {"files": {"f": {"pages": [text]}}, "requirements": {}}
    catalog = build_scoring_catalog(workflow)
    assert len(catalog) == 2
    assert len({row["id"] for row in catalog}) == 2
    assert sum(row["score"] for row in catalog) == 8
    assert {row["criteria"] for row in catalog} == {"访问控制措施完整得4分", "现场消防措施完整得4分"}


def test_optional_report_is_not_mandatory_form():
    assert extract_formal_deliverables("供应商可以提供第三方检测报告。") == []
    assert extract_formal_deliverables("供应商必须提供第三方检测报告。")


def test_matrix_entry_uses_same_physical_catalog_and_rejects_price_mount():
    from icg.domain.technical_clause_extract import apply_technical_extract

    workflow = {"files": {"f": {"file_role": "tender", "pages": [SCORE_PAGE]}}, "requirements": {}}
    apply_technical_extract(workflow, "f", [SCORE_PAGE], set())
    price, = [row for row in workflow["requirements"].values() if row.get("score_item") == "投标报价"]
    assert (price["volume"], price["category"], price["scoring_volume"]) == ("business", "business", "price")
    assert len(workflow["scoring_catalog"]) == 7
    assert not workflow["scoring_extract_missing"]
    assert all(row["requirement_ids"] for row in workflow["scoring_catalog"])
    score_row = next(row for row in workflow["requirements"].values() if row.get("score_item") == "质量措施")
    score_row["status"] = "rejected"
    digest = build_digest(workflow)
    assert not any(group["item"] == "质量措施" for group in digest["scoring"])
    rejected = next(row for row in workflow["scoring_catalog"] if row["item"] == "质量措施")
    assert rejected["excluded_from_digest"] is True


def test_same_label_matrix_keeps_two_physical_requirements():
    from icg.domain.technical_clause_extract import apply_technical_extract

    page = """评标办法
技术部分（8分）
| 评分因素 | 分值 | 评分标准 |
| 安全方案 | 4 | 访问控制措施完整得4分 |
| 安全方案 | 4 | 现场消防措施完整得4分 |"""
    workflow = {"files": {"f": {"pages": [page]}}, "requirements": {}}
    apply_technical_extract(workflow, "f", [page], set())
    digest = build_digest(workflow)
    assert len(workflow["scoring_catalog"]) == len(digest["scoring"]) == 2
    assert all(row["item"] == "安全方案" and len(row["requirement_ids"]) == 1 for row in workflow["scoring_catalog"])
    assert len({row["source_span_id"] for row in digest["scoring"]}) == 2


def test_exact_repeated_physical_rows_without_total_require_review():
    page = """评标办法
| 评分因素 | 分值 | 评分标准 |
| 安全方案 | 4 | 访问控制措施完整得4分 |
| 安全方案 | 4 | 访问控制措施完整得4分 |"""
    audit = preflight_scoring_coverage([page])
    assert audit["incomplete"]
    assert any(row.get("reason") == "ambiguous_duplicate_physical_rows" for row in audit["unresolved_rows"])


def test_all_volume_fallback_reaches_late_signal_pages():
    from icg.domain.scoring_table import extract_scoring_with_model
    import json

    class Model:
        is_real_model = True
        is_local = True
        base_url = ""

        def __init__(self):
            self.calls = []

        def suggest(self, system, user, **kwargs):
            self.calls.append(user)
            if "末页评分项" not in user:
                return '{"scoring":[]}'
            return json.dumps({"scoring": [{"item": "末页评分项", "score": 5, "criteria": "",
                "quote": "末页评分项（5分）", "page": 4}]}, ensure_ascii=False)

    pages = ["评标办法\n" + "说明文字。" * 3000, "普通说明", "普通说明", "评标办法\n末页评分项（5分）"]
    model = Model()
    result = extract_scoring_with_model(pages, [1, 4], model, all_volumes=True)
    assert result["windows_attempted"] > 1
    assert any(item["item"] == "末页评分项" and item["page"] == 4 for item in result["items"])
    assert not result["truncated"]


def test_unresolved_same_name_score_row_is_not_hidden_by_first_scored_row():
    from icg.domain.technical_clause_extract import apply_technical_extract

    page = """评标办法
| 评分因素 | 分值 | 评分标准 |
| 安全方案 | 4 | 访问控制措施 |
| 安全方案 | | 现场消防措施 |"""
    audit = preflight_scoring_coverage([page])
    assert audit["declared_totals"] == []
    assert audit["observed_totals"]["technical"] == 4
    assert audit["incomplete"]
    missing, = audit["unresolved_rows"]
    assert missing["line"] == 4 and missing["cell"] == 0
    workflow = {"files": {"f": {"file_role": "tender", "pages": [page]}}, "requirements": {}}
    apply_technical_extract(workflow, "f", [page], set())
    assert workflow["scoring_extract_missing"] is True
    assert workflow["scoring_catalog_audit"]["files"]["f"]["unresolved_rows"][0]["line"] == 4
    assert len(workflow["scoring_catalog"]) == 1


def test_adjacent_score_continuation_resolves_exact_same_name_physical_row_once():
    from icg.domain.technical_clause_extract import apply_technical_extract

    page = """评标办法
| 评分因素 | 分值 | 评分标准 |
| 安全方案 | 4 | 访问控制措施 |
| 安全方案 | | 现场消防措施 |
分值：5分"""
    workflow = {"files": {"f": {"file_role": "tender", "pages": [page]}}, "requirements": {}}
    apply_technical_extract(workflow, "f", [page], set(), scoring_fallback={"items": [{
        "item": "安全方案", "score": 5, "criteria": "现场消防措施",
        "quote": "安全方案 | | 现场消防措施", "page": 1,
    }]})
    audit = workflow["scoring_catalog_audit"]["files"]["f"]
    assert not audit["incomplete"] and audit["observed_totals"]["technical"] == 9
    catalog = workflow["scoring_catalog"]
    assert [(row["item"], row["score"]) for row in catalog] == [("安全方案", 4), ("安全方案", 5)]
    assert {row["source"]["scoring_physical_row"]["line"] for row in catalog} == {3, 4}


def test_headerless_scoring_recovery_requires_explicit_scoring_context_and_score_columns():
    from icg.domain.scoring_table import parse_scoring_tables

    row = "1 | 运维措施，合计8分 内容完整得8分。 | 8分 | 100分"
    rows, _ = parse_scoring_tables(["评标办法\n" + row], include_non_mountable=True)
    assert [(score.item, score.score) for score in rows] == [("运维措施", 8)]
    assert rows[0].physical_row["line"] == 2
    rows, _ = parse_scoring_tables(["技术要求\n" + row], include_non_mountable=True)
    assert not rows
    rows, _ = parse_scoring_tables(["评标办法\n" + row.replace("8分 | 100分", "8 | 100")], include_non_mountable=True)
    assert not rows


def test_headerless_scoring_scope_ends_at_plain_and_markdown_non_scoring_headings():
    from icg.domain.scoring_table import parse_scoring_tables
    from icg.domain.technical_clause_extract import apply_technical_extract

    headings = [
        "技术要求", "## 技术要求", "服务验收", "### 服务验收标准",
        "第二章 合同条款", "## 工作安排",
    ]
    scored = "1 | 运维措施，合计8分 内容完整得8分。 | 8分 | 100分"
    checklist = "1 | 故障恢复 | 15分 | 30分"
    for heading in headings:
        # Identical row geometry and point-looking units alone do not make
        # durations in a non-scoring checklist into review scores.
        page = "\n".join(["评标办法", scored, heading, checklist])
        rows, _ = parse_scoring_tables([page], include_non_mountable=True)
        assert [(row.item, row.score) for row in rows] == [("运维措施", 8)], heading
        audit = preflight_scoring_coverage([page])
        assert audit["observed_totals"]["technical"] == 8 and not audit["incomplete"], heading
        workflow = {"files": {"f": {"file_role": "tender", "pages": [page]}}, "requirements": {}}
        apply_technical_extract(workflow, "f", [page], set())
        assert [(row["item"], row["score"]) for row in workflow["scoring_catalog"]] == [("运维措施", 8)], heading
        assert all(row.get("score_item") != "故障恢复" for row in workflow["requirements"].values()), heading


def test_headerless_scoring_scope_survives_page_continuation_and_reopens_only_on_scoring_heading():
    from icg.domain.scoring_table import parse_scoring_tables
    from icg.domain.technical_clause_extract import apply_technical_extract

    pages = [
        "## 评标办法\n1 | 运维措施，合计8分 内容完整得8分。 | 8分 | 100分",
        "第 2 页\n2 | 应急方案 | 7分 | 100分\n## 服务验收\n1 | 故障恢复 | 15分 | 30分",
        "第 3 页\n2 | 到场响应 | 5分 | 20分",
        "## 技术评分表\n1 | 培训方案 | 5分 | 100分",
    ]
    expected = [("运维措施", 8, 1), ("应急方案", 7, 2), ("培训方案", 5, 4)]
    rows, _ = parse_scoring_tables(pages, include_non_mountable=True)
    assert [(row.item, row.score, row.page) for row in rows] == expected
    audit = preflight_scoring_coverage(pages)
    assert audit["observed_totals"]["technical"] == 20 and not audit["incomplete"]
    workflow = {"files": {"f": {"file_role": "tender", "pages": pages}}, "requirements": {}}
    apply_technical_extract(workflow, "f", pages, set())
    assert [(row["item"], row["score"], row["page"]) for row in workflow["scoring_catalog"]] == expected
    assert all(row.get("score_item") not in {"故障恢复", "到场响应"} for row in workflow["requirements"].values())


def test_all_recognized_scoring_heading_variants_open_headerless_scope_and_signal():
    from icg.domain.scoring_table import parse_scoring_tables
    from icg.domain.technical_clause_extract import apply_technical_extract

    for title in ("评分办法", "评价办法", "评审细则"):
        for heading in (title, "## " + title):
            pages = [
                "评标办法\n1 | 服务方案 | 4分 | 100分",
                heading + "\n2 | 应急方案 | 6分 | 100分",
                "3 | 培训安排 | 5分 | 100分\n服务验收\n1 | 故障恢复 | 15分 | 30分",
            ]
            expected = [("服务方案", 4), ("应急方案", 6), ("培训安排", 5)]
            rows, _ = parse_scoring_tables(pages, include_non_mountable=True)
            assert [(row.item, row.score) for row in rows] == expected, heading
            audit = preflight_scoring_coverage(pages)
            assert audit["observed_totals"]["technical"] == 15 and not audit["incomplete"], heading
            assert 2 in audit["signal_pages"], heading
            workflow = {"files": {"f": {"file_role": "tender", "pages": pages}}, "requirements": {}}
            apply_technical_extract(workflow, "f", pages, set())
            assert [(row["item"], row["score"]) for row in workflow["scoring_catalog"]] == expected, heading


def test_scoring_heading_reference_or_score_bearing_item_does_not_reopen_headerless_scope():
    from icg.domain.scoring_table import is_scoring_block_heading, parse_scoring_tables, scoring_signal

    for reference in ("请参照评分办法", "依据评审细则", "## 方案（5分）评价办法"):
        assert not is_scoring_block_heading(reference)
        page = "评标办法\n技术要求\n" + reference + "\n1 | 故障恢复 | 15分 | 30分"
        rows, _ = parse_scoring_tables([page], include_non_mountable=True)
        assert not rows, reference
    assert not scoring_signal(["评价办法\n服务验收\n1 | 故障恢复 | 15分 | 30分"])["pages"]
