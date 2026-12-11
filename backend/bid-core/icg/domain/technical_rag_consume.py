# 为什么有这个文件：把 RAG 检索结果进 Prompt 的消费决策从检索动作中拆出。
# 它解决什么问题：同一切片被并发章节反复注入、产品简介越界、历史标书事实串标，且丢弃原因不可追溯。
from __future__ import annotations

import copy
import re
from typing import Any

from icg.domain.text_normalization import collapse_cjk_spaces
from icg.domain.writing_knowledge_prompt import HISTORY_HEADING, MATERIALS_HEADING, TENDER_HEADING, foreign_entity_names, retrieved_chunk_dataset_kind

HISTORY_CONSUME_HEADING = "公司过往同类服务响应参考：优先复用其中成熟的响应方案、服务流程与保障机制；〔指标〕〔日期〕〔本标对应平台〕不得照填，具体甲方名称、数量、工期与技术指标一律以本标全局项目事实为准；不得作为正式附着证据。"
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


def select_for_prompt(chunks: list[dict], *, section_key: str, entry: dict | None, usage: dict | None, workflow: dict | None, industry_profile: dict | None = None) -> tuple[dict[str, list[dict]], list[dict]]:
    """按 fragment → gate → cooldown → 故障一次性 → 主题 → 去事实化 → 字数/条数上限消费切片。"""
    from icg.domain.technical_rag import is_generic_product_intro_chunk
    from icg.domain.writing_knowledge_prompt import neutralize_history_excerpt
    selected: dict[str, list[dict]] = {"tender": [], "materials": [], "history": []}
    injected: list[dict] = []
    group_chars = {"tender": 0, "materials": 0, "history": 0}
    history_pending: list[tuple[dict, str, str, str]] = []
    for original in chunks or []:
        if not isinstance(original, dict):
            original = {
                key: getattr(original, key)
                for key in ("chunk_id", "id", "document_id", "dataset_kind", "name", "content", "cite_tag", "tag", "score", "reference_only", "meta_fields")
                if hasattr(original, key)
            }
            if not original.get("chunk_id") and getattr(original, "chunk_ids", None):
                original["chunk_id"] = original.get("chunk_ids")[0]
        chunk = copy.deepcopy(original)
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
        if decision == "used" and kind == "history":
            # materials 的未用额度在主线程消费阶段动态让渡给 history，先把候选保住再统一配比。
            if cross_domain and cross_domain.get("stripped"):
                chunk["_cross_domain_stripped"] = len(cross_domain.get("stripped") or [])
                chunk["_foreign_terms"] = list(cross_domain.get("removed_terms") or [])[:8]
            history_pending.append((chunk, name, cid, content))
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
        injected.append(audit_row)

    role = str((entry or {}).get("role") or "")
    service_like = role in {"core_solution", "governance", "delivery_acceptance"} or bool((entry or {}).get("owned_themes"))
    history_cap = HISTORY_BASE_CAP
    if service_like:
        history_cap = min(GROUP_CAPS["history"][2], HISTORY_BASE_CAP + max(0, GROUP_CAPS["materials"][2] - group_chars["materials"]))
    history_cap = max(HISTORY_FLOOR_CAP, history_cap)
    for chunk, name, cid, content in history_pending:
        decision = "used"
        content = _trim(content, GROUP_CAPS["history"][1])
        chunk["content"] = content
        if len(selected["history"]) >= GROUP_CAPS["history"][0] or group_chars["history"] + len(content) > history_cap:
            decision = "budget"
        else:
            selected["history"].append(chunk)
            group_chars["history"] += len(content)
        audit_row = {"kind": "history", "name": name, "chunk_id": cid[:8], "chars": len(content), "decision": decision}
        if chunk.get("_cross_domain_stripped"):
            audit_row["cross_domain_stripped"] = chunk.get("_cross_domain_stripped")
            audit_row["foreign_terms"] = list(chunk.get("_foreign_terms") or [])
        injected.append(audit_row)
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


def render_knowledge_blocks_with_handles(selected: dict[str, list[dict]], workflow: dict | None = None) -> tuple[dict[str, str], dict[str, dict[str, str]]]:
    """渲染匿名知识块并返回 handle_map。文件名、内部 chunk/document id 不进 Prompt。"""
    from icg.domain.knowledge_anonymize import anonymize_selected
    grouped, handle_map = anonymize_selected(selected or {})
    blocks: dict[str, str] = {}
    headings = {"tender": TENDER_CONSUME_HEADING, "materials": MATERIALS_CONSUME_HEADING, "history": HISTORY_CONSUME_HEADING}
    for kind, items in (grouped or {}).items():
        if not items:
            continue
        lines = [HISTORY_HEADING + "\n" + headings[kind]] if kind == "history" else [headings[kind]]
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
