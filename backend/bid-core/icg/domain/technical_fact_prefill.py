# 为什么有这个文件：从本标招标文件/技术规范书确定性预填技术栈、SLA 与服务模式。
# 它解决什么问题：模型读标首批占位句会锁死事实表，且合同模板中的条件驻场句容易被误当成本项目承诺。
from __future__ import annotations

import re
from typing import Any

# 通用运维技术栈词表；键为规范化名称，值为别名。只用于识别，不含任何项目业务事实。
STACK_VOCAB: dict[str, tuple[str, ...]] = {
    "AIX": ("AIX",), "CentOS": ("CentOS",), "RHEL": ("RHEL", "Red Hat Enterprise Linux"),
    "Linux": ("Linux",), "Windows Server": ("Windows Server",), "麒麟": ("银河麒麟", "麒麟"),
    "统信": ("统信UOS", "统信"), "SUSE": ("SUSE",), "Ubuntu": ("Ubuntu",),
    "Oracle": ("Oracle", "甲骨文"), "DB2": ("DB2",), "MySQL": ("MySQL",),
    "PostgreSQL": ("PostgreSQL",), "SQL Server": ("SQL Server",), "达梦": ("达梦", "DM"),
    "人大金仓": ("人大金仓", "Kingbase"), "OceanBase": ("OceanBase",), "GaussDB": ("GaussDB",),
    "Redis": ("Redis",), "MongoDB": ("MongoDB",),
    "WebSphere": ("WebSphere",), "WebLogic": ("WebLogic",), "Tomcat": ("Tomcat",),
    "JBoss": ("JBoss",), "Nginx": ("Nginx",), "Kafka": ("Kafka",), "RabbitMQ": ("RabbitMQ",),
    "TongWeb": ("TongWeb",), "Apusic": ("Apusic",),
    "IBM Power": ("IBM Power", "IBM小机", "IBM 小机"), "VMware": ("VMware",), "虚拟机": ("虚拟机",),
}

_ALIASES: list[tuple[str, str]] = sorted(
    ((alias, canonical) for canonical, aliases in STACK_VOCAB.items() for alias in aliases),
    key=lambda item: len(item[0]), reverse=True,
)
# 中文/字母边界不能用 \b；这里显式排除前导 ASCII 字母数字，允许产品名与版本粘连（DB210.1）。
# 右侧同样要求 ASCII 边界，避免把 DMZ、OracleLinux 这类更长英文词切成技术栈别名。
# 字母版本后缀只对 Oracle 等明确使用该命名法的产品开放，且必须紧贴数字；PostgreSQL/MySQL 不适用。
_LETTER_SUFFIX_PRODUCTS = {"Oracle"}


def _alias_stack_pattern(alias: str, canonical: str) -> re.Pattern:
    version = r"\d+(?:\.\d+)*"
    if canonical in _LETTER_SUFFIX_PRODUCTS:
        version += r"(?:[cCgGiI])?"
    return re.compile(
        r"(?<![A-Za-z0-9])" + re.escape(alias) + r"([ \t]*" + version + r")?(?![A-Za-z0-9])",
        re.IGNORECASE,
    )


_ALIAS_PATTERNS: list[tuple[str, str, re.Pattern]] = [
    (alias, canonical, _alias_stack_pattern(alias, canonical)) for alias, canonical in _ALIASES
]
_CONDITIONAL_CLAUSE = re.compile(r"未要求驻场|不含本条|(?:如|若)(?:需|要求)驻场|(?:适用于|仅限)[^。；]{0,12}标段|视(?:情况|需要)")
_SLA_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:分钟|小时)\s*内?\s*(?:到达|到场|响应|赶到)")


def _pages(workflow: dict | None) -> list[str]:
    files = (workflow or {}).get("files") or {}
    records = files.values() if isinstance(files, dict) else files
    out: list[str] = []
    for record in records:
        if not isinstance(record, dict) or record.get("file_role") not in ("tender", "tech_spec"):
            continue
        for page in record.get("pages") or []:
            if isinstance(page, dict):
                text = str(page.get("text") or "")
            else:
                text = str(page or "")
            if text.strip():
                out.append(text)
    return out


def _canonical_hit(alias: str, version: str) -> tuple[str, str]:
    canonical = next((canon for item, canon in _ALIASES if item.lower() == alias.lower()), alias)
    canonical = STACK_VOCAB.get(canonical, (canonical,))[0] if canonical in STACK_VOCAB else canonical
    for canon, aliases in STACK_VOCAB.items():
        if alias in aliases or alias.lower() in tuple(x.lower() for x in aliases):
            canonical = canon
            break
    clean_version = re.sub(r"\s+", "", version or "")
    if clean_version.lower().endswith(("c", "g", "i")):
        clean_version = clean_version[:-1] + clean_version[-1].lower()
    return canonical, clean_version


def find_stack_term_matches(text: str) -> list[tuple[str, str, int, int]]:
    """返回 `(规范化词, 原文片段, start, end)`；长别名优先并跳过重叠命中。"""
    accepted: list[tuple[str, str, int, int]] = []
    occupied: list[tuple[int, int]] = []
    for alias, _canonical, pattern in _ALIAS_PATTERNS:
        for match in pattern.finditer(str(text or "")):
            start, end = match.span()
            if any(start < used_end and end > used_start for used_start, used_end in occupied):
                continue
            canonical, version = _canonical_hit(alias, match.group(1) or "")
            token = canonical + (" " + version if version else "")
            accepted.append((token, match.group(0), start, end))
            occupied.append((start, end))
    accepted.sort(key=lambda item: item[2])
    return accepted


def find_stack_terms(text: str) -> list[str]:
    """从任意文本识别规范化技术栈词；保留版本号，按首次出现顺序去重。"""
    found: list[str] = []
    for token, _raw, _start, _end in find_stack_term_matches(text):
        if token not in found:
            found.append(token)
    return found


def extract_tech_stack(workflow: dict | None) -> list[str]:
    tokens: list[str] = []
    for page in _pages(workflow):
        for token in find_stack_terms(page):
            if token not in tokens:
                tokens.append(token)
            if len(tokens) >= 12:
                return tokens
    return tokens


def _sentences(text: str) -> list[str]:
    pieces = re.split(r"(?<=[。；;])|\n+", str(text or ""))
    return [piece.strip() for piece in pieces if piece.strip()]


def extract_service_profile(workflow: dict | None) -> dict[str, str]:
    """抽取 SLA 与服务模式原文短句；合同模板里的条件排除句只进审计，绝不当承诺。"""
    wf = workflow if isinstance(workflow, dict) else {}
    audit = wf.setdefault("fact_prefill_audit", {}) if isinstance(wf, dict) else {}
    skipped = audit.setdefault("skipped_conditional", [])
    sla = ""
    modes: list[str] = []
    for page in _pages(wf):
        for sentence in _sentences(page):
            if len(sentence) > 160:
                sentence = sentence[:160]
            if _CONDITIONAL_CLAUSE.search(sentence):
                item = sentence[:60]
                if item not in skipped and len(skipped) < 5:
                    skipped.append(item)
                continue
            if not sla and _SLA_RE.search(sentence):
                sla = sentence[:60]
            mode = ("7×24" in sentence and "远程" in sentence) or "临时现场" in sentence or "驻场" in sentence
            if mode and sentence not in modes and len(modes) < 3:
                modes.append(sentence[:80])
    return {"sla_response": sla, "service_mode_snippets": "；".join(modes[:3])}
