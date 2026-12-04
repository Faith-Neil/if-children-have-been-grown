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


def test_valid_docx_uses_native_fast_path(kb_client):
    """ISSUE-074：合法 .docx 直接原生上传，不转 PDF、不产生降级提示。"""
    client, fake = kb_client
    admin = login(client, ADMIN)
    _ensure_materials(client, admin)
    docx = _valid_docx()
    result = _upload(client, admin, "运维手册.docx", docx)
    assert result.status_code == 200, result.text
    body = result.json()
    assert body["conversion_notice"] == ""
    remote = fake.documents[body["document_id"]]
    assert remote["name"] == "运维手册.docx"
    assert remote["raw"] == docx
    assert "converted_from" not in remote["meta_fields"]


def test_corrupt_docx_still_rejected_422_on_native_fast_path(kb_client):
    """原生快路径仍保留 Zip Bomb/损坏 docx 安全校验。"""
    client, fake = kb_client
    admin = login(client, ADMIN)
    _ensure_materials(client, admin)
    result = _upload(client, admin, "坏文件.docx", _corrupt_docx())
    assert result.status_code == 422, result.text
    assert result.json()["code"] == "INVALID_DOCX"
    assert fake.documents == {}


def test_legacy_doc_uses_native_fast_path(kb_client):
    """ISSUE-074：合法 OLE 魔数的 .doc 直接原生上传。"""
    client, fake = kb_client
    admin = login(client, ADMIN)
    _ensure_materials(client, admin)
    ole = bytes([0xD0, 0xCF, 0x11, 0xE0]) + b"legacy-doc-bytes"
    result = _upload(client, admin, "老标书.doc", ole, content_type="application/msword")
    assert result.status_code == 200, result.text
    remote = fake.documents[result.json()["document_id"]]
    assert remote["name"] == "老标书.doc"
    assert remote["raw"] == ole


def test_history_docx_native_fast_path_preserves_desensitization_chain(kb_client):
    """历史标书仍先执行去实体化预处理，再把脱敏后的原生 docx 入库。"""
    client, fake = kb_client
    admin = login(client, ADMIN)
    assert client.post("/api/v1/kb-admin/datasets/history/ensure", headers=admin, json={}).status_code == 200
    original = _valid_docx("乐山市人民医院巡检方案")
    ensured = client.post("/api/v1/kb-admin/datasets/history/documents", headers=admin,
                          json={"filename": "历史标书.docx",
                                "content_base64": base64.b64encode(original).decode(),
                                "content_type": ""})
    assert ensured.status_code == 200, ensured.text
    body = ensured.json()
    assert body["conversion_notice"] == ""
    remote = fake.documents[body["document_id"]]
    assert remote["name"] == "历史标书.docx"
    assert remote["raw"].startswith(b"PK")
    assert remote["raw"] != original, "去实体化预处理后的字节必须入库，不能绕过脱敏链"
    assert isinstance(body.get("deferred_chunk_scrub"), bool)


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
