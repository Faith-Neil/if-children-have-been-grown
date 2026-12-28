"""Devin Review round 2: a recovered-system modifier is not a recovery SLA."""
from uuid import uuid4

import pytest

from icg.domain.evidence_gate import gate_issues_for_body, internal_hard_blockers
from icg.domain.metric_slots import sla_slots


def _wf(text):
    return {"files": {"source": {"file_role": "tender", "pages": [{"text": text}]}}}


@pytest.mark.parametrize("modifier", ["恢复后的系统", "恢复之后的系统", "恢复完毕后的系统"])
def test_recovered_system_modifier_does_not_steal_report_deadline(modifier):
    body = f"一级故障8小时内对{modifier}提交事故报告。"
    slots = sla_slots(body)
    assert {(s.dimension, s.value.high, s.severity) for s in slots} == {("incident_report", 480, "critical")}
    assert not internal_hard_blockers(gate_issues_for_body(body, workflow=_wf("一级故障4小时内恢复。")))


def test_direct_recovery_bound_and_followup_deadline_stay_separate():
    # The previous review fix must continue protecting direct recovery obligations.
    direct = "一级故障8小时内恢复后进入监控。"
    assert {(s.dimension, s.value.high) for s in sla_slots(direct)} == {("recovery", 480)}
    assert internal_hard_blockers(gate_issues_for_body(direct, workflow=_wf("一级故障4小时内恢复。")))
    assert {(s.dimension, s.value.high) for s in sla_slots("一级故障4小时内恢复后8小时内对恢复后的系统提交事故报告。")} == {
        ("recovery", 240), ("incident_report", 480)
    }
    assert {(s.dimension, s.value.high) for s in sla_slots("一级故障恢复之后8小时内提交事故报告。")} == {
        ("incident_report", 480)
    }


def test_report_sla_still_enforced_when_tender_includes_report_deadline():
    body = "一级故障8小时内对恢复后的系统提交事故报告。"
    wf = _wf("一级故障4小时内恢复。一级故障恢复后2小时内提交事故报告。")
    issues = internal_hard_blockers(gate_issues_for_body(body, workflow=wf))
    assert issues
    assert {issue["details"]["dimension"] for issue in issues} == {"incident_report"}
    assert issues[0]["details"]["actual"]["high"] == 480
    assert issues[0]["details"]["baseline"]["high"] == 120


@pytest.mark.parametrize(("draft", "expected_status"), [
    ("一级故障8小时内对恢复后的系统提交事故报告。", 200),
    ("一级故障8小时内恢复后进入监控。", 409),
])
def test_internal_export_distinguishes_report_modifier_from_recovery_action(draft, expected_status):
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
            record["pages"] = [{"page": 1, "text": "一级故障4小时内恢复。"}]
            state.projects[project_id].revision += 1

        repository.transaction(inject)
        ws = client.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
        result = client.post(
            f"/api/v1/projects/{project_id}/exports",
            headers={**headers, "If-Match": str(ws["revision"]), "Idempotency-Key": str(uuid4())},
            json={"volume": "technical", "kind": "internal", "check_id": "technical-internal"},
        )
        assert result.status_code == expected_status, result.text
        if expected_status == 409:
            assert result.json()["code"] == "EVIDENCE_GATE_BLOCKED", result.text
        else:
            receipt = result.json()["export"]
            assert receipt["export_status"] == "completed"
