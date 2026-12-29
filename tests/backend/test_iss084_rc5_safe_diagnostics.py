"""RC5 P0: credentials never become ordinary diagnostics."""
from __future__ import annotations

import json
import logging
import sys

import httpx
import pytest
from fastapi.testclient import TestClient

from icg.app.main import create_app
from icg.domain.domain import DomainError
from icg.domain.technical_digest_outline import _error_detail, _raw_output_excerpt
from icg.infra.model_fallback import failure_text
from icg.infra.openai_model import (
    ModelCallError,
    OpenAICompatibleConfig,
    OpenAICompatibleModelProvider,
)
from icg.infra.safe_diagnostics import SafeServerLogFilter, redact_error

CANARY = "synthetic-session-canary-58xz"
UPSTREAM = "synthetic-provider-key-84ab"


def test_http_error_projection_keeps_business_detail_and_trace(caplog):
    app = create_app()

    @app.post("/synthetic/failure")
    def failure():
        raise DomainError(
            409, "VERSION_CONFLICT",
            f"旧版本，反射认证={CANARY}",
            {"revision": 8, "nested": {"Authorization": "Bearer " + CANARY},
             "quote": "每季一次现场巡查。", "extra": f'api_key="{UPSTREAM}"'},
        )

    with TestClient(app) as client:
        response = client.post("/synthetic/failure", headers={"Authorization": "Bearer " + CANARY})
    assert response.status_code == 409
    assert response.json()["traceId"] == response.headers["X-Request-ID"]
    assert response.json()["details"]["revision"] == 8
    assert response.json()["details"]["quote"] == "每季一次现场巡查。"
    assert CANARY not in response.text and UPSTREAM not in response.text and CANARY not in caplog.text


def test_unexpected_failure_logs_location_not_exception_payload(caplog):
    app = create_app()

    @app.post("/synthetic/unexpected/{target}")
    def unexpected(target: str):
        raise RuntimeError("opaque diagnostic " + CANARY)

    with caplog.at_level(logging.ERROR), TestClient(app, raise_server_exceptions=False) as client:
        response = client.post("/synthetic/unexpected/" + CANARY)
    assert response.status_code == 500
    trace = response.json()["traceId"]
    assert trace in caplog.text and "RuntimeError" in caplog.text
    assert "unexpected/{target}" in caplog.text
    assert CANARY not in caplog.text + response.text


def test_late_uvicorn_exception_and_access_target_do_not_escape():
    # ASGI server may log a generator failure after headers were sent.
    try:
        raise RuntimeError("opaque " + UPSTREAM)
    except RuntimeError:
        record = logging.LogRecord("uvicorn.error", logging.ERROR, __file__, 1, "raw", (), sys.exc_info())
    assert SafeServerLogFilter().filter(record)
    rendered = logging.Formatter("%(message)s").format(record)
    assert "RuntimeError" in rendered and UPSTREAM not in rendered
    record = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1,
                               '%s - "%s %s HTTP/%s" %d',
                               ("test", "GET", "/unknown?access_token=" + CANARY, "1.1", 401), None)
    assert SafeServerLogFilter(access=True).filter(record)
    rendered = logging.Formatter("%(message)s").format(record)
    assert "401" in rendered and "GET" in rendered and CANARY not in rendered


def _provider(handler):
    config = OpenAICompatibleConfig(base_url="http://127.0.0.1:9", model="synthetic", api_key=UPSTREAM, retries=0)
    return OpenAICompatibleModelProvider(config, transport=httpx.MockTransport(handler))


@pytest.mark.parametrize("stream", [False, True])
def test_reflecting_upstream_error_code_keeps_number_not_payload(stream, monkeypatch, tmp_path):
    monkeypatch.setenv("ICG_AUDIT_IO_DIR", str(tmp_path))
    model = _provider(lambda _: httpx.Response(200, json={"code": 102, "message": "upstream " + UPSTREAM}))
    deltas = []
    with pytest.raises(ModelCallError, match="upstream error 102") as caught:
        if stream:
            model.stream_suggest("合成请求", "本地合成输入", on_delta=deltas.append)
        else:
            model.suggest("合成请求", "本地合成输入")
    audit = (tmp_path / "model-io.jsonl").read_text("utf-8")
    assert UPSTREAM not in audit + repr(caught.value) + str(deltas)
    assert deltas == []
    assert "status" in audit and ("102" not in audit or str(caught.value).endswith("102"))
    assert "RuntimeError" in failure_text(RuntimeError("secret " + UPSTREAM))
    assert UPSTREAM not in failure_text(RuntimeError("secret " + UPSTREAM))


def test_reflected_credential_split_across_stream_frames_never_emits(monkeypatch, tmp_path):
    monkeypatch.setenv("ICG_AUDIT_IO_DIR", str(tmp_path))
    def frame(text):
        return "data: " + json.dumps({"choices": [{"delta": {"content": text}}]}) + "\n\n"
    body = frame("安全前缀：" + UPSTREAM[:10]) + frame(UPSTREAM[10:]) + "data: [DONE]\n\n"
    model = _provider(lambda _: httpx.Response(200, headers={"Content-Type": "text/event-stream"}, text=body))
    sent = []
    with pytest.raises(ModelCallError, match="upstream response contains credential"):
        model.stream_suggest("合成请求", "合成内容", on_delta=sent.append)
    assert "".join(sent) == "安全前缀："
    assert UPSTREAM not in (tmp_path / "model-io.jsonl").read_text("utf-8")


def test_outline_summary_preserves_only_schema_keys_counts_parse_position():
    payload = json.dumps({"nodes": [{"level": 1, "title": CANARY},
                                   {"level": 2, "title": "合成内容"}],
                          CANARY: UPSTREAM}, ensure_ascii=False)
    summary = _raw_output_excerpt(payload)
    assert "valid_json" in summary and "nodes=1" in summary and "title=2" in summary
    assert CANARY not in summary and UPSTREAM not in summary and "合成内容" not in summary
    invalid = _raw_output_excerpt(payload[:-1])
    assert "json_error_pos=" in invalid and "nodes=1" in invalid
    assert CANARY not in invalid and UPSTREAM not in invalid
    detail = _error_detail(RuntimeError("raw " + CANARY))
    assert detail["chain"] == ["RuntimeError"] and CANARY not in json.dumps(detail)


def test_error_redaction_is_idempotent_and_precise():
    initial = {"reason": 'access_token="' + CANARY + '"', "quote": "应提交检验报告。", "Authorization": CANARY}
    clean = redact_error(initial, (CANARY,))
    assert clean == redact_error(clean, (CANARY,))
    assert CANARY not in repr(clean)
    assert clean["quote"] == initial["quote"]


def test_admin_ragflow_health_returns_known_status_not_arbitrary_server_fields(monkeypatch):
    from icg.infra.ragflow_client import RagflowRetrievalClient
    from test_demo import login
    app = create_app()
    monkeypatch.setattr(RagflowRetrievalClient, "health", lambda self: {
        "status": "ok", "healthy": True, "access_token": CANARY,
        "configuration": {"api_key": UPSTREAM}, "message": UPSTREAM,
        "data": {"status": "healthy", "password": CANARY, "state": UPSTREAM},
    })
    with TestClient(app) as client:
        headers = login(client, "admin")
        response = client.post("/api/v1/ragflow-config/test", headers=headers,
                               json={"base_url": "http://127.0.0.1:9", "api_key": UPSTREAM})
    assert response.status_code == 200
    assert response.json()["ok"] is True and response.json()["message"] == "连接成功"
    assert response.json()["health"] == {"status": "ok", "healthy": True,
                                          "data": {"status": "healthy", "state": "unknown"}}
    assert CANARY not in response.text and UPSTREAM not in response.text


def test_admin_ragflow_failure_returns_http_status_not_exception_message(monkeypatch):
    from icg.infra.ragflow_client import RagflowRetrievalClient, RagflowHttpError, RagflowBusinessError
    from icg.domain.ragflow_config import _safe_ragflow_failure
    from test_demo import login
    app = create_app()

    def failed_health(self):
        raise RagflowHttpError(404, "raw provider diagnostic " + UPSTREAM)

    monkeypatch.setattr(RagflowRetrievalClient, "health", failed_health)
    with TestClient(app) as client:
        response = client.post("/api/v1/ragflow-config/test", headers=login(client, "admin"),
                               json={"base_url": "http://127.0.0.1:9", "api_key": UPSTREAM})
    assert response.status_code == 200
    assert response.json()["ok"] is False and "404" in response.json()["message"]
    assert UPSTREAM not in response.text
    assert _safe_ragflow_failure(RagflowBusinessError(102, UPSTREAM)) == "RAGFlow 业务错误 102"
