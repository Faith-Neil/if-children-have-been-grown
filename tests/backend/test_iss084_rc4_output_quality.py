"""RC4 actual output paths: unresolved rows, role-safe grounding and Word formatting."""
from io import BytesIO
from types import SimpleNamespace as Obj
from zipfile import ZipFile

from icg.domain.deviation_renderer import deviation_table_rows
from icg.domain.domain import Export
from icg.domain.export_sanitizer import sanitize_markdown
from icg.domain.redline_board import _commitment_missing_elements, _scoring_context_for_heading
from icg.domain.response_trace import build_trace_rows
from icg.domain.technical_section_prompt import build_section_prompt
from icg.domain.technical_deviation_llm import _grounded_response
from icg.infra.docx_style import build_docx


def workflow():
    return {
        "technical_outline": {"headings": [
            {"level": 2, "number": "1.1", "title": "检测维护", "task_id": "task1", "requirement_ids": ["r1"]},
            {"level": 2, "number": "1.2", "title": "资质材料", "task_id": "task2", "requirement_ids": ["r2"]},
        ]},
        "requirements": {
            "r1": {"id": "r1", "text": "每月提交检测报告", "volume": "technical", "chapter_id": "c", "technical_clause": True, "status": "confirmed"},
            "r2": {"id": "r2", "text": "提供专项检测资质证书", "volume": "business", "chapter_id": "c", "technical_clause": True, "status": "confirmed", "evidence_ids": ["unvalidated"], "response_type": "comply"},
            "r3": {"id": "r3", "text": "每季度开展应急演练", "volume": "technical", "chapter_id": "c", "technical_clause": True, "status": "confirmed"},
        },
    }


FORM = {"target_volume": "technical", "columns": [
    {"raw_header": "招标要求", "semantic_role": "tender_req"},
    {"raw_header": "投标响应", "semantic_role": "bid_response"},
    {"raw_header": "偏离情况", "semantic_role": "deviation_status"},
    {"raw_header": "对应章节", "semantic_role": "section_page_ref"},
]}
BODY = """1.1 检测维护
| 招标要求 | 响应 | 备注 |
| --- | --- | --- |
| 每月提交检测报告 | 待人工核验 | 每月提交检测报告 |
1.2 资质材料
我司具有专项检测资质证书。"""


def test_unresolved_rows_and_trace_do_not_claim_quote_or_unvalidated_certificate():
    wf = workflow()
    rows = deviation_table_rows(wf, BODY, FORM)
    assert len(rows) == 2
    qualification = deviation_table_rows(wf, BODY, {**FORM, "target_volume": "business"})
    assert any("资质" in row[0] and "待人工核验" in row[1] for row in qualification)
    for row in rows:
        assert "待" in row[1]
        assert row[2] == "待人工核验"
    assert rows[-1][3] == "待分配响应章节"
    state = Obj(chapters={"c": Obj(id="c", project_id="p", content=BODY, assignee_id=None, title="技术")},
                project_teams={}, accounts={}, library={"unvalidated": {"company_id": "other", "name": "外部证书"}})
    trace = build_trace_rows(state, Obj(id="p", company_id="ten"), wf, {"technical", "business"})
    assert len(trace) == 3
    assert all("待" in row[5] and not row[8] and not row[9] for row in trace)
    assert "外部证书" not in str(trace)
    assert not _grounded_response("我司每月提交检测报告。", "每月提交检测报告", BODY)


def test_real_response_cell_is_eligible_and_negated_response_is_not():
    wf = workflow()
    rows = deviation_table_rows(wf, BODY.replace("| 待人工核验 |", "| 我司每月提交检测报告。 |"), FORM)
    assert "我司每月提交检测报告" in rows[0][1] and rows[0][2] == "无偏离"
    rows = deviation_table_rows(wf, BODY.replace("| 待人工核验 |", "| 无法提供每月检测报告。 |"), FORM)
    assert "待" in rows[0][1] and rows[0][2] == "待人工核验"


def test_topic_scoring_atom_anchor_and_commitment_mandates():
    wf = {"tender_digest": {"scoring": [{"id": "S-1", "volume": "technical", "required_phrases": ["响应保障", "交付机制"], "requirement_ids": ["r"]}]}}
    heading = {"title": "总体方案", "number": "1.1", "requirement_ids": ["r"]}
    assert _scoring_context_for_heading(wf, heading)["phrases"] == ["响应保障", "交付机制"]
    prompt, _ = build_section_prompt("总体方案", task=heading, workflow=wf, entry=heading)
    assert "评分目视锚点" in prompt and "响应保障" in prompt and "交付机制" in prompt
    form = {"body_mandates": ["按期交付报告", "提交复核记录"]}
    body = "致：采购人\n1. 我方承诺按期交付报告。\n特此承诺。\n签字盖章： 日期："
    assert "承诺正文" in _commitment_missing_elements(body, form)
    assert "承诺分条" in _commitment_missing_elements(body, form)
    complete = body.replace("特此承诺。", "2. 我方承诺提交复核记录。\n特此承诺。")
    assert not _commitment_missing_elements(complete, form)


def test_word_round_trip_preserves_sql_and_bold_and_removes_internal_markers():
    source = "# 1 技术方案\n**核查要点**：SELECT id, * FROM records；SELECT COUNT( * ) FROM records。\n" \
             "依据［片：" + "long" * 30 + "］完成检查。\n| 招标要求 | 投标响应 |\n| --- | --- |\n| 信息核查 | 【证:internal-not-public】 |"
    clean = sanitize_markdown(source)
    assert "SELECT id, * FROM records" in clean and "COUNT( * )" in clean
    assert "longlong" not in clean and "internal-not-public" not in clean and "待核验" in clean
    data = build_docx(Export("", "", 1, "", "", "technical.docx", "服务方案", clean))
    with ZipFile(BytesIO(data)) as archive:
        xml = archive.read("word/document.xml").decode()
    assert "SELECT id, * FROM records" in xml and "COUNT( * )" in xml
    assert "longlong" not in xml and "internal-not-public" not in xml
    assert "核查要点" in xml and "<w:b" in xml and "<w:tbl>" in xml


def test_trace_evidence_from_current_company_must_be_confirmed_current_and_eligible():
    wf = workflow()
    wf["requirements"] = {"r1": wf["requirements"]["r1"]}
    state = Obj(project_teams={}, accounts={}, library={}, chapters={})
    project = Obj(id="p", company_id="ten", deadline="2035-01-01")
    base = {"company_id": "ten", "type": "certificate", "status": "confirmed",
            "source_tier": "own", "valid_to": "2036-01-01", "name": "核查材料", "revision": 1}
    for changes, expected in [({}, True), ({"status": "pending"}, False),
                              ({"valid_to": "2034-01-01"}, False),
                              ({"company_id": "another"}, False),
                              ({"source_tier": "reference"}, False),
                              ({"type": "history"}, False)]:
        state.library = {"proof": {**base, **changes}}
        state.chapters = {"c": Obj(id="c", project_id="p", assignee_id=None, title="技术",
                                  content="1.1 检测维护\n我司每月提交检测报告[证:proof]。")}
        row = build_trace_rows(state, project, wf, {"technical"})[0]
        assert ("核查材料" in row[9]) == expected, (changes, row)
    wf["requirements"]["priced"] = {"id": "priced", "volume": "price", "document_volume": "business", "scoring_volume": "price", "chapter_id": "c", "text": "报价评分公式", "status": "confirmed"}
    row = build_trace_rows(state, project, wf, {"business"})[0]
    assert "价格项" in row[5] and "商务分册" == row[6] and not row[8] and not row[9]


def test_fitted_plan_actual_prompt_budget_cannot_drop_mandatory_points(monkeypatch):
    import pytest
    from icg.domain import technical_section_prompt as prompt_module
    monkeypatch.setattr(prompt_module, "user_prompt_budget", lambda: 1100)
    points = [f"第{i}项独立约束：必须完整提供此项专门执行程序及相关流程材料" * 3 for i in range(16)]
    with pytest.raises(ValueError, match="必答要点超出"):
        build_section_prompt("检测维护", task={"response_points": points},
                             workflow={"plan_validation": {"capacity": {"passed": True}}})


def test_trace_only_counts_current_same_task_consumed_citation_and_not_legacy_or_forged():
    wf = workflow()
    wf["requirements"] = {"r1": wf["requirements"]["r1"]}
    state = Obj(project_teams={}, accounts={}, library={}, chapters={})
    project = Obj(id="p", company_id="ten")
    consumed = {
        "【同类服务参考 1】": {"kind": "materials", "source_id": "actual-material", "retained_chars": 28, "status": "full"},
        "【同类服务参考 2】": {"kind": "materials", "source_id": "budget-discarded", "retained_chars": 0, "status": "not_rendered"},
        "【参考实践 1】": {"kind": "history", "source_id": "history-reference", "retained_chars": 100, "status": "full"},
    }
    good = {"task_id": "task1", "requirement_ids": ["r1"], "consumed_handles": consumed}
    wrong_task = {"task_id": "task2", "requirement_ids": ["r1"], "consumed_handles": consumed}
    for ref, audits, expected in [
        ("actual-material", [good], True),
        ("【同类服务参考 1】", [good], True),
        ("budget-discarded", [good], False),
        ("history-reference", [good], False),
        ("forged-manual-citation", [good], False),
        ("actual-material", [wrong_task], False),
        ("actual-material", [{"task_id": "task1", "requirement_ids": ["r1"], "top": [{"name": "legacy"}]}], False),
        ("actual-material", [good, {"task_id": "task1", "consumed_handles": {}}], False),
    ]:
        wf["technical_rag_audit"] = audits
        state.chapters = {"c": Obj(id="c", project_id="p", assignee_id=None, title="技术",
                                  content=f"1.1 检测维护\n我司每月提交检测报告[片:{ref}]。")}
        knowledge = build_trace_rows(state, project, wf, {"technical"})[0][10]
        assert ("actual-material" in knowledge) == expected, (ref, knowledge)
        assert ("未核验内部引用" in knowledge) != expected, (ref, knowledge)
        assert "forged-manual-citation" not in knowledge


def test_scoring_index_uses_catalog_all_volumes_and_retains_technical_digest_anchor():
    from icg.domain.scoring_index_docx import scoring_items, index_row_plan
    wf = {
        "tender_digest": {"scoring": [
            {"id": "S-01", "source_span_id": "technical-source", "item": "技术方案", "score": 4,
             "volume": "technical", "points": [{"id": "S-01-1", "requirement_id": "r1"}]},
        ]},
        "scoring_catalog": [
            {"id": "technical-source", "item": "实际技术方案", "score": 4, "volume": "technical",
             "response_mode": "narrative", "digest_id": "S-01", "requirement_ids": ["r1"]},
            {"id": "business-source", "item": "商务材料", "score": 5, "volume": "business", "response_mode": "evidentiary"},
            {"id": "price-source", "item": "报价评分", "score": 3, "volume": "price", "response_mode": "evidentiary"},
        ],
    }
    outline = {"headings": [{"level": 2, "number": "1.1", "title": "技术主方案", "task_id": "t1", "scoring_item_id": "S-01"}]}
    assert len(scoring_items(wf)) == 3
    plan = index_row_plan(wf, outline)
    assert {row["volume"] for row in plan} == {"technical", "business", "price"}
    assert next(row for row in plan if row["volume"] == "technical")["number"] == "1.1"
    assert scoring_items({**wf, "scoring_catalog": []}) == []


def test_legacy_chapter_mapping_is_not_permission_to_bypass_rc4_mounts():
    wf = workflow()
    wf["requirements"] = {"r1": wf["requirements"]["r1"]}
    chapter = Obj(id="c", project_id="p", volume="technical", title="检测服务",
                  content="我司每月提交检测报告。", assignee_id=None)
    state = Obj(project_teams={}, accounts={}, library={}, chapters={"c": chapter})
    project = Obj(id="p", company_id="ten")
    wf.pop("technical_outline")
    row = build_trace_rows(state, project, wf, {"technical"})[0]
    assert row[5] == chapter.content and row[8] == 1
    for missing_plan in ({"technical_outline": {"headings": []}},
                         {"technical_outline": {"headings": [{"task_id": "elsewhere", "requirement_ids": ["other"]}]}},
                         {"plan_validation": {"passed": False}}):
        row = build_trace_rows(state, project, {**wf, **missing_plan}, {"technical"})[0]
        assert "尚未分配响应章节" in row[5] and not row[8]
    chapter.volume = "business"
    row = build_trace_rows(state, project, wf, {"technical"})[0]
    assert "尚未分配响应章节" in row[5] and not row[8]


def test_linked_business_material_is_disposition_not_citation():
    wf = workflow()
    base = {"company_id": "ten", "type": "qualification", "status": "confirmed",
            "source_tier": "own", "valid_to": "2036-01-01", "name": "核查资质", "revision": 1}
    state = Obj(project_teams={}, accounts={}, library={}, chapters={})
    project = Obj(id="p", company_id="ten", deadline="2035-01-01")
    for change, expected in [({}, True), ({"company_id": "other"}, False),
                             ({"valid_to": "2034-01-01"}, False), ({"status": "pending"}, False),
                             ({"source_tier": "reference"}, False)]:
        state.library = {"unvalidated": {**base, **change}}
        row = build_trace_rows(state, project, wf, {"business"})[0]
        assert ("核查资质" in row[9]) == expected
        assert ("非正文引用" in row[9]) == expected
        assert "待人工核验" in row[5] and not row[8] and not row[10]
