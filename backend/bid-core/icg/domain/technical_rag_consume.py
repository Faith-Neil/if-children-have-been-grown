# 为什么有这个文件：把 RAG 检索结果进 Prompt 的消费决策从检索动作中拆出。
# 它解决什么问题：同一切片被并发章节反复注入、产品简介越界、历史标书事实串标，且丢弃原因不可追溯。
from __future__ import annotations

import copy
import re
from typing import Any

from icg.domain.text_normalization import collapse_cjk_spaces
from icg.domain.writing_knowledge_prompt import HISTORY_HEADING, MATERIALS_HEADING, TENDER_HEADING, foreign_entity_names, retrieved_chunk_dataset_kind

HISTORY_CONSUME_HEADING = "公司过往同类服务响应参考：优先复用其中成熟的响应方案、服务流程与保障机制；〔指标〕〔日期〕〔本标对应平台〕不得照填，具体甲方名称、数量、工期与技术指标一律以本标全局项目事实为准；不得作为正式附着证据。以下只借鉴写法和机制，不照抄名称、数字、认证和案例。"
TENDER_CONSUME_HEADING = TENDER_HEADING
MATERIALS_CONSUME_HEADING = MATERIALS_HEADING
GROUP_CAPS = {"tender": (2, 450, 900), "materials": (2, 700, 700), "history": (2, 600, 1200)}
HISTORY_BASE_CAP = 700
HISTORY_FLOOR_CAP = 500
_THEME_TERMS = {
    "inspection": ("巡检", "健康检查"), "incident": ("故障", "应急", "抢修", "演练", "恢复"),
    "sla": ("响应", "到场", "到达", "时限", "SLA", "7×24", "服务级别"),
    "monitoring": ("监控", "告警"), "quality": ("考核", "质量", "满意度"),
}


def _chunk_id(chunk: dict) -> str:
    return str(chunk.get("chunk_id") or chunk.get("id") or "")


# ---------------------------------------------------------------- §3.7 消费层事实记号净化
# 作用域红线（2026-12-18 拍板边界修正第 1 条）：仅作用于入 Prompt 前的跨产品 RAG 切片；
# 专属工具/报错码仅在「不属于本标 tech_route 产品族」时净化，本族合法工程标识符
# （MON_GET_DATABASE / HADR_STATE / SQL0964C / APT_CONFIG_FILE 等全大写指令）一律豁免。

_CERT_PHRASE = re.compile(
    r"(?:通过|获得|取得|具备|持有)?\s*(?:ISO|CMMI|ITSS|等保|高新技术企业|软件能力成熟度|系统集成|GB/?T|IEC)"
    r"[^。；;，,]{0,40}(?:认证|证书|资质|体系|评估|测评|备案|级)",
)


def bid_product_families(workflow: dict | None, extra_terms: list[str] | None = None) -> set[str]:
    """本标 tech_route + 目标型号 → 产品族集合（未登记词不判族）。"""
    from icg.domain.taxonomy_data import families_for_terms
    terms: list[str] = [str(t or "").strip() for t in (extra_terms or []) if str(t or "").strip()]
    if workflow is not None:
        try:
            from icg.domain.technical_fact_sheet import prompt_fact_sheet_json
            sheet = prompt_fact_sheet_json(workflow) or {}
            terms.extend(part.strip() for part in re.split(r"[,，、;；/]+", str(sheet.get("tech_route") or "")) if part.strip())
            terms.extend(str(m or "").strip() for m in sheet.get("target_models") or [] if str(m or "").strip())
        except Exception:
            pass
    return families_for_terms(terms)


def scrub_fact_tokens(content: str, *, bid_families: set[str] | None = None,
                      workflow: dict | None = None) -> tuple[str, list[str]]:
    """跨产品 RAG 切片入 Prompt 前的事实记号净化（§3.7）。

    - 认证/体系声明短语删除；
    - 外单位名/客户名由调用侧既有脱敏层处理（此处不再重复）；
    - 不属于本标产品族的异构产品/专属工具 → 替换为产品族通称；
    - 不属于本标产品族的专属报错码 → 删除；
    - 年月日/战绩数字沿用既有脱敏层，不在此处理。
    返回 (净化后文本, 命中记录)。
    """
    from icg.domain.taxonomy_data import (
        certification_patterns, dedicated_tool_terms, error_code_patterns,
        family_generic_label, product_terms_index,
    )
    text = str(content or "")
    hits: list[str] = []
    if not text.strip():
        return text, hits
    families = set(bid_families or set())

    for pattern in certification_patterns():
        try:
            compiled = re.compile(pattern)
        except re.error:
            continue
        matches = [m.group(0) for m in compiled.finditer(text)]
        if matches:
            hits.extend(m[:40] for m in matches[:4])
            text = compiled.sub("", text)
    cert_hits = _CERT_PHRASE.findall(text)
    if cert_hits:
        hits.extend(str(m)[:40] for m in cert_hits[:4])
        text = _CERT_PHRASE.sub("", text)

    index = product_terms_index()
    for term, family in sorted(index.items(), key=lambda kv: len(kv[0]), reverse=True):
        if not term or family in families:
            continue
        matched = re.findall(rf"(?<![A-Za-z0-9_]){re.escape(term)}(?![A-Za-z0-9_])", text, flags=re.IGNORECASE)
        if matched:
            hits.extend(matched[:2])
            text = re.sub(
                rf"(?<![A-Za-z0-9_]){re.escape(term)}(?![A-Za-z0-9_])",
                family_generic_label(family), text, flags=re.IGNORECASE,
            )

    tools = dedicated_tool_terms()
    for token in re.findall(r"[A-Za-z][A-Za-z0-9_$./-]{1,30}", text):
        family = tools.get(token) or tools.get(token.lower()) or index.get(token.lower())
        if not family or family in families:
            continue
        hits.append(token)
        text = re.sub(rf"(?<![A-Za-z0-9_$]){re.escape(token)}(?![A-Za-z0-9_$])", "", text, count=1)

    for entry in error_code_patterns():
        family = str(entry.get("family") or "")
        if not family or family in families:
            continue
        pattern = str(entry.get("pattern") or "")
        if not pattern:
            continue
        try:
            compiled = re.compile(pattern)
        except re.error:
            continue
        matched = compiled.findall(text)
        if matched:
            hits.extend(str(m)[:30] for m in matched[:4])
            text = compiled.sub("", text)

    # 语法修复：删除记号后清理悬空标点与连续空白。
    text = re.sub(r"([，、；：])[ \t]*(?=[，。；：])", "", text)
    text = re.sub(r"(?<=[，。；：])[ \t]+", "", text)
    text = re.sub(r" {2,}", " ", text)
    return text.strip(), hits


def is_low_information_fragment(text: str) -> bool:
    from icg.domain.technical_rag import is_heading_stub, is_toc_chunk
    value = collapse_cjk_spaces(str(text or ""))
    compact = re.sub(r"[\s\W_]+", "", value)
    if len(compact) < 12:
        return True
    if is_heading_stub(value) or is_toc_chunk(value):
        return True
    if value.count("|") >= 3 and sum(word in value for word in ("序号", "姓名", "年龄", "身份证", "专业", "职称", "拟派", "联系电话")) >= 3:
        return True
    return len(compact) <= 30 and compact.endswith("表")


def _usage_sections(usage: dict | None, chunk: dict) -> list[str]:
    cid = _chunk_id(chunk)
    return list((((usage or {}).get("chunks") or {}).get(cid) or {}).get("sections") or [])


def _bigrams(text: str) -> set[str]:
    compact = re.sub(r"[\s\W_]+", "", str(text or "")).lower()
    return {compact[index:index + 2] for index in range(max(0, len(compact) - 1))}


def _bigram_overlap(left: str, right: str) -> float:
    a, b = _bigrams(left), _bigrams(right)
    return len(a & b) / len(a | b) if a and b else 0.0


def _tender_cooldown_exempt(content: str, entry: dict | None) -> bool:
    if str((entry or {}).get("role") or "") == "overview":
        return True
    points = "\n".join(str(point or "") for point in (entry or {}).get("own_points") or [])
    return bool(points) and _bigram_overlap(content, points) >= 0.25


def _theme_match(text: str, entry: dict | None) -> bool:
    themes = list((entry or {}).get("owned_themes") or (entry or {}).get("themes") or [])
    if not themes:
        return True
    for theme in themes:
        if str(theme) in text:
            return True
        for word in _THEME_TERMS.get(str(theme), ()):
            if word in text:
                return True
    return False


def _trim(text: str, cap: int) -> str:
    value = str(text or "").strip()
    return value[:cap].rstrip() if len(value) > cap else value


def _product_markers(text: str, vocabulary: set[str]) -> set[str]:
    return {term for term in vocabulary if re.search(
        rf"(?<![A-Za-z0-9_]){re.escape(term)}(?![A-Za-z0-9_])", text, re.IGNORECASE)}


def _product_target(entry: dict, workflow: dict | None) -> tuple[set[str], set[str]]:
    from icg.domain.taxonomy_data import family_terms
    from icg.domain.technical_fact_sheet import prompt_fact_sheet_json
    sheet = prompt_fact_sheet_json(workflow) or {}
    models = {str(x).strip().lower() for x in sheet.get("target_models") or [] if str(x).strip()}
    vocabulary = {t.strip().lower() for ts in family_terms().values() for t in ts} | models
    target = _product_markers(str(entry.get("title") or ""), vocabulary)
    if not target:
        target = _product_markers(" ".join(str(x) for x in entry.get("own_points") or []), vocabulary)
    if not target:
        target = _product_markers(str(sheet.get("tech_route") or ""), vocabulary) | models
    return target, vocabulary


def _product_rank(chunk: dict, target: set[str], vocabulary: set[str], entry: dict) -> tuple[int, int]:
    if not target:
        return 0, 0
    meta = chunk.get("meta_fields") or chunk.get("meta") or {}
    meta = meta if isinstance(meta, dict) else {}
    blob = " ".join([str(chunk.get("name") or chunk.get("document_name") or ""),
                     str(chunk.get("content") or chunk.get("text") or ""),
                     *[str(meta.get(k) or "") for k in ("product_name", "brand", "model", "tech_stack")]])
    markers = _product_markers(blob, vocabulary)
    rank = 3 if markers & target and not markers - target else 1 if markers & target else 0 if markers else 2
    return rank, int(_theme_match(blob, entry))


def _as_chunk(original: Any) -> dict:
    if isinstance(original, dict):
        return original
    chunk = {key: getattr(original, key) for key in
             ("chunk_id", "id", "document_id", "dataset_kind", "name", "content", "cite_tag", "tag", "score", "reference_only", "meta_fields")
             if hasattr(original, key)}
    if not chunk.get("chunk_id") and getattr(original, "chunk_ids", None):
        chunk["chunk_id"] = original.chunk_ids[0]
    return chunk


def select_for_prompt(chunks: list[dict], *, section_key: str, entry: dict | None, usage: dict | None, workflow: dict | None, industry_profile: dict | None = None) -> tuple[dict[str, list[dict]], list[dict]]:
    """按 fragment → gate → cooldown → 故障一次性 → 主题 → 去事实化 → 字数/条数上限消费切片。"""
    from icg.domain.technical_rag import is_generic_product_intro_chunk
    from icg.domain.writing_knowledge_prompt import neutralize_history_excerpt
    selected: dict[str, list[dict]] = {"tender": [], "materials": [], "history": []}
    injected: list[dict] = []
    try:
        _bid_families = bid_product_families(workflow)
    except Exception:
        _bid_families = set()
    group_chars = {"tender": 0, "materials": 0, "history": 0}
    history_pending: list[tuple[dict, str, str, str]] = []
    fault_pending: list[tuple[dict, str, str, str]] = []
    section_entry = dict(entry or {})
    if not section_entry.get("title") and workflow:
        section_entry["title"] = ((workflow.get("response_tasks") or {}).get(section_key) or {}).get("title") or ""
    target, vocabulary = _product_target(section_entry, workflow)
    candidates = [_as_chunk(original) for original in chunks or []]
    # Product-specific material competes before the budget is consumed; tender is never filtered.
    candidates.sort(key=lambda c: _product_rank(c, target, vocabulary, section_entry)
                    if retrieved_chunk_dataset_kind(c) in ("materials", "history") else (0, 0), reverse=True)
    has_eligible_exact = False
    for original in candidates:
        chunk = copy.deepcopy(original)
        product_rank = _product_rank(chunk, target, vocabulary, section_entry)
        kind = retrieved_chunk_dataset_kind(chunk)
        raw_kind = str(chunk.get("dataset_kind") or kind)
        cid = _chunk_id(chunk)
        name = str(chunk.get("name") or chunk.get("document_name") or "")[:80]
        content = str(chunk.get("content") or chunk.get("text") or "")
        decision = "used"
        if kind not in selected:
            continue
        if is_low_information_fragment(content):
            decision = "fragment"
        elif kind == "materials" and is_generic_product_intro_chunk(chunk):
            role = str((entry or {}).get("role") or "")
            themes = set((entry or {}).get("owned_themes") or (entry or {}).get("themes") or [])
            if role != "overview" and not themes.intersection({"monitoring", "inspection", "incident", "quality"}):
                decision = "gated"
        sections = _usage_sections(usage, chunk)
        doc_sections: list[str] = []
        doc_id = str(chunk.get("document_id") or "")
        for item in ((usage or {}).get("chunks") or {}).values():
            if doc_id and str(item.get("document_id") or "") == doc_id:
                doc_sections.extend(item.get("sections") or [])
        if decision == "used" and section_key not in sections:
            tender_exempt = kind == "tender" and _tender_cooldown_exempt(content, entry)
            if not tender_exempt and (len(sections) >= 2 or (kind == "materials" and len(doc_sections) >= 3)):
                decision = "cooldown"
        if decision == "used" and raw_kind == "fault_cases" and sections:
            decision = "cooldown"
        cross_domain = None
        if decision == "used" and kind in ("materials", "history") and industry_profile is not None:
            from icg.domain.industry_profile import strip_foreign_domain
            cross_domain = strip_foreign_domain(content, industry_profile)
            content = str(cross_domain.get("content") or "")
            chunk["content"] = content
            if cross_domain.get("decision") == "cross_domain":
                decision = "cross_domain"
        if decision == "used" and kind == "history" and not _theme_match(content + " " + name, entry):
            decision = "gated"
        if decision == "used" and kind == "history":
            from icg.domain.writing_knowledge_prompt import allowed_identity_names
            foreign = [name for name in foreign_entity_names([content], allowed_identity_names(workflow)) if name]
            if foreign:
                from icg.domain.knowledge_anonymize import scrub_names
                content = scrub_names(content, foreign)
            content = neutralize_history_excerpt(content, workflow=workflow)
            chunk["content"] = content
        if decision == "used" and kind in ("materials", "history"):
            # §3.7 跨产品事实记号净化：认证/异构产品族工具/专属报错码；本标 tech_route
            # 产品族内合法工程标识符豁免（拍板边界修正第 1 条）。
            try:
                scrubbed, scrub_hits = scrub_fact_tokens(content, bid_families=_bid_families, workflow=workflow)
            except Exception:
                scrubbed, scrub_hits = content, []
            if scrub_hits:
                chunk["_fact_scrubbed"] = list(scrub_hits)[:8]
            chunk["content"] = content = scrubbed
        if decision == "used" and kind == "materials":
            # ISSUE-079 外单位防穿透：manuals/fault_cases/products 类企业资料切片同样可能携带
            # 外单位全称（故障报告客户名、案例甲方）与历史具体故障年月日。下游匿名喂料层统一
            # 剥离非本标甲方机构全称与历史日期——不改动检索阶梯，只在喂料前脱敏。
            # 技术参数/指标是合法事实，不在此清洗（与 history 的指标中立化分层）。
            from icg.domain.knowledge_anonymize import scrub_foreign_entities_and_dates
            content = scrub_foreign_entities_and_dates(content, workflow=workflow)
            chunk["content"] = content
            placeholders = len(re.findall(r"〔(?:指标|日期|本标对应平台)〕", content))
            if placeholders and placeholders * 6 / max(1, len(content)) > 0.3:
                decision = "low_value"
        if decision == "used" and kind in ("materials", "history") and target:
            if product_rank[0] == 3:
                has_eligible_exact = True
            elif product_rank[0] <= 1 and has_eligible_exact:
                decision = "product_mismatch"
        if decision == "used" and kind == "history":
            # materials 的未用额度在主线程消费阶段动态让渡给 history，先把候选保住再统一配比。
            if cross_domain and cross_domain.get("stripped"):
                chunk["_cross_domain_stripped"] = len(cross_domain.get("stripped") or [])
                chunk["_foreign_terms"] = list(cross_domain.get("removed_terms") or [])[:8]
            history_pending.append((chunk, name, cid, content))
            continue
        if decision == "used" and kind == "materials" and raw_kind == "fault_cases":
            # §3.6 封板：故障案例不占用手册/产品资料名额；先确定非案例资料与 history
            # 基数，再按 ≤20% 比例挑选高分故障案例，被限额拒收的名额由可用资料递补。
            chunk["_product_match_rank"] = product_rank
            fault_pending.append((chunk, name, cid, content))
            continue
        if decision == "used":
            count_cap, block_cap, group_cap = GROUP_CAPS[kind]
            content = _trim(content, block_cap)
            chunk["content"] = content
            if len(selected[kind]) >= count_cap or group_chars[kind] + len(content) > group_cap:
                decision = "budget"
        if decision == "used":
            selected[kind].append(chunk)
            group_chars[kind] += len(str(chunk.get("content") or ""))
        audit_row = {"kind": kind, "name": name, "chunk_id": cid[:8], "chars": len(content), "decision": decision}
        if cross_domain and cross_domain.get("stripped"):
            audit_row["cross_domain_stripped"] = len(cross_domain.get("stripped") or [])
            audit_row["foreign_terms"] = list(cross_domain.get("removed_terms") or [])[:8]
        if chunk.get("_fact_scrubbed"):
            audit_row["fact_scrubbed"] = list(chunk.get("_fact_scrubbed") or [])
        injected.append(audit_row)

    # §3.6 预算配比：fault_cases ≤ 非故障知识字数 20%（仅限路由允许的节）；可用 history ≥ 50%。
    # 注入顺序（封板）：非案例资料 → history → 故障案例，故障名额不挤占资料。
    from icg.domain.taxonomy_data import route_settings as _route_settings
    _settings = _route_settings()
    min_share = float(_settings.get("history_min_share") or 0.5)

    role = str((entry or {}).get("role") or "")
    service_like = role in {"core_solution", "governance", "delivery_acceptance"} or bool((entry or {}).get("owned_themes"))
    history_cap = HISTORY_BASE_CAP
    if service_like:
        history_cap = min(GROUP_CAPS["history"][2], HISTORY_BASE_CAP + max(0, GROUP_CAPS["materials"][2] - group_chars["materials"]))
    # §3.6：有可用 history 候选时，history 至少占知识预算 50%
    if history_pending:
        combined = GROUP_CAPS["materials"][2] + GROUP_CAPS["history"][2]
        history_cap = max(history_cap, int(min(GROUP_CAPS["history"][2], min_share * combined)))
    history_cap = max(HISTORY_FLOOR_CAP, history_cap)
    # 动态最低历史字数目标：history ≥ min_share × (materials + history) ⇒ history ≥ 资料字数（share=0.5）
    history_min_target = 0
    if history_pending and min_share > 0:
        history_min_target = int(group_chars["materials"] * min_share / max(1e-6, 1.0 - min_share))

    def _safe_cut(text: str, limit: int) -> str:
        """剩余预算内按句末/换行安全截断；找不到安全边界时硬截，绝不整条丢弃。"""
        if limit <= 0:
            return ""
        if len(text) <= limit:
            return text
        window = text[:limit]
        cut = max(window.rfind("。"), window.rfind("；"), window.rfind("！"), window.rfind("？"), window.rfind("\n"))
        return window[:cut + 1].rstrip() if cut >= 20 else window.rstrip()

    for chunk, name, cid, content in history_pending:
        decision = "used"
        content = _trim(content, GROUP_CAPS["history"][1])
        remaining = history_cap - group_chars["history"]
        if len(selected["history"]) >= GROUP_CAPS["history"][0] or len(content) > remaining:
            needed = history_min_target - group_chars["history"]
            take = min(remaining, len(content))
            if needed > 0 and take > 0:
                cut = _safe_cut(content, take)
                if cut:
                    content = cut
                    chunk["content"] = content
                else:
                    decision = "budget"
            else:
                decision = "budget"
        if decision == "used":
            chunk["content"] = content
            selected["history"].append(chunk)
            group_chars["history"] += len(content)
        audit_row = {"kind": "history", "name": name, "chunk_id": cid[:8], "chars": len(content), "decision": decision}
        if chunk.get("_cross_domain_stripped"):
            audit_row["cross_domain_stripped"] = chunk.get("_cross_domain_stripped")
            audit_row["foreign_terms"] = list(chunk.get("_foreign_terms") or [])
        injected.append(audit_row)

    # 故障案例限额：基数 = 已入选非案例资料 + history；按分从高到低挑选，
    # 单条放不下剩余额度即跳过（小切片仍可入选），绝不出现资料 0 注入。
    fault_share = float(_settings.get("fault_cases_max_share") or 0.2)
    fault_cap = (group_chars["materials"] + group_chars["history"]) * fault_share
    # 封板 #5：追加故障案例不得把 history 占比挤到 50% 以下。
    # 由 H/(H+M+F) ≥ share 推得 F ≤ H×(1-share)/share − M（M 为非案例资料字数），
    # 该非历史字数余额与 20% 上限取较小值；余额为负时故障案例一条不进。
    # 仅在实际有 history 入选时约束：零历史命中时 50% 配额无从谈起，不得因此清零故障案例。
    if group_chars["history"] > 0:
        headroom = group_chars["history"] * (1.0 - min_share) / max(1e-6, min_share) - group_chars["materials"]
        fault_cap = min(fault_cap, max(0.0, headroom))
    fault_used = 0
    fault_count = 0
    for chunk, name, cid, content in sorted(fault_pending, key=lambda item: (item[0].get("_product_match_rank", (0, 0)), float(item[0].get("score") or 0)), reverse=True):
        content = _trim(content, GROUP_CAPS["materials"][1])
        if fault_count >= GROUP_CAPS["materials"][0] or fault_used + len(content) > fault_cap:
            injected.append({"kind": "materials", "name": name, "chunk_id": cid[:8],
                             "chars": len(content), "decision": "budget_fault_cap"})
            continue
        chunk["content"] = content
        selected["materials"].append(chunk)
        group_chars["materials"] += len(content)
        fault_used += len(content)
        fault_count += 1
        injected.append({"kind": "materials", "name": name, "chunk_id": cid[:8],
                         "chars": len(content), "decision": "used"})
    return selected, injected


def record_usage(usage: dict | None, section_key: str, selected: dict[str, list[dict]]) -> dict:
    ledger = copy.deepcopy(usage) if isinstance(usage, dict) else {"version": 1, "chunks": {}}
    ledger.setdefault("version", 1)
    chunks = ledger.setdefault("chunks", {})
    for kind, items in (selected or {}).items():
        for chunk in items:
            cid = _chunk_id(chunk)
            if not cid:
                continue
            item = chunks.setdefault(cid, {"kind": kind, "document_id": str(chunk.get("document_id") or ""), "name": str(chunk.get("name") or "")[:80], "sections": []})
            item["kind"] = kind
            item["document_id"] = str(chunk.get("document_id") or item.get("document_id") or "")
            if section_key and section_key not in item.setdefault("sections", []):
                item["sections"].append(section_key)
    return ledger


def usage_without(usage: dict | None, keys: list[str] | set[str] | tuple[str, ...]) -> dict:
    ledger = copy.deepcopy(usage) if isinstance(usage, dict) else {"version": 1, "chunks": {}}
    targets = set(keys or [])
    for cid, item in list((ledger.get("chunks") or {}).items()):
        item["sections"] = [key for key in item.get("sections") or [] if key not in targets]
        if not item["sections"]:
            del ledger["chunks"][cid]
    ledger.setdefault("version", 1)
    ledger.setdefault("chunks", {})
    return ledger


def _registered_product_names(chunks: list[dict]) -> list[str]:
    """从 materials/products 切片元数据收集企业已登记产品名（brand/product_name/model）。"""
    names: list[str] = []
    for chunk in chunks or []:
        meta = chunk.get("meta_fields") or chunk.get("meta") or {}
        if not isinstance(meta, dict):
            continue
        for key in ("product_name", "product_family", "model", "brand"):
            value = str(meta.get(key) or "").strip()
            if value and value not in names:
                names.append(value)
        if len(names) >= 12:
            break
    return names


def render_knowledge_blocks_with_handles(selected: dict[str, list[dict]], workflow: dict | None = None) -> tuple[dict[str, str], dict[str, dict[str, str]]]:
    """渲染匿名知识块并返回 handle_map。文件名、内部 chunk/document id 不进 Prompt。"""
    from icg.domain.knowledge_anonymize import anonymize_selected
    raw_materials = [chunk for chunk in (selected or {}).get("materials") or [] if isinstance(chunk, dict)]
    grouped, handle_map = anonymize_selected(selected or {})
    blocks: dict[str, str] = {}
    headings = {"tender": TENDER_CONSUME_HEADING, "materials": MATERIALS_CONSUME_HEADING, "history": HISTORY_CONSUME_HEADING}
    for kind, items in (grouped or {}).items():
        if not items:
            continue
        lines = [HISTORY_HEADING + "\n" + headings[kind]] if kind == "history" else [headings[kind]]
        if kind == "materials":
            # ISSUE-083 PR-2 §4.3：企业资料块注入「本公司可写的产品清单」——
            # 来自已登记 products/materials 文档元数据；空则显式提示待人工补充，
            # 模型不得凭记忆写产品名。
            names = _registered_product_names(raw_materials)
            if names:
                lines.append("本公司可写的产品清单：" + "、".join(names) + "。清单外产品名不得写。")
            else:
                lines.append("产品清单待人工补充：企业库未登记产品名，本节不得写任何具体产品/型号名。")
        for chunk in items:
            content = str(chunk.get("content") or "").strip()
            if not content:
                continue
            if kind == "tender":
                tag = str(chunk.get("cite_tag") or chunk.get("tag") or "[标:]")
                lines.append(f"{tag} {content}")
            else:
                lines.append(f"{chunk.get('anon_handle') or ''} {content}".strip())
        if len(lines) > 1:
            blocks[kind] = "\n".join(lines)
    return blocks, handle_map


def render_knowledge_blocks(selected: dict[str, list[dict]], workflow: dict | None = None) -> dict[str, str]:
    blocks, _handles = render_knowledge_blocks_with_handles(selected, workflow)
    return blocks
