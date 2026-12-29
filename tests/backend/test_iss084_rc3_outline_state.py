from types import SimpleNamespace

import pytest

from icg.domain import technical_outline
from icg.domain.domain import DomainError
from icg.domain.technical_outline import confirm_directory
from icg.domain.technical_volume import _apply_one, assert_ready
from test_reference_flow import client  # noqa: F401
from test_technical_only import TechFlow


def test_failed_model_cannot_confirm_or_generate_using_old_outline():
    diagnostic = {"diagnostics": [{"stage": "mount", "batch_index": 1, "missing_refs": ["T-01"]}]}
    workflow = {
        "parse_confirmed": True,
        "plan_confirmed": True,
        "technical_outline": {"chapter_id": "old-outline"},
        "tree_model_failed": True,
        "outline_model_error": diagnostic,
    }
    for invoke in (
        lambda: confirm_directory(None, None, "project", workflow, now=0),
        lambda: assert_ready(None, "project", workflow),
    ):
        with pytest.raises(DomainError) as caught:
            invoke()
        assert caught.value.code == "REQUIREMENT_NOT_READY"
        assert caught.value.details["outline_model_error"] == diagnostic


def test_no_requirement_is_reported_in_terminal_failure_list():
    task = {"generation_status": "pending"}
    bodies, failed, audits = {}, [], []
    _apply_one(
        {"key": "empty", "title": "未挂载章节", "body": "待补", "skipped": True,
         "audit": {"skipped": "no_requirement"}, "task": task,
         "task_patch": {"generation_status": "skipped", "failure_reason": "no_requirement"}},
        bodies, failed, audits,
    )
    assert failed == ["未挂载章节"]
    assert task["generation_status"] == "skipped"


def test_confirmation_removes_leaf_with_only_rejected_requirements(monkeypatch):
    active = {"id": "active", "technical_clause": True, "status": "confirmed"}
    rejected = {"id": "rejected", "technical_clause": True, "status": "rejected"}
    retained = {"level": 1, "title": "有效服务", "requirement_ids": ["active"]}
    removed = {"level": 1, "title": "作废残片", "requirement_ids": ["rejected"], "task_id": "obsolete"}
    form = {"level": 1, "title": "声明附件", "rendering_genre": "commitment_letter"}
    chapter = SimpleNamespace(id="chapter")
    workflow = {
        "parse_confirmed": True, "requirements": {"active": active, "rejected": rejected},
        "technical_outline": {"chapter_id": chapter.id, "headings": [retained, removed, form]},
        "response_tasks": {"obsolete": {"generation_status": "pending"}},
    }

    class ReachedAssignmentCheck(Exception):
        pass

    def replace(state, project_id, updated, headings, title, *, actor_id, now):
        assert actor_id == "system" and now == 0
        assert headings == [retained, form]
        updated["technical_outline"]["headings"] = headings
        updated["response_tasks"].pop("obsolete")
        return chapter

    def verify_pool(updated, headings):
        assert "obsolete" not in updated["response_tasks"]
        raise ReachedAssignmentCheck

    monkeypatch.setattr(technical_outline, "replace_outline", replace)
    monkeypatch.setattr(technical_outline, "unassigned_pool", verify_pool)
    with pytest.raises(ReachedAssignmentCheck):
        confirm_directory(SimpleNamespace(chapters={"chapter": chapter}), None, "project", workflow, now=0)


def test_internal_readiness_without_principal_cannot_approve_directory():
    chapter = SimpleNamespace(id="chapter")
    active = {"id": "active", "text": "每月巡检设备并出具记录",
              "technical_clause": True, "status": "confirmed", "section_kind": "spec"}
    heading = {"level": 1, "title": "巡检安排", "number": "1", "task_id": "t",
               "requirement_id": "active", "requirement_ids": ["active"]}
    workflow = {
        "parse_confirmed": True, "requirements": {"active": active},
        "technical_outline": {"chapter_id": chapter.id, "headings": [heading]},
        "response_tasks": {"t": {"task_id": "t", "requirement_ids": ["active"], "generation_status": "pending"}},
    }
    with pytest.raises(DomainError) as caught:
        confirm_directory(SimpleNamespace(chapters={"chapter": chapter}), None, "project", workflow, now=0)
    assert caught.value.status == 403 and caught.value.code == "FORBIDDEN"
    assert not workflow.get("plan_confirmed") and not workflow.get("writing_plan")


def test_saving_and_confirming_an_outline_prunes_rejected_leaf(client):
    flow = TechFlow(client)
    chapter_id = flow.state()["chapters"][0]["id"]
    chapters = [{"id": chapter_id, "title": "技术方案", "volume": "technical"}]
    inspection = {"id": "req-inspection", "text": "每月巡检并提交记录", "status": "confirmed"}
    discarded = {"id": "req-discarded", "text": "提交专项记录", "status": "rejected"}
    inspection_leaf = {
        "level": 1, "title": "巡检安排", "task_id": "task-inspection",
        "requirement_ids": [inspection["id"]],
    }
    discarded_leaf = {
        "level": 1, "title": "专项记录", "task_id": "task-discarded",
        "requirement_ids": [discarded["id"]],
    }
    headings = [inspection_leaf, discarded_leaf]

    def seed(state):
        workflow = state.workflows[flow.id]
        workflow["parse_confirmed"] = True
        workflow["requirements"] = {
            row["id"]: {
                **row, "technical_clause": True, "chapter_id": chapter_id, "volume": "technical",
                "category": "technical", "response": "", "reason": "", "evidence_ids": [],
                "source": {"file_id": "synthetic-tender", "page": 1, "quote": row["text"]},
                "references": [], "reference_status": "none",
            }
            for row in (inspection, discarded)
        }
        workflow["technical_outline"] = {
            "title": "技术方案", "chapter_id": chapter_id,
            "headings": [{**heading, "number": str(index)} for index, heading in enumerate(headings, 1)],
        }
        workflow["response_tasks"] = {
            heading["task_id"]: {**heading, "generation_status": "pending"} for heading in headings
        }

    client.app.state.service.repository.transaction(seed)
    response = flow.write("/plan", {"scope": "technical", "chapters": chapters, "outline_headings": headings,
                                     "confirm_outline": True})
    assert response["plan_confirmed"] is True
    workspace = flow.state()
    assert [heading["title"] for heading in workspace["technical_outline"]["headings"]] == ["巡检安排"]
    assert {task["task_id"] for task in workspace["response_tasks"]} == {"task-inspection"}
    # Real authorized confirmation must preserve the user actor, not attribute
    # the migrated body or plan signature to the internal system fallback.
    stored = client.app.state.service.repository.read()
    assert stored.workflows[flow.id]["writing_plan"]["confirmed_by"] == "alpha-manager"
    chapter = stored.chapters[chapter_id]
    assert chapter.versions[-1]["actor_id"] == "alpha-manager"
    assert chapter.versions[-1]["source"] == "system_generated"
    assert chapter.versions[-1]["revision"] == chapter.revision
    assert chapter.versions[-1]["content"] == chapter.content
    assert chapter.versions[-1]["paragraphs"]

    # An originally unassigned task does not qualify for obsolete-leaf cleanup.
    def seed_unassigned(state):
        workflow = state.workflows[flow.id]
        workflow["response_tasks"]["task-empty"] = {"task_id": "task-empty", "title": "未挂载安排", "requirement_ids": []}

    client.app.state.service.repository.transaction(seed_unassigned)
    error = flow.write(
        "/plan",
        {"scope": "technical", "chapters": chapters, "confirm_outline": True,
         "outline_headings": [inspection_leaf, {"level": 1, "title": "未挂载安排", "task_id": "task-empty"}]},
        expected=409,
    )
    assert error["code"] == "MATRIX_MAPPING_MISSING"
