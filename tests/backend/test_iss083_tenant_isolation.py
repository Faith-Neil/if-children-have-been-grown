# 为什么有这个文件：核对 ISSUE-083 §3.1/S11 租户隔离、本标临时库边界与空库显式状态。
# 它解决什么问题：跨租户检索必须 0 条；tender 不进 history 预算；空库显式 dataset_empty 不静默降级；
# 回填脚本 --dry-run 只读、--apply 仅经公开 API。
from __future__ import annotations

import csv
import io
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import kb_tag_backfill_dryrun as backfill  # noqa: E402

from icg.domain.knowledge_base import dataset_full_name  # noqa: E402
from icg.domain.technical_rag import dataset_presence, rag_summary, retrieve_dual  # noqa: E402


class _Hit:
    def __init__(self, kind, name, score=0.8):
        self.source_id = name
        self.name = name
        self.content = "运维巡检正文内容。" * 20
        self.score = score
        self.dataset_kind = kind
        self.reference_only = kind == "history"
        self.document_id = f"doc-{name}"
        self.chunk_ids = [f"c-{name}"]
        self.cite_tag = "[片]"
        self.meta_fields = {}


class _Kb:
    def __init__(self, tenant: str, results=None):
        self.tenant = tenant
        self.results = results or {}

    def search(self, company_id, query, *, limit=4, kinds=None, **kwargs):
        if company_id != self.tenant:
            return [], "tenant mismatch"
        kind = next(iter(kinds or {"history"}))
        return list(self.results.get(kind, [])), ""


def test_cross_tenant_returns_zero():
    kb = _Kb("alpha", {"history": [_Hit("history", "h1")]})
    chunks, audit = retrieve_dual(kb, "other-company", "巡检")
    assert chunks == []
    assert audit["history_hits"] == 0


def test_tenant_dataset_names_isolated():
    assert dataset_full_name("alpha", "history") == "alpha::icg-history"
    assert dataset_full_name("beta", "products") == "beta::icg-products"
    assert dataset_full_name("alpha", "history") != dataset_full_name("beta", "history")


def test_dataset_presence_explicit_empty_status():
    state = SimpleNamespace(service_stores={"kb_index": {"alpha": {
        "datasets": {"history": {"dataset_id": "h1"}, "products": {"dataset_id": "p1"}},
        "files": {"f1": {"dataset_kind": "history", "status": "synced"}}}}})
    status = dataset_presence(state, "alpha")
    assert status["datasets_status"]["history"] == "ok"
    assert status["datasets_status"]["products"] == "empty"
    assert status["datasets_status"]["manuals"] == "missing"
    assert status["subkinds"]["products"]["doc_count"] == 0


def test_rag_summary_explicit_empty_dataset():
    audit = {
        "query": "巡检", "history_searched": True, "material_searched": True,
        "history_hits": 2, "material_hits": 0,
        "degraded_reason": "dataset_empty:products",
        "routes": [
            {"route": "history", "status": "ok"},
            {"route": "products", "status": "empty"},
        ],
    }
    summary = rag_summary(audit)
    assert summary["degraded_reason"] == "dataset_empty:products"
    assert summary["datasets_status"]["products"] == "empty"
    assert summary["status"] == "hit"


def test_tender_not_in_history_budget():
    # tender 是本标临时库：消费层分组不含 history 预算。
    tender_chunk = {"chunk_id": "t1", "dataset_kind": "tender", "cite_tag": "[标:P1]",
                    "name": "招标文件", "content": "本标服务期三年。" * 20, "score": 0.9}
    from icg.domain.technical_rag_consume import select_for_prompt
    selected, _ = select_for_prompt([tender_chunk], section_key="s1", entry={}, usage=None, workflow=None)
    assert selected["tender"] and not selected["history"] and not selected["materials"]


def test_backfill_dry_run_suggests_tags(tmp_path):
    docs = {"products": [{"document_id": "d1", "name": "某型号数据库产品规格书.pdf",
                          "meta_fields": {"brand": "VendorX", "model": "Oracle 19c"}}]}
    src = tmp_path / "docs.json"
    src.write_text(__import__("json").dumps(docs, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "suggested.csv"
    rc = backfill.main(["--dry-run", "--input-json", str(src), "--out", str(out), "--kinds", "products"])
    assert rc == 0
    rows = list(csv.DictReader(io.StringIO(out.read_text(encoding="utf-8-sig"))))
    assert rows and rows[0]["document_id"] == "d1"
    assert rows[0]["product_family"] == "database"
    assert rows[0]["document_type"] == "product_manual"


def test_backfill_apply_via_public_api(monkeypatch):
    calls = []

    def fake_request(api_base, token, method, path, body=None):
        calls.append((method, path, body))
        return {}

    monkeypatch.setattr(backfill, "_request", fake_request)
    text = "kind,document_id,name,document_type,project_type,industry,product_family,quality_tier\n" \
           "manuals,d9,手册A,product_manual,,,database,benchmark\n"
    rows = backfill.read_apply_csv(text)
    assert rows == [{"kind": "manuals", "document_id": "d9",
                     "metadata": {"document_type": "product_manual", "product_family": "database",
                                  "quality_tier": "benchmark"}}]
    results = backfill.apply_rows("http://kb.local", "tok", rows)
    assert results[0]["status"] == "ok"
    assert calls[0][0] == "PATCH"
    assert calls[0][1] == "/api/v1/kb-admin/datasets/manuals/documents/d9"
    assert calls[0][2] == {"metadata": rows[0]["metadata"]}


def test_backfill_apply_requires_confirm(monkeypatch, tmp_path):
    monkeypatch.delenv("ICG_BACKFILL_CONFIRM", raising=False)
    csv_file = tmp_path / "approved.csv"
    csv_file.write_text("kind,document_id,document_type\nmanuals,d1,product_manual\n", encoding="utf-8")
    rc = backfill.main(["--apply", "--csv", str(csv_file)])
    assert rc == 2


def test_dry_run_csv_escapes_formula_injection():
    """封板#1（CWE-1236）：公式起始符开头的单元格前置单引号。"""
    docs = {"products": [
        {"document_id": "d2", "name": "=CMD|' /C calc'!A0", "meta_fields": {"model": "Oracle 19c"}},
        {"document_id": "d3", "name": "+1+1", "meta_fields": {"model": "Oracle 19c"}},
    ]}
    buf = io.StringIO()
    backfill.write_dry_run_csv(docs, buf)
    buf.seek(0)
    rows = list(csv.reader(buf))
    names = [row[2] for row in rows[1:]]
    assert all(name.startswith("'") for name in names), names
    # --apply 只消费 document_id 与 5 个受控标签字段，不反向写回 name
    apply_rows = backfill.read_apply_csv(buf.getvalue())
    assert apply_rows and "name" not in apply_rows[0]["metadata"]


def test_patch_document_merges_partial_metadata():
    """封板#2：只提交 product_family 的 PATCH 不得清空既有 model/version 标签。"""
    import base64

    from fastapi.testclient import TestClient

    from fake_ragflow_v1 import FakeRagflowV1
    from icg.app.main import create_app
    from test_reference_flow import login

    fake = FakeRagflowV1()
    app = create_app()
    kb = app.state.service.knowledge_base
    kb._client_factory = lambda state, company_id: fake.client()
    kb.background = False

    with TestClient(app) as client:
        admin = login(client, "alpha-company-admin")
        client.post("/api/v1/kb-admin/pipelines/deploy", headers=admin, json={"kinds": ["manuals"]})
        client.post(
            "/api/v1/kb-admin/datasets/manuals/documents",
            headers=admin,
            json={"filename": "X800运维手册.md",
                  "content_base64": base64.b64encode("# 手册\n\n巡检流程正文。".encode()).decode(),
                  "metadata": {"model": "Model-X800", "version": "V3"}},
        )
        docs = client.get("/api/v1/kb-admin/datasets/manuals/documents", headers=admin).json()
        doc_id = docs["items"][0]["document_id"]
        resp = client.patch(
            f"/api/v1/kb-admin/datasets/manuals/documents/{doc_id}",
            headers=admin,
            json={"metadata": {"product_family": "database"}},
        )
        assert resp.status_code == 200
        docs2 = client.get("/api/v1/kb-admin/datasets/manuals/documents", headers=admin).json()
        meta = docs2["items"][0]["meta_fields"] or {}
        assert meta["product_family"] == "database"
        assert meta["model"] == "Model-X800"
        assert meta["version"] == "V3"


def test_patch_document_syncs_local_meta_fields():
    """封板#1：PATCH 后本地索引 meta_fields 与 user_meta 同步——检索合并时
    旧 meta_fields 不得把新标签顶回去；清空标签两侧同步删除。"""
    import base64

    from fastapi.testclient import TestClient

    from fake_ragflow_v1 import FakeRagflowV1
    from icg.app.main import create_app
    from test_reference_flow import login

    fake = FakeRagflowV1()
    app = create_app()
    kb = app.state.service.knowledge_base
    kb._client_factory = lambda state, company_id: fake.client()
    kb.background = False

    with TestClient(app) as client:
        admin = login(client, "alpha-company-admin")
        client.post("/api/v1/kb-admin/pipelines/deploy", headers=admin, json={"kinds": ["manuals"]})
        client.post(
            "/api/v1/kb-admin/datasets/manuals/documents",
            headers=admin,
            json={"filename": "X800运维手册.md",
                  "content_base64": base64.b64encode(("# 手册" + chr(10) * 2 + "巡检流程正文。").encode()).decode(),
                  "metadata": {"model": "Model-X800", "product_family": "middleware"}},
        )
        docs = client.get("/api/v1/kb-admin/datasets/manuals/documents", headers=admin).json()
        doc_id = docs["items"][0]["document_id"]

        resp = client.patch(
            f"/api/v1/kb-admin/datasets/manuals/documents/{doc_id}",
            headers=admin,
            json={"metadata": {"product_family": "database"}},
        )
        assert resp.status_code == 200

        # 检索合并顺序为 user_meta → meta_fields（meta_fields 覆盖）：两侧都必须已是新值。
        from icg.domain.knowledge_base import read_index
        index = read_index(kb.repository.read(), "alpha")
        entry = next(e for e in index["files"].values() if e.get("document_id") == doc_id)
        merged = {**dict(entry.get("user_meta") or {}), **dict(entry.get("meta_fields") or {})}
        assert merged["product_family"] == "database"
        assert merged["model"] == "Model-X800"
        assert entry["meta_fields"]["product_family"] == "database", entry["meta_fields"]

        # 列表展示同步生效
        docs2 = client.get("/api/v1/kb-admin/datasets/manuals/documents", headers=admin).json()
        assert (docs2["items"][0]["meta_fields"] or {})["product_family"] == "database"

        # 清空标签：meta_fields 与 user_meta 同步删除
        resp2 = client.patch(
            f"/api/v1/kb-admin/datasets/manuals/documents/{doc_id}",
            headers=admin,
            json={"metadata": {"product_family": ""}},
        )
        assert resp2.status_code == 200
        index2 = read_index(kb.repository.read(), "alpha")
        entry2 = next(e for e in index2["files"].values() if e.get("document_id") == doc_id)
        assert "product_family" not in dict(entry2.get("user_meta") or {})
        assert "product_family" not in dict(entry2.get("meta_fields") or {})
        assert entry2["meta_fields"].get("model") == "Model-X800"
