# ISSUE-083 PR-2 封板 #5：两条生成路径随正文持久化承诺账本 + 版本防覆盖守卫（合成数据）。
# ① 改全局响应时限后重新生成 → 决策抽屉读取的工作区账本立即反映新值；
# ② 生成期间并发完成的人工拍板绝不因生成落盘被旧快照覆盖。
from __future__ import annotations

import json
import threading
import time
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from icg_demo.main import create_app
from test_reference_flow import login
from test_technical_sources import _confirm_plan, _parse_clause

@pytest.fixture()
def client():
    with TestClient(create_app()) as actual:
        yield actual


def _post(client, headers, project_id, revision, path, payload, expected=200):
    result = client.post(
        f"/api/v1/projects/{project_id}{path}",
        headers={**headers, "If-Match": str(revision), "Idempotency-Key": str(uuid4())},
        json=payload,
    )
    assert result.status_code == expected, result.text
    return result.json()


def _workspace(client, headers, project_id):
    result = client.get(f"/api/v1/projects/{project_id}/workspace", headers=headers)
    assert result.status_code == 200, result.text
    return result.json()


def _ledger(workspace) -> dict:
    sheet = workspace.get("global_fact_sheet") or {}
    ledger = sheet.get("commitment_ledger") or {}
    assert isinstance(ledger, dict)
    return ledger


class _Model:
    is_real_model = True
    is_local = True
    stream_enabled = False
    base_url = "http://127.0.0.1:9"

    def suggest(self, _system, user):
        title = user.split("标题：", 1)[1].split("\n", 1)[0] if "标题：" in user else "本节"
        return (
            f"针对「{title}」，我公司承诺按招标要求逐项落实服务机制，"
            "明确响应时限与恢复时限，建立巡检台账与审批回退流程，"
            "交付物按月归档并供验收核对，过程可追溯。本节完成。"
        )


def _ready_project(client):
    headers = login(client)
    project_id, _ws = _parse_clause(client, headers, "服务方案中应包含数据库的健康检查、故障处理、标准服务等。故障响应时间不得超过30分钟。")
    workspace = _confirm_plan(client, headers, project_id)
    model = _Model()
    client.app.state.workflow.demo.resolve_model_provider = lambda *_args, **_kwargs: model
    return headers, project_id, workspace


def _generate_sync(client, headers, project_id, workspace):
    return _post(client, headers, project_id, workspace["revision"], "/generate", {})


def test_regeneration_persists_refrozen_ledger_to_workspace(client):
    # ① 改全局响应时限后重新生成 → 决策抽屉读取的工作区账本立即反映新账本值。
    headers, project_id, workspace = _ready_project(client)

    first = _generate_sync(client, headers, project_id, workspace)
    assert first["job"]["status"] == "completed"
    workspace = _workspace(client, headers, project_id)
    ledger_v1 = _ledger(workspace)
    assert ledger_v1.get("entries"), "生成落盘后工作区必须能读到冻结账本条目"
    version_v1 = int(ledger_v1.get("version") or 0)

    # 人工改全局响应时限（事实表编辑）。
    sheet = workspace.get("global_fact_sheet") or {}
    payload = {key: sheet.get(key) for key in (
        "project_name", "client_name", "service_period", "warranty_period", "sla_response",
    ) if sheet.get(key) not in (None, "")}
    payload["sla_response"] = "15分钟"
    updated = client.put(
        f"/api/v1/projects/{project_id}/global-fact-sheet",
        headers={**headers, "If-Match": str(workspace["revision"]), "Idempotency-Key": str(uuid4())},
        json=payload,
    )
    assert updated.status_code == 200, updated.text

    workspace = _workspace(client, headers, project_id)
    second = _generate_sync(client, headers, project_id, workspace)
    assert second["job"]["status"] == "completed"
    workspace = _workspace(client, headers, project_id)
    ledger_v2 = _ledger(workspace)
    assert int(ledger_v2.get("version") or 0) > version_v1, "重新生成后账本版本必须推进并持久化"
    values = json.dumps(ledger_v2.get("entries") or [], ensure_ascii=False)
    assert "15分钟" in values or "15 分钟" in values, "决策抽屉立即读到新账本值（人工响应时限）"


def test_concurrent_manual_decision_not_overwritten_by_generation(client):
    # ② 生成期间并发完成新的人工拍板 → 生成落盘后新决策不被旧快照覆盖。
    headers, project_id, workspace = _ready_project(client)

    # 先生成一次，确保账本存在 T2 条目可拍板；若无 T2 则直接注入一条合成 T2 再冻结。
    first = _generate_sync(client, headers, project_id, workspace)
    assert first["job"]["status"] == "completed"
    workspace = _workspace(client, headers, project_id)
    repository = client.app.state.service.repository

    def ensure_t2(state):
        wf = state.workflows[project_id]
        facts = wf.setdefault("technical_facts", {})
        ledger = facts.setdefault("commitment_ledger", {"entries": [], "version": 0})
        if not any(str(e.get("tier") or "") == "T2" for e in ledger.get("entries") or [] if isinstance(e, dict)):
            (ledger.setdefault("entries") or []).append({
                "commitment_key": "sla.enhance_test", "tier": "T2",
                "frozen_value": "重大故障 10 分钟内响应", "category": "sla",
                "stance": "exceed",
            })
            ledger["version"] = int(ledger.get("version") or 0) + 1
        state.projects[project_id].revision += 1
    repository.transaction(ensure_t2)

    workspace = _workspace(client, headers, project_id)

    # 用门控模型挂起生成，在生成进行中完成人工拍板。
    gate = threading.Event()
    started = threading.Event()

    class GatedModel(_Model):
        stream_enabled = True

        def stream_suggest(self, instruction, content, *, on_delta, cancel=None):
            text = self.suggest(instruction, content)
            on_delta(text[:6])
            started.set()
            deadline = time.monotonic() + 15
            while not gate.is_set():
                if time.monotonic() > deadline:
                    raise AssertionError("测试门控未放行")
                time.sleep(0.02)
            on_delta(text[6:])
            return text

    gated = GatedModel()
    client.app.state.workflow.demo.resolve_model_provider = lambda *_args, **_kwargs: gated

    sink = []

    def run_stream():
        response = client.post(
            f"/api/v1/projects/{project_id}/technical-volume/stream",
            headers={**headers, "If-Match": str(workspace["revision"]), "Idempotency-Key": str(uuid4())},
            json={},
        )
        sink.append(response)

    worker = threading.Thread(target=run_stream, daemon=True)
    worker.start()
    assert started.wait(timeout=15), "模型未进入生成中状态"

    # 生成进行中：完成 sla.enhance_test 的人工拍板（approve → 转 T1，版本 +1）。
    decided = _post(
        client, headers, project_id, _workspace(client, headers, project_id)["revision"],
        "/commitments/sla.enhance_test/decision",
        {"decision": "approve", "note": "合成测试：生成期间并发拍板。"},
    )
    decision_version = int(decided.get("ledger_version") or 0)
    assert decision_version >= 1

    gate.set()
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline and (not sink or worker.is_alive()):
        time.sleep(0.05)
    worker.join(timeout=5)
    assert sink and sink[0].status_code == 200, (sink and sink[0].status_code, sink and sink[0].text[:300])

    workspace = _workspace(client, headers, project_id)
    ledger = _ledger(workspace)
    entry = next(
        (e for e in ledger.get("entries") or [] if str(e.get("commitment_key") or "") == "sla.enhance_test"),
        None,
    )
    assert entry is not None, "拍板条目不得因生成落盘丢失"
    assert str(entry.get("tier") or "") == "T1", "生成落盘绝不可用旧快照覆盖新拍板（approve 应转 T1）"
    assert entry.get("approved_by"), "拍板留痕不得丢失"
    assert int(ledger.get("version") or 0) >= decision_version, "账本版本不得回退"
