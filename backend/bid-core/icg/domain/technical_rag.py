# 为什么有这个文件：技术分册节生成先查本标切片，再查公司 history 与 materials，并留下可审计记录。
# 它解决什么问题：检索词只用节标题，禁止把招标原文写进 query，禁止把招标页写进公司库，禁止缺库静默假成功。
# 含外项目专名的历史命中在截断前降权。history_hits 仍按检索条数计。Prompt 里的 history 只留最高分 3 条，每条正文最多 400 字。

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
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


def section_query(title: str, row: dict | None = None, *, task: dict | None = None,
                  requirements: list[dict] | None = None, points: list[str] | None = None) -> str:
    """用标题与挂载要点生成去噪检索词；招标原文整句不进入 query。"""
    del row, task, requirements
    return _join_query_terms(title, list(points or [])[:3])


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
    """编辑台提示用：公司历史库与资料库（含三子库任一）是否已配置，以及本标索引是否已建。"""
    index = read_index(state, company_id) if state is not None else {}
    datasets = index.get("datasets") or {}
    history_name = dataset_full_name(company_id, "history")
    material_name = dataset_full_name(company_id, "materials")
    history_ok = bool((datasets.get("history") or {}).get("dataset_id"))
    subkinds_configured = [k for k in MATERIAL_SUBKINDS if (datasets.get(k) or {}).get("dataset_id")]
    material_ok = bool((datasets.get("materials") or {}).get("dataset_id") or subkinds_configured)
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
    return {
        "history": {"name": history_name, "configured": history_ok},
        "material": {"name": material_name, "configured": material_ok},
        "subkinds": {
            k: {"name": dataset_full_name(company_id, k), "configured": k in subkinds_configured}
            for k in MATERIAL_SUBKINDS
        },
        "tender": {
            "name": str(tender.get("dataset_name") or ""),
            "configured": tender_ok,
            "backend": str(tender.get("backend") or ""),
        },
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


def _configured_material_subkinds(kb: Any, company_id: str) -> list[str]:
    repo = getattr(kb, "repository", None)
    if repo is None or not hasattr(repo, "read"):
        return []
    try:
        index = read_index(repo.read(), company_id)
    except Exception:
        return []
    datasets = index.get("datasets") or {}
    active = [k for k in MATERIAL_SUBKINDS if (datasets.get(k) or {}).get("dataset_id")]
    if active and (datasets.get("materials") or {}).get("dataset_id"):
        active.append("materials")
    return active


def _call_kb_search(
    kb: Any,
    company_id: str,
    query: str,
    *,
    limit: int,
    kinds: set[str],
    metadata_condition: dict[str, Any] | None = None,
    max_chunks_per_doc: int = 2,
) -> tuple[list[Any], str]:
    if not _kb_search_supports_meta(kb):
        return kb.search(company_id, query, limit=limit, kinds=kinds)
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
        if hits or index == len(attempts) - 1:
            break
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


# 故障案例全局配额：仅应急处置/故障预案类章节检索 fault_cases，其余章节物理上不查，
# 从根上消灭同一案例全书复读（真机「心跳链路 MTU 不一致」重复 40 次）。
_FAULT_CASE_HINT = ("故障", "应急", "预案", "处置", "抢修", "容灾", "演练", "恢复", "切换", "重大故障")


def wants_fault_cases(title: str, points: list[str] | None = None, blueprint: dict | None = None) -> bool:
    if blueprint and blueprint.get("assigned_cases"):
        return True
    haystack = str(title or "") + " " + " ".join(str(p) for p in (points or []))
    return any(hint in haystack for hint in _FAULT_CASE_HINT)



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

    subkinds = _configured_material_subkinds(kb, company_id)
    routes: list[tuple[str, str, str, dict[str, Any] | None, int, int]] = []
    h_query = (query_plan.history_queries[0] if query_plan and query_plan.history_queries else query)
    h_cond = query_plan.history_metadata_condition if query_plan else None
    # history 超额召回：应用侧排他（not_reusable/buyer_requirement）在回收后执行，
    # top_k 放大到 18 防止过滤后归零；过滤后保留前 6 条，Prompt 侧另有预算截断。
    routes.append(("history", "history", h_query, h_cond, 18, 2))

    if subkinds:
        for sk in subkinds:
            if sk == "products":
                q = query_plan.product_queries[0] if query_plan and query_plan.product_queries else query
                cond = query_plan.product_metadata_condition if query_plan else None
                routes.append(("products", "products", q, cond, 3, 3))
            elif sk == "manuals":
                q = query_plan.manual_queries[0] if query_plan and query_plan.manual_queries else query
                cond = query_plan.manual_metadata_condition if query_plan else None
                routes.append(("manuals", "manuals", q, cond, 3, 3))
            elif sk == "fault_cases":
                if not allow_fault_cases:
                    continue
                q = query_plan.fault_case_queries[0] if query_plan and query_plan.fault_case_queries else query
                cond = query_plan.fault_metadata_condition if query_plan else None
                routes.append(("fault_cases", "fault_cases", q, cond, 3, 3))
            else:
                routes.append(("materials", "materials", query, None, 3, 2))
    else:
        m_query = (query_plan.manual_queries[0] if query_plan and query_plan.manual_queries else query)
        routes.append(("materials", "material", m_query, None, max(limit // 2, 4), 3))

    def run_route(spec: tuple[str, str, str, dict[str, Any] | None, int, int]):
        kind_key, label, q, cond, k_limit, chunk_cap = spec
        detail: dict[str, Any] = {"route": kind_key, "query": q, "status": "ok", "raw_hits": 0,
                                  "post_filter_hits": 0, "dropped": 0, "top_score": 0.0, "error_detail": ""}
        try:
            hits, reason = _call_kb_search(
                kb, company_id, q, limit=k_limit, kinds={kind_key},
                metadata_condition=cond, max_chunks_per_doc=chunk_cap,
            )
            # 意图拆解的子 Query 过窄零命中时，回落本节节标题基础 Query 再召回一次
            if not hits and q != query:
                hits, reason = _call_kb_search(
                    kb, company_id, query, limit=k_limit, kinds={kind_key},
                    metadata_condition=cond, max_chunks_per_doc=chunk_cap,
                )
                detail["fallback_query"] = True
                detail["query"] = query
            detail["raw_hits"] = len(hits)
            detail["top_score"] = round(max((float(getattr(h, "score", 0) or 0) for h in hits), default=0.0), 4)
            dropped = 0
            if kind_key == "history" and hits:
                hits, dropped = _filter_history_hits(hits)
                if len(hits) > 6:
                    hits = hits[:6]
            detail["dropped"] = dropped
            detail["post_filter_hits"] = len(hits)
            if not hits:
                detail["status"] = "filtered_empty" if detail["raw_hits"] else "empty"
                detail["error_detail"] = str(reason or "")
            return kind_key, label, hits, reason, "", dropped, detail
        except Exception as exc:
            # 并发检索异常必须显式进审计，杜绝静默吞错
            detail["status"] = "error"
            detail["error_detail"] = f"{type(exc).__name__}: {str(exc)[:160]}"
            return kind_key, label, [], str(exc), f"{label}:{type(exc).__name__}", 0, detail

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
        route_local_empty = str(reason or "") == "knowledge base has no synced documents"
        if err and not audit["skip_reason"]:
            audit["skip_reason"] = err
        elif reason and not hits and not route_local_empty and not audit["skip_reason"]:
            audit["skip_reason"] = reason
        for hit in hits:
            ch = _hit_to_chunk(hit, kind_key)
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
    chunks.sort(key=lambda item: (-float(item.get("score") or 0), item.get("name") or ""))
    return chunks[: max(limit, 10)], audit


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
        status = "empty"
    else:
        status = "skipped" if not error else "failed"
    summary: dict[str, Any] = {
        "status": status, "query": str(audit.get("query") or ""), "history_hits": history,
        "material_hits": material, "tender_hits": int(audit.get("tender_hits") or 0), "error": error,
        "injected_counts": dict(audit.get("injected_counts") or {}),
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
) -> tuple[list[dict], dict]:
    """意图拆解 → 并发检索本标补充切片与企业四库 → 按配额合并（资料库优先于历史标书，本标不占满窗口）。"""
    from icg.domain.technical_fact_sheet import prompt_fact_sheet_json
    from icg.domain.technical_query_plan import plan_section_queries

    sheet = prompt_fact_sheet_json(workflow)
    target_models = list(sheet.get("target_models") or [])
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
    allow_fault = wants_fault_cases(query, points, blueprint)
    from icg.domain.writing_knowledge_prompt import allowed_identity_names
    allow_entities = "，".join(sorted(allowed_identity_names(workflow)))
    company_hits, company_audit = retrieve_dual(
        kb, company_id, query, limit=limit, query_plan=q_plan, allow_fault_cases=allow_fault,
        history_user_meta={"deid_allow": allow_entities} if allow_entities else None,
        workflow=workflow,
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

    # 优先保住资料库（事实底座）与至多 3 条高分历史参考，本标补充检索最多占 3 槽
    mat_hits = [c for c in company_hits if retrieved_chunk_dataset_kind(c) == "materials"]
    hist_hits = [c for c in company_hits if retrieved_chunk_dataset_kind(c) == "history"][:3]
    ordered_company = [*mat_hits, *hist_hits]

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
        "section_type": q_plan.section_type if q_plan else "",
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
