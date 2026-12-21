# 为什么有这个文件：锁定 ISSUE-083 PR-3 响应矩阵 SSOT 投影与路由确认口径。
# 它解决什么问题：routing_state 只由行确认 + 分卷确认派生；effective_response_type/来源字段与 xlsx 导出同用一份口径。

from io import BytesIO
from zipfile import ZipFile

from icg.domain.matrix import routing_state
from test_reference_flow import ProjectFlow, client  # noqa: F401


def test_routing_state_is_single_derived_rule():
    assert routing_state({"status": "confirmed", "volume_confirmed_at": "2026-01-01T00:00:00+08:00"}) == "confirmed"
    assert routing_state({"status": "confirmed"}) == "pending"
    assert routing_state({"status": "pending", "volume_confirmed_at": "2026-01-01T00:00:00+08:00"}) == "pending"
    assert routing_state({}) == "pending"


def test_row_confirmation_writes_volume_confirmation_in_same_transaction(client):  # noqa: F811
    flow = ProjectFlow(client).reviewed()
    matrix = client.get(f"{flow.path}/matrix", headers=flow.headers).json()
    assert matrix["items"]
    assert all(item["routing_state"] == "confirmed" for item in matrix["items"])
    assert all(item["volume_confirmed_at"] for item in matrix["items"])
    assert all("effective_response_type" in item and "response_type_source" in item for item in matrix["items"])
    assert {item["response_type_source"] for item in matrix["items"]} == {"manual"}


def test_matrix_and_xlsx_use_effective_derived_response_type(client):  # noqa: F811
    flow = ProjectFlow(client).ready()
    state = client.app.state.workflow.repository.read()
    workflow = state.workflows[flow.id]
    chapter = next(c for c in state.chapters.values() if c.project_id == flow.id and c.volume == "technical")
    requirement = next(row for row in workflow["requirements"].values() if row.get("volume") == "technical")
    requirement_text = "每月完成巡检并提交报告。"
    requirement["text"] = requirement_text
    requirement["response_type"] = None
    requirement["deviation_type"] = ""

    def change(current):
        wf = current.workflows[flow.id]
        row = wf["requirements"][requirement["id"]]
        row["text"] = requirement_text
        row["response_type"] = None
        row["deviation_type"] = ""
        wf["technical_outline"] = {
            "title": "技术服务方案", "chapter_id": chapter.id,
            "headings": [{"number": "1", "title": "巡检服务", "task_id": "task-derived", "requirement_id": row["id"]}],
        }
        wf["response_tasks"] = {"task-derived": {"task_id": "task-derived", "requirement_ids": [row["id"]]}}
        current.chapters[chapter.id].content = f"1 巡检服务\n{requirement_text}\n"
        current.projects[flow.id].revision += 1

    client.app.state.workflow.repository.transaction(change)
    matrix = client.get(f"{flow.path}/matrix", headers=flow.headers).json()
    item = next(row for row in matrix["items"] if row["id"] == requirement["id"])
    assert item["response_type"] is None
    assert item["effective_response_type"] == "comply"
    assert item["response_type_source"] == "derived"
    assert item["routing_state"] == "confirmed"

    exported = client.get(f"{flow.path}/matrix.xlsx", headers=flow.headers)
    assert exported.status_code == 200, exported.text
    with ZipFile(BytesIO(exported.content)) as archive:
        xml = archive.read("xl/worksheets/sheet1.xml").decode("utf-8")
    assert "满足" in xml
    assert "未选择" not in xml.split(requirement_text, 1)[-1][:2000]
