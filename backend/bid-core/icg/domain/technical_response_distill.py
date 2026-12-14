# 为什么有这个文件：response_type 在生成与核验闭环中的通用派生口径（ISSUE-076 T02）。
# 它解决什么问题：覆盖视图所有行的 response_type 过去始终为空——矩阵拟写只在偏离判断时写值，
# 正文生成后没有任何机制把「该条款已被本节正文响应」投影回 coverage。这里定义派生规则：
# 人工/矩阵 row.response_type 优先；否则对挂载节正文跑 _content_response_detail——
# matched → comply；fallback/unavailable → pending_review（待核）。系统永不自动产出 deviate
# （核心实质性条款负偏离只能由人工判定，红线）。exceed 在 T04 metric_slots 接入后补充。

from __future__ import annotations

import hashlib
from typing import Any

PENDING = "pending_review"


def section_body_hash(body: str) -> str:
    return hashlib.sha256((body or "").strip().encode("utf-8")).hexdigest()[:16]


def effective_response_type(row: dict, task: dict, section_body: str, workflow: dict | None = None) -> str | None:
    """单条款的有效 response_type（只读投影，不改写矩阵人工值）。

    优先级：人工/矩阵已确认值（row.response_type 非空）→ 原值；
    正文命中（matched）→ comply；兜底模板或正文不可用（fallback/unavailable）→ pending_review。
    系统永不自动产出 deviate；无正文时返回 None（生成前不投影）。
    """
    manual = str(row.get("response_type") or "").strip()
    if manual:
        return manual
    # ISSUE-080：已冻结承诺账本是写作与覆盖口径 SSOT；missing_evidence 不映射成负偏离，
    # 只进入人工待核，系统仍绝不自动产出 deviate。
    if workflow is not None:
        from icg.domain.commitment_ledger import ledger_entries
        rid = str(row.get("id") or "")
        for entry in ledger_entries(workflow):
            if rid and rid in [str(item) for item in (entry.get("source_requirement_ids") or [])]:
                stance = str(entry.get("stance") or "")
                if stance in ("comply", "exceed"):
                    return stance
                if stance == "missing_evidence":
                    return PENDING
    if not section_body or not section_body.strip() or section_body.strip() == "待补":
        return None
    from icg.domain.technical_volume import _content_response_detail
    _text, status = _content_response_detail(section_body, {}, row)
    if status == "matched":
        from icg.domain.metric_slots import compare, sla_slots
        fact_slots = sla_slots(str(row.get("text") or row.get("extracted_summary") or ""))
        body_slots = sla_slots(section_body)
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
                # 同一维度同严重度只要存在劣化/不可比承诺，就不能因另一句更严而标 exceed；
                # 口径冲突由 verifier 另报，覆盖视图先进入人工待核。
                if any(verdict in {"weaker", "disjoint"} for verdict in verdicts):
                    return PENDING
                if any(verdict == "stricter" for verdict in verdicts):
                    any_stricter = True
            return "exceed" if any_stricter else "comply"
        return "comply"
    return PENDING


def distill_response_types(workflow: dict, content: str, outline: dict) -> dict[str, dict[str, str]]:
    """全书派生投影：task_id -> {requirement_id: response_type}。

    只对挂载到叶子任务的条款投影；未挂载/无正文节不产生条目。
    """
    from icg.domain.technical_volume import section_body
    reqs = workflow.get("requirements") or {}
    headings = {str(item.get("task_id") or ""): item for item in (outline.get("headings") or []) if item.get("task_id")}
    out: dict[str, dict[str, str]] = {}
    for task in (workflow.get("response_tasks") or {}).values():
        if not isinstance(task, dict):
            continue
        task_id = str(task.get("task_id") or "")
        heading = headings.get(task_id) or {}
        body = section_body(content, str(heading.get("number") or ""), str(heading.get("title") or "")) if heading else ""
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
    from icg.domain.technical_volume import section_body
    headings = {str(item.get("task_id") or ""): item for item in (outline.get("headings") or []) if item.get("task_id")}
    for task in (workflow.get("response_tasks") or {}).values():
        if not isinstance(task, dict):
            continue
        task_id = str(task.get("task_id") or "")
        heading = headings.get(task_id) or {}
        body = section_body(content, str(heading.get("number") or ""), str(heading.get("title") or "")) if heading else ""
        task["distilled_body_hash"] = section_body_hash(body)
        if task_id in projection:
            task["distilled_response_types"] = projection[task_id]
        else:
            task.pop("distilled_response_types", None)


def coverage_response_type(row: dict, task: dict, content: str, outline: dict) -> str | None:
    """覆盖视图读取口径：人工/矩阵值优先；其次任务落盘投影（正文哈希一致时）；
    哈希不一致（正文已改/重写）则以最新正文现算，不回写任务。"""
    manual = str(row.get("response_type") or "").strip()
    if manual:
        return manual
    rid = str(row.get("id") or "")
    headings = {str(item.get("task_id") or ""): item for item in (outline.get("headings") or []) if item.get("task_id")}
    heading = headings.get(str(task.get("task_id") or "")) or {}
    from icg.domain.technical_volume import section_body
    body = section_body(content, str(heading.get("number") or ""), str(heading.get("title") or "")) if heading else ""
    stored = (task.get("distilled_response_types") or {}).get(rid)
    if stored and str(task.get("distilled_body_hash") or "") == section_body_hash(body):
        return stored
    return effective_response_type(row, task, body)
