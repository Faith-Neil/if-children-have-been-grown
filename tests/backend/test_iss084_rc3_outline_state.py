import pytest

from icg.domain.domain import DomainError
from icg.domain.technical_outline import confirm_directory
from icg.domain.technical_volume import _apply_one, assert_ready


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

from types import SimpleNamespace

from icg.domain import technical_outline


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

    def replace(state, project_id, updated, headings, title):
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
