# 为什么有这个文件：锁定 ISSUE-084 PR-5 目录模式一键切换契约。
# 它解决什么问题：/plan 携带 outline_mode 时必须在锁外重建目录草稿、清洗一次性刷新令牌，并把重建后的目录失效重新确认状态如实返回。

from icg.domain.scoring_mirror_outline import MANUAL_TOPIC_REASON
from test_reference_flow import ProjectFlow, client  # noqa: F401


def _seed_technical_scoring(client, flow):  # noqa: F811
    chapter = next(item for item in flow.state()["chapters"] if item["volume"] == "technical")
    repository = client.app.state.service.repository

    def seed(state):
        state.project_teams[flow.id]["volume_mode"] = "technical_only"
        workflow = state.workflows[flow.id]
        workflow["technical_outline"] = {
            "title": "技术分册", "chapter_id": chapter["id"], "text": "1 技术服务方案\n",
            "headings": [{"level": 1, "number": "1", "title": "技术服务方案", "task_id": "task-existing"}],
            "outline_mode": "topic",
        }
        workflow["outline_mode"] = "topic"
        workflow["plan_confirmed"] = True
        template = next(row for row in workflow.get("requirements", {}).values() if row.get("volume") == "technical")
        rows = [
            ("req-score-service", "运维服务方案", 10, "每月巡检并出具记录", "巡检频次与响应时限完整"),
            ("req-score-training", "培训转移方案", 8, "提供操作培训与知识转移", "培训对象、频次与材料完整"),
        ]
        for identity, item, score, text, criteria in rows:
            seeded = dict(template)
            seeded.update({
                "id": identity,
                "chapter_id": chapter["id"],
                "section_kind": "scoring",
                "score_item": item,
                "score": score,
                "criteria": criteria,
                "text": text,
                "extracted_summary": text,
                "scoring_volume": "technical",
                "response_mode": "narrative",
                "part_name": "技术部分",
                "status": "confirmed",
                "technical_clause": True,
            })
            workflow.setdefault("requirements", {})[identity] = seeded

    repository.transaction(seed)
    return chapter


def _mode_payload(flow, chapter, mode):
    return {
        "scope": "technical",
        "chapters": [{"id": chapter["id"], "title": chapter["title"], "volume": "technical"}],
        "outline_mode": mode,
    }


def test_plan_outline_mode_rebuilds_scoring_mirror_and_invalidates_confirmation(client):  # noqa: F811
    flow = ProjectFlow(client).ready()
    chapter = _seed_technical_scoring(client, flow)
    repository = client.app.state.service.repository

    result = flow.write("/plan", _mode_payload(flow, chapter, "scoring_mirror"))
    workspace = flow.state()
    outline = workspace["technical_outline"]
    titles = [item["title"] for item in outline["headings"]]

    assert result["revision"] == workspace["revision"]
    assert outline["outline_mode"] == "scoring_mirror"
    assert outline["outline_mode_reason"] == ""
    assert "运维服务方案" in titles
    assert "培训转移方案" in titles
    assert any(item.get("scoring_item_id") for item in outline["headings"])
    assert workspace["plan_confirmed"] is False
    stored = repository.read().workflows[flow.id]
    assert "outline_mode_refresh_token" not in stored
    assert stored["outline_mode_preference"] == "scoring_mirror"


def test_plan_outline_mode_manual_topic_switch_is_transparent(client):  # noqa: F811
    flow = ProjectFlow(client).ready()
    chapter = _seed_technical_scoring(client, flow)
    flow.write("/plan", _mode_payload(flow, chapter, "scoring_mirror"))

    result = flow.write("/plan", _mode_payload(flow, chapter, "topic"))
    workspace = flow.state()
    outline = workspace["technical_outline"]

    assert result["revision"] == workspace["revision"]
    assert outline["outline_mode"] == "topic"
    assert outline["outline_mode_reason"] == MANUAL_TOPIC_REASON
    assert not any(item.get("scoring_item_id") for item in outline["headings"])
    assert workspace["plan_confirmed"] is False


def test_outline_mode_switch_preserves_unmatched_written_body_through_confirm(client):  # noqa: F811
    """封板回归：主题目录已写正文 → 切评分镜像 → 确认新目录，未匹配正文不得被静默冲掉。"""
    flow = ProjectFlow(client).ready()
    chapter = _seed_technical_scoring(client, flow)
    repository = client.app.state.service.repository
    written_sentence = "用户已经写好的巡检正文：夜班每次巡检后必须当场签字确认。"

    def seed_written_body(state):
        workflow = state.workflows[flow.id]
        outline = workflow["technical_outline"]
        outline["headings"] = [
            {"level": 1, "number": "1", "title": "技术服务方案", "task_id": "task-root"},
            {"level": 1, "number": "2", "title": "巡检安排", "task_id": "task-inspection"},
        ]
        outline["text"] = "1 技术服务方案\n2 巡检安排\n"
        state.chapters[chapter["id"]].content = (
            "1 技术服务方案\n\n"
            "2 巡检安排\n"
            f"{written_sentence}\n"
        )

    repository.transaction(seed_written_body)
    flow.write("/plan", _mode_payload(flow, chapter, "scoring_mirror"))
    switched = flow.state()["technical_outline"]
    orphans = switched.get("orphaned_content") or []
    assert any(written_sentence in str(item.get("body") or "") for item in orphans)

    confirm_payload = {
        "scope": "technical",
        "chapters": [{"id": chapter["id"], "title": chapter["title"], "volume": "technical"}],
        "outline_title": switched["title"],
        "outline_headings": [
            {
                "level": item.get("level"),
                "title": item.get("title"),
                "requirement_id": item.get("requirement_id"),
                "task_id": item.get("task_id"),
                "requirement_ids": item.get("requirement_ids") or [],
                **{key: item[key] for key in ("rendering_genre", "form_template_id", "scoring_item_id", "score_weight", "word_budget") if key in item},
            }
            for item in switched["headings"]
        ],
        "confirm_outline": True,
        "allow_unassigned": True,
    }
    flow.write("/plan", confirm_payload)
    confirmed = flow.state()["technical_outline"]
    confirmed_orphans = confirmed.get("orphaned_content") or []
    assert any(written_sentence in str(item.get("body") or "") for item in confirmed_orphans)

    restore_payload = dict(confirm_payload)
    restore_payload["confirm_outline"] = False
    restore_payload["outline_headings"] = [
        *confirm_payload["outline_headings"],
        {"level": 1, "title": "巡检安排", "requirement_id": None, "task_id": None, "requirement_ids": []},
    ]
    flow.write("/plan", restore_payload)
    stored_state = repository.read()
    stored_chapter = stored_state.chapters[chapter["id"]]
    stored_outline = stored_state.workflows[flow.id]["technical_outline"]
    restored_outline = flow.state()["technical_outline"]
    assert written_sentence in stored_chapter.content
    assert written_sentence not in stored_outline["text"]  # outline.text 保持纯骨架，后续重建才不会把正文误判成可覆盖骨架
    assert not any(written_sentence in str(item.get("body") or "") for item in restored_outline.get("orphaned_content") or [])


def test_failed_switch_keeps_actual_mode_and_persists_independent_digest(client, monkeypatch):
    flow = ProjectFlow(client).ready()
    chapter = _seed_technical_scoring(client, flow)
    repository = client.app.state.service.repository
    from icg.domain import technical_digest_outline

    def fail(draft):
        draft["tree_model_failed"] = True
        draft["outline_reason"] = "合成目录规划失败"
        draft["outline_model_error"] = {
            "stage": "mount", "requested_mode": "scoring_mirror",
            "selected_mode": "scoring_mirror", "selection_reason": "",
        }
        return {"headings": [], "tasks": []}

    monkeypatch.setattr(technical_digest_outline, "plan_technical_outline", fail)
    flow.write("/plan", _mode_payload(flow, chapter, "scoring_mirror"))
    workflow = repository.read().workflows[flow.id]
    assert workflow["technical_outline"]["outline_mode"] == "topic"
    assert workflow["outline_mode"] == "topic"
    assert workflow["outline_mode_preference"] == "scoring_mirror"
    assert workflow["outline_model_error"]["selected_mode"] == "scoring_mirror"
    assert workflow["outline_model_error"]["selection_reason"] == ""
    assert workflow["plan_confirmed"] is False
    assert any(group["item"] == "运维服务方案" for group in workflow["tender_digest"]["scoring"])
    assert workflow["scoring_catalog"]
