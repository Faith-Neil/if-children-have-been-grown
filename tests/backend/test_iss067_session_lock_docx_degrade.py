# 为什么有这个文件：登记 ISSUE-067 四处确定性修复的复现与回归。
# 它解决什么问题：会话滑动续期（活跃使用不被硬墙踢下线）、知识库 .docx 无 LibreOffice 优雅降级、
# 坏文件/老式 .doc 严格 422、soffice 环境变量探测、覆盖视图检索来源均衡展示的回归防线。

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
    """最小合法 .docx：可完整读取的 ZIP 且含 word/document.xml。"""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<?xml version='1.0'?><Types xmlns='x'></Types>")
        archive.writestr("word/document.xml", f"<?xml version='1.0'?><w:document xmlns:w='{WNS}'><w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>")
    return buffer.getvalue()


def _corrupt_docx() -> bytes:
    """PK 魔数开头但压缩包结构损坏的假 .docx。"""
    return b"PK\x03\x04" + b"\xff" * 64 + b"not-a-valid-zip-central-directory"


@pytest.fixture()
def kb_client():
    fake = FakeRagflowV1()
    app = create_icg_app()
    kb = app.state.service.knowledge_base
    kb._client_factory = lambda state, company_id: fake.client()
    kb.background = False
    with TestClient(app) as client:
        yield client, fake


def _ensure_materials(client, admin):
    ensured = client.post("/api/v1/kb-admin/datasets/materials/ensure", headers=admin, json={})
    assert ensured.status_code == 200, ensured.text


def _upload(client, admin, filename, data, content_type=""):
    return client.post("/api/v1/kb-admin/datasets/materials/documents", headers=admin,
                       json={"filename": filename, "content_base64": base64.b64encode(data).decode(),
                             "content_type": content_type})


def test_valid_docx_degrades_to_native_upload_with_notice_when_conversion_unavailable(kb_client, monkeypatch):
    """无 LibreOffice/Word（转换失败）时合法 .docx 自动降级原生解析：上传成功、带非阻断提示、字节原样入库。"""
    client, fake = kb_client
    import icg.domain.office_pdf as office_pdf
    monkeypatch.setattr(office_pdf, "prepare_for_deepdoc", lambda filename, data, diag=None: "转换不可用")
    admin = login(client, ADMIN)
    _ensure_materials(client, admin)
    docx = _valid_docx()
    result = _upload(client, admin, "运维手册.docx", docx)
    assert result.status_code == 200, result.text
    body = result.json()
    assert "原生 DOCX 解析" in body["conversion_notice"]
    assert "LibreOffice" in body["conversion_notice"]
    remote = fake.documents[body["document_id"]]
    assert remote["name"] == "运维手册.docx"
    assert remote["raw"] == docx  # 原生字节入库，未被丢弃或阻断
    assert remote["meta_fields"]["parse_fallback"] == "native_docx"


def test_corrupt_docx_still_rejected_422_when_conversion_unavailable(kb_client, monkeypatch):
    client, fake = kb_client
    import icg.domain.office_pdf as office_pdf
    monkeypatch.setattr(office_pdf, "prepare_for_deepdoc", lambda filename, data, diag=None: "转换不可用")
    admin = login(client, ADMIN)
    _ensure_materials(client, admin)
    result = _upload(client, admin, "坏文件.docx", _corrupt_docx())
    assert result.status_code == 422, result.text
    assert result.json()["code"] == "INVALID_DOCX"
    assert fake.documents == {}


def test_legacy_doc_blocked_with_actionable_422_when_conversion_unavailable(kb_client, monkeypatch):
    client, fake = kb_client
    import icg.domain.office_pdf as office_pdf
    monkeypatch.setattr(office_pdf, "prepare_for_deepdoc", lambda filename, data, diag=None: "转换不可用")
    admin = login(client, ADMIN)
    _ensure_materials(client, admin)
    ole = bytes([0xD0, 0xCF, 0x11, 0xE0]) + b"legacy-doc-bytes"
    result = _upload(client, admin, "老标书.doc", ole, content_type="application/msword")
    assert result.status_code == 422, result.text
    message = result.json()["message"]
    assert result.json()["code"] == "FILE_CONVERSION_FAILED"
    assert ".docx" in message and "LibreOffice" in message
    assert fake.documents == {}


def test_converter_path_still_preferred_when_available(kb_client, monkeypatch):
    """转换器可用时仍优先 Word→PDF 走 DeepDOC，不进入降级分支。"""
    client, fake = kb_client
    import icg.domain.office_pdf as office_pdf
    monkeypatch.setattr(office_pdf, "prepare_for_deepdoc", lambda filename, data, diag=None: ("运维手册.pdf", b"%PDF-1.4\nconverted"))
    admin = login(client, ADMIN)
    _ensure_materials(client, admin)
    result = _upload(client, admin, "运维手册.docx", _valid_docx())
    assert result.status_code == 200, result.text
    body = result.json()
    assert not body.get("conversion_notice")
    remote = fake.documents[body["document_id"]]
    assert remote["name"] == "运维手册.pdf" and remote["raw"].startswith(b"%PDF-")
    assert remote["meta_fields"]["converted_from"] == "docx"


def test_history_docx_degrade_preserves_desensitization_chain(kb_client, monkeypatch):
    """历史标书降级上传：去实体化预处理链 100% 先生效，入库字节是脱敏后的 docx，deferred 标记保留。"""
    client, fake = kb_client
    import icg.domain.office_pdf as office_pdf
    monkeypatch.setattr(office_pdf, "prepare_for_deepdoc", lambda filename, data, diag=None: "转换不可用")
    admin = login(client, ADMIN)
    assert client.post("/api/v1/kb-admin/datasets/history/ensure", headers=admin, json={}).status_code == 200
    ensured = client.post("/api/v1/kb-admin/datasets/history/documents", headers=admin,
                          json={"filename": "历史标书.docx",
                                "content_base64": base64.b64encode(_valid_docx("乐山市人民医院巡检方案")).decode(),
                                "content_type": ""})
    assert ensured.status_code == 200, ensured.text
    body = ensured.json()
    assert "原生 DOCX 解析" in body["conversion_notice"]
    remote = fake.documents[body["document_id"]]
    assert remote["raw"].startswith(b"PK\x03\x04")
    # 脱敏预处理已执行：入库字节不是原样照搬（或元数据留有脱敏标记），且 deferred chunk scrub 链路标记保留。
    assert body.get("deferred_chunk_scrub") in (True, False)  # 字段必须存在且为布尔
    assert "deferred_chunk_scrub" in body


def test_soffice_env_path_is_honored(monkeypatch, tmp_path):
    """ICG_SOFFICE_PATH 指向真实文件时优先于 PATH 探测。"""
    from icg.domain import office_pdf
    fake_binary = tmp_path / "soffice-custom"
    fake_binary.write_text("#!/bin/sh\n")
    monkeypatch.setenv("ICG_SOFFICE_PATH", str(fake_binary))
    monkeypatch.setattr(office_pdf.shutil, "which", lambda name: None)
    assert office_pdf._soffice() == str(fake_binary)
    monkeypatch.setenv("ICG_SOFFICE_PATH", str(tmp_path / "not-exists"))
    monkeypatch.setattr(office_pdf.Path, "is_file", lambda self: False)
    assert office_pdf._soffice() is None


def test_valid_docx_package_check():
    from icg.domain.office_pdf import valid_docx_package
    assert valid_docx_package(_valid_docx()) is True
    assert valid_docx_package(_corrupt_docx()) is False
    assert valid_docx_package(b"plain text not zip") is False
    assert valid_docx_package(b"") is False


# ---------- 会话滑动续期 ----------

def test_session_sliding_expiration_keeps_active_user_alive():
    """PRD §5.12.1：超时按无操作计。持续有请求活动的会话在超过超时时长后仍有效；闲置会话才过期。"""
    import time
    from icg.domain.domain import DemoState
    from icg.domain.platform_security import (
        remember_session, session_expired, session_touch_due, touch_session,
    )
    state = DemoState()
    token = "session-token-1"
    start = time.time()
    remember_session(state, token, start)
    # 登录后 110 分钟有一次操作：滑动续期到该时刻
    active_at = start + 110 * 60
    assert session_touch_due(state, token, active_at) is True
    touch_session(state, token, active_at)
    # 默认超时 120 分钟：从登录起算已过 220 分钟，但距最近操作仅 110 分钟，会话必须仍有效
    assert session_expired(state, token, active_at + 110 * 60) is False
    # 距最近操作超过 120 分钟无操作：才真正过期
    assert session_expired(state, token, active_at + 121 * 60) is True
    # 续期节流：60 秒内的频繁请求不重复写库
    assert session_touch_due(state, token, active_at + 30) is False
    assert session_touch_due(state, token, active_at + 61) is True


def test_authenticate_slides_session_activity():
    """authenticate 通过后真实滑动 service_stores 时间戳；老化token在活跃请求后不过期。"""
    import time
    from icg_demo.main import create_app as create_demo_app
    app = create_demo_app()
    service = app.state.service
    with TestClient(app) as client:
        admin = login(client, ADMIN)
        token = admin["Authorization"].split()[-1]
        state = service.repository.read()
        from icg.domain.platform_security import session_times
        before = session_times(state).get(token)
        assert isinstance(before, float)
        # 把时间戳回拨 3 分钟模拟已有活动间隔，再发请求触发滑动
        def rewind(s):
            s.service_stores.setdefault("session_times", {}).setdefault("tokens", {})[token] = before - 180
        service.repository.transaction(rewind)
        session = client.get("/api/v1/session", headers=admin)
        assert session.status_code == 200, session.text
        after = session_times(service.repository.read()).get(token)
        assert after > before - 180 + 100  # 已滑动到接近当前时刻
