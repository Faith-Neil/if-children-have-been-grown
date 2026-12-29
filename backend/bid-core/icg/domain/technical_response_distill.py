# 为什么有这个文件：response_type 在生成与核验闭环中的通用派生口径（ISSUE-076 T02）。
# 它解决什么问题：覆盖视图所有行的 response_type 过去始终为空——矩阵拟写只在偏离判断时写值，
# 正文生成后没有任何机制把「该条款已被本节正文响应」投影回 coverage。这里定义派生规则：
# 人工/矩阵 row.response_type 优先；否则对挂载节正文跑 _content_response_detail——
# matched → comply；fallback/unavailable → pending_review（待核）。系统永不自动产出 deviate
# （核心实质性条款负偏离只能由人工判定，红线）。exceed 在 T04 metric_slots 接入后补充。

from __future__ import annotations

import hashlib
import re
from typing import Any

PENDING = "pending_review"


def section_body_hash(body: str) -> str:
    # 证据与匹配口径已变化，拒绝复用旧版本宽松匹配产生的已响应投影。
    return hashlib.sha256(("rc4-output:" + (body or "").strip()).encode("utf-8")).hexdigest()[:16]


_QUANTITY_TOKEN = re.compile(r"\d+(?:\.\d+)?\s*(?:分钟|小时|钟头|分|个工作日|工作日|自然日|周|个月|月|年|天|日|人|名|次|台|套|项|%|％|TB|GB|MB)", re.IGNORECASE)


def _row_ledger_entries(workflow: dict | None, row: dict) -> list[dict]:
    if workflow is None:
        return []
    from icg.domain.commitment_ledger import ledger_entries
    rid = str(row.get("id") or "")
    if not rid:
        return []
    return [
        entry for entry in ledger_entries(workflow)
        if rid in [str(item) for item in (entry.get("source_requirement_ids") or [])]
    ]


_QUALIFICATION = re.compile(r"资质|业绩|案例证明|项目案例|证书|资格证明|认证证明|授权函|原厂授权")


def qualification_requirement(row: dict, entries: list[dict] | None = None) -> bool:
    """以已有条款、证据分类为准，不依赖特定客户或技术产品名。"""
    text = str(row.get("extracted_summary") or row.get("text") or "")
    return bool(
        str(row.get("category") or "") == "qualification"
        or _QUALIFICATION.search(text)
        or any(entry.get("category") == "qualification_or_case" for entry in (entries or []))
    )


def qualification_evidence_pending(workflow: dict | None, row: dict) -> bool:
    entries = _row_ledger_entries(workflow, row)
    if not qualification_requirement(row, entries):
        return False
    if row.get("evidence_status") in {"tender_only", "missing_evidence"}:
        return True
    if any(entry.get("evidence_status") in {"tender_only", "missing_evidence"}
           or entry.get("stance") == "missing_evidence" or entry.get("decision") == "reject"
           for entry in entries):
        return True
    if entries:
        return not any(entry.get("evidence_status") in {"ready", "company_profile"}
                       for entry in entries)
    # 招标原文或正文自述不是企业资质/业绩证据；没有企业证据只能待核。
    # A raw evidence ID is only a link, not proof of verification or tenant ownership.
    return True


def _validation_text(entry: dict, row: dict) -> str:
    baseline = str((entry.get("tender_baseline") or {}).get("value") or row.get("text") or row.get("extracted_summary") or "").strip()
    frozen = str(entry.get("frozen_value") or "").strip().strip("。；;，,")
    if not frozen:
        return baseline
    if _QUANTITY_TOKEN.fullmatch(frozen):
        match = _QUANTITY_TOKEN.search(baseline)
        if match:
            return baseline[:match.start()] + frozen + baseline[match.end():]
        return (baseline + "，按" + frozen + "执行").strip("，,")
    return frozen


def _all_metric_slots(text: str) -> list:
    from icg.domain.metric_slots import cadence_slots, headcount_slots, memoized_sla_slots
    return [*memoized_sla_slots(text), *headcount_slots(text), *cadence_slots(text)]


def _slots_satisfied(required_text: str, body: str) -> bool | None:
    """可解析量化槽位时给出 True/False；没有量化槽位时返回 None 交通用口径。"""
    from icg.domain.metric_slots import compare
    required = _all_metric_slots(required_text)
    if not required:
        return None
    actual = _all_metric_slots(body)
    for fact in required:
        candidates = [
            slot for slot in actual
            if slot.dimension == fact.dimension
            and (slot.severity == fact.severity or slot.severity == "general" or fact.severity == "general")
        ]
        if not candidates:
            return False
        verdicts = [compare(fact, slot) for slot in candidates]
        if any(verdict in {"weaker", "disjoint"} for verdict in verdicts):
            return False
        if not any(verdict in {"ok", "stricter"} for verdict in verdicts):
            return False
    return True


def _quantity_unit_verdict(required: list[dict], unit: str) -> str:
    from icg.domain.technical_constraint_coverage import quantities, quantity_ok
    actual = quantities(unit)
    missing = False
    conflict = False
    for fact in required:
        candidates = [
            item for item in actual
            if item.get("kind") == fact.get("kind")
            and (not fact.get("action") or item.get("action") == fact.get("action"))
        ]
        if not candidates or not any(quantity_ok(fact, item) for item in candidates):
            missing = True
            continue
        if any(not quantity_ok(fact, item) for item in candidates):
            conflict = True
    if conflict:
        return "conflict"
    return "missing" if missing else "ok"


def _quantities_satisfied(required_text: str, body: str) -> bool:
    """非标 SLA 量化承诺按语义相关句核验，避免服务期等无关同类数字误报冲突。"""
    from icg.domain.technical_constraint_coverage import constraint_features, evidence_windows, quantities, subject_matches
    required = quantities(required_text)
    if not required:
        return True
    splitter = re.compile(r"[^。！？" + chr(10) + r"]+")
    sentences = [item.strip() for item in splitter.findall(body or "") if item.strip()]
    units = [part.strip() for item in sentences for part in re.split(r"[，,；;]", item) if part.strip()]
    if not units:
        return False
    subject = str((constraint_features(required_text).get("subject") or ""))
    relevant = [item for item in units if subject and subject_matches(subject, item)] or units
    verdicts = [_quantity_unit_verdict(required, item) for item in relevant]
    if "conflict" in verdicts:
        return False
    if "ok" in verdicts:
        return True
    windows = evidence_windows(body or "", splitter)
    related_windows = [item for item in windows if subject and subject_matches(subject, item)]
    window_verdicts = [_quantity_unit_verdict(required, item) for item in related_windows]
    if "conflict" in window_verdicts:
        return False
    return "ok" in window_verdicts

def _commitment_satisfied(entry: dict, row: dict, body: str) -> bool:
    required_text = _validation_text(entry, row)
    if not _quantities_satisfied(required_text, body):
        return False
    verdict = _slots_satisfied(required_text, body)
    if verdict is not None:
        return verdict
    return True


def effective_response_type(row: dict, task: dict, section_body: str, workflow: dict | None = None) -> str | None:
    """单条款写后有效 response_type（只读投影，不改写矩阵人工值）。

    人工/矩阵值最高优先；commitment_ledger 只是写前计划立场，写后必须先核验正文
    实质命中且量化承诺兑现冻结值，才可投影 comply/exceed。缺证据、漏写、放宽或冲突
    一律 pending_review；系统永不自动产出 deviate。
    """
    manual = str(row.get("response_type") or "").strip()
    if manual:
        return manual
    if not section_body or not section_body.strip() or section_body.strip() == "待补":
        # SSOT 契约：章节尚未生成正文且无人工矩阵判定时不得投影任何 response_type；
        # 只有正文已生成时，matched→comply、未覆盖/冲突/缺证据→pending_review。
        return None
    if qualification_evidence_pending(workflow, row):
        return PENDING
    from icg.domain.technical_volume import _content_response_detail, _response_units
    _text, status = _content_response_detail(section_body, {}, row)
    if status != "matched":
        return PENDING

    section_body = "。".join(unit["response"] for unit in _response_units(section_body))
    entries = _row_ledger_entries(workflow, row)
    if entries:
        if any(str(entry.get("stance") or "") == "missing_evidence" or str(entry.get("evidence_status") or "") == "missing_evidence" for entry in entries):
            return PENDING
        if not all(_commitment_satisfied(entry, row, section_body) for entry in entries):
            return PENDING
        stances = {str(entry.get("stance") or "") for entry in entries}
        if "exceed" in stances:
            return "exceed"
        if stances == {"comply"}:
            return "comply"
        return PENDING

    required_text = str(row.get("text") or row.get("extracted_summary") or "")
    if not _quantities_satisfied(required_text, section_body):
        return PENDING
    from icg.domain.metric_slots import compare, memoized_sla_slots
    fact_slots = memoized_sla_slots(str(row.get("text") or row.get("extracted_summary") or ""))
    body_slots = memoized_sla_slots(section_body)
    if fact_slots:
        any_stricter = False
        for fact in fact_slots:
            candidates = [
                body for body in body_slots
                if body.dimension == fact.dimension
                and (body.severity == fact.severity or body.severity == "general" or fact.severity == "general")
            ]
            if not candidates:
                return PENDING
            verdicts = [compare(fact, body) for body in candidates]
            if any(verdict in {"weaker", "disjoint"} for verdict in verdicts):
                return PENDING
            if any(verdict == "stricter" for verdict in verdicts):
                any_stricter = True
        return "exceed" if any_stricter else "comply"
    return "comply"


def distill_response_types(workflow: dict, content: str, outline: dict) -> dict[str, dict[str, str]]:
    """全书派生投影：task_id -> {requirement_id: response_type}。

    只对挂载到叶子任务的条款投影；未挂载/无正文节不产生条目。
    """
    from icg.domain.technical_volume import section_body_for
    reqs = workflow.get("requirements") or {}
    headings = {str(item.get("task_id") or ""): item for item in (outline.get("headings") or []) if item.get("task_id")}
    out: dict[str, dict[str, str]] = {}
    for task in (workflow.get("response_tasks") or {}).values():
        if not isinstance(task, dict):
            continue
        task_id = str(task.get("task_id") or "")
        heading = headings.get(task_id) or {}
        body = section_body_for(content, outline, heading) if heading else ""
        projection: dict[str, str] = {}
        for rid in task.get("requirement_ids") or []:
            row = reqs.get(rid)
            if not isinstance(row, dict):
                continue
            value = effective_response_type(row, task, body, workflow)
            if value:
                projection[str(rid)] = value
        if projection:
            out[task_id] = projection
    return out


def refresh_distilled_types(workflow: dict, content: str) -> None:
    """write_volume 收尾调用：以最新正文全量重算并覆盖刷新每个任务的派生投影与正文哈希。
    正文清洗/重写后旧投影绝不残留——哈希不一致时 coverage_rows 读时现算，这里保证写时一致。
    """
    outline = workflow.get("technical_outline") or {}
    projection = distill_response_types(workflow, content, outline)
    from icg.domain.technical_volume import section_body_for
    headings = {str(item.get("task_id") or ""): item for item in (outline.get("headings") or []) if item.get("task_id")}
    for task in (workflow.get("response_tasks") or {}).values():
        if not isinstance(task, dict):
            continue
        task_id = str(task.get("task_id") or "")
        heading = headings.get(task_id) or {}
        body = section_body_for(content, outline, heading) if heading else ""
        task["distilled_body_hash"] = section_body_hash(body)
        ledger = ((workflow.get("technical_facts") or {}).get("commitment_ledger") or {})
        if ledger.get("version") is not None:
            task["distilled_ledger_version"] = ledger.get("version")
        else:
            task.pop("distilled_ledger_version", None)
        if task_id in projection:
            task["distilled_response_types"] = projection[task_id]
        else:
            task.pop("distilled_response_types", None)


def coverage_response_type(row: dict, task: dict, content: str, outline: dict, workflow: dict | None = None) -> str | None:
    """覆盖视图读取口径：人工/矩阵值优先；其次任务落盘投影（正文哈希一致时）；
    哈希不一致（正文已改/重写）则以最新正文现算，不回写任务。"""
    manual = str(row.get("response_type") or "").strip()
    if manual:
        return manual
    rid = str(row.get("id") or "")
    headings = {str(item.get("task_id") or ""): item for item in (outline.get("headings") or []) if item.get("task_id")}
    heading = headings.get(str(task.get("task_id") or "")) or {}
    from icg.domain.technical_volume import section_body_for
    body = section_body_for(content, outline, heading) if heading else ""
    if body.strip() and body.strip() != "待补" and qualification_evidence_pending(workflow, row):
        return PENDING
    stored = (task.get("distilled_response_types") or {}).get(rid)
    ledger = (((workflow or {}).get("technical_facts") or {}).get("commitment_ledger") or {})
    ledger_version = ledger.get("version")
    ledger_current = ledger_version is None or task.get("distilled_ledger_version") == ledger_version
    if stored and ledger_current and str(task.get("distilled_body_hash") or "") == section_body_hash(body):
        return stored
    return effective_response_type(row, task, body, workflow)


def response_type_source(row: dict, task: dict, content: str, outline: dict, workflow: dict | None = None) -> str:
    """effective_response_type 来源：人工矩阵值 / 正文派生 / 无可用投影。"""
    if str(row.get("response_type") or "").strip():
        return "manual"
    return "derived" if coverage_response_type(row, task, content, outline, workflow) else "none"
