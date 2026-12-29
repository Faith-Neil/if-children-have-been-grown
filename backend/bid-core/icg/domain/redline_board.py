# 为什么有这个文件：覆盖视图需要把任务级风险聚成可处理的三类红线台，而不是逐条复制告警。
# 它解决什么问题：技术废标/负偏离、跨章核心数值冲突、人工补录与商务拍板共用只读聚合口径；
# 每条组都给出受影响节、代表原文和处理入口，且不改变正文或工作流事实。

from __future__ import annotations

import hashlib
import re
from typing import Any

CATEGORY_ORDER = ("technical_redline", "numeric_conflict", "manual_completion")
CATEGORY_TITLES = {
    "technical_redline": "技术废标红线 / 负偏离阻断",
    "numeric_conflict": "跨章核心数值冲突",
    "manual_completion": "人工补录与商务拍板",
}
_VOLUME_SECTION = {"key": "", "number": "", "title": "全卷", "body": ""}
PREAMBLE_SECTION_KEY = "document:preamble"
_PREAMBLE_SECTION = {"key": PREAMBLE_SECTION_KEY, "number": "", "title": "卷首导语", "body": ""}


def _sha(text: str, length: int = 10) -> str:
    return hashlib.sha1(str(text or "").encode("utf-8")).hexdigest()[:length]


def _compact(text: str) -> str:
    return re.sub(r"[\s、，,；;。.（）()【】\[\]/|]+", "", str(text or ""))


def _section_ref(section: dict) -> dict[str, str]:
    return {
        "key": str(section.get("key") or ""),
        "number": str(section.get("number") or ""),
        "title": str(section.get("title") or ""),
    }


def _sections(outline: dict | None, content: str) -> list[dict]:
    from icg.domain.technical_volume import (
        _boundary, _leaf_key, normalize_heading_line, outline_heading_markers, section_body,
    )

    outline = outline or {}
    content = str(content or "")
    markers = outline_heading_markers(outline)
    raw_lines = content.splitlines(keepends=True)
    lines = [line.rstrip(chr(13) + chr(10)) for line in raw_lines]
    offsets: list[int] = []
    position = 0
    for raw in raw_lines:
        offsets.append(position)
        position += len(raw)

    def char_offset(line_index: int) -> int:
        return offsets[line_index] if line_index < len(offsets) else len(content)

    found: list[dict] = []
    from icg.domain.technical_verifier import _leaf_verify_key

    headings = list(outline.get("headings") or [])

    def hierarchy_leaf(index: int) -> bool:
        try:
            level = int((headings[index] or {}).get("level") or 1)
        except (TypeError, ValueError):
            level = 1
        for later in headings[index + 1:]:
            try:
                later_level = int((later or {}).get("level") or 1)
            except (TypeError, ValueError):
                later_level = 1
            if later_level <= level:
                return True
            if later_level > level:
                return False
        return True

    for index, heading in enumerate(headings):
        if not (heading.get("task_id") or heading.get("requirement_id")):
            genre = str(heading.get("rendering_genre") or "narrative")
            semantic_leaf = bool(
                heading.get("scoring_item_id") or heading.get("form_template_id") or genre != "narrative"
            )
            if not (semantic_leaf and hierarchy_leaf(index)):
                continue
        key = _leaf_key(heading)
        verify_key = _leaf_verify_key(heading)
        number = str(heading.get("number") or "")
        title = str(heading.get("title") or "")
        marker = normalize_heading_line(f"{number} {title}")
        start_line = next((index + 1 for index, line in enumerate(lines) if normalize_heading_line(line) == marker), None)
        end_line = len(lines)
        if start_line is not None:
            end_line = next((index for index in range(start_line, len(lines)) if _boundary(lines[index], markers)), len(lines))
        found.append({
            "key": key,
            "verify_key": verify_key,
            "number": number,
            "title": title,
            "heading": heading,
            "body": section_body(content, number, title, markers),
            "char_start": char_offset(start_line) if start_line is not None else len(content),
            "char_end": char_offset(end_line),
        })
    if not found and content.strip():
        found.append({**_VOLUME_SECTION, "key": "document", "title": "全文", "heading": {}, "body": content,
                      "char_start": 0, "char_end": len(content)})
    return found


def _preamble_section(content: str, sections: list[dict], position: int) -> dict | None:
    """识别首个已定位标题之前的导语区，给卷首断链提供可跳转目标。"""
    content = str(content or "")
    starts = []
    for item in sections:
        if str(item.get("key") or "") == "document":
            continue
        try:
            start = int(item.get("char_start") or 0)
        except (TypeError, ValueError):
            continue
        if 0 <= start < len(content):
            starts.append(start)
    if not starts:
        return None
    boundary = min(starts)
    if position < boundary:
        return {**_PREAMBLE_SECTION, "body": content[:position]}
    return None


def _slot_fact_key(slot: Any, *, include_severity: bool = False) -> str:
    dimension = str(getattr(slot, "dimension", "") or "")
    kind = str(getattr(slot, "kind", "") or "")
    if kind == "sla":
        base = f"sla.{dimension or 'unknown'}"
    elif kind == "headcount":
        base = "headcount.onsite" if dimension == "onsite_staff_count" else f"headcount.{dimension or 'unknown'}"
    elif kind == "cadence":
        base = f"frequency.{dimension or 'unknown'}"
    else:
        base = f"{kind or 'metric'}.{dimension or 'unknown'}"
    severity = str(getattr(slot, "severity", "") or "")
    if include_severity and severity and severity != "general":
        return f"{base}.{severity}"
    return base


def _metric_slots(text: str) -> list[Any]:
    from icg.domain.metric_slots import cadence_slots, headcount_slots, memoized_sla_slots

    return [*memoized_sla_slots(text), *headcount_slots(text), *cadence_slots(text)]


def _fact_key_for_text(text: str, *, prefix: str = "fact") -> str:
    blob = str(text or "")
    slots = _metric_slots(blob)
    if slots:
        return _slot_fact_key(slots[0])
    compact = _compact(blob)
    if re.search(r"资质|证书|认证", compact):
        return "qualification.evidence"
    if re.search(r"案例|业绩|项目经验", compact):
        return "case.evidence"
    if re.search(r"承诺|拍板|商务", compact):
        return "commitment.business"
    return f"{prefix}.{_sha(compact, 8) if compact else 'unknown'}"


def _action(kind: str, label: str, target: str = "") -> dict[str, str]:
    return {"kind": kind, "label": label, "target": str(target or "")}


def _add_group_item(
    groups: dict[tuple[str, str, str, str], dict],
    *,
    category: str,
    root_cause: str,
    fact_key: str,
    section: dict | None,
    quote: str,
    detail: str,
    action: dict[str, str],
    value: str = "",
    entry_id: str = "",
    identity: str = "",
    section_refs: list[dict] | None = None,
    item_section: str = "",
    task_id: str = "",
    warning: str = "",
) -> None:
    section = section or _VOLUME_SECTION
    section_key = str(section.get("key") or "")
    key = (category, root_cause, fact_key, section_key)
    group = groups.get(key)
    if group is None:
        group = {
            "category": category,
            "root_cause_code": root_cause,
            "fact_key": fact_key,
            "section": section_key,
            "items": [],
            "action": action,
            "section_refs": [],
            "_seen": set(),
        }
        groups[key] = group
    marker = identity or "|".join([section_key, quote[:160], detail[:160], value, entry_id])
    if marker in group["_seen"]:
        return
    group["_seen"].add(marker)
    refs = list(section_refs or [])
    if section_key and not refs:
        refs = [section]
    for ref in refs:
        public = _section_ref(ref)
        if public not in group["section_refs"]:
            group["section_refs"].append(public)
    item = {
        "section": str(item_section or section.get("title") or ""),
        "quote": str(quote or "")[:240],
        "detail": str(detail or "")[:300],
    }
    if value:
        item["value"] = str(value)
    if entry_id:
        item["entry_id"] = str(entry_id)
    if task_id:
        item["task_id"] = str(task_id)
    if warning:
        item["warning"] = str(warning)
    group["items"].append(item)


def _finish_groups(groups: dict[tuple[str, str, str, str], dict]) -> list[dict]:
    finished: list[dict] = []
    for (category, root_cause, fact_key, section), group in groups.items():
        items = list(group.get("items") or [])
        quote = next((str(item.get("quote") or "") for item in items if item.get("quote")), "")
        group_id = "rlg-" + _sha("|".join([category, root_cause, fact_key, section, quote]), 14)
        finished.append({
            "id": group_id,
            "category": category,
            "root_cause_code": root_cause,
            "fact_key": fact_key,
            "section": section,
            "sections": list(group.get("section_refs") or []),
            "count": len(items),
            "quote": quote,
            "action": dict(group.get("action") or {}),
            "items": items[:20],
        })
    return finished


def _collect_constraint_redlines(workflow: dict, sections: list[dict], groups: dict) -> None:
    from icg.domain.technical_constraint_check import evaluate_volume
    from icg.domain.technical_digest import triage_rejection_item
    from icg.domain.technical_verifier import _rows_for_leaf

    check_sections: list[dict] = []
    for section in sections:
        heading = section.get("heading") or {}
        check_sections.append({
            "key": section.get("key"), "title": section.get("title"),
            "rows": _rows_for_leaf(workflow, heading), "body": section.get("body") or "",
        })
    check = evaluate_volume(workflow, check_sections)
    by_title = {str(section.get("title") or ""): section for section in sections}

    for item in check.get("missing") or []:
        line = str(item.get("text") or "").strip()
        if not line:
            continue
        if str(item.get("level") or "") == "L0" and triage_rejection_item({"text": line, "quote": line}) != "tech_redline":
            continue
        unaddressed = str(item.get("reason") or "") == "unaddressed"
        root = "redline_unaddressed" if unaddressed else "negative_deviation"
        section = by_title.get(str(item.get("section") or ""), _VOLUME_SECTION)
        detail = "技术废标红线未在正文中形成实质响应" if unaddressed else "正文表述否定、放宽或未实质满足技术废标红线"
        refs = list(sections) if unaddressed else [section]
        target = str(section.get("key") or (sections[0].get("key") if sections else "") or "")
        _add_group_item(
            groups,
            category="technical_redline", root_cause=root, fact_key=_fact_key_for_text(line, prefix="redline"),
            section=section, quote=line, detail=detail,
            action=_action("jump_section", "跳到对应章节处理", target),
            identity=f"{root}|{section.get('key')}|{_compact(line)}",
            section_refs=refs,
        )

    for conflict in check.get("conflicts") or []:
        line = str(conflict.get("text") or "").strip()
        if not line or triage_rejection_item({"text": line, "quote": line}) != "tech_redline":
            continue
        refs = [by_title[title] for title in conflict.get("sections") or [] if title in by_title]
        values = "、".join(str(value) for value in conflict.get("values") or [])
        _add_group_item(
            groups,
            category="technical_redline", root_cause="redline_conflict", fact_key=_fact_key_for_text(line, prefix="redline"),
            section=_VOLUME_SECTION, quote=line,
            detail=f"同一技术红线在不同章节出现互相矛盾的承诺：{values}",
            action=_action("jump_section", "跳到冲突章节核对", str((refs[0] or {}).get("key") or "") if refs else ""),
            identity=f"redline_conflict|{_compact(line)}|{values}",
            section_refs=refs,
        )


def _collect_evidence_gate(
    workflow: dict,
    sections: list[dict],
    groups: dict,
    *,
    content: str = "",
    chapter_id: str = "",
    materials: str = "",
    releases: dict | None = None,
    release_fingerprint: str | None = None,
) -> None:
    from icg.domain.check_orchestrator import release_record_for
    from icg.domain.evidence_gate import GATE_ISSUE_CODE, INTERNAL_HARD_CATEGORIES, hit_key_for, scan_body

    text = str(content or "")
    if not text.strip():
        return
    for hit in scan_body(text, workflow=workflow, materials=materials):
        category = str(hit.get("category") or "")
        if not category or category == "commitment_t2_pending":
            continue
        raw_excerpt = str(hit.get("excerpt") or "")
        quote = raw_excerpt.strip()
        message = str(hit.get("message") or "Evidence Gate 命中未闭环证据缺口")
        hit_key = hit_key_for(hit, category)
        issue = {
            "code": GATE_ISSUE_CODE,
            "chapter_id": chapter_id,
            "severity": "blocker" if category in INTERNAL_HARD_CATEGORIES else "warning",
            "message": message,
            "details": {"quote": raw_excerpt[:200], "hit_key": hit_key},
        }
        if release_record_for(issue, releases or {}, fingerprint=release_fingerprint):
            continue
        span = hit.get("span")
        section = _VOLUME_SECTION
        if span:
            start_at = int(span[0])
            section = next(
                (
                    item for item in sections
                    if int(item.get("char_start") or 0) <= start_at < int(item.get("char_end") or 0)
                ),
                _VOLUME_SECTION,
            )
        if category == "placeholder_gap":
            _add_group_item(
                groups,
                category="manual_completion", root_cause="placeholder_gap", fact_key=_placeholder_fact(quote),
                section=section, quote=quote,
                detail=message or "正文遗留人工补录占位",
                action=_action("jump_section", "跳到占位符所在章节补录", str(section.get("key") or "")),
                identity=f"placeholder|{hit_key}",
            )
            continue
        fact_key = _fact_key_for_text(" ".join(part for part in (quote, message) if part), prefix="evidence")
        _add_group_item(
            groups,
            category="technical_redline", root_cause=f"evidence_gate.{category}", fact_key=fact_key,
            section=section, quote=quote, detail=message,
            action=_action("release_gate", "核验证据或按审计流程放行", f"{section.get('key') or ''}:{category}"),
            identity=f"gate|{hit_key}",
        )


def _interval_identity(slot: Any) -> tuple[float | None, float | None, str]:
    value = slot.value
    return (value.low, value.high, value.unit)


def _collect_numeric_conflicts(sections: list[dict], groups: dict) -> None:
    from icg.domain.metric_slots import compare, format_interval

    slot_groups: dict[tuple[str, str, str, str], list[tuple[dict, Any]]] = {}
    for section in sections:
        body = str(section.get("body") or "")
        if not body.strip():
            continue
        seen_in_section: set[tuple[str, str, str, float | None, float | None, str]] = set()
        for slot in _metric_slots(body):
            key = (str(slot.kind), str(slot.dimension), str(slot.severity), str(slot.value.unit))
            identity = (*key, *_interval_identity(slot))
            if identity in seen_in_section:
                continue
            seen_in_section.add(identity)
            slot_groups.setdefault(key, []).append((section, slot))

    for (kind, dimension, severity, unit), rows in slot_groups.items():
        sections_involved = {str(section.get("key") or "") for section, _slot in rows}
        values = {_interval_identity(slot) for _section, slot in rows}
        if len(sections_involved) < 2 or len(values) < 2:
            continue
        representatives: list[Any] = []
        seen_values: set[tuple[float | None, float | None, str]] = set()
        for _section, slot in rows:
            identity = _interval_identity(slot)
            if identity in seen_values:
                continue
            seen_values.add(identity)
            representatives.append(slot)
        incompatible = False
        for index, left in enumerate(representatives):
            for right in representatives[index + 1:]:
                if compare(left, right) != "ok" or compare(right, left) != "ok":
                    incompatible = True
                    break
            if incompatible:
                break
        if not incompatible:
            continue
        first_slot = rows[0][1]
        fact_key = _slot_fact_key(first_slot, include_severity=True)
        refs: list[dict] = []
        for section, slot in rows:
            if section not in refs:
                refs.append(section)
            value = format_interval(slot.value)
            _add_group_item(
                groups,
                category="numeric_conflict", root_cause="cross_section_numeric_conflict", fact_key=fact_key,
                section=_VOLUME_SECTION, quote=str(slot.quote or slot.value.raw or "")[:240],
                detail=f"跨章同一核心数值口径不一致：{dimension}/{severity} 在本节取 {value}",
                action=_action("jump_section", "跳到数值冲突章节", str((rows[0][0] or {}).get("key") or "")),
                value=value,
                identity=f"numeric|{kind}|{dimension}|{severity}|{unit}|{section.get('key')}|{value}",
                section_refs=refs,
                item_section=str(section.get("title") or ""),
            )


def _placeholder_fact(excerpt: str) -> str:
    text = str(excerpt or "")
    if "资质占位符" in text:
        return "placeholder.qualification"
    if "待商务确认" in text:
        return "placeholder.business_decision"
    return "placeholder.manual_completion"


def _obj_get(value: Any, key: str, default: Any = None) -> Any:
    if isinstance(value, dict):
        return value.get(key, default)
    return getattr(value, key, default)


def _flatten_text_values(value: Any) -> list[str]:
    if value is None or isinstance(value, bool):
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, dict):
        out: list[str] = []
        for item in value.values():
            out.extend(_flatten_text_values(item))
        return out
    if isinstance(value, (list, tuple, set)):
        out = []
        for item in value:
            out.extend(_flatten_text_values(item))
        return out
    return [str(value)] if str(value).strip() else []


def _normalize_phrase_text(text: str) -> str:
    blob = re.sub(r"\*+", "", str(text or "").lower())
    blob = re.sub(r"[\s　、，,。；;：:！!？?（）()【】\[\]《》<>「」『』\"'“”‘’/\\|._~`#>-]+", "", blob)
    for word in ("相关", "方面", "进行", "的", "了", "及", "与", "和", "并", "或"):
        blob = blob.replace(word, "")
    return blob


def _phrase_present(phrase: str, text: str) -> bool:
    key = _normalize_phrase_text(phrase)
    if len(key) < 2:
        return False
    return key in _normalize_phrase_text(text)


def _phrase_list(value: Any) -> list[str]:
    raw: list[str] = []
    if isinstance(value, str):
        raw = [piece for piece in re.split(r"[、，,；;/|\n]+", value) if piece.strip()]
    elif isinstance(value, (list, tuple, set)):
        for item in value:
            if isinstance(item, str):
                raw.append(item)
            elif isinstance(item, (list, tuple, set)):
                raw.extend(str(piece) for piece in item if isinstance(piece, str))
    out: list[str] = []
    seen: set[str] = set()
    for item in raw:
        phrase = re.sub(r"\s+", "", str(item or "")).strip("。；;，,、：: ")
        if not phrase:
            continue
        key = _normalize_phrase_text(phrase)
        if len(key) < 2 or key in seen:
            continue
        seen.add(key)
        out.append(phrase)
    return out


def _derive_required_phrases(text: str) -> list[str]:
    """存量评分行缺五件套时的轻量兼容派生；只取“围绕/包含/涵盖/针对”后的并列宾语。"""
    blob = str(text or "")
    found: list[str] = []
    noise = (
        "方案合理", "内容完整", "得满分", "酌情扣分", "横向对比", "评分标准", "评标办法",
        "评分", "得分", "扣分", "不得分", "满分", "分值", "完全响应", "完全符合", "优秀", "良好", "合格", "不合格",
    )
    for match in re.finditer(r"(?:围绕|包含|涵盖|针对|包括|须包含|应包含)([^。；;：:]{4,160})", blob):
        segment = match.group(1)
        for piece in re.split(r"[、，,／/]|及|和|或", segment):
            phrase = re.sub(r"^[（(]?[一二三四五六七八九十\d]+[）).、]?\s*", "", str(piece or "")).strip(" ：:，,。；;、")
            phrase = re.sub(r"[:：]\s*$", "", phrase)
            for tail in ("进行评审", "进行打分", "予以评审", "评审", "等内容", "内容"):
                if phrase.endswith(tail) and len(phrase) > len(tail) + 1:
                    phrase = phrase[:-len(tail)]
            key = _normalize_phrase_text(phrase)
            if 3 <= len(key) <= 24 and not any(word in phrase for word in noise) and not re.search(r"\d+(?:\.\d+)?\s*分(?!钟)", phrase):
                found.append(phrase)
    return _phrase_list(found)


def _scoring_rows(workflow: dict) -> list[Any]:
    digest = (workflow or {}).get("tender_digest") or {}
    rows = digest.get("scoring") if isinstance(digest, dict) else None
    if rows:
        return list(rows)
    return list((workflow or {}).get("scoring_rows") or [])


def _single_scoring_context(workflow: dict, heading: dict) -> dict[str, Any] | None:
    scoring_id = str((heading or {}).get("scoring_item_id") or "").strip()
    if not scoring_id:
        return None
    wanted = re.sub(r"[^0-9A-Za-z]", "", scoring_id.upper())
    heading_phrases = _phrase_list((heading or {}).get("required_phrases") or [])
    for row in _scoring_rows(workflow):
        row_id = str(_obj_get(row, "id", "") or "").strip()
        matched_sub: Any = None
        candidates = {row_id}
        candidates.update(str(point.get("id") or "") for point in (_obj_get(row, "points", []) or []) if isinstance(point, dict))
        for sub in _obj_get(row, "sub_items", []) or []:
            local_id = str(_obj_get(sub, "sub_id", "") or _obj_get(sub, "id", "") or "").strip()
            digest_id = str(_obj_get(sub, "digest_id", "") or "").strip()
            explicit_id = str(_obj_get(sub, "scoring_item_id", "") or _obj_get(sub, "id", "") or "").strip()
            full_id = f"{row_id}.{local_id}" if row_id and local_id and not local_id.startswith(row_id + ".") else local_id
            hyphen_id = f"{row_id}-{local_id}" if row_id and local_id and not local_id.startswith(row_id + "-") else local_id
            sub_candidates = {item for item in (local_id, digest_id, explicit_id, full_id, hyphen_id) if item}
            if wanted and wanted in {re.sub(r"[^0-9A-Za-z]", "", item.upper()) for item in sub_candidates}:
                matched_sub = sub
                candidates.update(sub_candidates)
                break
        matched = bool(wanted and wanted in {re.sub(r"[^0-9A-Za-z]", "", item.upper()) for item in candidates if item})
        if not matched:
            continue
        if matched_sub is not None:
            from icg.domain.scoring_table import subitem_required_phrases
            local = {
                "title": _obj_get(matched_sub, "title", ""),
                "criteria": _obj_get(matched_sub, "criteria", ""),
                "required_phrases": _obj_get(matched_sub, "required_phrases", []),
            }
            phrases = _phrase_list(subitem_required_phrases(local) or _obj_get(matched_sub, "required_phrases", []) or [])
        else:
            phrases = list(heading_phrases) or _phrase_list(_obj_get(row, "required_phrases", []) or [])
            if not phrases:
                basis = "\n".join(str(part or "") for part in (_obj_get(row, "parent_summary", ""), _obj_get(row, "criteria", "")))
                phrases = _derive_required_phrases(basis)
        return {
            "id": scoring_id,
            "row": row,
            "sub_item": matched_sub,
            "phrases": phrases,
            "response_mode": str(_obj_get(matched_sub, "response_mode", "") or _obj_get(row, "response_mode", "") or "narrative"),
            "volume": str(_obj_get(row, "volume", "") or "technical"),
        }
    if heading_phrases:
        return {
            "id": scoring_id, "row": None, "sub_item": None, "phrases": heading_phrases,
            "response_mode": "narrative", "volume": "technical",
        }
    return None


def scoring_contexts_for_heading(workflow: dict, heading: dict) -> list[dict[str, Any]]:
    """Scoring atom ownership is independent of scoring-mirror vs topic mode."""
    direct = _single_scoring_context(workflow, heading)
    if direct:
        return [direct]
    refs = {str(ref) for key in ("score_refs", "digest_refs", "requirement_ids", "mount_ids")
            for ref in (heading.get(key) or []) if ref}
    tasks = (workflow or {}).get("response_tasks") or {}
    task = tasks.get(heading.get("task_id"), {}) if isinstance(tasks, dict) else {}
    refs.update(str(ref) for ref in task.get("digest_refs") or [])
    contexts = []
    for row in _scoring_rows(workflow):
        if str(_obj_get(row, "volume", "") or "technical") != "technical":
            continue
        ids = {str(_obj_get(row, "id", "") or ""), str(_obj_get(row, "digest_id", "") or "")}
        ids.update(str(item) for item in _obj_get(row, "requirement_ids", []) or [])
        for point in _obj_get(row, "points", []) or []:
            ids.add(str(_obj_get(point, "id", "") or ""))
            ids.update(str(item) for item in _obj_get(point, "requirement_ids", []) or [])
        matched_subs = []
        for sub in _obj_get(row, "sub_items", []) or []:
            sub_ids = {str(_obj_get(sub, key, "") or "") for key in ("id", "sub_id", "digest_id", "scoring_item_id")}
            sub_ids.update(str(item) for item in _obj_get(sub, "requirement_ids", []) or [])
            if refs & (sub_ids - {""}):
                matched_subs.append(sub)
        if matched_subs:
            for sub in matched_subs:
                from icg.domain.scoring_table import subitem_required_phrases
                payload = {"title": _obj_get(sub, "title", ""), "criteria": _obj_get(sub, "criteria", ""),
                           "required_phrases": _obj_get(sub, "required_phrases", [])}
                contexts.append({"id": str(_obj_get(sub, "digest_id", "") or _obj_get(sub, "sub_id", "")),
                    "phrases": _phrase_list(subitem_required_phrases(payload)), "volume": "technical",
                    "response_mode": str(_obj_get(sub, "response_mode", "") or _obj_get(row, "response_mode", "") or "narrative")})
        elif refs & (ids - {""}):
            context = _single_scoring_context(workflow, {**heading, "scoring_item_id": _obj_get(row, "id", "")})
            if context:
                contexts.append(context)
    return contexts


def _scoring_context_for_heading(workflow: dict, heading: dict) -> dict[str, Any] | None:
    contexts = [item for item in scoring_contexts_for_heading(workflow, heading)
                if item.get("response_mode") in ("narrative", "hybrid") and item.get("volume") == "technical"]
    if not contexts:
        return None
    return {**contexts[0], "phrases": list(dict.fromkeys(phrase for item in contexts for phrase in item.get("phrases", [])))}


def _is_numbered_subheading(line: str) -> bool:
    return bool(re.match(r"^\s*(?:#{1,4}\s*)?(?:\d+(?:\.\d+){1,5}|[一二三四五六七八九十]{1,3}[、．.])\s*\S+", str(line or "")))


def _table_cells(line: str) -> list[str] | None:
    stripped = str(line or "").strip()
    if "|" not in stripped:
        return None
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    cells = [cell.strip() for cell in stripped.split("|")]
    return cells if len(cells) >= 2 and any(cells) else None


def _is_table_separator(cells: list[str]) -> bool:
    return all(re.fullmatch(r":?-{3,}:?", re.sub(r"\s+", "", cell or "")) for cell in cells)


def _leading_table_first_column(body: str) -> list[str]:
    lines = str(body or "").splitlines()
    index = 0
    while index < len(lines) and not lines[index].strip():
        index += 1
    if index >= len(lines) or _table_cells(lines[index]) is None:
        return []
    first_column: list[str] = []
    while index < len(lines):
        cells = _table_cells(lines[index])
        if cells is None:
            break
        if not _is_table_separator(cells) and cells[0].strip():
            first_column.append(cells[0])
        index += 1
    return first_column


def _first_paragraph_prefix(body: str, limit: int = 160) -> str:
    """First paragraph, excluding headings and tables; strip Markdown bold in character count."""
    lines = []
    for line in str(body or "").splitlines():
        stripped = line.strip()
        if not stripped or _table_cells(stripped) is not None or _is_numbered_subheading(stripped) or stripped.startswith("#"):
            if lines:
                break
            continue
        lines.append(stripped)
    return "\n".join(lines)


def _visual_anchor_blob(section: dict) -> str:
    body = str(section.get("body") or "")
    subheadings = [line.strip() for line in body.splitlines() if _is_numbered_subheading(line) or re.match(r"^\s*#{1,6}\s+", line)]
    para = _first_paragraph_prefix(body)
    bold_prefix = [
        match.group(1) for match in re.finditer(r"\*\*([^*\n]+)\*\*", para)
        if len(re.sub(r"\*\*", "", para[:match.end()])) <= 160
    ]
    pieces = [str(section.get("title") or ""), *subheadings, *bold_prefix, *_leading_table_first_column(body)]
    return "\n".join(piece for piece in pieces if piece)


def _collect_scoring_visual(workflow: dict, sections: list[dict], groups: dict) -> None:
    for section in sections:
        heading = section.get("heading") or {}
        context = _scoring_context_for_heading(workflow, heading)
        if not context:
            continue
        rendering_genre = str(heading.get("rendering_genre") or "narrative")
        if rendering_genre in ("commitment_letter", "deviation_table"):
            continue  # 信函/偏离表由形式合规检查负责；structured_table 仍按设计做评分目视锚点检查。
        if str(context.get("response_mode") or "narrative") not in ("narrative", "hybrid"):
            continue
        if str(context.get("volume") or "technical") != "technical":
            continue
        phrases = list(context.get("phrases") or [])
        if not phrases:
            continue
        body = str(section.get("body") or "")
        full_blob = str(section.get("title") or "") + "\n" + body
        visual_blob = _visual_anchor_blob(section)
        missing = [phrase for phrase in phrases if not _phrase_present(phrase, full_blob)]
        buried = [phrase for phrase in phrases if phrase not in missing and not _phrase_present(phrase, visual_blob)]
        fact_key = f"scoring.{context.get('id') or section.get('key') or 'unknown'}"
        for phrase in missing:
            _add_group_item(
                groups,
                category="technical_redline", root_cause="scoring_phrase_missing", fact_key=fact_key,
                section=section, quote=phrase,
                detail=f"评分要素「{phrase}」未出现在本节标题或正文中",
                action=_action("jump_section", "跳到该节补写评分要素", str(section.get("key") or "")),
                identity=f"score-missing|{section.get('key')}|{_normalize_phrase_text(phrase)}",
                item_section=str(section.get("title") or ""), task_id=str(heading.get("task_id") or ""),
            )
        for phrase in buried:
            _add_group_item(
                groups,
                category="manual_completion", root_cause="scoring_visual_buried", fact_key=fact_key,
                section=section, quote=phrase,
                detail=f"评分要素「{phrase}」仅在正文后部出现，未在标题、编号子标题、首段前 160 字加粗核心句或节首顶置表首列露出",
                action=_action("jump_section", "跳到该节提炼目视锚点", str(section.get("key") or "")),
                identity=f"score-buried|{section.get('key')}|{_normalize_phrase_text(phrase)}",
                item_section=str(section.get("title") or ""), task_id=str(heading.get("task_id") or ""),
            )


def _form_requirements(workflow: dict) -> list[Any]:
    rows = list((workflow or {}).get("form_requirements") or [])
    if rows:
        return rows
    nested = (workflow or {}).get("form_template_extract") or {}
    if isinstance(nested, dict):
        return list(nested.get("form_requirements") or [])
    return []


def _form_requirement_index(workflow: dict) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for item in _form_requirements(workflow):
        template_id = str(_obj_get(item, "template_id", "") or _obj_get(item, "id", "") or "").strip()
        if template_id:
            out[template_id] = item
    return out


def _commitment_missing_elements(body: str, form: Any) -> list[str]:
    text = str(body or "")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    salutation = str(_obj_get(form, "salutation", "") or "")
    has_salutation = bool(re.search(r"(?m)^\s*(?:致\s*[:：]|[^\n]{0,30}敬启者\s*[:：]?)", text))
    if not has_salutation and salutation:
        custom = re.sub(r"\{[^}]+\}", "", salutation).strip(" ：:")
        has_salutation = len(custom) >= 2 and _phrase_present(custom, "\n".join(lines[:2]))

    mandates = _phrase_list(_obj_get(form, "body_mandates", []) or [])
    numbered = [line for line in lines if re.match(r"^(?:[一二三四五六七八九十]+|\d+)[、．.、]\s*\S", line)]
    has_body = all(any(_phrase_present(item, line) for line in numbered) for item in mandates) if mandates else False
    if not has_body and not mandates:
        promise_lines = [
            line for line in lines
            if re.search(r"承诺|声明|保证", line) and "特此承诺" not in line and not re.match(r"^致\s*[:：]", line)
        ]
        has_body = any(
            re.search(r"^(?:[一二三四五六七八九十]+|\d+)[、．.]\s*", line) or re.search(r"我公司|本公司|我司|我方", line)
            for line in promise_lines
        )

    closing = str(_obj_get(form, "closing_phrase", "") or "特此承诺").strip() or "特此承诺"
    has_closing = _phrase_present(closing.rstrip("。；;."), text)

    tail = "\n".join(lines[-8:])
    signature_items = _phrase_list(_obj_get(form, "signature_block", []) or [])
    has_signature = bool(re.search(r"签字|签章|盖章|法定代表人|授权代表|日期", tail))
    if signature_items and not has_signature:
        has_signature = any(_phrase_present(item, tail) for item in signature_items)
    missing = []
    if not has_salutation:
        missing.append("称呼")
    if not has_body:
        missing.append("承诺正文")
    numbered_obligations = [line for line in numbered if re.search(r"承诺|声明|保证|我公司|本公司|我司|我方", line)]
    if not numbered or (not mandates and not numbered_obligations) or (mandates and not all(any(_phrase_present(item, line) for line in numbered) for item in mandates)):
        missing.append("承诺分条")
    if not has_closing:
        missing.append("特此承诺结语")
    if not has_signature:
        missing.append("签署盖章栏")
    return missing


def _form_column_specs(form: Any) -> list[dict[str, Any]]:
    specs = []
    for item in _obj_get(form, "columns", []) or []:
        specs.append({
            "raw_header": str(_obj_get(item, "raw_header", "") or ""),
            "semantic_role": str(_obj_get(item, "semantic_role", "custom") or "custom"),
            "required": bool(_obj_get(item, "required", True)),
        })
    return specs


def _infer_form_column_role(header: str) -> str:
    compact = _compact(header).lower()
    if not compact:
        return "custom"
    if compact in {"序号", "编号"}:
        return "seq"
    if any(word in compact for word in ("页码", "章节号", "投标文件对应", "对应章节")):
        return "section_page_ref"
    if "偏离" in compact or "响应程度" in compact or "满足情况" in compact:
        return "deviation_status"
    if any(word in compact for word in ("投标响应", "应答", "响应内容", "响应说明", "投标说明", "符合性说明")):
        return "bid_response"
    if any(word in compact for word in ("条款号", "条目号", "条文号")):
        return "clause_no"
    if any(word in compact for word in ("招标", "需求", "技术规格", "条款内容", "要求")):
        return "tender_req"
    return "custom"


def _first_markdown_table(body: str) -> tuple[list[str], list[list[str]]] | None:
    lines = str(body or "").splitlines()
    for start, line in enumerate(lines):
        header = _table_cells(line)
        if header is None or _is_table_separator(header):
            continue
        rows: list[list[str]] = []
        index = start + 1
        while index < len(lines):
            cells = _table_cells(lines[index])
            if cells is None:
                break
            if not _is_table_separator(cells) and any(cell.strip() for cell in cells):
                rows.append(cells)
            index += 1
        return header, rows
    return None


def _label_norm(text: str) -> str:
    return re.sub(r"[\s（）()：:。；;，,]+", "", str(text or ""))


def _deviation_table_issues(body: str, form: Any) -> list[tuple[str, str, str]]:
    table = _first_markdown_table(body)
    if table is None:
        return [("missing_table", "偏离表节未检出可用于点对点应答的表格结构", "")]
    header, rows = table
    specs = _form_column_specs(form)
    roles: list[str] = []
    spec_by_header = {_compact(spec["raw_header"]): spec for spec in specs if spec.get("raw_header")}
    for index, cell in enumerate(header):
        spec = spec_by_header.get(_compact(cell))
        if spec is None and len(specs) == len(header):
            spec = specs[index]
        roles.append(str((spec or {}).get("semantic_role") or "") or _infer_form_column_role(cell))
    required = {str(spec.get("semantic_role") or "") for spec in specs if spec.get("required", True)}
    if not required:
        required = {"tender_req", "bid_response", "deviation_status"}
    required.discard("custom")
    issues: list[tuple[str, str, str]] = []
    missing_roles = sorted(role for role in required if role not in roles)
    if missing_roles:
        issues.append(("column_mismatch", "偏离表列结构缺少必需语义列：" + "、".join(missing_roles), " | ".join(header)))
    for row_index, row in enumerate(rows, start=1):
        if len(row) != len(header):
            issues.append((
                "column_mismatch",
                f"偏离表第 {row_index} 行列数 {len(row)} 与表头列数 {len(header)} 不一致",
                " | ".join(row),
            ))
    if "deviation_status" not in roles:
        return issues
    status_index = roles.index("deviation_status")
    fill_rules = _obj_get(form, "fill_rules", {}) or {}
    labels = [
        str(_obj_get(fill_rules, key, "") or "")
        for key in ("comply_label", "exceed_label", "deviate_label")
    ]
    labels = [item for item in labels if item.strip()]
    valid = {_label_norm(item) for item in labels} if labels else {
        _label_norm(item) for item in ("无偏离", "正偏离", "负偏离", "完全响应", "满足", "响应", "优于", "偏离")
    }
    deviate_label = _label_norm(str(_obj_get(fill_rules, "deviate_label", "") or "负偏离")) or "负偏离"
    for row_index, row in enumerate(rows, start=1):
        if status_index >= len(row):
            continue
        raw = str(row[status_index] or "").strip()
        compact = _label_norm(raw)
        if not compact:
            issues.append(("enum_out_of_range", f"偏离表第 {row_index} 行偏离状态为空，超出模板枚举", " | ".join(row)))
            continue
        negative = "负偏离" in compact or compact == deviate_label or (deviate_label and compact.startswith(deviate_label) and compact != "无偏离")
        if negative:
            issues.append(("negative_deviation", f"偏离表第 {row_index} 行登记为负偏离，须项目负责人核实并补登记理由", " | ".join(row)))
        elif compact not in valid:
            issues.append(("enum_out_of_range", f"偏离表第 {row_index} 行偏离状态「{raw}」超出模板枚举", " | ".join(row)))
    return issues


def _collect_form_compliance(workflow: dict, outline: dict, content: str, sections: list[dict], groups: dict) -> None:
    forms = _form_requirement_index(workflow)
    for section in sections:
        heading = section.get("heading") or {}
        template_id = str(heading.get("form_template_id") or "")
        form = forms.get(template_id) or {}
        genre = str(heading.get("rendering_genre") or "narrative")
        form_genre = str(_obj_get(form, "genre", "") or "")
        if genre == "narrative" and form_genre in ("commitment_letter", "deviation_table"):
            genre = form_genre
        issues: list[tuple[str, str, str]] = []
        if genre == "commitment_letter":
            for element in _commitment_missing_elements(str(section.get("body") or ""), form):
                issues.append(("commitment_element_missing", f"承诺函缺少{element}", element))
        elif genre == "deviation_table":
            issues.extend(_deviation_table_issues(str(section.get("body") or ""), form))
        fact_key = f"form.{template_id or genre or 'section_compliance'}"
        for kind, detail, quote in issues:
            _add_group_item(
                groups,
                category="technical_redline", root_cause="form_compliance_invalid", fact_key=fact_key,
                section=section, quote=quote or str(section.get("title") or ""), detail=detail,
                action=_action("jump_section", "跳到形式合规章节修复", str(section.get("key") or "")),
                identity=f"form|{section.get('key')}|{kind}|{_compact(detail)}",
                item_section=str(section.get("title") or ""), task_id=str(heading.get("task_id") or ""),
            )

    try:
        from icg.domain.section_refs import scan_internal_section_refs
        refs = scan_internal_section_refs(str(content or ""), outline or {})
    except Exception:
        refs = []
    for ref in refs or []:
        if not ref.get("broken"):
            continue
        position = int(ref.get("position") or 0)
        section = next(
            (
                item for item in sections
                if int(item.get("char_start") or 0) <= position < int(item.get("char_end") or 0)
            ),
            _VOLUME_SECTION,
        )
        preamble = _preamble_section(str(content or ""), sections, position)
        if preamble is not None:
            section = preamble
        section_ref = str(ref.get("section_ref") or "")
        line_start = str(content or "").rfind("\n", 0, position) + 1
        line_end = str(content or "").find("\n", position)
        if line_end < 0:
            line_end = len(str(content or ""))
        line_context = str(content or "")[line_start:line_end].strip()
        _add_group_item(
            groups,
            category="technical_redline", root_cause="form_compliance_invalid", fact_key="form.internal_section_ref",
            section=section, quote=f"第 {section_ref} 节",
            detail=f"自由正文引用第 {section_ref} 节，但确认目录中不存在该节号；上下文：{line_context[:120]}",
            action=_action(
                "jump_section",
                "跳到卷首导语处理" if section.get("key") == PREAMBLE_SECTION_KEY else "跳到断链引用所在章节",
                str(section.get("key") or ""),
            ),
            identity=f"form-ref|{section.get('key')}|{section_ref}|{position}",
            item_section=str(section.get("title") or ""),
        )


def _form_packaging_reasons(item: Any) -> list[str]:
    genre = str(_obj_get(item, "genre", "") or "")
    target_volume = str(_obj_get(item, "target_volume", "") or "")
    placement = str(_obj_get(item, "placement", "") or "")
    seal_rule = _obj_get(item, "seal_rule", {}) or {}
    electronic_spec = _obj_get(item, "electronic_spec", {}) or {}
    blob_parts = [
        str(_obj_get(item, "title", "") or ""),
        *list(_obj_get(item, "body_mandates", []) or []),
        *_flatten_text_values(seal_rule),
        *_flatten_text_values(electronic_spec),
        *_flatten_text_values(_obj_get(item, "fill_rules", {}) or {}),
    ]
    blob = "\n".join(str(piece) for piece in blob_parts if str(piece or "").strip())
    reasons: list[str] = []

    def seal_flag(key: str) -> bool:
        return bool(_obj_get(seal_rule, key, False))

    if seal_flag("every_page_seal") or re.search(r"(?:每页|逐页)[^。\n]{0,12}(?:盖章|公章|签章)", blob):
        reasons.append("逐页盖章")
    if seal_flag("paging_seal") or re.search(r"骑缝章|骑缝加盖", blob):
        reasons.append("骑缝章")
    if seal_flag("official_seal") or re.search(r"公章|鲜章", blob):
        reasons.append("公章或鲜章")
    if seal_flag("legal_rep_sign") or re.search(r"法定代表人|授权代表", blob):
        reasons.append("法定代表人或授权代表签署")
    if _obj_get(seal_rule, "copies") or re.search(r"正本|副本", blob):
        reasons.append("正副本份数")
    if genre == "signature_seal" and seal_rule and not reasons:
        reasons.append("签署盖章规则")
    if re.search(r"公证|核验原件|原件核验|原件备查|证书原件", blob):
        reasons.append("公证或原件核验")
    elif genre == "formal_deliverable" and re.search(r"检测报告|测试报告|检验报告|审计报告|原厂授权|授权证明", blob):
        reasons.append("第三方书面交付物")
    if target_volume in ("business", "packaging") or placement in ("business_volume", "packaging_check", "standalone_attachment"):
        if genre in ("commitment_letter", "structured_form", "formal_deliverable", "signature_seal") or target_volume == "packaging":
            reasons.append("商务卷或线下递交必交文件")
    if genre == "electronic_file" or re.search(r"U盘|优盘|光盘|电子介质|电子版", blob, re.IGNORECASE):
        if electronic_spec or genre == "electronic_file" or re.search(r"U盘|优盘|光盘|电子介质|电子版", blob, re.IGNORECASE):
            reasons.append("电子版介质与格式")
    return list(dict.fromkeys(reasons))


def _collect_form_seal_packaging(workflow: dict, sections: list[dict], groups: dict) -> None:
    rows: list[str] = []
    for item in _form_requirements(workflow):
        reasons = _form_packaging_reasons(item)
        if not reasons:
            continue
        title = str(_obj_get(item, "title", "") or _obj_get(item, "template_id", "") or "形式要求")
        rows.append(f"{title}：{'、'.join(reasons)}")
    if not rows:
        return
    target = str((sections[0] or {}).get("key") or "") if sections else ""
    _add_group_item(
        groups,
        category="manual_completion", root_cause="form_seal_packaging", fact_key="form.seal_packaging",
        section=_VOLUME_SECTION, quote=f"本书存在 {len(rows)} 项签章、封装或商务卷形式要求",
        detail="导出前按招标形式清单统一核对：" + "；".join(rows[:8]),
        action=_action("jump_section", "查看形式要求清单", target),
        identity="form-seal-packaging|volume",
    )


def _parse_cross_warning(warning: str) -> tuple[str, str, str] | None:
    text = str(warning or "")
    prefix = "跨节口径冲突："
    if not text.startswith(prefix):
        return None
    rest = text[len(prefix):]
    label, sep, tail = rest.partition("本节取")
    if not sep:
        return None
    local, sep, others = tail.partition("，他节出现")
    if not sep:
        return None
    return label.strip(), local.strip(), others.strip()


def _cross_warning_fact_key(label: str) -> str:
    text = str(label or "")
    severity = ""
    if "严重" in text or "一级" in text:
        severity = ".critical"
    elif "二级" in text:
        severity = ".major"
    elif "一般" in text or "三级" in text:
        severity = ".minor"
    if "SLA响应" in text or "故障响应" in text:
        return "sla.response" + severity
    if "服务期限" in text or "服务期" in text or "工期" in text or "维保期" in text or "运维期" in text:
        return "service.period"
    if "质保" in text or "保修" in text:
        return "warranty.period"
    if "驻场" in text or "团队人数" in text:
        return "headcount.onsite"
    if "人员变更" in text or "人员更换" in text or "人员报备" in text:
        return "service.personnel_reporting"
    if "巡检" in text:
        return "frequency.inspection"
    return "verify.metric." + _sha(text, 8)


def _verify_warning_shape(warning: str) -> tuple[str, str, str]:
    text = str(warning or "")
    if text.startswith("正文为空"):
        return "manual_completion", "content_missing", "content.empty"
    if text.startswith("与全局事实表冲突"):
        return "technical_redline", "fact_sheet_conflict", _fact_key_for_text(text, prefix="verify_fact")
    if text.startswith("内部响应目标"):
        return "technical_redline", "internal_response_target", _fact_key_for_text(text, prefix="verify_fact")
    if text.startswith(("人数口径冲突", "团队配置容量冲突")):
        return "numeric_conflict", "staffing_numeric_conflict", _fact_key_for_text(text, prefix="verify_staffing")
    if "评分点疑似未实质响应" in text:
        return "technical_redline", "scoring_response_gap", _fact_key_for_text(text, prefix="verify_scoring")
    if "疑似空泛承诺" in text:
        return "technical_redline", "vague_commitment", "commitment.vague"
    if "未登记技术栈" in text or "未登记软件版本" in text:
        return "technical_redline", "unregistered_stack", "stack.unregistered"
    if "条款引用" in text:
        return "technical_redline", "clause_reference_mismatch", _fact_key_for_text(text, prefix="verify_clause")
    if "知识库" in text or "脱敏" in text or "内部知识库标签" in text:
        return "technical_redline", "internal_reference_leak", "knowledge.internal_reference"
    if "外项目实体" in text:
        return "technical_redline", "foreign_entity_residue", "entity.foreign"
    if "疑似虚构" in text:
        return "technical_redline", "unverified_claim", _fact_key_for_text(text, prefix="verify_claim")
    return "technical_redline", "verify_warning", _fact_key_for_text(text, prefix="verify")


def _collect_verify_warnings(workflow: dict, sections: list[dict], groups: dict, content: str, outline: dict | None) -> bool:
    from icg.domain.technical_verifier import effective_verify_warnings

    if not str(content or "").strip():
        return True
    try:
        warning_map = effective_verify_warnings(workflow, str(content or ""), outline or {})
    except Exception as exc:
        _add_group_item(
            groups,
            category="technical_redline", root_cause="verify_warning_unavailable", fact_key="verify.warning_unavailable",
            section=_VOLUME_SECTION, quote="", detail=f"任务级核验警示计算失败（{type(exc).__name__}），已回退仅做数值冲突扫描，请人工复核核验链路",
            action=_action("jump_section", "跳到章节人工复核", str((sections[0] or {}).get("key") or "") if sections else ""),
            identity="verify|unavailable",
        )
        return False
    by_key = {str(section.get("verify_key") or section.get("key") or ""): section for section in sections}
    for key, warnings in (warning_map or {}).items():
        section = by_key.get(str(key or ""))
        if section is None:
            continue
        heading = section.get("heading") or {}
        task_id = str(heading.get("task_id") or "")
        if not task_id and key in (workflow.get("response_tasks") or {}):
            task_id = str(key)
        unique = list(dict.fromkeys(str(item) for item in warnings or [] if str(item).strip()))
        for warning in unique:
            cross = _parse_cross_warning(warning)
            if cross:
                label, local, _others = cross
                fact_key = _cross_warning_fact_key(label)
                _add_group_item(
                    groups,
                    category="numeric_conflict", root_cause="cross_section_numeric_conflict", fact_key=fact_key,
                    section=_VOLUME_SECTION, quote=warning, detail=warning, value=local,
                    action=_action("jump_section", "跳到冲突章节核对", str(section.get("key") or "")),
                    identity=f"verify|{key}|{_sha(warning, 16)}",
                    section_refs=[section], item_section=str(section.get("title") or ""),
                    task_id=task_id, warning=warning,
                )
                continue
            category, root, fact_key = _verify_warning_shape(warning)
            _add_group_item(
                groups,
                category=category, root_cause=root, fact_key=fact_key,
                section=section, quote=warning, detail=warning,
                action=_action("jump_section", "跳到对应章节处理", str(section.get("key") or "")),
                identity=f"verify|{key}|{_sha(warning, 16)}",
                item_section=str(section.get("title") or ""), task_id=task_id, warning=warning,
            )
    return True



def _ledger_entries(workflow: dict) -> dict[str, dict]:
    ledger = (workflow.get("technical_facts") or {}).get("commitment_ledger") or workflow.get("commitment_ledger") or {}
    entries: dict[str, dict] = {}
    for entry in (ledger.get("entries") or ledger.get("ledger_entries") or []):
        if not isinstance(entry, dict):
            continue
        key = str(entry.get("entry_id") or entry.get("id") or entry.get("commitment_key") or "")
        if key:
            entries[key] = entry
    return entries


def _collect_commitments(workflow: dict, sections: list[dict], groups: dict, *, releases: dict | None = None, release_fingerprint: str | None = None) -> None:
    from icg.domain.check_orchestrator import release_record_for
    from icg.domain.evidence_gate import GATE_ISSUE_CODE, hit_key_for, t2_pending_hits

    by_key = {str(section.get("key") or ""): section for section in sections}
    entries = _ledger_entries(workflow)
    for hit in t2_pending_hits(workflow):
        entry_id = str(hit.get("entry_id") or "")
        hit_key = hit_key_for(hit, "commitment_t2_pending")
        quote_for_release = str(hit.get("excerpt") or "")
        release_issue = {
            "code": GATE_ISSUE_CODE,
            "chapter_id": "",
            "severity": "warning",
            "message": str(hit.get("message") or ""),
            "details": {"quote": quote_for_release[:200], "hit_key": hit_key},
        }
        if release_record_for(release_issue, releases or {}, fingerprint=release_fingerprint):
            continue
        entry = entries.get(entry_id) or {}
        owner = str(entry.get("owner_chapter_id") or "")
        section = by_key.get(owner, _VOLUME_SECTION)
        quote = str(hit.get("excerpt") or entry.get("frozen_value") or "")
        _add_group_item(
            groups,
            category="manual_completion", root_cause="commitment_t2_pending",
            fact_key=_fact_key_for_text(quote, prefix="commitment"),
            section=section, quote=quote,
            detail=str(hit.get("message") or "T2 增值承诺尚未商务拍板"),
            action=_action("decide_commitment", "打开商务拍板", entry_id),
            entry_id=entry_id,
            identity=f"t2|{entry_id}|{_compact(quote)}",
        )


# Old persisted "dataset_empty" means only that the old retrieval path yielded no
# result. No remote document/chunk count was observed, even in those snapshots.
_RAG_GAP_STATES = {
    "empty": ("dataset_empty", "旧记录未返回可用依据，未证实远端库为空"),
    "dataset_empty": ("dataset_empty", "旧记录未返回可用依据，未证实远端库为空"),
    "local_no_synced_documents": ("rag_local_registry", "本地没有可检索的已同步文档，远端库状态尚未核实"),
    "configuration_missing": ("rag_retrieval_failed", "知识库连接配置缺失"),
    "query_empty": ("rag_retrieval_failed", "本节检索词缺失"),
    "access_denied": ("rag_retrieval_failed", "检索访问受限"),
    "stale_document_ids": ("rag_local_registry", "本地文档标识与远端不一致，需核对同步状态"),
    "no_eligible_hits": ("rag_no_eligible", "检索结果没有通过适用性或证据资格过滤的资料"),
    "no_retrieval_hits": ("rag_no_hits", "本次检索未召回结果，不能据此判定知识库为空"),
    "unclassified_empty": ("rag_no_hits", "本次未返回资料，检索是否执行尚不可确认"),
    "unclassified_failure": ("rag_retrieval_failed", "检索返回未分类失败"),
    "retrieval_timeout": ("rag_retrieval_failed", "知识库检索超时"),
    "retrieval_not_found": ("rag_retrieval_failed", "知识库检索返回404，需核对接口、数据集标识及访问权限"),
    "retrieval_access_denied": ("rag_retrieval_failed", "知识库检索访问受限"),
    "retrieval_http_error": ("rag_retrieval_failed", "知识库检索接口异常"),
    "retrieval_business_error": ("rag_retrieval_failed", "知识库检索服务返回业务错误"),
    "retrieval_connection_error": ("rag_retrieval_failed", "知识库连接失败"),
    "retrieval_response_error": ("rag_retrieval_failed", "知识库响应格式异常"),
    "retrieval_error": ("rag_retrieval_failed", "知识库检索异常"),
}


def _library_states_from_rag(rag: dict | None) -> dict[str, str]:
    rag = rag or {}
    found: dict[str, str] = {}
    statuses = rag.get("datasets_status") or {}
    if isinstance(statuses, dict):
        for kind, status in statuses.items():
            value = (status.get("status") or status.get("state")) if isinstance(status, dict) else status
            if kind and value:
                found[str(kind)] = str(value)
    degraded = [rag.get("degraded_reason"), *(rag.get("degraded_datasets") or [])]
    for item in degraded:
        state, sep, kind = str(item or "").partition(":")
        if sep and kind and state in _RAG_GAP_STATES:
            # Stronger later precise states replace historical ambiguous ones.
            if kind not in found or found[kind] in ("empty", "ok", "missing"):
                found[kind] = state
    # Authoritative fresh route outcomes override inherited summaries.
    for route in rag.get("routes") or []:
        if isinstance(route, dict) and route.get("route") and route.get("result_state"):
            found[str(route["route"])] = str(route["result_state"])
    return found


def _collect_empty_libraries(workflow: dict, sections: list[dict], groups: dict) -> None:
    tasks = workflow.get("response_tasks") or {}
    audits = list(workflow.get("technical_rag_audit") or [])
    gaps: dict[tuple[str, str], list[dict]] = {}
    for section in sections:
        heading = section.get("heading") or {}
        task = tasks.get(heading.get("task_id")) or {}
        kinds = _library_states_from_rag(task.get("rag") or {})
        section_key = str(section.get("key") or "")
        matching_ids = {str(heading.get("task_id") or ""), section_key} - {""}
        for audit in audits:
            if str(audit.get("task_id") or "") in matching_ids:
                kinds.update(_library_states_from_rag(audit))
        for kind, state in kinds.items():
            if state not in _RAG_GAP_STATES:
                continue
            # Historical material is optional reference, not evidence of capability.
            # Normal absence need not become a mandatory supplement warning; errors remain visible.
            if kind == "history" and state in {"no_eligible_hits", "no_retrieval_hits", "unclassified_empty", "local_no_synced_documents"}:
                continue
            refs = gaps.setdefault((kind, state), [])
            if section not in refs:
                refs.append(section)
    labels = {"products": "产品资料", "manuals": "技术手册", "fault_cases": "故障案例",
              "history": "历史标书", "materials": "企业资料", "tender": "本标资料"}
    for (kind, state), refs in sorted(gaps.items()):
        root, explanation = _RAG_GAP_STATES[state]
        label = labels.get(kind, "知识资料")
        action_label = "打开知识库核对配置或同步" if root in {"rag_retrieval_failed", "rag_local_registry"} else "打开企业资料库核对依据"
        _add_group_item(
            groups,
            category="manual_completion", root_cause=root, fact_key=f"library.{kind}",
            section=_VOLUME_SECTION, quote=f"{label}：{explanation}",
            detail=f"{explanation}；涉及 {len(refs)} 个章节，需核对依据后确认可写口径",
            action=_action("open_library", action_label, kind),
            identity=f"library-gap|{kind}|{state}",
            section_refs=refs,
        )


def build_redline_board(
    workflow: dict | None,
    outline: dict | None,
    content: str | None,
    *,
    materials: str = "",
    releases: dict | None = None,
    release_fingerprint: str | None = None,
) -> dict[str, Any]:
    """只读聚合覆盖视图红线台。分组键为（类别、根因码、规范化事实键、章节）。"""
    workflow = workflow or {}
    outline = outline or workflow.get("technical_outline") or {}
    body = str(content or "")
    sections = _sections(outline, body)
    grouped: dict[tuple[str, str, str, str], dict] = {}
    if sections:
        _collect_constraint_redlines(workflow, sections, grouped)
        _collect_evidence_gate(
            workflow, sections, grouped,
            content=body,
            chapter_id=str(outline.get("chapter_id") or ""),
            materials=materials,
            releases=releases or {}, release_fingerprint=release_fingerprint,
        )
        verify_ready = _collect_verify_warnings(workflow, sections, grouped, body, outline)
        if not verify_ready:
            _collect_numeric_conflicts(sections, grouped)
        _collect_scoring_visual(workflow, sections, grouped)
        _collect_form_compliance(workflow, outline, body, sections, grouped)
    _collect_form_seal_packaging(workflow, sections, grouped)
    _collect_commitments(workflow, sections, grouped, releases=releases or {}, release_fingerprint=release_fingerprint)
    if sections:
        _collect_empty_libraries(workflow, sections, grouped)

    groups = _finish_groups(grouped)
    categories: dict[str, dict[str, Any]] = {}
    for key in CATEGORY_ORDER:
        rows = [group for group in groups if group["category"] == key]
        categories[key] = {
            "key": key,
            "title": CATEGORY_TITLES[key],
            "count": sum(int(group.get("count") or 0) for group in rows),
            "group_count": len(rows),
            "groups": rows,
        }
    return {
        "version": 1,
        "category_order": list(CATEGORY_ORDER),
        "categories": categories,
        "total_groups": len(groups),
        "total_items": sum(int(group.get("count") or 0) for group in groups),
    }
