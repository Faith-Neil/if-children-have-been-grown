# 为什么有这个文件：导出内部用“响应追溯表”Excel（PRD v1.8 §5.9.1 规则 12，APP-M2-T201）。
# 它解决什么问题：内部审核时要一眼看出每条招标条款在哪个文件第几页、怎么响应、落在哪个分册哪一章哪一段、
# 引了哪些证据（版本）与知识片段、谁负责、谁确认。只供内部审核，不进入投标文件，任何时候都可导出。
# 分册负责人只导出本册；项目负责人导出全部。

from __future__ import annotations

import re
from typing import Any

from .scope_rules import BREAK, normalize
from .export_sanitizer import normalize_markdown_noise

VOLUME_NAMES = {"technical": "技术分册", "business": "商务分册"}
CATEGORY_NAMES = {"mandatory": "实质性条款", "qualification": "资格要求", "technical": "技术服务", "business": "商务要求",
                  "commercial": "商务要求", "sla": "SLA 要求", "star": "星号条款", "disqualification": "废标条款",
                  "scoring": "评分要点", "score": "评分要点", "other": "其他要求"}
STATUS_NAMES = {"confirmed": "已确认", "pending": "待确认", "rejected": "已忽略"}
_CITATION = re.compile(r"\[(证|片)\s*[:：]([^\]\n]+)\]")


def _grams(text: str) -> set[str]:
    value = normalize(text).replace(BREAK, "")
    return {value[i:i + 2] for i in range(len(value) - 1)}


def best_paragraph(content: str, query: str) -> tuple[int | None, str]:
    """按字面重合找条款在本章最可能对应的段落（1 起）；重合太低返回 None（交 R30 判定）。"""
    want = _grams(query)
    best, best_score, best_text = None, 0.0, ""
    for index, paragraph in enumerate((content or "").split("\n")):
        text = paragraph.strip()
        if not text or text.startswith("#"):
            continue
        own = _grams(text)
        if not own or not want:
            continue
        score = len(own & want) / min(len(own), len(want))
        if score > best_score:
            best, best_score, best_text = index + 1, score, text
    return (best, best_text) if best_score >= 0.2 else (None, "")


def requirement_heading_map(workflow: dict) -> dict[str, dict]:
    """招标条款 → 技术目录叶子节。响应追溯表必须落到 1～12 节，而不是全填唯一章对象。"""
    outline = workflow.get("technical_outline") or {}
    mapping: dict[str, dict] = {}
    for heading in outline.get("headings") or []:
        if not (heading.get("task_id") or heading.get("requirement_id")):
            continue
        rids = list(heading.get("requirement_ids") or [])
        if not rids and heading.get("requirement_id"):
            rids = [heading.get("requirement_id")]
        rids.extend(heading.get("constraint_ids") or [])
        for rid in rids:
            if rid and rid not in mapping:
                mapping[str(rid)] = heading
    return mapping


def audit_for_requirement(workflow: dict, requirement_id: str, heading: dict | None) -> dict:
    """Use newest exact task audit. Legacy row-only hits are retrieval candidates,
    never proof that a current section consumed a source."""
    rid = str(requirement_id or "")
    task_id = str((heading or {}).get("task_id") or "")
    for entry in reversed(workflow.get("technical_rag_audit") or []):
        if task_id:
            if str(entry.get("task_id") or "") == task_id:
                return entry
        elif rid and rid in [str(x) for x in (entry.get("requirement_ids") or [])]:
            return entry
    return {}


def consumed_snippet_source(audit: dict, ref: str, heading: dict | None) -> str:
    """Resolve only the current task's actually retained, non-historical slices.
    Consumption proves source availability, not that a proposition was established."""
    task_id = str((heading or {}).get("task_id") or "")
    if not task_id or str(audit.get("task_id") or "") != task_id:
        return ""
    consumed = audit.get("consumed_handles")
    if not isinstance(consumed, dict):
        return ""
    matches = set()
    needle = str(ref or "").strip()
    if not needle:
        return ""
    for label, item in consumed.items():
        if not isinstance(item, dict):
            continue
        source_id = str(item.get("source_id") or "").strip()
        if not source_id or item.get("kind") not in {"materials", "fault_cases"}:
            continue
        retained = item.get("retained_chars")
        if not isinstance(retained, int) or isinstance(retained, bool) or retained <= 0:
            continue
        if item.get("status") not in {"full", "partial"}:
            continue
        if needle in {source_id, str(label).strip()}:
            matches.add(source_id)
    return next(iter(matches)) if len(matches) == 1 else ""


def build_trace_rows(state: Any, project: Any, workflow: dict, volumes: set[str]) -> list[list[object]]:
    files = workflow.get("files") or {}
    chapters = {c.id: c for c in state.chapters.values() if c.project_id == project.id}
    order = {cid: i + 1 for i, cid in enumerate(workflow.get("chapter_order") or [])}
    heading_by_requirement = requirement_heading_map(workflow)
    owners = (state.project_teams.get(project.id) or {}).get("owners", {})
    names = {aid: a.name for aid, a in state.accounts.items()}
    rows: list[list[object]] = []
    requirements = sorted((workflow.get("requirements") or {}).values(),
                          key=lambda r: (r.get("volume", ""), (r.get("source") or {}).get("page") or 0))
    from icg.domain.technical_constraint_context import row_is_non_tech
    # ISSUE-069 T04：非技术文本排除只适用于技术册行（防错混进技术册的商务/资格条款进追溯）；
    # 商务册 volume=business 行本身即合法追溯对象，不得按文本性质二次排除（实证：资质证明行消失）。
    def document_volume(row: dict) -> str:
        explicit = str(row.get("document_volume") or "")
        if explicit in VOLUME_NAMES:
            return explicit
        if str(row.get("scoring_volume") or row.get("volume") or "") == "price":
            return "business"
        return str(row.get("volume") or "")

    eligible = (
        r for r in requirements
        if document_volume(r) in volumes and r.get("status") != "rejected"
        and not (document_volume(r) == "technical" and row_is_non_tech(r))
    )
    from icg.domain.library_orchestrator import unusable_mount_error
    from icg.domain.generation_context import evidence_expired
    from icg.domain.domain import DomainError
    from datetime import date
    company_id = str(getattr(project, "company_id", "") or "")
    deadline = getattr(project, "deadline", "") or ""
    def valid_material(item: dict) -> bool:
        if not company_id or str(item.get("company_id") or "") != company_id:
            return False
        try:
            # Reuse the same eligibility policy as enterprise_materials_view, including
            # own company, confirmed state, current expiry and partner agreement.
            return (unusable_mount_error(state, project, item) is None
                    and not evidence_expired(item, deadline, today=date.today()))
        except DomainError:
            return False  # Malformed validity metadata is not verified evidence.

    # 追溯表节正文定位同样以目录真实标题行作边界（Devin Review 终板修复2），
    # 内嵌编号小标题（如 1.1.1 巡检步骤）不再把本节误切为空节。
    from icg.domain.response_finding import response_finding, obligation_identity
    from icg.domain.deviation_renderer import _ledger_commitments, _merge_commitments
    # Internal trace covers all eligible rows (including non-deviation
    # obligations). Explicitly identify which rows appear in the Word table.
    from icg.domain.technical_volume import _deviation_entries, complete_clause_text
    deviation_ids = {str(row.get("id") or "") for _, row, _ in
                     _deviation_entries({"scope": "technical", "mode": "all"}, workflow)}
    for number, req in enumerate(eligible, start=1):
        source = req.get("source") or {}
        file = files.get(source.get("file_id")) or {}
        chapter = chapters.get(req.get("chapter_id"))
        heading = heading_by_requirement.get(str(req.get("id") or "")) or {}
        chapter_content = chapter.content if chapter else ""
        response_status, response_reason = "", ""
        paragraph, text = None, ""
        content_sha = ""
        task_id = str(heading.get("task_id") or "")
        if str(req.get("scoring_volume") or req.get("volume") or "") == "price":
            response_text = "价格项（商务报价表核验，不参与技术正文提炼）"
            response_reason = "价格项，不适用技术正文核验"
        elif document_volume(req) == "business":
            response_text = "待人工核验（商务分册及相应证明材料）"
            response_status, response_reason = "pending_review", "商务证据需核验"
        else:
            legacy_chapter = (
                workflow.get("technical_outline") is None
                and not workflow.get("plan_validation")
                and chapter is not None
                and getattr(chapter, "volume", None) == "technical"
            )
            finding = response_finding(workflow, chapter_content, heading, req, legacy=legacy_chapter)
            response_text = finding.response
            if finding.source == "matched":
                response_text = _merge_commitments(response_text, _ledger_commitments(workflow, req, finding.body))
            response_status, response_reason = finding.status or "", finding.reason
            paragraph, text = finding.paragraph, finding.excerpt
            content_sha = finding.content_sha
        evidence = []
        # Linked materials are metadata, not verified claims. Display only actual
        # current-response citations backed by a same-company library record.
        cited = []
        snippets = []
        missing_snippet = False
        entry = audit_for_requirement(workflow, str(req.get("id") or ""), heading)
        for kind, ref in _CITATION.findall(text):
            if kind == "片" and ref:
                source_id = consumed_snippet_source(entry, ref, heading)
                if source_id:
                    snippets.append(source_id)
                else:
                    missing_snippet = True
            if kind == "证" and ref:
                item = state.library.get(ref) or {}
                if item and valid_material(item):
                    evidence.append(f"{item.get('name', ref)}（v{item.get('revision', '?')}）")
                    cited.append(ref)
        # The internal trace also records linked material metadata for manual
        # review. An eligible attachment is not a verified response/citation;
        # keep the two dispositions explicit in the same evidence column.
        linked = []
        if document_volume(req) == "business" and str(req.get("scoring_volume") or req.get("volume") or "") != "price":
            for ref in dict.fromkeys(req.get("evidence_ids") or []):
                item = state.library.get(ref) or {}
                if item and valid_material(item):
                    linked.append(f"{item.get('name', ref)}（v{item.get('revision', '?')}）")
        owner_id = (chapter.assignee_id if chapter and chapter.assignee_id else owners.get(document_volume(req)))
        owner_name = names.get(owner_id, owner_id or "")
        if "合成" in owner_name:
            owner_name = ""
        # Retrieval candidates demonstrate search, not actual paragraph evidence.
        knowledge = ("正文引用（同节 Prompt 已实际消耗来源，非实质性证明）：" + "、".join(dict.fromkeys(snippets))) if snippets else ""
        if missing_snippet:
            knowledge += ("；" if knowledge else "") + "未核验内部引用（缺同节实际消耗记录）"
        if not knowledge and document_volume(req) == "technical":
            candidates = []
            for hit in (entry.get("top") or [])[:6]:
                kind = str(hit.get("dataset_kind") or "")
                if kind == "history" and entry.get("history_hits"):
                    candidates.append("历史标书参考（已脱敏）")
                elif kind == "materials" and entry.get("material_hits") and hit.get("name"):
                    candidates.append(str(hit["name"]))
            if candidates:
                knowledge = "检索候选（非正文引用）：" + "、".join(dict.fromkeys(candidates))
        row_values = [
            number,
            str(req.get("text", "")),
            file.get("filename") or "招标文件",
            source.get("page") or "",
            CATEGORY_NAMES.get(req.get("category"), req.get("category") or ""),
            response_text,
            VOLUME_NAMES.get(document_volume(req), document_volume(req)),
            (f"{heading.get('number', '')} {heading.get('title', '')}".strip() if heading and document_volume(req) == "technical" else (f"{order.get(chapter.id, '')} {chapter.title}".strip() if chapter else "未对应章节")),
            paragraph or "",
            "；".join([
                *evidence,
                *([f"正文引用 [证] {', '.join(cited)}"] if cited else []),
                *(["已挂接资料（非正文引用，待核验对应关系）：" + "、".join(linked)] if linked else []),
            ]),
            knowledge,
            owner_name,
            req.get("confirmed_by_name") or "",
            STATUS_NAMES.get(req.get("status"), req.get("status") or ""),
            response_reason,
            {"comply": "无偏离", "exceed": "正偏离", "deviate": "负偏离",
             "not_applicable": "不适用", "pending_review": "待人工核验"}.get(response_status, ""),
            str(req.get("id") or ""),
            task_id,
            content_sha,
            getattr(chapter, "revision", "") if chapter else "",
            str(source.get("quote") or ""),
            "、".join(dict.fromkeys(snippets)),
            obligation_identity(workflow, req),
            complete_clause_text(req) if str(req.get("id") or "") in deviation_ids else "",
            "技术偏离表及内部追溯" if str(req.get("id") or "") in deviation_ids else "内部追溯",
        ]
        foreign = list(workflow.get("foreign_entity_names") or [])
        if foreign:
            from icg.domain.writing_knowledge_prompt import mask_foreign_names
            row_values = [mask_foreign_names(str(v), foreign) if isinstance(v, str) else v for v in row_values]
        rows.append(row_values)
    return rows


HEADER = ["序号", "招标条款", "所属文件", "页码", "条款类别", "响应方式与要点", "所在分册", "对应章节", "段落",
          "证据（版本）", "知识片段来源", "负责人", "确认人", "条款状态",
          "偏离说明", "当前响应状态", "条款ID", "任务ID", "正文SHA256", "正文版本", "原文摘录", "实际消费且引用切片", "源义务标识", "偏离表条款原文", "输出范围"]


def trace_sheets(project: Any, rows: list[list[object]], *, scope: str, generated_at: str) -> list[dict]:
    head = [
        [f"响应追溯表（内部用，不进入投标文件）· {project.name}"],
        [f"范围：{scope} · 生成：{generated_at} · 共 {len(rows)} 条"],
        [],
        HEADER,
    ]
    return [{"name": "响应追溯表", "rows": head + rows, "header_rows": 4,
             "widths": [6, 48, 18, 6, 12, 40, 10, 22, 6, 28, 18, 12, 12, 10, 30, 14, 22, 22, 32, 10, 44, 30, 26, 44, 18]}]
