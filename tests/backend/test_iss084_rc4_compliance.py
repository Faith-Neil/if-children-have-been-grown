"""Synthetic RC4 compliance regression at production HTTP boundaries."""
from uuid import uuid4

from fastapi.testclient import TestClient
from icg_demo.main import create_app
from test_reference_flow import login, ProjectFlow, client  # noqa: F401
from test_technical_sources import _parse_clause, _confirm_plan
from icg.domain.evidence_gate import legal_t3_hits


def _write(client, headers, project_id, path, body):
    ws = client.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
    return client.post(f"/api/v1/projects/{project_id}/{path}", headers={
        **headers, "If-Match": str(ws["revision"]), "Idempotency-Key": str(uuid4())
    }, json=body)


def test_first_confirmation_current_and_internal_receipt_stales_on_fact_patch():
    with TestClient(create_app()) as c:
        headers = login(c)
        project_id, _ = _parse_clause(c, headers, "服务方案应包含配置核查、例行巡检。")
        ws = _confirm_plan(c, headers, project_id)
        assert ws["plan_confirmed"] is True
        chapter_id = ws["technical_outline"]["chapter_id"]
        repo = c.app.state.service.repository
        def populate(state):
            state.chapters[chapter_id].content += "\n\n项目交付《现场巡检报告》。"
            state.projects[project_id].revision += 1
        repo.transaction(populate)
        exported = _write(c, headers, project_id, "exports",
                          {"volume": "technical", "kind": "internal", "check_id": "technical-internal"})
        assert exported.status_code == 200, exported.text
        receipt = exported.json()["export"]
        assert receipt["has_blockers"] and "尚未完成合规检查" in receipt["compliance_notice"]
        checked = _write(c, headers, project_id, "checks", {"volume": "technical"})
        assert checked.status_code == 200, checked.text
        check = checked.json()["check"]
        assert not any(i["code"] == "PLAN_NOT_CONFIRMED" for i in check["issues"]), check["issues"]
        assert not any(i.get("rule_id") == "R31" for i in check["issues"])
        ws = c.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
        saved = c.put(f"/api/v1/projects/{project_id}/global-fact-sheet", headers={
            **headers, "If-Match": str(ws["revision"]), "Idempotency-Key": str(uuid4())
        }, json={"sla_response": "所有等级故障30分钟内响应。"})
        assert saved.status_code == 200, saved.text
        snapshot = repo.read().workflows[project_id]["global_fact_sheet_snapshot"]
        assert any(slot["value"]["high"] == 30 for slot in snapshot["sla_slots"])
        ws = c.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
        assert ws["plan_confirmed_effective"] is True  # Manual facts do not alter the confirmed plan structure.
        assert next(i for i in ws["checks"] if i["id"] == check["id"])["status"] == "stale"
        exported = _write(c, headers, project_id, "exports",
                          {"volume": "technical", "kind": "internal", "check_id": check["id"]})
        assert exported.status_code == 200, exported.text
        assert "已过期" in exported.json()["export"]["compliance_notice"]
        assert exported.json()["export"]["has_blockers"] is True


def test_hard_export_409_has_full_original_clause_and_position():
    with TestClient(create_app()) as c:
        headers = login(c)
        project_id, _ = _parse_clause(c, headers, "服务方案应包含核查巡检。")
        ws = _confirm_plan(c, headers, project_id)
        chapter_id = ws["technical_outline"]["chapter_id"]
        clause = "我方在实施期间承诺不可撤销并承担额外法律责任。"
        def inject(state):
            state.chapters[chapter_id].content += "\n\n" + clause
            state.projects[project_id].revision += 1
        c.app.state.service.repository.transaction(inject)
        result = _write(c, headers, project_id, "exports",
                        {"volume": "technical", "kind": "internal", "check_id": "technical-internal"})
        assert result.status_code == 409, result.text
        data = result.json()
        assert data["code"] == "EVIDENCE_GATE_BLOCKED"
        item = next(i for i in data["details"]["items"] if i["quote"] == "不可撤销")
        assert item["id"] and item["chapter_id"] == chapter_id
        assert item["sentence"] == clause and item["span"]


def test_t3_no_marker_laundering_or_old_source_exemption():
    clause = "投标人应提交不可撤销承诺"
    source = {"files": {"f": {"file_role": "tender", "pages": [{"text": clause}]}}}
    assert legal_t3_hits("我方承诺“不可撤销”。", workflow=source)
    assert not legal_t3_hits("[标:" + clause + "]", workflow=source)
    assert legal_t3_hits("[标:" + clause + "] 我方承诺不可撤销。", workflow=source)
    assert legal_t3_hits("| 招标要求 | 投标响应 |\n| --- | --- |\n| " + clause + " | [标:" + clause + "] |", workflow=source)
    source["files"]["f"]["superseded_by"] = "new"
    assert legal_t3_hits("[标:" + clause + "]", workflow=source)


def test_r31_deliverable_label_vs_copied_record(client):
    flow = ProjectFlow(client).ready()
    chapter = next(c for c in flow.state()["chapters"] if c["volume"] == "technical")
    def r31():
        result = client.get(flow.path + "/compliance-rules", headers=flow.headers)
        assert result.status_code == 200
        return next(r for r in result.json()["rules"] if r["rule_id"] == "R31")
    flow.commit(chapter["id"], "每月提交《现场巡检报告》和《数据库巡检记录》，包括设备状态及建议。")
    assert r31()["passed"] is True
    flow.commit(chapter["id"], "数据库巡检记录：2024年9月15日，巡检人员某工，实测温度22度。")
    assert r31()["severity"] == "blocker"


def test_gate_error_fails_closed_at_check_and_internal_export(monkeypatch):
    import icg.domain.evidence_gate as gate
    with TestClient(create_app()) as c:
        headers = login(c)
        project_id, _ = _parse_clause(c, headers, "服务方案应包含核查巡检。")
        ws = _confirm_plan(c, headers, project_id)
        chapter_id = ws["technical_outline"]["chapter_id"]
        def inject(state):
            state.chapters[chapter_id].content += "\n\n按计划实施。"
            state.projects[project_id].revision += 1
        c.app.state.service.repository.transaction(inject)
        def fail(*args, **kwargs):
            raise RuntimeError("synthetic gate unavailable")
        monkeypatch.setattr(gate, "gate_issues", fail)
        # workspace also reads independent redline projection; only check path is affected.
        checked = _write(c, headers, project_id, "checks", {"volume": "technical"})
        assert checked.status_code == 200, checked.text
        check = checked.json()["check"]
        assert not check["passed"]
        assert any(i["code"] == "EVIDENCE_GATE_UNAVAILABLE" and i["severity"] == "blocker" for i in check["issues"])
        monkeypatch.setattr(gate, "gate_issues_for_body", fail)
        result = _write(c, headers, project_id, "exports",
                        {"volume": "technical", "kind": "internal", "check_id": check["id"]})
        assert result.status_code == 409, result.text
        assert result.json()["code"] == "EVIDENCE_GATE_BLOCKED"
        assert result.json()["details"]["reason"] == "EVIDENCE_GATE_UNAVAILABLE"


def test_formal_finalize_requires_check_and_blocks_normal_blocking_severity(client):
    flow = ProjectFlow(client).ready().cross_reviewed("technical")
    no_check = _write(client, flow.headers, flow.id, "volumes/technical/finalize", {})
    assert no_check.status_code == 409 and no_check.json()["code"] == "CHECK_FAILED"
    # Use the actual check entry point; a non-star pending clause is still blocking.
    chapter = next(c for c in flow.state()["chapters"] if c["volume"] == "technical")
    flow.commit(chapter["id"], "正常编写的方案仍含待补内容。")
    check = flow.write("/checks", {"volume": "technical"})["check"]
    assert any(i["severity"] == "blocking" for i in check["issues"])
    blocked = _write(client, flow.headers, flow.id, "volumes/technical/finalize", {"check_id": check["id"]})
    assert blocked.status_code == 409 and blocked.json()["code"] == "CHECK_BLOCKER_EXISTS"


def test_plan_semantics_invalidate_scoring_and_constraints_but_not_derived_response():
    from icg.domain.generation_context import plan_is_current
    with TestClient(create_app()) as c:
        headers = login(c)
        project_id, _ = _parse_clause(c, headers, "服务方案应包含核查巡检。")
        ws = _confirm_plan(c, headers, project_id)
        chapter_id = ws["technical_outline"]["chapter_id"]
        state = c.app.state.service.repository.read()
        wf = state.workflows[project_id]
        req = next(r for r in wf["requirements"].values() if r.get("chapter_id") == chapter_id)
        assert plan_is_current(state, project_id, chapter_id)
        req["response"] = "已于生成正文中响应"
        req["response_origin"] = "generated"
        assert plan_is_current(state, project_id, chapter_id)
        req["required_phrases"] = ["新增评分要素"]
        assert not plan_is_current(state, project_id, chapter_id)
        req.pop("required_phrases")
        assert plan_is_current(state, project_id, chapter_id)
        wf["technical_outline"]["headings"][0]["constraint_ids"] = ["new-constraint"]
        assert not plan_is_current(state, project_id, chapter_id)


def test_stream_rejects_stale_confirmed_plan_before_model_call():
    with TestClient(create_app()) as c:
        headers = login(c)
        project_id, _ = _parse_clause(c, headers, "服务方案应包含核查巡检。")
        ws = _confirm_plan(c, headers, project_id)
        def revise_source(state):
            wf = state.workflows[project_id]
            req = next(iter(wf["requirements"].values()))
            req["required_phrases"] = ["新评分要素"]
            state.projects[project_id].revision += 1
        c.app.state.service.repository.transaction(revise_source)
        ws = c.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
        assert not ws["plan_confirmed_effective"]
        response = _write(c, headers, project_id, "technical-volume/stream", {})
        assert response.status_code == 409, response.text
        assert response.json()["code"] in ("PLAN_NOT_CONFIRMED", "PLAN_STALE", "REQUIREMENT_NOT_READY")


def test_midstream_fact_edit_rejects_old_section_and_terminal_write():
    import json
    import threading
    from test_iss065_writing_quality_and_sanitizer import _CommitPathModel
    with TestClient(create_app()) as c:
        headers = login(c)
        project_id, _ = _parse_clause(c, headers, "服务方案应包含核查巡检。")
        ws = _confirm_plan(c, headers, project_id)
        chapter = ws["technical_outline"]["chapter_id"]
        task = ws["coverage_rows"][0]["task_id"]
        repo = c.app.state.service.repository
        def save_period(period):
            current = c.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
            return c.put(f"/api/v1/projects/{project_id}/global-fact-sheet", headers={
                **headers, "If-Match": str(current["revision"]), "Idempotency-Key": str(uuid4())
            }, json={"service_period": period})
        assert save_period("12个月").status_code == 200
        initial_body = repo.read().chapters[chapter].content
        edited = threading.Event()
        class RacingModel(_CommitPathModel):
            def stream_suggest(self, instruction, content, *, on_delta, cancel=None):
                if not edited.is_set():
                    response = save_period("24个月")
                    assert response.status_code == 200, response.text
                    edited.set()
                body = "本项目服务期为12个月，按计划核查巡检并提交记录。"
                on_delta(body)
                return body
        c.app.state.workflow.demo.resolve_model_provider = lambda *_args, **_kwargs: RacingModel()
        response = _write(c, headers, project_id, "technical-volume/stream", {"sections": [task]})
        assert response.status_code == 200, response.text
        events = [json.loads(block.split("data: ", 1)[1]) for block in response.text.split("\n\n") if "data: " in block]
        assert edited.is_set()
        assert not any(e["event"] == "volume.done" for e in events), events[-3:]
        assert any(e["event"] == "volume.failed" for e in events), events[-3:]
        state = repo.read()
        assert state.chapters[chapter].content == initial_body
        from icg.domain.technical_fact_sheet import prompt_fact_sheet_json
        assert prompt_fact_sheet_json(state.workflows[project_id])["service_period"] == "24个月"


def test_http_release_binds_current_check_and_cannot_replay_on_changed_input(client):
    flow = ProjectFlow(client).ready()
    check = flow.write("/checks", {"volume": "all"})["check"]
    issue = next(i for i in check["issues"] if i["severity"] == "warning")
    path = f"checks/{check['id']}/issues/{issue['id']}/release"
    released = _write(client, flow.headers, flow.id, path, {"reason": "合成当前检查已人工核对"})
    assert released.status_code == 200, released.text
    assert next(i for i in released.json()["check"]["issues"] if i["id"] == issue["id"])["released"]["fingerprint"] == check["fingerprint"]
    chapter = next(c for c in flow.state()["chapters"] if c["volume"] == "technical")
    flow.commit(chapter["id"], "技术正文已改，须重新核对全部合规输入。")
    stale = _write(client, flow.headers, flow.id, path, {"reason": "试图重用上一轮放行"})
    assert stale.status_code == 409 and stale.json()["code"] == "CHECK_STALE"


def test_scoped_business_finalize_requires_current_released_check_while_technical_pending(client):
    from conftest import release_releasable_check_issues
    flow = ProjectFlow(client).ready()
    technical = next(c for c in flow.state()["chapters"] if c["volume"] == "technical")
    flow.commit(technical["id"], "技术正文：每月巡检。业绩见【待补：同类业绩】。")
    flow.write(f"/chapters/{technical['id']}/loop/recheck", {})
    flow.cross_reviewed("business")
    check = flow.write("/checks", {"volume": "business"})["check"]
    assert any(issue["severity"] == "warning" and not issue.get("released") for issue in check["issues"])
    before = _write(client, flow.headers, flow.id, "volumes/business/finalize", {"check_id": check["id"]})
    assert before.status_code == 409 and before.json()["code"] == "CHECK_FAILED"
    check = release_releasable_check_issues(client, flow.id, check, flow.headers)
    assert check["passed"], check["issues"]
    done = _write(client, flow.headers, flow.id, "volumes/business/finalize", {"check_id": check["id"]})
    assert done.status_code == 200, done.text
    workspace = flow.state()
    assert workspace["human_queue_pending"] == 1
    volumes = {v["volume_id"]: v for v in client.get(flow.path + "/volumes", headers=flow.headers).json()["volumes"]}
    assert volumes["business"]["is_finalized"] and volumes["business"]["cross_review"]["status"] == "approved"
    assert not volumes["technical"]["is_finalized"]
