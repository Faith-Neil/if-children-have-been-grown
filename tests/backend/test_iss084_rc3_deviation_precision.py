"""rc3 A4: 仅使用本标小节与有效证据提炼偏离表；保留人工状态及动态引用。"""

from icg.domain.deviation_renderer import deviation_table_rows
from icg.domain.technical_response_distill import effective_response_type, response_type_source
from icg.domain.technical_volume import _content_response_detail, outline_heading_markers


def _form():
    return {
        "target_volume": "business",
        "columns": [
            {"raw_header": "采购条款", "semantic_role": "tender_req"},
            {"raw_header": "响应", "semantic_role": "bid_response"},
            {"raw_header": "偏离状态", "semantic_role": "deviation_status"},
            {"raw_header": "章节引用", "semantic_role": "section_page_ref"},
        ],
    }


def _workflow(requirement, entries=()):
    heading = {
        "number": "1.1", "title": "要求响应", "task_id": "task_a", "requirement_ids": ["r"],
    }
    other = {"number": "1.2", "title": "其他技术服务", "task_id": "task_b"}
    return {
        "technical_outline": {"headings": [heading, other]},
        "requirements": {"r": {"id": "r", "technical_clause": True, "status": "confirmed", **requirement}},
        "response_tasks": {"task_a": {"task_id": "task_a", "requirement_ids": ["r"]}},
        "technical_facts": {"commitment_ledger": {"entries": list(entries)}},
    }


def _entry(value, **fields):
    return {
        "commitment_key": "fact.a", "source_requirement_ids": ["r"], "frozen_value": value,
        "tier": "T1", "stance": "comply", "evidence_status": "ready", **fields,
    }


def test_qualification_and_case_never_inherit_unrelated_onsite_response():
    for clause in ("需具有系统维护专项资质", "需提供同类系统维护项目业绩"):
        wf = _workflow({"text": clause}, [_entry(clause, evidence_status="tender_only", category="qualification_or_case")])
        body = "1.1 要求响应\n我司安排系统维护工程师每季度提供驻场服务。\n1.2 其他技术服务\n我司每季度提供驻场服务。"
        heading = wf["technical_outline"]["headings"][0]
        response, source = _content_response_detail(body, heading, wf["requirements"]["r"], outline_heading_markers(wf["technical_outline"]))
        assert source != "matched"
        assert "驻场" not in response
        rows = deviation_table_rows(wf, body, _form())
        assert len(rows) == 1
        assert "待人工核验" in rows[0][1]
        assert "承诺" not in rows[0][1] and "驻场" not in rows[0][1]
        assert effective_response_type(wf["requirements"]["r"], {}, "我司具有该项资质及相关项目业绩。", wf) == "pending_review"


def test_not_applicable_preserves_manual_reason_without_appending_fact_or_body():
    wf = _workflow({"text": "每月提交巡检报告", "response_type": "not_applicable", "deviation_reason": "该模块不在本次范围"},
                   [_entry("每月一次")])
    body = "1.1 要求响应\n我司每月开展巡检并提交巡检报告。"
    row = deviation_table_rows(wf, body, _form())[0]
    assert row == ["每月提交巡检报告", "该模块不在本次范围", "不适用", "详见第 [[ref:task_a]] 节"]
    req = wf["requirements"]["r"]
    assert response_type_source(req, {}, body, wf["technical_outline"], wf) == "manual"


def test_no_match_does_not_pull_from_other_section_or_invent_generic_response():
    wf = _workflow({"text": "每月提交巡检报告"})
    body = "1.1 要求响应\n我司每月安排值班人员，明确值班分工。\n1.2 其他技术服务\n我司每月开展巡检并提交巡检报告。"
    row = deviation_table_rows(wf, body, _form())[0]
    assert "待人工核验" in row[1] and "制定专项响应" not in row[1] and "巡检报告" not in row[1]
    assert row[3] == "详见第 [[ref:task_a]] 节"
    missing = deviation_table_rows(wf, "1.2 其他技术服务\n我司每月提交巡检报告。", _form())[0]
    assert missing[1] == "待生成后回填"


def test_matched_technical_response_and_manual_status_are_aligned_in_four_columns():
    wf = _workflow({"text": "每月提交巡检报告", "response_type": "comply"},
                   [_entry("从而了解巡检结果"), _entry("安全")])
    body = "1.1 要求响应\n我司每月开展设备巡检并提交巡检报告。"
    clause, response, status, ref = deviation_table_rows(wf, body, _form())[0]
    assert clause == "每月提交巡检报告"
    assert "每月" in response and "巡检报告" in response
    assert "承诺按" not in response and "从而了解" not in response
    assert status == "无偏离" and ref == "详见第 [[ref:task_a]] 节"


def test_weak_model_fallback_cannot_add_unsupported_number_or_poison_cache():
    import json
    from icg.domain.technical_deviation_llm import refine_deviation_fallbacks

    body = "我司开展设备巡检，由工程师整理巡检记录及故障排查记录，按期提交巡检报告并进行记录归档，保留完整工作记录。"
    good = body
    bad = good.replace("由工程师", "由5名工程师")

    class LocalStub:
        name = "local-test"
        is_real_model = True
        is_local = True

        def __init__(self, answer):
            self.answer = answer

        def suggest(self, instruction, content, *, profile=None):
            return json.dumps({"responses": [{"id": "r", "response": self.answer}]}, ensure_ascii=False)

    rows = [{"id": "r", "clause": "每次设备巡检提交巡检报告", "section_key": "task_a",
             "body": body, "require_source_grounding": True}]
    wf = {}
    responses, audit = refine_deviation_fallbacks(LocalStub(bad), wf, body, rows)
    assert responses == {} and audit["rejected"] == 1
    assert audit["rejected_reasons"]["r"] == "source_not_grounded"
    assert not wf.get("technical_deviation_llm_cache")
    responses, audit = refine_deviation_fallbacks(LocalStub(good), wf, body, rows)
    assert responses == {"r": good} and audit["accepted"] == 1


def test_old_distilled_projection_is_invalidated_by_new_precision_contract():
    import hashlib
    from icg.domain.technical_response_distill import coverage_response_type

    wf = _workflow({"text": "系统维护专项资质"},
                   [_entry("系统维护专项资质", evidence_status="tender_only", category="qualification_or_case")])
    body = "我司安排系统维护工程师每季度提供驻场服务。"
    task = wf["response_tasks"]["task_a"]
    task.update({"distilled_body_hash": hashlib.sha256(body.encode()).hexdigest()[:16],
                 "distilled_response_types": {"r": "comply"}})
    row = wf["requirements"]["r"]
    content = "1.1 要求响应\n" + body
    assert coverage_response_type(row, task, content, wf["technical_outline"], wf) == "pending_review"
    assert row.get("response_type") is None


def test_measurement_suffix_keeps_business_object_without_matching_only_duration():
    from icg.domain.technical_volume import _core_response_match

    assert _core_response_match("质保期不少于1年", "提供1年质保服务")
    assert not _core_response_match("质保期不少于1年", "提供1年驻场服务")
