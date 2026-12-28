"""ISSUE-084 rc3 A6+B: local visual anchors, semantic SLA and truthful draft receipts."""
from uuid import uuid4

from icg.domain.check_orchestrator import CheckOrchestratorMixin
from icg.domain.evidence_gate import gate_issues_for_body, internal_hard_blockers, legal_t3_hits, sla_deviation_hits
from icg.domain.metric_slots import sla_slots
from icg.domain.redline_board import build_redline_board, _commitment_missing_elements
from icg.domain.scoring_table import ScoringRow, build_scoring_five_pack, _clean_phrase
from icg.domain.scoring_mirror_outline import build_scoring_mirror_tree
from icg.domain.technical_volume import apply_minimal_bolding


def _wf(text):
    return {"files": {"source": {"file_role": "tender", "pages": [{"text": text}]}}}


def test_scoring_phrases_owned_by_local_bonus_tier_and_context_prefix():
    criteria = "按以下累计加分：增加1个月，加1分；增加2个月及以上，加2分。"
    row = build_scoring_five_pack(ScoringRow("延长保障", 3, criteria, "", 1, criteria))
    assert len(row.sub_items) == 2
    assert "增加1个月" in row.sub_items[0]["required_phrases"]
    assert "增加2个月及以上" not in row.sub_items[0]["required_phrases"]
    assert "增加2个月及以上" in row.sub_items[1]["required_phrases"]
    assert "增加1个月" not in row.sub_items[1]["required_phrases"]
    assert _clean_phrase("但不限于提供给采购单位的交付报告") == "交付报告"
    digest = {"scoring": [{
        "id": "S-01", "item": "延长保障", "score": 3, "volume": "technical",
        "response_mode": "narrative", "sub_items": row.sub_items,
        "required_phrases": row.required_phrases,
        "points": [{"id": "S-01-1", "requirement_id": "r1", "text": "增加1个月"},
                   {"id": "S-01-2", "requirement_id": "r2", "text": "增加2个月及以上"}],
    }], "tech": [], "rejection": []}
    requirements = {key: {"id": key, "technical_clause": True, "section_kind": "scoring", "status": "pending",
                           "score_item": "延长保障", "text": label, "extracted_summary": label}
                    for key, label in (("r1", "增加1个月"), ("r2", "增加2个月及以上"))}
    plan = build_scoring_mirror_tree({"requirements": requirements, "files": {}}, digest, model=None)
    children = [h for h in plan["headings"] if h.get("level") == 2]
    assert len(children) == 2
    assert all("增加2个月及以上" not in h.get("required_phrases", []) for h in children[:1])
    assert all("增加1个月" not in h.get("required_phrases", []) for h in children[1:])


def test_visual_anchor_requires_bold_first_paragraph_or_title():
    scoring = {"id": "S-01", "required_phrases": ["配置核查"], "volume": "technical", "response_mode": "narrative"}
    wf = {"tender_digest": {"scoring": [scoring]}, "requirements": {}, "response_tasks": {}}
    outline = {"chapter_id": "tech", "headings": [{"level": 2, "number": "1.1", "title": "服务方法", "scoring_item_id": "S-01"}]}
    plain = "配置核查用于识别偏差。\n\n后文再次**配置核查**。"
    def buried(body):
        board = build_redline_board(wf, outline, "1.1 服务方法\n" + body)
        return [g for g in board["categories"]["manual_completion"]["groups"] if g["root_cause_code"] == "scoring_visual_buried"]
    assert buried(plain)
    bold = apply_minimal_bolding(plain, ["配置核查"])
    assert bold.startswith("**配置核查**") and not buried(bold)
    assert apply_minimal_bolding("甲" * 161 + "配置核查。", ["配置核查"]).count("**") == 0
    assert not buried("| 检查项 | 方法 |\n| --- | --- |\n| 配置核查 | 核验 |")


def test_commitment_body_does_not_satisfy_numbered_clause_requirement():
    body = "致：采购人\n我方承诺按约定交付。\n特此承诺。\n投标人盖章： 日期："
    assert _commitment_missing_elements(body, {}) == ["承诺分条"]
    for prefix in ("一、", "1. "):
        assert not _commitment_missing_elements(body.replace("我方", prefix + "我方"), {})


def test_verified_tender_column_exempt_but_response_and_remark_strict():
    wf = _wf("投标人应提交不可撤销承诺。\n一级故障4小时内恢复。")
    header = "| 招标要求 | 投标响应 | 备注 |\n| --- | --- | --- |\n"
    good = header + "| 投标人应提交不可撤销承诺。 | 按合同约定 | |"
    assert legal_t3_hits(good, workflow=wf) == []
    bad = header + "| 投标人应提交不可撤销承诺。 | 我方承诺不可撤销 | 我方承诺不可撤销 |"
    hits = legal_t3_hits(bad, workflow=wf)
    assert {h["column_role"] for h in hits} == {"bid_response", "remark"}
    assert legal_t3_hits(header + "| 伪造的不可撤销声明 | 按合同 | |", workflow=wf)
    assert legal_t3_hits(header + "| [标:假引用] 伪造的不可撤销声明 | 按合同 | |", workflow=wf)
    purchase_header = "| 采购原文 | 我方响应 | 备注 |\n| --- | --- | --- |\n"
    assert not legal_t3_hits(purchase_header + "| 投标人应提交不可撤销承诺。 | 按合同约定 | |", workflow=wf)
    table = header + "| 一级故障4小时内恢复。 | 一级故障8小时内恢复。 | |"
    hits = sla_deviation_hits(table, workflow=wf)
    assert len(hits) == 1 and hits[0]["column_role"] == "bid_response"


def test_sla_actions_bind_duration_by_syntax_not_nearest_word():
    slots = sla_slots("立即电话支持并在40分钟内到场。")
    assert [(s.dimension, s.value.high) for s in slots] == [("arrival", 40)]
    slots = sla_slots("电话响应不超过20分钟，40分钟内到场。")
    assert {(s.dimension, s.value.high) for s in slots} == {("response", 20), ("arrival", 40)}


def test_service_windows_not_durations_but_real_24h_recovery_scanned():
    for body in ("每天24小时电话支持", "全天24小时电话响应", "每周7天每天24小时支持服务"):
        assert not sla_slots(body), body
    assert any(s.dimension == "recovery" and s.value.high == 1440 for s in sla_slots("24小时内恢复。"))
    wf = _wf("所有等级故障4小时内恢复。")
    assert sla_deviation_hits("24小时内恢复。", workflow=wf)[0]["category"] == "sla_deviation"


def test_sla_recovery_scope_isolated_and_true_weaker_bound_blocks():
    wf = _wf("一级故障4小时内恢复。")
    for body in ("一级故障8小时内完成漏洞修补。", "一级故障8小时内实施补丁。",
                 "一级故障8小时内制定修复方案。", "一级故障恢复后8小时内提交事故报告。"):
        assert not sla_deviation_hits(body, workflow=wf), body
    for actual in ("一级故障8小时内恢复。", "一级故障恢复时间不超过8小时。"):
        issues = gate_issues_for_body("1.2 故障处置\n" + actual, workflow=wf, chapter_id="tech")
        blockers = internal_hard_blockers(issues)
        assert blockers and blockers[0]["details"]["actual"]["high"] == 480
        detail = blockers[0]["details"]
        assert detail["baseline"]["high"] == 240 and "4小时" in detail["source_clause"]
        assert detail["section_no"] == "1.2" and "8小时" in detail["sentence"]


def test_complete_source_trigger_general_but_same_generated_fragment_not_promoted():
    from icg.domain.evidence_gate import sla_baseline_slots
    source = "接到报修30分钟内响应。"
    assert sla_baseline_slots(_wf(source))[0].severity == "general"
    assert sla_slots(source)[0].severity == "unknown"
    assert sla_slots("30分钟内响应。", source_context=True)[0].severity == "unknown"
    assert internal_hard_blockers(gate_issues_for_body("接到报修60分钟内响应。", workflow=_wf(source)))
    assert sla_slots("一级故障接到报修30分钟内响应。", source_context=True)[0].severity == "critical"


def test_unknown_severity_pending_not_implicitly_critical():
    wf = _wf("一级故障4小时内恢复。\n二级故障8小时内恢复。")
    assert not sla_deviation_hits("二级故障8小时内恢复。", workflow=wf)
    unknown = gate_issues_for_body("8小时内恢复。", workflow=wf)
    assert any(i["details"]["gate_category"] == "sla_severity_unknown" for i in unknown)
    assert not internal_hard_blockers(unknown)
    unknown = gate_issues_for_body("9小时内恢复。", workflow=wf)
    assert any(i["details"]["gate_category"] == "sla_severity_unknown" for i in unknown)
    assert not internal_hard_blockers(unknown)
    assert internal_hard_blockers(gate_issues_for_body("各级故障8小时内恢复。", workflow=wf))
    row = sla_slots("| 二级故障 | 8小时内恢复 |")
    assert any(s.severity == "major" for s in row)
    assert any(s.severity == "major" for s in sla_slots("1.2 二级故障\n8小时内恢复。"))


def test_matrix_grouping_keeps_blocker_origin_and_distinct_requirement_section():
    issues = [
        {"id": "base", "code": "MATRIX_RESPONSE_MISSING", "requirement_id": "r", "severity": "blocking", "message": "缺少响应"},
        {"id": "R23", "code": "MATRIX_RESPONSE_MISSING", "requirement_id": "r", "chapter_id": "c", "severity": "blocker", "rule_id": "R23", "message": "红线缺少响应"},
        {"id": "map", "code": "MATRIX_MAPPING_MISSING", "requirement_id": "r", "severity": "blocker"},
        {"id": "other", "code": "MATRIX_RESPONSE_MISSING", "requirement_id": "r2", "chapter_id": "c", "severity": "blocker"},
    ]
    result = CheckOrchestratorMixin._aggregate_matrix_hints(issues, {"r": {"chapter_id": "c"}})
    assert len(result) == 3 and result[0]["severity"] == "blocker"
    assert result[0]["chapter_id"] == "c" and result[0]["rule_id"] == "R23"
    assert {l["id"] for l in result[0]["details"]["matrix_issue_links"]} == {"base", "R23"}


def test_technical_internal_export_reports_current_check_blocker():
    from fastapi.testclient import TestClient
    from icg_demo.main import create_app
    from test_reference_flow import login
    from test_technical_sources import _parse_clause, _confirm_plan

    with TestClient(create_app()) as client:
        headers = login(client)
        project_id, _ = _parse_clause(client, headers, "服务方案应包含配置核查、例行巡检。")
        workspace = _confirm_plan(client, headers, project_id)
        chapter_id = workspace["technical_outline"]["chapter_id"]
        repository = client.app.state.service.repository
        def inject(state):
            chapter = state.chapters[chapter_id]
            chapter.content = chapter.content + "\n\n我方按计划核查配置并留存记录。"
            # A critical missing response is a formal submission blocker, not an internal
            # T3/SLA hard-stop. Create an actual check through the HTTP entry point.
            row = next(iter(state.workflows[project_id]["requirements"].values()))
            row.update({"category": "star", "status": "pending", "response": "", "response_origin": "no_evidence"})
            state.projects[project_id].revision += 1
        repository.transaction(inject)
        def current():
            return client.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
        ws = current()
        checked = client.post(f"/api/v1/projects/{project_id}/checks", headers={**headers, "If-Match": str(ws["revision"]), "Idempotency-Key": str(uuid4())}, json={"volume": "technical"})
        assert checked.status_code == 200, checked.text
        check = checked.json()["check"]
        assert any(i["severity"] == "blocker" for i in check["issues"])
        ws = current()
        exported = client.post(f"/api/v1/projects/{project_id}/exports", headers={**headers, "If-Match": str(ws["revision"]), "Idempotency-Key": str(uuid4())}, json={"volume": "technical", "kind": "internal", "check_id": "technical-internal"})
        assert exported.status_code == 200, exported.text
        receipt = exported.json()["export"]
        assert receipt["has_blockers"] is True and receipt["check_id"] == check["id"]
