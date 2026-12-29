"""One read-only, source-scoped response finding for Word and internal trace.

The committed chapter and mapped requirement/task are the inputs. A similarity
candidate, matrix decision or retrieved chunk is not itself proof of response.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256

from .domain import DomainError
from .technical_response_distill import effective_response_type, qualification_evidence_pending, PENDING


@dataclass(frozen=True)
class ResponseFinding:
    requirement_id: str
    task_id: str
    clause: str
    response: str
    source: str
    status: str | None
    body: str
    paragraph: int | None
    excerpt: str
    content_sha: str
    reason: str


def _scope(content: str, outline: dict, heading: dict, *, legacy: bool) -> tuple[str, int | None]:
    """Return the exact current section and its zero-based chapter line offset.

    Full ordered outline has precedence. For historic partial chapter input,
    a target can only be resolved if its heading occurs exactly once.
    """
    from .technical_volume import normalize_heading_line, ordered_outline_spans, outline_heading_markers
    if heading.get("_unmounted"):
        return "", None
    if not heading:
        return (content, 0) if legacy else ("", None)
    target = normalize_heading_line(f"{heading.get('number') or ''} {heading.get('title') or ''}")
    if not target:
        return "", None
    try:
        spans = ordered_outline_spans(content, outline)
    except DomainError as error:
        if ((error.details or {}).get("reason") == "outline_boundary_ambiguous"
                or outline.get("chapter_id")):
            # A real persisted whole-chapter outline is not a partial
            # preview; missing any ordered heading makes its mapping unsafe.
            return "", None
        # Some legacy exports pass only one chapter/partial outline. Never
        # guess among duplicate references or a missing heading in structured text.
        lines = content.splitlines(keepends=True)
        starts = [i for i, line in enumerate(lines) if normalize_heading_line(line) == target]
        markers = outline_heading_markers(outline)
        if len(starts) != 1:
            return "", None
        start = starts[0] + 1
        end = next((i for i in range(start, len(lines))
                    if normalize_heading_line(lines[i]) in markers), len(lines))
        return "".join(lines[start:end]), start
    if target not in spans:
        return "", None
    _, start, end = spans[target]
    return content[start:end], len(content[:start].splitlines())



def obligation_identity(workflow: dict, row: dict) -> str:
    """Use verified physical coordinates, not a same-name/page guess.

    Atom text remains part of the key: several independent responsibilities can
    share one physical source cell. Legacy rows without source metadata retain a
    row ID rather than falsely claiming that two physical occurrences are one.
    """
    import re
    rid = str(row.get("id") or "")
    atom = re.sub(r"[\s，。；;：:、（）()]+", "", str(row.get("text") or row.get("extracted_summary") or ""))
    source = row.get("source") or {}
    anchor = source.get("requirement_anchor") or {}
    if isinstance(anchor, dict) and anchor.get("id"):
        return f"anchor:{anchor['id']}:{sha256(atom.encode()).hexdigest()[:16]}"
    digest = workflow.get("tender_digest") or {}
    for entry in (digest.get("source_map") or {}).get("obligations") or []:
        if str(entry.get("requirement_id") or "") != rid or entry.get("status") != "verified":
            continue
        refs = entry.get("source_refs") or []
        if refs:
            ref = refs[0]
            if all(ref.get(key) is not None for key in ("file_id", "page", "start", "end", "source_hash")):
                physical = "|".join(str(ref.get(key)) for key in ("file_id", "file_version", "page", "start", "end", "source_hash"))
                return "source:" + sha256((physical + "|" + atom).encode()).hexdigest()[:32]
    return "row:" + rid

def response_finding(workflow: dict, content: str, heading: dict, row: dict,
                     task: dict | None = None, *, legacy: bool = False) -> ResponseFinding:
    from .technical_volume import (
        complete_clause_text, _match_response_unit, _response_units, _shape_response_sentence,
    )
    outline = workflow.get("technical_outline") or {}
    clause = complete_clause_text(row)
    body, line_offset = _scope(content or "", outline, heading, legacy=legacy)
    if task is None:
        tasks = workflow.get("response_tasks") or {}
        task = tasks.get(str(heading.get("task_id") or ""), heading) if isinstance(tasks, dict) else heading
    response = "待人工核验（本节正文未找到对应响应）"
    source, paragraph, excerpt = "fallback", None, ""
    reason = "本节响应依据待人工核验"
    if row.get("response_type") == "not_applicable":
        response = str(row.get("deviation_reason") or "").strip() or "不适用（待人工确认说明）"
        source, reason = "manual", "响应状态依据人工/矩阵确认"
        from .technical_volume import evaluate_generated_claims
        if evaluate_generated_claims(response, [], workflow):
            response, source, reason = "待人工核验（不适用说明依据待补）", "unavailable", "不适用说明存在待核验事实"
    elif qualification_evidence_pending(workflow, row):
        response, source, reason = "待人工核验（资质或业绩依据待补）", "unavailable", "资质或业绩依据待补"
    elif heading.get("_unmounted") or (not heading and not legacy):
        response, source, reason = "待人工核验（条款尚未分配响应章节）", "unavailable", "条款尚未分配响应章节"
    elif line_offset is None or not body.strip() or body.strip() == "待补":
        response, source, reason = "待生成后回填", "unavailable", "未找到唯一当前章节或正文尚未生成"
    else:
        units = _response_units(body)
        # Specific obligation objects are non-interchangeable: an acceptance
        # date is not an acceptance report, and an asset inventory is not
        # qualification evidence. Keep this narrow; generalized paraphrase
        # scoring remains the existing matcher rather than a new blanket veto.
        from .technical_constraint_coverage import constraint_features, evidence_covers, feature_tokens
        import re
        object_groups = (
            r"验收(?:总结|报告|记录)|验收的?(?:总结|报告|记录)",
            r"供应商选择|供方选择|供应商选定|供方选定",
            r"资质|资格证明|认证证明|证书",
            r"业绩|项目案例|案例证明",
            r"驻场|现场驻守|现场值守",
            r"分包|转包",
        )
        required = str(row.get("text") or clause)
        required_objects = [pattern for pattern in object_groups if re.search(pattern, required)]
        required_tokens = {item["key"] for item in feature_tokens(required)
                           if item["kind"] in {"standard", "model"}}
        def relevant(unit: dict) -> bool:
            return (all(re.search(pattern, unit["response"]) for pattern in required_objects)
                    and required_tokens <= {item["key"] for item in feature_tokens(unit["response"])})
        direct = [unit for unit in units if relevant(unit)]
        picked = _match_response_unit(clause, direct)
        shaped = _shape_response_sentence(picked, clause) if picked else ""
        if not shaped:
            # Prefer a verifiable adjacent pair of actual statements over a
            # paraphrase that cannot be mapped back to this exact chapter.
            features = constraint_features(required)
            windows = []
            for left, right in zip(units, units[1:]):
                start, finish = left.get("line_index"), right.get("line_index")
                if start is None or finish is None or not 0 <= finish - start <= 1:
                    continue
                combined = left["response"].rstrip("。；;") + "；" + right["response"]
                item = {"text": combined, "response": combined, "line_index": start,
                        "excerpt": "\n".join(dict.fromkeys([left["excerpt"], right["excerpt"]]))}
                if relevant(item) and features.get("reliable") and evidence_covers(features, combined):
                    windows.append(item)
            direct = windows
            picked = _match_response_unit(clause, windows)
            shaped = _shape_response_sentence(picked, clause) if picked else ""
        if shaped:
            matches = [unit for unit in direct if unit["response"] == picked]
            # A duplicate identical sentence at different positions is not
            # a unique occurrence. Expose the ambiguity instead of asserting
            # an untraceable response as matched.
            locations = {unit.get("line_index") for unit in matches}
            if len(locations) == 1 and None not in locations:
                response, source, reason = shaped, "matched", ""
                paragraph = line_offset + next(iter(locations)) + 1
                excerpt = matches[0].get("excerpt") or ""
            else:
                response, source, reason = "待人工核验（本节存在多个相同响应位置）", "unavailable", "正文响应位置存在歧义"
    status = effective_response_type(row, task or {}, body, workflow)
    if source != "matched" and (status in {"comply", "exceed"} or (status == "not_applicable" and source != "manual")):
        status = PENDING
    if status == PENDING and not reason:
        reason = "正文量化承诺或冻结依据待核验"
    return ResponseFinding(
        str(row.get("id") or ""), str(heading.get("task_id") or ""), clause,
        response, source, status, body, paragraph, excerpt,
        sha256((content or "").encode("utf-8")).hexdigest(), reason,
    )
