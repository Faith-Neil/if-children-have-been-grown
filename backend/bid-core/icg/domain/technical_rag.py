# 为什么有这个文件：技术分册节生成先查本标切片，再查公司 history 与 materials，并留下可审计记录。
# 它解决什么问题：检索词只用节标题，禁止把招标原文写进 query，禁止把招标页写进公司库，禁止缺库静默假成功。
# 含外项目专名的历史命中在截断前降权。history_hits 仍按检索条数计。Prompt 里的 history 只留最高分 3 条，每条正文最多 400 字。

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import is_dataclass, replace
import inspect
import re
from typing import Any
from icg.domain.text_normalization import collapse_cjk_spaces

from icg.domain.knowledge_base import MATERIAL_SUBKINDS, dataset_full_name, read_index
from icg.domain.technical_tender_index import retrieve_tender
from icg.domain.writing_knowledge_prompt import (
    format_retrieved_knowledge_prompt_lines,
    history_foreign_names,
    retrieved_chunk_dataset_kind,
)


# 子串切除型停用词：只放程序性套话与不会在领域词内嵌的多字词；「服务/项目/方案」这类会嵌进
# 「服务器/服务台/项目名称」的短词严禁子串切除，改由 _GENERIC_LONE_TERMS 精确匹配剔除。
_SEARCH_STOPWORDS = {
    "甲方", "乙方", "招标人", "投标人", "采购人", "本项目", "涉及", "相关", "根据", "进行", "提供",
    "提出", "开展", "制定", "按照", "建立", "确保", "满足", "要求", "服务内容", "技术服务方案",
    "实施步骤", "操作流程", "招标", "投标", "文件", "不超过", "不低于", "以内", "以上", "以下",
}
_HIGH_SIGNAL_TERM = re.compile(r"(?i)(?:IBM|AIX|Power|Oracle|SQL|MySQL|WebLogic|WebSphere|Tomcat|SLA|ITSS|ISO|RAC|CentOS|Linux|Redis|7×24|7\*24|5\*8|\d+(?:\.\d+)?小时|\d+(?:\.\d+)?分钟|[A-Za-z][A-Za-z0-9+._-]{1,})")
# 连接字不做单字切分（会把「涉及/以及」这类词切碎产生残片），只按标点与空白分段。
_SPLIT_RE = re.compile(r"[\s，,。；;：:、/／|｜（）()\[\]【】]+")


# 碎片卫生：停用词中间切除后，碎片两端残留的虚字/连接字迭代修剪（如「每年对」修剪为频率词后剔除、
# 「次健康巡检」→「健康巡检」）；泛化单词单独成词只增噪声，按精确匹配剔除（不做子串切除，
# 避免误伤「系统巡检」这类复合词）。
_PIECE_EDGE_TRIM_TAIL = "对和与及或并按向在将其于之的为每"
_PIECE_EDGE_TRIM_HEAD = "对把从向将且各其凡均本次"
_GENERIC_LONE_TERMS = {
    "设备", "系统", "服务", "工作", "内容", "管理", "项目", "要求", "情况", "方面",
    "方式", "过程", "结果", "其他", "部分", "水平", "能力", "措施", "方案", "每年", "每月",
    "每周", "每日", "每季度", "年度", "月度",
}


def _trim_keyword_piece(piece: str) -> str:
    text = piece
    while len(text) > 2 and text[-1] in _PIECE_EDGE_TRIM_TAIL:
        text = text[:-1]
    while len(text) > 2 and text[0] in _PIECE_EDGE_TRIM_HEAD:
        text = text[1:]
    return text


def extract_search_keywords(text: str, *, max_terms: int = 8) -> list[str]:
    """抽取检索关键词：保留英文/SLA/型号与完整中文技术短语，去除程序性套话，绝不按字数截断词条。"""
    text = collapse_cjk_spaces(text)
    terms: list[str] = []
    stops = {w.lower() for w in _SEARCH_STOPWORDS}
    for part in _SPLIT_RE.split(str(text or "")):
        phrase = re.sub(r"^[★\s、．（）()]+", "", part or "").strip()
        for token in _HIGH_SIGNAL_TERM.findall(phrase):
            if token.lower() not in stops and token not in terms:
                terms.append(token)
        # 数字+度量词组先剥离（高信号正则已单独捕获 N小时/N分钟/5*8 等），避免「小时现场值守」这类度量残片。
        phrase = re.sub(r"\d+(?:\.\d+)?\s*(?:小时|分钟|次|天|日|周|个月|季度|月|年)", " ", phrase)
        for item in re.findall(r"[\u4e00-\u9fff]{2,}", phrase):
            cleaned = item
            for stop in sorted((w for w in _SEARCH_STOPWORDS if re.search(r"[\u4e00-\u9fff]", w)), key=len, reverse=True):
                cleaned = cleaned.replace(stop, " ")
            for piece in re.split(r"\s+", cleaned):
                piece = _trim_keyword_piece(piece)
                if len(piece) >= 2 and piece not in _GENERIC_LONE_TERMS and piece not in _SEARCH_STOPWORDS and piece not in terms:
                    terms.append(piece)
    out: list[str] = []
    seen: set[str] = set()
    for term in terms:
        key = term.lower()
        if key not in seen:
            seen.add(key)
            out.append(term)
        if len(out) >= max_terms:
            break
    return out


def _join_query_terms(title: str, points: list[str] | None = None, *, limit: int = 60) -> str:
    terms: list[str] = []
    for term in extract_search_keywords(title, max_terms=5):
        if term not in terms:
            terms.append(term)
    for point in points or []:
        for term in extract_search_keywords(point, max_terms=4):
            if term not in terms:
                terms.append(term)
    query = ""
    for term in terms:
        candidate = f"{query} {term}".strip()
        if query and len(candidate) > limit:
            break
        query = candidate
    return query or str(title or "").strip()[:limit]


def clean_query_points(points: list[str] | None) -> tuple[list[str], list[dict[str, str]]]:
    """检索要点净化（ISSUE-083 §3.4/S8）：资格/商务/格式条款丢弃，评分行剥离分值只留评分项。"""
    from icg.domain.technical_query_plan import clean_retrieval_points
    return clean_retrieval_points(points)


def section_query(title: str, row: dict | None = None, *, task: dict | None = None,
                  requirements: list[dict] | None = None, points: list[str] | None = None) -> str:
    """用标题与挂载要点生成去噪检索词；招标原文整句不进入 query。"""
    del row, task, requirements
    kept, _dropped = clean_query_points(list(points or []))
    return _join_query_terms(title, kept[:3])


def _title_query(title: str) -> str:
    return _join_query_terms(title)


def _chunk_text(item: Any) -> str:
    return str((item.get("content") if isinstance(item, dict) else getattr(item, "content", "")) or "")


def is_toc_chunk(text: str) -> bool:
    lines = [line.strip() for line in str(text or "").splitlines() if line.strip()]
    if not lines:
        return False
    toc_line = re.compile(r"(?:\t\d+\s*$|\.{4,}\s*\d+\s*$|…{2,}\s*\d+\s*$)")
    hits = sum(1 for line in lines if toc_line.search(line))
    if hits >= 2 or hits / len(lines) >= 0.4:
        return True
    joined = "\n".join(lines[:20])
    return len(re.findall(r"第[一二三四五六七八九十0-9]+[章节]\s*\S+", joined)) >= 2 and ("目录" in joined[:80] or hits >= 1)


def is_heading_stub(text: str) -> bool:
    """识别目录标题壳；短但有实际证据/措施内容的切片不能误删。"""
    effective = re.sub(r"\s+", "", str(text or "").strip())
    if not effective or len(effective) >= 45:
        return False
    numbered = bool(re.match(r"^(?:第?[一二三四五六七八九十0-9]+[章节、.．]?|\d+(?:\.\d+)*[、.．]?)[一-鿿A-Za-z0-9]+$", effective))
    generic_heading = bool(re.search(r"(?:概述|概览|介绍|说明|目标|范围|原则|架构|方案|流程)$", effective)) and not re.search(r"[。；;，,]", effective)
    return numbered or generic_heading


def dedupe_similar_chunks(chunks: list[dict]) -> list[dict]:
    seen: set[str] = set()
    kept: list[dict] = []
    for chunk in chunks or []:
        raw_signature = re.sub(r"\s+", "", str((chunk or {}).get("content") or ""))[:160]
        signature = f"{retrieved_chunk_dataset_kind(chunk)}:{raw_signature}" if raw_signature else ""
        if signature and signature in seen:
            continue
        if signature:
            seen.add(signature)
        kept.append(chunk)
    return kept


def rerank_chunks_by_query(chunks: list[dict], query: str) -> list[dict]:
    keywords = [term.lower() for term in extract_search_keywords(query, max_terms=8)]
    boiler = ("甲方应向乙方提供", "招标代理机构", "项目采购流程")
    ranked: list[tuple[int, dict]] = []
    for index, chunk in enumerate(chunks or []):
        blob = f"{chunk.get('name') or ''} {chunk.get('content') or ''}".lower()
        overlap = sum(1 for term in keywords if term and term in blob)
        score = float(chunk.get("score") or 0) + min(0.15, 0.15 * overlap / max(1, len(keywords)))
        if any(term in blob for term in boiler):
            score -= 0.30
        item = dict(chunk)
        item["score"] = round(max(0.0, score), 4)
        ranked.append((index, item))
    ranked.sort(key=lambda pair: (-float(pair[1].get("score") or 0), pair[0]))
    return [item for _, item in ranked]

def dataset_presence(state: Any, company_id: str, workflow: dict | None = None) -> dict[str, Any]:
    """Read only the tenant's local index. Local counts do not establish remote health.

    status / doc_count remain legacy local-registration hints for old clients.
    The observation makes the boundary explicit; never infer remote emptiness,
    parse health, or accessible chunks from an unsynchronized local registry.
    """
    from datetime import datetime, timezone
    index = read_index(state, company_id) if state is not None else {}
    datasets = index.get("datasets") or {}
    files = index.get("files") or {}
    observed_at = datetime.now(timezone.utc).isoformat()

    def observation(kinds: set[str], configured: bool) -> dict[str, Any]:
        # Evidence/snippet entries use separate search kinds, not company file routes.
        rows = [entry for entry in files.values()
                if isinstance(entry, dict) and str(entry.get("dataset_kind") or "") in kinds
                and entry.get("company_id", company_id) == company_id]
        synced = [row for row in rows if row.get("status") == "synced"]
        searchable = [row for row in synced if row.get("document_id") and row.get("enabled", True)
                      and (datasets.get(str(row.get("dataset_kind") or "")) or {}).get("dataset_id")]
        local_state = (
            "mapping_missing" if not configured else
            "local_no_records" if not rows else
            "local_no_searchable_documents" if not searchable else "local_searchable_records"
        )
        return {
            "source": "local_registry", "observed_at": observed_at,
            "local_state": local_state,
            "local_count": len(rows), "local_synced_count": len(synced),
            "local_searchable_count": len({str(row["document_id"]) for row in searchable}),
            "local_failed_count": sum(row.get("status") == "failed" for row in rows),
            "local_disabled_count": sum(not row.get("enabled", True) for row in rows),
            "local_pending_count": sum(row.get("status") not in ("synced", "failed") for row in rows),
            # No live probe was performed. Null is unknown, never a measured zero.
            "remote_status": "unverified", "remote_count": None, "active_chunk_count": None,
        }

    def dataset_state(kind: str) -> dict[str, Any]:
        configured = bool((datasets.get(kind) or {}).get("dataset_id"))
        obs = observation({kind}, configured)
        count = obs["local_count"] - obs["local_failed_count"]
        status = "missing" if not configured else ("ok" if count > 0 else "empty")
        return {"name": dataset_full_name(company_id, kind), "configured": configured,
                "doc_count": count, "status": status, "observation": obs}

    history_name = dataset_full_name(company_id, "history")
    material_name = dataset_full_name(company_id, "materials")
    history_state = dataset_state("history")
    history_ok = history_state["configured"]
    subkind_states = {k: dataset_state(k) for k in MATERIAL_SUBKINDS}
    subkinds_configured = [k for k in MATERIAL_SUBKINDS if subkind_states[k]["configured"]]
    own_material = dataset_state("materials")
    material_ok = bool(own_material["configured"] or subkinds_configured)
    material_observation = observation({"materials", *subkinds_configured}, material_ok)
    material_count = material_observation["local_count"] - material_observation["local_failed_count"]
    material_status = "missing" if not material_ok else ("ok" if material_count > 0 else "empty")
    missing = []
    if not history_ok:
        missing.append(history_name)
    if not material_ok:
        missing.append(material_name)
    tender = (workflow or {}).get("tender_index") if isinstance(workflow, dict) else None
    tender = tender if isinstance(tender, dict) else {}
    chunks = tender.get("chunks") if isinstance(tender.get("chunks"), list) else []
    count = tender.get("chunk_count")
    if not isinstance(count, int) or isinstance(count, bool):
        count = len(chunks)
    tender_ok = bool(tender.get("dataset_id") or count or chunks)
    datasets_status = {"history": history_state["status"], "materials": material_status}
    datasets_status.update({k: subkind_states[k]["status"] for k in MATERIAL_SUBKINDS})
    datasets_status["tender"] = "ok" if tender_ok else "missing"
    return {
        "history": history_state,
        "material": {"name": material_name, "configured": material_ok,
                     "doc_count": material_count, "status": material_status,
                     "observation": material_observation},
        "subkinds": subkind_states,
        "tender": {
            "name": str(tender.get("dataset_name") or ""),
            "configured": tender_ok,
            "backend": str(tender.get("backend") or ""),
            "status": datasets_status["tender"],
            "doc_count": count,
        },
        "datasets_status": datasets_status,
        "dataset_observations": {"history": history_state["observation"],
                                 "materials": own_material["observation"],
                                 **{k: v["observation"] for k, v in subkind_states.items()}},
        "status_source": "local_registry",
        "missing": missing,
        "ready": not missing,
    }


def _kb_search_supports_meta(kb: Any) -> bool:
    search_fn = getattr(kb, "search", None)
    if not callable(search_fn):
        return False
    try:
        params = inspect.signature(search_fn).parameters
        return "metadata_condition" in params or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
    except (TypeError, ValueError):
        return False


# 本机 RAGFlow v1.0 /datasets/{id}/retrieval 的 metadata_condition 协议算子全集
_ALLOWED_META_OPS = {
    "is", "not is", "contains", "not contains", "in", "not in",
    "start with", "end with", "empty", "not empty",
}
_MODEL_PREFIX_RE = re.compile(r"(?i)^\s*(?:model|机型|型号)[-:_：\s]*")
_MODEL_META_KEYS = ("model", "product_model")
_DOC_TYPE_BY_SUBKIND = {"products": "product_spec", "manuals": "manual", "fault_cases": "fault_case"}


def _sanitize_metadata_condition(cond: Any) -> dict[str, Any] | None:
    """严格收敛为 RAGFlow v1.0 metadata_condition 协议结构：{logic: and|or, conditions:[{name,comparison_operator,value}]}；非法结构返回 None。"""
    if not isinstance(cond, dict):
        return None
    raw_conditions = cond.get("conditions")
    if not isinstance(raw_conditions, list) or not raw_conditions:
        return None
    logic = str(cond.get("logic") or "and").strip().lower()
    if logic not in ("and", "or"):
        logic = "and"
    kept: list[dict[str, str]] = []
    for item in raw_conditions:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        op = str(item.get("comparison_operator") or "contains").strip().lower()
        if op not in _ALLOWED_META_OPS:
            op = "contains"
        if op in ("empty", "not empty"):
            kept.append({"name": name, "comparison_operator": op, "value": ""})
            continue
        value = str(item.get("value") or "").strip()
        if not value:
            continue
        kept.append({"name": name, "comparison_operator": op, "value": value[:64]})
    if not kept:
        return None
    return {"logic": logic, "conditions": kept[:6]}


def _model_variants(value: str) -> list[str]:
    """型号写法差异（X800 / Model-X800 / X 800 / X-800）生成检索变体，防止 contains 精确匹配空窗。"""
    raw = str(value or "").strip()
    if not raw:
        return []
    variants = [raw]
    stripped = _MODEL_PREFIX_RE.sub("", raw).strip()
    if stripped and stripped != raw:
        variants.append(stripped)
    base = stripped or raw
    for alt in (base.replace("-", ""), base.replace("-", " "), base.replace(" ", "-"), base.replace(" ", "")):
        if alt and alt not in variants:
            variants.append(alt)
    return variants[:4]


def _metadata_fallback_ladder(cond: dict[str, Any] | None, kind_key: str) -> list[dict[str, Any] | None]:
    """零命中逐级放宽：型号写法变体 OR → 仅 doc_type 级过滤 → 不过滤。
    history 的排他条件（排除 not_reusable / buyer_requirement）是安全底线，永不做放宽重试。"""
    clean = _sanitize_metadata_condition(cond)
    if clean is None or kind_key == "history":
        return [clean]
    ladder: list[dict[str, Any] | None] = [clean]
    doc_type = _DOC_TYPE_BY_SUBKIND.get(kind_key)
    model_items = [c for c in clean["conditions"] if c["name"] in _MODEL_META_KEYS]
    if model_items:
        expanded = [
            {"name": c["name"], "comparison_operator": "is", "value": v}
            for c in model_items for v in _model_variants(c["value"])
        ]
        variant_cond: dict[str, Any] | None = (
            {"logic": "or", "conditions": expanded[:6]} if expanded else None
        )
        if variant_cond and variant_cond != clean:
            ladder.append(variant_cond)
    if doc_type:
        ladder.append({
            "logic": "and",
            "conditions": [{"name": "doc_type", "comparison_operator": "is", "value": doc_type}],
        })
    ladder.append(None)
    return ladder


def _local_registry(kb: Any, company_id: str) -> dict | None:
    repo = getattr(kb, "repository", None)
    if repo is None or not hasattr(repo, "read"):
        return None
    return dataset_presence(repo.read(), company_id)


def _configured_material_subkinds(registry: dict | None) -> list[str]:
    subkinds = (registry or {}).get("subkinds") or {}
    active = [k for k in MATERIAL_SUBKINDS if (subkinds.get(k) or {}).get("configured")]
    material = ((registry or {}).get("dataset_observations") or {}).get("materials") or {}
    if active and material.get("local_state") != "mapping_missing":
        active.append("materials")
    return active


def _route_reason_state(reason: str, *, raw_hits: int = 0) -> tuple[str, str, str]:
    """Map known search outcomes; do not persist arbitrary messages or claim remote counts."""
    reason = str(reason or "").strip()
    if reason == "knowledge base has no synced documents":
        return "local_no_synced_documents", "empty", reason
    if reason == "RAGFlow is not configured":
        return "configuration_missing", "error", reason
    if reason == "query is empty":
        return "query_empty", "error", reason
    if reason == "tenant mismatch":
        return "access_denied", "error", reason
    if reason == "stale document_id detected; knowledge base entries marked for resync":
        return "stale_document_ids", "error", reason
    if raw_hits or reason == "zero usable hits":
        return "no_eligible_hits", "filtered_empty", "no eligible hits"
    if reason == "zero hits":
        return "no_retrieval_hits", "empty", reason
    if reason in ("", "empty"):
        return "unclassified_empty", "empty", "empty result without retrieval evidence"
    return "unclassified_failure", "error", "unclassified search failure"


def _route_exception_state(exc: Exception) -> tuple[str, str]:
    # RAGFlow business messages can contain query/customer text or credentials; only
    # the exception type and numeric protocol code are suitable for this audit.
    from icg.infra.ragflow_client import (
        RagflowBusinessError, RagflowTimeoutError, RagflowConnectionError, RagflowResponseError,
    )
    name = type(exc).__name__
    status_code = getattr(exc, "status_code", None)
    if status_code is None:
        status_code = getattr(getattr(exc, "response", None), "status_code", None)
    if isinstance(exc, (RagflowTimeoutError, TimeoutError)) or "Timeout" in name:
        return "retrieval_timeout", name
    if isinstance(status_code, int) and not isinstance(status_code, bool):
        code = f"{name}: HTTP {status_code}"
        if status_code in (401, 403):
            return "retrieval_access_denied", code
        if status_code == 404:
            # 404 alone cannot distinguish route mismatch, unknown ID, or hidden ACL.
            return "retrieval_not_found", code
        return "retrieval_http_error", code
    if isinstance(exc, RagflowBusinessError):
        return "retrieval_business_error", f"{name}: code {exc.code}"
    if isinstance(exc, RagflowConnectionError):
        return "retrieval_connection_error", name
    if isinstance(exc, RagflowResponseError):
        return "retrieval_response_error", name
    return "retrieval_error", name


def _call_kb_search(
    kb: Any,
    company_id: str,
    query: str,
    *,
    limit: int,
    kinds: set[str],
    metadata_condition: dict[str, Any] | None = None,
    max_chunks_per_doc: int = 2,
    post_filter: Any = None,
) -> tuple[list[Any], str]:
    if not _kb_search_supports_meta(kb):
        hits, why = kb.search(company_id, query, limit=limit, kinds=kinds)
        return (post_filter(hits) if post_filter and hits else hits), why
    kind_key = next(iter(kinds), "")
    # 逐级放宽阶梯：精确型号 → 型号写法变体 → doc_type 级 → 不过滤，避免型号写法细微差异导致子库空窗
    attempts = _metadata_fallback_ladder(metadata_condition, kind_key)
    hits: list[Any] = []
    reason = ""
    for index, cond in enumerate(attempts):
        hits, reason = kb.search(
            company_id,
            query,
            limit=limit,
            kinds=kinds,
            metadata_condition=cond,
            max_chunks_per_doc=max_chunks_per_doc,
        )
        # 阶梯回退以「应用侧过滤后」结果是否为空为准（ISSUE-083 封板 #2）：
        # 严禁看到过滤前原始结果非空就提前终止——例如前 3 条全是异族手册、
        # 第 4 条才是本标产品族时，必须继续放宽阶梯让合格手册浮现。
        kept = post_filter(hits) if post_filter and hits else hits
        state, _status, _safe_reason = _route_reason_state(reason)
        # Widening metadata cannot fix local index/configuration/permission failures.
        if kept or index == len(attempts) - 1 or state in {
            "local_no_synced_documents", "configuration_missing", "query_empty",
            "access_denied", "stale_document_ids", "unclassified_failure",
        }:
            return kept, reason
    return hits, reason


def _filter_history_hits(hits: list[Any]) -> tuple[list[Any], int]:
    """历史标书排他（not_reusable / buyer_requirement）在应用侧确定性执行。

    真机实测 RAGFlow 1.0 的 not is 负向过滤行为不可靠（缺字段文档被误排、命中行为不一致），
    而排他是防串标安全底线，必须可测可控——因此在命中回收后按 meta_fields 精确丢弃，
    不再依赖检索端负向算子。返回 (保留命中, 丢弃条数)。
    """
    kept: list[Any] = []
    dropped = 0
    for hit in hits:
        meta = dict(getattr(hit, "meta_fields", None) or {})
        reusability = str(meta.get("reusability") or "").strip().lower()
        content_role = str(meta.get("content_role") or "").strip().lower()
        if reusability == "not_reusable" or content_role == "buyer_requirement":
            dropped += 1
            continue
        # 最低相关性阈值（ISSUE-063）：相似度为负的命中与本节主题无关（实测 -0.5 档切片
        # 全是无关项目），注入 prompt 只会稀释依据密度并诱发串写，一律丢弃。
        try:
            score = float(getattr(hit, "score", 0) or 0)
        except (TypeError, ValueError):
            score = 0.0
        if score <= 0:
            dropped += 1
            continue
        kept.append(hit)
    def noisy(hit: Any) -> bool:
        text = _chunk_text(hit)
        return bool(text) and (is_toc_chunk(text) or is_heading_stub(text))

    substantive = [hit for hit in kept if not noisy(hit)]
    if substantive:
        dropped += len(kept) - len(substantive)
        kept = substantive
    else:
        strong = [hit for hit in kept if not _chunk_text(hit) or len(re.sub(r"\s+", "", _chunk_text(hit))) >= 20]
        dropped += len(kept) - len(strong)
        kept = strong
    return kept, dropped


def _hit_to_chunk(hit: Any, default_kind: str) -> dict[str, Any]:
    ds_kind = getattr(hit, "dataset_kind", "") or default_kind
    return {
        "id": hit.source_id,
        "name": hit.name,
        "content": hit.content,
        "score": hit.score,
        "dataset_kind": ds_kind,
        "reference_only": bool(getattr(hit, "reference_only", False) or default_kind == "history"),
        "document_id": hit.document_id,
        "chunk_id": (hit.chunk_ids or [""])[0],
        "cite_tag": hit.cite_tag,
        "meta_fields": dict(getattr(hit, "meta_fields", None) or {}),
    }


# 故障案例全局配额：仅路由权重 >0 的节类型检索 fault_cases（ISSUE-083 §3.5/S9：
# 不再用要点文本 haystack 判定，改由 taxonomy/rag_routes.json 按 infer_section_type 决定），
# 其余章节物理上不查，从根上消灭同一案例全书复读（真机「心跳链路 MTU 不一致」重复 40 次）。
def wants_fault_cases(title: str, points: list[str] | None = None, blueprint: dict | None = None,
                      section_type: str | None = None) -> bool:
    del points  # 要点文本不得覆盖小节自身的节类型判定（ISSUE-083 封板：路由误判修复）
    if blueprint and blueprint.get("assigned_cases"):
        return True
    if not section_type:
        from icg.domain.technical_query_plan import section_type_for
        section_type = section_type_for(title, owned_themes=list(
            (blueprint or {}).get("owned_themes") or (blueprint or {}).get("themes") or []))
    from icg.domain.taxonomy_data import route_allows_fault_cases
    return route_allows_fault_cases(section_type)



# 工具型产品简介与这些章节主题明显无关；强制注入只会诱发机械硬塞与夸大部署。
_PRODUCT_INTRO_IRRELEVANT_HINT = (
    "知识产权", "保密", "履约能力", "履约信用", "信用", "类似项目业绩", "项目业绩",
    "人员职责", "人员配置", "团队职责", "服务周期", "退场", "离场", "验收退场",
)
_PRODUCT_INTRO_PATTERN = re.compile(r"产品简介|平台简介|产品说明|运维管理平台|管理平台|监控平台|大模型平台")


def suppress_generic_product_intro(title: str, breadcrumb: str = "", points: list[str] | None = None) -> bool:
    haystack = str(title or "") + " " + str(breadcrumb or "") + " " + " ".join(str(p) for p in (points or []))
    return any(hint in haystack for hint in _PRODUCT_INTRO_IRRELEVANT_HINT)


def is_generic_product_intro_chunk(chunk: dict) -> bool:
    raw_kind = str(chunk.get("dataset_kind") or chunk.get("kind") or "")
    if raw_kind == "products":
        return True
    if raw_kind not in ("materials", "material"):
        return False
    blob = str(chunk.get("name") or "") + "\n" + str(chunk.get("content") or "")
    return bool(_PRODUCT_INTRO_PATTERN.search(blob))

def _family_allowed(hit: Any, families: set[str] | None) -> bool:
    """产品族过滤在应用侧执行（§3.5 封板）：多型号 + 多产品族不得合成同一 AND 下发
    （RAGFlow v1.0 无嵌套条件协议，AND 下型号与产品族互相卡死首轮零命中）。
    未标注 product_family 的存量文档按未知权重保留；已标注且不在本标族内的才剔除。"""
    if not families:
        return True
    meta = dict(getattr(hit, "meta_fields", None) or {})
    fam = str(meta.get("product_family") or "").strip()
    return not fam or fam in families


def _normalize_route_hits(
    hits: list[Any],
    *,
    route_weight: float,
    route: dict[str, Any],
    settings: dict[str, float],
    bid_industry: str,
) -> list[Any]:
    """库内分位归一化（§3.6）：命中按库内排名转 q∈(0,1]，再乘路由权重 ×
    document_type boost × 同行业加成 × 短切片惩罚 × 标杆加成，结果写回 hit.score。"""
    ranked = sorted(hits, key=lambda h: float(getattr(h, "score", 0) or 0), reverse=True)
    total = len(ranked)
    doc_boost = (route.get("boost") or {}).get("document_type") or {}
    short_chars = float(settings.get("short_chunk_chars") or 200)
    short_penalty = float(settings.get("short_chunk_penalty") or 0.6)
    same_industry = float(settings.get("same_industry_boost") or 1.3)
    benchmark_boost = float(settings.get("benchmark_boost") or 1.5)
    out: list[Any] = []
    for index, hit in enumerate(ranked):
        try:
            raw_score = float(getattr(hit, "score", 0) or 0)
        except (TypeError, ValueError):
            raw_score = 0.0
        quantile = (total - index) / total if total else 0.0
        meta = dict(getattr(hit, "meta_fields", None) or {})
        boost = 1.0
        doc_type = str(meta.get("document_type") or meta.get("doc_type") or "").strip()
        try:
            boost *= float(doc_boost.get(doc_type) or 1.0)
        except (TypeError, ValueError):
            pass
        if bid_industry and str(meta.get("industry") or "").strip():
            boost *= same_industry if str(meta.get("industry") or "").strip() == bid_industry else 1.0
        if str(meta.get("quality_tier") or "").strip().lower() == "benchmark":
            boost *= benchmark_boost
        text = _chunk_text(hit)
        if len(re.sub(r"\s+", "", text)) < short_chars:
            boost *= short_penalty
        final = quantile * max(0.0, route_weight) * boost * max(raw_score, 0.01)
        # KnowledgeHit 是 frozen dataclass，用 replace 生成新实例并同步存原始分/分位，
        # 普通 stub 对象（测试 _Hit 等）则直接改写属性。
        if is_dataclass(hit):
            out.append(replace(hit, score=round(final, 6)))
        else:
            hit.score = round(final, 6)
            try:
                hit.raw_score = raw_score
                hit.quantile = round(quantile, 4)
            except Exception:
                pass
            out.append(hit)
    # §3.6：标杆文档（quality_tier=benchmark，人工维护）同节同主题优先入选——
    # 抬到本路归一化最高分之上，仍受消费层 cooldown 与跨节去重约束。
    top_score = max((float(getattr(h, "score", 0) or 0) for h in out), default=0.0)
    if top_score > 0:
        for index, hit in enumerate(out):
            meta = dict(getattr(hit, "meta_fields", None) or {})
            if str(meta.get("quality_tier") or "").strip().lower() != "benchmark":
                continue
            if float(getattr(hit, "score", 0) or 0) >= top_score:
                continue
            bumped = round(top_score * 1.01, 6)
            if is_dataclass(hit):
                out[index] = replace(hit, score=bumped)
            else:
                hit.score = bumped
    return out


def retrieve_dual(
    kb: Any,
    company_id: str,
    query: str,
    *,
    limit: int = 8,
    query_plan: Any = None,
    allow_fault_cases: bool = True,
    history_user_meta: dict[str, str] | None = None,
    workflow: dict | None = None,
    section_type: str = "",
    bid_families: set[str] | None = None,
    bid_industry: str = "",
    product_scope: tuple[set[str], set[str]] | None = None,
) -> tuple[list[dict], dict]:
    """支持四物理库（history + manuals/fault_cases/products）并发检索与两库兼容检索。"""
    audit: dict[str, Any] = {
        "query": query,
        "history_searched": False,
        "material_searched": False,
        "history_hits": 0,
        "material_hits": 0,
        "product_hits": 0,
        "manual_hits": 0,
        "fault_case_hits": 0,
        "skip_reason": "",
        "top": [],
    }
    if kb is None:
        audit["skip_reason"] = "knowledge base unavailable"
        return [], audit

    try:
        registry = _local_registry(kb, company_id)
    except Exception as exc:
        registry = None
        audit["local_registry_error"] = type(exc).__name__
    if registry:
        audit["dataset_observations"] = registry["dataset_observations"]
    subkinds = _configured_material_subkinds(registry)
    routes: list[tuple[str, str, str, dict[str, Any] | None, int, int, float]] = []
    from icg.domain.taxonomy_data import route_for, route_settings
    route = route_for(section_type or "default")
    settings = route_settings()

    def route_weight(kind: str) -> float:
        try:
            return float(route.get(kind) or 0)
        except (TypeError, ValueError):
            return 0.0

    h_query = (query_plan.history_queries[0] if query_plan and query_plan.history_queries else query)
    h_cond = query_plan.history_metadata_condition if query_plan else None
    # history 超额召回：应用侧排他（not_reusable/buyer_requirement）在回收后执行，
    # top_k 放大到 18 防止过滤后归零；过滤后保留前 6 条，Prompt 侧另有预算截断。
    if route_weight("history") > 0:
        routes.append(("history", "history", h_query, h_cond, 18, 2, route_weight("history")))

    if subkinds:
        for sk in subkinds:
            if sk == "materials":
                # 兼容分路（§3.5 封板）：综合 materials 库与子库并存时仍须检索；
                # 权重取 materials 显式配置，缺省沿用 manuals/products 的非零权重。
                weight = route_weight("materials") or route_weight("manuals") or route_weight("products")
                if weight > 0:
                    routes.append(("materials", "materials", query, None, 3, 2, weight))
                continue
            weight = route_weight(sk)
            if weight <= 0:
                continue
            # 产品族不再并入请求条件（多型号+多族同 AND 首轮零命中）：
            # 只下发既有元数据条件，product_family 在召回后应用侧核对（_family_allowed）。
            if sk == "products":
                q = query_plan.product_queries[0] if query_plan and query_plan.product_queries else query
                cond = query_plan.product_metadata_condition if query_plan else None
                routes.append(("products", "products", q, cond, 3, 3, weight))
            elif sk == "manuals":
                q = query_plan.manual_queries[0] if query_plan and query_plan.manual_queries else query
                cond = query_plan.manual_metadata_condition if query_plan else None
                routes.append(("manuals", "manuals", q, cond, 3, 3, weight))
            elif sk == "fault_cases":
                if not allow_fault_cases:
                    continue
                q = query_plan.fault_case_queries[0] if query_plan and query_plan.fault_case_queries else query
                cond = query_plan.fault_metadata_condition if query_plan else None
                routes.append(("fault_cases", "fault_cases", q, cond, 3, 3, weight))
            else:
                weight = route_weight("manuals") or route_weight("products") or 1.0
                routes.append(("materials", "materials", query, None, 3, 2, weight))
    else:
        m_query = (query_plan.manual_queries[0] if query_plan and query_plan.manual_queries else query)
        weight = route_weight("manuals") or 1.0
        routes.append(("materials", "material", m_query, None, max(limit // 2, 4), 3, weight))

    def run_route(spec: tuple[str, str, str, dict[str, Any] | None, int, int, float]):
        kind_key, label, q, cond, k_limit, chunk_cap, weight = spec
        detail: dict[str, Any] = {"route": kind_key, "query": q, "status": "ok", "result_state": "hit",
                                  "raw_hits": 0, "raw_hits_scope": "kb_search_returned_candidates",
                                  "post_filter_hits": 0, "dropped": 0, "top_score": 0.0, "error_detail": "",
                                  "route_weight": weight}
        obs = ((registry or {}).get("dataset_observations") or {}).get(kind_key)
        if obs:
            detail["local_observation"] = obs
        from time import monotonic
        started = monotonic()
        try:
            # 应用侧产品族过滤前置到「回退判定」之前（ISSUE-083 封板 #2）：
            # 启用 _family_allowed 时把候选上限放大到 max(top_k*4, 12)（仍在 RAGFlow 页大小
            # 限制内），先过滤再截断至最终 top_k；元数据回退阶梯必须以过滤后结果是否为空为准，
            # 严禁看到过滤前原始结果非空就提前终止回退。
            fam_filter = bid_families if kind_key in ("manuals", "fault_cases", "products") else None
            search_limit = min(32, max(k_limit * 4, 12)) if fam_filter or product_scope is not None else k_limit
            from icg.domain.technical_rag_consume import _product_rank
            mismatch_ids = set()
            def applicability(hits):
                detail["raw_hits"] = max(detail["raw_hits"], len(hits))
                eligible = [h for h in hits if not fam_filter or _family_allowed(h, fam_filter)]
                if product_scope is not None:
                    target, vocab = product_scope
                    ranked = [(h, _product_rank(_hit_to_chunk(h, kind_key), target, vocab, {})) for h in eligible]
                    mismatch_ids.update(
                        (str(getattr(hit, "document_id", "") or ""), tuple(getattr(hit, "chunk_ids", None) or []),
                         str(getattr(hit, "source_id", "") or ""))
                        for hit, rank in ranked if rank[0] <= 1
                    )
                    detail["product_mismatch_hits"] = len(mismatch_ids)
                    eligible = [h for h, rank in sorted(ranked, key=lambda x: x[1], reverse=True) if rank[0] >= 2]
                return eligible
            post_filter = applicability if fam_filter or product_scope is not None else None

            def fetch(query_text: str, metadata_cond: dict[str, Any] | None) -> tuple[list[Any], str]:
                kept, why = _call_kb_search(
                    kb, company_id, query_text, limit=search_limit, kinds={kind_key},
                    metadata_condition=metadata_cond, max_chunks_per_doc=chunk_cap,
                    post_filter=post_filter,
                )
                if product_scope is not None and len(product_scope[0]) > 1 and kind_key != "history":
                    from icg.domain.technical_rag_consume import _diverse_product_order
                    # Use the same hard eligibility and actual text markers as consumption.
                    paired = [(_hit_to_chunk(h, kind_key), h) for h in kept]
                    by_identity = {id(chunk): h for chunk, h in paired}
                    kept = [by_identity[id(chunk)] for chunk in _diverse_product_order(
                        [chunk for chunk, _h in paired], *product_scope)]
                if len(kept) > k_limit:
                    kept = kept[:k_limit]
                return kept, why

            hits, reason = fetch(q, cond)
            detail["raw_hits"] = max(detail["raw_hits"], len(hits))
            # 意图拆解的子 Query 过窄零命中时，回落本节节标题基础 Query 再召回一次
            state, _status, _safe_reason = _route_reason_state(reason, raw_hits=detail["raw_hits"])
            if not hits and q != query and state in {"no_eligible_hits", "no_retrieval_hits", "unclassified_empty"}:
                hits, reason = fetch(query, cond)
                detail["fallback_query"] = True
                detail["query"] = query
            detail["top_score"] = round(max((float(getattr(h, "score", 0) or 0) for h in hits), default=0.0), 4)
            dropped = 0
            if kind_key == "history" and hits:
                hits, dropped = _filter_history_hits(hits)
                if len(hits) > 6:
                    hits = hits[:6]
            if kind_key == "materials" and hits and subkinds:
                # 兼容分路只认综合 materials 库自身切片；子库切片由各自独立路由召回，
                # kb.search 按旧展开逻辑会连子库一起查，这里应用侧去重防重复注入。
                # 仅在子库模式下过滤：legacy 无子库配置时不存在展开重复，products 等
                # 兼容标签切片必须原样保留（否则产品简介抑制等下游统计失真）。
                hits = [h for h in hits if str(getattr(h, "dataset_kind", "") or "materials") == "materials"]
            # 产品族过滤已在 fetch() 内前置完成（回退判定以过滤后结果为准），此处不再二次过滤。
            if hits:
                hits = _normalize_route_hits(
                    hits, route_weight=weight, route=route, settings=settings, bid_industry=bid_industry,
                )
            detail["dropped"] = dropped
            detail["post_filter_hits"] = len(hits)
            if not hits:
                state, status, safe_reason = _route_reason_state(reason, raw_hits=detail["raw_hits"])
                detail.update(result_state=state, status=status, error_detail=safe_reason)
                err = f"{label}:{state}" if status == "error" else ""
                return kind_key, label, hits, safe_reason, err, dropped, detail
            return kind_key, label, hits, "", "", dropped, detail
        except Exception as exc:
            state, safe_reason = _route_exception_state(exc)
            detail.update(status="error", result_state=state, error_detail=safe_reason)
            return kind_key, label, [], safe_reason, f"{label}:{state}", 0, detail
        finally:
            detail["elapsed_ms"] = round((monotonic() - started) * 1000, 2)

    if len(routes) > 2:
        with ThreadPoolExecutor(max_workers=min(len(routes), 4)) as pool:
            outcomes = list(pool.map(run_route, routes))
    else:
        outcomes = [run_route(r) for r in routes]

    chunks: list[dict] = []
    seen_doc_chunks: set[str] = set()
    raw_history_shadows: list[dict] = []
    audit.setdefault("routes", [])
    for outcome in outcomes:
        kind_key, _label, hits, reason, err = outcome[:5]
        dropped = outcome[5] if len(outcome) > 5 else 0
        if len(outcome) > 6 and isinstance(outcome[6], dict):
            audit["routes"].append(outcome[6])
        if dropped:
            audit["history_excluded"] = int(audit.get("history_excluded") or 0) + dropped
        if kind_key == "history":
            audit["history_searched"] = True
            audit["history_hits"] += len(hits)
        else:
            audit["material_searched"] = True
            audit["material_hits"] += len(hits)
            if kind_key == "products":
                audit["product_hits"] += len(hits)
            elif kind_key == "manuals":
                audit["manual_hits"] += len(hits)
            elif kind_key == "fault_cases":
                audit["fault_case_hits"] += len(hits)
        # 子库「尚未同步文档」只是该分路状态，already 记录在 routes[].error_detail；
        # 不得提升为顶层 skip_reason/rag.error 干扰 history 等其他分路的正常命中判断。
        if err and not audit["skip_reason"]:
            audit["skip_reason"] = err
        for hit in hits:
            ch = _hit_to_chunk(hit, kind_key)
            ch["retrieval_route"] = kind_key
            if kind_key == "history":
                from icg.domain.kb_preprocess import desensitize_history_text
                meta = dict(getattr(hit, "meta_fields", None) or {})
                # 运行时脱敏前留存原始片段影子（仅内存、不进审计/不落库），
                # 供外项目专名检测使用；否则 content-only 专名被脱敏后无法识别，正文遮罩会漏检。
                raw_history_shadows.append({
                    "name": ch.get("name") or "",
                    "content": ch.get("content") or "",
                    "meta_fields": meta,
                    "dataset_kind": "history",
                })
                meta.update(history_user_meta or {})
                ch["content"], _ = desensitize_history_text(ch.get("content") or "", meta)
            dedup_key = f"{kind_key}:{ch.get('document_id')}:{ch.get('chunk_id') or ch.get('id')}"
            if dedup_key in seen_doc_chunks:
                continue
            seen_doc_chunks.add(dedup_key)
            chunks.append(ch)
            if len(audit["top"]) < 8:
                audit["top"].append({"name": hit.name, "dataset_kind": ch["dataset_kind"], "score": hit.score})
    if raw_history_shadows:
        from icg.domain.writing_knowledge_prompt import history_foreign_names
        foreign = history_foreign_names(raw_history_shadows, workflow)
        if foreign:
            # 仅专名清单进审计（与 audit.top 的文档名同级暴露面），原始片段本身绝不落审计。
            audit["foreign_names"] = list(foreign)

    def noisy_chunk(item: dict) -> bool:
        text = str(item.get("content") or "")
        return bool(text) and (is_toc_chunk(text) or is_heading_stub(text))

    substantive_chunks = [item for item in chunks if not noisy_chunk(item)]
    if substantive_chunks:
        chunks = substantive_chunks
    else:
        chunks = [item for item in chunks if not str(item.get("content") or "") or len(re.sub(r"\s+", "", str(item.get("content") or ""))) >= 20]
    chunks = dedupe_similar_chunks(chunks)
    grouped: dict[str, list[dict]] = {}
    for item in chunks:
        grouped.setdefault(retrieved_chunk_dataset_kind(item), []).append(item)
    chunks = [item for group in grouped.values() for item in rerank_chunks_by_query(group, query)]
    if product_scope is not None:
        from icg.domain.technical_rag_consume import _product_rank, _diverse_product_order
        chunks.sort(key=lambda item: (-_product_rank(item, *product_scope, {})[0], -float(item.get("score") or 0), item.get("name") or ""))
        chunks = _diverse_product_order(chunks, *product_scope)
    else:
        chunks.sort(key=lambda item: (-float(item.get("score") or 0), item.get("name") or ""))
    returned = chunks[: max(limit, 10)]
    for detail in audit.get("routes") or []:
        detail["returned_candidates"] = sum(
            item.get("retrieval_route") == detail["route"] for item in returned
        )
    return returned, audit


_TENDER_BUDGET_CHARS = 1200     # ~20% 参考上下文预算
_MATERIALS_BUDGET_CHARS = 3300  # ~55% 核心事实底座配额
_HISTORY_BUDGET_CHARS = 1500    # ~25% 写法骨架参考配额
_HISTORY_PROMPT_KEEP = 3
_HISTORY_PROMPT_CHARS = 400


def _clip_to_budget(items: list[dict], total_budget: int, per_item_cap: int) -> list[dict]:
    kept: list[dict] = []
    used = 0
    for item in items:
        content = str(item.get("content") or "").strip()
        if not content:
            continue
        clipped = content[:per_item_cap]
        if used + len(clipped) > total_budget and kept:
            remaining = total_budget - used
            if remaining < 120:
                break
            clipped = clipped[:remaining]
        kept.append(item if clipped == content else {**item, "content": clipped})
        used += len(clipped)
        if used >= total_budget:
            break
    return kept


def _chunks_for_prompt(chunks: list[dict]) -> list[dict]:
    """按配额制截断三源上下文（本标 ~20% / 资料库 ~55% / 历史标书 ~25%），防止长历史标书挤出真实技术参数。"""
    tender = [item for item in chunks if retrieved_chunk_dataset_kind(item) == "tender"]
    materials = [item for item in chunks if retrieved_chunk_dataset_kind(item) == "materials"]
    history = [item for item in chunks if retrieved_chunk_dataset_kind(item) == "history"]

    ranked_history = sorted(history, key=lambda item: float(item.get("score") or 0), reverse=True)[:_HISTORY_PROMPT_KEEP]
    ranked_materials = sorted(materials, key=lambda item: float(item.get("score") or 0), reverse=True)

    kept_tender = _clip_to_budget(tender[:3], _TENDER_BUDGET_CHARS, 550)
    kept_materials = _clip_to_budget(ranked_materials[:9], _MATERIALS_BUDGET_CHARS, 900)
    kept_history = _clip_to_budget(ranked_history, _HISTORY_BUDGET_CHARS, _HISTORY_PROMPT_CHARS)
    return [*kept_tender, *kept_materials, *kept_history]


def knowledge_prompt_block(chunks: list[dict], workflow: dict | None = None) -> str:
    lines = format_retrieved_knowledge_prompt_lines(_chunks_for_prompt(chunks), workflow)
    return "\n".join(lines).strip()


def _demote_foreign_history(
    company_hits: list[dict], tender_hits: list[dict], workflow: dict | None,
    *,
    foreign: list[str] | None = None,
) -> list[dict]:
    """外项目专名只降权，不从命中里删掉。

    降权口径：命中内容与文档名在检索阶段已做运行时脱敏，残余外项目专名命中
    一律封顶到「同库最低干净命中分数 × 0.9」之下（保持正分、保留参考、稳定排在
    干净命中之后）；若整库没有干净命中，则仅做轻度乘性降权，避免无谓清零。
    """
    if foreign is None:
        foreign = history_foreign_names([*tender_hits, *company_hits], workflow)
    if not foreign:
        return company_hits

    def is_foreign(chunk: dict) -> bool:
        if retrieved_chunk_dataset_kind(chunk) != "history":
            return False
        meta = chunk.get("meta_fields") if isinstance(chunk.get("meta_fields"), dict) else {}
        meta_blob = " ".join(str(meta.get(k) or "") for k in ("purchaser", "client_name", "project_name"))
        blob = f"{chunk.get('name') or ''} {chunk.get('content') or ''} {meta_blob}"
        return any(name in blob for name in foreign)

    clean_scores = [
        float(chunk.get("score") or 0)
        for chunk in company_hits
        if retrieved_chunk_dataset_kind(chunk) == "history" and not is_foreign(chunk)
    ]
    cap = round(min(clean_scores) * 0.9, 4) if clean_scores else None
    ranked: list[dict] = []
    for chunk in company_hits:
        if not is_foreign(chunk):
            ranked.append(chunk)
            continue
        score = float(chunk.get("score") or 0)
        if cap is not None:
            demoted = round(min(score, max(0.01, cap)), 4)
        else:
            demoted = round(max(0.01, score * 0.85), 4)
        ranked.append({**chunk, "score": demoted})
    ranked.sort(key=lambda item: (-float(item.get("score") or 0), str(item.get("name") or "")))
    return ranked


def _balanced_top_entries(entries: list, *, limit: int = 6) -> list:
    """覆盖视图浮层用：merged 顺序本标切片恒在最前，顺序截断会把历史/资料命中挤出可视区。
    按数据集类型轮转选取，保证命中过的每类来源至少有一条代表，总数不超过 limit。"""
    items = [item for item in entries if isinstance(item, dict)]
    if len(items) <= limit:
        return items[:limit]
    groups: dict[str, list] = {}
    order: list[str] = []
    for item in items:
        kind = str(item.get("dataset_kind") or "")
        if kind not in groups:
            groups[kind] = []
            order.append(kind)
        groups[kind].append(item)
    picked: list = []
    depth = 0
    while len(picked) < limit:
        added = False
        for kind in order:
            bucket = groups[kind]
            if depth < len(bucket) and len(picked) < limit:
                picked.append(bucket[depth])
                added = True
        if not added:
            break
        depth += 1
    return picked


def route_debug(query: str, items: list[dict] | None = None, *, title: str = "") -> dict[str, Any]:
    """检索试查只读调试输出（§7）：节类型、各库权重与命中归一化分、query 净化丢弃词。"""
    from icg.domain.taxonomy_data import route_for, route_settings
    from icg.domain.technical_query_plan import clean_retrieval_points, infer_section_type
    sec_type = infer_section_type(title or query)
    route = route_for(sec_type)
    weights = {k: route.get(k) for k in ("history", "manuals", "fault_cases", "products")}
    _kept, dropped = clean_retrieval_points([query])
    normalized: list[dict[str, Any]] = []
    groups: dict[str, list[dict]] = {}
    for item in items or []:
        kind = str(item.get("dataset_kind") or "")
        groups.setdefault(kind, []).append(item)
    settings = route_settings()
    doc_boost = (route.get("boost") or {}).get("document_type") or {}
    for kind, group in groups.items():
        ranked = sorted(group, key=lambda i: float(i.get("score") or 0), reverse=True)
        total = len(ranked)
        for index, item in enumerate(ranked):
            quantile = (total - index) / total if total else 0.0
            meta = item.get("meta_fields") if isinstance(item.get("meta_fields"), dict) else {}
            boost = 1.0
            try:
                boost *= float(doc_boost.get(str(meta.get("document_type") or meta.get("doc_type") or "")) or 1.0)
            except (TypeError, ValueError):
                pass
            if len(re.sub(r"\s+", "", str(item.get("content") or ""))) < float(settings.get("short_chunk_chars") or 200):
                boost *= float(settings.get("short_chunk_penalty") or 0.6)
            weight = float(weights.get(kind) or 1.0)
            normalized.append({
                "name": item.get("name"), "dataset_kind": kind,
                "score": item.get("score"), "quantile": round(quantile, 4),
                "final_score": round(quantile * weight * boost * max(float(item.get("score") or 0), 0.01), 6),
            })
    return {
        "section_type": sec_type,
        "weights": weights,
        "dropped_terms": dropped,
        "items": sorted(normalized, key=lambda i: -float(i.get("final_score") or 0))[:20],
    }


def retrieve_raw_for_section(*args, **kwargs) -> tuple[list[dict], dict]:
    """超额召回入口；消费层负责最终进 Prompt 的配额与冷却。"""
    kwargs.setdefault("limit", 12)
    return retrieve_for_section(*args, **kwargs)


def _summary_top_entries(entries: list[dict], *, limit: int = 3) -> list[dict]:
    """摘要前 3 条优先保 tender 与 history：四族命中时不能把公司经验挤出浮层。"""
    items = list(entries or [])
    picked: list[dict] = []
    used_indexes: set[int] = set()
    for preferred in ("tender", "history"):
        for index, item in enumerate(items):
            if index not in used_indexes and str(item.get("dataset_kind") or "") == preferred:
                picked.append(item)
                used_indexes.add(index)
                break
    for index, item in enumerate(items):
        if index not in used_indexes:
            picked.append(item)
            used_indexes.add(index)
        if len(picked) >= limit:
            break
    return picked[:limit]


def rag_summary(audit: dict | None, *, searched_at: str = "") -> dict[str, Any]:
    """覆盖视图用的单节检索摘要：历史库与资料三子库命中数、前 3 条来源、状态与原因。"""
    audit = audit or {}
    history = int(audit.get("history_hits") or 0)
    material = int(audit.get("material_hits") or 0)
    searched = bool(audit.get("history_searched") or audit.get("material_searched"))
    error = str(audit.get("skip_reason") or "")
    if history + material and error == "knowledge base has no synced documents":
        error = ""
    if history + material:
        status = "hit"
    elif searched:
        status = "failed" if error else "empty"
    else:
        status = "skipped" if not error else "failed"
    degraded = str(audit.get("degraded_reason") or "")
    datasets_status = dict(audit.get("datasets_status") or {})
    for route_row in (audit.get("routes") or []):
        if not isinstance(route_row, dict):
            continue
        kind = str(route_row.get("route") or "")
        if not kind:
            continue
        route_status = str(route_row.get("status") or "")
        precise_state = route_row.get("result_state")
        if precise_state:
            datasets_status[kind] = str(precise_state)
        else:
            # Historic snapshots predate the precise observation contract.
            datasets_status.setdefault(kind, {"empty": "empty", "filtered_empty": "ok", "error": "missing"}.get(route_status, route_status or "missing"))
    summary: dict[str, Any] = {
        "status": status, "query": str(audit.get("query") or ""), "history_hits": history,
        "material_hits": material, "tender_hits": int(audit.get("tender_hits") or 0), "error": error,
        "injected_counts": dict(audit.get("injected_counts") or {}),
        "datasets_status": datasets_status,
        "dataset_observations": dict(audit.get("dataset_observations") or {}),
        "degraded_reason": degraded,
        "degraded_datasets": list(audit.get("degraded_datasets") or []),
        "dropped_terms": list(audit.get("dropped_terms") or []),
        "top": [
            {"name": item.get("name"), "dataset_kind": item.get("dataset_kind"), "score": item.get("score")}
            for item in _summary_top_entries(audit.get("top") or [], limit=3)
        ],
        "searched_at": searched_at,
    }
    for sub_key in ("product_hits", "manual_hits", "fault_case_hits"):
        if int(audit.get(sub_key) or 0) > 0:
            summary[sub_key] = int(audit[sub_key])
    return summary


def retrieve_for_section(
    kb: Any,
    company_id: str,
    query: str,
    workflow: dict | None = None,
    *,
    limit: int = 10,
    breadcrumb: str = "",
    points: list[str] | None = None,
    model: Any = None,
    section_key: str = "",
    tech_stack: list[str] | None = None,
    themes: list[str] | None = None,
    use_llm: bool | None = None,
    section_title: str = "",
    scope_points: list[str] | None = None,
) -> tuple[list[dict], dict]:
    """意图拆解 → 并发检索本标补充切片与企业四库 → 按配额合并（资料库优先于历史标书，本标不占满窗口）。"""
    from icg.domain.technical_fact_sheet import prompt_fact_sheet_json
    from icg.domain.technical_query_plan import plan_section_queries

    sheet = prompt_fact_sheet_json(workflow)
    from icg.domain.technical_rag_consume import _product_scope, _product_rank, _product_markers
    target, vocab, scope_reason = _product_scope({"title": section_title, "own_points": [*(points or []), *(scope_points or [])], "path": breadcrumb}, workflow)
    product_scope = target, vocab
    target_models = [m for m in sheet.get("target_models") or [] if _product_markers(str(m), target)]
    tech_stack = sorted(target)
    import os
    if use_llm is None and os.environ.get("ICG_SECTION_QUERY_PLAN", "rule") != "model":
        use_llm = False
    q_plan = None
    if breadcrumb or points or target_models or model is not None:
        q_plan = plan_section_queries(
            query, breadcrumb=breadcrumb, points=points, target_models=target_models, tech_stack=tech_stack, themes=themes, model=model, use_llm=use_llm,
        )

    tender_q = q_plan.tender_query if q_plan else query
    tender_hits, tender_audit = retrieve_tender(
        workflow or {}, tender_q, kb=kb, company_id=company_id, limit=min(limit, 3),
    )
    if not tender_hits and tender_q != query:
        tender_hits, tender_audit = retrieve_tender(
            workflow or {}, query, kb=kb, company_id=company_id, limit=min(limit, 3),
        )
    blueprints = (workflow or {}).get("writing_blueprints") or {}
    blueprint = blueprints.get(str(section_key or "")) if section_key else None
    # §3.5 封板：节类型仅依据小节标题与蓝图 owned_themes；要点文本、祖先章路径
    # 与 query 计划模型输出一律不覆盖本小节自身分类（蓝图配额判定共用同一函数）。
    from icg.domain.technical_query_plan import section_type_for
    theme_terms = list(themes or []) + [
        str(t) for t in ((blueprint or {}).get("owned_themes") or (blueprint or {}).get("themes") or [])
    ]
    # 封板 #4：query 由「标题关键词 + 要点关键词」混合拼接，严禁回退当作标题分类输入——
    # 否则「日常运维 + 容灾/故障要点」会被应急标题正则误判为 emergency。生产链路的
    # 分节生成与写作助手均已显式传入 section_title；缺失时仅凭蓝图 owned_themes 分类。
    section_type = section_type_for(section_title, owned_themes=theme_terms)
    allow_fault = wants_fault_cases(section_title, points, blueprint, section_type=section_type)

    # §3.5：本标 tech_route → 产品族集合（manuals/fault_cases/products 元数据条件）；
    # 本标行业 → history 同行业加成。标签缺失的文档由回退阶梯与权重 1 兜底。
    from icg.domain.taxonomy_data import families_for_terms
    tech_terms = sorted(target)
    tech_terms.extend(str(m or "").strip() for m in target_models if str(m or "").strip())
    bid_families = families_for_terms(tech_terms)
    bid_industry = ""
    try:
        from icg.domain.industry_profile import project_profile
        bid_industry = str((project_profile(workflow) or {}).get("industry") or "")
    except Exception:
        bid_industry = ""

    from icg.domain.writing_knowledge_prompt import allowed_identity_names
    allow_entities = "，".join(sorted(allowed_identity_names(workflow)))
    company_hits, company_audit = retrieve_dual(
        kb, company_id, query, limit=limit, query_plan=q_plan, allow_fault_cases=allow_fault,
        history_user_meta={"deid_allow": allow_entities} if allow_entities else None,
        workflow=workflow, section_type=section_type, bid_families=bid_families, bid_industry=bid_industry, product_scope=product_scope,
    )
    if suppress_generic_product_intro(query, breadcrumb, points):
        before = len(company_hits)
        company_hits = [chunk for chunk in company_hits if not is_generic_product_intro_chunk(chunk)]
        suppressed = before - len(company_hits)
        if suppressed:
            company_audit["product_intro_suppressed"] = int(company_audit.get("product_intro_suppressed") or 0) + suppressed
    if not allow_fault:
        company_audit["fault_case_quota"] = "skipped_non_emergency_section"
    company_hits = _demote_foreign_history(
        company_hits, tender_hits, workflow, foreign=company_audit.get("foreign_names") or None,
    )

    # §3.6/S10：跨库按归一化最终分排序，不再固定 materials 居前；history 不设 3 条硬顶（预算在消费层配比）
    ordered_company = sorted(
        company_hits,
        key=lambda item: (-_product_rank(item, *product_scope, {})[0], -float(item.get("score") or 0), str(item.get("name") or "")),
    )

    from icg.domain.technical_rag_consume import _diverse_product_order
    ordered_company = _diverse_product_order(ordered_company, *product_scope)

    # Do not conflate local absence, executed zero hits, and retrieval failure.
    degraded = [
        f"{route_row['result_state']}:{route_row['route']}"
        for route_row in (company_audit.get("routes") or [])
        if route_row.get("route") and route_row.get("result_state") not in (None, "", "hit")
        and float(route_row.get("route_weight") or 0) > 0
    ]

    if tender_hits and ordered_company:
        tender_slots = min(len(tender_hits), max(1, min(3, limit // 4 or 1)))
        company_slots = max(limit - tender_slots, 1)
    else:
        company_slots = min(len(ordered_company), limit)
        tender_slots = min(len(tender_hits), max(limit - company_slots, 0))

    merged: list[dict] = []
    seen: set[str] = set()
    for chunk in [*tender_hits[:tender_slots], *ordered_company[:company_slots]]:
        cid = str(chunk.get("chunk_id") or chunk.get("id") or "")
        if cid and cid in seen:
            continue
        if cid:
            seen.add(cid)
        merged.append(chunk)
    audit = {
        "query": query,
        "query_plan_source": q_plan.source if q_plan else "direct",
        "product_scope": sorted(target),
        "product_scope_mode": "bound_products" if target else "generic_only_no_scoped_product",
        "product_scope_reason": scope_reason,
        "section_type": section_type,
        "degraded_reason": degraded[0] if degraded else "",
        "degraded_datasets": degraded,
        "dropped_terms": list((getattr(q_plan, "debug", None) or {}).get("dropped_terms") or []),
        "tender_searched": bool(tender_audit.get("tender_searched")),
        "tender_hits": int(tender_audit.get("tender_hits") or 0),
        "tender_dataset": tender_audit.get("tender_dataset") or "",
        "tender_backend": tender_audit.get("tender_backend") or "",
        "history_searched": bool(company_audit.get("history_searched")),
        "material_searched": bool(company_audit.get("material_searched")),
        "history_hits": int(company_audit.get("history_hits") or 0),
        "material_hits": int(company_audit.get("material_hits") or 0),
        "product_hits": int(company_audit.get("product_hits") or 0),
        "manual_hits": int(company_audit.get("manual_hits") or 0),
        "fault_case_hits": int(company_audit.get("fault_case_hits") or 0),
        "product_intro_suppressed": int(company_audit.get("product_intro_suppressed") or 0),
        "history_excluded": int(company_audit.get("history_excluded") or 0),
        "foreign_names": list(company_audit.get("foreign_names") or []),
        "routes": list(company_audit.get("routes") or []),
        "dataset_observations": dict(company_audit.get("dataset_observations") or {}),
        "local_registry_error": str(company_audit.get("local_registry_error") or ""),
        "candidate_counts": {
            kind: sum(retrieved_chunk_dataset_kind(item) == kind for item in merged[:limit])
            for kind in ("tender", "materials", "history")
        },
        "skip_reason": tender_audit.get("skip_reason") or company_audit.get("skip_reason") or "",
        # 先对完整合并结果按来源轮转、再截取展示条数：顺序截断会把排在后面的历史标书挤出浮层，
        # 即使它们真实入选生成配额（merged 顺序本标恒在前）。
        "top": [
            {
                "name": item.get("name"),
                "dataset_kind": item.get("dataset_kind") or retrieved_chunk_dataset_kind(item),
                "score": item.get("score"),
            }
            for item in _balanced_top_entries(merged, limit=8)
        ],
    }
    return merged[:limit], audit
