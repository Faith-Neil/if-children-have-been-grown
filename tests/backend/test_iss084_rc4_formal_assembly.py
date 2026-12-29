"""Formal RC4 output must not omit an explicit form or unresolved score catalog."""
import pytest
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


def test_formal_released_warning_survives_assembly_offset_but_no_new_copy_can_borrow(client, monkeypatch):
    from icg.domain import export_service as module
    from test_reference_flow import COMMITTED
    flow = TechFlow(client).ready()
    chapter_id = flow.state()["technical_outline"]["chapter_id"]
    # Identical committed occurrences require distinct decisions, even after the
    # assembler adds a cover-heading prefix and thus shifts every source offset.
    warning = "我公司持有ISO9001认证。"
    content = COMMITTED["technical"] + "\n\n" + warning + "\n" + warning
    flow.commit(chapter_id, content)
    check = flow.write("/checks", {"volume": "all"})["check"]
    certs = [issue for issue in check["issues"] if (issue.get("details") or {}).get("gate_category") == "certification"]
    assert len(certs) == 2 and len({issue["id"] for issue in certs}) == 2
    assert len({issue["release_key"] for issue in certs}) == 2
    # Explicitly release only the first identical occurrence. The other remains
    # pending; no aggregate decision or approximate text identity is accepted.
    release = _write(client, flow.headers, flow.id, f'checks/{check["id"]}/issues/{certs[0]["id"]}/release',
                     {"reason": "合成负责人核对第一处独立声明"})
    assert release.status_code == 200, release.text
    check = release.json()["check"]
    assert not next(i for i in check["issues"] if i["id"] == certs[1]["id"]).get("released")
    from conftest import release_releasable_check_issues
    check = release_releasable_check_issues(client, flow.id, check, flow.headers)
    assert check["passed"], check["issues"]
    flow.cross_reviewed("technical")
    finalized = _write(client, flow.headers, flow.id, "volumes/technical/finalize", {"check_id": check["id"]})
    assert finalized.status_code == 200, finalized.text
    payload = {"check_id": check["id"], "kind": "submission", "volume": "all"}
    real_assemble = module.technical_export_parts
    receipt = _write(client, flow.headers, flow.id, "exports", payload)
    assert receipt.status_code == 200, receipt.text
    record = receipt.json()["export"]
    downloaded = client.get(record["volumes"][0]["download_url"], headers=flow.headers)
    assert downloaded.status_code == 200
    from io import BytesIO
    from zipfile import ZipFile
    with ZipFile(BytesIO(downloaded.content)) as document:
        xml = document.read("word/document.xml").decode()
        assert xml.count("ISO9001") == 2
        assert "\ue000" not in xml and "\ue001" not in xml

    # Inject an identical but *uncommitted* occurrence via deterministic form
    # assembly. Marker replay follows the same assembly transform, but must not
    # infer authorization for the new copy by quote or old artifact offset.
    def with_added_copy(*args, **kwargs):
        parts = real_assemble(*args, **kwargs)
        for key in ("raw_markdown", "markdown"):
            parts[key] += "\n" + warning
        return parts
    monkeypatch.setattr(module, "technical_export_parts", with_added_copy)
    blocked = _write(client, flow.headers, flow.id, "exports", payload)
    assert blocked.status_code == 409 and blocked.json()["code"] == "EVIDENCE_GATE_BLOCKED", blocked.text
    assert blocked.json()["details"]["total"] == 1
    assert blocked.json()["details"]["items"][0]["category"] == "certification"

    # A second artifact is a different occurrence, not a relocation. Include
    # the source line itself (rather than a constant) so the replay sees a
    # duplicated provenance marker as well as duplicated content.
    def with_attachment_copy(workflow, title, source, **kwargs):
        parts = real_assemble(workflow, title, source, **kwargs)
        copied = next(line for line in source.splitlines() if "ISO9001" in line)
        parts["raw_attachment"] += "\n" + copied
        parts["attachment"] += "\n" + copied
        return parts
    monkeypatch.setattr(module, "technical_export_parts", with_attachment_copy)
    copied = _write(client, flow.headers, flow.id, "exports", payload)
    assert copied.status_code == 409 and copied.json()["code"] == "EVIDENCE_GATE_BLOCKED", copied.text
    assert any(item["category"] == "certification" for item in copied.json()["details"]["items"])

    # Never carry a release onto a new hard T3 claim.
    def with_added_hard_claim(*args, **kwargs):
        parts = real_assemble(*args, **kwargs)
        for key in ("raw_markdown", "markdown"):
            parts[key] += "\n本承诺不可撤销。"
        return parts
    monkeypatch.setattr(module, "technical_export_parts", with_added_hard_claim)
    hard = _write(client, flow.headers, flow.id, "exports", payload)
    assert hard.status_code == 409 and hard.json()["code"] == "EVIDENCE_GATE_BLOCKED", hard.text
    assert any(item["category"] == "legal_t3" for item in hard.json()["details"]["items"])


def test_formal_committed_person_and_stack_warnings_can_be_independently_released(client):
    from test_reference_flow import COMMITTED
    flow = TechFlow(client).ready()
    chapter_id = flow.state()["technical_outline"]["chapter_id"]
    flow.commit(chapter_id, COMMITTED["technical"] + "\n项目经理：合成甲。\n采用Oracle 19c。")
    check = flow.write("/checks", {"volume": "all"})["check"]
    categories = {(i.get("details") or {}).get("gate_category") for i in check["issues"]}
    assert {"person_name", "foreign_stack"} <= categories
    assert all(i["details"]["span"] for i in check["issues"] if (i.get("details") or {}).get("gate_category") in {"person_name", "foreign_stack"})
    from conftest import release_releasable_check_issues
    check = release_releasable_check_issues(client, flow.id, check, flow.headers)
    assert check["passed"], check["issues"]
    flow.cross_reviewed("technical")
    finalized = _write(client, flow.headers, flow.id, "volumes/technical/finalize", {"check_id": check["id"]})
    assert finalized.status_code == 200, finalized.text
    receipt = _write(client, flow.headers, flow.id, "exports", {"check_id": check["id"], "kind": "submission", "volume": "all"})
    assert receipt.status_code == 200, receipt.text


@pytest.mark.parametrize("wrapper,expected", [("*{}*", 200), ("> {}", 409)])
def test_formal_released_warning_presentation_cleanup_does_not_erase_attribution(client, monkeypatch, wrapper, expected):
    from test_reference_flow import COMMITTED
    flow = TechFlow(client).ready()
    chapter_id = flow.state()["technical_outline"]["chapter_id"]
    warning = "我公司持有ISO9001认证。"
    flow.commit(chapter_id, COMMITTED["technical"] + "\n\n" + wrapper.format(warning))
    check = flow.write("/checks", {"volume": "all"})["check"]
    assert any((issue.get("details") or {}).get("gate_category") == "certification" for issue in check["issues"])
    from conftest import release_releasable_check_issues
    check = release_releasable_check_issues(client, flow.id, check, flow.headers)
    assert check["passed"], check["issues"]
    flow.cross_reviewed("technical")
    finalized = _write(client, flow.headers, flow.id, "volumes/technical/finalize", {"check_id": check["id"]})
    assert finalized.status_code == 200, finalized.text
    payload = {"check_id": check["id"], "kind": "submission", "volume": "all"}
    response = _write(client, flow.headers, flow.id, "exports", payload)
    assert response.status_code == expected, response.text
    if expected == 409:
        assert response.json()["code"] == "EVIDENCE_GATE_BLOCKED"
        return
    from icg.domain import export_service as module
    assemble = module.technical_export_parts

    def duplicate(*args, **kwargs):
        parts = assemble(*args, **kwargs)
        for key in ("raw_markdown", "markdown"):
            parts[key] += "\n" + warning
        return parts
    monkeypatch.setattr(module, "technical_export_parts", duplicate)
    blocked = _write(client, flow.headers, flow.id, "exports", payload)
    assert blocked.status_code == 409 and blocked.json()["code"] == "EVIDENCE_GATE_BLOCKED", blocked.text
    assert blocked.json()["details"]["total"] == 1

    def changed_holder(*args, **kwargs):
        parts = assemble(*args, **kwargs)
        for key in ("raw_markdown", "markdown"):
            parts[key] = parts[key].replace("我公司", "其他公司")
        return parts
    monkeypatch.setattr(module, "technical_export_parts", changed_holder)
    changed = _write(client, flow.headers, flow.id, "exports", payload)
    assert changed.status_code == 409 and changed.json()["code"] == "EVIDENCE_GATE_BLOCKED", changed.text
