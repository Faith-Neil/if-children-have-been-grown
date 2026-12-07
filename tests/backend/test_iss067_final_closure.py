# 为什么有这个文件：登记 ISSUE-067 PR #63 第二轮 Review 封板修复的复现与回归。
# 它解决什么问题：MySQL 续期行级合并不踢人、DOCX 资源预算校准、普通编写人同账号接管、
# fallback_reason 落盘顺序、转换替身签名兼容的回归防线。

from __future__ import annotations

import base64
import io
import zipfile

import pytest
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


def _many_entry_docx(entries: int = 350) -> bytes:
    """模拟带大量截图/嵌图的真实历史标书：数百个合法媒体条目。"""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<?xml version='1.0'?><Types xmlns='x'></Types>")
        archive.writestr("word/document.xml", f"<?xml version='1.0'?><w:document xmlns:w='{WNS}'><w:body><w:p><w:r><w:t>正文</w:t></w:r></w:p></w:body></w:document>")
        png = bytes.fromhex("89504e470d0a1a0a") + b"\x00" * 64
        for index in range(entries):
            archive.writestr(f"word/media/image{index}.png", png)
    return buffer.getvalue()


# ---------- DOCX 资源预算校准 ----------

def test_many_entry_docx_passes_validation():
    """350 个合法条目（多图真实标书）不再被误判：预算内合法。"""
    from icg.domain.office_pdf import inspect_docx_package
    assert inspect_docx_package(_many_entry_docx(350)) == "ok"


def test_many_entry_docx_degrades_in_upload_and_rebuild(monkeypatch):
    """ISSUE-074 原生快路径下，多图合法 DOCX 上传与重建迁移不按损坏拒绝。"""
    import icg.domain.office_pdf as office_pdf
    monkeypatch.setattr(office_pdf, "prepare_for_deepdoc", lambda filename, data, diag=None: "转换不可用")
    docx = _many_entry_docx(350)

    from icg.domain.kb_admin import _migration_upload
    entry = {"name": "多图标书.docx", "upload_name": "多图标书.pdf", "content_type": "application/pdf",
             "user_meta": {"original_filename": "多图标书.docx"}}
    name, mime, data = _migration_upload(entry, docx)
    assert name.endswith(".docx")
    assert mime == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    fake = FakeRagflowV1()
    app = create_icg_app()
    kb = app.state.service.knowledge_base
    kb._client_factory = lambda state, company_id: fake.client()
    kb.background = False
    with TestClient(app) as client:
        admin = login(client, ADMIN)
        assert client.post("/api/v1/kb-admin/datasets/materials/ensure", headers=admin, json={}).status_code == 200
        result = client.post("/api/v1/kb-admin/datasets/materials/documents", headers=admin,
                             json={"filename": "多图标书.docx",
                                   "content_base64": base64.b64encode(docx).decode(), "content_type": ""})
        assert result.status_code == 200, result.text
        assert result.json()["conversion_notice"] == ""


def test_over_budget_ratio_bomb_reports_budget_not_corrupt():
    """解压体积 ≥1MB 且压缩比 >100 的高膨胀 ZIP 必须严格判定 over_budget，绝不放行、绝不误报 corrupt。"""
    from icg.domain.office_pdf import inspect_docx_package
    buffer = io.BytesIO()
    filler = "a" * (2 * 1024 * 1024)  # 2MB 高压缩率内容（>= 1MB 熔断门槛，deflate 压缩比远超 100）
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<?xml version='1.0'?><Types xmlns='x'></Types>")
        archive.writestr("word/media/big.txt", filler, compress_type=zipfile.ZIP_DEFLATED)
        archive.writestr("word/document.xml", f"<?xml version='1.0'?><w:document xmlns:w='{WNS}'><w:body/></w:document>")
    data = buffer.getvalue()
    # 前置确认样本本身确实满足熔断条件：成员解压 2MB ≥ 1MB 且压缩比 > 100
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        info = archive.getinfo("word/media/big.txt")
        assert info.file_size >= 1024 * 1024
        assert info.file_size / max(1, info.compress_size) > 100
    assert inspect_docx_package(data) == "over_budget"


# ---------- fallback_reason 落盘 ----------

def test_rebuild_over_budget_reports_budget_not_corrupt(monkeypatch):
    """重建迁移链路与上传同一分流：超预算 DOCX 提示另存 PDF 或安装 LibreOffice，绝不误报文件损坏。"""
    import icg.domain.office_pdf as office_pdf
    monkeypatch.setattr(office_pdf, "prepare_for_deepdoc", lambda filename, data, diag=None: "转换不可用")
    # 构造超预算样本：解压体积 ≥1MB 且压缩比 >100 的成员
    buffer = io.BytesIO()
    filler = "a" * (2 * 1024 * 1024)
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<?xml version='1.0'?><Types xmlns='x'></Types>")
        archive.writestr("word/media/big.txt", filler, compress_type=zipfile.ZIP_DEFLATED)
        archive.writestr("word/document.xml", f"<?xml version='1.0'?><w:document xmlns:w='{WNS}'><w:body/></w:document>")
    data = buffer.getvalue()

    from icg.domain.domain import DomainError
    from icg.domain.kb_admin import _migration_upload
    entry = {"name": "超预算标书.docx", "user_meta": {"original_filename": "超预算标书.docx"}}
    try:
        _migration_upload(entry, data)
        raise AssertionError("超预算 DOCX 不应放行")
    except DomainError as error:
        assert error.status == 422
        assert "另存为 PDF" in error.message or "LibreOffice" in error.message
        assert "损坏" not in error.message


def test_native_fast_path_does_not_invent_fallback_reason(monkeypatch):
    """ISSUE-074 原生快路径不再执行 PDF 转换，也不得虚构 converter_missing 降级原因。"""
    import icg.domain.office_pdf as office_pdf
    def fake_prepare(filename, data, diag=None):
        if diag is not None:
            diag["reason"] = "converter_missing"
        return "转换不可用"
    monkeypatch.setattr(office_pdf, "prepare_for_deepdoc", fake_prepare)

    fake = FakeRagflowV1()
    app = create_icg_app()
    kb = app.state.service.knowledge_base
    kb._client_factory = lambda state, company_id: fake.client()
    kb.background = False
    with TestClient(app) as client:
        admin = login(client, ADMIN)
        assert client.post("/api/v1/kb-admin/datasets/materials/ensure", headers=admin, json={}).status_code == 200
        result = client.post("/api/v1/kb-admin/datasets/materials/documents", headers=admin,
                             json={"filename": "运维手册.docx",
                                   "content_base64": base64.b64encode(_valid_docx()).decode(), "content_type": ""})
        assert result.status_code == 200, result.text
        document_id = result.json()["document_id"]
        # 从持久化索引重新读回（不经响应快照）
        from icg.domain.knowledge_base import read_index
        state = app.state.service.repository.read()
        files = read_index(state, "alpha")["files"]
        matched = [item for item in files.values() if item.get("document_id") == document_id]
        assert matched, "索引必须存在该文档条目"
        assert matched[0].get("fallback_reason") == "", matched[0].get("fallback_reason")


# ---------- 普通编写人同账号接管 ----------

def test_plain_writer_same_account_takeover_allowed_cross_account_forbidden():
    """普通编写人：同账号另一会话传理由接管成功（200）；接管他人会话锁仍 403。"""
    from icg_demo.main import create_app as create_demo_app
    from test_demo import CHAPTER, login as demo_login
    app = create_demo_app()
    with TestClient(app) as client:
        lock_path = f"/api/v1/chapters/{CHAPTER}/lock"
        # 同一账号两次登录 = 两个独立会话
        session_a = demo_login(client)
        session_b = demo_login(client)
        assert session_a["Authorization"] != session_b["Authorization"]
        acquired = client.post(lock_path, headers=session_a, json={})
        assert acquired.status_code == 200, acquired.text

        # 同账号会话 B 无理由：保持既有契约——普通编写人 423（放宽仅针对携带理由的接管）
        no_reason = client.post(lock_path, headers=session_b, json={})
        assert no_reason.status_code == 423, no_reason.text
        # 同账号会话 B 带理由：普通编写人也能接管自己的旧会话锁（200）
        takeover = client.post(lock_path, headers=session_b, json={"takeover_reason": "同一账号回到本节"})
        assert takeover.status_code == 200, takeover.text

        # 释放后用他人账号持锁，普通编写人接管他人锁仍 403
        client.post(lock_path + "/release", headers=session_b,
                    json={"lease_token": takeover.json()["lease_token"]})
        manager = demo_login(client, "alpha-manager")
        assert client.post(lock_path, headers=manager, json={}).status_code == 200
        session_c = demo_login(client)
        refused = client.post(lock_path, headers=session_c, json={"takeover_reason": "越权接管"})
        assert refused.status_code == 403, refused.text


def test_rebuild_rejects_corrupt_stored_docx_before_switching_dataset(monkeypatch):
    """存量 DOCX 结构损坏时，重建必须在切换/新建数据集前 Fail-Closed。"""
    import icg.domain.office_pdf as office_pdf
    monkeypatch.setattr(office_pdf, "prepare_for_deepdoc", lambda filename, data, diag=None: "转换不可用")
    fake = FakeRagflowV1()
    app = create_icg_app()
    kb = app.state.service.knowledge_base
    kb._client_factory = lambda state, company_id: fake.client()
    kb.background = False
    with TestClient(app) as client:
        admin = login(client, ADMIN)
        assert client.post("/api/v1/kb-admin/datasets/materials/ensure", headers=admin, json={}).status_code == 200
        uploaded = client.post("/api/v1/kb-admin/datasets/materials/documents", headers=admin,
                               json={"filename": "运维手册.docx",
                                     "content_base64": base64.b64encode(_valid_docx()).decode(), "content_type": ""})
        assert uploaded.status_code == 200, uploaded.text
        document_id = uploaded.json()["document_id"]
        corrupted = io.BytesIO()
        with zipfile.ZipFile(corrupted, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("[Content_Types].xml", "<?xml version='1.0'?><Types xmlns='x'></Types>")
            archive.writestr("word/document.xml", f"<w:document xmlns:w='{WNS}'><w:body>")
        fake.documents[document_id]["raw"] = corrupted.getvalue()
        before_datasets = set(fake.datasets)
        before_documents = set(fake.documents)
        result = client.post("/api/v1/kb-admin/datasets/materials/rebuild", headers=admin, json={})
        assert result.status_code == 422, result.text
        assert result.json()["code"] == "INVALID_DOCX"
        assert set(fake.datasets) == before_datasets
        assert set(fake.documents) == before_documents
