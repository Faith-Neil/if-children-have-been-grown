# 为什么有这个文件：用通用行业词表识别本标行业并剥离知识库片段里的异行业专属句。
# 它解决什么问题：跨行业材料可复用运维机制，但不得把医疗/能源/制造等外行业业务语境移植进本标。
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def industry_lexicon() -> dict[str, tuple[str, ...]]:
    path = Path(__file__).resolve().parents[1] / "taxonomy" / "industry_lexicon.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    return {str(k): tuple(str(x) for x in v if str(x).strip()) for k, v in data.items()}


def _tender_text(workflow: dict | None) -> str:
    parts: list[str] = []
    for record in ((workflow or {}).get("files") or {}).values():
        if not isinstance(record, dict) or record.get("file_role") not in (None, "tender", "tech_spec"):
            continue
        for page in record.get("pages") or []:
            parts.append(str(page.get("text") if isinstance(page, dict) else page or ""))
    return "\n".join(parts)


def text_domains(text: str) -> dict[str, int]:
    value = str(text or "")
    out = {}
    for domain, terms in industry_lexicon().items():
        hits = sum(value.count(term) for term in terms)
        if hits:
            out[domain] = hits
    return out


def project_profile(workflow: dict | None) -> dict:
    corpus = _tender_text(workflow)
    counts = text_domains(corpus)
    counts.pop("generic_it", None)
    if not counts:
        return {"industry": "generic", "confidence": 0.0, "hits": [], "corpus": corpus}
    industry, hits = max(counts.items(), key=lambda item: item[1])
    total = sum(counts.values()) or 1
    return {"industry": industry, "confidence": hits / total, "hits": [industry], "corpus": corpus}


def _covered_by_native(text: str, term: str, native: set[str]) -> bool:
    """短语级命中（ISSUE-083 PR-2 S12）：外行词的每一处出现都被本域/通用 IT
    更长短语完整覆盖时不算跨行业证据——IT 运维「备件库存」覆盖零售词「库存」。"""
    body = str(text or "")
    hits = [match.start() for match in re.finditer(re.escape(term), body)]
    if not hits:
        return True
    for phrase in native:
        if len(phrase) <= len(term) or term not in phrase:
            continue
        for match in re.finditer(re.escape(phrase), body):
            hits = [pos for pos in hits if not (match.start() <= pos < match.end())]
    return not hits


def foreign_domain_terms(text: str, profile: dict | None) -> list[str]:
    prof = profile or {}
    own = str(prof.get("industry") or "generic")
    corpus = str(prof.get("corpus") or "")
    lexicon = industry_lexicon()
    # 本行业词与通用 IT 词（如「工单」「调度」在 IT 运维与制造/能源词典中均有收录）
    # 绝不构成跨行业残留——先按词排除，再逐域比对。
    native: set[str] = set(lexicon.get("generic_it") or ()) | set(lexicon.get(own) or ())
    foreign: list[str] = []
    for domain, terms in lexicon.items():
        if domain in (own, "generic_it"):
            continue
        for term in terms:
            if term in native:
                continue
            if term in str(text or "") and term not in corpus and term not in foreign:
                if _covered_by_native(text, term, native):
                    continue
                foreign.append(term)
    return sorted(foreign, key=len, reverse=True)


def strip_foreign_domain(content: str, profile: dict | None) -> dict:
    """逐句剥离异行业专属语境；返回清洗后文本、剥离句和判定。"""
    text = str(content or "")
    removed_terms: list[str] = []
    stripped: list[str] = []
    kept: list[str] = []
    for sentence in re.split(r"(?<=[。；;])|\n+", text):
        terms = foreign_domain_terms(sentence, profile)
        if terms:
            stripped.append(sentence.strip())
            for term in terms:
                if term not in removed_terms:
                    removed_terms.append(term)
        elif sentence.strip():
            kept.append(sentence.strip())
    cleaned = "。".join(kept)
    if cleaned and not cleaned.endswith(("。", "；", ";")):
        cleaned += "。"
    compact = len(re.sub(r"[\s\W_]+", "", cleaned))
    original = max(1, len(re.sub(r"[\s\W_]+", "", text)))
    decision = "cross_domain" if removed_terms and (compact < 60 or compact / original < 0.4) else "used"
    return {"content": cleaned if removed_terms else text, "stripped": stripped, "removed_terms": removed_terms, "decision": decision}
