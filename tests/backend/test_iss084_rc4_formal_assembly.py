"""Formal RC4 output must not omit an explicit form or unresolved score catalog."""
from test_reference_flow import client, login  # noqa: F401
from test_technical_only import TechFlow
from test_iss084_rc4_compliance import _write
from test_iss084_deviation_and_index_docx import _deviation_workflow, _form
from icg.domain.export_service import technical_export_parts


def test_deterministic_formal_standalone_and_inline_outputs():
    wf = _deviation_workflow()
    row = wf["requirements"]["r1"]
    row.update(text="每月开展一次例行巡检并提交巡检报告", response_type="comply", deviation_reason="")
    form = _form()
    wf["form_requirements"] = [form]
    content = "1.1 巡检服务\n每月对数据库开展一次例行巡检，输出巡检报告。"
    parts = technical_export_parts(wf, "服务方案", content, formal=True)
    assert "投标响应详述" in parts["attachment"] and "巡检报告" in parts["attachment"]
    assert "投标响应详述" not in parts["markdown"]
    form["placement"] = "inline_section"
    wf["technical_outline"]["headings"].append({
        "level": 1, "number": "2", "title": "技术偏离表", "task_id": "t2",
        "rendering_genre": "deviation_table", "form_template_id": form["template_id"]
    })
    parts = technical_export_parts(wf, "服务方案", content + "\n2 技术偏离表\n旧自由正文", formal=True)
    assert "旧自由正文" not in parts["markdown"]
    assert "投标响应详述" in parts["markdown"] and not parts["attachment"]


def test_actual_formal_export_refuses_unmounted_required_form(client):
    from icg.domain.generation_context import writing_source_fingerprint
    flow = TechFlow(client).ready()
    def add_required_form(state):
        wf = state.workflows[flow.id]
        form = _form()
        form["placement"] = "inline_section"
        form["source_ref"] = {"file_id": next(iter(wf["files"])), "page": 1, "quote": "技术偏离表"}
        wf["form_requirements"] = [form]
        chapter_id = wf["technical_outline"]["chapter_id"]
        # Simulate previously confirmed outline that omitted one required form.
        wf["writing_plan"]["chapters"][chapter_id]["confirmed_input_fingerprint"] = writing_source_fingerprint(state, flow.id, chapter_id)
        state.projects[flow.id].revision += 1
    client.app.state.service.repository.transaction(add_required_form)
    check = flow.check_all_volumes()
    flow.cross_reviewed("technical")
    finalized = _write(client, flow.headers, flow.id, "volumes/technical/finalize", {"check_id": check["id"]})
    assert finalized.status_code == 200, finalized.text
    output = _write(client, flow.headers, flow.id, "exports", {"check_id": check["id"], "kind": "submission", "volume": "all"})
    assert output.status_code == 409, output.text
    assert output.json()["code"] == "RULES_INCOMPLETE"
    assert output.json()["details"]["reason"] == "MANDATORY_FORM_MOUNT_MISSING"


def test_acknowledged_incomplete_score_catalog_is_formal_blocker(client):
    flow = TechFlow(client).ready()
    def incomplete(state):
        wf = state.workflows[flow.id]
        wf["scoring_catalog_audit"] = {"incomplete": True}
        wf["scoring_extract_missing"] = True
        # Existing confirmed plan represents explicit internal continuation.
        state.projects[flow.id].revision += 1
    client.app.state.service.repository.transaction(incomplete)
    check = flow.write("/checks", {"volume": "all"})["check"]
    assert not check["passed"]
    assert any(i["code"] == "SCORING_EXTRACT_MISSING" and i["severity"] == "blocker" for i in check["issues"])
    blocked = _write(client, flow.headers, flow.id, "volumes/technical/finalize", {"check_id": check["id"]})
    assert blocked.status_code == 409 and blocked.json()["code"] == "SCORING_EXTRACT_MISSING"
    export = _write(client, flow.headers, flow.id, "exports", {"check_id": check["id"], "kind": "submission", "volume": "all"})
    assert export.status_code in (400, 409)


def test_formal_submission_standalone_deviation_is_downloadable_same_batch(client):
    from io import BytesIO
    from zipfile import ZipFile
    from icg.domain.generation_context import writing_source_fingerprint
    flow = TechFlow(client).ready()
    def complete_form(state):
        wf = state.workflows[flow.id]
        form = _form()
        form["fill_rules"]["scope_mode"] = "deviations_only"
        form["source_ref"] = {"file_id": next(iter(wf["files"])), "page": 1, "quote": "技术偏离表"}
        wf["form_requirements"] = [form]
        outline = wf["technical_outline"]
        chapter_id = outline["chapter_id"]
        body = []
        for heading in outline["headings"]:
            body.append(f'{heading["number"]} {heading["title"]}')
            for rid in heading.get("requirement_ids") or []:
                req = wf["requirements"][rid]
                response = "本项目服务期限为12个月。" if "服务期限" in req["text"] else "每月完成巡检并提交报告，由负责人验收。"
                req.update(response_type="comply", response=response, response_origin="manual")
                body.append(response)
        state.chapters[chapter_id].content = "\n".join(body)
        state.chapters[chapter_id].revision += 1
        wf["writing_plan"]["chapters"][chapter_id]["confirmed_input_fingerprint"] = writing_source_fingerprint(state, flow.id, chapter_id)
        state.projects[flow.id].revision += 1
    client.app.state.service.repository.transaction(complete_form)
    check = flow.check_all_volumes()
    flow.cross_reviewed("technical")
    finalized = _write(client, flow.headers, flow.id, "volumes/technical/finalize", {"check_id": check["id"]})
    assert finalized.status_code == 200, finalized.text
    output = _write(client, flow.headers, flow.id, "exports", {"check_id": check["id"], "kind": "submission", "volume": "all"})
    assert output.status_code == 200, output.text
    receipt = output.json()["export"]
    assert receipt["is_submission"] and receipt["deviation_download_url"]
    extra = client.get(receipt["deviation_download_url"], headers=flow.headers)
    assert extra.status_code == 200, extra.text
    with ZipFile(BytesIO(extra.content)) as document:
        xml = document.read("word/document.xml").decode()
    assert "投标响应详述" in xml and "巡检" in xml
    stored = client.app.state.service.repository.read().workflows[flow.id]["exports"][receipt["id"]]
    assert stored["documents"]["deviation"]["blob"]
