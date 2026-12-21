# 为什么有这个文件：ISSUE-064 第一波后端聚焦回归。
# 覆盖模型冷加载档案、目录重跑权限、RAG 去噪/过滤/重排、动态质量八条、批量小节重生成、小节写入与默认模型继承。

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from icg.domain.technical_quality import evaluate_quality
from icg.domain.technical_rag import (
    dedupe_similar_chunks,
    extract_search_keywords,
    is_heading_stub,
    is_toc_chunk,
    rerank_chunks_by_query,
    section_query,
)
from icg.domain.technical_volume import write_volume
from icg.infra.openai_model import (
    JSON_CALL,
    EXTRACT_CALL,
    TREE_CALL,
    SKELETON_CALL,
    ModelCallError,
    OpenAICompatibleConfig,
    OpenAICompatibleModelProvider,
    RetryableModelError,
)
from icg_demo.main import create_app
from test_reference_flow import login
from test_technical_coverage_view import _generate


@pytest.fixture()
def client():
    with TestClient(create_app()) as value:
        yield value


def _acquire_lock(client, headers, chapter_id):
    response = client.post(f"/api/v1/chapters/{chapter_id}/lock", headers=headers, json={"takeover_reason": None})
    assert response.status_code == 200, response.text
    return response.json()["lease_token"]


def test_model_profiles_and_retry_error_cause():
    assert JSON_CALL.timeout_seconds == 60
    assert EXTRACT_CALL.timeout_seconds == 120
    assert TREE_CALL.timeout_seconds == 420
    assert SKELETON_CALL.timeout_seconds == 420 and SKELETON_CALL.max_tokens == 4096

    provider = OpenAICompatibleModelProvider(
        OpenAICompatibleConfig(base_url="http://127.0.0.1:11434", model="qwen3", retries=0),
        transport=object(),
    )
    provider._once = lambda *_args, **_kwargs: (_ for _ in ()).throw(RetryableModelError("timeout"))
    with pytest.raises(ModelCallError) as raised:
        provider.suggest("s", "u")
    assert "timeout" in str(raised.value)
    assert isinstance(raised.value.__cause__, RetryableModelError)


def test_project_lead_can_rebuild_outline_but_writer_readonly_foreign_cannot(client):
    headers, project_id, _events = _generate(client)
    workspace = client.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
    team = client.put(f"/api/v1/projects/{project_id}/team", headers={
        **headers, "If-Match": str(workspace["revision"]), "Idempotency-Key": str(uuid4())}, json={
        "members": [
            {"user_id": "alpha-manager", "project_role": "lead", "volumes": ["technical"]},
            {"user_id": "alpha-editor", "project_role": "writer", "volumes": ["technical"]},
            {"user_id": "alpha-viewer", "project_role": "readonly", "volumes": ["technical"]},
        ],
        "volumes": [{"volume": "technical", "owner_id": "alpha-manager"}], "assembly_owner_id": "alpha-manager"})
    assert team.status_code == 200, team.text
    path = f"/api/v1/projects/{project_id}/technical-outline/rebuild-model"

    lead = client.post(path, json={}, headers=headers)
    assert lead.status_code != 403, lead.text
    for account in ("alpha-editor", "alpha-viewer"):
        denied = client.post(path, json={}, headers=login(client, account))
        assert denied.status_code == 403, (account, denied.text)
    foreign = client.post(path, json={}, headers=login(client, "beta-manager"))
    assert foreign.status_code in (403, 404), foreign.text


def test_rag_keyword_extraction_and_query_are_denoised():
    terms = extract_search_keywords("甲方要求投标人根据本项目涉及 IBM AIX Oracle SLA 7×24 提供技术服务方案")
    assert "IBM" in terms and "AIX" in terms and "Oracle" in terms and "SLA" in terms and "7×24" in terms
    assert "甲方" not in terms and "投标人" not in terms and "技术服务方案" not in terms
    query = section_query("数据库巡检", points=["每月提交数据库巡检报告，2小时响应故障"])
    assert len(query) <= 60
    assert "甲方" not in query and "技术服务方案" not in query
    assert "数据库巡检" in query


def test_rag_noise_filters_dedupe_positive_demote_and_rerank():
    toc = "第一章 招标公告\t1\n第二章 投标人须知\t5\n第三章 技术要求\t12"
    assert is_toc_chunk(toc)
    assert is_heading_stub("二、平台架构概览")
    assert not is_heading_stub("数据库备份核对完成后保留巡检记录，并按月份归档交付。")

    chunks = [
        {"content": "相同正文" + "x" * 200, "score": 0.5, "dataset_kind": "history", "name": "V2.3(2).docx"},
        {"content": "相同正文" + "x" * 200, "score": 0.4, "dataset_kind": "history", "name": "V2.3(3).docx"},
        {"content": "另一条", "score": 0.3, "dataset_kind": "history", "name": "other"},
    ]
    assert len(dedupe_similar_chunks(chunks)) == 2

    ranked = rerank_chunks_by_query([
        {"content": "甲方应向乙方提供项目采购流程说明", "score": 0.9, "name": "cover"},
        {"content": "IBM AIX 巡检每季度执行并记录", "score": 0.5, "name": " substantive "},
    ], "IBM AIX 巡检")
    assert ranked[0]["name"].strip() == "substantive"
    assert all(item["score"] >= 0 for item in ranked)


def test_evaluate_quality_dynamic_counts_hits_and_inner_subheading_preserved():
    workflow = {
        "technical_outline": {"headings": [
            {"level": 1, "number": "1", "title": "总体", "requirement_id": None},
            {"level": 2, "number": "1.1", "title": "巡检方案", "task_id": "t1", "requirement_id": "r1", "requirement_ids": ["r1"]},
            {"level": 2, "number": "1.2", "title": "应急响应", "task_id": "t2", "requirement_id": "r2", "requirement_ids": ["r2"]},
        ]},
        "requirements": {
            "r1": {"id": "r1", "technical_clause": True, "status": "confirmed", "section_kind": "scoring", "text": "每月巡检数据库"},
            "r2": {"id": "r2", "technical_clause": True, "status": "confirmed", "section_kind": "spec", "text": "技术规格书响应"},
        },
        "response_tasks": {"t1": {"verify_warnings": ["跨节口径冲突：SLA响应本节取30分钟，他节出现2小时"]}},
    }
    content = """1 总体

1.1 巡检方案
完全满足要求，全力配合。
1.1.1 内部步骤
这段内部小标题后的内容仍属于巡检方案。
1.2 应急响应
本项目按招标要求建立响应机制。
"""
    result = evaluate_quality(workflow, content)
    assert result["total_count"] == 8
    assert result["covered_count"] == result["total_count"]
    assert result["warning_count"] >= 1
    assert all("suggestion" in rule and "affected_sections" in rule for rule in result["rules"])
    flattened = [hit for rule in result["rules"] for hit in rule["affected_sections"]]
    assert any(hit["task_id"] == "t1" and hit["rewrite_hint"] for hit in flattened)


def test_batch_sections_regeneration_preserves_other_sections_and_inner_headings():
    class Model:
        is_real_model = True
        is_local = True
        base_url = "http://127.0.0.1:9"

        def suggest(self, _system, user):
            return "本项目按招标要求重写的是否合规正文，包含步骤、频次、责任人与交付记录。" * 2

    workflow = {
        "parse_confirmed": True,
        "plan_confirmed": True,
        "technical_outline": {"chapter_id": "c1", "headings": [
            {"level": 1, "number": "1", "title": "巡检", "task_id": "t1", "requirement_id": "r1", "requirement_ids": ["r1"]},
            {"level": 1, "number": "2", "title": "应急", "task_id": "t2", "requirement_id": "r2", "requirement_ids": ["r2"]},
        ]},
        "requirements": {
            "r1": {"id": "r1", "technical_clause": True, "status": "confirmed", "section_kind": "scoring", "text": "每月巡检"},
            "r2": {"id": "r2", "technical_clause": True, "status": "confirmed", "section_kind": "scoring", "text": "故障响应"},
        },
        "response_tasks": {
            "t1": {"task_id": "t1", "requirement_ids": ["r1"], "response_points": ["每月巡检"]},
            "t2": {"task_id": "t2", "requirement_ids": ["r2"], "response_points": ["故障响应"]},
        },
        "files": {"f1": {"pages": ["每月巡检，故障响应"]}},
    }
    chapter = SimpleNamespace(id="c1", content="1 巡检\n旧巡检\n\n2 应急\n保留应急正文\n2.1.1 内部升级步骤\n这行不能被截断\n", revision=3)
    state = SimpleNamespace(chapters={"c1": chapter}, projects={"p": SimpleNamespace(id="p", company_id="alpha")})
    result = write_volume(state, "p", workflow, None, Model(), sections=["t1"])
    assert result["failed"] == []
    assert "旧巡检" not in chapter.content
    assert "保留应急正文" in chapter.content
    assert "2.1.1 内部升级步骤" in chapter.content and "这行不能被截断" in chapter.content


def test_technical_section_apply_modes_undo_conflicts_and_deprecated_quality_null(client):
    headers, project_id, _events = _generate(client)
    workspace = client.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
    row = workspace["coverage_rows"][0]
    chapter_id = workspace["technical_outline"]["chapter_id"]
    repository = client.app.state.service.repository
    state = repository.read()
    chapter = state.chapters[chapter_id]
    base_revision = chapter.revision
    path = f"/api/v1/projects/{project_id}/technical-sections/apply"
    lease_token = _acquire_lock(client, headers, chapter_id)

    replacement = "本项目按招标要求写入替换后的完整小节，包含责任人、频次、时限、交付物与验收记录。"
    response = client.post(path, json={
        "section": row["task_id"], "mode": "replace_section", "text": replacement,
        "base_revision": base_revision, "lease_token": lease_token,
    }, headers=headers)
    assert response.status_code == 200, response.text
    applied = response.json()
    assert applied["chapter_revision"] == base_revision + 1
    assert applied["after_body"] == replacement
    assert applied["technical_quality"] is None

    selected = "责任人、频次"
    selection = client.post(path, json={
        "section": row["task_id"], "mode": "replace_selection", "selected_text": selected,
        "text": "明确责任工程师、每月频次", "base_revision": applied["chapter_revision"], "lease_token": lease_token,
    }, headers=headers)
    assert selection.status_code == 200, selection.text
    assert "明确责任工程师、每月频次" in selection.json()["after_body"]

    inserted = client.post(path, json={
        "section": row["task_id"], "mode": "insert_at_cursor", "cursor_offset": 0,
        "text": "| 事项 | 频次 |\n| --- | --- |\n| 巡检 | 每月 |",
        "base_revision": selection.json()["chapter_revision"], "lease_token": lease_token,
    }, headers=headers)
    assert inserted.status_code == 200, inserted.text
    assert inserted.json()["after_body"].startswith("| 事项 | 频次 |")

    # 撤销契约：携带写入后期望正文与 applied_revision；节内无后续人工修改时允许回滚
    undo = client.post(path, json={
        "section": row["task_id"], "mode": "replace_section", "text": applied["before_body"],
        "base_revision": inserted.json()["chapter_revision"], "lease_token": lease_token,
        "expected_current_body": inserted.json()["after_body"],
        "applied_revision": inserted.json()["chapter_revision"],
    }, headers=headers)
    assert undo.status_code == 200, undo.text
    assert undo.json()["after_body"] == applied["before_body"]

    conflict = client.post(path, json={
        "section": row["task_id"], "mode": "replace_section", "text": "again",
        "base_revision": base_revision, "lease_token": lease_token,
    }, headers=headers)
    assert conflict.status_code == 409 and conflict.json()["code"] == "VERSION_CONFLICT", conflict.text


def test_new_project_inherits_company_default_model_without_binding(client):
    headers = login(client, "alpha-manager")
    service = client.app.state.service
    from icg.infra.model_config_storage import ModelConfig
    from icg.domain.task_model_routes import STORE

    def seed(state):
        state.model_configs["cfg-default"] = ModelConfig(id="cfg-default", company_id="alpha", name="默认", model="qwen3")
        state.service_stores.setdefault(STORE, {})["alpha"] = {"routes": {}, "revision": 1, "default_model_config_id": "cfg-default"}
    service.repository.transaction(seed)

    created = client.post("/api/projects", json={"name": "默认模型继承验证"}, headers=headers)
    assert created.status_code == 200, created.text
    project_id = created.json()["id"]
    state = service.repository.read()
    assert project_id not in state.project_model_configs
    cfg, _backup = service._effective_model_config(state, state.projects[project_id], project_id, "chapter_generation")
    assert cfg is not None and cfg.id == "cfg-default"


def test_circuit_breaker_opens_on_wrapped_transport_errors(monkeypatch):
    """模型服务器宕机（transport 被包装上浮）时熔断必须生效：剩余节不再空转重试。

    回归依据：流式/非流式重试耗尽后统一包装为普通 ModelCallError，底层
    RetryableModelError 仅在 __cause__ 链；旧实现用顶层 isinstance 判定，
    熔断对该故障模式失聪（真实事故：服务器崩溃后 19 节空转 15 分钟）。
    """
    from types import SimpleNamespace
    from icg.domain.technical_volume import write_volume
    from icg.infra.openai_model import ModelCallError, RetryableModelError

    monkeypatch.setenv("ICG_SECTION_CIRCUIT_LIMIT", "2")
    monkeypatch.setenv("ICG_SECTION_CONCURRENCY", "1")

    calls = {"n": 0}

    class DeadModel:
        is_real_model = True
        is_local = True
        base_url = "http://192.168.0.246:11434"

        def stream_suggest(self, *args, **kwargs):
            calls["n"] += 1
            raise ModelCallError("openai-compatible model call failed (transport: ReadError)") from RetryableModelError(
                "transport: ReadError")

        def suggest(self, *args, **kwargs):
            return self.stream_suggest(*args, **kwargs)

    headings = [
        {"level": 1, "number": "1", "title": "总体方案", "task_id": "t1", "requirement_id": "r1"},
        {"level": 1, "number": "2", "title": "巡检服务", "task_id": "t2", "requirement_id": "r1"},
        {"level": 1, "number": "3", "title": "应急响应", "task_id": "t3", "requirement_id": "r1"},
        {"level": 1, "number": "4", "title": "培训服务", "task_id": "t4", "requirement_id": "r1"},
    ]
    clause = "每月巡检数据库并出具报告"
    workflow = {
        "parse_confirmed": True,
        "plan_confirmed": True,
        "technical_outline": {"chapter_id": "c1", "headings": headings},
        "requirements": {
            "r1": {"id": "r1", "technical_clause": True, "text": clause, "status": "confirmed", "section_kind": "scoring"},
        },
        "response_tasks": {
            f"t{i}": {"task_id": f"t{i}", "requirement_ids": ["r1"], "response_points": [clause]} for i in range(1, 5)
        },
        "files": {"f1": {"pages": [f"采购人：某单位。本标要求{clause}。"]}},
    }
    chapter = SimpleNamespace(id="c1", content="", revision=1)
    state = SimpleNamespace(
        chapters={"c1": chapter},
        projects={"p": SimpleNamespace(id="p", name="合成项目", company_id="alpha")},
    )
    events: list[dict] = []
    result = write_volume(state, "p", workflow, None, DeadModel(), on_event=lambda event: events.append(event))
    assert result["failed"] and len(result["failed"]) == 4
    assert any(event.get("event") == "volume.circuit_open" for event in events)
    # 熔断上限 2：第 1、2 节真实调用模型后开路，第 3、4 节直接跳过不再空转
    assert calls["n"] == 2, f"模型调用 {calls['n']} 次，熔断未生效"
    tasks = workflow["response_tasks"]
    assert all(tasks[f"t{i}"].get("generation_status") == "failed" for i in range(1, 5))


def test_materials_zero_hit_adaptive_threshold_retry_matches_real_client_semantics():
    """materials 零命中时按 0.25 自适应降阈补检索；零命中在真实客户端语义下 skipped=True+zero hits。

    回归依据：初版条件用 not result.skipped 判定，而 RAGFlow 客户端零命中恒为 skipped=True，
    真机实证自适应重试从未触发（mock 不失真导致单测假绿）。
    """
    from types import SimpleNamespace
    from icg.domain.knowledge_base import KnowledgeBaseService
    from icg.infra.ragflow_client import RagflowRetrievalResult, RagflowChunk

    calls: list[float] = []

    class FakeClient:
        def retrieve(self, *, similarity_threshold, **kwargs):
            calls.append(similarity_threshold)
            if similarity_threshold <= 0.25:
                chunk = RagflowChunk(
                    id="ck1", content="数据库巡检操作手册", document_id="doc1",
                    dataset_id="ds-mat", similarity=0.31,
                )
                return RagflowRetrievalResult(chunks=[chunk], doc_aggs=[], total=1, skipped=False)
            return RagflowRetrievalResult(chunks=[], doc_aggs=[], total=0, skipped=True, skip_reason="zero hits")

    entry = {
        "source_type": "file", "status": "synced", "document_id": "doc1", "enabled": True,
        "dataset_kind": "materials", "filename": "巡检手册.md", "name": "巡检手册",
        "company_id": "alpha", "source_id": "doc1", "revision": 1, "key": "k1", "item_type": "material",
    }
    index = {
        "entries": {"doc1": entry}, "files": {},
        "datasets": {"materials": {"dataset_id": "ds-mat"}},
    }
    state = SimpleNamespace(service_stores={"kb_index": {"alpha": index}}, materials={}, snippets={})
    repo = SimpleNamespace(read=lambda: state)
    demo = SimpleNamespace(repository=repo)
    svc = KnowledgeBaseService(demo, client_factory=lambda s, c: FakeClient())

    hits, reason = svc.search("alpha", "数据库巡检", kinds={"materials"})
    assert calls[:2] == [0.35, 0.25], f"自适应降阈调用序列异常: {calls}"
    assert len(calls) == 2, f"零命中后仍反复重试: {calls}"

    calls.clear()
    svc.search("alpha", "数据库巡检", kinds={"history"})
    assert len(calls) <= 1, f"history 不应触发 materials 自适应降阈: {calls}"


def _first_task_and_chapter(client, headers, project_id):
    workspace = client.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
    row = workspace["coverage_rows"][0]
    chapter_id = workspace["technical_outline"]["chapter_id"]
    return workspace, row, chapter_id


def test_apply_rejects_missing_or_foreign_session_lease(client):
    """CWE-862：编辑租约无条件强校验。未传令牌、同一账号另一会话持锁，均不得落库。"""
    headers, project_id, _events = _generate(client)
    _workspace, row, chapter_id = _first_task_and_chapter(client, headers, project_id)
    state = client.app.state.service.repository.read()
    base_revision = state.chapters[chapter_id].revision
    path = f"/api/v1/projects/{project_id}/technical-sections/apply"
    body = {"section": row["task_id"], "mode": "replace_section",
            "text": "本项目按招标要求写入的替换正文，包含责任人与时限。", "base_revision": base_revision}

    # 1) 未传租约令牌：schema 层即拒绝（lease_token 必填），绝不落库
    missing = client.post(path, json=body, headers=headers)
    assert missing.status_code == 422, missing.text

    # 2) 同一账号另一会话持锁：会话 A 取锁后，会话 B 即便拿到令牌也因 session_token 不符被拒
    session_b = login(client, "alpha-manager")
    lease_token = _acquire_lock(client, headers, chapter_id)
    foreign = client.post(path, json={**body, "lease_token": lease_token}, headers=session_b)
    assert foreign.status_code == 423, foreign.text

    # 3) 持锁会话本人持正确令牌可写（对照）
    ok = client.post(path, json={**body, "lease_token": lease_token}, headers=headers)
    assert ok.status_code == 200, ok.text


def test_apply_rejects_overwriting_locked_paragraph(client):
    """CWE-863：有章节编辑权的成员通过助手覆盖他人锁定段落 → 409 PARAGRAPH_LOCKED。"""
    headers, project_id, _events = _generate(client)
    workspace, row, chapter_id = _first_task_and_chapter(client, headers, project_id)
    team = client.put(f"/api/v1/projects/{project_id}/team", headers={
        **headers, "If-Match": str(workspace["revision"]), "Idempotency-Key": str(uuid4())}, json={
        "members": [{"user_id": "alpha-manager", "project_role": "lead", "volumes": ["technical"]},
                    {"user_id": "alpha-editor", "project_role": "writer", "volumes": ["technical"]}],
        "volumes": [{"volume": "technical", "owner_id": "alpha-editor"}], "assembly_owner_id": "alpha-manager"})
    assert team.status_code == 200, team.text

    # 项目负责人锁定目标节内一个段落
    manager_lease = _acquire_lock(client, headers, chapter_id)
    detail = client.get(f"/api/chapters/{chapter_id}", headers=headers).json()
    lines = detail["content"].splitlines()
    # 锁定目标节（第一节）正文段落：replace_section 整节替换会覆盖它
    paragraph_key = next(item["key"] for item in detail["paragraphs"]
                         if lines[item["line_start"]].startswith("针对「"))
    locked = client.post(f"/api/v1/projects/{project_id}/chapters/{chapter_id}/paragraph-locks",
                         json={"paragraph_key": paragraph_key, "reason": "业主确认过的承诺口径",
                               "base_revision": detail["revision"]}, headers=headers)
    assert locked.status_code == 200, locked.text
    client.post(f"/api/v1/chapters/{chapter_id}/lock/release", json={"lease_token": manager_lease}, headers=headers)

    # 另一有写权成员持锁后尝试整节替换（会覆盖锁定段落）→ 拒绝
    editor = login(client, "alpha-editor")
    editor_lease = _acquire_lock(client, editor, chapter_id)
    state = client.app.state.service.repository.read()
    denied = client.post(f"/api/v1/projects/{project_id}/technical-sections/apply", json={
        "section": row["task_id"], "mode": "replace_section",
        "text": "本项目按招标要求整节替换的全新正文，完全不保留原段落。", 
        "base_revision": state.chapters[chapter_id].revision, "lease_token": editor_lease,
    }, headers=editor)
    assert denied.status_code == 409 and denied.json()["code"] == "PARAGRAPH_LOCKED", denied.text


def test_undo_rejected_after_human_modification_but_allowed_when_untouched(client):
    """A→助手改为B→人工改为C并提交→撤销不得覆盖 C；未动过的节仍可撤销。"""
    headers, project_id, _events = _generate(client)
    _workspace, row, chapter_id = _first_task_and_chapter(client, headers, project_id)
    lease_token = _acquire_lock(client, headers, chapter_id)
    path = f"/api/v1/projects/{project_id}/technical-sections/apply"
    state = client.app.state.service.repository.read()

    assistant_text = "本项目按招标要求由助手写入的正文，包含责任人、频次与时限。"
    base = state.chapters[chapter_id].revision
    applied = client.post(path, json={
        "section": row["task_id"], "mode": "replace_section", "text": assistant_text,
        "base_revision": base, "lease_token": lease_token,
    }, headers=headers)
    assert applied.status_code == 200, applied.text
    result = applied.json()

    # 人工继续修改本节并提交（走普通编辑提交链路）
    human_content = result["content"].replace(assistant_text, assistant_text + "人工补充的验收口径。")
    committed = client.post(f"/api/chapters/{chapter_id}/versions", headers=headers, json={
        "lease_token": lease_token, "base_revision": result["chapter_revision"],
        "content": human_content, "idempotency_key": str(uuid4()),
        "input_fingerprint": result["input_fingerprint"],
    })
    assert committed.status_code == 200, committed.text

    # 撤销携带写入后期望正文：后端发现节正文已推进，拒绝覆盖人工修改
    stale_undo = client.post(path, json={
        "section": row["task_id"], "mode": "replace_section", "text": result["before_body"],
        "base_revision": committed.json()["revision"], "lease_token": lease_token,
        "expected_current_body": result["after_body"], "applied_revision": result["chapter_revision"],
    }, headers=headers)
    assert stale_undo.status_code == 409 and stale_undo.json()["code"] == "UNDO_CONFLICT", stale_undo.text
    state = client.app.state.service.repository.read()
    assert "人工补充的验收口径" in state.chapters[chapter_id].content

    # 对照：人工修改发生在别节、本节正文未动时，撤销仍可执行
    untouched = client.post(path, json={
        "section": row["task_id"], "mode": "replace_section", "text": assistant_text + "人工补充的验收口径。",
        "base_revision": committed.json()["revision"], "lease_token": lease_token,
        "expected_current_body": assistant_text + "人工补充的验收口径。",
        "applied_revision": committed.json()["revision"],
    }, headers=headers)
    assert untouched.status_code == 200, untouched.text


def test_crlf_candidate_applies_then_undo_succeeds(client):
    """候选文本带 \r\n：落库后 after_body 按 LF 规范返回，立即撤销不再被误判 UNDO_CONFLICT。"""
    headers, project_id, _events = _generate(client)
    _workspace, row, chapter_id = _first_task_and_chapter(client, headers, project_id)
    lease_token = _acquire_lock(client, headers, chapter_id)
    path = f"/api/v1/projects/{project_id}/technical-sections/apply"
    state = client.app.state.service.repository.read()
    crlf_text = "第一段含责任人。\r\n第二段含频次与时限。\r\n第三段收尾。"
    applied = client.post(path, json={
        "section": row["task_id"], "mode": "replace_section", "text": crlf_text,
        "base_revision": state.chapters[chapter_id].revision, "lease_token": lease_token,
    }, headers=headers)
    assert applied.status_code == 200, applied.text
    result = applied.json()
    assert "\r" not in result["after_body"], "after_body 必须与落库 LF 规范一致"
    assert "第一段含责任人。" in result["after_body"]
    state = client.app.state.service.repository.read()
    assert "\r\n" not in state.chapters[chapter_id].content

    undo = client.post(path, json={
        "section": row["task_id"], "mode": "replace_section", "text": result["before_body"],
        "base_revision": result["chapter_revision"], "lease_token": lease_token,
        "expected_current_body": result["after_body"], "applied_revision": result["chapter_revision"],
    }, headers=headers)
    assert undo.status_code == 200, undo.text
    state = client.app.state.service.repository.read()
    assert "第一段含责任人。" not in state.chapters[chapter_id].content

    # 对照：CRLF 写入后人工再改本节，撤销仍正确拒绝（409 UNDO_CONFLICT）
    lease_token = _acquire_lock(client, headers, chapter_id)
    crlf_applied = client.post(path, json={
        "section": row["task_id"], "mode": "replace_section", "text": crlf_text,
        "base_revision": client.app.state.service.repository.read().chapters[chapter_id].revision,
        "lease_token": lease_token,
    }, headers=headers)
    assert crlf_applied.status_code == 200, crlf_applied.text
    redone = crlf_applied.json()
    human_content = redone["content"].replace("第三段收尾。", "第三段收尾。人工追加的验收口径。")
    committed = client.post(f"/api/chapters/{chapter_id}/versions", headers=headers, json={
        "lease_token": lease_token, "base_revision": redone["chapter_revision"],
        "content": human_content, "idempotency_key": str(uuid4()),
        "input_fingerprint": redone["input_fingerprint"],
    })
    assert committed.status_code == 200, committed.text
    stale = client.post(path, json={
        "section": row["task_id"], "mode": "replace_section", "text": redone["before_body"],
        "base_revision": committed.json()["revision"], "lease_token": lease_token,
        "expected_current_body": redone["after_body"], "applied_revision": redone["chapter_revision"],
    }, headers=headers)
    assert stale.status_code == 409 and stale.json()["code"] == "UNDO_CONFLICT", stale.text


def test_undo_after_editing_other_section_keeps_both_bodies_correct(client):
    """仅修改另一小节后撤销本节：本节回滚到写前正文，另一节保留人工修改。"""
    from icg.domain.technical_volume import outline_heading_markers, replace_section_body, section_body
    headers, project_id, _events = _generate(client)
    workspace = client.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
    rows = workspace["coverage_rows"]
    assert len(rows) >= 2, "需要至少两节才能构造跨节场景"
    row_a, row_b = rows[0], rows[1]
    chapter_id = workspace["technical_outline"]["chapter_id"]
    outline = workspace["technical_outline"]
    markers = outline_heading_markers(outline)
    headings = {str(h.get("task_id") or h.get("requirement_id") or ""): h for h in outline.get("headings") or []}
    head_b = headings.get(str(row_b["task_id"]))
    assert head_b, "第二节缺少目录标题"
    lease_token = _acquire_lock(client, headers, chapter_id)
    path = f"/api/v1/projects/{project_id}/technical-sections/apply"

    state = client.app.state.service.repository.read()
    assistant_text = "本节由助手写入的正文，含责任人、频次与时限。"
    applied = client.post(path, json={
        "section": row_a["task_id"], "mode": "replace_section", "text": assistant_text,
        "base_revision": state.chapters[chapter_id].revision, "lease_token": lease_token,
    }, headers=headers)
    assert applied.status_code == 200, applied.text
    result = applied.json()

    # 人工只修改第二节（普通编辑提交链路）
    number_b, title_b = str(head_b.get("number") or ""), str(head_b.get("title") or "")
    content_now = result["content"]
    before_b = section_body(content_now, number_b, title_b, markers)
    assert before_b, "第二节写入前正文不能为空"
    human_b = before_b + "人工在第二节补充的口径。"
    human_content = replace_section_body(content_now, number_b, title_b, human_b, markers)
    assert human_content != content_now
    committed = client.post(f"/api/chapters/{chapter_id}/versions", headers=headers, json={
        "lease_token": lease_token, "base_revision": result["chapter_revision"],
        "content": human_content, "idempotency_key": str(uuid4()),
        "input_fingerprint": result["input_fingerprint"],
    })
    assert committed.status_code == 200, committed.text

    # 撤销第一节：第一节正文未被动过，必须允许且不伤第二节
    undo = client.post(path, json={
        "section": row_a["task_id"], "mode": "replace_section", "text": result["before_body"],
        "base_revision": committed.json()["revision"], "lease_token": lease_token,
        "expected_current_body": result["after_body"], "applied_revision": result["chapter_revision"],
    }, headers=headers)
    assert undo.status_code == 200, undo.text
    final = client.app.state.service.repository.read().chapters[chapter_id].content
    final_a = section_body(final, str(headings[str(row_a["task_id"])]["number"]), str(headings[str(row_a["task_id"])]["title"]), markers)
    final_b = section_body(final, number_b, title_b, markers)
    assert assistant_text not in final_a, "第一节应回滚到写前正文"
    assert "人工在第二节补充的口径。" in final_b, "第二节人工修改必须保留"
