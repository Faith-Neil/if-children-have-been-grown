# 为什么有这个文件：锁定 ISSUE-083 PR-3 工作流状态机边界。
# 它解决什么问题：解析未确认时，目录确认、大纲确认与技术整卷生成都必须 409，存量数据读时兼容派生有效口径。

from uuid import uuid4

import pytest

from icg.domain.domain import DomainError, Principal
from test_reference_flow import ProjectFlow, client  # noqa: F401


def _write_headers(flow):
    return {**flow.headers, "If-Match": str(flow.state()["revision"]), "Idempotency-Key": str(uuid4())}


def test_directory_plan_and_volume_generation_require_parse_confirmed(client):  # noqa: F811
    flow = ProjectFlow(client).reviewed()
    assert flow.state()["parse_confirmed"] is False

    chapters = [{"id": c["id"], "title": c["title"], "volume": c["volume"]} for c in flow.state()["chapters"]]
    plan = client.post(f"{flow.path}/plan", json={"chapters": chapters, "confirm_outline": True}, headers=_write_headers(flow))
    assert plan.status_code == 409, plan.text
    assert plan.json()["code"] == "PARSE_NOT_CONFIRMED"

    stream = client.post(f"{flow.path}/technical-volume/stream", json={}, headers=_write_headers(flow))
    assert stream.status_code == 409, stream.text
    assert stream.json()["code"] == "PARSE_NOT_CONFIRMED"

    service = client.app.state.workflow
    account = service.repository.read().accounts["alpha-manager"]
    principal = Principal(account, "synthetic-session")
    with pytest.raises(DomainError) as caught:
        service.confirm_outline_plan(flow.id, principal=principal)
    assert caught.value.status == 409
    assert caught.value.code == "PARSE_NOT_CONFIRMED"

    flow.write("/parse/confirm", {})
    assert flow.state()["parse_confirmed"] is True


def test_legacy_plan_confirmed_reads_as_effective_derived_state():
    from icg.domain.workflow_guards import plan_confirmed_effective

    legacy = {"parse_confirmed": False, "plan_confirmed": True}
    assert plan_confirmed_effective(legacy) is False
    legacy["parse_confirmed"] = True
    assert plan_confirmed_effective(legacy) is True


def test_workspace_exposes_effective_plan_state_and_null_quality_panel(client):  # noqa: F811
    flow = ProjectFlow(client).reviewed()
    workspace = flow.state()
    assert workspace["plan_confirmed"] is False
    assert workspace["plan_confirmed_effective"] is False
    assert workspace["technical_quality"] is None

    flow.write("/parse/confirm", {})
    workspace = flow.state()
    assert "plan_confirmed_effective" in workspace
    assert workspace["technical_quality"] is None
