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
        _boundary, _leaf_key, _leaves, normalize_heading_line, outline_heading_markers, section_body,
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

    for heading in _leaves(outline):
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
) -> None:
    from icg.domain.check_orchestrator import release_record_for
    from icg.domain.evidence_gate import GATE_ISSUE_CODE, hit_key_for, scan_body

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
            "message": message,
            "details": {"quote": raw_excerpt[:200], "hit_key": hit_key},
        }
        if release_record_for(issue, releases or {}):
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


def _collect_commitments(workflow: dict, sections: list[dict], groups: dict, *, releases: dict | None = None) -> None:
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
            "message": str(hit.get("message") or ""),
            "details": {"quote": quote_for_release[:200], "hit_key": hit_key},
        }
        if release_record_for(release_issue, releases or {}):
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


def _empty_datasets_from_rag(rag: dict | None) -> set[str]:
    rag = rag or {}
    found: set[str] = set()
    statuses = rag.get("datasets_status") or {}
    if isinstance(statuses, dict):
        for kind, status in statuses.items():
            value = status
            if isinstance(status, dict):
                value = status.get("status") or status.get("state")
            if str(value or "") == "empty" and str(kind or ""):
                found.add(str(kind))
    degraded = str(rag.get("degraded_reason") or "")
    if degraded.startswith("dataset_empty:"):
        found.add(degraded.split(":", 1)[1])
    for item in rag.get("degraded_datasets") or []:
        text = str(item or "")
        if text.startswith("dataset_empty:"):
            found.add(text.split(":", 1)[1])
    return {item for item in found if item}


def _collect_empty_libraries(workflow: dict, sections: list[dict], groups: dict) -> None:
    tasks = workflow.get("response_tasks") or {}
    audits = list(workflow.get("technical_rag_audit") or [])
    empty: dict[str, list[dict]] = {}
    for section in sections:
        heading = section.get("heading") or {}
        task = tasks.get(heading.get("task_id")) or {}
        kinds = _empty_datasets_from_rag(task.get("rag") or {})
        section_key = str(section.get("key") or "")
        for audit in audits:
            if str(audit.get("task_id") or "") not in {str(heading.get("task_id") or ""), section_key}:
                continue
            kinds.update(_empty_datasets_from_rag(audit))
        for kind in sorted(kinds):
            empty.setdefault(kind, [])
            if section not in empty[kind]:
                empty[kind].append(section)
    for kind, refs in sorted(empty.items()):
        detail = f"{kind} 库本次检索为空；涉及 {len(refs)} 个章节，需补充企业资料或确认可写口径"
        _add_group_item(
            groups,
            category="manual_completion", root_cause="dataset_empty", fact_key=f"library.{kind}",
            section=_VOLUME_SECTION, quote=f"{kind} 库为空", detail=detail,
            action=_action("open_library", "打开企业资料库补充材料", kind),
            identity=f"empty-library|{kind}",
            section_refs=refs,
        )


def build_redline_board(
    workflow: dict | None,
    outline: dict | None,
    content: str | None,
    *,
    materials: str = "",
    releases: dict | None = None,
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
            releases=releases or {},
        )
        verify_ready = _collect_verify_warnings(workflow, sections, grouped, body, outline)
        if not verify_ready:
            _collect_numeric_conflicts(sections, grouped)
    _collect_commitments(workflow, sections, grouped, releases=releases or {})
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
