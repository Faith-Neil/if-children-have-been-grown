"""Read-only source-backed obligations and explicit service anchors.

Coordinates are character offsets in the exact extracted page, not invented
PDF geometry. A source anchor is evidence, never a substitute for the matrix:
the projection links current active requirement IDs and reports missing links.
"""
from __future__ import annotations

from bisect import bisect_left
import hashlib
import re
from typing import Any

_EFFECTIVE_ROLES = {"tender", "tech_spec", "contract", "clarification", "addendum"}
_REVIEW_SECTIONS = re.compile(r"^(?:评标|评审|评分)(?:办法|方法|标准|细则|表)|^评分(?:因素|项目)")
_EXPLICIT_SECTIONS = re.compile(
    r"^(?:(?:采购|招标|项目)?(?:技术|功能|服务)(?:需求|要求|内容|清单|项目|范围|规范)(?:书|表|部分)?"
    r"|采购需求|招标需求|项目需求|需求清单|服务一览表|功能一览表)$"
)
_OTHER_SECTIONS = re.compile(
    r"^(?:合同(?:主要)?条款|合同(?:支付|付款|商务)条件|商务(?:要求|条款|需求)|交付(?:与|及)?验收(?:要求|标准)?"
    r"|验收(?:要求|标准|方式)|付款(?:方式|条件)|质保(?:要求|条件)|投标人须知|资格(?:要求|条件)|投标文件格式|响应文件格式)$"
)
_GLOBAL_HEADING = re.compile(r"^第[一二三四五六七八九十百\d]+[章节篇]\s*[、.．]?\s*")
_SECTION_PREFIX = re.compile(r"^(?:#{1,6}\s+|[一二三四五六七八九十百]+[、．.]\s*)")
_NUMBERED = re.compile(r"^(?:★\s*)?(?:(\d+(?:\.\d+)*)(?:[、.．]\s*|\s+)|[（(](\d+)[）)]\s*|([一二三四五六七八九十]+)[、．.]\s*)(\S.*)$")
_SCORING = re.compile(r"评分|得\s*\d+(?:\.\d+)?\s*分|满分|最高得分|扣分|分值")
_TABLE_HEADER = re.compile(r"^(?:技术|服务|功能|需求|维保)(?:要求|内容|说明|项目|名称|描述|清单|事项|项|项目名称)$")
_TABLE_TITLE = re.compile(r"^(?:技术|服务|功能|需求|维保)(?:项目|名称|事项|项|项目名称)$|^(?:项目|名称|事项)$")
_TABLE_DESCRIPTION = re.compile(r"^(?:技术|服务|功能|需求|维保)?(?:要求|内容|描述|说明|规格|标准)$|^详细要求$")
_ACTION = re.compile(r"应当|必须|须|需|不得|不允许|禁止|提供|开展|进行|提交|确保|实施|完成|支持|保障|验收|质保")
_EXPLICIT_DUTY = re.compile(
    r"应当|必须|须|(?<![必所])需(?!求|方)|不得|不允许|禁止|提供|开展|提交|确保|完成|\d|每(?:日|周|月|季度|年)"
)
_INDEPENDENT_THEMES = tuple(re.compile(pattern) for pattern in (
    r"质保|保修", r"付款|支付|结算", r"验收|交付", r"分包|转包",
    r"驻场|现场", r"服务期限|服务期|履约期限|实施周期|工期",
))
_STRONG_OBLIGATION = re.compile(
    r"(?:不得|不允许|禁止|严禁).{0,24}(?:转包|分包)|(?:主体|主要|核心).{0,20}(?:不得|不允许|禁止|严禁).{0,10}(?:转包|分包)"
    r"|(?:验收|总结|交付).{0,24}(?:报告|记录|说明).{0,35}(?:应|须|需|必须|包含|说明|提交|载明)"
    r"|(?:验收总结|验收报告|交付报告).{0,35}(?:应|须|需|必须|说明|包含|载明)"
    r"|(?:应|须|需|必须).{0,20}(?:提交|编制|出具|提供).{0,24}(?:验收|交付).{0,12}(?:报告|总结|记录)"
    r"|(?:每(?:一)?季度|按季度).{0,30}(?:驻场|现场)|(?:驻场|现场).{0,30}(?:每(?:一)?季度|按季度)"
    r"|(?:质保|保修)(?:期|期限|时间).{0,24}(?:年|月|天)"
    r"|(?:付款|支付|结算)(?:方式|条件|比例)|(?:第[一二三四五六七八九十\d]+(?:季度|期)|每季度).{0,24}(?:支付|付款|结算).{0,24}\d+(?:\.\d+)?\s*[%％]"
)
_PAYMENT = re.compile(r"(?:付款|支付|结算)(?:方式|条件|比例)|(?:付款|支付|结算).{0,30}\d+(?:\.\d+)?\s*[%％]")
_SUBCONTRACT = re.compile(r"(?:不得|不允许|禁止|严禁).{0,24}(?:转包|分包)")
_GLOBAL_DURATION = re.compile(
    r"^(?:项目|本项目)?(?:服务期限|服务期|履约期限|实施周期|工期)\s*[：:]\s*[^。；;]{0,32}"
    r"(?:\d+(?:\.\d+)?|[一二三四五六七八九十百两]+)\s*(?:年|个月|月|工作日|天|日)"
)
_EXECUTABLE_SERVICE = re.compile(
    r"(?:须|应当|应|必须|需|提供|完成|开展|实施|进行|提交|确保|支持|保障)"
    r"[^，,；;。]{0,36}(?:巡检|维保|维护|驻场|故障|日志|监控|备份|恢复|培训|交付|验收|运维|实施|质保|保修)"
)
_FORM_PACKAGING = re.compile(
    r"(?:投标文件|响应文件)[^。；;]{0,36}(?:盖章|签署|签字|签章|装订|密封|份数)"
    r"|(?:盖章|签署|签字|签章|装订|密封)[^。；;]{0,36}(?:投标文件|响应文件)"
)
_FORM_REJECTION = re.compile(r"无效投标|投标无效|废标|否决(?:其|该)?投标")
_OPTIONAL = re.compile(r"(?:可选|可自行|可能提供|可以选择|可根据实际情况选择)")
_TOC = re.compile(r"\.{3,}|…{2,}|·{3,}")


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _compact(text: Any) -> str:
    return re.sub(r"[\s|]+", "", str(text or ""))


def _heading(text: str) -> str:
    text = _GLOBAL_HEADING.sub("", text.strip())
    text = _SECTION_PREFIX.sub("", text)
    return text.strip("：: ")


def is_structural_requirement_heading(line: str) -> bool:
    """Standalone source section marker, not a generated requirement."""
    heading = _heading(str(line or ""))
    return bool(_EXPLICIT_SECTIONS.fullmatch(heading) or _OTHER_SECTIONS.fullmatch(heading))


def _cells(line: str) -> list[str]:
    if "|" not in line:
        return []
    return [cell.strip() for cell in line.strip("|").split("|")]


def _source_anchor(file_id: str, page: int, line: int, start: int, end: int, quote: str,
                   *, number: str, title: str, text: str, kind: str, parent_id: str | None = None) -> dict:
    fingerprint = _sha(quote)
    identity = _sha(f"{file_id}|{page}|{start}|{end}|{fingerprint}")
    blob = title + " " + text
    business = bool(_PAYMENT.search(blob) or _SUBCONTRACT.search(blob))
    # A numbered packaging/sealing veto remains a real form/redline obligation,
    # not a narrative technology heading. Do not classify ordinary technical
    # SLA/safety vetoes on the mere presence of "无效投标".
    if _FORM_PACKAGING.search(blob) and not _EXECUTABLE_SERVICE.search(blob):
        business = True
        kind = "form_rejection" if _FORM_REJECTION.search(blob) else "form_requirement"
    return {
        "id": f"req-anchor-{identity[:24]}", "file_id": file_id, "page": page, "line": line,
        "start": start, "end": end, "quote": quote, "source_hash": fingerprint,
        "number": number, "title": title, "text": text, "kind": kind, "parent_id": parent_id,
        "volume": "business" if business else "technical",
    }


def _split_mixed_subcontract(anchor: dict) -> list[dict]:
    """Split independently delimited source duties; unresolved if not separable.

    Never invent a technical obligation from a title or fragment. Each child
    quote is an exact substring of the parent source, with physical offsets.
    """
    body = str(anchor["text"])
    if not _SUBCONTRACT.search(body) or not _EXECUTABLE_SERVICE.search(body):
        return [anchor]
    start = anchor["quote"].find(body)
    segments = [match for match in re.finditer(r"[^，,；;。]+[，,；;。]?", body) if match.group().strip()]
    business = [part for part in segments if _SUBCONTRACT.search(part.group())]
    technical = [part for part in segments if not _SUBCONTRACT.search(part.group()) and _EXECUTABLE_SERVICE.search(part.group())]
    if (start < 0 or anchor["quote"].find(body, start + 1) >= 0
            or not business or not technical or len(technical) + len(business) != len(segments)
            or any(_EXECUTABLE_SERVICE.search(part.group()) for part in business)):
        return [{**anchor, "volume": "technical", "unresolved_reason": "mixed_technical_and_subcontract_scope"}]
    parent = {**anchor, "volume": "technical", "heading_only": True}
    children = [parent]
    for part in segments:
        quote = part.group()
        offset = anchor["start"] + start + part.start()
        child = _source_anchor(anchor["file_id"], anchor["page"], anchor["line"], offset, offset + len(quote), quote,
                               number="", title=quote.strip("，,；;。 "), text=quote,
                               kind="independent_obligation", parent_id=anchor["id"])
        children.append(child)
    return children


def scan_requirement_anchors(pages: list[str], file_id: str) -> list[dict]:
    """Conservatively recover explicit numbered lists and service-table rows.

    No scores, headings in the TOC, sample/form zones or vague summaries create
    service anchors. Independent hard obligations are retained as an evidence
    row even when the legacy keyword extractor would drop them.
    """
    from icg.domain.technical_clause_extract import format_zone_offsets, SERVICE

    zones = format_zone_offsets(pages)
    result: list[dict] = []
    in_requirements = False
    in_scoring = False
    table: tuple[int, int, int | None] | None = None
    parents: dict[str, str] = {}
    active_anchor: str | None = None
    for page_no, page_text in enumerate(pages, 1):
        # Without a verified header, require a repeated sequence/table shape;
        # a lone pipe-separated line is not sufficient document structure.
        headerless_rows = 0
        for raw in page_text.splitlines():
            probe = _cells(raw.strip())
            if (len(probe) == 3 and re.fullmatch(r"\d+(?:\.\d+)*", probe[0])
                    and SERVICE.search(probe[1]) and len(probe[2]) >= 12
                    and _ACTION.search(probe[2]) and not _SCORING.search(raw)):
                headerless_rows += 1
        offset = 0
        for line_no, raw in enumerate(page_text.splitlines(keepends=True), 1):
            start = offset + len(raw) - len(raw.lstrip())
            offset += len(raw)
            line = raw.strip()
            end = start + len(line)
            if not line or _TOC.search(line):
                continue
            if any(zone_start <= start < zone_end for zone_start, zone_end in zones[page_no - 1]):
                table = None
                in_requirements = in_scoring = False
                parents.clear()
                active_anchor = None
                continue
            heading = _heading(line)
            if _REVIEW_SECTIONS.search(heading):
                in_requirements, in_scoring, table = False, True, None
                parents.clear()
                active_anchor = None
                continue
            if _EXPLICIT_SECTIONS.fullmatch(heading):
                in_requirements, in_scoring, table = True, False, None
                parents.clear()
                active_anchor = None
                continue
            if _OTHER_SECTIONS.fullmatch(heading) or _GLOBAL_HEADING.match(line):
                in_requirements, in_scoring, table = False, False, None
                parents.clear()
                active_anchor = None
                continue
            cells = _cells(line)
            if cells:
                number_header = next((cell for cell in ("序号", "编号", "条款号", "项号") if cell in cells), None)
                if number_header and any(_TABLE_HEADER.fullmatch(cell) for cell in cells) and not _SCORING.search(line):
                    number_col = cells.index(number_header)
                    title_col = next((i for i, cell in enumerate(cells) if _TABLE_TITLE.fullmatch(cell)), None)
                    desc_col = next((i for i, cell in enumerate(cells) if _TABLE_DESCRIPTION.fullmatch(cell)), None)
                    if title_col is not None or desc_col is not None:
                        table = (number_col, title_col if title_col is not None else desc_col, desc_col)
                        in_scoring = False
                    continue
                if all(re.fullmatch(r"[:\- ]*", cell) for cell in cells):
                    continue
                if in_scoring or _SCORING.search(line):
                    table = None
                    continue
                number = title = body = ""
                if table is not None:
                    n, t, d = table
                    if len(cells) > max(n, t, d if d is not None else t) and re.fullmatch(r"\d+(?:\.\d+)*", cells[n]):
                        number, title = cells[n], cells[t]
                        body = cells[d] if d is not None else title
                elif ((in_requirements or headerless_rows >= 2) and len(cells) == 3
                      and re.fullmatch(r"\d+(?:\.\d+)*", cells[0])
                      and SERVICE.search(cells[1]) and len(cells[2]) >= 8 and _ACTION.search(cells[2])):
                    number, title, body = cells
                if number and title and body:
                    anchor = _source_anchor(file_id, page_no, line_no, start, end, line,
                                            number=number, title=title, text=body, kind="explicit_requirement")
                    result.extend(_split_mixed_subcontract(anchor))
                    active_anchor = anchor["id"]
                    continue
                if table is not None:
                    table = None
                continue
            table = None
            if in_scoring or _SCORING.search(line):
                continue
            numbered = _NUMBERED.match(line) if in_requirements else None
            if numbered:
                number = next(group for group in numbered.groups()[:3] if group is not None)
                body = numbered.group(4).strip()
                title, sep, description = re.split(r"([：:])", body, maxsplit=1) if re.search(r"[：:]", body) else (body, "", "")
                # No arbitrary abbreviation: an explicit source title is used
                # as-is. A numbered sentence is itself its original heading.
                title = title.strip()
                if title and body and not _OPTIONAL.search(body):
                    parent = parents.get(number.rsplit(".", 1)[0]) if "." in number else None
                    anchor = _source_anchor(file_id, page_no, line_no, start, end, line, number=number,
                                            title=title, text=description.strip() if sep and description.strip() else body,
                                            kind="explicit_requirement", parent_id=parent)
                    anchor["heading_only"] = bool(not sep and len(body) <= 32
                                                  and not _EXPLICIT_DUTY.search(body) and not re.search(r"[，。；！?？]", body))
                    result.extend(_split_mixed_subcontract(anchor))
                    parents[number] = anchor["id"]
                    active_anchor = anchor["id"]
                    continue
            is_child_prose = bool(in_requirements and active_anchor and len(line) >= 8 and _ACTION.search(line))
            independent = bool(_STRONG_OBLIGATION.search(line) or _GLOBAL_DURATION.search(line))
            if (independent or is_child_prose) and not _OPTIONAL.search(line):
                parent = next((item for item in reversed(result) if item["id"] == active_anchor), None) if in_requirements else None
                # A separate warranty/payment/subcontract/acceptance obligation
                # does not turn the preceding short checklist item into a mere
                # heading. Attach only where the source title names that theme.
                if independent and parent and not any(pattern.search(line) and pattern.search(parent["title"])
                                                        for pattern in _INDEPENDENT_THEMES):
                    parent = None
                child = _source_anchor(file_id, page_no, line_no, start, end, line, number="", title=line,
                                       text=line, kind="independent_obligation", parent_id=parent["id"] if parent else None)
                if parent and child["volume"] != parent["volume"]:
                    child["parent_id"] = None
                result.extend(_split_mixed_subcontract(child))
                if in_requirements and not child.get("parent_id"):
                    # A detached hard clause starts a new source context.
                    # Subsequent prose may explain its scope, not revive the
                    # preceding numbered checklist item as an empty heading.
                    active_anchor = child["id"]
    # A bare short label is only a heading when there is real source
    # hierarchy beneath it. A numbered checklist such as “1. 数据库巡检”
    # with the next item at the same level is itself an obligation.
    anchor_by_id = {anchor["id"]: anchor for anchor in result}
    parents_with_children = {anchor["parent_id"] for anchor in result if anchor.get("parent_id") in anchor_by_id
                             and anchor["volume"] == anchor_by_id[anchor["parent_id"]]["volume"]
                             and anchor["kind"] in {"explicit_requirement", "independent_obligation"}}
    for anchor in result:
        if anchor.get("heading_only") and anchor["id"] not in parents_with_children:
            anchor["heading_only"] = False
    return result


def anchor_matches_source(anchor: dict, source: dict, pages: list[str]) -> bool:
    """Match a source to one physical occurrence, not a same-name guess."""
    if str(source.get("file_id") or "") != str(anchor["file_id"]) or source.get("page") != anchor["page"]:
        return False
    recorded = source.get("requirement_anchor")
    if isinstance(recorded, dict):
        return recorded.get("id") == anchor["id"]
    quote = _compact(source.get("quote"))
    if not quote or not (quote == _compact(anchor["quote"]) or len(quote) >= 8 and quote in _compact(anchor["quote"])):
        return False
    return _compact(pages[anchor["page"] - 1]).count(quote) == 1


def _effective_row(row: dict) -> bool:
    return not (row.get("merged_into") or row.get("effective_status") == "superseded"
                or row.get("status") == "rejected")


def _active(row: dict) -> bool:
    return _effective_row(row) and not row.get("service_conditional_exempted")


_EXEMPT_IGNORE = re.compile(r"[\s，,、；;。()（）:：|]")


def proven_conditional_exemption_anchors(pages: list[str], file_id: str, anchors: list[dict]) -> set[str]:
    """Prove a physical anchor is inside a current source conditional exemption.

    Reuse the existing conditional-coverage parser, but map its segments back
    to unique occurrences in the active file after format-zone exclusion.
    Identical words on another page or in another clause are not evidence.
    """
    from icg.domain.technical_clause_extract import format_zone_offsets
    from icg.domain.technical_fact_prefill import exempted_conditional_segments

    shim = {"files": {file_id: {"file_role": "tender", "pages": [{"text": page} for page in pages]}}}
    segments = exempted_conditional_segments(shim)
    if not segments or not anchors:
        return set()
    positions: list[tuple[int, int]] = []
    chars: list[str] = []
    zones = format_zone_offsets(pages)
    for page_no, page in enumerate(pages, 1):
        ranges = zones[page_no - 1]
        for offset, char in enumerate(page):
            if _EXEMPT_IGNORE.fullmatch(char) or any(start <= offset < end for start, end in ranges):
                continue
            positions.append((page_no, offset))
            chars.append(char)
    source = "".join(chars)
    covered: list[tuple[int, int]] = []
    for segment in segments:
        key = _EXEMPT_IGNORE.sub("", segment)
        if not key:
            continue
        start = source.find(key)
        if start >= 0 and source.find(key, start + 1) < 0:
            covered.append((start, start + len(key)))
    def span(anchor: dict) -> tuple[int, int]:
        return (bisect_left(positions, (anchor["page"], anchor["start"])),
                bisect_left(positions, (anchor["page"], anchor["end"])))

    # The pre-RC5 conditional parser recognizes dotted clause numbers, not
    # every explicit checklist root or detached unnumbered hard duty. A broad
    # numbered segment can run beyond its onsite note into a standalone
    # warranty/payment/acceptance clause. Actual physical anchor roots supply
    # the missing boundaries; their explanatory children remain in the branch.
    def detached_independent(anchor: dict) -> bool:
        return (anchor.get("kind") == "independent_obligation"
                and not anchor.get("number") and not anchor.get("parent_id"))

    source_boundaries = [(span(anchor)[0], anchor) for anchor in anchors
                         if anchor.get("number") or detached_independent(anchor)]
    bounded: list[tuple[int, int]] = []
    for left, right in covered:
        within = [(start, anchor) for start, anchor in source_boundaries if left <= start < right]
        first = within[0][1] if within and within[0][0] == left and within[0][1].get("number") else None
        if not first:
            bounded.append((left, right))
            continue
        root_number = str(first["number"])
        starts = [(left, first)] + [
            (start, anchor) for start, anchor in within[1:]
            if detached_independent(anchor) or not str(anchor["number"]).startswith(root_number + ".")
        ]
        if len(starts) == 1:
            bounded.append((left, right))
            continue
        ends = [start for start, _ in starts[1:]] + [right]
        for (begin, owner), finish in zip(starts, ends):
            # In a divided segment, only the source subclause with the actual
            # exclusion marker remains proof. Do not carry its exemption into
            # neighboring active obligations.
            clause = source[begin:finish]
            if not re.search(r"不含本条|不适用本条|未要求驻场", clause):
                continue
            if detached_independent(owner) and "未要求驻场" in clause:
                # An onsite-specific tail note is not evidence to exempt a
                # detached warranty or other independent, non-onsite duty.
                operative = re.sub(r"(?:未要求|不要求|无需|非)驻场", "", clause)
                if not re.search(r"驻场|驻点|现场值守|现场值班|现场驻守|现场(?:服务|维护|巡检|支持)", operative):
                    continue
            bounded.append((begin, finish))

    # A plain statement that the project does not require onsite staff is
    # not itself a clause-exclusion instruction. In particular it must not
    # consume a real remote-support obligation that shares that sentence.
    # Explicit “不含本条/不适用本条” directives and true onsite obligations
    # remain governed by the existing conditional parser.
    usable: list[tuple[int, int]] = []
    for left, right in bounded:
        clause = source[left:right]
        if "未要求驻场" in clause and not re.search(r"不含本条|不适用本条", clause):
            operative = re.sub(r"(?:未要求|不要求|无需|非)驻场", "", clause)
            if not re.search(r"驻场|驻点|现场值守|现场值班|现场驻守|现场(?:服务|维护|巡检|支持)", operative):
                continue
        usable.append((left, right))

    exempted: set[str] = set()
    for anchor in anchors:
        start, end = span(anchor)
        if (start < end and source[start:end] == _EXEMPT_IGNORE.sub("", anchor["quote"])
                and any(left <= start and end <= right for left, right in usable)):
            exempted.add(anchor["id"])
    return exempted


_CONTEXTUAL_DURATION_LINE = re.compile(
    r"^(?:服务期限|服务期|履约期限|实施周期|工期)\s*[：:]\s*"
    r"(?:(?:不少于|不低于|至少|不超过|至多|为)\s*)?"
    r"(?:\d+(?:\.\d+)?|[一二三四五六七八九十百两]+)\s*(?:年|个月|月|工作日|天|日)\s*[。.]?$"
)


def _confirmed_contextual_fact_ids(anchor: dict, workflow: dict, pages: list[str]) -> list[str]:
    """Legacy two-volume parses may store a source service period as a fact.

    Only a standalone duration label, exact active source location, confirmed
    matching value and canonical fact key are eligible. Do not substitute a
    fact for an explicit service, warranty, payment or acceptance obligation.
    """
    if (anchor.get("kind") != "independent_obligation" or anchor.get("parent_id")
            or anchor.get("number") or anchor.get("unresolved_reason")
            or not _CONTEXTUAL_DURATION_LINE.fullmatch(str(anchor.get("quote") or ""))):
        return []
    quote = anchor["quote"]
    page_text = pages[anchor["page"] - 1]
    if page_text[anchor["start"]:anchor["end"]] != quote or page_text.count(quote) != 1:
        return []
    from icg.domain.tender_extraction import extract_facts
    candidates = extract_facts([quote])
    if len(candidates) != 1:
        return []
    expected = candidates[0]
    expected_value = _compact(expected.value).rstrip("。.")
    facts = workflow.get("facts") or {}
    records = facts.values() if isinstance(facts, dict) else facts
    matched = []
    for fact in records:
        if (not isinstance(fact, dict) or fact.get("status") != "confirmed" or fact.get("merged_into")
                or fact.get("effective_status") == "superseded" or fact.get("source_stale")
                or fact.get("unreadable") or str(fact.get("key") or "").strip() != expected.key):
            continue
        source = fact.get("source") or {}
        if (str(source.get("file_id") or "") != anchor["file_id"] or source.get("page") != anchor["page"]
                or str(source.get("quote") or "").strip() != quote):
            continue
        value = _compact(fact.get("value")).rstrip("。.")
        unit = _compact(fact.get("unit"))
        full_value = value if not unit or value.endswith(unit) else value + unit
        if full_value != expected_value or not fact.get("id"):
            return []  # conflicting value for the claimed source is not proof
        matched.append(str(fact["id"]))
    return list(dict.fromkeys(matched))


def build_source_map(workflow: dict, digest: dict) -> dict:
    """Project all existing matrix rows and explicit anchors (including gaps).

    This is derived exclusively from current parsed effective files and existing
    matrix rows. The source coordinates are rechecked on every projection.
    """
    files = workflow.get("files") or {}
    effective_rows = [row for row in (workflow.get("requirements") or {}).values()
                      if isinstance(row, dict) and _effective_row(row)]
    rows = [row for row in effective_rows if _active(row)]
    from icg.domain.tender_files import order
    known_files = {identity: record for identity, record in files.items() if isinstance(record, dict)}
    file_order = order({"files": known_files})
    active_files = {
        str(file_id): file for file_id, file in sorted(known_files.items(), key=lambda item: file_order[item[0]])
        if isinstance(file, dict) and not file.get("superseded_by")
        and str(file.get("file_role") or "tender") in _EFFECTIVE_ROLES
    }
    pages_by_file = {
        file_id: [str(page.get("text") or "") if isinstance(page, dict) else str(page) for page in file.get("pages") or []]
        for file_id, file in active_files.items()
    }
    digest_ids = {str(item["requirement_id"]): item["id"] for item in digest.get("tech") or []}
    for group in digest.get("scoring") or []:
        for point in group.get("points") or []:
            digest_ids[str(point["requirement_id"])] = point["id"]
    anchors: list[dict] = []
    unresolved: list[dict] = []
    candidates_by_page: dict[tuple[str, int], list[tuple[dict, dict]]] = {}
    for row in effective_rows:
        for source in [row.get("source") or {}, *(row.get("sources") or [])]:
            if isinstance(source, dict) and isinstance(source.get("page"), int):
                key = (str(source.get("file_id") or ""), source["page"])
                candidates_by_page.setdefault(key, []).append((row, source))
    for file_id, pages in pages_by_file.items():
        source_anchors = scan_requirement_anchors(pages, file_id)
        proven_exemptions = proven_conditional_exemption_anchors(pages, file_id, source_anchors)
        for anchor in source_anchors:
            matched_by_id = {
                row["id"]: row for row, source in candidates_by_page.get((file_id, anchor["page"]), [])
                if anchor_matches_source(anchor, source, pages)
            }
            matched = [row for row in matched_by_id.values() if _active(row)]
            exempted_ids = [row["id"] for row in matched_by_id.values()
                            if row.get("service_conditional_exempted") and not row.get("source_stale")
                            and not row.get("unreadable")]
            # Anchor title/number originate from the document, not model text.
            entry = {**anchor, "file_version": active_files[file_id].get("version_no", 1),
                     "requirement_ids": [row["id"] for row in matched],
                     "digest_ids": [digest_ids[str(row["id"])] for row in matched if str(row["id"]) in digest_ids],
                     "status": "verified" if matched and not anchor.get("unresolved_reason") else "unresolved"}
            if not matched:
                if exempted_ids and anchor["id"] in proven_exemptions and not anchor.get("unresolved_reason"):
                    entry.update(status="exempted", exemption_reason="service_conditional_exempted",
                                 exempted_requirement_ids=exempted_ids)
                else:
                    fact_ids = _confirmed_contextual_fact_ids(anchor, workflow, pages)
                    if fact_ids:
                        entry.update(status="verified", contextual_fact=True, fact_ids=fact_ids)
            anchors.append(entry)
    anchor_by_id = {anchor["id"]: anchor for anchor in anchors}
    children: dict[str, list[dict]] = {}
    for anchor in anchors:
        if anchor.get("parent_id"):
            children.setdefault(anchor["parent_id"], []).append(anchor)
    for child in reversed(anchors):
        descendants = children.get(child["id"]) or []
        if (child.get("heading_only") and not child["requirement_ids"] and not child.get("unresolved_reason")
                and descendants and all(item["status"] == "exempted" for item in descendants)):
            ids = list(dict.fromkeys(rid for item in descendants for rid in item.get("exempted_requirement_ids") or []))
            if ids:
                child.update(status="exempted", exemption_reason="all_child_obligations_conditionally_exempted",
                             exempted_requirement_ids=ids)
        parent = anchor_by_id.get(child.get("parent_id"))
        if parent and child["status"] == "verified":
            for field in ("requirement_ids", "digest_ids"):
                parent[field] = list(dict.fromkeys([*parent[field], *child[field]]))
            if not parent.get("unresolved_reason"):
                parent["status"] = "verified"
    for anchor in anchors:
        if anchor["status"] == "unresolved":
            unresolved.append({"anchor_id": anchor["id"], "reason": anchor.get("unresolved_reason") or "no_active_requirement_for_source"})
    obligations = []
    for row in rows:
        refs = []
        for source in [row.get("source") or {}, *(row.get("sources") or [])]:
            if not isinstance(source, dict):
                continue
            file_id = str(source.get("file_id") or "")
            page = source.get("page")
            pages = pages_by_file.get(file_id) or []
            quote = str(source.get("quote") or "")
            if not isinstance(page, int) or not 1 <= page <= len(pages) or not quote:
                continue
            page_text = pages[page - 1]
            start = page_text.find(quote)
            if start < 0 or page_text.find(quote, start + 1) >= 0:
                matched_anchor = next((anchor for anchor in anchors if anchor_matches_source(anchor, source, pages)), None)
                if not matched_anchor:
                    continue
                ref = {key: matched_anchor[key] for key in ("file_id", "file_version", "page", "line", "start", "end", "quote", "source_hash")}
            else:
                ref = {"file_id": file_id, "file_version": active_files[file_id].get("version_no", 1),
                       "page": page, "line": page_text.count("\n", 0, start) + 1,
                       "start": start, "end": start + len(quote), "quote": quote, "source_hash": _sha(quote)}
            if ref not in refs:
                refs.append(ref)
        if files and not refs:
            unresolved.append({"requirement_id": row["id"], "reason": "source_not_uniquely_located"})
        obligations.append({"requirement_id": row["id"], "text": str(row.get("text") or ""),
                            "volume": row.get("volume"), "kind": row.get("section_kind"),
                            "digest_id": digest_ids.get(str(row["id"])), "source_refs": refs,
                            "anchor_ids": [anchor["id"] for anchor in anchors if row["id"] in anchor["requirement_ids"]],
                            "status": "verified" if refs else "unresolved",
                            "mandatory": bool(row.get("star") or row.get("is_rejection_criterion") or row.get("mandatory"))})
    return {"version": 1, "requirement_anchors": anchors, "obligations": obligations,
            "unresolved": unresolved}
