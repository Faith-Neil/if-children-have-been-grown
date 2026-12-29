# 为什么有这个文件：把公司内网的 OpenAI 兼容对话接口接到现有模型替换口。
# 它解决什么问题：需要真实建议时才显式启用；失败必须暴露，不能改回演示成功文本。
# 逐字流式（APP-M2-T177）：stream_suggest 边收边把增量文字交给回调，可随时取消（用户点“停止”或断开连接）；
# 已经收到文字后再失败不重试，避免同一写法前后两段内容拼在一起。内网接口一律不读取系统代理（trust_env=False）。
# 兼容实测到的 RAGFlow 行为：上游限流时仍返回 HTTP 200，普通模式正文是“**ERROR**: Error 429 …”，流式模式只有一个空的结束块；
# 部分块带的是“到目前为止的全文”而不是增量，或同一块连发两次。前两种按上游失败处理（限流可改用备用模型），
# 全文块只取新增部分，双发块只算一次。

from __future__ import annotations

import contextvars
import inspect
import ipaddress
import json
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping
from urllib.parse import urlsplit

import httpx

from .safe_diagnostics import redact_error

_audit_io_label: contextvars.ContextVar[str | None] = contextvars.ContextVar("audit_io_label", default=None)


class AuditIoLabel:
    """为 model-io 审计行打上业务标签（如 DEVIATION、SECTION）。"""

    def __init__(self, label: str | None) -> None:
        self._label = label
        self._token: contextvars.Token[str | None] | None = None

    def __enter__(self) -> "AuditIoLabel":
        self._token = _audit_io_label.set(self._label)
        return self

    def __exit__(self, *_exc: object) -> None:
        if self._token is not None:
            _audit_io_label.reset(self._token)


def _audit_model_io(kind: str, record: dict[str, Any], *, secrets: tuple[str, ...] = ()) -> None:
    """临时落盘模型请求/响应（ICG_AUDIT_IO_DIR）。未设置则无操作。勿把密钥写入仓库。"""
    root = (os.environ.get("ICG_AUDIT_IO_DIR") or "").strip()
    if not root:
        return
    try:
        path = Path(root)
        path.mkdir(parents=True, exist_ok=True)
        label = _audit_io_label.get()
        if label and "label" not in record:
            record = {**record, "label": label}
        # An explicitly enabled forensic audit may retain successful model
        # material locally. Never keep the upstream failure payload, which
        # can echo authentication headers, configuration or arbitrary data.
        if kind == "response" and record.get("status") != 200:
            record = {key: val for key, val in record.items() if key not in ("body", "assistant")}
        line = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "kind": kind, **redact_error(record, secrets)}
        with (path / "model-io.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(line, ensure_ascii=False) + "\n")
    except OSError:
        return


class ModelCallError(Exception):
    """真实模型调用失败。业务层把它映射为 502 MODEL_UNAVAILABLE，不生成替代正文。"""


class RetryableModelError(ModelCallError):
    """超时、连接失败或暂时性 HTTP 状态。耗尽重试后仍按失败处理。"""


class ModelCancelled(ModelCallError):
    """用户停止生成或断开连接：不重试、不改用备用模型、不保存结果。"""


_ENV_NAMES = {
    "provider": "ICG_MODEL_PROVIDER",
    "base_url": "ICG_MODEL_BASE_URL",
    "model": "ICG_MODEL_NAME",
    "api_key_env": "ICG_MODEL_API_KEY_ENV",
    "timeout": "ICG_MODEL_TIMEOUT_SECONDS",
    "max_tokens": "ICG_MODEL_MAX_TOKENS",
    "retries": "ICG_MODEL_RETRIES",
    "is_local": "ICG_MODEL_IS_LOCAL",
}
_DEFAULT_API_KEY_ENV = "ICG_MODEL_API_KEY"
_RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504, 520, 521, 522, 523, 524}  # 52x：Cloudflare 隧道源站超时或断开
_ENV_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _required(environ: Mapping[str, str], key: str) -> str:
    value = environ.get(_ENV_NAMES[key], "").strip()
    if not value:
        raise ValueError(f"{_ENV_NAMES[key]} is required when ICG_MODEL_PROVIDER=openai-compatible")
    return value


def _bounded_int(raw: str, name: str, low: int, high: int) -> int:
    try:
        value = int(raw, 10)
    except ValueError:
        raise ValueError(f"{name} must be an integer") from None
    if value < low or value > high:
        raise ValueError(f"{name} must be between {low} and {high}")
    return value


def _bounded_float(raw: str, name: str, low: float, high: float) -> float:
    try:
        value = float(raw)
    except ValueError:
        raise ValueError(f"{name} must be a number") from None
    if value <= low or value > high:
        raise ValueError(f"{name} must be greater than {low} and at most {high}")
    return value


def _parse_local(raw: str) -> bool:
    lowered = raw.strip().lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    raise ValueError(f"{_ENV_NAMES['is_local']} must be true or false")


def _validate_base_url(base_url: str) -> str:
    parsed = urlsplit(base_url.strip())
    if (parsed.scheme not in {"http", "https"} or not parsed.netloc
            or parsed.username or parsed.password or parsed.query or parsed.fragment):
        raise ValueError(f"{_ENV_NAMES['base_url']} must be an absolute http(s) origin without credentials, query, or fragment")
    return base_url.strip().rstrip("/")


def is_public_model_url(base_url: str) -> bool:
    """公网地址。内网 IP、本机和没有点的主机名不算。"""
    host = (urlsplit(base_url.strip()).hostname or "").lower().rstrip(".")
    if not host or host in {"localhost", "host.docker.internal"} or host.endswith((".local", ".internal", ".lan")):
        return False
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return "." in host
    return not (address.is_private or address.is_loopback or address.is_link_local or address.is_reserved)


def chat_completions_url(base_url: str) -> str:
    """模型地址 → 对话接口地址。支持三种常见填法：只填服务根地址（补 /v1/chat/completions）；
    填到 /v1 或 RAGFlow 对话助手的 /api/v1/openai/{助手 ID}（补 /chat/completions）；已填完整接口地址（原样使用）。"""
    base = base_url.rstrip("/")
    path = urlsplit(base).path
    if path.endswith("/chat/completions"):
        return base
    if re.search(r"/v\d+$", path) or re.search(r"/openai/[^/]+$", path):
        return base + "/chat/completions"
    return base + "/v1/chat/completions"


@dataclass(frozen=True)
class OpenAICompatibleConfig:
    base_url: str
    model: str
    api_key_env: str = ""
    timeout_seconds: float = 60.0
    max_tokens: int = 1024
    retries: int = 1
    is_local: bool = True
    stream_enabled: bool = False
    json_mode_enabled: bool = False
    api_key: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "base_url", _validate_base_url(self.base_url))
        if not self.model.strip():
            raise ValueError(f"{_ENV_NAMES['model']} is required")
        object.__setattr__(self, "model", self.model.strip())
        if self.api_key_env and not _ENV_NAME.fullmatch(self.api_key_env):
            raise ValueError(f"{_ENV_NAMES['api_key_env']} must name an environment variable")
        if self.timeout_seconds <= 0 or self.timeout_seconds > 600:
            raise ValueError(f"{_ENV_NAMES['timeout']} must be greater than 0 and at most 600")
        if self.max_tokens < 1 or self.max_tokens > 1_000_000:
            raise ValueError(f"{_ENV_NAMES['max_tokens']} must be between 1 and 1000000")
        if self.retries < 0 or self.retries > 5:
            raise ValueError(f"{_ENV_NAMES['retries']} must be between 0 and 5")
        if not isinstance(self.is_local, bool):
            raise ValueError(f"{_ENV_NAMES['is_local']} must be true or false")

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> OpenAICompatibleConfig:
        source = os.environ if environ is None else environ
        timeout = source.get(_ENV_NAMES["timeout"], "").strip() or "60"
        max_tokens = source.get(_ENV_NAMES["max_tokens"], "").strip() or "1024"
        retries = source.get(_ENV_NAMES["retries"], "").strip() or "1"
        api_key_env = source.get(_ENV_NAMES["api_key_env"], "").strip() or _DEFAULT_API_KEY_ENV
        return cls(
            base_url=_required(source, "base_url"),
            model=_required(source, "model"),
            api_key_env=api_key_env,
            timeout_seconds=_bounded_float(timeout, _ENV_NAMES["timeout"], 0, 600),
            max_tokens=_bounded_int(max_tokens, _ENV_NAMES["max_tokens"], 1, 1_000_000),
            retries=_bounded_int(retries, _ENV_NAMES["retries"], 0, 5),
            is_local=_parse_local(_required(source, "is_local")),
            stream_enabled=False,
            json_mode_enabled=False,
        )

    @property
    def chat_completions_url(self) -> str:
        return chat_completions_url(self.base_url)


@dataclass(frozen=True)
class ModelCallProfile:
    enable_thinking: bool
    max_tokens: int
    timeout_seconds: float
    json_mode: bool


JSON_CALL = ModelCallProfile(enable_thinking=False, max_tokens=256, timeout_seconds=60, json_mode=True)
# 36 个要点的目录 JSON 大约 700 字。256 会把 nodes 截成空数组，抽取和偏离仍用 JSON_CALL。
# 三张清单（需求 / 评分 / 废标）一块约 600～900 字 JSON，256 会截断。
EXTRACT_CALL = ModelCallProfile(enable_thinking=False, max_tokens=3200, timeout_seconds=120, json_mode=True)
TREE_CALL = ModelCallProfile(enable_thinking=False, max_tokens=8192, timeout_seconds=420, json_mode=True)
SKELETON_CALL = ModelCallProfile(enable_thinking=False, max_tokens=4096, timeout_seconds=420, json_mode=True)
SECTION_CALL = ModelCallProfile(enable_thinking=False, max_tokens=2048, timeout_seconds=120, json_mode=False)
# 按章节权重分档（真机实测 max_tokens=1200 把 21/30 节在 1600~1850 字拦腰截断）：
# 高分核心节 4096、普通支撑节 2048（默认）、简明承诺节 1200。
SECTION_CORE_CALL = ModelCallProfile(enable_thinking=False, max_tokens=4096, timeout_seconds=180, json_mode=False)
SECTION_BRIEF_CALL = ModelCallProfile(enable_thinking=False, max_tokens=1200, timeout_seconds=90, json_mode=False)


def chat_payload(config: OpenAICompatibleConfig, instruction: str, content: str, *,
                 stream: bool, profile: ModelCallProfile | None, json_mode: bool) -> tuple[dict[str, Any], float]:
    if profile is None:
        max_tokens = config.max_tokens
        timeout = config.timeout_seconds
    else:
        max_tokens = profile.max_tokens
        timeout = profile.timeout_seconds
    payload: dict[str, Any] = {
        "model": config.model,
        "messages": [
            {"role": "system", "content": instruction},
            {"role": "user", "content": content},
        ],
        "max_tokens": max_tokens,
        "stream": stream,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    if profile is not None and profile.enable_thinking is False:
        payload["think"] = False
        payload["chat_template_kwargs"] = {"enable_thinking": False}
    return payload, timeout


def _accepts_profile(fn: Callable[..., Any]) -> bool:
    try:
        parameters = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return False
    if "profile" in parameters:
        return True
    return any(item.kind is inspect.Parameter.VAR_KEYWORD for item in parameters.values())


def call_with_profile(fn: Callable[..., Any], /, *args: Any, profile: ModelCallProfile | None = None, **kwargs: Any) -> Any:
    if profile is not None and _accepts_profile(fn):
        return fn(*args, profile=profile, **kwargs)
    return fn(*args, **kwargs)


def _audit_profiled(profile: ModelCallProfile | None, kind: str, record: dict[str, Any], *, secrets: tuple[str, ...] = ()) -> None:
    if profile is SECTION_CALL and "label" not in record:
        record = {**record, "label": "SECTION"}
    _audit_model_io(kind, record, secrets=secrets)


class OpenAICompatibleModelProvider:
    """OpenAI 兼容 chat completions。支持从环境变量或配置快照动态组装请求参数。"""

    name = "openai-compatible"
    is_real_model = True

    def __init__(self, config: OpenAICompatibleConfig, *, transport: httpx.BaseTransport | None = None,
                 environ: Mapping[str, str] | None = None):
        self._config = config
        self.is_local = config.is_local
        self.stream_enabled = config.stream_enabled
        self.json_mode_enabled = config.json_mode_enabled
        self.model = config.model
        self.base_url = config.base_url
        self.timeout_seconds = config.timeout_seconds
        self.max_tokens = config.max_tokens
        self._transport = transport
        self._environ = environ
        self.last_finish_reason = ""
        self.last_completion_tokens: int | None = None
        self.last_output_chars = 0

    def suggest(self, instruction: str, content: str, *, profile: ModelCallProfile | None = None) -> str:
        if self.is_local and is_public_model_url(self.base_url):
            raise ModelCallError("本地部署已打开，公网地址不会接收正文。")
        if not isinstance(instruction, str) or not isinstance(content, str):
            raise ModelCallError("instruction and content must be strings")
        attempts = self._config.retries + 1
        last_error: ModelCallError | None = None
        for attempt in range(attempts):
            try:
                return self._once(instruction, content, profile)
            except RetryableModelError as error:
                last_error = error
                if attempt + 1 < attempts and self._transport is None:
                    time.sleep(min(3.0, 1.5 * (attempt + 1)))
        raise ModelCallError(f"openai-compatible model call failed ({last_error})") from last_error

    def _api_key(self) -> str:
        if self._config.api_key is not None:
            return self._config.api_key
        source = os.environ if self._environ is None else self._environ
        return source.get(self._config.api_key_env, "").strip() if self._config.api_key_env else ""

    def _once(self, instruction: str, content: str, profile: ModelCallProfile | None = None) -> str:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        api_key = self._api_key()
        if api_key:
            headers["Authorization"] = "Bearer " + api_key
        json_mode = self._config.json_mode_enabled if profile is None else profile.json_mode
        payload, timeout = chat_payload(
            self._config, instruction, content, stream=self._config.stream_enabled,
            profile=profile, json_mode=json_mode,
        )
        url = self._config.chat_completions_url
        _audit_profiled(profile, "request", {
            "url": url,
            "model": self._config.model,
            "max_tokens": payload["max_tokens"],
            "stream": payload["stream"],
            "system_chars": len(instruction or ""),
            "user_chars": len(content or ""),
            "system": instruction,
            "user": content,
        }, secrets=(api_key,))
        try:
            with httpx.Client(transport=self._transport, timeout=timeout,
                              follow_redirects=False, trust_env=False) as client:
                response = client.post(url, headers=headers, json=payload)
        except httpx.TimeoutException as exc:
            _audit_profiled(profile, "error", {"url": url, "error": "timeout"})
            raise RetryableModelError(f"timeout: {type(exc).__name__}") from None
        except httpx.TransportError as exc:
            _audit_profiled(profile, "error", {"url": url, "error": "transport", "detail": type(exc).__name__})
            raise RetryableModelError(f"transport: {type(exc).__name__}") from None
        raw_body = response.text or ""
        record: dict[str, Any] = {
            "url": url,
            "status": response.status_code,
            "body_chars": len(raw_body),
            "body": raw_body[:200000],
        }
        if len(raw_body) > 200000:
            record["truncated"] = True
        assistant: str | None = None
        parse_error: ModelCallError | None = None
        body_json: Any = None
        if response.status_code == 200:
            try:
                body_json = response.json()
                self.last_finish_reason = _finish_reason_from_body(body_json)
                self.last_completion_tokens = _completion_tokens_from_body(body_json)
            except ValueError:
                self.last_finish_reason = ""
                self.last_completion_tokens = None
            try:
                assistant = _assistant_text(response)
            except ModelCallError as exc:
                parse_error = exc
        if parse_error is not None:
            record.pop("body", None)
            record["error"] = type(parse_error).__name__
        if assistant is not None and _UPSTREAM_ERROR.match(assistant):
            record.pop("body", None)
            record["error"] = "upstream_error"
        if assistant is not None and not _UPSTREAM_ERROR.match(assistant):
            record["assistant"] = assistant
            record["assistant_chars"] = len(assistant)
            self.last_output_chars = len(assistant)
        else:
            self.last_output_chars = 0
        if self.last_finish_reason:
            record["finish_reason"] = self.last_finish_reason
        if self.last_completion_tokens is not None:
            record["completion_tokens"] = self.last_completion_tokens
        _audit_profiled(profile, "response", record, secrets=(api_key,))
        if response.status_code in _RETRYABLE_STATUS:
            raise RetryableModelError(f"HTTP {response.status_code}")
        if response.status_code != 200:
            raise ModelCallError(f"HTTP {response.status_code}")
        if parse_error is not None:
            raise parse_error
        text = assistant or ""
        raise_upstream_error(text)
        _refuse_reflected_credential(text, api_key)
        return text

    def stream_suggest(self, instruction: str, content: str, *, on_delta: Callable[[str], None],
                       cancel: Any = None, profile: ModelCallProfile | None = None) -> str:
        """流式调用：每收到一段文字就交给 on_delta；cancel（threading.Event）置位即停止并抛 ModelCancelled。
        接口不支持流式时（返回普通 JSON）整段交给 on_delta 一次。"""
        attempts = self._config.retries + 1
        last_error: ModelCallError | None = None
        for attempt in range(attempts):
            emitted = [False]

            def relay(text: str) -> None:
                emitted[0] = True
                on_delta(text)
            try:
                return self._stream_once(instruction, content, relay, cancel, profile)
            except RetryableModelError as error:
                if emitted[0]:
                    raise ModelCallError("openai-compatible stream broke after partial output") from error
                last_error = error
                if attempt + 1 < attempts and self._transport is None:
                    time.sleep(min(3.0, 1.5 * (attempt + 1)))
        raise ModelCallError(f"openai-compatible model call failed ({last_error})") from last_error

    def _stream_once(self, instruction: str, content: str, on_delta: Callable[[str], None], cancel: Any,
                     profile: ModelCallProfile | None = None) -> str:
        headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
        api_key = self._api_key()
        if api_key:
            headers["Authorization"] = "Bearer " + api_key
        json_mode = False if profile is None else profile.json_mode
        payload, timeout = chat_payload(
            self._config, instruction, content, stream=True, profile=profile, json_mode=json_mode,
        )
        url = self._config.chat_completions_url
        _audit_profiled(profile, "request", {
            "url": url,
            "model": self._config.model,
            "max_tokens": payload["max_tokens"],
            "stream": True,
            "system_chars": len(instruction or ""),
            "user_chars": len(content or ""),
            "system": instruction,
            "user": content,
        }, secrets=(api_key,))
        # Hold only a possible credential prefix across SSE chunks; no
        # prefix of the configured API key can escape before a full match
        # has been excluded. Other text remains streaming.
        guarded_delta, flush_delta = _credential_guard(on_delta, api_key)
        collected: list[str] = []
        reasoning_collected: list[str] = []
        pending_error: list[str] = []
        last_raw, skipped_last, doubled = [None], [False], [False]

        def record_response(status: int, assistant: str | None = None) -> None:
            record: dict[str, Any] = {"url": url, "status": status}
            if assistant is not None:
                if _UPSTREAM_ERROR.match(assistant):
                    record["error"] = "upstream_error"
                else:
                    record["assistant"] = assistant
                    record["assistant_chars"] = len(assistant)
            if self.last_finish_reason:
                record["finish_reason"] = self.last_finish_reason
            _audit_profiled(profile, "response", record, secrets=(api_key,))

        try:
            with httpx.Client(transport=self._transport, timeout=timeout,
                              follow_redirects=False, trust_env=False) as client:
                with client.stream("POST", url, headers=headers, json=payload) as response:
                    if response.status_code in _RETRYABLE_STATUS:
                        record_response(response.status_code)
                        raise RetryableModelError(f"HTTP {response.status_code}")
                    if response.status_code != 200:
                        record_response(response.status_code)
                        raise ModelCallError(f"HTTP {response.status_code}")
                    if "text/event-stream" not in response.headers.get("content-type", ""):
                        response.read()
                        try:
                            self.last_finish_reason = _finish_reason_from_body(response.json())
                        except ValueError:
                            self.last_finish_reason = ""
                        try:
                            text = _assistant_text(response)
                        except ModelCallError as exc:
                            _audit_profiled(profile, "response", {"url": url, "status": response.status_code,
                                                                  "error": type(exc).__name__}, secrets=(api_key,))
                            raise
                        record_response(response.status_code, text)
                        raise_upstream_error(text)
                        _refuse_reflected_credential(text, api_key)
                        guarded_delta(text)
                        flush_delta()
                        return text
                    for line in response.iter_lines():
                        if cancel is not None and cancel.is_set():
                            raise ModelCancelled("cancelled")
                        line = line.strip()
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            break
                        try:
                            chunk = json.loads(data)
                        except ValueError:
                            continue
                        choices = chunk.get("choices") if isinstance(chunk, dict) else None
                        if not (isinstance(choices, list) and choices and isinstance(choices[0], dict)):
                            continue
                        if choices[0].get("finish_reason"):
                            self.last_finish_reason = str(choices[0].get("finish_reason") or "")
                        delta = choices[0].get("delta") or {}
                        if not isinstance(delta, dict):
                            continue
                        for key in ("reasoning_content", "reasoning"):
                            thought = delta.get(key)
                            if isinstance(thought, str) and thought:
                                reasoning_collected.append(thought)
                        piece = delta.get("content")
                        if not isinstance(piece, str) or not piece:
                            continue
                        # 实测 RAGFlow 转发 Gemini 时每块连发两次：头一次出现较长（≥4 字）的连续重复块即认定为“双发”流，
                        # 之后与上一块相同的块只算一次；短块（如“哈”）连续出现可能是正文，判定前不丢
                        if piece == last_raw[0] and not skipped_last[0] and (doubled[0] or len(piece) >= 4):
                            doubled[0], skipped_last[0] = True, True
                            continue
                        last_raw[0], skipped_last[0] = piece, False
                        so_far = "".join(collected)
                        if so_far and len(piece) > len(so_far) and piece.startswith(so_far):
                            piece = piece[len(so_far):]  # 本块是到目前为止的全文，只取新增部分
                        if not so_far:
                            # 开头可能是夹带的上游错误“**ERROR**: …”：能对上这个前缀就先攒着不推给页面，
                            # 整段都是错误时在流结束后按失败处理；一旦对不上就当正文照常推送
                            candidate = "".join(pending_error) + piece
                            head = candidate.lstrip()
                            if head.startswith(_ERROR_MARK) or (head and _ERROR_MARK.startswith(head)):
                                pending_error[:] = [candidate]
                                continue
                            pending_error.clear()
                            piece = candidate
                        collected.append(piece)
                        guarded_delta(piece)
        except httpx.TimeoutException as exc:
            _audit_profiled(profile, "error", {"url": url, "error": "timeout"})
            raise RetryableModelError(f"timeout: {type(exc).__name__}") from None
        except httpx.TransportError as exc:
            _audit_profiled(profile, "error", {"url": url, "error": "transport", "detail": type(exc).__name__})
            raise RetryableModelError(f"transport: {type(exc).__name__}") from None
        if pending_error:
            text = "".join(pending_error)
            record_response(200, text)
            raise_upstream_error(text)  # 以“**ERROR**”开头必然抛出；只差前缀的短文本（如“**”）当正文
            _refuse_reflected_credential(text, api_key)
            guarded_delta(text)
            flush_delta()
            return text
        text = _prefer_assistant_body("".join(collected), "".join(reasoning_collected))
        if not text.strip():
            # 实测：上游限流时 RAGFlow 流式只回一个空的结束块；按上游暂时不可用处理，可改用备用模型
            record_response(200, text)
            raise RetryableModelError("empty stream")
        _refuse_reflected_credential(text, api_key)
        if not collected and text:
            guarded_delta(text)
        flush_delta()
        record_response(200, text)
        return text


_ERROR_MARK = "**ERROR**"
_UPSTREAM_ERROR = re.compile(r"^\s*\*\*ERROR\*\*\s*:?(.*)", re.S)


def _refuse_reflected_credential(text: str, secret: str) -> None:
    if len(secret) >= 8 and secret in text:
        raise ModelCallError("upstream response contains credential")


def _credential_guard(on_delta: Callable[[str], None], secret: str) -> tuple[Callable[[str], None], Callable[[], None]]:
    if len(secret) < 8:
        return on_delta, lambda: None
    pending = ""

    def guarded(piece: str) -> None:
        nonlocal pending
        pending += piece
        _refuse_reflected_credential(pending, secret)
        hold = next((n for n in range(min(len(pending), len(secret) - 1), 0, -1)
                     if pending.endswith(secret[:n])), 0)
        ready = pending[:-hold] if hold else pending
        pending = pending[-hold:] if hold else ""
        if ready:
            on_delta(ready)

    def flush() -> None:
        nonlocal pending
        if pending:
            on_delta(pending)
            pending = ""

    return guarded, flush


def raise_upstream_error(text: str) -> None:
    """HTTP 200 里夹带的上游错误：限流与 5xx 归为可降级失败，其他报错直接失败；不能当作模型正文。"""
    match = _UPSTREAM_ERROR.match(text or "")
    if not match:
        return
    detail = match.group(1).strip()
    code = re.search(r"\b(429|5\d\d)\b", detail)
    if code or re.search(r"quota|rate.?limit|overloaded|unavailable|timeout", detail, re.I):
        raise RetryableModelError(f"HTTP {code.group(1)}" if code else "upstream unavailable")
    raise ModelCallError("upstream error")


def _jsonish_payload(text: str) -> str | None:
    """从 thinking 长文里抠出最后一段顶层 JSON（对象或数组）。

    只认能解析的完整值，丢掉嵌套在对象里的数组、数组里的对象。
    thinking 前文常有举例 `{...}`，目录 JSON 是文末数组，所以同级里取最后一段。
    """
    raw = (text or "").strip()
    if not raw:
        return None
    if "```" in raw:
        fenced = raw.split("```", 2)[1]
        raw = fenced[4:] if fenced.startswith("json") else fenced
        raw = raw.strip()
    decoder = json.JSONDecoder()
    found: list[tuple[int, int, str]] = []
    index = 0
    while index < len(raw):
        if raw[index] not in "{[":
            index += 1
            continue
        try:
            obj, end = decoder.raw_decode(raw, index)
        except json.JSONDecodeError:
            index += 1
            continue
        if isinstance(obj, (dict, list)):
            found.append((index, end, raw[index:end]))
        index = end if end > index else index + 1
    if not found:
        return None
    top = [
        (start, end, slice_)
        for start, end, slice_ in found
        if not any(other_start < start and end <= other_end
                   for other_start, other_end, _ in found
                   if (other_start, other_end) != (start, end))
    ]
    if not top:
        return None
    top.sort(key=lambda item: item[0])
    return top[-1][2]


def _prefer_assistant_body(content: str, reasoning: str) -> str:
    """优先正式 content；content 空时用 reasoning 里的 JSON 或全文。thinking 模型常见只吐 reasoning。"""
    if (content or "").strip():
        return content
    thought = (reasoning or "").strip()
    if not thought:
        return ""
    payload = _jsonish_payload(thought)
    return payload or thought


def _delta_text(delta: dict, key: str) -> str:
    value = delta.get(key)
    return value if isinstance(value, str) else ""


def _sse_assistant_body(raw_text: str) -> str:
    content_parts: list[str] = []
    reasoning_parts: list[str] = []
    for line in (raw_text or "").splitlines():
        line = line.strip()
        if not line or not line.startswith("data:"):
            continue
        chunk_str = line[5:].strip()
        if chunk_str == "[DONE]":
            break
        try:
            chunk = json.loads(chunk_str)
        except Exception:
            continue
        choices = chunk.get("choices") if isinstance(chunk, dict) else None
        if not (isinstance(choices, list) and choices and isinstance(choices[0], dict)):
            continue
        delta = choices[0].get("delta") or {}
        if not isinstance(delta, dict):
            continue
        piece = _delta_text(delta, "content")
        if piece:
            content_parts.append(piece)
        for key in ("reasoning_content", "reasoning"):
            thought = _delta_text(delta, key)
            if thought:
                reasoning_parts.append(thought)
    return _prefer_assistant_body("".join(content_parts), "".join(reasoning_parts))


def _finish_reason_from_body(body: Any) -> str:
    choices = body.get("choices") if isinstance(body, dict) else None
    if isinstance(choices, list) and choices and isinstance(choices[0], dict):
        return str(choices[0].get("finish_reason") or "")
    return ""


def _completion_tokens_from_body(body: Any) -> int | None:
    usage = body.get("usage") if isinstance(body, dict) else None
    if not isinstance(usage, dict):
        return None
    try:
        value = int(usage.get("completion_tokens"))
    except (TypeError, ValueError):
        return None
    return value if value >= 0 else None


def _message_assistant_body(message: dict) -> str:
    content = message.get("content") if isinstance(message.get("content"), str) else ""
    reasoning = ""
    for key in ("reasoning_content", "reasoning"):
        value = message.get(key)
        if isinstance(value, str) and value.strip():
            reasoning = value
            break
    return _prefer_assistant_body(content, reasoning)


def _assistant_text(response: httpx.Response) -> str:
    content_type = response.headers.get("content-type", "")
    raw_text = response.text
    if "text/event-stream" in content_type or raw_text.startswith("data:"):
        text = _sse_assistant_body(raw_text)
        if text.strip():
            return text
    try:
        body = response.json()
    except ValueError:
        raise ModelCallError("malformed JSON") from None
    if not isinstance(body, dict):
        raise ModelCallError("malformed JSON")
    if "choices" not in body and body.get("code") not in (None, 0) and isinstance(body.get("message"), str):
        # RAGFlow 的错误包（HTTP 200 + {"code":…, "message":…}），如模型名不存在：属配置错误，不降级
        # Do not expose the provider's arbitrary text (or a string error code)
        # in a user-facing failure / SSE / audit entry.  Preserve numeric
        # business code to distinguish configuration from transport failure.
        code = body.get("code")
        safe_code = str(code) if type(code) is int and -999999 <= code <= 999999 else "unknown"
        # RAGFlow code 101 with an absent llm_id is an established operator
        # configuration diagnostic. Emit a fixed reason without the id or
        # any other text present in the envelope.
        message = body["message"].lower()
        suffix = ": configured model doesn't exist" if code == 101 and "llm_id" in message and "doesn't exist" in message else ""
        raise ModelCallError(f"upstream error {safe_code}{suffix}")
    choices = body.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise ModelCallError("missing assistant content")
    message = choices[0].get("message")
    if not isinstance(message, dict):
        raise ModelCallError("missing assistant content")
    text = _message_assistant_body(message)
    if not text.strip():
        raise ModelCallError("missing assistant content")
    return text


def openai_provider_from_environment(environ: Mapping[str, str] | None = None,
                                     transport: httpx.BaseTransport | None = None) -> OpenAICompatibleModelProvider | None:
    """仅在 ICG_MODEL_PROVIDER=openai-compatible 时构造真实适配器。未设置或 demo 返回 None，由调用方保留演示实现。"""
    source = os.environ if environ is None else environ
    selector = source.get(_ENV_NAMES["provider"], "").strip().lower()
    if selector in {"", "demo"}:
        return None
    if selector != "openai-compatible":
        raise ValueError(f"{_ENV_NAMES['provider']} must be demo or openai-compatible")
    return OpenAICompatibleModelProvider(OpenAICompatibleConfig.from_env(source), transport=transport, environ=source)
