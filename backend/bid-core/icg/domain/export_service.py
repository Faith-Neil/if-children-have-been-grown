# 为什么有这个文件：由原 workflow.py 模块化解耦生成的导出领域服务。
# 它解决什么问题：
# 1. 提供双卷 Word 导出（APP-M2-T012）、内部评审稿脱敏与正式递交版定稿门禁核验（PRD §5.8.5）；
# 2. 导出 Word 文档 SHA-256 指纹校验与下载权限控制；
# 3. 继承 CheckOrchestratorMixin 提供平滑合规检查向下兼容。

from __future__ import annotations

import hashlib
import json
import re
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable

from icg.domain.domain import Chapter, DemoService, DemoState, DomainError, Principal, iso_time, new_id
from icg.domain.project_access import VOLUMES, lead
from icg.domain.generation_context import resolve_fact_variables
from icg.domain.check_orchestrator import (
    CheckBlockerError,
    CheckOrchestratorMixin,
    SHANGHAI,
)

DOCX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def evidence_gate_error(items: list[dict]) -> DomainError:
    """Preserve clause context and stable identities in the RFC 7807 details."""
    return DomainError(
        409, "EVIDENCE_GATE_BLOCKED",
        "正文存在证据门禁硬阻断项，修正后才可导出。",
        {"items": [{"id": i.get("id"), "chapter_id": i.get("chapter_id"),
                    "category": (i.get("details") or {}).get("gate_category"),
                    **(i.get("details") or {}), "message": i.get("message")}
                   for i in items[:20]], "total": len(items)},
    )


def _presentation_statement(body: str, start: int, end: int, statement: str) -> str:
    """Remove only proven, whole-line decorative emphasis, not quote/claim syntax.

    Word sanitation strips paired single-star emphasis. Require the original
    whole line to contain precisely a matched delimiter pair around the text;
    do not normalize arbitrary stars, citations, negation, quote prefixes,
    holder names, table roles, or technical wildcards.
    """
    line_start = body.rfind("\n", 0, start) + 1
    line_end = body.find("\n", end)
    line = body[line_start:line_end if line_end >= 0 else len(body)].strip()
    value = statement.strip()
    if re.fullmatch(r"\*[^*\s](?:[^*\r\n]*[^*\s])?\*", line):
        from icg.domain.export_sanitizer import strip_literal_stars
        if strip_literal_stars(line) == line[1:-1]:
            if value.startswith("*") and line.startswith(value):
                value = value[1:]
            if value.endswith("*") and line.endswith(value):
                value = value[:-1]
    return value


def _artifact_issue_signature(issue: dict, body: str) -> tuple:
    details = {key: value for key, value in (issue.get("details") or {}).items()
               if key not in ("span", "hit_key", "section_no")}
    span = (issue.get("details") or {}).get("span") or []
    if len(span) == 2 and isinstance(details.get("sentence"), str):
        details["sentence"] = _presentation_statement(body, span[0], span[1], details["sentence"])
    return (issue.get("code"), issue.get("severity"), issue.get("message"),
            json.dumps(details, ensure_ascii=False, sort_keys=True))


def _released_artifact_occurrences(source: str, workflow: dict, materials, chapter_id: str,
                                   fingerprint: str, artifacts: dict[str, str],
                                   replay: Callable[[str], dict[str, str]]) -> dict[str, set[tuple]]:
    """Transport exact committed occurrence provenance through deterministic assembly.

    A current release authorizes one committed span, not a phrase or artifact
    offset. Probe the *same* pure deterministic pipeline with unique ephemeral
    boundary tags; after removing the tags, every artifact must be byte-for-byte
    identical to the real artifact. Unprovable transforms, lost/copied tags,
    overlapping ambiguity and unpositioned aggregate warnings fail closed.
    No tags or replay output enter the actual export record.
    """
    from icg.domain.check_orchestrator import release_record_for
    from icg.domain.evidence_gate import gate_issues_for_body, _statement_span
    releases = workflow.get("check_releases") or {}
    if not releases:
        return {}
    candidates = []
    try:
        committed_issues = gate_issues_for_body(source, workflow=workflow, chapter_id=chapter_id, materials=materials)
    except Exception as exc:
        raise DomainError(409, "EVIDENCE_GATE_BLOCKED", "证据门禁未完成，不能导出，请重新检查。",
                          {"reason": "EVIDENCE_GATE_UNAVAILABLE"}) from exc
    for issue in committed_issues:
        span = (issue.get("details") or {}).get("span")
        if not (issue.get("severity") == "warning" and isinstance(span, list) and len(span) == 2
                and 0 <= span[0] < span[1] <= len(source)
                and release_record_for(issue, releases, fingerprint=fingerprint)):
            continue
        candidates.append((issue, tuple(span)))
    if not candidates:
        return {}
    # Private-use tags are deliberately not syntax, HTML, citations or numbers.
    # The nonce is checked against every real input/output to prevent collision.
    nonce = new_id("origin").translate(str.maketrans("0123456789abcdef", "ghijklmnopqrstuv"))
    prefix = "\ue000" + nonce + ":"
    if prefix in source or any(prefix in value for value in artifacts.values()):
        return {}
    tokens = {}
    insertions: dict[int, list[str]] = {}
    for index, (issue, (start, end)) in enumerate(candidates):
        left, right = prefix + str(index) + "L\ue001", prefix + str(index) + "R\ue001"
        tokens[left] = (index, "L")
        tokens[right] = (index, "R")
        insertions.setdefault(start, []).append(left)
        insertions.setdefault(end, []).append(right)
    tagged = source
    for offset, marks in sorted(insertions.items(), reverse=True):
        tagged = tagged[:offset] + "".join(marks) + tagged[offset:]
    token_pattern = re.compile(re.escape(prefix) + r"\d+[LR]\ue001")
    try:
        probed = replay(tagged)
    except Exception:
        # An unsupported transform must never allow a warning by approximate
        # matching. The real assembly has already succeeded independently.
        return {}
    positions: dict[str, dict[tuple[int, str], list[int]]] = {}
    for key, actual in artifacts.items():
        text = probed.get(key)
        if not isinstance(text, str) or token_pattern.sub("", text) != actual:
            return {}
        seen: dict[tuple[int, str], list[int]] = {}
        clipped = 0
        for match in token_pattern.finditer(text):
            token = tokens.get(match.group())
            if token is None:
                return {}
            seen.setdefault(token, []).append(match.start() - clipped)
            clipped += len(match.group())
        positions[key] = seen

    proofs: dict[str, set[tuple]] = {}
    for index, (issue, (source_start, source_end)) in enumerate(candidates):
        # Each stage comprises main body and attachment. An inserted/copy of a
        # released source cannot consume the same grant twice in one artifact stage.
        for stage in (("raw_markdown", "raw_attachment"), ("markdown", "attachment"), ("body",)):
            keys = [key for key in stage if key in artifacts]
            left = [(key, pos) for key in keys for pos in positions[key].get((index, "L"), [])]
            right = [(key, pos) for key in keys for pos in positions[key].get((index, "R"), [])]
            if len(left) != 1 or len(right) != 1 or left[0][0] != right[0][0]:
                continue
            key, start = left[0]
            _, end = right[0]
            actual = artifacts[key]
            if end <= start or actual[start:end] != source[source_start:source_end]:
                continue
            # Do not carry approval into a changed statement/holder context.
            if (_presentation_statement(actual, start, end, _statement_span(actual, start, end)) !=
                    _presentation_statement(source, source_start, source_end, _statement_span(source, source_start, source_end))):
                continue
            proofs.setdefault(key, set()).add((start, end, _artifact_issue_signature(issue, source)))
    return proofs


def require_safe_artifact(body: str, workflow: dict, materials, chapter_id: str, *, formal: bool = False,
                          released_occurrences: set[tuple] | None = None) -> list[dict]:
    from icg.domain.evidence_gate import gate_issues_for_body, internal_hard_blockers
    try:
        issues = gate_issues_for_body(body, workflow=workflow, chapter_id=chapter_id, materials=materials)
    except Exception as exc:
        raise DomainError(409, "EVIDENCE_GATE_BLOCKED", "证据门禁未完成，不能导出，请重新检查。", {"reason": "EVIDENCE_GATE_UNAVAILABLE"}) from exc
    hard = internal_hard_blockers(issues)
    if hard:
        raise evidence_gate_error(hard)
    if formal:
        # The R30 claim evaluator is also used on the assembled artifact for
        # explicit payment plans. It is read-only; no formatting or warning
        # release may authorize a changed/missing payment event.
        from icg.domain.claim_contracts import payment_events
        if payment_events(body):
            from icg.domain.technical_volume import evaluate_generated_claims
            try:
                conflicts = [finding for finding in evaluate_generated_claims(body, [], workflow, materials)
                             if finding.get("semantic") == "payment_schedule"]
            except Exception as exc:
                raise DomainError(409, "EVIDENCE_GATE_BLOCKED", "付款承诺核验未完成，不能导出。",
                                  {"reason": "CLAIM_CHECK_INCOMPLETE"}) from exc
            if conflicts:
                raise DomainError(409, "EVIDENCE_GATE_BLOCKED", "付款计划与已确认招标依据不一致，不能导出。",
                                  {"reason": "PAYMENT_SCHEDULE_CONFLICT", "items": conflicts})
        allowed = released_occurrences or set()
        unresolved = []
        for issue in issues:
            details = issue.get("details") or {}
            span = details.get("span") or []
            # A released warning cannot manufacture a required missing table.
            if (details.get("missing_evidence") == "table_completion" or len(span) != 2 or (span[0], span[1], _artifact_issue_signature(issue, body)) not in allowed):
                unresolved.append(issue)
        if unresolved:
            raise evidence_gate_error(unresolved)
    return issues


def chapter_export_block(title: str, body: str) -> str:
    # 分册里的章节名要成为一级标题，正文仍按原行保留。
    return f"# {title}\n{body}"


def section_ref_numbers(outline: dict | None) -> dict[str, str]:
    """task_id -> 实时章节号；docx 渲染层用它把 [[ref:task_id]] 转为 _Sec_* 超链接。"""
    out: dict[str, str] = {}
    for heading in ((outline or {}).get("headings") or []):
        task_id = str(heading.get("task_id") or "").strip()
        number = str(heading.get("number") or "").strip()
        if task_id and number:
            out[task_id] = number
    return out


def confirmed_heading_identities(outline: dict | None) -> list[str]:
    """已确认目录标题的显示身份（编号+标题）；标点是标题本体，导出层不得按伪标题启发式误降级。"""
    identities: list[str] = []
    for heading in ((outline or {}).get("headings") or []):
        number = str(heading.get("number") or "").strip()
        title = str(heading.get("title") or "").strip()
        text = (number + " " + title).strip() if number else title
        if text and text not in identities:
            identities.append(text)
    return identities


def _obj_get(value: Any, key: str, default: Any = None) -> Any:
    if isinstance(value, dict):
        return value.get(key, default)
    return getattr(value, key, default)


def _template_placement(form_template: Any) -> str:
    placement = str(_obj_get(form_template, "placement", "") or "").strip()
    if placement in {"inline_section", "standalone_attachment"}:
        return placement
    legacy = _obj_get(form_template, "_legacy_sample", {}) or {}
    return "standalone_attachment" if legacy.get("attachment") else "inline_section"


def _deviation_table_body(markdown: str) -> str:
    """去掉 render_deviation_table 自带二级表题；原位嵌入已挂载节时保留节标题本身。"""
    lines = str(markdown or "").splitlines()
    if lines and lines[0].lstrip().startswith("##"):
        lines = lines[1:]
    while lines and not lines[0].strip():
        lines = lines[1:]
    return "\n".join(lines).strip()


def technical_export_parts(workflow: dict, title: str, content: str, *, model: Any = None, formal: bool = False) -> dict:
    """技术内部稿导出装配：偏离表单轨走 deviation_renderer，卷首索引启用时旁路旧评分补丁。"""
    from icg.domain.deviation_renderer import (
        deviation_templates_for_workflow,
        render_deviation_table,
        template_from_legacy_sample,
        template_columns,
    )
    from icg.domain.export_sanitizer import inject_scoring_scorecard, sanitize_markdown
    from icg.domain.scoring_index_docx import has_scoring_index_entries
    from icg.domain.technical_fact_sheet import prompt_fact_sheet_json
    from icg.domain.technical_volume import (
        FALLBACK_DEVIATION_SAMPLE,
        NO_SAMPLE,
        chapter_markdown,
        find_samples,
        outline_heading_markers,
        replace_section_body,
        section_body_for,
    )

    outline = workflow.get("technical_outline") or {}
    samples = find_samples(workflow)
    templates = deviation_templates_for_workflow(workflow)
    extracted_template = bool(templates)
    if not templates and not formal:
        templates = [template_from_legacy_sample(dict(FALLBACK_DEVIATION_SAMPLE))]

    def form_error(form: Any, reason: str) -> None:
        raise DomainError(409, "RULES_INCOMPLETE", "必需形式表单尚未完整装配，不能生成正式递交版。",
                          {"reason": reason, "template_id": _obj_get(form, "template_id"),
                           "title": _obj_get(form, "title")})

    if formal:
        # Explicit official forms must never be quietly replaced with a generic
        # fallback or omitted. Packaging requirements are checked separately.
        for form in workflow.get("form_requirements") or []:
            if _obj_get(form, "target_volume", "technical") not in ("technical", "both", ""):
                continue
            genre, placement = _obj_get(form, "genre"), _obj_get(form, "placement")
            if genre == "deviation_table" and not template_columns(form):
                form_error(form, "FORM_COLUMNS_INCOMPLETE")
            if genre == "structured_form" and placement in ("inline_section", "standalone_attachment"):
                form_error(form, "MANDATORY_FORM_ASSEMBLY_UNAVAILABLE")
            if genre == "commitment_letter":
                headings = [h for h in outline.get("headings", [])
                            if h.get("form_template_id") == _obj_get(form, "template_id")]
                from icg.domain.redline_board import _commitment_missing_elements
                if placement == "standalone_attachment" or not headings:
                    form_error(form, "MANDATORY_FORM_ASSEMBLY_UNAVAILABLE")
                if any(_commitment_missing_elements(section_body_for(content, outline, h), form) for h in headings):
                    form_error(form, "COMMITMENT_FORM_INCOMPLETE")

    rendered_cache: dict[str, str] = {}

    def render_form(form_template: Any) -> str:
        key = "|".join([
            str(_obj_get(form_template, "template_id", "") or ""),
            str(_obj_get(form_template, "title", "") or ""),
            str(id(form_template)),
        ])
        if key not in rendered_cache:
            rendered_cache[key] = render_deviation_table(workflow, content, form_template, model=None if formal else model)
            if formal:
                # Check the un-sanitized authoritative table: pending notes are
                # not proof merely because final formatting removes internal marks.
                columns = template_columns(form_template)
                rows = [line.strip().strip("|").split("|")
                        for line in rendered_cache[key].splitlines() if line.lstrip().startswith("|")][2:]
                if not rows and (_obj_get(form_template, "fill_rules", {}) or {}).get("scope_mode") != "deviations_only":
                    form_error(form_template, "DEVIATION_ROWS_MISSING")
                for row in rows:
                    if len(row) != len(columns):
                        form_error(form_template, "DEVIATION_ROWS_INCOMPLETE")
                    for column, cell in zip(columns, row):
                        role = column["semantic_role"]
                        if (column.get("required", True) and role in ("tender_req", "bid_response", "deviation_status")
                                and not cell.strip()):
                            form_error(form_template, "DEVIATION_ROWS_INCOMPLETE")
                        if role != "tender_req" and re.search(r"待(?:人工|商务|核验|核对|复核|补|确认)|资料缺口|需要核对", cell):
                            form_error(form_template, "DEVIATION_RESPONSE_UNRESOLVED")
        return rendered_cache[key]

    headings = list(outline.get("headings") or [])
    mounted = [heading for heading in headings if str(heading.get("rendering_genre") or "") == "deviation_table"]
    forms_by_id = {
        str(_obj_get(form, "template_id", "") or ""): form
        for form in templates
        if str(_obj_get(form, "template_id", "") or "")
    }
    working_content = str(content or "")
    markers = outline_heading_markers(outline)
    mounted_forms = set()
    for heading in mounted:
        key = str(heading.get("form_template_id") or "")
        form = forms_by_id.get(key)
        if form is None:
            inline_templates = [item for item in templates if _template_placement(item) == "inline_section"]
            if formal and (key or len(inline_templates) != 1):
                form_error({"template_id": key, "title": heading.get("title")}, "MANDATORY_FORM_MOUNT_MISSING")
            form = (inline_templates or templates)[0] if templates else None
        if form is None:
            continue
        mounted_forms.add(id(form))
        table_markdown = render_form(form)
        body = _deviation_table_body(table_markdown)
        if body:
            updated = replace_section_body(
                working_content,
                str(heading.get("number") or ""),
                str(heading.get("title") or ""),
                body,
                markers,
            )
            if formal and _deviation_table_body(table_markdown) not in updated:
                form_error(form, "MANDATORY_FORM_MOUNT_MISSING")
            working_content = updated

    markdown = chapter_markdown(title, working_content)
    fact_prompt = prompt_fact_sheet_json(workflow)
    markdown = inject_scoring_scorecard(
        markdown,
        fact_prompt.get("scoring_rules"),
        scoring_index_enabled=has_scoring_index_entries(workflow),
    )

    # 目录已挂载偏离表节时，正文内不再在卷末重复拼一份；独立附件仍稳定产出。
    inline = [form for form in templates if _template_placement(form) == "inline_section" and id(form) not in mounted_forms]
    if formal and inline:
        form_error(inline[0], "MANDATORY_FORM_MOUNT_MISSING")
    if inline:
        markdown += "\n\n" + "\n\n".join(render_form(form) for form in inline)
    attached = [form for form in templates if _template_placement(form) == "standalone_attachment"]
    if not formal and not attached:
        attached = templates[:1]
    attachment = "\n\n".join(render_form(form) for form in attached)
    raw_markdown, raw_attachment = markdown, attachment
    markdown = sanitize_markdown(markdown)
    attachment = sanitize_markdown(attachment)
    from icg.domain.section_refs import resolve_section_refs
    _resolved, anchor_audit = resolve_section_refs(markdown + "\n" + attachment, outline)
    if anchor_audit:
        workflow["section_ref_audit"] = anchor_audit
    else:
        workflow.pop("section_ref_audit", None)
    return {
        "markdown": markdown,
        "attachment": attachment,
        "raw_markdown": raw_markdown,
        "raw_attachment": raw_attachment,
        "note": "" if (samples or extracted_template) else NO_SAMPLE + "已按标准五列模板导出。",
    }


def docx_render_options(workflow: dict, volume: str, *, style: Any = None) -> dict:
    """导出渲染期上下文（不入库）：动态锚点映射、已确认标题身份与技术分册卷首《评标索引表》 XML。"""
    outline = workflow.get("technical_outline") or {}
    options = {
        "section_refs": section_ref_numbers(outline),
        "confirmed_headings": confirmed_heading_identities(outline),
        "scoring_index_xml": "",
    }
    if volume == "technical":
        from icg.domain.scoring_index_docx import build_scoring_index_xml
        options["scoring_index_xml"] = build_scoring_index_xml(workflow, outline, style=style)
    return options


def docx_validators(workflow: dict, volumes: list[str]) -> dict:
    from icg.domain.export_qa import docx_validator
    outline = workflow.get("technical_outline") or {}
    return {
        volume: docx_validator(outline=outline if volume == "technical" else None, workflow=workflow, volume=volume)
        for volume in volumes
    }


WORD_DEFAULT_FORMAT_METADATA = {
    "page_size": "A4",
    "orientation": "portrait",
    "margins": {
        "top": 72,
        "bottom": 72,
        "left": 72,
        "right": 72,
        "top_cm": 2.5,
        "bottom_cm": 2.5,
        "left_cm": 2.8,
        "right_cm": 2.6,
    },
    "font_family": "SimSun",
    "fonts": {
        "cover_title": "方正小标宋",
        "cover_project": "黑体",
        "h1": "黑体",
        "h2": "楷体_GB2312",
        "h3": "仿宋_GB2312",
        "body": "仿宋_GB2312",
        "table": "宋体",
        "header": "宋体",
        "toc": "宋体",
    },
    "font_sizes_pt": {
        "cover_title": 22.0,
        "cover_project": 16.0,
        "h1": 16.0,
        "h2": 15.0,
        "h3": 14.0,
        "body": 14.0,
        "table": 10.5,
        "header": 10.5,
        "toc": 12.0,
    },
    "line_spacing": {
        "body_line_pt": 28.0,
        "body_first_line_chars": 200,
        "body_first_line_twips": 560,
    },
    "h1_align": "center",
}


class ExportServiceMixin(CheckOrchestratorMixin):
    """导出与下载领域编排 Mixin。"""

    @staticmethod
    def _mask(text: str) -> str:
        # 内部稿不能主动输出身份证、手机号、银行账户长号码。
        text = re.sub(r"(?<![0-9])([0-9]{3})[0-9]{11}([0-9]{3}[0-9Xx])(?![0-9])", r"\1***********\2", text)
        text = re.sub(r"(?<![0-9])([1][3-9][0-9])[0-9]{4}([0-9]{4})(?![0-9])", r"\1****\2", text)
        return re.sub(r"(?<![0-9])[0-9]{12,}([0-9]{4})(?![0-9])", r"************\1", text)

    def export(self, principal: Principal, project_id: str, payload: dict, expected: str | None, key: str | None):
        def operation(state, project, workflow):
            from icg.domain.technical_sources import technical_only as is_technical_only
            if payload.get("kind") != "submission" and is_technical_only(state, project_id) and workflow.get("technical_outline"):
                return self._export_technical_draft(state, project, workflow, principal, project_id, payload)
            check = workflow["checks"].get(payload["check_id"])
            if check is None:
                raise DomainError(404, "NOT_FOUND", "未找到本项目检查批次。")
            if check["fingerprint"] != self._fingerprint(state, project_id):
                raise DomainError(409, "CHECK_STALE", "正文、项目资料或证据已更新，请重新检查。")

            check_issues = check.get("issues", [])
            if any(i.get("code") == "EVIDENCE_GATE_UNAVAILABLE" for i in check_issues):
                raise DomainError(409, "EVIDENCE_GATE_BLOCKED", "证据门禁未完成，不能导出，请重新检查。", {"reason": "EVIDENCE_GATE_UNAVAILABLE"})
            has_blockers = any(i.get("severity") in ("blocker", "blocking", "critical") for i in check_issues)

            # ISSUE-083 PR-2 §5.2 导出分层：内部评审稿同样硬阻断 T3 越权法律措辞
            # 与 SLA 负偏离两类；其余 gate 缺口允许带提示导出（warning 不挡内部稿）。
            if payload.get("kind") != "submission":
                from icg.domain.evidence_gate import internal_hard_blockers
                hard = internal_hard_blockers(check_issues)
                if hard:
                    raise evidence_gate_error(hard)

            if payload.get("kind") == "submission" and has_blockers:
                raise CheckBlockerError("分册最新检查结果存在未解决的废标或星号条款阻断项，无法导出正式递交版。")

            scope = payload.get("volume", "all")
            from icg.domain.project_access import project_volumes, rule_scope
            technical_only = len(project_volumes(state, project_id)) == 1
            rule_scope(state, project_id, scope)  # 只写技术标时请求商务分册 → 404
            required_volumes = set(project_volumes(state, project_id)) if scope == "all" else {scope}

            if payload.get("kind") == "submission":
                from icg.domain.check_orchestrator import scoring_catalog_incomplete
                if "technical" in required_volumes and scoring_catalog_incomplete(workflow):
                    raise DomainError(409, "SCORING_EXTRACT_MISSING", "评分原文覆盖不完整，不能生成正式递交版。",
                                      {"reason": "SCORING_CATALOG_INCOMPLETE"})
                # 分册定稿闸门（PRD §5.8.5）：所选分册必须全部经负责人或管理员定稿锁定
                volumes_state = workflow.get("volumes", {})
                unfinalized = [
                    vol for vol in sorted(required_volumes)
                    if not volumes_state.get(vol, {}).get("is_finalized")
                ]
                if unfinalized:
                    unfinalized_names = "、".join("技术分册" if v == "technical" else "商务分册" for v in unfinalized)
                    raise DomainError(
                        409,
                        "RULES_INCOMPLETE",
                        f"完整合规规则与分册定稿未完成：{unfinalized_names}尚未完成责任人定稿锁定，不能把本地内部稿冒充递交版。"
                    )
                from icg.domain.volume_review import volume_snapshot
                drifted = [vol for vol in sorted(required_volumes)
                           if volumes_state.get(vol, {}).get("snapshot") is not None
                           and volumes_state[vol]["snapshot"] != volume_snapshot(state, project_id, vol)]
                if drifted:
                    raise DomainError(409, "RULES_INCOMPLETE", "定稿后正文有改动，须解锁、重新检查和复核后再定稿。",
                                      {"volumes": drifted})

            is_internal_review = payload.get("kind") == "internal_review"
            if not is_internal_review and not check["passed"]:
                raise DomainError(409, "CHECK_FAILED", "当前已实现的流程检查仍有阻断项。")

            if check["volume"] != scope:
                raise DomainError(409, "ALL_VOLUMES_CHECK_REQUIRED", "导出范围必须和已完成的检查一致；两册导出需要检查全部分册。")
            chapters = self._ordered_chapters(state, project_id, workflow)
            chapters = [c for c in chapters if scope == "all" or c.volume == scope]
            if {c.volume for c in chapters} != required_volumes:
                raise DomainError(422, "TWO_VOLUMES_REQUIRED",
                                  "导出缺少技术分册正文。" if technical_only else "导出必须包含技术和商务两册。")
            identity = new_id("project-export")
            from icg.domain.export_batch import ExportRenderError, failed_record, next_batch_no, render_batch, volume_bindings
            now = self.demo._now()
            batch_no = next_batch_no(workflow, payload["kind"], datetime.fromtimestamp(now, SHANGHAI))
            documents, volumes = {}, []
            deviation_entry = None
            # 导出命名（APP-M2-T086）：内部稿“{编写人}_{版本}_{日期}_{项目名称}”，递交版不带编写人
            from icg.domain.export_naming import filenames as export_filenames
            names, naming_rule = export_filenames(
                state, project, workflow, payload["kind"],
                {v: n for v, n in (("technical", "技术分册"), ("business", "商务分册")) if v in required_volumes},
                datetime.fromtimestamp(now, SHANGHAI).strftime("%Y%m%d"))
            # 公司 Word 模板（APP-M2-T086/T196）与附件扫描件（APP-M2-T198）
            from icg.domain.word_template import export_style
            from icg.domain.attachments import export_plan
            from icg.domain.content_rules import blind_volume
            style, template = export_style(state, project.company_id, payload.get("template") or "auto")
            # 招标格式要求覆盖模板（§5.9.1 规则 5）：招标要求 > 公司模板 > 平台默认
            from icg.domain.tender_format import apply as apply_format, overrides as tender_overrides
            format_changes, format_applied = tender_overrides(workflow)
            style = apply_format(style, format_changes)
            blind = blind_volume(workflow)
            watermark = (payload.get("attachment_watermark") or "").strip() or f"仅用于{self._mask(project.name)}投标"
            for volume, name in (("technical", "技术分册"), ("business", "商务分册")):
                if volume not in required_volumes:
                    continue
                selected = [c for c in chapters if c.volume == volume]
                filename = names[volume]
                doc_title = self._mask(project.name) + " — " + name
                doc_content, line_ends = "", {}
                from icg.domain.export_sanitizer import sanitize_markdown
                for c in selected:
                    chapter_body = sanitize_markdown(
                        self._mask(resolve_fact_variables(state, project_id, c.content)),
                        preserve_unnumbered_headings=(volume == "business"),
                    )
                    block = chapter_export_block(self._mask(c.title), chapter_body)
                    if volume == "technical" and workflow.get("technical_outline"):
                        from icg.domain.evidence_gate import enterprise_materials_view
                        materials = enterprise_materials_view(state, project_id, workflow)
                        formal = payload.get("kind") == "submission"
                        # The outline chapter is exactly the SSOT used by internal
                        # export. Formal output uses deterministic assembly, no model.
                        if formal and c.id == workflow["technical_outline"].get("chapter_id"):
                            # Probe on a disposable workflow: renderer audits must
                            # never mutate or overwrite live project state.
                            def assemble(source, probe=False):
                                return technical_export_parts(deepcopy(workflow) if probe else workflow, self._mask(c.title),
                                    self._mask(resolve_fact_variables(state, project_id, source)), formal=True)
                            parts = assemble(c.content)
                            artifacts = {key: parts[key] for key in ("raw_markdown", "raw_attachment", "markdown", "attachment")}
                            proofs = _released_artifact_occurrences(c.content, workflow, materials, c.id,
                                check["fingerprint"], artifacts, lambda source: assemble(source, probe=True))
                            require_safe_artifact(parts["raw_markdown"], workflow, materials, c.id, formal=True, released_occurrences=proofs.get("raw_markdown"))
                            require_safe_artifact(parts["raw_attachment"], workflow, materials, c.id, formal=True, released_occurrences=proofs.get("raw_attachment"))
                            block = parts["markdown"]
                            if parts["attachment"]:
                                require_safe_artifact(parts["attachment"], workflow, materials, c.id, formal=True, released_occurrences=proofs.get("attachment"))
                                deviation_entry = {"volume": "deviation", "filename": "技术偏离表.docx"}
                                documents["deviation"] = {
                                    "title": "技术偏离表", "project_name": self._mask(project.name),
                                    "content": parts["attachment"], "style": style, "attachments": [],
                                    "cover": {"kind": payload["kind"], "volume_name": "技术偏离表",
                                              "tender_number": project.tender_number, "bidder": "",
                                              "dark_bid": blind == volume,
                                              "date": datetime.fromtimestamp(now, SHANGHAI).strftime("%Y年%m月%d日").replace("年0", "年").replace("月0", "月")},
                                }
                            require_safe_artifact(block, workflow, materials, c.id, formal=True, released_occurrences=proofs.get("markdown"))
                        else:
                            proofs = _released_artifact_occurrences(c.content, workflow, materials, c.id,
                                check["fingerprint"], {"body": chapter_body},
                                lambda source: {"body": sanitize_markdown(self._mask(resolve_fact_variables(state, project_id, source)))}) if formal else {}
                            require_safe_artifact(chapter_body, workflow, materials, c.id, formal=formal, released_occurrences=proofs.get("body"))
                    doc_content += ("\n\n" if doc_content else "") + block
                    line_ends[c.id] = len(doc_content.splitlines()) - 1  # 本章最后一行，附件插在它后面
                plan, skipped = ([], []) if payload.get("insert_attachments") is False else export_plan(
                    state, project, workflow, volume, selected, line_ends,
                    default_volume="technical" if technical_only else "business", blind=blind == volume,
                    watermark=watermark)
                vol_sha = hashlib.sha256(doc_content.encode("utf-8")).hexdigest()
                from icg.domain.company_settings import company_display_name
                documents[volume] = {
                    "title": doc_title,
                    "project_name": self._mask(project.name),
                    "content": doc_content,
                    "sha256": vol_sha,
                    "format_metadata": WORD_DEFAULT_FORMAT_METADATA,
                    # 封面与页眉（APP-M2-T197）：分册名、招标编号、投标人、导出日期；内部稿页眉写“内部评审稿”
                    "cover": {"kind": payload["kind"], "volume_name": name, "tender_number": project.tender_number,
                              "bidder": company_display_name(state, project.company_id), "dark_bid": blind == volume,
                              "date": datetime.fromtimestamp(now, SHANGHAI).strftime("%Y年%m月%d日").replace("年0", "年").replace("月0", "月")},
                    "style": style,
                    "attachments": plan,
                }
                volumes.append({
                    "volume": volume,
                    "filename": filename,
                    "download_url": f"/api/v1/projects/{project_id}/exports/{identity}/{volume}",
                    "sha256": vol_sha,
                    "format_metadata": WORD_DEFAULT_FORMAT_METADATA,
                    "batch_no": batch_no,
                    "template": template,
                    "format_overrides": format_applied,
                    "attachments": [{k: a[k] for k in ("attachment_id", "name", "filename", "page_from", "page_to")}
                                    | {"watermarked": a["watermark"] is not None} for a in plan],
                    "skipped_attachments": skipped,
                })
            from icg.domain.section_refs import resolve_section_refs
            _resolved_refs, anchor_audit = resolve_section_refs(
                "\n".join(str(document.get("content") or "") for document in documents.values()),
                workflow.get("technical_outline") or {},
            )
            if anchor_audit:
                workflow["section_ref_audit"] = anchor_audit
            else:
                workflow.pop("section_ref_audit", None)
            try:
                # 原子批次（APP-M2-T202）：全部分册都生成成功才保存；一册失败整批记“失败”，不留可下载文件
                render_batch(
                    documents,
                    volumes + ([deviation_entry] if deviation_entry else []),
                    validators=docx_validators(workflow, [entry["volume"] for entry in volumes] + (["deviation"] if deviation_entry else [])),
                    render_options={
                        entry["volume"]: docx_render_options(workflow, entry["volume"], style=style)
                        for entry in volumes + ([deviation_entry] if deviation_entry else [])
                    },
                    **self._render_override(),
                )
            except ExportRenderError as error:
                if error.volume == "deviation":
                    error = ExportRenderError("technical", "独立偏离表：" + error.message)
                failed = failed_record(identity, batch_no, payload["kind"], check, iso_time(now), error, scope)
                failed["created_by"] = principal.user.id
                workflow["exports"][identity] = failed
                job = self._job(state, project_id, "export", failed["error_message"],
                                {"code": "EXPORT_FAILED", "message": failed["error_message"]})
                from icg.domain.notifications import notify
                notify(state, [principal.user.id], "job_failed", f"导出批次 {batch_no} 生成失败", failed["error_message"],
                       now=iso_time(now), project_id=project_id, target_id=identity)
                return {"export": self._public_export(state, project_id, failed), "job": job}
            if deviation_entry:
                documents["deviation"].update(deviation_entry)
            combined_content = "\n---\n".join(documents[v]["content"] for v in documents)
            record_sha = hashlib.sha256(combined_content.encode("utf-8")).hexdigest()
            compliance_notice = (
                "存在未解决的废标或星号条款阻断项，仅供内部评审，不可作为正式递交文件。"
                if has_blockers else (
                    "仅供内部评审，不可作为正式递交文件。"
                    if is_internal_review else None
                )
            )
            from icg.domain.technical_constraint_check import completion_message
            compliance_notice = completion_message(compliance_notice, workflow.get("constraint_check"))
            record = {
                "id": identity,
                "kind": payload["kind"],
                "check_id": check["id"],
                "fingerprint": check["fingerprint"],
                "created_at": iso_time(self.demo._now()),
                "excludes_drafts": True,
                "volumes": volumes,
                "documents": documents,
                "has_blockers": has_blockers,
                "compliance_notice": compliance_notice,
                "sha256": record_sha,
                "format_metadata": WORD_DEFAULT_FORMAT_METADATA,
                "template": template,
                "naming_rule": naming_rule,
                "insert_attachments": payload.get("insert_attachments") is not False,
                "is_submission": payload.get("kind") == "submission",
                "batch_no": batch_no,
                "export_status": "completed",
                "volume": scope,
                "created_by": principal.user.id,
                "bound_volumes": volume_bindings(workflow, sorted(required_volumes)),
            }
            if deviation_entry:
                record["deviation_download_url"] = f"/api/v1/projects/{project_id}/exports/{identity}/deviation"
            record["volume_mode"] = "technical_only" if technical_only else "both"
            if record["is_submission"] and not technical_only:
                # PRD §5.9.2：导出递交版时必定同时生成合标核对清单，随批次保存；只写技术标的项目不合标
                from icg.domain.merge_checklist import build_merge_checklist
                record["merge_checklist"] = build_merge_checklist(state, project, workflow, record, check,
                                                                  now_iso=record["created_at"])
                record["merge_checklist_url"] = f"/api/v1/projects/{project_id}/exports/{identity}/merge-checklist.xlsx"
            workflow["exports"][identity] = record
            if payload.get("kind") == "submission":
                job_desc = ("技术标 Word 正式递交版已生成（本项目只写技术标，不合标）" if technical_only
                            else "两个独立 Word 正式递交版已生成" if scope == "all" else "本册 Word 正式递交版已生成") + "；已完成责任人定稿与门禁核验。"
            else:
                job_desc = ("两个独立 Word 内部稿已生成" if scope == "all" else "本册 Word 内部稿已生成") + "；只含已提交正文。"
            self._job(state, project_id, "export", completion_message(job_desc, workflow.get("constraint_check")))
            return {"export": self._public_export(state, project_id, record)}

        result = self._write(principal, project_id, "project.export", payload, expected, key, operation)
        if result.get("export", {}).get("status") == "failed":
            exported = result["export"]
            raise DomainError(500, "EXPORT_FAILED", exported["error_message"],
                              {"export_id": exported["id"], "batch_no": exported["batch_no"], "revision": result.get("revision")})
        return result

    def _export_technical_draft(self, state, project, workflow, principal: Principal, project_id: str, payload: dict) -> dict:
        from icg.domain.company_settings import company_display_name
        from icg.domain.export_batch import _render, next_batch_no, render_batch, volume_bindings
        from icg.domain.technical_constraint_check import completion_message
        from icg.infra.blob_store import put_blob

        outline = workflow["technical_outline"]
        chapter = state.chapters.get(outline.get("chapter_id") or "")
        if chapter is None or not (chapter.content or "").strip():
            raise DomainError(409, "REQUIREMENT_NOT_READY", "还没有可导出的技术分册正文。")
        # ISSUE-083 PR-2 §5.2：技术分册内部稿同样执行 T3/SLA 负偏离硬阻断。
        from icg.domain.evidence_gate import enterprise_materials_view
        materials = enterprise_materials_view(state, project_id, workflow)
        require_safe_artifact(chapter.content, workflow, materials, chapter.id)
        provider = None
        if hasattr(self.demo, "resolve_model_provider"):
            try:
                provider = self.demo.resolve_model_provider(state, project_id, "chapter_generation")
            except Exception:
                # 偏离表 LLM 兜底是增强项；模型路由不可用时仍保持确定性导出主干。
                provider = None
        parts = technical_export_parts(workflow, chapter.title or outline.get("title") or "服务方案", chapter.content, model=provider)
        # The assembled artifact may introduce generated deviation responses (or
        # scorecard content) not present in the submitted chapter; scan both.
        artifact_issues = require_safe_artifact(parts["raw_markdown"], workflow, materials, chapter.id)
        artifact_issues += require_safe_artifact(parts["raw_attachment"], workflow, materials, chapter.id)
        artifact_issues += require_safe_artifact(parts["markdown"], workflow, materials, chapter.id)
        artifact_issues += require_safe_artifact(parts["attachment"], workflow, materials, chapter.id)
        now = self.demo._now()
        batch_no = next_batch_no(workflow, payload.get("kind") or "internal", datetime.fromtimestamp(now, SHANGHAI))
        identity = new_id("export")
        filename = "技术分册内部稿.docx"
        cover = {
            "kind": payload.get("kind") or "internal",
            "volume_name": "技术分册",
            "tender_number": project.tender_number,
            "bidder": company_display_name(state, project.company_id),
            "dark_bid": False,
            "date": datetime.fromtimestamp(now, SHANGHAI).strftime("%Y年%m月%d日").replace("年0", "年").replace("月0", "月"),
        }
        document = {
            "title": chapter.title or "服务方案",
            "project_name": self._mask(project.name),
            "content": parts["markdown"],
            "cover": cover,
            "attachments": [],
        }
        entry = {
            "volume": "technical",
            "filename": filename,
            "download_url": f"/api/v1/projects/{project_id}/exports/{identity}/technical",
            "batch_no": batch_no,
        }
        render_batch(
            {"technical": document},
            [entry],
            validators=docx_validators(workflow, ["technical"]),
            render_options={"technical": docx_render_options(workflow, "technical")},
        )
        documents = {"technical": document}
        deviation_url = None
        if parts["attachment"]:
            attached = {**document, "title": "技术偏离表", "content": parts["attachment"]}
            ref_options = {"section_refs": section_ref_numbers(outline)}
            data = _render("deviation", attached, "技术偏离表.docx", options=ref_options)
            from icg.domain.export_qa import docx_validator
            documents["deviation"] = {
                **attached,
                "filename": "技术偏离表.docx",
                "blob": put_blob(data, validator=docx_validator(outline=None, workflow=workflow, volume="deviation")),
            }
            deviation_url = f"/api/v1/projects/{project_id}/exports/{identity}/deviation"
        content_sha = hashlib.sha256(parts["markdown"].encode("utf-8")).hexdigest()
        fingerprint = self._fingerprint(state, project_id)
        current_checks = [
            check for check in (workflow.get("checks") or {}).values()
            if check.get("fingerprint") == fingerprint and check.get("volume") in ("technical", "all")
        ]
        selected_check = (workflow.get("checks") or {}).get(payload.get("check_id"))
        current_check = selected_check if selected_check in current_checks else max(current_checks, key=lambda c: c.get("created_at") or "", default=None)
        has_blockers = current_check is None or any(
            issue.get("severity") in ("blocker", "blocking", "critical") for issue in current_check.get("issues", []))
        if current_check is None:
            check_notice = "当前检查已过期，请重新检查；" if any(
                check.get("volume") in ("technical", "all") for check in (workflow.get("checks") or {}).values()
            ) else "当前正文尚未完成合规检查；"
        elif not current_check.get("passed"):
            check_notice = "当前检查未通过，存在待处理问题；"
        else:
            check_notice = "当前已实现的检查通过，不代表全部规则通过；"
        from icg.domain.check_orchestrator import scoring_catalog_incomplete
        if scoring_catalog_incomplete(workflow):
            has_blockers = True
            check_notice += "评分原文覆盖不完整，须核验；"
        if artifact_issues:
            has_blockers = True
            check_notice += "导出装配后的表单或正文仍有证据缺口，须核验；"
        record = {
            "id": identity,
            "kind": payload.get("kind") or "internal",
            "check_id": (current_check or {}).get("id") or "technical-internal",
            "fingerprint": fingerprint,
            "created_at": iso_time(now),
            "excludes_drafts": True,
            "volumes": [entry],
            "documents": documents,
            "has_blockers": has_blockers,
            "compliance_notice": completion_message(
                check_notice + (parts["note"] or "") + "仅供内部评审，不可作为正式递交文件。",
                workflow.get("constraint_check"),
            ),
            "sha256": content_sha,
            "format_metadata": WORD_DEFAULT_FORMAT_METADATA,
            "is_submission": False,
            "batch_no": batch_no,
            "export_status": "completed",
            "volume": "technical",
            "created_by": principal.user.id,
            "bound_volumes": volume_bindings(workflow, ["technical"]),
            "volume_mode": "technical_only",
        }
        if deviation_url:
            record["deviation_download_url"] = deviation_url
        workflow["exports"][identity] = record
        self._job(
            state, project_id, "export",
            completion_message("技术分册内部稿已生成。待补、偏离和需要核对不阻止这份内部稿。", workflow.get("constraint_check")),
        )
        return {"export": self._public_export(state, project_id, record)}

    def _render_override(self) -> dict:
        """测试可替换分册生成函数以模拟某册失败；生产使用默认 Word 生成。"""
        render = getattr(self, "export_renderer", None)
        return {"render": render} if render is not None else {}

    def download(self, principal: Principal, project_id: str, export_id: str, volume: str):
        def operation(state):
            self.demo._project(state, principal, project_id)
            record = self._workflow(state, project_id)["exports"].get(export_id)
            if record is None or volume not in ("technical", "business", "deviation"):
                raise DomainError(404, "NOT_FOUND", "未找到有权访问的分册文件。")
            if record["kind"] == "submission" and not lead(state, project_id, principal.user.id):
                raise DomainError(403, "SUBMISSION_FORBIDDEN", "递交版下载仅限项目经理。")
            if record.get("export_status") == "failed":
                raise DomainError(404, "NOT_FOUND", "该批次生成失败，没有可下载的分册文件。")
            stale = record["fingerprint"] != self._fingerprint(state, project_id)
            if volume == "deviation":
                extra = (record.get("documents") or {}).get("deviation")
                if not extra:
                    raise DomainError(404, "NOT_FOUND", "本次导出没有单独的偏离表文件。")
                self._audit(state, principal, project_id, "project-export.download",
                            {"export_id": export_id, "volume": volume, "batch_no": record.get("batch_no"), "stale": stale})
                document = {**extra, "filename": extra.get("filename") or "技术偏离表.docx", "stale": stale,
                            "batch_no": record.get("batch_no")}
                if extra.get("blob"):
                    from icg.infra.blob_store import get_blob
                    document["content_bytes"] = get_blob(extra["blob"])
                return document
            entry = next((v for v in record["volumes"] if v["volume"] == volume), None)
            if entry is None:
                raise DomainError(404, "NOT_FOUND", "本次导出不包含该分册。")
            if stale and not entry.get("blob"):
                # 早期批次没有存 Word 快照，无法保证与当时内容一致
                raise DomainError(409, "EXPORT_STALE", "项目输入已更新，旧导出文件已过期。")
            self._audit(state, principal, project_id, "project-export.download",
                        {"export_id": export_id, "volume": volume, "batch_no": record.get("batch_no"), "stale": stale})
            document = {**record["documents"][volume], "filename": entry["filename"], "stale": stale,
                        "batch_no": record.get("batch_no")}
            if entry.get("blob"):
                from icg.infra.blob_store import get_blob
                document["content_bytes"] = get_blob(entry["blob"])  # 生成时的快照原文件，过期后仍原样提供
            return document

        return self.repository.transaction(operation)


    def _export_reader(self, state, principal: Principal, project_id: str):
        """合标核对清单与响应追溯表的读取方（PRD §5.10 权限表）：本公司的公司管理员不必是项目成员。

        返回 (项目, 是否公司管理员)。其他人仍须是项目成员（_project 的原有规则）。
        """
        from icg.domain.project_access import normalize_role
        project = state.projects.get(project_id)
        account = state.accounts.get(principal.user.id)
        if (project is not None and not project.is_deleted and account is not None
                and normalize_role(account.role) == "company_admin" and account.company_id == project.company_id
                and state.sessions.get(principal.session_token) == account.id):
            return project, True
        return self.demo._project(state, principal, project_id), False

    def merge_checklist(self, principal: Principal, project_id: str, export_id: str) -> dict:
        """读取递交批次的合标核对清单。公司管理员、项目负责人与分册负责人（合标负责人默认商务分册负责人）可看可下载。"""
        from icg.domain.merge_checklist import checklist_stale
        from icg.domain.project_access import project_volumes, volume_owner

        def operation(state):
            project, company_admin = self._export_reader(state, principal, project_id)
            workflow = self._workflow(state, project_id)
            record = workflow["exports"].get(export_id)
            if record is None or not record.get("merge_checklist"):
                raise DomainError(404, "NOT_FOUND", "该导出批次没有合标核对清单（只有递交版批次生成）。")
            identity = principal.user.id
            allowed = (company_admin or lead(state, project_id, identity)
                       or any(volume_owner(state, project_id, volume, identity) for volume in project_volumes(state, project_id)))
            if not allowed:
                raise DomainError(403, "SUBMISSION_FORBIDDEN", "合标核对清单仅限项目负责人、分册负责人和公司管理员下载。")
            checklist = record["merge_checklist"]
            stale = checklist_stale(workflow, checklist, self._fingerprint(state, project_id), record["fingerprint"])
            self._audit(state, principal, project_id, "project-export.merge-checklist", {"export_id": export_id, "stale": stale})
            return {"checklist": checklist, "stale": stale}

        return self.repository.transaction(operation)


    def response_trace(self, principal: Principal, project_id: str, volume: str = "all") -> dict:
        """内部响应追溯表（PRD §5.9.1 规则 12）：任何时候可导出；项目负责人全部，分册负责人本册。"""
        from icg.domain.project_access import volume_owner
        from icg.domain.response_trace import VOLUME_NAMES, build_trace_rows, trace_sheets
        from icg.infra.xlsx import build_xlsx

        def operation(state):
            project, company_admin = self._export_reader(state, principal, project_id)
            workflow = self._workflow(state, project_id)
            from icg.domain.project_access import project_volumes, rule_scope
            rule_scope(state, project_id, volume)
            wanted = set(project_volumes(state, project_id)) if volume == "all" else {volume}
            identity = principal.user.id
            if not (company_admin or lead(state, project_id, identity)):
                wanted = {v for v in wanted if volume_owner(state, project_id, v, identity)}
                if not wanted:
                    raise DomainError(403, "FORBIDDEN", "响应追溯表仅限项目负责人或本册负责人导出。")
            now = iso_time(self.demo._now())
            rows = build_trace_rows(state, project, workflow, wanted)
            scope = "、".join(VOLUME_NAMES[v] for v in VOLUMES if v in wanted)
            self._audit(state, principal, project_id, "project-export.response-trace", {"volumes": sorted(wanted), "rows": len(rows)})
            return {"content": build_xlsx(trace_sheets(project, rows, scope=scope, generated_at=now)),
                    "filename": f"response-trace-{project_id}-{'-'.join(sorted(wanted))}.xlsx"}

        return self.repository.transaction(operation)


class ExportService(ExportServiceMixin):
    def __init__(self, workflow=None):
        self._workflow = workflow

    def __getattr__(self, name: str) -> Any:
        if self._workflow is not None and hasattr(self._workflow, name):
            return getattr(self._workflow, name)
        raise AttributeError(f"'{type(self).__name__}' object has no attribute '{name}'")
