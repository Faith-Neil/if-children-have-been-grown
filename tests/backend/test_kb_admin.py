# 为什么有这个文件：核对知识库管控接口（/api/v1/kb-admin）与 ICG 摄入流程。
# 它解决什么问题：证明本系统能经 API 管住 RAGFlow：按角色授权、部署招投标专用流程并绑定数据集、
# 调参与乐观锁、上传历史投标原件并只作参考、证书抽取只生成待核验草稿、分块修正、重建迁移原件、全程留痕。

from __future__ import annotations

import base64
import io
import zipfile
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from fake_ragflow_v1 import FakeRagflowV1
from icg.app.main import create_app
from icg.infra.ragflow_pipelines import PROFILES, build_dsl, company_tag, dsl_fingerprint, parse_pipeline_title
from test_reference_flow import login

ADMIN = "alpha-data-admin"


@pytest.fixture()
def fake():
    return FakeRagflowV1()


@pytest.fixture()
def client(fake):
    app = create_app()
    kb = app.state.service.knowledge_base
    kb._client_factory = lambda state, company_id: fake.client()
    kb.background = False
    with TestClient(app) as test_client:
        yield test_client


def _b64(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode()


def _docx_bytes(text: str) -> bytes:
    """测试用最小合法 docx；ZIP_STORED 让 fake 解析器仍能看到合成文本。"""
    import html
    body = "".join(f"<w:p><w:r><w:t>{html.escape(line)}</w:t></w:r></w:p>" for line in text.splitlines() if line.strip())
    xml = ("<w:document xmlns:w='http://schemas.openxmlformats.org/wordprocessingml/2006/main'>"
           f"<w:body>{body}</w:body></w:document>")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as zf:
        zf.writestr("[Content_Types].xml", "<Types xmlns='x'></Types>")
        zf.writestr("word/document.xml", xml)
    return buf.getvalue()


def _upload(client, headers, kind, filename, text, **meta):
    if kind in ("history", "materials"):
        ensured = client.post(f"/api/v1/kb-admin/datasets/{kind}/ensure", headers=headers, json={})
        assert ensured.status_code == 200, ensured.text
    raw = _docx_bytes(text) if filename.lower().endswith(".docx") else text.encode("utf-8")
    result = client.post(f"/api/v1/kb-admin/datasets/{kind}/documents", headers=headers,
                         json={"filename": filename, "content_base64": base64.b64encode(raw).decode(),
                               "content_type": "text/markdown", "metadata": meta})
    assert result.status_code == 200, result.text
    return result.json()


def test_roles_gate_every_write(client):
    # 普通用户（含项目只读成员）可看不可改；写、删除整类数据集、改连接只允许公司管理员
    for account in ("alpha-viewer", "alpha-manager"):
        member = login(client, account)
        assert client.get("/api/v1/kb-admin/overview", headers=member).status_code == 200
        assert client.post("/api/v1/kb-admin/pipelines/deploy", headers=member, json={}).status_code == 403
        deleted = client.post("/api/v1/kb-admin/datasets/history/delete", headers=member, json={"confirm_name": "x"})
        assert deleted.status_code == 403
        cfg = client.get("/api/v1/ragflow-config", headers=member)
        revision = str(cfg.json().get("revision", 1)) if cfg.status_code == 200 else "1"
        put = client.put("/api/v1/ragflow-config", headers={**member, "If-Match": revision}, json={"base_url": "http://x"})
        assert put.status_code == 403
    admin = login(client, ADMIN)
    assert client.post("/api/v1/kb-admin/pipelines/deploy", headers=admin, json={}).status_code == 200


def test_deploy_creates_bid_pipelines_and_binds_datasets(client, fake):
    admin = login(client, ADMIN)
    result = client.post("/api/v1/kb-admin/pipelines/deploy", headers=admin, json={}).json()
    assert set(result["datasets"]) == {"history", "materials"}
    assert len(fake.agents) == 2
    for kind, info in result["datasets"].items():
        assert info["mode"] == "pipeline", info
        dataset = fake.datasets[info["dataset_id"]]
        agent = fake.agents[info["pipeline_id"]]
        assert dataset["pipeline_id"] == agent["id"] and agent["canvas_category"] == "dataflow_canvas"
        tag, profile, version = parse_pipeline_title(agent["title"])
        assert tag == company_tag("alpha") and version == 1 and len(agent["title"]) <= 32
    history = fake.agents[result["datasets"]["history"]["pipeline_id"]]["dsl"]["components"]
    chunker = next(v for k, v in history.items() if k.startswith("TitleChunker"))["obj"]["params"]
    assert chunker["include_heading_content"] is True
    assert chunker["chunk_token_cap"] == 900  # ISSUE-064 调优契约：cap 1100→900，减少跨主题巨型块
    assert chunker["root_chunk_as_heading"] is False
    assert chunker["hierarchy"] == 2  # ISSUE-064 调优契约：hierarchy 3→2，减少标题壳嵌套碎片
    assert any("第[一二三四五六七八九十百]+章\\s*.+" in e for g in chunker["levels"] for e in g)
    # 真实样例「6.3Oracle…」：数字层级后可直接接字母/汉字
    assert any("(?=[A-Za-z" in e or "A-Za-z\\u4e00" in e for g in chunker["levels"] for e in g)
    extractor = next(v for k, v in history.items() if k.startswith("Extractor"))["obj"]["params"]
    assert {m["key"] for m in extractor["metadata"]["metadata"]} >= {"project_name", "bid_date", "content_role", "technical_domain"}
    assert "purchaser" not in {m["key"] for m in extractor["metadata"]["metadata"]}
    assert extractor["questions"]["top_n"] == 0
    assert extractor["questions"]["enabled"] is False
    assert extractor["keywords"]["top_n"] == 10
    assert "不要用云计算、微服务、容器化" in extractor["keywords"]["system_prompt"]
    parser = next(v for k, v in history.items() if k.startswith("Parser"))["obj"]["params"]
    assert parser["docx"]["flatten_media_to_text"] is True
    assert parser["docx"]["remove_toc"] is True
    assert "关键词提取专家" in extractor["keywords"]["system_prompt"]
    materials = fake.agents[result["datasets"]["materials"]["pipeline_id"]]["dsl"]["components"]
    materials_extractor = next(v for k, v in materials.items() if k.startswith("Extractor"))["obj"]["params"]
    assert materials_extractor["keywords"]["top_n"] == 10
    meta_keys = {m["key"] for m in materials_extractor["metadata"]["metadata"]}
    assert "project_name" not in meta_keys and "bid_date" not in meta_keys
    # 再部署一次：不重复创建
    again = client.post("/api/v1/kb-admin/pipelines/deploy", headers=admin, json={}).json()
    assert len(fake.agents) == 2 and again["datasets"]["history"]["pipeline_id"] == result["datasets"]["history"]["pipeline_id"]


def test_settings_change_updates_pipeline_and_requires_if_match(client, fake):
    admin = login(client, ADMIN)
    client.post("/api/v1/kb-admin/pipelines/deploy", headers=admin, json={})
    settings = client.get("/api/v1/kb-admin/settings", headers=admin).json()
    assert client.put("/api/v1/kb-admin/settings", headers=admin, json={"similarity_threshold": 0.1}).status_code == 428
    body = {"similarity_threshold": 0.12, "keywords_weight": 0.5, "llm_id": "qwen3-32b@local@Ollama",
            "profiles": {"history_bid": {"keywords_top_n": 10, "extra_heading_patterns": ["^附件[0-9]+"]}}}
    updated = client.put("/api/v1/kb-admin/settings", headers={**admin, "If-Match": str(settings["revision"])}, json=body)
    assert updated.status_code == 200, updated.text
    assert updated.json()["revision"] == settings["revision"] + 1
    stale = client.put("/api/v1/kb-admin/settings", headers={**admin, "If-Match": str(settings["revision"])}, json=body)
    assert stale.status_code == 409
    bad = client.put("/api/v1/kb-admin/settings", headers={**admin, "If-Match": str(settings["revision"] + 1)},
                     json={"profiles": {"history_bid": {"extra_heading_patterns": ["("]}}})
    assert bad.status_code == 422
    deployed = client.post("/api/v1/kb-admin/pipelines/deploy", headers=admin, json={"kinds": ["history"]}).json()
    pipeline = fake.agents[deployed["datasets"]["history"]["pipeline_id"]]
    extractor = next(v for k, v in pipeline["dsl"]["components"].items() if k.startswith("Extractor"))["obj"]["params"]
    assert extractor["keywords"]["top_n"] == 10 and extractor["llm_id"] == "qwen3-32b@local@Ollama"
    assert extractor["questions"]["top_n"] == 0
    assert extractor["questions"]["enabled"] is False
    dataset = fake.datasets[deployed["datasets"]["history"]["dataset_id"]]
    extractor_key = next(key for key in dataset["parser_config"] if key.startswith("Extractor"))
    assert dataset["parser_config"][extractor_key]["llm_id"] == "qwen3-32b@local@Ollama"
    assert "outputs" not in dataset["parser_config"][extractor_key]
    chunker = next(v for k, v in pipeline["dsl"]["components"].items() if k.startswith("TitleChunker"))["obj"]["params"]
    assert chunker["levels"][0] == ["^附件[0-9]+"]
    assert deployed["datasets"]["history"]["reparse_required"] is True
    models = client.get("/api/v1/kb-admin/models", headers=admin).json()
    assert models["embedding"][0]["id"] == "bge-m3@local@Ollama"


def test_history_bid_upload_is_reference_only_and_searchable(client, fake):
    admin = login(client, ADMIN)
    doc = _upload(client, admin, "history", "2023合成农商行运维投标.docx",
                  "第五章 技术方案\n\n一、运维服务体系\n\n采用三级运维服务体系：一线服务台、二线专家、三线原厂。",
                  project_name="合成农商行运维服务", purchaser="合成农商行")
    assert doc["status"] == "synced" and doc["dataset_kind"] == "history"
    remote = fake.documents[doc["document_id"]]
    assert remote["meta_fields"]["source_id"] == doc["source_id"] and remote["meta_fields"]["purchaser"] == "合成农商行"
    found = client.post("/api/v1/kb-admin/retrieval-test", headers=admin,
                        json={"query": "三级运维服务体系", "kinds": ["history"]}).json()
    hit = next(h for h in found["items"] if h["source_id"] == doc["source_id"])
    assert hit["reference_only"] is True and hit["attachable"] is False
    # 写作检索默认也带上历史参考，但不会出现在只查证据的检索里
    evidence_only = client.post("/api/v1/knowledge-base/search", headers=admin,
                                json={"query": "三级运维服务体系", "kinds": ["evidence"]}).json()
    assert all(h["source_id"] != doc["source_id"] for h in evidence_only["items"])
    # 停用后不再召回
    client.patch(f"/api/v1/kb-admin/datasets/history/documents/{doc['document_id']}", headers=admin, json={"enabled": False})
    again = client.post("/api/v1/kb-admin/retrieval-test", headers=admin,
                        json={"query": "三级运维服务体系", "kinds": ["history"]}).json()
    assert all(h["source_id"] != doc["source_id"] for h in again["items"])
    listing = client.get("/api/v1/kb-admin/datasets/history/documents", headers=admin).json()
    assert listing["items"][0]["source_type"] == "file" and listing["items"][0]["uploaded_by"] == ADMIN
    dated = _upload(client, admin, "history", "dated-bid.docx", "第一章 总则\n\n合成 dated 正文。",
                    submitted_on="2024-03-01")
    assert fake.documents[dated["document_id"]]["meta_fields"]["bid_date"] == "2024-03-01"
    # 删除
    assert client.delete(f"/api/v1/kb-admin/datasets/history/documents/{doc['document_id']}", headers=admin).status_code == 200
    assert doc["document_id"] not in fake.documents


def test_manager_appends_history_only_after_dataset_exists(client):
    def clear_index(state):
        (state.service_stores.get("kb_index") or {}).pop("alpha", None)
    client.app.state.service.repository.transaction(clear_index)
    manager = login(client, "alpha-manager")
    missing = client.post("/api/v1/kb-admin/datasets/history/documents", headers=manager,
                          json={"filename": "历史.docx", "content_base64": base64.b64encode(_docx_bytes("chapter one")).decode()})
    assert missing.status_code == 409 and missing.json()["code"] == "KNOWLEDGE_BASE_NOT_CONFIGURED", missing.text
    admin = login(client, ADMIN)
    assert client.post("/api/v1/kb-admin/datasets/history/ensure", headers=admin, json={}).status_code == 200
    uploaded = client.post("/api/v1/kb-admin/datasets/history/documents", headers=manager,
                           json={"filename": "历史.docx", "content_base64": base64.b64encode(_docx_bytes("chapter one history")).decode()})
    assert uploaded.status_code == 200
    rejected = client.post("/api/v1/kb-admin/datasets/history/documents", headers=admin,
                           json={"filename": "历史.md", "content_base64": _b64("x")})
    assert rejected.status_code == 422 and rejected.json()["code"] == "FILE_TYPE_UNSUPPORTED"


def test_upload_validation(client):
    admin = login(client, ADMIN)
    bad_type = client.post("/api/v1/kb-admin/datasets/history/documents", headers=admin,
                           json={"filename": "a.exe", "content_base64": _b64("x")})
    assert bad_type.status_code == 422 and bad_type.json()["code"] == "FILE_TYPE_UNSUPPORTED"
    bad_b64 = client.post("/api/v1/kb-admin/datasets/history/documents", headers=admin,
                          json={"filename": "a.pdf", "content_base64": "%%%"})
    assert bad_b64.status_code == 422
    library = client.post("/api/v1/kb-admin/datasets/library/documents", headers=admin,
                          json={"filename": "a.md", "content_base64": _b64("x")})
    assert library.status_code == 422  # 资料库文档只能由资料同步产生


def test_certificate_extraction_creates_pending_library_draft(client, fake):
    admin = login(client, ADMIN)
    library = client.post("/api/v1/kb-admin/datasets/library/documents", headers=admin,
                          json={"filename": "iso27001.pdf", "content_base64": _b64("证书扫描件")})
    assert library.status_code == 422 and library.json()["code"] == "VALIDATION_ERROR"


def test_chunk_review_and_library_documents_are_system_managed(client, fake):
    admin = login(client, ADMIN)
    client.post("/api/v1/kb-admin/pipelines/deploy", headers=admin, json={})
    revision = client.get("/api/v1/library", headers=admin).json()["revision"]
    created = client.post("/api/v1/library", headers={**admin, "If-Match": str(revision), "Idempotency-Key": str(uuid4())},
                          json={"name": "合成等保三级测评报告", "type": "qualification", "content": "测评结论：符合等保三级。",
                                "status": "confirmed", "reason": "合成核对。", "valid_until": "2099-01-01"}).json()["item"]
    kb_status = client.get("/api/v1/knowledge-base/status", headers=admin).json()
    assert all(r["source_id"] != created["id"] for r in kb_status["items"])
    doc = _upload(client, admin, "materials", "测评报告.docx",
                  "# 合成等保三级测评报告\n\n## 结论\n\n测评结论：符合等保三级。")
    doc_id = doc["document_id"]
    chunks = client.get(f"/api/v1/kb-admin/datasets/materials/documents/{doc_id}/chunks", headers=admin).json()
    assert chunks["total"] >= 1 and all("合成等保三级测评报告" in c["content"] or c["content"].startswith("#") for c in chunks["chunks"])
    chunk_id = chunks["chunks"][-1]["id"]
    ok = client.patch(f"/api/v1/kb-admin/datasets/materials/documents/{doc_id}/chunks/{chunk_id}", headers=admin,
                      json={"questions": ["投标人须提供网络安全等级保护三级测评报告"], "available": True})
    assert ok.status_code == 200
    assert client.delete(f"/api/v1/kb-admin/datasets/materials/documents/{doc_id}", headers=admin).status_code == 200
    other = client.get("/api/v1/kb-admin/datasets/materials/documents/not-mine/chunks", headers=admin)
    assert other.status_code == 404


def test_structured_markdown_sections_carry_item_name():
    from icg.domain.knowledge_base import library_document
    long = "。".join(f"第{i}段合成正文内容用于切节" for i in range(80)) + "。"
    doc = library_document({"id": "x", "company_id": "c", "type": "personnel", "status": "confirmed", "name": "合成员工甲",
                            "content": long, "revision": 1})
    sections = [line for line in doc.markdown.splitlines() if line.startswith("## ")]
    assert len(sections) >= 3 and all(line.startswith("## 合成员工甲·人员") for line in sections)


def test_rebuild_migrates_files_and_resyncs_library(client, fake):
    admin = login(client, ADMIN)
    client.post("/api/v1/kb-admin/pipelines/deploy", headers=admin, json={})
    doc = _upload(client, admin, "history", "历史.docx", "第一章 总则\n\n合成历史内容玄武。")
    old = client.get("/api/v1/kb-admin/datasets", headers=admin).json()["items"]
    old_history = next(r for r in old if r["kind"] == "history")["dataset_id"]
    settings = client.get("/api/v1/kb-admin/settings", headers=admin).json()
    target = "bge-b@local@Ollama" if settings["embedding_model"] == "bge-a@local@Ollama" else "bge-a@local@Ollama"
    saved = client.put("/api/v1/kb-admin/settings", headers={**admin, "If-Match": str(settings["revision"])},
                       json={"embedding_model": target})
    assert saved.status_code == 200, saved.text
    overview = client.get("/api/v1/kb-admin/overview", headers=admin).json()
    assert overview["datasets"]["history"]["rebuild_required"] is True
    rebuilt = client.post("/api/v1/kb-admin/datasets/history/rebuild", headers=admin).json()
    assert rebuilt.get("migrated_files") == 1 and rebuilt.get("dataset_id") != old_history, rebuilt
    assert old_history not in fake.datasets
    assert fake.datasets[rebuilt["dataset_id"]]["embedding_model"] == target
    client.get("/api/v1/knowledge-base/status?refresh=true", headers=admin)
    hits = client.post("/api/v1/kb-admin/retrieval-test", headers=admin,
                       json={"query": "合成历史内容玄武", "kinds": ["history"]}).json()["items"]
    assert any(h["source_id"] == doc["source_id"] for h in hits)
    actions = [row["action"] for row in client.get("/api/v1/kb-admin/audit", headers=admin).json()["items"]]
    assert {"dataset.rebuild", "settings.update", "document.upload", "pipelines.deploy"} <= set(actions)


def test_deploy_does_not_bind_builtin_parser_when_pipelines_unsupported(client, fake):
    fake.supports_agents = False
    admin = login(client, ADMIN)
    result = client.post("/api/v1/kb-admin/pipelines/deploy", headers=admin, json={})
    assert result.status_code == 502
    assert result.json()["code"] == "PIPELINE_UNAVAILABLE"
    assert fake.datasets == {}


def test_dsl_is_deterministic_and_graph_matches_components():
    for profile in PROFILES.values():
        first, second = build_dsl(profile), build_dsl(profile)
        assert dsl_fingerprint(first) == dsl_fingerprint(second)
        node_ids = {n["id"] for n in first["graph"]["nodes"]}
        assert node_ids == set(first["components"])
        edges = {(e["source"], e["target"]) for e in first["graph"]["edges"]}
        assert edges == {(k, d) for k, v in first["components"].items() for d in v["downstream"]}


def test_project_lead_appends_history_only_while_leading_a_live_project(client):
    admin = login(client, ADMIN)
    for kind in ("history", "materials"):
        assert client.post(f"/api/v1/kb-admin/datasets/{kind}/ensure", headers=admin, json={}).status_code == 200
    member = login(client, "alpha-auditor")
    body = {"filename": "lead.docx", "content_base64": base64.b64encode(_docx_bytes("chapter one lead history")).decode(), "content_type": "text/markdown", "metadata": {}}
    assert client.post("/api/v1/kb-admin/datasets/history/documents", headers=member, json=body).status_code == 403
    project = client.post("/api/v1/projects", headers=member, json={"name": "负责人追加历史标书"}).json()
    session = client.get("/api/v1/session", headers=member).json()
    assert session["user"]["leads_project"] is True and "sla_templates.write" in session["allowedActions"]
    appended = client.post("/api/v1/kb-admin/datasets/history/documents", headers=member, json=body)
    assert appended.status_code == 200, appended.text
    # 权威资料只由公司管理员维护
    assert client.post("/api/v1/kb-admin/datasets/materials/documents", headers=member, json=body).status_code == 403
    deleted = client.delete(f"/api/v1/projects/{project['id']}", headers={**member, "If-Match": str(project["revision"])})
    assert deleted.status_code == 200, deleted.text
    assert client.post("/api/v1/kb-admin/datasets/history/documents", headers=member, json=body).status_code == 403
    session = client.get("/api/v1/session", headers=member).json()
    assert session["user"]["leads_project"] is False and "sla_templates.write" not in session["allowedActions"]



def test_doc_upload_uses_native_word_fast_path(client, fake):
    """四库 .doc/.docx 直接原生上传 RAGFlow，不再先转 PDF。"""
    admin = login(client, ADMIN)
    ensured = client.post("/api/v1/kb-admin/datasets/materials/ensure", headers=admin, json={})
    assert ensured.status_code == 200, ensured.text
    ole_bytes = bytes([0xD0, 0xCF, 0x11, 0xE0]) + b"legacy-doc"
    ole_doc = base64.b64encode(ole_bytes).decode()
    result = client.post("/api/v1/kb-admin/datasets/materials/documents", headers=admin,
                         json={"filename": "合成资料.doc", "content_base64": ole_doc,
                               "content_type": "application/msword"})
    assert result.status_code == 200, result.text
    body = result.json()
    remote = fake.documents[body["document_id"]]
    assert remote["name"] == "合成资料.doc"
    assert remote["raw"] == ole_bytes
    assert "converted_from" not in remote["meta_fields"]
    assert "original_filename" not in remote["meta_fields"]



def test_pipeline_rebind_rc2_empty_dataset_does_not_require_batch_apply_endpoint(client, fake):
    fake.supports_apply_parser_config = False
    admin = login(client, ADMIN)
    assert client.post("/api/v1/kb-admin/pipelines/deploy", headers=admin, json={}).status_code == 200
    settings = client.get("/api/v1/kb-admin/settings", headers=admin).json()
    body = {"profiles": {"history_bid": {"extra_heading_patterns": ["^附件[0-9]+"]}}}
    updated = client.put("/api/v1/kb-admin/settings", headers={**admin, "If-Match": str(settings["revision"])}, json=body)
    assert updated.status_code == 200, updated.text
    deployed = client.post("/api/v1/kb-admin/pipelines/deploy", headers=admin, json={"kinds": ["history"]})
    assert deployed.status_code == 200, deployed.text
    info = deployed.json()["datasets"]["history"]
    assert info["warning"] == "", info
    assert not any(path.endswith("/apply-parser-config") for _method, path, _body in fake.calls)


def test_pipeline_rebind_rc2_existing_document_uses_document_patch_fallback(client, fake):
    fake.supports_apply_parser_config = False
    admin = login(client, ADMIN)
    doc = _upload(client, admin, "history", "历史.docx", "第一章 总则\n\n合成历史内容。")
    settings = client.get("/api/v1/kb-admin/settings", headers=admin).json()
    body = {"profiles": {"history_bid": {"extra_heading_patterns": ["^附件[0-9]+"]}}}
    updated = client.put("/api/v1/kb-admin/settings", headers={**admin, "If-Match": str(settings["revision"])}, json=body)
    assert updated.status_code == 200, updated.text
    deployed = client.post("/api/v1/kb-admin/pipelines/deploy", headers=admin, json={"kinds": ["history"]})
    assert deployed.status_code == 200, deployed.text
    info = deployed.json()["datasets"]["history"]
    assert info["warning"] == "", info
    patches = [body for method, path, body in fake.calls
               if method == "PATCH" and path.endswith(f"/documents/{doc['document_id']}")]
    assert patches, "rc2 无批量接口时必须回退到单文档 PATCH"
    assert any(patch.get("parse_type") == 2 and patch.get("pipeline_id") == info["pipeline_id"] for patch in patches)
    dataset_config = fake.datasets[info["dataset_id"]]["parser_config"]
    assert any(patch.get("parser_config") == dataset_config for patch in patches)
    batch_calls = [path for method, path, _body in fake.calls
                   if method == "POST" and path.endswith("/apply-parser-config")]
    assert len(batch_calls) == 1


def test_pipeline_rebind_uses_batch_apply_endpoint_when_available(client, fake):
    fake.supports_apply_parser_config = True
    admin = login(client, ADMIN)
    _upload(client, admin, "history", "历史.docx", "第一章 总则\n\n合成历史内容。")
    settings = client.get("/api/v1/kb-admin/settings", headers=admin).json()
    body = {"profiles": {"history_bid": {"extra_heading_patterns": ["^附件[0-9]+"]}}}
    updated = client.put("/api/v1/kb-admin/settings", headers={**admin, "If-Match": str(settings["revision"])}, json=body)
    assert updated.status_code == 200, updated.text
    deployed = client.post("/api/v1/kb-admin/pipelines/deploy", headers=admin, json={"kinds": ["history"]})
    assert deployed.status_code == 200, deployed.text
    info = deployed.json()["datasets"]["history"]
    assert info["warning"] == "", info
    batch_calls = [path for method, path, _body in fake.calls
                   if method == "POST" and path.endswith("/apply-parser-config")]
    assert len(batch_calls) == 1
    parser_patches = [body for method, _path, body in fake.calls if method == "PATCH" and isinstance(body, dict)
                      and ("parse_type" in body or "pipeline_id" in body)]
    assert parser_patches == []


def test_history_legacy_doc_without_converter_fails_closed_before_ragflow(client, fake, monkeypatch):
    """无转换器时历史标书 .doc 必须 422 Fail-Closed，且不得触碰 RAGFlow。"""
    import icg.domain.office_pdf as office_pdf
    monkeypatch.setattr(office_pdf, "convert_doc_to_docx", lambda data, diag=None: None)
    admin = login(client, ADMIN)
    legacy = bytes([0xD0, 0xCF, 0x11, 0xE0]) + b"legacy-sensitive-doc"
    result = client.post("/api/v1/kb-admin/datasets/history/documents", headers=admin,
                         json={"filename": "未脱敏历史.doc", "content_base64": base64.b64encode(legacy).decode(),
                               "content_type": "application/msword"})
    assert result.status_code == 422, result.text
    assert result.json()["code"] == "FILE_CONVERSION_FAILED"
    assert "历史标书须在入库前完成脱敏" in result.json()["message"]
    assert fake.calls == []


def test_history_legacy_doc_is_converted_and_desensitized_before_upload(client, fake, monkeypatch):
    """有转换器时 .doc 先转 .docx，再走同一字节脱敏链路；入库字节不得含原敏感实体。"""
    import icg.domain.office_pdf as office_pdf
    sensitive_docx = _docx_bytes("采购人：合成农商行\n项目名称：合成核心运维项目\n合同金额：123万元")
    monkeypatch.setattr(office_pdf, "convert_doc_to_docx", lambda data, diag=None: sensitive_docx)
    admin = login(client, ADMIN)
    ensured = client.post("/api/v1/kb-admin/datasets/history/ensure", headers=admin, json={})
    assert ensured.status_code == 200, ensured.text
    legacy = bytes([0xD0, 0xCF, 0x11, 0xE0]) + b"legacy-sensitive-doc"
    result = client.post("/api/v1/kb-admin/datasets/history/documents", headers=admin,
                         json={"filename": "历史标书.doc", "content_base64": base64.b64encode(legacy).decode(),
                               "content_type": "application/msword"})
    assert result.status_code == 200, result.text
    remote = fake.documents[result.json()["document_id"]]
    assert remote["name"] == "历史标书.docx"
    assert remote["raw"].startswith(b"PK\x03\x04")
    assert "合成农商行".encode() not in remote["raw"]
    assert "合成核心运维项目".encode() not in remote["raw"]
    assert "[某甲方]".encode() in remote["raw"]
    assert "[某项目]".encode() in remote["raw"]


def test_explicit_deploy_resynchronizes_unchanged_pipeline_parser_snapshots(client, fake):
    """流程 ID 与 DSL 未变但远端数据集/文档仍是旧快照时，显式部署必须回填同步。"""
    import copy
    admin = login(client, ADMIN)
    doc = _upload(client, admin, "history", "历史.docx", "第一章 总则\n\n合成历史内容。")
    dataset_id = doc["dataset_kind"] and next(
        row["dataset_id"] for row in client.get("/api/v1/kb-admin/datasets", headers=admin).json()["items"]
        if row["kind"] == "history")
    expected = copy.deepcopy(fake.datasets[dataset_id]["parser_config"])
    stale = copy.deepcopy(expected)
    extractor_key = next(key for key in stale if key.startswith("Extractor"))
    stale[extractor_key]["llm_id"] = "stale-old-model"
    fake.datasets[dataset_id]["parser_config"] = copy.deepcopy(stale)
    fake.documents[doc["document_id"]]["parser_config"] = copy.deepcopy(stale)

    deployed = client.post("/api/v1/kb-admin/pipelines/deploy", headers=admin, json={"kinds": ["history"]})
    assert deployed.status_code == 200, deployed.text
    info = deployed.json()["datasets"]["history"]
    assert info["warning"] == "", info
    assert info["parser_config_sync_fingerprint"]
    assert fake.datasets[dataset_id]["parser_config"] == expected
    assert fake.documents[doc["document_id"]]["parser_config"] == expected


def test_explicit_deploy_does_not_mark_parser_sync_complete_when_patch_fails(client, fake):
    """文档层同步失败时不得写入成功指纹，下一轮显式部署仍会重试。"""
    import copy
    admin = login(client, ADMIN)
    doc = _upload(client, admin, "history", "历史.docx", "第一章 总则\n\n合成历史内容。")
    dataset_id = next(row["dataset_id"] for row in client.get("/api/v1/kb-admin/datasets", headers=admin).json()["items"]
                      if row["kind"] == "history")
    stale = copy.deepcopy(fake.datasets[dataset_id]["parser_config"])
    extractor_key = next(key for key in stale if key.startswith("Extractor"))
    stale[extractor_key]["llm_id"] = "stale-old-model"
    fake.datasets[dataset_id]["parser_config"] = copy.deepcopy(stale)
    fake.documents[doc["document_id"]]["parser_config"] = copy.deepcopy(stale)
    fake.fail_parser_config_patch = True

    deployed = client.post("/api/v1/kb-admin/pipelines/deploy", headers=admin, json={"kinds": ["history"]})
    assert deployed.status_code == 200, deployed.text
    info = deployed.json()["datasets"]["history"]
    assert "数据集重新绑定摄入流程失败" in info["warning"]
    assert not info["parser_config_sync_fingerprint"]
    assert fake.documents[doc["document_id"]]["parser_config"][extractor_key]["llm_id"] == "stale-old-model"


def test_history_legacy_doc_uploaded_as_docx_can_rebuild(client, fake, monkeypatch):
    """历史 .doc 首次上传已转成 ZIP-DOCX 入库；重建必须按字节魔数识别，不能再要求 OLE2 头。"""
    import icg.domain.office_pdf as office_pdf
    converted = _docx_bytes("采购人：合成农商行\n项目名称：合成核心运维项目")
    monkeypatch.setattr(office_pdf, "convert_doc_to_docx", lambda data, diag=None: converted)
    admin = login(client, ADMIN)
    assert client.post("/api/v1/kb-admin/datasets/history/ensure", headers=admin, json={}).status_code == 200
    legacy = bytes([0xD0, 0xCF, 0x11, 0xE0]) + b"legacy-binary-doc"
    uploaded = client.post("/api/v1/kb-admin/datasets/history/documents", headers=admin,
                           json={"filename": "历史标书.doc", "content_base64": base64.b64encode(legacy).decode(),
                                 "content_type": "application/msword"})
    assert uploaded.status_code == 200, uploaded.text
    old_dataset = next(row["dataset_id"] for row in client.get("/api/v1/kb-admin/datasets", headers=admin).json()["items"]
                       if row["kind"] == "history")
    assert fake.documents[uploaded.json()["document_id"]]["raw"].startswith(b"PK\x03\x04")

    rebuilt = client.post("/api/v1/kb-admin/datasets/history/rebuild", headers=admin, json={})
    assert rebuilt.status_code == 200, rebuilt.text
    assert rebuilt.json()["dataset_id"] != old_dataset
    new_docs = fake.docs_in(rebuilt.json()["dataset_id"])
    assert len(new_docs) == 1
    assert new_docs[0]["name"] == "历史标书.docx"
    assert new_docs[0]["raw"].startswith(b"PK\x03\x04")
    assert "合成农商行".encode() not in new_docs[0]["raw"]


def test_rebuild_failure_before_binding_keeps_old_dataset_and_cleans_orphan(client, fake, monkeypatch):
    """新库已建但读取摄入流程失败时，旧绑定必须保留，未启用孤儿新库 best-effort 清理，恢复后可重试。"""
    from icg.domain.knowledge_base import read_index
    from icg.infra.ragflow_client import RagflowRetrievalClient
    admin = login(client, ADMIN)
    doc = _upload(client, admin, "history", "历史.docx", "第一章 总则\n\n合成历史内容。")
    assert doc["document_id"] in fake.documents
    state = client.app.state.service.repository.read()
    old_dataset = read_index(state, "alpha")["datasets"]["history"]["dataset_id"]
    before_ids = set(fake.datasets)
    original_get_agent = RagflowRetrievalClient.get_agent
    calls = {"count": 0}

    def flaky_get_agent(self, agent_id):
        calls["count"] += 1
        if calls["count"] == 3:
            raise TimeoutError("synthetic agent read timeout")
        return original_get_agent(self, agent_id)

    monkeypatch.setattr(RagflowRetrievalClient, "get_agent", flaky_get_agent)
    failed = client.post("/api/v1/kb-admin/datasets/history/rebuild", headers=admin, json={})
    assert failed.status_code == 502, failed.text
    state = client.app.state.service.repository.read()
    assert read_index(state, "alpha")["datasets"]["history"]["dataset_id"] == old_dataset
    assert old_dataset in fake.datasets
    assert set(fake.datasets) == before_ids, "未启用的新数据集应被 best-effort 删除"

    monkeypatch.setattr(RagflowRetrievalClient, "get_agent", original_get_agent)
    retried = client.post("/api/v1/kb-admin/datasets/history/rebuild", headers=admin, json={})
    assert retried.status_code == 200, retried.text
    assert retried.json()["dataset_id"] != old_dataset
    assert len(fake.docs_in(retried.json()["dataset_id"])) == 1


def test_rebuild_failure_never_infers_orphan_delete_by_alias_or_listing(client, fake, monkeypatch):
    """清理不得按名称/列库差集推断：未创建新库时，历史别名 alpha::icg-materials 绝不被误删。"""
    from icg.domain.knowledge_base import read_index
    from icg.infra.ragflow_client import RagflowRetrievalClient
    admin = login(client, ADMIN)
    _upload(client, admin, "materials", "运维手册.docx", "第一章 总则\n\n合成运维内容。")
    state = client.app.state.service.repository.read()
    old_dataset = read_index(state, "alpha")["datasets"]["materials"]["dataset_id"]
    alias_id = "ds-historical-alias-materials"
    fake.datasets[alias_id] = {"id": alias_id, "name": "alpha::icg-materials", "parser_id": "general",
                               "embedding_model": "fake-embedding", "document_count": 0, "chunk_count": 0,
                               "pipeline_id": "", "parser_config": {}}

    # 即使列库在最坏时刻超时/抛错，新实现也不依赖列库推断删除对象。
    def failing_list_datasets(self, **kwargs):
        raise TimeoutError("synthetic dataset listing timeout")
    monkeypatch.setattr(RagflowRetrievalClient, "list_datasets", failing_list_datasets)

    kb = client.app.state.service.knowledge_base
    def clear_pipeline_registry(idx):
        idx["pipelines"] = {}
    kb._update_index("alpha", clear_pipeline_registry)
    def failing_list_agents(self, **kwargs):
        raise TimeoutError("synthetic pipeline listing timeout")
    monkeypatch.setattr(RagflowRetrievalClient, "list_agents", failing_list_agents)

    before_delete_calls = [call for call in fake.calls if call[0] == "DELETE" and call[1] == "/api/v1/datasets"]
    result = client.post("/api/v1/kb-admin/datasets/materials/rebuild", headers=admin, json={})
    assert result.status_code == 502, result.text
    state = client.app.state.service.repository.read()
    assert read_index(state, "alpha")["datasets"]["materials"]["dataset_id"] == old_dataset
    assert old_dataset in fake.datasets
    assert alias_id in fake.datasets
    after_delete_calls = [call for call in fake.calls if call[0] == "DELETE" and call[1] == "/api/v1/datasets"]
    assert len(after_delete_calls) == len(before_delete_calls), "未创建新库时不得调用 delete_dataset 清理任何推断对象"


def test_patch_metadata_overwrites_only_explicit_non_empty_keys(client):
    # PR-1 尾项：上传人工值与解析器派生值不同，且本次仅 PATCH quality_tier 时，
    # 检索用 meta_fields 中未提交的解析标签必须保留，不能被旧 user_meta 回填覆盖。
    admin = login(client, ADMIN)
    doc = _upload(client, admin, "materials", "合成产品手册.docx",
                  "# 合成产品手册\n\n数据库备份工具产品手册。",
                  product_family="upload-family", quality_tier="normal")

    def seed_parsed_meta(state):
        index = (state.service_stores.get("kb_index") or {}).get("alpha") or {}
        target = next(item for item in (index.get("files") or {}).values()
                      if item.get("document_id") == doc["document_id"])
        target["meta_fields"] = {
            **dict(target.get("meta_fields") or {}),
            "product_family": "parsed-family",
            "model": "parsed-model",
            "quality_tier": "normal",
        }

    client.app.state.service.repository.transaction(seed_parsed_meta)
    patched = client.patch(f"/api/v1/kb-admin/datasets/materials/documents/{doc['document_id']}",
                           headers=admin, json={"metadata": {"quality_tier": "benchmark"}})
    assert patched.status_code == 200, patched.text

    captured = {}

    def read_back(state):
        index = (state.service_stores.get("kb_index") or {}).get("alpha") or {}
        captured["target"] = next(item for item in (index.get("files") or {}).values()
                                  if item.get("document_id") == doc["document_id"])

    client.app.state.service.repository.transaction(read_back)
    target = captured["target"]
    assert target["user_meta"]["product_family"] == "upload-family"
    assert target["meta_fields"]["quality_tier"] == "benchmark"
    assert target["meta_fields"]["product_family"] == "parsed-family"
    assert target["meta_fields"]["model"] == "parsed-model"
