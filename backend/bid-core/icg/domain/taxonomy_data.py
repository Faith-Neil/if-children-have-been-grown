# 为什么有这个文件：统一加载 taxonomy/*.json 纯数据词表（产品族映射、章节路由、通用技术词）。
# 它解决什么问题：检索路由、query 净化与消费层净化共用一份数据源，代码里不出现品牌判定或行业分支。
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

_TAXONOMY_DIR = Path(__file__).resolve().parents[1] / "taxonomy"


@lru_cache(maxsize=None)
def _load(name: str) -> dict[str, Any]:
    path = _TAXONOMY_DIR / name
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def product_family_data() -> dict[str, Any]:
    """产品族数据：families{key:{label,generic,terms[]}} + scrub 净化规则。"""
    return _load("product_family.json")


def family_terms() -> dict[str, list[str]]:
    """{family_key: [term, ...]}（大小写不敏感的匹配在调用侧处理）。"""
    fams = product_family_data().get("families") or {}
    return {str(k): [str(t) for t in (v or {}).get("terms") or []] for k, v in fams.items()}


def family_generic_label(family: str) -> str:
    fam = (product_family_data().get("families") or {}).get(family) or {}
    return str(fam.get("generic") or fam.get("label") or family)


def term_to_family(term: str) -> str:
    """命中 taxonomy 词表的词返回其产品族键；未登记返回 ""。"""
    needle = str(term or "").strip().lower()
    if len(needle) < 2:
        return ""
    for family, terms in family_terms().items():
        for item in terms:
            if item.lower() == needle:
                return family
    return ""


def product_terms_index() -> dict[str, str]:
    """{产品/品牌词（小写）: family}，供消费层净化逐词判定。"""
    index: dict[str, str] = {}
    for family, terms in family_terms().items():
        for term in terms:
            index[term.lower()] = family
    scrub_tools = (product_family_data().get("scrub") or {}).get("dedicated_tool_terms") or {}
    for term, family in scrub_tools.items():
        index.setdefault(str(term).lower(), str(family))
    return index


def families_for_terms(terms: list[str]) -> set[str]:
    """本标 tech_route 词 → 产品族集合（词表登记的命中，未登记词不判族）。"""
    families: set[str] = set()
    index = product_terms_index()
    for term in terms or []:
        text = str(term or "").strip().lower()
        if not text:
            continue
        if text in index:
            families.add(index[text])
            continue
        for word, family in index.items():
            if len(word) >= 3 and (word in text or text in word):
                families.add(family)
                break
    return families


def certification_patterns() -> list[str]:
    return [str(p) for p in (product_family_data().get("scrub") or {}).get("certification_patterns") or []]


def error_code_patterns() -> list[dict[str, str]]:
    return [dict(p) for p in (product_family_data().get("scrub") or {}).get("error_code_patterns") or [] if isinstance(p, dict)]


def dedicated_tool_terms() -> dict[str, str]:
    raw = (product_family_data().get("scrub") or {}).get("dedicated_tool_terms") or {}
    return {str(k): str(v) for k, v in raw.items()}


def tech_vocab_anchors() -> list[str]:
    return [str(w) for w in (_load("tech_vocab.json").get("anchors") or []) if str(w).strip()]


def rag_routes() -> dict[str, Any]:
    return _load("rag_routes.json")


def route_for(section_type: str) -> dict[str, Any]:
    routes = rag_routes().get("routes") or {}
    return dict(routes.get(str(section_type or "")) or routes.get("default") or {})


def route_settings() -> dict[str, float]:
    raw = rag_routes().get("settings") or {}
    def num(key: str, default: float) -> float:
        try:
            return float(raw.get(key, default))
        except (TypeError, ValueError):
            return default
    return {
        "short_chunk_chars": num("short_chunk_chars", 200),
        "short_chunk_penalty": num("short_chunk_penalty", 0.6),
        "history_min_share": num("history_min_share", 0.5),
        "fault_cases_max_share": num("fault_cases_max_share", 0.2),
        "same_industry_boost": num("same_industry_boost", 1.3),
        "benchmark_boost": num("benchmark_boost", 1.5),
    }


def route_allows_fault_cases(section_type: str) -> bool:
    """故障案例库只进路由权重 >0 的节类型（不再看要点文本）。"""
    try:
        return float(route_for(section_type).get("fault_cases") or 0) > 0
    except (TypeError, ValueError):
        return False


def legal_terms_data() -> dict[str, Any]:
    """Evidence Gate 法律词表与百分比判定上下文（legal_terms.json）。"""
    return _load("legal_terms.json")


def t3_legal_terms() -> list[str]:
    return [str(t) for t in legal_terms_data().get("t3_legal_terms") or [] if str(t).strip()]


def monitoring_context_terms() -> list[str]:
    """常规工程监控告警上下文指标词——邻近的百分比是阈值写法，不是承诺口径。"""
    return [str(t) for t in legal_terms_data().get("monitoring_context_terms") or [] if str(t).strip()]


def commitment_percent_contexts() -> list[str]:
    """承诺性/战绩性百分比语境词——这类百分比必须可追溯。"""
    return [str(t) for t in legal_terms_data().get("commitment_percent_contexts") or [] if str(t).strip()]
