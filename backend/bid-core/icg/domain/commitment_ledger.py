# 为什么有这个文件：把招标硬指标、矩阵历史证据与人工事实表冻结成全书唯一承诺账本。
# 它解决什么问题：各章节不得各自发明 SLA、人数、频次、质保或交付口径；证据缺失显式进入人工补录闭环。

from __future__ import annotations

import hashlib
import re
from typing import Any

from icg.domain.domain import iso_time

_PRIVATE_FACT = re.compile(r"姓名|履历|简历|业绩|合同|证书|资质|案例|社保|职称|项目经理|负责人")
_NUMERIC = re.compile(r"\d+(?:\.\d+)?\s*(?:分钟|小时|天|日|周|个月|月|年|人|名|次|台|套|%|％)")
# 量化门槛判定：sla/headcount/frequency 类目必须有明确数字阈值或周期量级才成立，
# 否则「数据备份与恢复检测」「提供运维技术培训」这类普通功能/伴随服务条款会被误归。
_QUANTIFIED = re.compile(
    r"\d+(?:\.\d+)?\s*(?:分钟|小时|天|日|周|个月|月|年|人|名|次|台|套|%|％)"
    r"|7\s*[×xX\*]\s*24|24\s*小时|每(?:日|天|周|月|季度|半年|年|满)"
)
# 招标原文留空/待填的量化指标（如「不少于（　）人」「__名」）：企业档案缺失时必须
# 标 missing_evidence，防止模型跨章各自编造人数或 SLA。
_BLANK_QUANTITY = re.compile(r"[（(][\s　_＿—-]*[)）]\s*(?:人|名|分钟|小时|天|日|个月|月|年)|_＿—{2,}\s*(?:人|名|分钟|小时|天|日|年)|不少于[\s　_＿]{1,4}(?:人|名)")


def _compact(text: Any) -> str:
    return re.sub(r"\s+", "", str(text or ""))


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


def _classification(text: str, row: dict) -> tuple[str, str]:
    blob = _compact(text)
    if row.get("is_rejection_criterion") or str(row.get("importance") or "").lower() in ("star", "disqualification") or row.get("star"):
        return "redline", "redline." + _digest(blob)
    quantified = bool(_QUANTIFIED.search(blob) or _BLANK_QUANTITY.search(blob))
    if quantified and re.search(r"严重|重大|一级|紧急", blob) and re.search(r"恢复|修复|排除故障", blob):
        return "sla", "sla.recovery.severe"
    if quantified and re.search(r"恢复|修复|排除故障", blob):
        return "sla", "sla.recovery.general"
    if quantified and re.search(r"到场|现场到达|抵达现场", blob):
        return "sla", "sla.arrival"
    if quantified and re.search(r"响应|应答|受理", blob) and re.search(r"分钟|小时|7×24|24小时", blob):
        return "sla", "sla.response"
    if re.search(r"驻场", blob) and (re.search(r"人数|\d+\s*(?:人|名)", blob) or _BLANK_QUANTITY.search(blob)):
        return "headcount", "headcount.onsite"
    if quantified and re.search(r"团队|人员|人数|\d+\s*(?:人|名)", blob) and not _PRIVATE_FACT.search(blob):
        return "headcount", "headcount.total"
    if quantified and re.search(r"巡检|巡查", blob) and re.search(r"每|频次|次", blob):
        return "frequency", "frequency.inspection"
    if quantified and re.search(r"备份", blob) and re.search(r"每|频次|次", blob):
        return "frequency", "frequency.backup"
    if quantified and re.search(r"演练|演习", blob) and re.search(r"每|频次|次", blob):
        return "frequency", "frequency.drill"
    if re.search(r"质保|保修|维保期|免费保修", blob):
        return "warranty", "warranty.period"
    if re.search(r"服务期|工期|履约期|合同期", blob):
        return "technical_spec", "service_duration." + _digest(blob)
    if re.search(r"交付|完工|供货|上线|验收", blob) and re.search(r"日内|天内|月内|期限|工期", blob):
        return "deliverable", "delivery_deadline." + _digest(blob)
    if _PRIVATE_FACT.search(blob):
        return "qualification_or_case", "qualification_or_case." + _digest(blob)
    if re.search(r"报告|方案|文档|成果|台账|记录|手册", blob):
        return "deliverable", "deliverable." + _digest(blob)
    return "technical_spec", "technical_spec." + _digest(blob)


def _baseline(text: str) -> str:
    compact = re.sub(r"\s+", "", str(text or "")).strip("。；;，,")
    match = _NUMERIC.search(compact)
    if match:
        start = max(0, match.start() - 12)
        end = min(len(compact), match.end() + 8)
        return compact[start:end][:120]
    return compact[:120]


def _manual_value(family: str, key: str, sheet: dict) -> str:
    scalars = {
        "sla.response": "sla_response",
        "warranty.period": "warranty_period",
    }
    if key in scalars and str(sheet.get(scalars[key]) or "").strip():
        return str(sheet.get(scalars[key]) or "").strip()
    if key == "service_duration" or key.startswith("service_duration."):
        if str(sheet.get("service_period") or "").strip():
            return str(sheet.get("service_period") or "").strip()
    if key == "headcount.onsite" and str(sheet.get("on_site_staff") or "").strip():
        return str(sheet.get("on_site_staff") or "").strip()
    terms = sheet.get("sla_terms") if isinstance(sheet.get("sla_terms"), dict) else {}
    value = str(terms.get(key) or "").strip()
    return value


def _history_exceeds(baseline: str, quote: str) -> bool:
    """只在可比较指标槽严格更优时采纳历史正偏离；不可比一律 comply。"""
    if not baseline or not quote:
        return False
    try:
        from icg.domain.metric_slots import compare, sla_slots
    except Exception:
        return False
    base_slots = sla_slots(baseline)
    history_slots = sla_slots(quote)
    if not base_slots or not history_slots:
        return False
    for base in base_slots:
        candidates = [slot for slot in history_slots if slot.dimension == base.dimension]
        if not candidates or not any(compare(base, slot) == "stricter" for slot in candidates):
            return False
    return True


def _owner_chapter(workflow: dict, rid: str) -> str:
    """归属落到实际生成节（叶子任务 ID 优先）；堆在父级章 ID 会让全章每节都拿到同一份承诺列表。"""
    for task in (workflow.get("response_tasks") or {}).values():
        if not isinstance(task, dict) or rid not in [str(x) for x in (task.get("requirement_ids") or [])]:
            continue
        return str(task.get("task_id") or task.get("outline_number") or task.get("chapter_id") or "")
    outline = workflow.get("technical_outline") or {}
    for heading in outline.get("headings") or []:
        if rid in [str(x) for x in (heading.get("requirement_ids") or [])]:
            return str(heading.get("task_id") or heading.get("number") or heading.get("chapter_id") or "")
    return ""


def _company_evidence(workflow: dict, sheet: dict, text: str) -> bool:
    blob = _compact(text)
    if re.search(r"项目经理|负责人|人员|团队|姓名|履历|社保", blob):
        return bool(workflow.get("proposed_staff") or str(sheet.get("project_manager") or "").strip() or str(sheet.get("on_site_staff") or "").strip())
    if re.search(r"业绩|合同|案例", blob):
        facts = workflow.get("facts") or {}
        return bool(facts or sheet.get("asset_profile") or sheet.get("service_modules"))
    if re.search(r"证书|资质|职称", blob):
        facts = workflow.get("facts") or {}
        return bool(facts or workflow.get("proposed_staff"))
    return bool(workflow.get("facts"))


def entries_from_workflow(workflow: dict) -> list[dict[str, Any]]:
    sheet = workflow.get("global_fact_sheet_snapshot") or workflow.get("global_fact_sheet") or {}
    rows = []
    for row in (workflow.get("requirements") or {}).values():
        if not isinstance(row, dict) or row.get("merged_into") or not row.get("technical_clause"):
            continue
        if str(row.get("requirement_scope") or "") in ("non_technical", "fragment_filtered"):
            continue
        text = str(row.get("extracted_summary") or row.get("text") or "").strip()
        if not text:
            continue
        rows.append(row)
    entries: list[dict[str, Any]] = []
    used: dict[str, int] = {}
    for row in rows:
        rid = str(row.get("id") or "")
        text = str(row.get("extracted_summary") or row.get("text") or "").strip()
        category, key = _classification(text, row)
        count = used.get(key, 0)
        used[key] = count + 1
        if count:
            key = f"{key}.{count + 1}"
        baseline = _baseline(text)
        source = row.get("source") or {}
        manual = _manual_value(category, key, sheet)
        quote = str(row.get("history_quote") or "").strip()
        history_exceed = _history_exceeds(baseline, quote)
        needs_private = category == "qualification_or_case" or bool(_PRIVATE_FACT.search(_compact(text)))
        has_company = _company_evidence(workflow, sheet, text)
        if manual:
            frozen = manual
            evidence_status = "company_profile"
            stance = "exceed" if history_exceed and manual != baseline else "comply"
        elif _BLANK_QUANTITY.search(text):
            # 原文留空待填的量化指标：即使企业资料存在也不得替它猜一个数。
            frozen = baseline
            evidence_status = "missing_evidence"
            stance = "missing_evidence"
        elif needs_private and not has_company:
            frozen = baseline
            evidence_status = "missing_evidence"
            stance = "missing_evidence"
        elif history_exceed:
            frozen = _baseline(quote) or baseline
            evidence_status = "history_backed"
            stance = "exceed"
        else:
            frozen = baseline
            evidence_status = "tender_only"
            stance = "comply"
        entries.append({
            "commitment_key": key,
            "category": category,
            "tender_baseline": {"value": baseline, "page": source.get("page"), "quote": str(source.get("quote") or "")[:240]},
            "frozen_value": frozen,
            "stance": stance,
            "evidence_status": evidence_status,
            "owner_chapter_id": _owner_chapter(workflow, rid),
            "source_requirement_ids": [rid] if rid else [],
        })
    return entries


def freeze_commitment_ledger(workflow: dict, *, now: float | None = None) -> dict[str, Any]:
    """后台自动重算并冻结承诺账本；人工事实表值在每次重冻结时优先。"""
    entries = entries_from_workflow(workflow)
    facts = workflow.setdefault("technical_facts", {})
    previous = facts.get("commitment_ledger") if isinstance(facts.get("commitment_ledger"), dict) else {}
    stamp = iso_time(now) if now is not None else str(previous.get("frozen_at") or iso_time(0))
    ledger = {
        "entries": entries,
        "frozen_at": stamp,
        "version": int(previous.get("version") or 0) + 1,
        "source": "automatic_pre_write_freeze",
    }
    facts["commitment_ledger"] = ledger
    return ledger


def ledger_entries(workflow: dict | None) -> list[dict[str, Any]]:
    facts = (workflow or {}).get("technical_facts") or {}
    ledger = facts.get("commitment_ledger") or {}
    return [dict(item) for item in (ledger.get("entries") or []) if isinstance(item, dict)]


def partition_for_section(entries: list[dict[str, Any]], section_keys: set[str], limit: int = 12) -> tuple[list[dict], list[dict]]:
    owned = [item for item in entries if str(item.get("owner_chapter_id") or "") in section_keys]
    owned_keys = {str(item.get("commitment_key") or "") for item in owned}
    referenced = [item for item in entries if str(item.get("commitment_key") or "") not in owned_keys]
    return owned, referenced[:limit]
