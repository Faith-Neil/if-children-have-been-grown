# 为什么有这个文件：验证任务与模型对应表（PRD v1.8 §6.4、§6.5；APP-M2-T040）。
# 它解决什么问题：只有公司管理员能改；首选本地时备用不能是云端、备用不能与首选相同、只能选本公司真实模型（表格驱动）；
# 没有单独绑定模型的项目，各任务按对应表取首选与备用，主模型失败时改用表里的备用；敏感项目首选不是本地时拒绝。

import json
import re

import httpx
import pytest
from fastapi.testclient import TestClient

from icg.app.main import create_app
from test_reference_flow import ProjectFlow, login


@pytest.fixture
def routed():
    calls = []

    def handler(request):
        calls.append(request.url.host)
        if request.url.host == "down.local":
            return httpx.Response(503, json={})
        # 本标检索命中时预检要求样例引用真实 [标:…]；从提示词回抄一个合法标记。
        try:
            messages = json.loads(request.content.decode("utf-8")).get("messages") or []
            prompt = "\n".join(str(item.get("content") or "") for item in messages)
        except Exception:
            prompt = ""
        cites = re.findall(r"\[标:[^\]]+\]", prompt)
        content = "每月开展一次例行巡检" + (cites[-1] if cites else "")
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})
    with TestClient(create_app(model_transport=httpx.MockTransport(handler))) as client:
        platform = login(client, "admin")
        admin = login(client, "alpha-company-admin")
        # 模型管理已收口平台管理员；测试夹具由平台管理员代建 alpha 租户配置，路由本身仍由公司管理员保存。
        for ident, host, local in (("local-a", "down.local", True), ("local-b", "local-b.local", True), ("cloud-c", "cloud.internal", False)):
            created = client.post("/api/v1/model-configs", headers=platform, json={
                "id": ident, "company_id": "alpha", "base_url": f"http://{host}", "model": ident, "is_local": local, "allow_sensitive": local,
                "stream_enabled": False})
            assert created.status_code in (200, 409), created.text
        yield client, admin, calls


def _put(client, headers, routes, revision=None):
    extra = {"If-Match": str(revision)} if revision is not None else {}
    return client.put("/api/v1/task-model-routes", headers={**headers, **extra}, json={"routes": routes})


@pytest.mark.parametrize("primary,fallback,message", [
    ("local-a", "cloud-c", "备用只能是本地模型"),
    ("local-a", "local-a", "不能与首选相同"),
    (None, "local-b", "先选首选模型"),
    ("nope", None, "不存在或不属于本公司"),
])
def test_invalid_routes_are_refused(routed, primary, fallback, message):
    client, admin, _ = routed
    resp = _put(client, admin, [{"task": "assistant_suggest", "primary_config_id": primary, "fallback_config_id": fallback}])
    assert resp.status_code == 422 and message in resp.json()["message"]


def test_only_company_admin_saves_and_revision_is_checked(routed):
    client, admin, _ = routed
    listed = client.get("/api/v1/task-model-routes", headers=admin).json()
    assert {t["task"] for t in listed["tasks"]} == {
        "chapter_generation", "technical_structure", "assistant_qa", "assistant_suggest",
    }
    assert _put(client, login(client, "alpha-manager"), []).status_code == 403
    ok = _put(client, admin, [{"task": "assistant_suggest", "primary_config_id": "cloud-c", "fallback_config_id": "local-b"}], 0)
    assert ok.status_code == 200 and ok.json()["revision"] == 1
    assert _put(client, admin, [], 0).status_code == 409


def test_unbound_projects_follow_the_route_and_fall_back_to_its_backup(routed):
    client, admin, calls = routed
    assert _put(client, admin, [{"task": "assistant_suggest", "primary_config_id": "local-a", "fallback_config_id": "local-b"}]).status_code == 200
    flow = ProjectFlow(client).ready()
    chapter = next(c for c in flow.state()["chapters"] if c["volume"] == "technical")
    start = chapter["content"].index("每月安排巡检")
    resp = client.post(f"{flow.path}/chapters/{chapter['id']}/selection-rewrites/stream", headers=flow.headers, json={
        "base_revision": chapter["revision"], "start": start, "end": start + 6, "selected_text": "每月安排巡检",
        "knowledge_base_enabled": False, "count": 3})
    events = [json.loads(b.split("data: ", 1)[1]) for b in resp.text.split("\n\n") if "data: " in b]
    assert events[0]["model"] == "local-a" and events[0]["fallback_model"] == "local-b"
    batch = events[-1]["batch"]
    assert {s["model"] for s in batch["samples"]} == {"local-b"} and "cloud.internal" not in calls

    _put(client, admin, [{"task": "assistant_suggest", "primary_config_id": "cloud-c", "fallback_config_id": None}])
    flow.write("", {"sensitive": True}, "PATCH")
    chapter = next(c for c in flow.state()["chapters"] if c["volume"] == "technical")
    refused = client.post(f"{flow.path}/chapters/{chapter['id']}/selection-rewrites/stream", headers=flow.headers, json={
        "base_revision": chapter["revision"], "start": start, "end": start + 6, "selected_text": "每月安排巡检",
        "knowledge_base_enabled": False, "count": 3})
    assert refused.status_code == 403 and refused.json()["code"] == "SENSITIVE_PROJECT_REQUIRES_LOCAL_MODEL"


def test_project_binding_beats_structure_route_and_unbind_restores_route(routed):
    """统一 3 层继承链（ISSUE-063 终审热修）：项目显式覆盖恒优先于任务路由；
    解绑恢复跟随公司默认后，目录抽取与偏离回落到任务路由。"""
    client, admin, _calls = routed
    assert _put(client, admin, [{"task": "technical_structure", "primary_config_id": "local-b", "fallback_config_id": None}]).status_code == 200
    cloud = _put(client, admin, [{"task": "technical_structure", "primary_config_id": "cloud-c", "fallback_config_id": None}])
    assert cloud.status_code == 422 and "只能使用本地模型" in cloud.json()["message"]
    assert _put(client, admin, [{"task": "technical_structure", "primary_config_id": "local-b", "fallback_config_id": None}]).status_code == 200
    flow = ProjectFlow(client).ready()
    assert client.post(f"/api/v1/projects/{flow.id}/model-config", headers=flow.headers, json={"model_config_id": "local-a"}).status_code == 200
    state = client.app.state.service.repository.read()
    structure = client.app.state.service.resolve_model_provider(state, flow.id, "technical_structure")
    writer = client.app.state.service.resolve_model_provider(state, flow.id, "chapter_generation")
    assert structure.model == "local-a"
    assert writer.model == "local-a"
    # 恢复跟随公司默认（空绑定解绑）：结构任务回落到任务路由 local-b
    assert client.post(f"/api/v1/projects/{flow.id}/model-config", headers=flow.headers, json={"model_config_id": None}).status_code == 200
    state = client.app.state.service.repository.read()
    structure = client.app.state.service.resolve_model_provider(state, flow.id, "technical_structure")
    assert structure.model == "local-b"
