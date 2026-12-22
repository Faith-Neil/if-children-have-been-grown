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
