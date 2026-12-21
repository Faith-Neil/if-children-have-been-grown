# 为什么有这个文件：锁定 ISSUE-083 PR-3 章节循环事实。
# 它解决什么问题：整卷生成必须登记 technical_volume 循环；有正文但无循环记录的存量章节必须显式显示 generated_unchecked。

from test_generation_session import _finish, _frames, _ready, _start
from test_reference_flow import ProjectFlow, client  # noqa: F401


def test_content_without_loop_is_generated_unchecked(client):  # noqa: F811
    flow = ProjectFlow(client).ready()
    body = client.get(f"{flow.path}/chapter-loops", headers=flow.headers).json()
    rows = [row for row in body["chapters"] if row["has_content"]]
    assert rows
    assert all(row["loop"] and row["loop"]["status"] == "generated_unchecked" for row in rows)
    assert all(row["loop"]["kind"] == "unrecorded" and row["loop"]["loop_no"] == 0 for row in rows)
    assert body["totals"]["generated_unchecked"] == len(rows)


def test_volume_generation_records_technical_volume_loop(client):  # noqa: F811
    headers, project_id, workspace, model = _ready(client)
    responses: list = []
    worker = _start(client, headers, project_id, workspace, responses)
    assert model.started.wait(10)
    model.gate.set()
    events = _frames(_finish(worker, responses).text)
    assert events[-1]["event"] == "volume.done"

    body = client.get(f"/api/v1/projects/{project_id}/chapter-loops", headers=headers).json()
    rows = [row for row in body["chapters"] if row["has_content"]]
    assert rows
    assert any(row["loop"] and row["loop"]["kind"] == "technical_volume" for row in rows)
    assert all(not row["loop"] or row["loop"]["status"] != "generated_unchecked" for row in rows)
