"""RC4: structure-driven committed body edits are real chapter versions.

Exercise public parse and editor routes, not just the migration helper. A private
draft written against the previous committed body must remain recoverable.
"""
from uuid import uuid4

from test_reference_flow import client  # noqa: F401 - test fixture
from test_technical_only import TechFlow
from test_technical_sources import _docx


def _chapter(flow, chapter_id):
    response = flow.client.get(f"/api/chapters/{chapter_id}", headers=flow.headers)
    assert response.status_code == 200, response.text
    return response.json()


def _versions(flow, chapter_id):
    response = flow.client.get(f"/api/chapters/{chapter_id}/versions", headers=flow.headers)
    assert response.status_code == 200, response.text
    return response.json()["versions"]


def _parsed_draft(client):
    flow = TechFlow(client)
    flow.upload(_docx("技术服务方案\n服务方案中应包含数据库的健康检查、故障处理。"), "合成技术要求.docx")
    flow.write("/parse", {})
    ws = flow.state()
    assert ws["technical_outline"]["headings"]
    assert ws["outline_source"] == "rule"
    chapter_id = ws["technical_outline"]["chapter_id"]
    original = _chapter(flow, chapter_id)
    committed_body = original["content"] + "\n\n已经确认的操作记录必须保留。\n"
    flow.commit(chapter_id, committed_body)
    before = _chapter(flow, chapter_id)
    assert before["content"] == committed_body
    lock = client.post(f"/api/chapters/{chapter_id}/lock", headers=flow.headers, json={})
    assert lock.status_code == 200, lock.text
    lease = lock.json()["lease_token"]
    saved = client.put(f"/api/chapters/{chapter_id}/draft", headers=flow.headers, json={
        "lease_token": lease, "base_revision": before["revision"], "sequence": 1,
        "content": committed_body + "个人未提交的补充草稿。", "input_fingerprint": flow.state()["input_fingerprint"],
    })
    assert saved.status_code == 200, saved.text
    return flow, chapter_id, lease, before, saved.json()


def test_rule_reparse_commits_migrated_body_as_new_version_and_keeps_stale_draft(client):  # noqa: F811
    flow, chapter_id, lease, before, draft = _parsed_draft(client)
    before_versions = _versions(flow, chapter_id)
    flow.upload(_docx("技术服务方案\n服务方案中应包含操作培训、交付验收等。"), "合成新增要求.docx")
    flow.write("/parse", {})
    after = _chapter(flow, chapter_id)
    assert after["content"] != before["content"]
    assert after["revision"] == before["revision"] + 1
    assert after["draft"] == draft
    assert after["draft"]["base_revision"] != after["revision"]
    assert "个人未提交的补充草稿" not in after["content"]
    versions = _versions(flow, chapter_id)
    assert [v["revision"] for v in versions] == [*[v["revision"] for v in before_versions], after["revision"]]
    assert versions[-2]["content"] == before["content"]
    assert versions[-1]["content"] == after["content"]
    assert versions[-1]["source"] == "system_generated"
    assert versions[-1]["paragraphs"]
    assert [(p["key"], p["hash"]) for p in versions[-1]["paragraphs"]] == [
        (p["key"], p["hash"]) for p in after["paragraphs"]
    ]
    # Even supplying the new source fingerprint cannot write a stale revision.
    rejected = client.post(f"/api/chapters/{chapter_id}/versions", headers=flow.headers, json={
        "lease_token": lease, "base_revision": before["revision"], "content": draft["content"],
        "input_fingerprint": flow.state()["input_fingerprint"], "idempotency_key": str(uuid4()),
    })
    assert rejected.status_code == 409 and rejected.json()["code"] == "REVISION_CONFLICT"
    assert _chapter(flow, chapter_id)["draft"] == draft


def test_rule_reparse_with_unchanged_visible_headings_keeps_body_bytes_and_revision(client):  # noqa: F811
    flow, chapter_id, _lease, before, draft = _parsed_draft(client)
    before_versions = _versions(flow, chapter_id)
    # New material changes the parse source fingerprint but supplies no new
    # writing obligation; the existing rendered outline/body remain identical.
    flow.upload(_docx("封面\n目录"), "合成补充封面.docx")
    flow.write("/parse", {})
    after = _chapter(flow, chapter_id)
    assert after["content"] == before["content"]
    assert after["revision"] == before["revision"]
    assert after["draft"] == draft
    assert _versions(flow, chapter_id) == before_versions


def test_manual_same_outline_noop_then_rename_versions_body(client):  # noqa: F811
    flow, chapter_id, _lease, before, draft = _parsed_draft(client)
    outline = flow.state()["technical_outline"]

    def payload(headings):
        return {"scope": "technical", "chapters": [{"id": chapter_id, "title": outline["title"], "volume": "technical"}],
                "outline_title": outline["title"],
                "outline_headings": [{"level": h["level"], "title": h["title"], "task_id": h.get("task_id"),
                                     "requirement_id": h.get("requirement_id"),
                                     "requirement_ids": h.get("requirement_ids") or []} for h in headings]}

    flow.write("/plan", payload(outline["headings"]))
    same = _chapter(flow, chapter_id)
    assert same["content"] == before["content"]
    assert same["revision"] == before["revision"]
    headings = [dict(h) for h in outline["headings"]]
    headings[-1]["title"] += "实施步骤"
    flow.write("/plan", payload(headings))
    after = _chapter(flow, chapter_id)
    assert after["revision"] == before["revision"] + 1
    assert headings[-1]["title"] in after["content"]
    assert "已经确认的操作记录必须保留" in after["content"]
    assert after["draft"] == draft
    assert _versions(flow, chapter_id)[-1]["content"] == after["content"]


def test_async_mode_switch_versions_structure_rewrite(client):  # noqa: F811
    from test_reference_flow import ProjectFlow
    from test_iss084_outline_mode_switch import _mode_payload, _seed_technical_scoring

    flow = ProjectFlow(client).ready()
    chapter = _seed_technical_scoring(client, flow)
    before = _chapter(flow, chapter["id"])
    flow.write("/plan", _mode_payload(flow, chapter, "scoring_mirror"))
    after = _chapter(flow, chapter["id"])
    assert after["content"] != before["content"]
    assert after["revision"] > before["revision"]
    history = _versions(flow, chapter["id"])
    assert history[-1]["content"] == after["content"]
    assert history[-1]["revision"] == after["revision"]
    assert history[-2]["content"] == before["content"]


def test_legacy_unversioned_body_snapshotted_without_overwriting_existing_history():
    from types import SimpleNamespace
    from icg.domain.domain import Chapter
    from icg.domain.technical_outline import write_outline_body

    chapter = Chapter("chapter-test", "project-test", "技术方案", "technical", "旧路径已正式写入的未版本化正文")
    chapter.versions = [{"revision": 1, "content": "先前已有的历史正文", "actor_id": "system"}]
    state = SimpleNamespace(audit=[])
    assert write_outline_body(state, chapter, "迁移后正文", actor_id="system", now=0)
    assert [v["revision"] for v in chapter.versions] == [1, 2, 3]
    assert [v["content"] for v in chapter.versions] == [
        "先前已有的历史正文", "旧路径已正式写入的未版本化正文", "迁移后正文",
    ]
    assert chapter.revision == 3
    assert all(v.get("paragraphs") for v in chapter.versions)
    assert not write_outline_body(state, chapter, chapter.content, now=0)
    assert chapter.revision == 3


def test_reparse_noop_preserves_format_and_out_of_order_heading_reference():
    from icg.domain.technical_outline import migrate_outline_content

    headings = [{"number": "1", "title": "实施", "level": 1, "task_id": "t1"},
                {"number": "2", "title": "巡检", "level": 1, "task_id": "t2"},
                {"number": "3", "title": "验收", "level": 1, "task_id": "t3"}]
    original = "## 1 实施\n**3 验收**\n这里是人工引用说明。\n\n2 巡检\n原有正文。\n\n## **3 验收**\n"
    result = migrate_outline_content(original, {"headings": headings}, headings, "1 实施\n2 巡检\n3 验收\n")
    assert result["text"] == original
    assert not result["orphaned_content"]
