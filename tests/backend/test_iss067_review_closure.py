# 为什么有这个文件：登记 ISSUE-067 PR #63 Devin Review 收尾修复的复现与回归。
# 它解决什么问题：通知轮询不续期会话（CWE-613）、续期定向单行写入、DOCX 解压上限与 XML 合法性（CWE-409/XXE）、
# 重建降级纠正文件名与 MIME、检索均衡轮转先于截断的回归防线。

from __future__ import annotations

import base64
import io
import zipfile

from fastapi.testclient import TestClient

from fake_ragflow_v1 import FakeRagflowV1
from icg.app.main import create_app as create_icg_app
from test_reference_flow import login

WNS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

ADMIN = "alpha-data-admin"


def _valid_docx(text: str = "巡检服务方案正文") -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<?xml version='1.0'?><Types xmlns='x'></Types>")
        archive.writestr("word/document.xml", f"<?xml version='1.0'?><w:document xmlns:w='{WNS}'><w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>")
    return buffer.getvalue()


def _corrupt_docx() -> bytes:
    return b"PK\x03\x04" + b"\xff" * 64 + b"not-a-valid-zip-central-directory"


def _zip_bomb_docx() -> bytes:
    """高膨胀率假 docx：document.xml 解压后超过成员上限（重复内容高压缩比）。"""
    buffer = io.BytesIO()
    huge = ("<w:p><w:r><w:t>" + "炸" * 500 + "</w:t></w:r></w:p>") * 20000
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<?xml version='1.0'?><Types xmlns='x'></Types>")
        archive.writestr("word/document.xml",
                         "<?xml version='1.0'?><w:document xmlns:w='w'><w:body>" + huge + "</w:body></w:document>")
    return buffer.getvalue()


def _valid_zip_broken_xml_docx() -> bytes:
    """ZIP 结构完整但 word/document.xml 缺闭合标签的假 docx。"""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<?xml version='1.0'?><Types xmlns='x'></Types>")
        archive.writestr("word/document.xml",
                         "<?xml version='1.0'?><w:document xmlns:w='w'><w:body><w:p><w:r><w:t>缺闭合标签")
    return buffer.getvalue()


def _kb_client():
    fake = FakeRagflowV1()
    app = create_icg_app()
    kb = app.state.service.knowledge_base
    kb._client_factory = lambda state, company_id: fake.client()
    kb.background = False
    return app, fake


def _upload(client, admin, filename, data, content_type=""):
    return client.post("/api/v1/kb-admin/datasets/materials/documents", headers=admin,
                       json={"filename": filename, "content_base64": base64.b64encode(data).decode(),
                             "content_type": content_type})


# ---------- 通知轮询不续期（CWE-613） ----------

def test_notification_polling_does_not_renew_session():
    """通知铃铛 GET 轮询绝不滑动会话时间戳；普通业务操作照常续期。"""
    from icg_demo.main import create_app as create_demo_app
    from icg.domain.platform_security import session_times
    app = create_demo_app()
    service = app.state.service
    with TestClient(app) as client:
        admin = login(client, ADMIN)
        token = admin["Authorization"].split()[-1]
        before = session_times(service.repository.read()).get(token)
        assert isinstance(before, float)

        def rewind(s):
            s.service_stores.setdefault("session_times", {}).setdefault("tokens", {})[token] = before - 180
        service.repository.transaction(rewind)

        poll1 = client.get("/api/v1/notifications/unread-count", headers=admin)
        assert poll1.status_code == 200, poll1.text
        poll2 = client.get("/api/v1/notifications", headers=admin)
        assert poll2.status_code == 200, poll2.text
        after_poll = session_times(service.repository.read()).get(token)
        assert after_poll == before - 180

        mine = client.get("/api/v1/session", headers=admin)
        assert mine.status_code == 200, mine.text
        after_real = session_times(service.repository.read()).get(token)
        assert after_real > before - 180 + 100


def test_idle_session_expires_despite_continuous_notification_polling():
    """无人值守场景：只有通知轮询的会话到达空闲超时后必须过期失效（401）。"""
    import time
    from icg_demo.main import create_app as create_demo_app
    app = create_demo_app()
    service = app.state.service
    with TestClient(app) as client:
        admin = login(client, ADMIN)
        token = admin["Authorization"].split()[-1]

        def rewind(s):
            s.service_stores.setdefault("session_times", {}).setdefault("tokens", {})[token] = time.time() - 121 * 60
        service.repository.transaction(rewind)

        expired = client.get("/api/v1/notifications/unread-count", headers=admin)
        assert expired.status_code == 401, expired.text


def test_touch_session_targeted_write_skips_full_transaction():
    """续期走仓储 touch_session 定向写入：authenticate 全程不触发全库加载 diff 事务。"""
    from icg_demo.main import create_app as create_demo_app
    from icg.domain.platform_security import session_times
    app = create_demo_app()
    service = app.state.service
    with TestClient(app) as client:
        admin = login(client, ADMIN)
        token = admin["Authorization"].split()[-1]
        before = session_times(service.repository.read()).get(token)

        def rewind(s):
            s.service_stores.setdefault("session_times", {}).setdefault("tokens", {})[token] = before - 180
        service.repository.transaction(rewind)

        calls = []
        original = service.repository.transaction
        def spy(operation):
            calls.append(getattr(operation, "__name__", "op"))
            return original(operation)
        service.repository.transaction = spy
        try:
            assert hasattr(service.repository, "touch_session")
            session = client.get("/api/v1/session", headers=admin)
            assert session.status_code == 200, session.text
        finally:
            service.repository.transaction = original
        after = session_times(service.repository.read()).get(token)
        assert after > before - 180 + 100
        assert "slide_session" not in calls


# ---------- DOCX 解压上限与 XML 合法性 ----------

def test_zip_bomb_rejected_by_validation():
    from icg.domain.office_pdf import valid_docx_package
    bomb = _zip_bomb_docx()
    assert len(bomb) < 2 * 1024 * 1024  # 高压缩比：压缩包本身很小
    assert valid_docx_package(bomb) is False


def test_valid_zip_broken_xml_rejected_422_and_ragflow_not_called():
    """ZIP 完整但正文 XML 损坏：真实上传入口 422 INVALID_DOCX，且绝不调用 RAGFlow。"""
    app, fake = _kb_client()
    import icg.domain.office_pdf as office_pdf
    original = office_pdf.prepare_for_deepdoc
    office_pdf.prepare_for_deepdoc = lambda filename, data, diag=None: "转换不可用"
    try:
        with TestClient(app) as client:
            admin = login(client, ADMIN)
            assert client.post("/api/v1/kb-admin/datasets/materials/ensure", headers=admin, json={}).status_code == 200
            broken = _valid_zip_broken_xml_docx()
            with zipfile.ZipFile(io.BytesIO(broken)) as archive:
                assert "word/document.xml" in archive.namelist()  # ZIP 本身结构完整
            result = _upload(client, admin, "正文损坏.docx", broken)
            assert result.status_code == 422, result.text
            assert result.json()["code"] == "INVALID_DOCX"
            assert fake.documents == {}  # RAGFlow 未被调用
    finally:
        office_pdf.prepare_for_deepdoc = original


def test_xxe_entity_docx_rejected():
    """含 <!ENTITY / <!DOCTYPE 的文档一律拒绝（XXE 与 Billion Laughs 防护）。"""
    from icg.domain.office_pdf import valid_docx_package
    buffer = io.BytesIO()
    xxe = ("<?xml version='1.0'?><!DOCTYPE w:document [<!ENTITY xxe SYSTEM 'file:///etc/passwd'>]>"
           "<w:document xmlns:w='w'><w:body>&xxe;</w:body></w:document>")
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", xxe)
    assert valid_docx_package(buffer.getvalue()) is False


def test_valid_docx_still_passes_hardened_validation():
    from icg.domain.office_pdf import valid_docx_package
    assert valid_docx_package(_valid_docx()) is True
    assert valid_docx_package(_corrupt_docx()) is False


# ---------- 重建降级纠正文件名与 MIME ----------

def test_migration_degrade_rebuilds_docx_filename_and_mime(monkeypatch):
    """旧索引记录 .pdf 名/类型但字节仍是合法 DOCX：降级必须重建 .docx 文件名与 DOCX MIME。"""
    import icg.domain.office_pdf as office_pdf
    monkeypatch.setattr(office_pdf, "prepare_for_deepdoc", lambda filename, data, diag=None: "转换不可用")
    from icg.domain.kb_admin import _migration_upload
    entry = {
        "name": "运维手册.docx",
        "upload_name": "运维手册.pdf",
        "content_type": "application/pdf",
        "user_meta": {"original_filename": "运维手册.docx"},
    }
    docx = _valid_docx()
    name, mime, data = _migration_upload(entry, docx)
    assert name == "运维手册.docx"
    assert mime == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    assert data == docx


# ---------- 检索均衡轮转先于截断 ----------

def test_balanced_top_includes_history_end_to_end(monkeypatch):
    """本标 2 + 资料 6 + 历史 2 的合并结果：历史命中必须出现在审计 top 与 rag_summary 浮层里。"""
    import icg.domain.technical_rag as rag
    from icg.domain.technical_rag import rag_summary, retrieve_for_section

    def chunks(prefix, kind, count, base):
        return [
            {"chunk_id": f"{prefix}-{i}", "name": f"{prefix}-doc-{i}.docx", "dataset_kind": kind, "score": base - i * 0.01}
            for i in range(count)
        ]

    tender = chunks("tender", "tender", 2, 0.9)
    mats = chunks("product", "products", 3, 0.8) + chunks("manual", "manuals", 3, 0.7)
    hist = chunks("history", "history", 2, 0.6)

    monkeypatch.setattr(rag, "retrieve_tender",
                        lambda workflow, query, **kw: (tender, {"tender_searched": True, "tender_hits": len(tender)}))

    def fake_dual(kb, company_id, query, **kw):
        audit = {"history_searched": True, "material_searched": True,
                 "history_hits": len(hist), "material_hits": len(mats), "routes": []}
        return mats + hist, audit

    monkeypatch.setattr(rag, "retrieve_dual", fake_dual)
    merged, audit = retrieve_for_section(object(), "alpha", "巡检服务", {}, limit=10)
    assert len(merged) == 10
    top_kinds = [item["dataset_kind"] for item in audit["top"]]
    assert "history" in top_kinds, f"审计 top 必须包含历史标书，实际：{top_kinds}"
    assert len(audit["top"]) <= 8
    summary = rag_summary(audit)
    summary_kinds = [item.get("dataset_kind") for item in summary.get("top") or summary.get("sources") or []]
    assert "history" in summary_kinds, f"浮层摘要必须包含历史标书，实际：{summary_kinds}"


# ---------- 上传审计结构化降级诊断 ----------

def test_upload_audit_records_structured_fallback_reason():
    """降级上传的审计与索引必须带结构化 fallback_reason（converter_missing/timeout/exit_failed 之一）。"""
    app, fake = _kb_client()
    import icg.domain.office_pdf as office_pdf
    original = office_pdf.prepare_for_deepdoc
    def fake_prepare(filename, data, diag=None):
        if diag is not None:
            diag["reason"] = "converter_missing"
        return "转换不可用"
    office_pdf.prepare_for_deepdoc = fake_prepare
    try:
        with TestClient(app) as client:
            admin = login(client, ADMIN)
            assert client.post("/api/v1/kb-admin/datasets/materials/ensure", headers=admin, json={}).status_code == 200
            result = _upload(client, admin, "运维手册.docx", _valid_docx())
            assert result.status_code == 200, result.text
            service = app.state.service
            from icg.domain.kb_admin import AUDIT_STORE
            state = service.repository.read()
            rows = (state.service_stores.get(AUDIT_STORE) or {}).get("alpha") or []
            audit_events = [e for e in rows if e.get("action") == "document.upload"]
            assert audit_events, "必须存在上传审计"
            details = audit_events[-1].get("detail") or {}
            assert details.get("fallback_reason") == "converter_missing"
    finally:
        office_pdf.prepare_for_deepdoc = original


def test_conversion_diag_distinguishes_missing_converter():
    """无 soffice 且非 Windows Word 环境：诊断原因为 converter_missing。"""
    import icg.domain.office_pdf as office_pdf
    original_soffice = office_pdf._soffice
    office_pdf._soffice = lambda: None
    try:
        import sys as _sys
        if _sys.platform == "win32":
            # Windows 上 Word COM 路径仍会尝试；此处仅校验非 win32 推理或接受两种结局
            pass
        diag = {}
        office_pdf.convert_office_to_pdf(b"PKfake", ".docx", diag=diag)
        if _sys.platform != "win32":
            assert diag.get("reason") == "converter_missing"
        else:
            assert diag.get("reason") in ("converter_missing", "exit_failed", "timeout")
    finally:
        office_pdf._soffice = original_soffice


# ---------- 历史标书降级脱敏内容强化断言 ----------

def _docx_with_text(text: str) -> bytes:
    return _valid_docx(text)


def test_history_degrade_actually_replaces_sensitive_entities():
    """降级链路的脱敏必须是真实内容替换：合成敏感机构名在入库字节中消失并留下占位符。"""
    app, fake = _kb_client()
    import icg.domain.office_pdf as office_pdf
    original = office_pdf.prepare_for_deepdoc
    office_pdf.prepare_for_deepdoc = lambda filename, data, diag=None: "转换不可用"
    try:
        with TestClient(app) as client:
            admin = login(client, ADMIN)
            assert client.post("/api/v1/kb-admin/datasets/history/ensure", headers=admin, json={}).status_code == 200
            secret_org = "乐山合成测试医院"
            docx = _docx_with_text(f"{secret_org}数据库巡检方案")
            result = client.post("/api/v1/kb-admin/datasets/history/documents", headers=admin,
                                 json={"filename": "历史标书.docx",
                                       "content_base64": base64.b64encode(docx).decode(),
                                       "content_type": ""})
            assert result.status_code == 200, result.text
            body = result.json()
            assert "原生 DOCX 解析" in body["conversion_notice"]
            remote = fake.documents[body["document_id"]]
            raw = remote["raw"]
            assert raw != docx, "入库字节必须是脱敏改写后的版本，不是原样照搬"
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                xml = archive.read("word/document.xml").decode("utf-8")
            assert secret_org not in xml, "合成敏感机构名必须被替换"
            assert "[某甲方]" in xml, "替换占位符必须存在"
            assert remote["meta_fields"].get("fallback_reason") in ("converter_missing", "timeout", "exit_failed")
    finally:
        office_pdf.prepare_for_deepdoc = original
