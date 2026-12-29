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
