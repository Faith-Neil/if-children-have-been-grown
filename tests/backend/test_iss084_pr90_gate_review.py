"""Devin Review PR #90: recovery timing direction and grade-specific defaults."""
from uuid import uuid4

import pytest

from icg.domain.evidence_gate import gate_issues_for_body, internal_hard_blockers, sla_deviation_hits
from icg.domain.metric_slots import sla_slots


def _wf(text):
    return {"files": {"source": {"file_role": "tender", "pages": [{"text": text}]}}}


def test_recovery_before_followup_retains_only_its_own_deadline():
    slots = sla_slots("一级故障8小时内恢复后进入监控。")
    assert {(s.dimension, s.value.high, s.severity) for s in slots} == {("recovery", 480, "critical")}
    slots = sla_slots("一级故障4小时内恢复后8小时内提交事故报告。")
    assert {(s.dimension, s.value.high) for s in slots} == {("recovery", 240), ("incident_report", 480)}
    slots = sla_slots("一级故障恢复后8小时内提交事故报告。")
    assert {(s.dimension, s.value.high) for s in slots} == {("incident_report", 480)}
    assert not sla_slots("一级故障恢复后8小时内进入监控。")


def test_recovery_followup_still_checks_urgent_sla():
    wf = _wf("一级故障4小时内恢复。")
    issues = gate_issues_for_body("一级故障8小时内恢复后进入监控。", workflow=wf)
    hard = internal_hard_blockers(issues)
    assert hard and hard[0]["details"]["actual"]["high"] == 480
    assert not sla_deviation_hits("一级故障4小时内恢复后8小时内提交事故报告。", workflow=wf)
    assert not sla_deviation_hits("一级故障恢复后8小时内提交事故报告。", workflow=wf)


def test_default_deadline_only_yields_to_the_actual_grade_exception():
    wf = _wf("默认恢复时限为4小时。二级故障8小时内恢复。")
    hard = internal_hard_blockers(gate_issues_for_body("一级故障12小时内恢复。", workflow=wf))
    assert hard and hard[0]["details"]["baseline"]["high"] == 240
    assert "默认恢复时限" in hard[0]["details"]["source_clause"]
    assert not sla_deviation_hits("一级故障4小时内恢复。", workflow=wf)
    assert not sla_deviation_hits("二级故障8小时内恢复。", workflow=wf)
    assert internal_hard_blockers(gate_issues_for_body("二级故障12小时内恢复。", workflow=wf))


def test_default_not_suppressed_by_exception_for_other_scope(monkeypatch):
    from icg.domain import evidence_gate
    from icg.domain.metric_slots import Interval, Slot
    default = Slot("sla", "recovery", "unknown", Interval(240, 240, "minute"), "默认恢复时限4小时")
    other_scope = Slot("sla", "recovery", "critical", Interval(720, 720, "minute"), "网络一级故障12小时恢复", scope="network")
    draft = Slot("sla", "recovery", "critical", Interval(720, 720, "minute"), "数据库一级故障12小时恢复", scope="database")
    monkeypatch.setattr(evidence_gate, "sla_baseline_slots", lambda _: [default, other_scope])
    monkeypatch.setattr("icg.domain.metric_slots.memoized_sla_slots", lambda _: [draft])
    assert internal_hard_blockers(gate_issues_for_body(draft.quote, workflow={}))


@pytest.mark.parametrize(("tender", "draft"), [
    ("一级故障4小时内恢复。", "一级故障8小时内恢复后进入监控。"),
    ("默认恢复时限为4小时。二级故障8小时内恢复。", "一级故障12小时内恢复。"),
])
def test_technical_internal_export_blocks_both_review_examples(tender, draft):
    from fastapi.testclient import TestClient
    from icg_demo.main import create_app
    from test_reference_flow import login
    from test_technical_sources import _confirm_plan, _parse_clause

    with TestClient(create_app()) as client:
        headers = login(client)
        project_id, _ = _parse_clause(client, headers, "服务方案应包含配置核查、例行巡检。")
        workspace = _confirm_plan(client, headers, project_id)
        chapter_id = workspace["technical_outline"]["chapter_id"]
        repository = client.app.state.service.repository

        def inject(state):
            state.chapters[chapter_id].content += "\n\n" + draft
            record = next(iter(state.workflows[project_id]["files"].values()))
            record["pages"] = [{"page": 1, "text": tender}]
            state.projects[project_id].revision += 1

        repository.transaction(inject)
        ws = client.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
        result = client.post(
            f"/api/v1/projects/{project_id}/exports",
            headers={**headers, "If-Match": str(ws["revision"]), "Idempotency-Key": str(uuid4())},
            json={"volume": "technical", "kind": "internal", "check_id": "technical-internal"},
        )
        assert result.status_code == 409, result.text
        assert result.json()["code"] == "EVIDENCE_GATE_BLOCKED", result.text
