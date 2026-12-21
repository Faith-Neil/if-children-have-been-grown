# 为什么有这个文件：锁定 ISSUE-083 PR-3 三栏红线台只读聚合契约。
# 它解决什么问题：技术红线、跨章数值冲突、人工补录/商务拍板按根因聚合；空库提示去重；质量 8 条用户面保持 null；SLA 槽位记忆化不改变判定。

from icg.domain.metric_slots import memoized_sla_slots, sla_slots
from icg.domain.redline_board import build_redline_board
from test_reference_flow import ProjectFlow, client  # noqa: F401


def _fixture():
    outline = {"headings": [
        {"number": "1", "title": "服务保障", "task_id": "t1", "requirement_id": "r1"},
        {"number": "2", "title": "应急响应", "task_id": "t2", "requirement_id": "r2"},
    ]}
    content = """1 服务保障
一级故障响应时间不超过30分钟。
本项目安排[待人工补充：项目经理姓名]负责。

2 应急响应
一级故障响应时间不超过60分钟。
"""
    workflow = {
        "requirements": {},
        "response_tasks": {
            "t1": {"task_id": "t1", "rag": {"datasets_status": {"materials": {"status": "empty"}}}},
        },
        "technical_rag_audit": [
            {"task_id": "t1", "datasets_status": {"materials": {"status": "empty"}}},
        ],
        "technical_facts": {"commitment_ledger": {"entries": [{
            "commitment_key": "c1", "tier": "T2", "frozen_value": "一级故障响应时间不超过15分钟", "owner_chapter_id": "t1",
        }]}},
        "technical_sidecars": {"rejection_lines": [
            "投标人未提供运维服务方案，其投标无效。",
            "未按要求缴纳投标保证金，其投标无效。",
        ]},
    }
    return workflow, outline, content


def test_redline_board_three_lanes_and_actions():
    workflow, outline, content = _fixture()
    board = build_redline_board(workflow, outline, content)
    assert board["category_order"] == ["technical_redline", "numeric_conflict", "manual_completion"]

    technical = board["categories"]["technical_redline"]
    assert technical["count"] == 1 and technical["group_count"] == 1
    assert technical["groups"][0]["root_cause_code"] == "redline_unaddressed"
    assert "运维服务方案" in technical["groups"][0]["quote"]
    assert all("投标保证金" not in group["quote"] for group in technical["groups"])
    assert technical["groups"][0]["action"]["kind"] == "jump_section"

    numeric = board["categories"]["numeric_conflict"]
    assert numeric["group_count"] == 1 and numeric["count"] == 2
    assert numeric["groups"][0]["fact_key"] == "sla.response.critical"
    assert {item["value"] for item in numeric["groups"][0]["items"]} == {"0-30minute", "0-60minute"}

    manual = board["categories"]["manual_completion"]
    roots = {group["root_cause_code"]: group for group in manual["groups"]}
    assert set(roots) == {"placeholder_gap", "commitment_t2_pending", "dataset_empty"}
    assert roots["placeholder_gap"]["action"]["kind"] == "jump_section"
    assert roots["commitment_t2_pending"]["action"] == {"kind": "decide_commitment", "label": "打开商务拍板", "target": "c1"}
    assert roots["dataset_empty"]["fact_key"] == "library.materials"
    assert roots["dataset_empty"]["count"] == 1  # response_tasks 与 audit 的同一空库事实不重复计数
    assert board["total_items"] == 6


def test_workspace_quality_panel_is_deprecated_null(client):  # noqa: F811
    flow = ProjectFlow(client).reviewed()
    workspace = flow.state()
    assert workspace["technical_quality"] is None
    assert "redline_board" in workspace


def test_memoized_sla_slots_same_result_and_independent_lists():
    text = "一级故障响应时间不超过30分钟，二级故障恢复时间不超过4小时。"
    first = memoized_sla_slots(text)
    expected = sla_slots(text)
    assert [(slot.dimension, slot.severity, slot.value.low, slot.value.high, slot.value.unit) for slot in first] == [
        (slot.dimension, slot.severity, slot.value.low, slot.value.high, slot.value.unit) for slot in expected
    ]
    first.clear()
    second = memoized_sla_slots(text)
    assert len(second) == len(expected)
    assert second is not expected

def test_redline_board_reads_l1_rows_from_response_tasks():
    line = "投标人未提供全天候远程运维服务方案，其投标无效。"
    workflow = {
        "requirements": {"r-task": {
            "id": "r-task", "text": line, "extracted_summary": line,
            "is_rejection_criterion": True, "requirement_type": "technical",
        }},
        "response_tasks": {"task-x": {"task_id": "task-x", "requirement_ids": ["r-task"]}},
        "technical_sidecars": {"rejection_lines": []},
    }
    outline = {"headings": [{"number": "1", "title": "运维服务", "task_id": "task-x"}]}
    content = "1 运维服务\n本节描述项目组织与实施步骤。\n"

    board = build_redline_board(workflow, outline, content)

    technical = board["categories"]["technical_redline"]
    assert technical["count"] == 1
    assert technical["groups"][0]["quote"] == line
    assert technical["groups"][0]["root_cause_code"] == "redline_unaddressed"
