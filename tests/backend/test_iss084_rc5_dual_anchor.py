"""RC5: visible physical service anchors, score-first hybrid and fail-closed edits.

All fixture source text is synthetic; no actual tender/customer material.
"""
from collections import Counter
from copy import deepcopy
from types import SimpleNamespace

import pytest

from icg.domain.requirement_mirror_outline import anchor_audit
from icg.domain.scoring_mirror_outline import build_scoring_mirror_tree, select_outline_mode
from icg.domain.technical_digest_outline import plan_technical_outline
from icg.domain.technical_source_map import scan_requirement_anchors


TITLES = ["监测巡查", "设备清洁", "参数记录", "故障恢复", "安全核验", "数据备份", "人员培训", "运行报告"]


def workflow_of_list():
    lines = ["技术要求"] + [f"{i}、{title}：须提供{title}服务并提交记录。" for i, title in enumerate(TITLES, 1)]
    lines += ["验收要求", "验收总结报告须说明验收结果。"]
    page = "\n".join(lines)
    workflow = {"files": {"f": {"file_role": "tender", "pages": [{"text": page}]}}, "requirements": {}}
    anchors = scan_requirement_anchors([page], "f")
    assert len(anchors) == 9
    for idx, anchor in enumerate(anchors):
        rid = f"r{idx}"
        workflow["requirements"][rid] = {
            "id": rid, "status": "pending", "technical_clause": True, "section_kind": "spec",
            "text": anchor["text"], "source": {"file_id": "f", "page": 1,
                                               "quote": anchor["quote"], "requirement_anchor": anchor},
        }
    return workflow


def test_source_list_is_actual_primary_skeleton_one_pass_without_topic_model():
    workflow = workflow_of_list()

    class NoTopicCall:
        is_local = True
        is_real_model = True
        base_url = ""
        def suggest(self, *args, **kwargs):
            pytest.fail("fully anchored source list must not request a free-form skeleton")

    plan = plan_technical_outline(workflow, NoTopicCall())
    assert workflow["outline_source"] == "requirement_mirror", workflow.get("outline_model_error")
    assert not workflow["tree_model_failed"]
    assert plan["validation"]["passed"], plan["validation"]
    assert [h["title"] for h in plan["headings"] if h["level"] == 1] == TITLES + ["验收总结报告须说明验收结果。"]
    assert Counter(rid for h in plan["headings"] for rid in h.get("requirement_ids") or []) == Counter(workflow["requirements"].keys())
    assert plan["validation"]["anchor_audit"]["passed"]
    # Title-only or relocation cannot pretend the original source is covered.
    edited = deepcopy(plan["headings"])
    edited[0]["title"] = "通用技术方案"
    assert not anchor_audit(workflow["tender_digest"], edited)["passed"]
    edited = deepcopy(plan["headings"])
    edited[0]["requirement_ids"], edited[1]["requirement_ids"] = edited[1]["requirement_ids"], edited[0]["requirement_ids"]
    assert not anchor_audit(workflow["tender_digest"], edited)["passed"]


def test_unresolved_source_list_not_silently_topic_fallback():
    workflow = workflow_of_list()
    del workflow["requirements"]["r2"]
    plan = plan_technical_outline(workflow)
    assert plan["headings"] == []
    assert workflow["tree_model_failed"]
    assert workflow["outline_model_error"]["stage"] == "anchors"
    assert workflow["outline_model_error"]["unresolved_anchor_ids"]


def test_hybrid_score_order_source_children_and_independent_obligation():
    workflow = workflow_of_list()
    initial = plan_technical_outline(workflow)
    assert initial["validation"]["passed"]
    digest = deepcopy(workflow["tender_digest"])
    for rid, title in [("s1", "维修方案"), ("s2", "培训方案")]:
        workflow["requirements"][rid] = {
            "id": rid, "technical_clause": True, "status": "pending", "section_kind": "scoring",
            "score_item": title, "score": 5, "text": title + "实施与核查",
        }
    digest["scoring"] = [
        {"id": "S-01", "item": "维修方案", "score": 5, "criteria": "覆盖设备清洁、故障恢复",
         "points": [{"id": "S-01-1", "text": "维修方案实施与核查", "requirement_id": "s1"}],
         "cross_references": ["T-02", "T-04"], "volume": "technical", "response_mode": "narrative"},
        {"id": "S-02", "item": "培训方案", "score": 5, "criteria": "人员培训",
         "points": [{"id": "S-02-1", "text": "培训方案实施与核查", "requirement_id": "s2"}],
         "cross_references": ["T-07"], "volume": "technical", "response_mode": "narrative"},
    ]
    assert select_outline_mode(workflow, "topic", digest=digest)["outline_mode"] == "scoring_mirror"
    plan = build_scoring_mirror_tree(workflow, digest)
    assert plan["validation"]["passed"], plan["validation"]
    roots = [h for h in plan["headings"] if h["level"] == 1]
    assert [h["title"] for h in roots[:2]] == ["维修方案", "培训方案"]
    by_title = {h["title"]: h for h in plan["headings"]}
    assert by_title["设备清洁"]["number"].startswith("1.")
    assert by_title["故障恢复"]["number"].startswith("1.")
    assert by_title["人员培训"]["number"].startswith("2.")
    assert by_title["验收总结报告须说明验收结果。"]["level"] == 1
    assert plan["validation"]["anchor_audit"]["passed"]
    assert Counter(rid for h in plan["headings"] for rid in h.get("requirement_ids") or []) == Counter(workflow["requirements"].keys())


def test_confirmation_rejects_manual_rename_even_with_all_requirement_ids():
    from icg.domain.domain import DomainError
    from icg.domain.technical_outline import confirm_directory, replace_outline, render

    workflow = workflow_of_list()
    workflow["parse_confirmed"] = True
    workflow["plan_confirmed"] = True
    plan = plan_technical_outline(workflow)
    chapter = SimpleNamespace(id="chapter-1", title="服务方案", content=render(plan["headings"]))
    state = SimpleNamespace(chapters={chapter.id: chapter})
    workflow["technical_outline"] = {
        "title": chapter.title, "chapter_id": chapter.id, "headings": plan["headings"],
        "outline_mode": workflow["outline_mode"], "outline_source": workflow["outline_source"],
        "text": chapter.content, "plan_validation": plan["validation"],
    }
    edited = [{"level": h["level"], "title": h["title"], "task_id": h.get("task_id"),
               "requirement_ids": h.get("requirement_ids") or []} for h in plan["headings"]]
    edited[0]["title"] = "通用技术方案"
    replace_outline(state, "project", workflow, edited)
    assert not workflow["plan_validation"]["anchor_audit"]["passed"]
    with pytest.raises(DomainError) as exc:
        confirm_directory(state, SimpleNamespace(user=SimpleNamespace(id="reviewer", name="核验员")), "project",
                          workflow, now=0.0, allow_unassigned=True)
    assert exc.value.status == 409
    assert exc.value.code == "MATRIX_MAPPING_MISSING"
    assert "锚点" in str(exc.value)


def test_mount_checkpoint_does_not_retry_successful_refs():
    import json
    import re

    from icg.domain.technical_digest import digest_index
    from icg.domain.technical_digest_outline import _stage_mount

    digest = {"tech": [{"id": f"T-{i:02d}", "text": f"设备服务义务{i}", "requirement_id": f"r{i}"}
                       for i in range(1, 9)], "scoring": [], "rejection": []}
    skeleton = [{"number": "1", "level": 1, "title": "设备服务", "leaf": True}]

    class PartialThenComplete:
        def __init__(self):
            self.calls = []
        def suggest(self, system, user, profile=None):
            refs = re.findall(r"(?m)^T-[0-9]+(?= )", user)
            self.calls.append(refs)
            return json.dumps({"mounts": [{"node": "1", "refs": refs[:1] if len(self.calls) == 1 else refs}]})

    model = PartialThenComplete()
    mounts, failure = _stage_mount({}, digest, model, skeleton, digest_index(digest), fit_capacity=True)
    assert failure is None
    assert set(mounts["1"]) == {item["id"] for item in digest["tech"]}
    assert len(model.calls) == 2
    assert model.calls[1] == model.calls[0][1:]


def test_high_density_single_source_anchor_keeps_root_and_unique_required_rows():
    from icg.domain.requirement_mirror_outline import build_requirement_mirror

    requirements = {}
    tech = []
    for i in range(42):
        rid = f"r{i}"
        text = f"设备复核步骤编号{i + 1}：须记录仪器读数及状态。"
        requirements[rid] = {"id": rid, "technical_clause": True, "status": "pending",
                             "section_kind": "spec", "text": text}
        tech.append({"id": f"T-{i + 1:02d}", "requirement_id": rid, "text": text})
    anchor = {"id": "verified-physical-source", "title": "设施检查", "number": "1",
              "kind": "explicit_requirement", "volume": "technical", "status": "verified",
              "digest_ids": [item["id"] for item in tech], "requirement_ids": list(requirements)}
    digest = {"tech": tech, "scoring": [], "rejection": [], "requirement_anchors": [anchor]}
    plan, failure = build_requirement_mirror({"requirements": requirements}, digest)
    assert failure is None and plan["validation"]["passed"], (failure, plan)
    assert plan["validation"]["capacity"]["additional_leaves"] > 0
    roots = [h for h in plan["headings"] if h.get("requirement_anchor_root")]
    assert len(roots) == 1 and roots[0]["title"] == "设施检查"
    assert Counter(rid for h in plan["headings"] for rid in h.get("requirement_ids") or []) == Counter(requirements.keys())
    actual_order = [rid for h in plan["headings"] for rid in h.get("requirement_ids") or []]
    assert actual_order == list(requirements)


def test_source_mirror_persists_via_actual_parse_and_workspace_route(client):
    from test_reference_flow import ProjectFlow

    flow = ProjectFlow(client)
    repository = client.app.state.service.repository
    repository.transaction(lambda state: state.project_teams[flow.id].update(volume_mode="technical_only"))
    source = workflow_of_list()["files"]["f"]["pages"][0]["text"]
    tender = ("合成招标文件\n招标编号：SYNTH-001\n投标截止时间：2026-12-31T17:00:00+08:00\n"
              "服务期限：12个月\n" + source)
    from io import BytesIO
    from docx import Document
    from test_reference_flow import synthetic_history
    document = Document()
    for line in tender.splitlines():
        document.add_paragraph(line)
    artifact = BytesIO()
    document.save(artifact)
    flow.upload(artifact.getvalue(), "合成需求清单.docx")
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
    assert outline is not None, {k: repository.read().workflows[flow.id].get(k) for k in ("outline_model_error", "tender_digest", "plan_validation", "technical_outline", "outline_reason")}
    assert outline["outline_source"] == "requirement_mirror", first.get("outline_model_error")
    assert outline["plan_validation"]["anchor_audit"]["passed"]
    stored = repository.read().workflows[flow.id]
    assert stored["plan_validation"]["anchor_audit"]["passed"]
    assert len(stored["tender_digest"]["requirement_anchors"]) >= 9
    chapter = next(c for c in first["chapters"] if c["volume"] == "technical")
    # Client only sees the legacy public fields; internal physical anchor
    # identities must be inherited on save/confirm and survive a read-back.
    payload = {"scope": "technical", "chapters": [{"id": chapter["id"], "title": chapter["title"], "volume": "technical"}],
               "outline_title": outline["title"], "outline_headings": [
                   {"level": h["level"], "title": h["title"], "task_id": h.get("task_id"),
                    "requirement_ids": h.get("requirement_ids") or []} for h in outline["headings"]],
               "confirm_outline": True}
    flow.write("/plan", payload)
    second = flow.state()
    assert second["plan_confirmed"]
    assert second["technical_outline"]["plan_validation"]["anchor_audit"]["passed"]


from test_reference_flow import client  # noqa: F401


def test_single_independent_term_is_not_an_explicit_service_list_mode():
    digest = {"tech": [{"id": "T-01", "requirement_id": "r1", "text": "服务期限：12个月"}],
              "scoring": [], "rejection": [],
              "requirement_anchors": [{"id": "proof", "kind": "independent_obligation", "volume": "technical",
                                       "status": "verified", "title": "服务期限：12个月", "digest_ids": ["T-01"]}]}
    selected = select_outline_mode({}, digest=digest)
    assert selected["outline_mode"] == "topic"
    assert selected["requirement_mirror"] is False


def test_missing_independent_acceptance_anchor_is_not_silently_skipped():
    workflow = workflow_of_list()
    del workflow["requirements"]["r8"]
    plan = plan_technical_outline(workflow)
    assert not plan["headings"]
    assert workflow["tree_model_failed"] and workflow["outline_model_error"]["stage"] == "anchors"


def test_contextual_confirmed_fact_does_not_fake_leaf_and_revoked_proof_blocks_confirmation():
    from icg.domain.domain import DomainError
    from icg.domain.technical_outline import confirm_directory, render

    workflow = workflow_of_list()
    source = workflow["files"]["f"]["pages"][0]
    line = "服务期限：12个月"
    source["text"] = line + "\n" + source["text"]
    rescanned = scan_requirement_anchors([source["text"]], "f")
    contextual = next(anchor for anchor in rescanned if anchor["quote"] == line)
    for row in workflow["requirements"].values():
        anchor = next(a for a in rescanned if a["quote"] == row["source"]["quote"])
        row["source"]["requirement_anchor"] = anchor
    workflow["facts"] = {"period": {"id": "period", "key": "服务期限", "value": "12个月",
                                    "status": "confirmed", "source": {"file_id": "f", "page": 1, "quote": line}}}
    workflow["parse_confirmed"] = True
    plan = plan_technical_outline(workflow)
    assert plan["validation"]["passed"]
    assert contextual["id"] not in {h.get("requirement_anchor_id") for h in plan["headings"]}
    proof = next(a for a in workflow["tender_digest"]["requirement_anchors"] if a["id"] == contextual["id"])
    assert proof["status"] == "verified" and proof["contextual_fact"] and proof["fact_ids"] == ["period"]
    assert not proof["requirement_ids"]
    chapter = SimpleNamespace(id="chapter-1", title="服务方案", content=render(plan["headings"]))
    state = SimpleNamespace(chapters={chapter.id: chapter})
    workflow["technical_outline"] = {"title": chapter.title, "chapter_id": chapter.id, "headings": plan["headings"],
                                      "outline_mode": workflow["outline_mode"], "outline_source": workflow["outline_source"],
                                      "text": chapter.content, "plan_validation": plan["validation"]}
    workflow["facts"]["period"]["value"] = "24个月"
    with pytest.raises(DomainError) as error:
        confirm_directory(state, SimpleNamespace(user=SimpleNamespace(id="reviewer", name="核验员")), "project",
                          workflow, now=0.0, allow_unassigned=True)
    assert error.value.status == 409
    assert contextual["id"] in error.value.details["unresolved_anchor_ids"]
