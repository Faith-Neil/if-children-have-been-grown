# 为什么有这个文件：按招标形式模板的列语义角色确定性装配偏离表（ISSUE-084 PR-3）。
# 它解决什么问题：旧表头关键字猜测会把「偏离说明表条款」误判列类型，且静态章节号在目录重排后失效；
# 这里严格按 ColumnSemanticRole 路由列值，响应状态只读 effective_response_type 与承诺账本 SSOT，
# 系统永不自动产出负偏离，章节/页码引用统一输出 [[ref:task_id]] 动态锚点。

from __future__ import annotations

import re
from typing import Any

from icg.domain.section_refs import format_section_ref

_VALID_ROLES = {"seq", "clause_no", "tender_req", "bid_response", "deviation_status", "section_page_ref", "remark", "custom"}


def _get(value: Any, key: str, default: Any = None) -> Any:
    if isinstance(value, dict):
        return value.get(key, default)
    return getattr(value, key, default)


def _as_dict(value: Any) -> dict:
    if isinstance(value, dict):
        return value
    if hasattr(value, "model_dump"):
        return value.model_dump()
    return dict(getattr(value, "__dict__", {}) or {})


def infer_column_semantic_role(header: str) -> str:
    """历史样表缺显式列角色时的结构语义推断；显式 FormColumnSpec 永远优先，不再按表名硬匹配。"""
    compact = re.sub(r"\s+", "", str(header or ""))
    if not compact:
        return "custom"
    if compact in {"序号", "编号", "项号"} or compact.startswith("序号"):
        return "seq"
    if "页码" in compact or ("投标文件" in compact and "章节" in compact) or ("章节" in compact and ("对应" in compact or "所在" in compact)):
        return "section_page_ref"
    if "条款号" in compact or "章节号" in compact or compact.endswith("编号"):
        return "clause_no"
    # 长表头「招标文件……偏离说明表条款的序号及内容」本质仍是招标要求列；
    # 必须先按主语与宾语结构路由，不能因出现“偏离说明”四字误作状态列。
    if "招标" in compact and any(token in compact for token in ("条款", "要求", "需求", "规格", "参数", "技术标准")):
        return "tender_req"
    if "偏离说明" in compact or compact in {"偏离", "响应", "响应情况", "符合性", "偏离情况", "响应状态"} or "偏离情况" in compact:
        return "deviation_status"
    if ("投标" in compact or "应答" in compact or ("响应" in compact and any(token in compact for token in ("详述", "内容", "方案", "措施")))) and "招标" not in compact:
        return "bid_response"
    if "说明" in compact or "备注" in compact or "理由" in compact:
        return "remark"
    if any(token in compact for token in ("招标", "要求", "条款", "规格", "参数", "需求", "技术标准")):
        return "tender_req"
    return "custom"


def template_columns(form_template: Any) -> list[dict[str, Any]]:
    """读取形式模板列；显式 semantic_role 精确生效，兼容旧 sample.headers。"""
    columns = _get(form_template, "columns") or []
    out: list[dict[str, Any]] = []
    for column in columns:
        header = str(_get(column, "raw_header", "") or "").strip()
        if not header:
            continue
        role = str(_get(column, "semantic_role", "") or "").strip()
        if role not in _VALID_ROLES:
            role = ""
        out.append({
            "raw_header": header,
            "semantic_role": role or infer_column_semantic_role(header),
            "required": bool(_get(column, "required", True)),
        })
    if out:
        return out
    for header in (_get(form_template, "headers") or []):
        text = str(header or "").strip()
        if text:
            out.append({"raw_header": text, "semantic_role": infer_column_semantic_role(text), "required": True})
    return out


def template_from_legacy_sample(sample: dict) -> dict:
    """把旧 find_samples 样表转换为列语义模板；列顺序与原始样表完全一致。"""
    return {
        "template_id": str(sample.get("template_id") or sample.get("file_id") or "legacy-sample"),
        "title": str(sample.get("title") or "技术偏离表"),
        "columns": [
            {"raw_header": str(header or ""), "semantic_role": infer_column_semantic_role(str(header or ""))}
            for header in (sample.get("headers") or [])
        ],
        "fill_rules": {"scope_mode": "deviations_only" if sample.get("mode") == "deviations" else "all"},
        "placement": "standalone_attachment" if sample.get("attachment") else "inline_section",
        "_legacy_sample": sample,
    }


def deviation_templates_for_workflow(workflow: dict) -> list[dict]:
    """形式库优先；历史项目没有 form_requirements 时回退既有样表扫描，保持单轨兼容。"""
    rows = list((workflow or {}).get("form_requirements") or [])
    nested = (workflow or {}).get("form_template_extract") or {}
    if not rows and isinstance(nested, dict):
        rows = list(nested.get("form_requirements") or [])
    forms: list[dict] = []
    for item in rows:
        if str(_get(item, "genre", "") or "") != "deviation_table":
            continue
        if str(_get(item, "target_volume", "technical") or "technical") not in {"technical", "both", ""}:
            continue
        if not template_columns(item):
            continue
        forms.append(_as_dict(item))
    if forms:
        return forms
    from icg.domain.technical_volume import find_samples
    samples = find_samples(workflow)
    return [template_from_legacy_sample(sample) for sample in samples]


def _fill_labels(form_template: Any) -> dict[str, str]:
    rules = _get(form_template, "fill_rules") or {}
    return {
        "comply": str(rules.get("comply_label") or "无偏离"),
        "exceed": str(rules.get("exceed_label") or "正偏离"),
        "deviate": str(rules.get("deviate_label") or "负偏离"),
        "not_applicable": str(rules.get("not_applicable_label") or "不适用"),
    }


def _scope_mode(form_template: Any) -> str:
    rules = _get(form_template, "fill_rules") or {}
    mode = str(rules.get("scope_mode") or "").strip()
    if mode in {"all", "deviations_only"}:
        return mode
    return "all"


def _entries(form_template: Any, workflow: dict) -> list[tuple[dict, dict, str]]:
    from icg.domain.technical_volume import _deviation_entries
    sample = {
        "mode": "all",
        "scope": "technical" if str(_get(form_template, "target_volume", "technical") or "technical") != "business" else "business",
    }
    return _deviation_entries(sample, workflow)


def _task_for_heading(workflow: dict, heading: dict) -> dict:
    task_id = str(heading.get("task_id") or "").strip()
    tasks = workflow.get("response_tasks") or {}
    task = None
    if task_id and isinstance(tasks, dict):
        task = tasks.get(task_id)
    elif task_id and isinstance(tasks, list):
        task = next((item for item in tasks if isinstance(item, dict) and str(item.get("task_id") or "") == task_id), None)
    return task if isinstance(task, dict) else dict(heading)


def _body_for(content: str, outline: dict, heading: dict) -> str:
    from icg.domain.technical_volume import section_body_for
    return section_body_for(content or "", outline or {}, heading or {})


def _effective_status(row: dict, task: dict, body: str, workflow: dict, labels: dict[str, str], finding_status: str | None = None) -> tuple[str, list[str]]:
    """取 effective_response_type 并映射招标模板枚举；核心条款资料缺口绝不自动负偏离。"""
    from icg.domain.technical_response_distill import PENDING, effective_response_type
    from icg.domain.technical_volume import critical
    value = finding_status if finding_status is not None else effective_response_type(row, task, body, workflow)
    notes: list[str] = []
    if critical(row) and value in {"deviate", None, "", PENDING, "pending_review"}:
        notes.append("核心实质性条款资料缺口，按无偏离填报，须人工确认")
        return f"{labels['comply']}（资料缺口，须人工确认）", notes
    if value in {None, "", PENDING, "pending_review"}:
        notes.append("响应状态待人工复核")
        return "待人工核验", notes
    if value == "exceed":
        return labels["exceed"], notes
    if value == "deviate":
        return labels["deviate"], notes
    if value == "not_applicable":
        return labels["not_applicable"], notes
    return labels["comply"], notes


def _ledger_commitments(workflow: dict, row: dict, body: str) -> list[str]:
    from icg.domain.commitment_ledger import ledger_entries
    from icg.domain.technical_response_distill import _commitment_satisfied
    rid = str(row.get("id") or "")
    if not rid:
        return []
    values: list[str] = []
    for entry in ledger_entries(workflow):
        if rid not in {str(item) for item in (entry.get("source_requirement_ids") or [])}:
            continue
        if str(entry.get("tier") or "") == "T3" or str(entry.get("decision") or "") == "reject":
            continue
        if str(entry.get("tier") or "") == "T2" and str(entry.get("decision") or "") != "approve":
            continue
        if str(entry.get("stance") or "") == "missing_evidence" or str(entry.get("evidence_status") or "") not in {"ready", "company_profile", "history_backed"}:
            continue
        if not _commitment_satisfied(entry, row, body):
            continue
        frozen = str(entry.get("frozen_value") or "").strip().strip("。；;，,")
        # 无正文对应的事实不得靠账本拼接冒充已写入。
        if frozen and re.sub(r"\s+", "", frozen) in re.sub(r"\s+", "", body) and frozen not in values:
            values.append(frozen)
    return values[:3]


def _commitment_sentence(value: str) -> str:
    # 已确认事实的引用，不把任意残句强行改写成对外承诺。
    compact = str(value or "").strip().strip("。；;，,")
    if not compact or re.match(r"^(?:从而|因而|以便|并且|以及|的|为|在|由)", compact):
        return ""
    if not re.search(r"\d", compact) and len(compact) < 5:
        return ""
    return f"已确认的履约依据：{compact}。"


def _merge_commitments(response: str, commitments: list[str]) -> str:
    out = str(response or "").strip()
    for value in commitments:
        if value and value in out:
            continue
        sentence = _commitment_sentence(value)
        if sentence and sentence not in out:
            out = (out + " " + sentence).strip()
    return out


def _clause_number(row: dict, clause_text: str, ordinal: int) -> str:
    for key in ("clause_no", "clause_number", "requirement_no", "source_clause_no", "tender_clause_no"):
        value = str(row.get(key) or "").strip()
        if value:
            return value
    match = re.match(r"^\s*((?:\d+(?:\.\d+)*)|[一二三四五六七八九十百]+)[、.．]?", clause_text or "")
    return match.group(1) if match else str(ordinal)


def _section_ref(heading: dict) -> str:
    task_id = str(heading.get("task_id") or "").strip()
    if heading.get("_unmounted"):
        return "待分配响应章节"
    if task_id:
        return f"详见第 {format_section_ref(task_id)} 节"
    number = str(heading.get("number") or "").strip()
    return f"详见第 {number} 节" if number else "详见相关章节"


def _clean_cell(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).replace("|", "／").strip()


def _effective_template(form_template: Any) -> Any:
    if template_columns(form_template):
        return form_template
    from icg.domain.technical_volume import FALLBACK_DEVIATION_SAMPLE
    return template_from_legacy_sample(dict(FALLBACK_DEVIATION_SAMPLE))


def deviation_table_rows(workflow: dict, content: str, form_template: Any, *, model: Any = None) -> list[list[str]]:
    """按列语义角色输出数据行（不含表头）。只有未命中正文的兜底子集调用既有 LLM 缓存保护链。"""
    from icg.domain.knowledge_anonymize import scrub_names
    from icg.domain.technical_response_distill import effective_response_type, qualification_evidence_pending
    from icg.domain.technical_volume import _core_response_match, critical
    from icg.domain.response_finding import response_finding

    form_template = _effective_template(form_template)
    columns = template_columns(form_template)
    if not columns:
        return []
    labels = _fill_labels(form_template)
    merge_status_notes = (
        not any(column["semantic_role"] == "remark" for column in columns)
        and any(column["semantic_role"] == "deviation_status" and "偏离说明" in column["raw_header"] for column in columns)
    )
    outline = workflow.get("technical_outline") or {}
    entries = _entries(form_template, workflow)
    deviations_only = _scope_mode(form_template) == "deviations_only"
    prepared: list[dict[str, Any]] = []
    fallback_pool: list[dict[str, Any]] = []
    for ordinal, (heading, row, clause_text) in enumerate(entries, start=1):
        task = _task_for_heading(workflow, heading)
        finding = response_finding(workflow, content or "", heading, row, task)
        body, effective_type = finding.body, finding.status
        if deviations_only and not critical(row) and effective_type == "comply":
            continue
        response, source = finding.response, finding.source
        commitments = _ledger_commitments(workflow, row, body) if source == "matched" else []
        response = _merge_commitments(response, commitments)
        status, notes = _effective_status(row, task, body, workflow, labels, finding.status)
        if source in {"fallback", "unavailable"} and status in {labels["comply"], labels["exceed"]}:
            status = (f"{labels['comply']}（资料缺口，须人工确认）" if critical(row) else "待人工核验")
        if row.get("response_type"):
            notes.append("响应状态依据人工/矩阵确认")
        if source in {"fallback", "unavailable"}:
            notes.append("本节响应依据待人工核验")
        rid = str(row.get("id") or "")
        prepared.append({
            "ordinal": ordinal, "heading": heading, "row": row, "clause_text": clause_text,
            "task": task, "body": body, "response": response, "response_source": source,
            "commitments": commitments, "status": status, "notes": notes, "rid": rid,
        })
        if source == "fallback" and not qualification_evidence_pending(workflow, row) and _core_response_match(clause_text, body):
            fallback_pool.append({
                "id": rid,
                "clause": clause_text,
                "section_key": str(heading.get("task_id") or heading.get("requirement_id") or heading.get("number") or ""),
                "section_number": str(heading.get("number") or ""),
                "section_title": str(heading.get("title") or ""),
                "body": body,
                "require_source_grounding": True,
            })

    for ordinal, item in enumerate(prepared, start=1):
        item["ordinal"] = ordinal

    llm_responses: dict[str, str] = {}
    if fallback_pool and model is not None:
        from icg.domain.technical_deviation_llm import refine_deviation_fallbacks
        try:
            from icg.domain.technical_volume import _stream_concurrency
            workers = _stream_concurrency()
        except Exception:
            workers = 2
        llm_responses, audit = refine_deviation_fallbacks(model, workflow, content or "", fallback_pool, max_workers=workers)
        workflow["technical_deviation_llm_audit"] = {
            **audit, "advisory_only": True, "unresolved_authoritative": len(llm_responses),
        }

    foreign = list(workflow.get("foreign_entity_names") or [])
    rows: list[list[str]] = []
    for item in prepared:
        rid = item["rid"]
        # A model-assisted paraphrase may be useful for review, but a second
        # artifact must not silently use a different response than the trace.
        # Only source-resolved ResponseFinding text is authoritative.
        response = str(item["response"] or "")
        response = _merge_commitments(response, item["commitments"])
        row = item["row"]
        heading = item["heading"]
        reason = str(row.get("deviation_reason") or row.get("reason") or "").strip()
        if reason:
            # Matrix/history explanations are not independent evidence for
            # additional numeric or commercial undertakings. The derived table
            # must not reintroduce a claim that section admission withheld.
            # Preserve the stored explanation for review; only withhold its
            # derived export copy, as a whole, with a visible unresolved mark.
            from icg.domain.technical_volume import _admit_generated_facts
            _safe_reason, unsupported_reason = _admit_generated_facts(reason, [row], workflow, "")
            if unsupported_reason:
                reason = "[待商务确认：偏离说明依据]"
        notes = list(item["notes"])
        if reason and reason not in notes and (row.get("response_type") or item["status"] != labels["comply"]):
            notes.append(reason)
        values: list[str] = []
        for column in columns:
            role = column["semantic_role"]
            if role == "seq":
                value = str(item["ordinal"])
            elif role == "clause_no":
                value = _clause_number(row, item["clause_text"], item["ordinal"])
            elif role == "tender_req":
                value = item["clause_text"]
            elif role == "bid_response":
                value = response
            elif role == "deviation_status":
                value = item["status"]
                if merge_status_notes and "偏离说明" in column["raw_header"]:
                    detail = reason
                    if detail and item["status"] in {labels["exceed"], labels["deviate"]}:
                        value = f"{value}：{detail}"
            elif role == "section_page_ref":
                value = _section_ref(heading)
            elif role == "remark":
                value = "；".join(dict.fromkeys(note for note in notes if note))
            else:
                value = ""
            values.append(_clean_cell(value))
        if foreign:
            values = [scrub_names(value, foreign) for value in values]
        rows.append(values)
    return rows


def render_deviation_table(workflow: dict, content: str, form_template: Any, *, model: Any = None) -> str:
    """渲染一份偏离表 Markdown；列结构严格来自模板 columns/semantic_role，模板缺列时回退标准五列。"""
    form_template = _effective_template(form_template)
    columns = template_columns(form_template)
    title = str(_get(form_template, "title", "") or "技术偏离表").strip() or "技术偏离表"
    headers = [column["raw_header"] for column in columns]
    lines = [
        f"## {title}",
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in deviation_table_rows(workflow, content, form_template, model=model):
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def render_deviation_section_markdown(workflow: dict, content: str, form_template: Any, *, model: Any = None) -> str:
    """technical_volume 鸭子类型软接入口；返回挂载节正文（不重复携带节标题），与独立表同一渲染轨。"""
    lines = render_deviation_table(workflow, content, form_template, model=model).splitlines()
    if lines and lines[0].lstrip().startswith("##"):
        lines = lines[1:]
    while lines and not lines[0].strip():
        lines = lines[1:]
    return "\n".join(lines)
