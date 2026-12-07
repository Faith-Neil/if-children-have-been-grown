# 为什么有这个文件：知识库片段进 Prompt 前的匿名化、句柄分配与正文回链。
# 它解决什么问题：模型可见知识库文件名/历史甲方会造成串标泄露；正文又必须把可用材料引用回真实片段 ID。
from __future__ import annotations

import copy
import re
from typing import Any

GENERIC_DELIVERABLE_TITLES = frozenset({
    "系统运维手册", "运维手册", "操作手册", "用户手册", "应急预案", "技术方案", "实施方案", "服务方案",
    "运维方案", "巡检报告", "服务报告", "验收报告", "培训方案", "保障方案",
})
_DESENSITIZED_PLACEHOLDERS = ("相关机构", "某甲方", "[某甲方]", "某单位", "某客户", "某公司", "××公司", "XX公司")
DESENSITIZED_PLACEHOLDERS = _DESENSITIZED_PLACEHOLDERS

_VERSION_SUFFIX = re.compile(r"(?:\s*|[_\-\s])[vV]?\d+(?:\.\d+){0,3}(?:\s*版)?$")
_DATE_SUFFIX = re.compile(r"(?:19|20)\d{2}(?:年\d{1,2}月\d{0,2}日?|[-/.]\d{1,2}(?:[-/.]\d{1,2})?)?$")
_PAREN_SUFFIX = re.compile(r"[（(][^）)]{1,40}[）)]$")
_HANDLE_RE = re.compile(r"【(参考实践|故障处置参考|同类服务参考)\s*(\d+)】")


def _base_title(filename: str) -> str:
    value = str(filename or "").strip().replace("\\", "/").rsplit("/", 1)[-1]
    value = re.sub(r"\.(?:docx?|pdf|xlsx?|pptx?|txt|md)$", "", value, flags=re.IGNORECASE).strip()
    return value


def doc_title_variants(filename: str) -> list[str]:
    """返回有泄露识别价值的资料标题变体；通用交付物短名不算泄露证据。"""
    raw = _base_title(filename)
    if not raw:
        return []
    normalized = raw
    for pattern in (_PAREN_SUFFIX, _DATE_SUFFIX, _VERSION_SUFFIX):
        normalized = pattern.sub("", normalized).strip(" _-—")
    compact = re.sub(r"[\s_\-—]+", "", normalized)
    generic_compact = re.sub(r"[\s_\-—]+", "", raw)
    if generic_compact in GENERIC_DELIVERABLE_TITLES or compact in GENERIC_DELIVERABLE_TITLES:
        return []
    specific = len(compact) >= 8 or bool(_VERSION_SUFFIX.search(raw) or _PAREN_SUFFIX.search(raw))
    if not specific:
        return []
    variants: list[str] = []
    for item in (raw, normalized, compact):
        clean = str(item or "").strip()
        if len(clean) >= 4 and clean not in variants:
            variants.append(clean)
    return variants


def scrub_names(text: str, names: list[str] | tuple[str, ...] | set[str]) -> str:
    """删除外项目专名并做保守语法修复；严禁替换成“相关机构/某甲方”。"""
    out = str(text or "")
    for name in sorted({str(n or "").strip() for n in names or [] if str(n or "").strip()}, key=len, reverse=True):
        out = out.replace(name, "")
    out = re.sub(r"([，、；：])\s*(?=[，。；：])", "", out)
    out = re.sub(r"(?<=[，。；：])\s+", "", out)
    out = re.sub(r" {2,}", " ", out)
    out = re.sub(r"(?:参照|参考|借鉴|如)\s*(?=[，。；：])", "", out)
    return out


def _handle_kind(chunk: dict[str, Any]) -> str:
    raw = str(chunk.get("dataset_kind") or "")
    if raw == "fault_cases":
        return "fault_cases"
    if raw == "history" or chunk.get("reference_only"):
        return "history"
    return "materials"


def _handle_label(kind: str, number: int) -> str:
    if kind == "history":
        return f"【参考实践 {number}】"
    if kind == "fault_cases":
        return f"【故障处置参考 {number}】"
    return f"【同类服务参考 {number}】"


def anonymize_selected(selected: dict[str, list[dict]] | list[dict], tender_file_ids: set[str] | None = None) -> tuple[dict[str, list[dict]], dict[str, dict[str, str]]]:
    """按类型分配中文自然句柄，删除知识库标题与已识别外项目名，返回副本和 handle_map。"""
    if isinstance(selected, dict):
        grouped = {str(kind): copy.deepcopy(items or []) for kind, items in selected.items()}
    else:
        grouped = {"materials": copy.deepcopy(selected or [])}
    counters = {"history": 0, "fault_cases": 0, "materials": 0}
    by_document: dict[tuple[str, str], str] = {}
    handle_map: dict[str, dict[str, str]] = {}
    names: list[str] = []
    for items in grouped.values():
        for chunk in items:
            if str(chunk.get("dataset_kind") or "") == "tender":
                continue
            title = str(chunk.get("name") or chunk.get("document_name") or "")
            names.extend(doc_title_variants(title))
    for kind, items in grouped.items():
        if kind == "tender":
            continue
        for chunk in items:
            hkind = _handle_kind(chunk)
            doc_key = (hkind, str(chunk.get("document_id") or chunk.get("name") or chunk.get("chunk_id") or chunk.get("id") or len(items)))
            handle = by_document.get(doc_key)
            if not handle:
                counters[hkind] += 1
                handle = _handle_label(hkind, counters[hkind])
                by_document[doc_key] = handle
                source_id = str(chunk.get("chunk_id") or chunk.get("id") or chunk.get("document_id") or "")
                handle_map[handle] = {
                    "source_id": source_id,
                    "document_id": str(chunk.get("document_id") or ""),
                    "kind": hkind,
                    "name": str(chunk.get("name") or "")[:120],
                }
            content = scrub_names(str(chunk.get("content") or chunk.get("text") or ""), names)
            content = re.sub(r"[ \t]+", " ", content).strip()
            chunk["content"] = content
            chunk["anon_handle"] = handle
            chunk.pop("name", None)
            chunk.pop("document_name", None)
    return grouped, handle_map


def relink_handles(text: str, handle_map: dict[str, dict[str, str]]) -> str:
    """把 Prompt 匿名句柄回链为内部引用；历史参考只允许借鉴，不落正式引用。"""
    out = str(text or "")
    def replace(match: re.Match) -> str:
        label, number = match.group(1), match.group(2)
        handle = f"【{label} {number}】"
        item = (handle_map or {}).get(handle) or {}
        source_id = str(item.get("source_id") or "").strip()
        kind = str(item.get("kind") or "")
        if source_id and kind != "history":
            return f"[片:{source_id}]"
        return ""
    out = _HANDLE_RE.sub(replace, out)
    out = re.sub(r"\s+([，。；：、])", r"\1", out)
    out = re.sub(r"([，。；：、])\s*", r"\1", out)
    out = re.sub(r"(?:参照|参考|借鉴|如)\s*(?=[，。；：])", "", out)
    return out


def known_kb_titles(workflow: dict | None) -> list[str]:
    """从知识库消费审计/台账提取已使用资料标题，供泄露核验动态判定。"""
    wf = workflow or {}
    names: list[str] = []
    ledger = wf.get("rag_usage_ledger") or wf.get("rag_injection_usage") or {}
    for item in ((ledger.get("chunks") or {}) if isinstance(ledger, dict) else {}).values():
        if isinstance(item, dict):
            names.extend(doc_title_variants(str(item.get("name") or "")))
    for row in wf.get("technical_rag_audit") or []:
        if not isinstance(row, dict):
            continue
        for item in row.get("injected") or []:
            if isinstance(item, dict):
                names.extend(doc_title_variants(str(item.get("name") or "")))
        for item in (row.get("handles") or {}).values():
            if isinstance(item, dict):
                names.extend(doc_title_variants(str(item.get("name") or "")))
    out: list[str] = []
    for name in names:
        if name not in out:
            out.append(name)
    return sorted(out, key=len, reverse=True)
