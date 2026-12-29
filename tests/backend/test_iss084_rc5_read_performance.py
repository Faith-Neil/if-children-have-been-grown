"""Synthetic actual editor endpoint regression; no production performance assertion."""
from __future__ import annotations

import re

from icg.domain import paragraph_keys, selection_rewrite
from icg.domain.chapter_issues import _BlockLocator, locate
from test_reference_flow import ProjectFlow, client, login


def test_request_locator_matches_reference_for_ambiguous_quote_and_untrusted_line():
    blocks = [
        {"key": "a", "line_start": 0, "line_end": 1, "text": "重复文本用于定位，唯一首段。"},
        {"key": "b", "line_start": 3, "line_end": 3, "text": "重复文本用于定位，第二段。"},
        {"key": "c", "line_start": 5, "line_end": 7, "text": "不重复的定位原句。"},
    ]
    resolver = _BlockLocator(blocks)
    for key in (None, "b", "unknown"):
        for quote in (None, "重复文本用于定位", "不重复的定位原句", "不存在的原文"):
            for line in (None, 0, 2, 3, 7, 8):
                for line_trusted in (True, False):
                    args = dict(key=key, quote=quote, line=line, line_trusted=line_trusted)
                    assert resolver.locate(**args) == locate(blocks, **args)
    assert resolver.locate(key=None, quote="重复文本用于定位", line=None, line_trusted=False) == (None, "none")
    assert resolver.locate(key="b", quote="不重复的定位原句", line=7, line_trusted=True)[0]["key"] == "b"


def test_request_local_recheck_memo_is_not_shared_across_source_revisions(client, monkeypatch):
    flow = ProjectFlow(client)
    cid = next(c["id"] for c in flow.state()["chapters"] if c["volume"] == "technical")
    target = "安排77人现场核对，情况见【待补：记录】。"
    repository = client.app.state.service.repository

    def populate(state):
        chapter = state.chapters[cid]
        chapter.content = "\n\n".join([*(f"合成记录{i}：设备状态及异常已归档。" for i in range(100)), target])
        chapter.revision += 1
        version = {"revision": chapter.revision, "content": chapter.content}
        version["paragraphs"] = paragraph_keys.assign(chapter.id, [], "", chapter.content, version)
        chapter.versions.append(version)
        wf = state.workflows[flow.id]
        wf["checks"] = {}
        wf["requirements"] = {"base": {"id": "base", "chapter_id": cid, "status": "confirmed", "text": "每月2次巡检。"}}
        wf["chapter_edit_operations"] = [
            {"id": f"op-{i}", "chapter_id": cid, "result_revision": chapter.revision, "written_text": target,
             "original_text": "安排77人。" if i >= 10 else "每月2次巡检。",
             "recheck": {"issues": [{"rule_id": "R15", "severity": "warning"}, {"rule_id": "R30", "severity": "warning"}]}}
            for i in range(20)
        ]

    repository.transaction(populate)
    # Reading with no check batch must not compute a stale-check fingerprint.
    def unexpected_fingerprint(*args, **kwargs):
        raise AssertionError("no check batch, there is nothing to fingerprint")
    monkeypatch.setattr("icg.domain.input_snapshot.project_input_fingerprint", unexpected_fingerprint)
    calls = {"known": 0, "text": 0}
    original_known, original_text = selection_rewrite._known_numbers, selection_rewrite.text_issues

    def counted_known(*args):
        calls["known"] += 1
        return original_known(*args)

    def counted_text(*args):
        calls["text"] += 1
        return original_text(*args)

    monkeypatch.setattr(selection_rewrite, "_known_numbers", counted_known)
    monkeypatch.setattr(selection_rewrite, "text_issues", counted_text)
    path = flow.path + f"/chapters/{cid}/issues"
    response = client.get(path, headers=flow.headers)
    assert response.status_code == 200
    body = response.json()
    assert body["check"] is None and len(body["items"]) == 40
    assert calls == {"known": 3, "text": 2}
    assert all(i["located_by"] == "quote" for i in body["items"])
    by_id = {i["id"]: i for i in body["items"]}
    assert by_id["edit:op-0:1"]["status"] == "open"
    assert by_id["edit:op-10:1"]["status"] == "resolved"
    assert by_id["edit:op-10:0"]["status"] == "open"
    timing = response.headers["server-timing"]
    assert {value.strip().split(";")[0] for value in timing.split(",")} == {
        "repository", "authorization", "paragraphs", "fingerprint", "issues", "chapter-issues"}
    assert all(re.fullmatch(r"[\w-]+;dur=\d+\.\d{2}", value.strip()) for value in timing.split(","))

    # Same body but a newly confirmed source must be evaluated again, not a stale cache hit.
    repository.transaction(lambda state: state.workflows[flow.id]["requirements"]["base"].update(text="每月2次巡检，安排77人。"))
    calls.update(known=0, text=0)
    again = client.get(path, headers=flow.headers).json()
    assert calls == {"known": 3, "text": 2}
    assert all(i["status"] == "resolved" for i in again["items"] if i["rule_id"] == "R30")
    denied = client.get(path, headers=login(client, "beta-manager"))
    assert denied.status_code == 404 and "server-timing" not in denied.headers
    wrong = client.get(f"/api/v1/projects/alpha-project/chapters/{cid}/issues", headers=flow.headers)
    assert wrong.status_code == 404 and "server-timing" not in wrong.headers


def test_workspace_timing_header_keeps_existing_etag_and_acl(client):
    flow = ProjectFlow(client)
    response = client.get(flow.path + "/workspace", headers=flow.headers)
    assert response.status_code == 200
    assert response.headers["etag"] == f'"{response.json()["revision"]}"'
    assert re.fullmatch(r"workspace;dur=\d+\.\d{2}", response.headers["server-timing"])
    denied = client.get(flow.path + "/workspace", headers=login(client, "beta-manager"))
    assert denied.status_code == 404 and "server-timing" not in denied.headers
