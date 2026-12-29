from types import SimpleNamespace as Obj

import pytest

from icg.domain.deviation_renderer import deviation_table_rows
from icg.domain.response_finding import response_finding
from icg.domain.response_trace import build_trace_rows
from icg.domain.export_service import require_safe_artifact, _artifact_issue_signature
from icg.domain.domain import DomainError


def test_uses_ordered_section_and_current_committed_line_for_both_artifacts():
    outline = {"headings": [
        {"number": "1", "title": "项目说明", "level": 1},
        {"number": "2", "title": "实施流程", "level": 1},
        {"number": "3", "title": "报告交付", "level": 1, "task_id": "t", "requirement_ids": ["r"]},
    ]}
    row = {"id": "r", "chapter_id": "c", "volume": "technical", "technical_clause": True,
           "status": "confirmed", "text": "每月提交巡检报告"}
    wf = {"technical_outline": outline, "requirements": {"r": row}}
    body = ("1 项目说明\n**3 报告交付**\n我司每月提交巡检报告，不应使用这一处说明。\n"
            "2 实施流程\n说明\n## **3 报告交付**\n我司每月提交巡检报告并保存原始记录。")
    chapter = Obj(id="c", project_id="p", volume="technical", title="方案", content=body,
                  assignee_id=None, revision=7)
    state = Obj(chapters={"c": chapter}, project_teams={}, accounts={}, library={})
    trace = build_trace_rows(state, Obj(id="p", company_id="test"), wf, {"technical"})[0]
    form = {"target_volume": "technical", "columns": [
        {"raw_header": "招标条款", "semantic_role": "tender_req"},
        {"raw_header": "投标响应", "semantic_role": "bid_response"},
        {"raw_header": "偏离说明", "semantic_role": "deviation_status"},
    ]}
    deviation = deviation_table_rows(wf, body, form)[0]
    assert deviation[1] == trace[5] == "我司每月提交巡检报告并保存原始记录。"
    assert trace[8] == 7 and trace[16:18] == ["r", "t"] and trace[19] == 7
    assert len(trace[18]) == 64
    finding = response_finding(wf, body + "\n3 报告交付\n我司每月提交巡检报告。", outline["headings"][2], row)
    assert finding.source == "unavailable" and finding.paragraph is None


def test_required_table_placeholder_cannot_be_released_into_formal_artifact():
    body = "人员材料如下：[表格占位符：类型=人员配置表]。"
    issues = require_safe_artifact(body, {}, "", "c")
    item = next(i for i in issues if i["details"].get("missing_evidence") == "table_completion")
    start, end = item["details"]["span"]
    with pytest.raises(DomainError) as error:
        require_safe_artifact(body, {}, "", "c", formal=True,
                              released_occurrences={(start, end, _artifact_issue_signature(item, body))})
    assert error.value.code == "EVIDENCE_GATE_BLOCKED"
    assert not require_safe_artifact("已提供人员配置表。", {}, "", "c", formal=True)


def test_identical_labels_with_distinct_physical_source_are_not_merged():
    from icg.domain.technical_volume import _deviation_entries
    row = {"text": "每月提交巡检报告", "volume": "technical", "technical_clause": True, "status": "confirmed"}
    def item(rid, start):
        return {"id": rid, **row, "source": {"file_id": "f", "page": 1,
                "requirement_anchor": {"id": f"verified-{start}"}}}
    rows = {"r1": item("r1", 10), "r2": item("r2", 30), "r3": item("r3", 10)}
    wf = {"requirements": rows, "technical_outline": {"headings": [
        {"number": "1", "title": "报告", "task_id": "t", "requirement_ids": list(rows)},
    ]}}
    found = _deviation_entries({"scope": "technical", "mode": "all"}, wf)
    assert [r["id"] for _, r, _ in found] == ["r1", "r2"]


def test_acceptance_summary_is_not_satisfied_by_acceptance_date():
    heading = {"number": "1", "title": "验收", "task_id": "t", "requirement_ids": ["r"]}
    row = {"id": "r", "text": "验收总结报告应说明供应商选择结果", "volume": "technical"}
    wf = {"technical_outline": {"headings": [heading]}}
    finding = response_finding(wf, "1 验收\n我司收到验收通知后确认验收日期。", heading, row)
    assert finding.source != "matched" and "待人工核验" in finding.response
    good = response_finding(wf, "1 验收\n我司在验收总结报告中说明供应商选择结果。", heading, row)
    assert good.source == "matched" and good.paragraph == 2


def test_missing_whole_chapter_heading_does_not_treat_reference_as_section():
    heading = {"number": "3", "title": "交付", "task_id": "t", "requirement_ids": ["r"]}
    wf = {"technical_outline": {"chapter_id": "real-chapter", "headings": [
        {"number": "1", "title": "说明"}, {"number": "2", "title": "安排"}, heading,
    ]}}
    row = {"id": "r", "text": "每月提交巡检报告"}
    content = "1 说明\n3 交付\n我司每月提交巡检报告。"
    finding = response_finding(wf, content, heading, row)
    assert finding.source == "unavailable" and not finding.paragraph


def test_model_advice_does_not_override_shared_authoritative_response(monkeypatch):
    from icg.domain import technical_deviation_llm, technical_volume
    row = {"id": "r", "text": "每月提交巡检报告", "chapter_id": "c",
           "technical_clause": True, "volume": "technical", "status": "confirmed"}
    heading = {"number": "1", "title": "巡检", "task_id": "t", "requirement_ids": ["r"]}
    wf = {"requirements": {"r": row}, "technical_outline": {"headings": [heading]}}
    content = "1 巡检\n描述巡检工作流程但未写实际报告交付。"
    monkeypatch.setattr(technical_volume, "_match_response_unit", lambda *args: "")
    monkeypatch.setattr(technical_volume, "_core_response_match", lambda *args: True)
    monkeypatch.setattr(technical_deviation_llm, "refine_deviation_fallbacks",
                        lambda *args, **kwargs: ({"r": "我司每月提供巡检报告。"}, {"accepted": 1}))
    form = {"target_volume": "technical", "columns": [
        {"raw_header": "投标响应", "semantic_role": "bid_response"}]}
    response = deviation_table_rows(wf, content, form, model=object())[0][0]
    assert response == response_finding(wf, content, heading, row).response
    assert "待人工核验" in response and wf["technical_deviation_llm_audit"]["advisory_only"]


def test_formal_artifact_rechecks_structured_payment_schedule():
    source = "付款方式：第一季度支付20%；第二季度支付30%；第三季度支付20%；第四季度支付30%。"
    workflow = {"requirements": {"p": {"id": "p", "text": source, "status": "confirmed"}}}
    bad = "分期付款计划：第一期支付20%；第二期支付30%；第三期支付30%。"
    with pytest.raises(DomainError) as error:
        require_safe_artifact(bad, workflow, "", "c", formal=True)
    assert error.value.details["reason"] == "PAYMENT_SCHEDULE_CONFLICT"
    assert len(error.value.details["items"][0]["expected_events"]) == 4
    assert len(error.value.details["items"][0]["observed_events"]) == 3
    assert not require_safe_artifact(source + "\n## 付款计划复核\n" + source, workflow, "", "c", formal=True)


def test_ambiguous_duplicate_response_has_no_fabricated_occurrence():
    heading = {"number": "1", "title": "巡检", "task_id": "t", "requirement_ids": ["r"]}
    row = {"id": "r", "text": "每月提交巡检报告", "response_type": "comply"}
    wf = {"technical_outline": {"headings": [heading]}}
    body = "1 巡检\n我司每月提交巡检报告。\n我司每月提交巡检报告。"
    found = response_finding(wf, body, heading, row)
    assert found.status == "pending_review" and found.source == "unavailable"
    assert found.paragraph is None and "多个" in found.response
