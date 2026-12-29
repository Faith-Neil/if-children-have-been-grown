"""Synthetic RC5 L0/obligation and explicit-anchor regressions."""
from hashlib import sha256

from icg.domain.technical_clause_extract import apply_technical_extract
from icg.domain.technical_digest import build_digest, preflight_scoring_coverage

SERVICE = """第一章 服务需求
1. 设备健康检查：每月需开展设备巡检，并提交巡检报告。
2. 日志分析：对两类终端及控制设备分析日志，提交日志分析报告。
3. 驻场支持：每季度一次提供驻场维护。
4. 培训服务：每年一次，每次两天开展操作培训。
5. 质保服务：质保期不少于一年。
第二章 验收要求
验收总结报告须说明供应商选择结果。
主体工作不得分包。
付款方式：第一季度支付25%；第二季度支付25%；第三季度支付25%；第四季度支付25%。
第三章 投标文件格式
1. 巡检要求：每月提交五份报告。
"""

def _workflow(pages):
    return {"files": {"f": {"file_role": "tender", "version_no": 2,
                            "pages": [{"text": page} for page in pages]}}, "requirements": {}}


def test_service_list_and_independent_obligation_spans_end_to_end():
    workflow = _workflow([SERVICE])
    apply_technical_extract(workflow, "f", [SERVICE], set())
    digest = build_digest(workflow)
    anchors = digest["requirement_anchors"]
    explicit = [item for item in anchors if item["kind"] == "explicit_requirement"]
    assert [item["number"] for item in explicit] == list("12345")
    assert [item["title"] for item in explicit] == ["设备健康检查", "日志分析", "驻场支持", "培训服务", "质保服务"]
    assert all(item["file_version"] == 2 and item["status"] == "verified" for item in anchors)
    assert len({item["id"] for item in anchors}) == len(anchors)
    assert all(SERVICE[item["start"]:item["end"]] == item["quote"] and
               sha256(item["quote"].encode()).hexdigest() == item["source_hash"] for item in anchors)
    assert not any("五份" in item["quote"] for item in anchors)
    assert all(item["digest_ids"] for item in explicit)
    obligations = [item for item in anchors if item["kind"] == "independent_obligation"]
    assert any("验收总结报告" in item["text"] and item["digest_ids"] for item in obligations)
    assert any("不得分包" in item["text"] and item["volume"] == "business" for item in obligations)
    payment = next(item for item in obligations if "付款方式" in item["text"])
    assert payment["volume"] == "business" and not payment["digest_ids"]
    assert payment["text"].count("25%") == 4
    assert all(item["requirement_ids"] for item in obligations)


def test_same_name_independent_rows_do_not_merge_and_score_does_not_steal():
    page = """服务内容
| 序号 | 服务名称 | 服务要求 |
| 1 | 设备巡检 | 提供月度设备巡检并提交记录 |
| 2 | 设备巡检 | 提供月度设备巡检并提交记录及高压设备检验报告 |
评标办法
技术部分（五分）
| 评分因素 | 分值 | 评分标准 |
| 设备巡检 | 5 | 巡检方案完整得5分 |
"""
    workflow = _workflow([page])
    apply_technical_extract(workflow, "f", [page], set())
    digest = build_digest(workflow)
    anchors = digest["requirement_anchors"]
    assert len(anchors) == 2
    assert all(len(anchor["requirement_ids"]) == 1 for anchor in anchors)
    assert len({anchor["requirement_ids"][0] for anchor in anchors}) == 2
    assert all(len(anchor["digest_ids"]) == 1 and anchor["digest_ids"][0].startswith("T-") for anchor in anchors)
    assert len(digest["scoring"]) == 1 and digest["scoring"][0]["score"] == 5
    assert preflight_scoring_coverage([page])["observed_totals"]["technical"] == 5


def test_missing_matrix_rows_and_superseded_sources_are_honest():
    workflow = _workflow([SERVICE])
    workflow["files"]["old"] = {"file_role": "tender", "superseded_by": "f", "pages": [{"text": SERVICE}]}
    workflow["files"]["sample"] = {"file_role": "attachment", "pages": [{"text": SERVICE}]}
    digest = build_digest(workflow)
    assert len(digest["requirement_anchors"]) == 8
    assert all(item["status"] == "unresolved" and item["file_id"] == "f" for item in digest["requirement_anchors"])
    assert not any(item["requirement_ids"] for item in digest["requirement_anchors"])
    assert len(digest["source_map"]["unresolved"]) == 8


def test_model_summary_does_not_replace_actual_scope_and_payment():
    workflow = _workflow([SERVICE])
    payload = {"items": [
        {"text": "仅分析终端日志", "kind": "spec", "page": 1,
         "quote": "对两类终端及控制设备分析日志，提交日志分析报告。"},
        {"text": "质保期半年", "kind": "spec", "page": 1, "quote": "质保期不少于一年。"}
    ]}
    apply_technical_extract(workflow, "f", [SERVICE], set(), model_payload=payload)
    digest = build_digest(workflow)
    texts = [row["text"] for row in workflow["requirements"].values() if row["status"] != "rejected"]
    assert not any("仅分析终端日志" in text or "质保期半年" in text for text in texts)
    assert any("两类终端及控制设备" in text for text in texts)
    assert any("质保期不少于一年" in text for text in texts)
    assert all(anchor["status"] == "verified" for anchor in digest["requirement_anchors"])


def test_structural_heading_maps_child_prose_not_an_empty_obligation():
    page = """功能要求
1. 设备巡检
服务商每月须现场巡检并提交记录。
2. 安全配置
实施前须形成配置基线并提交审批。
验收要求
验收总结报告必须注明验收范围。
"""
    workflow = _workflow([page])
    apply_technical_extract(workflow, "f", [page], set())
    digest = build_digest(workflow)
    parents = [item for item in digest["requirement_anchors"] if item["kind"] == "explicit_requirement"]
    assert [item["title"] for item in parents] == ["设备巡检", "安全配置"]
    assert all(item["status"] == "verified" and len(item["digest_ids"]) == 1 for item in parents)
    for parent in parents:
        child, = [item for item in digest["requirement_anchors"] if item["parent_id"] == parent["id"]]
        assert child["digest_ids"] == parent["digest_ids"]
    assert not any(row["text"] in ("设备巡检", "安全配置") for row in workflow["requirements"].values())


def test_form_optional_language_and_malformed_titles():
    from icg.domain.form_template_extract import extract_formal_deliverables, _is_form_heading, extract_form_requirements

    assert not extract_formal_deliverables("供应商可能提供检测报告。")
    assert not extract_formal_deliverables("供应商可能需要提交检测报告。")
    assert extract_formal_deliverables("供应商必须提供检测报告。")
    assert not _is_form_heading("| 成立时间")
    assert not _is_form_heading("2 3 4…")
    assert _is_form_heading("2. 服务应答表")
    forms = extract_form_requirements(["投标文件每页均须加盖公章。"], "f")["items"]
    seals = [item for item in forms if item["genre"] == "signature_seal"]
    assert seals and all(item["title"] == "签署盖章要求" for item in seals)


def test_actual_parse_entrypoint_exposes_source_backed_requirement_rows():
    from uuid import uuid4
    from fastapi.testclient import TestClient
    from icg_demo.main import create_app
    from test_reference_flow import login
    from test_technical_sources import _docx, _project, _upload

    with TestClient(create_app()) as client:
        headers = login(client)
        project_id, revision = _project(client, headers)
        uploaded = _upload(client, headers, project_id, revision, "合成服务要求.docx", content=_docx(SERVICE))
        assert uploaded.status_code == 200, uploaded.text
        workspace = client.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
        parsed = client.post(f"/api/v1/projects/{project_id}/parse", headers={
            **headers, "If-Match": str(workspace["revision"]), "Idempotency-Key": str(uuid4()),
        }, json={})
        assert parsed.status_code == 200, parsed.text
        workspace = client.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
        rows = workspace["requirements"]
        assert any("每季度一次提供驻场维护" in row["text"] for row in rows)
        assert any("验收总结报告须说明" in row["text"] for row in rows)
        assert any("主体工作不得分包" in row["text"] and row["volume"] == "business" for row in rows)
        assert any(row["text"].count("25%") == 4 and row["volume"] == "business" for row in rows)
        assert any("质保期不少于一年" in row["text"] for row in rows)



def test_actual_parse_same_text_two_physical_service_rows_are_not_auto_merged():
    from uuid import uuid4
    from fastapi.testclient import TestClient
    from icg_demo.main import create_app
    from test_reference_flow import login
    from test_technical_sources import _docx, _project, _upload

    page = """服务要求
| 序号 | 服务名称 | 服务要求 |
| 1 | 终端巡检 | 每月完成设备巡检并提交报告。 |
| 2 | 控制设备巡检 | 每月完成设备巡检并提交报告。 |
"""
    with TestClient(create_app()) as client:
        headers = login(client)
        project_id, revision = _project(client, headers)
        uploaded = _upload(client, headers, project_id, revision, "合成巡检项目.docx", content=_docx(page))
        assert uploaded.status_code == 200, uploaded.text
        workspace = client.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
        parsed = client.post(f"/api/v1/projects/{project_id}/parse", headers={
            **headers, "If-Match": str(workspace["revision"]), "Idempotency-Key": str(uuid4()),
        }, json={})
        assert parsed.status_code == 200, parsed.text
        workspace = client.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
        rows = [row for row in workspace["requirements"] if row["text"] == "每月完成设备巡检并提交报告。"]
        assert len(rows) == 2
        assert all(not row.get("merged_into") and row["status"] != "rejected" for row in rows)
        anchors = workspace["tender_digest"]["requirement_anchors"]
        assert [item["title"] for item in anchors] == ["终端巡检", "控制设备巡检"]
        assert all(item["status"] == "verified" and len(item["digest_ids"]) == 1 for item in anchors)
        assert anchors[0]["requirement_ids"][0] != anchors[1]["requirement_ids"][0]


def test_structural_acceptance_heading_and_global_duration_stay_source_exact():
    page = """服务期限：12个月
功能要求
1. 运行报告：须提供运行报告服务并提交记录。
验收要求
验收总结报告须说明验收结果。
"""
    workflow = _workflow([page])
    apply_technical_extract(workflow, "f", [page], set())
    digest = build_digest(workflow)
    assert all(row["text"] != "验收要求" and (row.get("source") or {}).get("quote") != "验收要求"
               for row in workflow["requirements"].values())
    duration = next(item for item in digest["requirement_anchors"] if item["text"] == "服务期限：12个月")
    assert duration["kind"] == "independent_obligation" and duration["status"] == "verified"
    assert duration["digest_ids"]
    report = next(item for item in digest["requirement_anchors"] if "验收总结报告" in item["text"])
    assert report["status"] == "verified" and report["text"] == "验收总结报告须说明验收结果。"


def test_mixed_separated_technical_and_subcontract_duties_keep_separate_spans():
    page = """功能要求
1. 巡检服务：供应商应开展季度现场巡检；主体工作不得分包。
2. 驻场支持：供应商应提供季度驻场服务不得分包。
"""
    workflow = _workflow([page])
    apply_technical_extract(workflow, "f", [page], set())
    digest = build_digest(workflow)
    parent, unresolved = [item for item in digest["requirement_anchors"] if item["kind"] == "explicit_requirement"]
    children = [item for item in digest["requirement_anchors"] if item["parent_id"] == parent["id"]]
    assert len(children) == 2 and {item["volume"] for item in children} == {"technical", "business"}
    assert all(page[item["start"]:item["end"]] == item["quote"] for item in children)
    assert next(item for item in children if item["volume"] == "technical")["digest_ids"]
    assert not next(item for item in children if item["volume"] == "business")["digest_ids"]
    assert parent["status"] == "verified"
    assert unresolved["status"] == "unresolved" and unresolved["unresolved_reason"] == "mixed_technical_and_subcontract_scope"


def test_legacy_global_duration_fact_is_verified_without_manufactured_requirement():
    from icg.domain.requirement_mirror_outline import active_anchors

    page = "服务期限：12个月。\n验收总结报告须明确验收结果。\n质保期不少于一年。"
    workflow = _workflow([page])
    fact = {"id": "fact-duration", "key": "服务期限", "value": "12", "unit": "个月", "status": "confirmed",
            "source": {"file_id": "f", "page": 1, "quote": "服务期限：12个月。"}}
    workflow["facts"] = {fact["id"]: fact}
    digest = build_digest(workflow)
    contextual = next(item for item in digest["requirement_anchors"] if item["text"].startswith("服务期限"))
    assert contextual["status"] == "verified" and contextual["contextual_fact"] is True
    assert contextual["fact_ids"] == ["fact-duration"] and contextual["requirement_ids"] == contextual["digest_ids"] == []
    unresolved = {item["id"] for item in active_anchors(digest)}
    assert len(unresolved) == 2 and contextual["id"] not in unresolved
    for patch in ({"value": "13"}, {"status": "pending"}, {"key": "质保期"},
                  {"source": {"file_id": "f", "page": 2, "quote": "服务期限：12个月。"}}):
        workflow["facts"][fact["id"]] = {**fact, **patch}
        digest = build_digest(workflow)
        missing = next(item for item in digest["requirement_anchors"] if item["text"].startswith("服务期限"))
        assert missing["status"] == "unresolved" and not missing.get("contextual_fact")
    # Fresh technical parse keeps the real obligation and its digest ID, even
    # if the old context fact happens to remain in this project's facts.
    workflow["facts"][fact["id"]] = fact
    apply_technical_extract(workflow, "f", [page], set())
    digest = build_digest(workflow)
    fresh = next(item for item in digest["requirement_anchors"] if item["text"].startswith("服务期限"))
    assert fresh["requirement_ids"] and fresh["digest_ids"] and not fresh.get("contextual_fact")


def test_numbered_form_sealing_veto_is_not_narrative_anchor():
    from icg.domain.requirement_mirror_outline import active_anchors

    page = """技术要求
1. 提供每月设备巡检并提交报告。
2. 投标文件未按要求盖章的，视为无效投标。
3. 故障须在2小时内响应，否则否决其投标。
"""
    workflow = _workflow([page])
    apply_technical_extract(workflow, "f", [page], set())
    digest = build_digest(workflow)
    sealing = next(item for item in digest["requirement_anchors"] if "盖章" in item["text"])
    assert sealing["volume"] == "business" and sealing["kind"] == "form_rejection"
    assert sealing["requirement_ids"] and not sealing["digest_ids"]
    assert any("盖章" in line for line in workflow["technical_sidecars"]["rejection_lines"])
    assert all("盖章" not in item["text"] for item in active_anchors(digest))
    assert any("故障" in item["text"] for item in active_anchors(digest))


def test_actual_legacy_plan_route_keeps_confirmed_duration_fact_context():
    from fastapi.testclient import TestClient
    from icg_demo.main import create_app
    from test_reference_flow import ProjectFlow
    from test_iss084_outline_mode_switch import _mode_payload, _seed_technical_scoring

    with TestClient(create_app()) as client:
        flow = ProjectFlow(client).ready()
        chapter = _seed_technical_scoring(client, flow)
        flow.write("/plan", _mode_payload(flow, chapter, "scoring_mirror"))
        workflow = client.app.state.service.repository.read().workflows[flow.id]
        contextual = next(item for item in workflow["tender_digest"]["requirement_anchors"]
                          if item["text"].startswith("服务期限"))
        assert contextual["status"] == "verified" and contextual["contextual_fact"]
        assert contextual["fact_ids"] and not contextual["requirement_ids"] and not contextual["digest_ids"]
        assert workflow["technical_outline"]["outline_mode"] == "scoring_mirror"


CONDITIONAL_AND_CHECKLIST = """技术要求
6.1 数据库巡检
6.2 现场支持：每季度一次驻场维护。
（未要求驻场的标段不含本条）
6.3 现场支持：每季度一次驻场维护。
6.4 设备调优
6.5 实施前须提供远程技术支持并提交记录。
"""


def test_conditional_source_exempts_only_exact_physical_duty_not_same_name_sibling():
    from icg.domain.requirement_mirror_outline import active_anchors
    from icg.domain.technical_digest_outline import plan_technical_outline

    workflow = _workflow([CONDITIONAL_AND_CHECKLIST])
    apply_technical_extract(workflow, "f", [CONDITIONAL_AND_CHECKLIST], set())
    digest = build_digest(workflow)
    by_number = {anchor["number"]: anchor for anchor in digest["requirement_anchors"]}
    exempt = by_number["6.2"]
    active = by_number["6.3"]
    assert exempt["status"] == "exempted" and exempt["exemption_reason"] == "service_conditional_exempted"
    assert exempt["exempted_requirement_ids"] and not exempt["digest_ids"] and not exempt["requirement_ids"]
    exempted_row = workflow["requirements"][exempt["exempted_requirement_ids"][0]]
    assert exempted_row["service_conditional_exempted"]
    assert exempted_row["source"]["quote"] == exempt["quote"]
    assert active["status"] == "verified" and active["requirement_ids"] and active["digest_ids"]
    active_row = workflow["requirements"][active["requirement_ids"][0]]
    assert not active_row.get("service_conditional_exempted")
    assert by_number["6.1"]["text"] == "数据库巡检" and by_number["6.1"]["digest_ids"]
    assert by_number["6.4"]["text"] == "设备调优" and by_number["6.4"]["digest_ids"]
    assert all(item["number"] != "6.2" for item in active_anchors(digest))
    assert not any(item.get("anchor_id") == exempt["id"] for item in digest["source_map"]["unresolved"])
    plan = plan_technical_outline(workflow)
    assert plan["validation"]["passed"], plan
    assert exempted_row["id"] not in {rid for h in plan["headings"] for rid in h.get("requirement_ids") or []}
    assert active_row["id"] in {rid for h in plan["headings"] for rid in h.get("requirement_ids") or []}

    # A stale, unproven flag on the same-name active row is NOT a verified
    # exemption and may not suppress its source anchor from confirmation.
    active_row["service_conditional_exempted"] = True
    digest = build_digest(workflow)
    assert next(a for a in digest["requirement_anchors"] if a["number"] == "6.3")["status"] == "unresolved"
    failed = plan_technical_outline(workflow)
    assert not failed["headings"] and workflow["outline_model_error"]["stage"] == "anchors"


def test_actual_parent_heading_requires_real_hierarchy_and_mixed_exempt_children():
    from icg.domain.requirement_mirror_outline import active_anchors

    page = """技术要求
1. 数据库巡检
2. 现场保障任务
2.1 现场支持：每季度一次驻场维护。
（未要求驻场的标段不含本条）
2.2 远程支持：须提供远程维护并提交记录。
3. 设备调优
"""
    workflow = _workflow([page])
    apply_technical_extract(workflow, "f", [page], set())
    digest = build_digest(workflow)
    by_number = {anchor["number"]: anchor for anchor in digest["requirement_anchors"]}
    assert not by_number["1"]["heading_only"] and not by_number["3"]["heading_only"]
    assert by_number["1"]["digest_ids"] and by_number["3"]["digest_ids"]
    assert by_number["2"]["heading_only"] and by_number["2"]["status"] == "verified"
    assert by_number["2.1"]["status"] == "exempted" and by_number["2.2"]["status"] == "verified"
    assert by_number["2"]["requirement_ids"] == by_number["2.2"]["requirement_ids"]
    assert {a["number"] for a in active_anchors(digest)} == {"1", "2", "2.2", "3"}


def test_all_exempt_structural_parent_keeps_audit_but_no_empty_outline_leaf():
    from icg.domain.requirement_mirror_outline import active_anchors

    page = """技术要求
1. 现场值守
1.1 每季度一次驻场维护。
（未要求驻场的标段不含本条）
2. 数据库巡检
3. 须提供远程技术支持。
"""
    workflow = _workflow([page])
    apply_technical_extract(workflow, "f", [page], set())
    digest = build_digest(workflow)
    by_number = {anchor["number"]: anchor for anchor in digest["requirement_anchors"]}
    assert by_number["1"]["heading_only"] and by_number["1"]["status"] == "exempted"
    assert by_number["1"]["exemption_reason"] == "all_child_obligations_conditionally_exempted"
    assert by_number["1"]["exempted_requirement_ids"] == by_number["1.1"]["exempted_requirement_ids"]
    assert {a["number"] for a in active_anchors(digest)} == {"2", "3"}


def test_actual_parse_and_confirm_preserves_short_checklist_excludes_conditional_duty():
    from io import BytesIO
    from docx import Document
    from fastapi.testclient import TestClient
    from icg_demo.main import create_app
    from test_reference_flow import ProjectFlow, synthetic_history

    with TestClient(create_app()) as client:
        flow = ProjectFlow(client)
        repo = client.app.state.service.repository
        repo.transaction(lambda state: state.project_teams[flow.id].update(volume_mode="technical_only"))
        document = Document()
        tender = ("合成招标文件\n招标编号：SYNTH-001\n投标截止时间：2026-12-31T17:00:00+08:00\n"
                  "服务期限：12个月\n" + CONDITIONAL_AND_CHECKLIST)
        for line in tender.splitlines():
            document.add_paragraph(line)
        artifact = BytesIO()
        document.save(artifact)
        flow.upload(artifact.getvalue(), "合成巡检清单.docx")
        with synthetic_history():
            result = flow.write("/parse", {})
        assert result["job"]["status"] == "completed"
        for row in flow.state()["requirements"]:
            flow.write("/requirements/" + row["id"], {"status": "confirmed", "response_type": "comply"}, "PATCH")
        for fact in flow.state()["facts"]:
            flow.write("/facts/" + fact["id"], {"status": "confirmed"}, "PATCH")
        flow.write("/parse/confirm", {})
        first = flow.state()
        outline = first["technical_outline"]
        assert outline is not None and outline["outline_source"] == "requirement_mirror"
        assert outline["plan_validation"]["anchor_audit"]["passed"]
        snapshot = repo.read().workflows[flow.id]["tender_digest"]
        by_number = {anchor["number"]: anchor for anchor in snapshot["requirement_anchors"]}
        assert by_number["6.2"]["status"] == "exempted"
        assert by_number["6.3"]["status"] == "verified"
        titles = [h["title"] for h in outline["headings"]]
        assert "数据库巡检" in titles and "设备调优" in titles
        ids = {rid for heading in outline["headings"] for rid in heading.get("requirement_ids") or []}
        assert not ids.intersection(by_number["6.2"]["exempted_requirement_ids"])
        assert ids.issuperset(by_number["6.3"]["requirement_ids"])
        chapter = next(c for c in first["chapters"] if c["volume"] == "technical")
        payload = {"scope": "technical", "chapters": [{"id": chapter["id"], "title": chapter["title"], "volume": "technical"}],
                   "outline_title": outline["title"], "outline_headings": [
                       {"level": h["level"], "title": h["title"], "task_id": h.get("task_id"),
                        "requirement_ids": h.get("requirement_ids") or []} for h in outline["headings"]],
                   "confirm_outline": True}
        flow.write("/plan", payload)
        assert flow.state()["plan_confirmed"]


def test_independent_warranty_or_business_duty_does_not_erase_preceding_short_leaf():
    page = """服务要求
1. 数据库巡检
质保期不少于一年。
2. 设备调优
供应商不得转包或分包。
3. 安全配置
实施前须形成配置基线并提交审批。
"""
    workflow = _workflow([page])
    apply_technical_extract(workflow, "f", [page], set())
    digest = build_digest(workflow)
    by_number = {anchor["number"]: anchor for anchor in digest["requirement_anchors"] if anchor["number"]}
    assert by_number["1"]["digest_ids"] and by_number["2"]["digest_ids"]
    assert not by_number["1"]["heading_only"] and not by_number["2"]["heading_only"]
    warranty = next(anchor for anchor in digest["requirement_anchors"] if "质保期" in anchor["text"])
    subcontract = next(anchor for anchor in digest["requirement_anchors"] if "分包" in anchor["text"])
    assert not warranty["parent_id"] and not subcontract["parent_id"]
    assert warranty["digest_ids"] and subcontract["volume"] == "business"
    assert by_number["3"]["heading_only"] and by_number["3"]["digest_ids"]


def test_stale_or_inactive_exemption_row_is_not_proof():
    from copy import deepcopy

    workflow = _workflow([CONDITIONAL_AND_CHECKLIST])
    apply_technical_extract(workflow, "f", [CONDITIONAL_AND_CHECKLIST], set())
    digest = build_digest(workflow)
    exempt = next(a for a in digest["requirement_anchors"] if a["number"] == "6.2")
    rid = exempt["exempted_requirement_ids"][0]
    assert exempt["status"] == "exempted"
    for patch in ({"source_stale": "changed source"}, {"unreadable": True},
                  {"status": "rejected"}, {"effective_status": "superseded"}, {"merged_into": "other"}):
        candidate = deepcopy(workflow)
        candidate["requirements"][rid].update(patch)
        projection = build_digest(candidate)
        anchor = next(a for a in projection["requirement_anchors"] if a["id"] == exempt["id"])
        assert anchor["status"] == "unresolved", patch
        assert not anchor.get("exempted_requirement_ids")


def test_detached_independent_warranty_continuation_does_not_reattach_old_leaf():
    page = """技术要求
1. 数据库巡检
质保期不少于一年。
供应商应提交质保报告。
2. 日志分析
"""
    workflow = _workflow([page])
    apply_technical_extract(workflow, "f", [page], set())
    digest = build_digest(workflow)
    inspection = next(a for a in digest["requirement_anchors"] if a["number"] == "1")
    warranty = next(a for a in digest["requirement_anchors"] if "质保期" in a["text"])
    continuation = next(a for a in digest["requirement_anchors"] if "质保报告" in a["text"])
    assert inspection["digest_ids"] and not inspection["heading_only"]
    assert continuation["parent_id"] == warranty["id"] and warranty["digest_ids"]
    assert inspection["id"] not in {warranty["parent_id"], continuation["parent_id"]}


def test_no_onsite_fact_does_not_exempt_actual_remote_service():
    from icg.domain.requirement_mirror_outline import active_anchors

    page = """服务要求
6.1 本项目未要求驻场，须提供远程技术支持。
6.2 数据库巡检
"""
    workflow = _workflow([page])
    apply_technical_extract(workflow, "f", [page], set())
    digest = build_digest(workflow)
    by_number = {anchor["number"]: anchor for anchor in digest["requirement_anchors"]}
    assert by_number["6.1"]["status"] == "verified"
    assert not workflow["requirements"][by_number["6.1"]["requirement_ids"][0]].get("service_conditional_exempted")
    assert {a["number"] for a in active_anchors(digest)} == {"6.1", "6.2"}


DETACHED_WARRANTY_AND_MODAL_PARENT = """技术要求
6.1 每季度一次驻场维护。
现场人员须登记出入记录。
（未要求驻场的标段不含本条）
质保期不少于一年。
供应商应提交质保报告。
6.2 须提供远程技术支持。
1. 需支持离线部署
1.1 须提供安装包。
2. 部署需求
2.1 须提交部署配置清单。
"""


def test_detached_warranty_cuts_onsite_exemption_but_own_continuation_stays_scoped():
    from icg.domain.requirement_mirror_outline import active_anchors
    from icg.domain.technical_digest_outline import plan_technical_outline

    workflow = _workflow([DETACHED_WARRANTY_AND_MODAL_PARENT])
    apply_technical_extract(workflow, "f", [DETACHED_WARRANTY_AND_MODAL_PARENT], set())
    digest = build_digest(workflow)
    by_number = {anchor["number"]: anchor for anchor in digest["requirement_anchors"] if anchor["number"]}
    onsite = by_number["6.1"]
    onsite_child = next(a for a in digest["requirement_anchors"] if "出入记录" in a["text"])
    warranty = next(a for a in digest["requirement_anchors"] if "质保期" in a["text"])
    warranty_child = next(a for a in digest["requirement_anchors"] if "质保报告" in a["text"])
    assert onsite["status"] == onsite_child["status"] == "exempted"
    assert onsite_child["parent_id"] == onsite["id"]
    assert warranty["status"] == warranty_child["status"] == "verified"
    assert not warranty["parent_id"] and warranty_child["parent_id"] == warranty["id"]
    assert warranty["digest_ids"] and warranty_child["digest_ids"]
    assert not any(workflow["requirements"][rid].get("service_conditional_exempted")
                   for rid in warranty["requirement_ids"])
    assert by_number["6.2"]["status"] == "verified"
    active_ids = {a["id"] for a in active_anchors(digest)}
    assert {warranty["id"], warranty_child["id"], by_number["6.2"]["id"]} <= active_ids
    assert not {onsite["id"], onsite_child["id"]} & active_ids
    plan = plan_technical_outline(workflow)
    assert plan["validation"]["passed"], plan
    mounted = {rid for h in plan["headings"] for rid in h.get("requirement_ids") or []}
    assert mounted.issuperset(warranty["requirement_ids"])


def test_modal_xu_parent_keeps_own_obligation_but_demand_heading_has_only_children():
    page = """服务要求
1. 需支持离线部署
1.1 须提供安装包。
2. 部署需求
2.1 须提交部署配置清单。
"""
    workflow = _workflow([page])
    apply_technical_extract(workflow, "f", [page], set())
    digest = build_digest(workflow)
    by_number = {anchor["number"]: anchor for anchor in digest["requirement_anchors"]}
    modal = by_number["1"]
    assert not modal["heading_only"]
    own = set(modal["requirement_ids"]) - set(by_number["1.1"]["requirement_ids"])
    assert len(own) == 1
    assert workflow["requirements"][next(iter(own))]["text"] == "需支持离线部署"
    assert by_number["1.1"]["digest_ids"]
    neutral = by_number["2"]
    assert neutral["heading_only"]
    assert neutral["requirement_ids"] == by_number["2.1"]["requirement_ids"]
    assert not any(row["text"] == "部署需求" for row in workflow["requirements"].values())


def test_actual_parse_plan_confirmation_does_not_hide_warranty_or_modal_parent():
    from io import BytesIO
    from docx import Document
    from fastapi.testclient import TestClient
    from icg_demo.main import create_app
    from test_reference_flow import ProjectFlow, synthetic_history

    with TestClient(create_app()) as client:
        flow = ProjectFlow(client)
        repo = client.app.state.service.repository
        repo.transaction(lambda state: state.project_teams[flow.id].update(volume_mode="technical_only"))
        document = Document()
        tender = ("合成招标文件\n招标编号：SYNTH-001\n投标截止时间：2026-12-31T17:00:00+08:00\n"
                  "服务期限：12个月\n" + DETACHED_WARRANTY_AND_MODAL_PARENT)
        for line in tender.splitlines():
            document.add_paragraph(line)
        artifact = BytesIO()
        document.save(artifact)
        flow.upload(artifact.getvalue(), "合成义务清单.docx")
        with synthetic_history():
            result = flow.write("/parse", {})
        assert result["job"]["status"] == "completed"
        for row in flow.state()["requirements"]:
            flow.write("/requirements/" + row["id"], {"status": "confirmed", "response_type": "comply"}, "PATCH")
        for fact in flow.state()["facts"]:
            flow.write("/facts/" + fact["id"], {"status": "confirmed"}, "PATCH")
        flow.write("/parse/confirm", {})
        first = flow.state()
        outline = first["technical_outline"]
        assert outline is not None and outline["outline_source"] == "requirement_mirror"
        assert outline["plan_validation"]["anchor_audit"]["passed"]
        snapshot = repo.read().workflows[flow.id]["tender_digest"]
        by_number = {anchor["number"]: anchor for anchor in snapshot["requirement_anchors"] if anchor["number"]}
        warranty = next(a for a in snapshot["requirement_anchors"] if "质保期" in a["text"])
        modal = by_number["1"]
        own_ids = set(modal["requirement_ids"]) - set(by_number["1.1"]["requirement_ids"])
        assert own_ids and warranty["status"] == "verified"
        mounted = {rid for h in outline["headings"] for rid in h.get("requirement_ids") or []}
        assert own_ids <= mounted and set(warranty["requirement_ids"]) <= mounted
        assert not mounted.intersection(by_number["6.1"]["exempted_requirement_ids"])
        chapter = next(c for c in first["chapters"] if c["volume"] == "technical")
        payload = {"scope": "technical", "chapters": [{"id": chapter["id"], "title": chapter["title"], "volume": "technical"}],
                   "outline_title": outline["title"], "outline_headings": [
                       {"level": h["level"], "title": h["title"], "task_id": h.get("task_id"),
                        "requirement_ids": h.get("requirement_ids") or []} for h in outline["headings"]],
                   "confirm_outline": True}
        flow.write("/plan", payload)
        assert flow.state()["plan_confirmed"]


def test_detached_warranty_before_nested_numbered_sibling_remains_active():
    from icg.domain.requirement_mirror_outline import active_anchors

    page = """技术要求
6.1 运维保障
6.1.1 每季度一次驻场维护。
（未要求驻场的标段不含本条）
质保期不少于一年。
6.1.2 须提供远程技术支持。
6.2 日志分析
"""
    workflow = _workflow([page])
    apply_technical_extract(workflow, "f", [page], set())
    digest = build_digest(workflow)
    by_number = {a["number"]: a for a in digest["requirement_anchors"] if a["number"]}
    warranty = next(a for a in digest["requirement_anchors"] if "质保期" in a["text"])
    assert by_number["6.1.1"]["status"] == "exempted"
    assert by_number["6.1.2"]["status"] == "verified"
    assert by_number["6.1"]["status"] == "verified" and by_number["6.1"]["heading_only"]
    assert warranty["status"] == "verified" and not warranty["parent_id"]
    assert warranty["digest_ids"] and all(not workflow["requirements"][rid].get("service_conditional_exempted")
                                            for rid in warranty["requirement_ids"])
    assert warranty["id"] in {a["id"] for a in active_anchors(digest)}
