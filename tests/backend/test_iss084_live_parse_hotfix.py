# 为什么有这个文件：回归三行业真机终验暴露的解析确认死锁与重解析半迁移。
# 它解决什么问题：近似重复合并必须进入正式终态；manual+空响应不得让条款永久不可确认。

from copy import deepcopy

from _parse_helpers import raw_rows
from test_reference_flow import ProjectFlow, client  # noqa: F401


def _seed_near_duplicate_rows(flow, count=32):
    service = flow.client.app.state.service

    def seed(state):
        workflow = state.workflows[flow.id]
        template = deepcopy(next(iter(workflow["requirements"].values())))
        file_id = template["source"]["file_id"]
        for index in range(count):
            token = f"合成巡检子项{index:02d}"
            short_text = f"{token}：乙方应提供现场巡检服务。"
            long_text = f"{token}：乙方应提供现场巡检服务，并按周提交1份巡检报告。"
            for suffix, text in (("short", short_text), ("long", long_text)):
                rid = f"req-syn-{suffix}-{index:02d}"
                row = deepcopy(template)
                row.update(
                    id=rid,
                    text=text,
                    category="technical",
                    volume="technical",
                    chapter_id=None,
                    status="pending",
                    response="",
                    response_type="comply",
                    deviation_type="none",
                    deviation_reason="",
                    response_origin="manual",
                    reason="",
                    evidence_ids=[],
                    source={"file_id": file_id, "page": 1, "quote": text},
                    references=[],
                    reference_status="none",
                    manually_edited=False,
                    confidence=1.0,
                    unreadable=False,
                    merge_status=None,
                    merged_ids=[],
                    sources=[],
                    technical_clause=True,
                    clause_cleaned=False,
                    requirement_scope="technical",
                    non_tech_category="",
                    clause_fragment=False,
                    fragment_reason="",
                    fragment_completed=False,
                    confirmed_by=None,
                    confirmed_by_name=None,
                    confirmed_at=None,
                )
                row.pop("merged_into", None)
                workflow["requirements"][rid] = row
        state.projects[flow.id].revision += 1

    service.repository.transaction(seed)


def test_near_duplicate_terminal_merge_batch_confirm_and_parse_confirm(client):
    """64 条近重复条款重解析后：短条终态并入长条，长条可批量确认，confirm 不再 409。"""
    flow = ProjectFlow(client).reviewed()
    _seed_near_duplicate_rows(flow)

    flow.write("/parse", {})
    rows = {row["id"]: row for row in raw_rows(flow, "requirements")}
    shorts = [rows[f"req-syn-short-{index:02d}"] for index in range(32)]
    longs = [rows[f"req-syn-long-{index:02d}"] for index in range(32)]

    assert all(row["status"] == "rejected" for row in shorts)
    assert all(row.get("merge_status") == "merged" and row.get("merged_into") for row in shorts)
    assert all(row.get("pre_merge", {}).get("status") == "pending" and row.get("merged_at") for row in shorts)
    assert all(row.get("merge_status") == "primary" for row in longs)
    assert all(row.get("merged_ids") == [f"req-syn-short-{index:02d}"] for index, row in enumerate(longs))
    assert all(any(item.get("requirement_id") == row["merged_ids"][0] for item in row.get("sources") or []) for row in longs)
    assert not any(row.get("response_origin") == "manual" and not row.get("response") for row in rows.values())
    assert all(row.get("response_origin") == "awaiting_generation" for row in longs)

    flow.write("/requirements/batch-confirm", {"requirement_ids": [row["id"] for row in longs]})
    result = flow.write("/parse/confirm", {})
    assert result["parse_confirmed"] is True


def test_legacy_pending_merged_row_does_not_block_parse_confirm(client):
    """存量脏数据即使仍是 pending，只要已并入主条终态，也不参与 confirm 的阻断统计。"""
    flow = ProjectFlow(client).reviewed()
    service = flow.client.app.state.service

    def seed(state):
        workflow = state.workflows[flow.id]
        template = deepcopy(next(iter(workflow["requirements"].values())))
        primary = deepcopy(template)
        primary["id"] = "req-syn-primary"
        primary.update(merge_status="primary", merged_ids=["req-syn-zombie"], status="confirmed")
        zombie = deepcopy(template)
        zombie["id"] = "req-syn-zombie"
        zombie.update(merge_status="merged", merged_into="req-syn-primary", status="pending",
                      response="", response_origin="manual")
        workflow["requirements"][primary["id"]] = primary
        workflow["requirements"][zombie["id"]] = zombie
        state.projects[flow.id].revision += 1

    service.repository.transaction(seed)
    result = flow.write("/parse/confirm", {})
    assert result["parse_confirmed"] is True


def test_matrix_late_write_does_not_half_overwrite_manual_confirmation(client, monkeypatch):
    """锁外检索结束晚于人工确认时，旧快照不得把 response/status 半覆盖回抽取初始态。"""
    flow = ProjectFlow(client).reviewed()
    service = flow.client.app.state.service
    workflow_service = flow.client.app.state.workflow
    target_id = "req-syn-late-write"

    def seed(state):
        workflow = state.workflows[flow.id]
        row = deepcopy(next(iter(workflow["requirements"].values())))
        row.update(id=target_id, status="pending", response="", technical_clause=True,
                   confirmed_by=None, confirmed_by_name=None, confirmed_at=None)
        row.pop("response_type", None)
        row.pop("deviation_type", None)
        row.pop("response_origin", None)
        workflow["requirements"][target_id] = row
        state.projects[flow.id].revision += 1

    service.repository.transaction(seed)

    import icg.domain.technical_matrix as matrix

    def slow_fill(_state, draft, **_kwargs):
        draft["requirements"][target_id]["response_origin"] = "awaiting_generation"

        def concurrent_human_confirm(state):
            row = state.workflows[flow.id]["requirements"][target_id]
            row.update(response="无偏离。按本次招标文件要求响应。", response_type="comply",
                       deviation_type="none", response_origin="manual", status="confirmed",
                       confirmed_at="2026-12-22T00:00:00+00:00")
            state.projects[flow.id].revision += 1

        service.repository.transaction(concurrent_human_confirm)
        draft["technical_retrieval"] = "done"

    monkeypatch.setattr(matrix, "fill_technical_responses", slow_fill)
    from icg.domain.domain import Principal, task_principal
    account = service.repository.read().accounts["alpha-manager"]
    principal = task_principal(Principal(account, "synthetic-session"))
    workflow_service._fill_technical_matrix_unlocked(principal, flow.id, None)

    row = {item["id"]: item for item in raw_rows(flow, "requirements")}[target_id]
    assert row["status"] == "confirmed"
    assert row["response"] == "无偏离。按本次招标文件要求响应。"
    assert row["response_origin"] == "manual"
    assert row["response_type"] == "comply"


def test_reconcile_response_state_uses_generation_eligible_scope():
    """manual+空响应整体重置：真技术行回正文提炼；已分流行清空人工口径等待重选。"""
    from icg.domain.parse_decisions import reconcile_response_state

    workflow = {"requirements": {
        "tech": {"id": "tech", "technical_clause": True, "requirement_scope": "technical",
                 "status": "confirmed", "response": "", "response_origin": "manual",
                 "response_type": "comply", "deviation_type": "none", "confirmed_at": "x"},
        "qualification": {"id": "qualification", "technical_clause": True, "requirement_scope": "non_technical",
                          "non_tech_category": "qualification", "status": "pending", "response": "",
                          "response_origin": "manual", "response_type": "comply", "deviation_type": "none"},
    }}
    reconcile_response_state(workflow, "2026-12-23T00:00:00+00:00")

    assert workflow["requirements"]["tech"]["response_origin"] == "awaiting_generation"
    assert workflow["requirements"]["tech"]["status"] == "pending"
    assert workflow["requirements"]["tech"]["confirmed_at"] is None
    assert workflow["requirements"]["qualification"]["response_origin"] == ""
    assert workflow["requirements"]["qualification"]["response_type"] is None
