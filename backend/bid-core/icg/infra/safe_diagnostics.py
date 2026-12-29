"""Safe technical diagnostics, separate from authenticated business evidence.

Never render an arbitrary exception or its source line to an operator log. Retain
the exception type, chained causes and frame addresses for source-level debugging.
Request and model credentials may be reflected by an upstream failure: redact
known values and explicitly labelled credentials in error projections only.
"""
from __future__ import annotations

import logging
import re
import traceback
from collections.abc import Mapping, Sequence
from typing import Any

_REDACTED = "[redacted]"
_CREDENTIAL_KEY = re.compile(
    r"^(?:authorization|proxy[_-]?authorization|access[_-]?token|refresh[_-]?token|"
    r"session[_-]?token|lease[_-]?token|api[_-]?key|secret[_-]?key|password|cookie|set[_-]?cookie)$",
    re.I,
)
_BEARER = re.compile(r"(?i)(\bbearer\s+)[A-Za-z0-9_.~+/=-]+")
_ASSIGNMENT = re.compile(
    r"""(?ix)(\b(?:authorization|access[_-]?token|refresh[_-]?token|session[_-]?token|"""
    r"""lease[_-]?token|api[_-]?key|secret[_-]?key|password)\b["']?\s*[:=]\s*["']?)"""
    r"""([^\s,"';&}\[\]]+)"""
)


def redact_text(text: str, secrets: Sequence[str] = ()) -> str:
    # Real access/lease tokens and keys are long. Do not replace ordinary short
    # words used by legacy synthetic implementations as credentials.
    for secret in sorted({item for item in secrets if isinstance(item, str) and len(item) >= 8}, key=len, reverse=True):
        text = text.replace(secret, _REDACTED)
    text = _BEARER.sub(lambda m: m.group(1) + _REDACTED, text)
    return _ASSIGNMENT.sub(lambda m: m.group(1) + _REDACTED, text)


def redact_error(value: Any, secrets: Sequence[str] = ()) -> Any:
    """Project existing error detail, without changing ordinary business fields."""
    if isinstance(value, str):
        return redact_text(value, secrets)
    if isinstance(value, Mapping):
        return {
            redact_text(str(key), secrets): _REDACTED if _CREDENTIAL_KEY.fullmatch(str(key))
            else redact_error(item, secrets)
            for key, item in value.items()
        }
    if isinstance(value, (tuple, list)):
        return [redact_error(item, secrets) for item in value]
    return value


def safe_exception(exc: BaseException) -> str:
    """Preserve types and source addresses, not attacker-controlled messages."""
    records: list[str] = []
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen and len(records) < 4:
        seen.add(id(current))
        frames = traceback.extract_tb(current.__traceback__)[-8:]
        # Only module filename, function and line number; source text and locals
        # could contain secrets, customer evidence or untrusted input.
        where = " <- ".join(f"{frame.filename.rsplit('/', 1)[-1].rsplit(chr(92), 1)[-1]}:{frame.lineno}:{frame.name}"
                            for frame in reversed(frames))
        records.append(type(current).__name__ + (f" at {where}" if where else ""))
        current = current.__cause__ or (None if current.__suppress_context__ else current.__context__)
    return " caused by ".join(records)


class SafeServerLogFilter(logging.Filter):
    """Uvicorn may log an exception after sending the response headers.

    Access logging also includes arbitrary request query strings or unmatched
    path components. Preserve the HTTP method/status and hide raw target.
    """
    def __init__(self, *, access: bool = False) -> None:
        super().__init__()
        self.access = access

    def filter(self, record: logging.LogRecord) -> bool:
        if self.access and isinstance(record.args, tuple) and len(record.args) == 5:
            address, method, _target, version, status = record.args
            record.args = (address, method, "<request-target>", version, status)
        if record.exc_info and record.exc_info[1] is not None:
            record.msg = "%s: %s"
            record.args = ("server exception", safe_exception(record.exc_info[1]))
            record.exc_info = None
            record.exc_text = None
            record.stack_info = None
        return True


def install_safe_server_logging() -> None:
    for name, access in (("uvicorn.access", True), ("uvicorn.error", False)):
        logger = logging.getLogger(name)
        if not any(isinstance(item, SafeServerLogFilter) for item in logger.filters):
            logger.addFilter(SafeServerLogFilter(access=access))
