# 为什么有这个文件：技术分册用本地模型按页读标，抽出响应挂载、废标约束、编制顺序和事实。
# 它解决什么问题：正则扫行会丢掉表格、换说法的服务期和「这份标是谁、要干什么」；模型读标做主路径，规则只补漏检。

from __future__ import annotations

import json
import re
from difflib import SequenceMatcher
from typing import Any

from icg.domain.technical_clause_extract import TechnicalClause, _matter_key, _same

EXTRACT_SYSTEM = (
    "你在读一份招标文件的一页或一块原文（块内带 [第 P 页] 页锚，表格用 Markdown 表呈现）。"
    "只根据这一块输出 JSON，不要解释。"
    "字段：who（招标人/采购人/业主，严禁填招标代理机构）、agency（招标代理机构/采购代理机构，没有留空）、"
    "what（要采购或运维什么，严禁填招标代理服务或服务费等条目）、period（服务期/维保期原文）、"
    "warranty（质保期原文，没有留空）、sla（故障响应或到场时限）、"
    "on_site（驻场人数或驻场要求，没有留空）、team（项目经理或核心团队要求，没有留空）、"
    "models（投标或运维涉及的核心产品/系统型号数组，没有用空数组）、"
    "format_order（编制顺序一级标题数组）、"
    "requirements（技术需求清单：数组，每项 text、quote、star、page）、"
    "scoring（评分规则清单：数组，每项 item、score、criteria、points、quote、page）、"
    "rejections（废标清单：数组，每项 text、quote、category、page）。"
    "requirements 是投标人必须在技术方案里回应的服务、指标、工作内容；star 为 true 表示带★或实质性条款。"
    "scoring 只收技术评分（技术方案、服务方案等主观分），不收报价、资质、业绩分；"
    "item 是评分项名称，score 是分值数字（原文没有写 null），criteria 是评分标准原文，"
    "points 是评委据以给分的得分要点数组，每条不超过 30 字。"
    "rejections 是废标、否决、无效投标条件，category 只能是 技术、资格、商务、格式 之一，不要当成要单独成章回答的服务项。"
    "text 是不超过 40 字的要点；quote 只能是 15～45 字、可在本块逐字定位的原文短句，严禁复制整段 criteria；page 是所在页码整数。"
    "表格单元格、跨页续表、换行拆开的句子也要读。没有的字段用空字符串或空数组。"
    "禁止编造本块没有的业主、系统名、型号、期限和分值；合同、通用条款或无真实分值/评分标准的块必须输出空 scoring，严禁虚构评分项。"
)


EXTRA_KEYS = ("score_item", "score", "criteria", "star", "category", "score_point", "volume", "response_mode")


def _valid_score(value: Any) -> bool:
    if value in (None, ""):
        return False
    try:
        float(value)
    except (TypeError, ValueError):
        return False
    return True


_SCORING_INSTRUCTION_POINT = re.compile(r"完全符合|得满分|扣分|扣完为止|最高\s*\d|复印件|盖章|报价|业绩")
LIST_OF_ROLE = {
    ("response_mount", "spec"): "requirement_count",
    ("response_mount", "scoring"): "scoring_count",
    ("rejection_constraint", "spec"): "rejection_count",
    ("rejection_constraint", "scoring"): "rejection_count",
}


def _score(value: Any) -> float | None:
    try:
        number = float(str(value).strip().rstrip("分"))
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _payload_items(payload: dict) -> list[dict]:
    """三张清单摊平成统一条目；旧格式 items 照收，便于替身与历史缓存。"""
    found: list[dict] = [item for item in payload.get("items") or [] if isinstance(item, dict)]
    for item in payload.get("requirements") or []:
        if isinstance(item, dict):
            found.append({
                "text": item.get("text"), "quote": item.get("quote"), "kind": "spec",
                "role": "response_mount", "star": bool(item.get("star")) or None,
                "page": item.get("page"),
            })
    for rule in payload.get("scoring") or []:
        if not isinstance(rule, dict):
            continue
        name = str(rule.get("item") or "").strip()
        if name:
            # 模型项名同样可能粘连分值/明细后缀；规范名与规则侧同源，跨源去重身份一致。
            from icg.domain.scoring_table import canonical_scoring_item
            name = canonical_scoring_item(name) or name
        points = [str(point).strip() for point in rule.get("points") or [] if str(point or "").strip()]
        criteria = str(rule.get("criteria") or "").strip()
        meta = {
            "score_item": name, "score": _score(rule.get("score")),
            "criteria": criteria[:400],
            "page": rule.get("page"), "category": rule.get("category"),
            "volume": rule.get("volume"), "response_mode": rule.get("response_mode"),
        }
        # 一个评分项只保留一条承载总分的结构化记录；有效业务要点另作不带分值的
        # 可挂载评分要点，不把“完全符合/扣分/扣完为止”等评分说明拆成重复计分行。
        representative = name or (points[0] if points else "")
        if representative:
            found.append({
                "text": representative, "quote": rule.get("quote") or rule.get("criteria"),
                "kind": "scoring", "role": "response_mount", **meta,
            })
        point_meta = {key: value for key, value in meta.items() if key != "score"}
        for point in points:
            if point == representative or len(point) < 2 or _SCORING_INSTRUCTION_POINT.search(point):
                continue
            found.append({
                "text": point, "quote": rule.get("quote") or rule.get("criteria"),
                "kind": "scoring", "role": "response_mount",
                **point_meta, "score_point": True,
            })
    for item in payload.get("rejections") or []:
        if isinstance(item, dict):
            category = str(item.get("category") or "").strip()
            found.append({
                "text": item.get("text"), "quote": item.get("quote"), "kind": "spec",
                "role": "rejection_constraint",
                "category": category if category in ("技术", "资格", "商务", "格式") else "",
                "page": item.get("page"),
            })
    return found


def _cross_score_item_conflict(left: dict, right: dict) -> bool:
    def roles(row: dict) -> tuple[bool, bool]:
        point = row.get("score_point") is True
        representative = row.get("kind") == "scoring" and _valid_score(row.get("score")) and not point
        return point, representative
    left_point, left_rep = roles(left)
    right_point, right_rep = roles(right)
    if not ((left_point and right_rep) or (right_point and left_rep)):
        return False
    left_item = str(left.get("score_item") or "").strip()
    right_item = str(right.get("score_item") or "").strip()
    return bool(left_item and right_item and left_item != right_item)


def _merge_duplicate(entry: dict, item: dict, result: dict, *, page: int, quote: str) -> None:
    """同一事项在需求和评分里各出现一次时，保留一条并补上评分项名、分值与评分标准。"""
    if entry["role"] != "response_mount" or str(item.get("role") or "response_mount") != "response_mount":
        return
    original_source = {"page": entry["page"], "quote": entry["quote"], "kind": entry["kind"]}
    incoming_source = {"page": page, "quote": quote, "kind": item.get("kind") or "spec"}
    sources = entry.setdefault("sources", [original_source])
    if incoming_source not in sources:
        sources.append(incoming_source)
    if item.get("kind") == "scoring" and _valid_score(item.get("score")) and not _valid_score(entry.get("score")):
        # Scoring identity must refer to the verified scoring span, rather
        # than the duplicate requirement prose; retain both as evidence.
        entry["page"], entry["quote"] = page, quote[:400]
    if item.get("kind") == "scoring" and entry["kind"] != "scoring":
        result[LIST_OF_ROLE[("response_mount", entry["kind"])]] -= 1
        if item.get("score") not in (None, ""):
            result[LIST_OF_ROLE[("response_mount", "scoring")]] += 1
        entry["kind"] = "scoring"
    for key in EXTRA_KEYS:
        if entry.get(key) in (None, "") and item.get(key) not in (None, ""):
            entry[key] = item[key]
    if _valid_score(entry.get("score")):
        entry["score_point"] = False


def usable_local_model(model: Any) -> bool:
    if not (model and getattr(model, "is_real_model", False) and getattr(model, "is_local", None) is not False):
        return False
    url = getattr(model, "base_url", "") or ""
    if not url:
        return True
    from icg.infra.openai_model import is_public_model_url
    return not is_public_model_url(url)


def _structure_incomplete(raw: str) -> bool:
    depth = 0
    in_string = False
    escaped = False
    for char in raw:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char in "[{":
            depth += 1
        elif char in "]}":
            depth -= 1
    return in_string or depth > 0


def _closed_object_span(raw: str, start: int) -> int:
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(raw)):
        char = raw[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char in "[{":
            depth += 1
        elif char in "]}":
            depth -= 1
            if depth == 0:
                return index + 1
    return -1


def _salvage_array_objects(raw: str, key: str) -> tuple[list[dict], bool]:
    match = re.search(rf'"{re.escape(key)}"\s*:\s*\[', raw)
    if not match:
        return [], False
    items: list[dict] = []
    index = match.end()
    truncated = False
    while index < len(raw):
        while index < len(raw) and raw[index] in " \t\r\n,":
            index += 1
        if index >= len(raw):
            truncated = True
            break
        if raw[index] == "]":
            break
        if raw[index] != "{":
            truncated = True
            break
        end = _closed_object_span(raw, index)
        if end < 0:
            truncated = True
            break
        try:
            value = json.loads(raw[index:end])
        except json.JSONDecodeError:
            truncated = True
            break
        if isinstance(value, dict):
            items.append(value)
        index = end
    return items, truncated


def _parse_payload_with_meta(text: str) -> tuple[dict, dict]:
    original = text or ""
    raw = original.strip()
    if "```" in raw:
        fenced = raw.split("```", 2)[1]
        raw = fenced[4:] if fenced.startswith("json") else fenced
    meta = {"raw_chars": len(original), "truncated": False, "parse_error": "", "salvaged": {}}
    if not raw:
        meta["parse_error"] = "empty_model_output"
        return {}, meta
    start, end = raw.find("{"), raw.rfind("}")
    if start < 0 or end < 0 or end <= start:
        meta["truncated"] = _structure_incomplete(raw)
        meta["parse_error"] = "json_truncated" if meta["truncated"] else "json_parse_failed"
        return {}, meta
    candidate = raw[start:end + 1]
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError as exc:
        truncated = _structure_incomplete(candidate)
        salvaged: dict[str, int] = {}
        data = {}
        for key in ("requirements", "scoring", "rejections"):
            items, array_truncated = _salvage_array_objects(candidate, key)
            if items:
                data[key] = items
                salvaged[key] = len(items)
            truncated = truncated or array_truncated
        meta["truncated"] = truncated
        meta["salvaged"] = salvaged
        meta["parse_error"] = "json_truncated" if truncated else "json_parse_failed"
        if not data:
            meta["detail"] = f"{exc.msg}:{exc.pos}"
        return data, meta
    return (data if isinstance(data, dict) else {}), meta


def _parse_payload(text: str) -> dict:
    payload, _meta = _parse_payload_with_meta(text)
    return payload


def _table_cells(line: str) -> list[str] | None:
    stripped = line.strip()
    if "|" not in stripped:
        return None
    if stripped.startswith("|") and stripped.endswith("|"):
        cells = [c.strip() for c in stripped[1:-1].split("|")]
    else:
        cells = [c.strip() for c in stripped.split("|")]
    if len(cells) < 2:
        return None
    if all(re.fullmatch(r":?-{2,}:?", c or "") for c in cells if c):
        return None
    return cells


def _md_row(cells: list[str]) -> str:
    return "| " + " | ".join(cells) + " |"


def _md_sep(col_count: int) -> str:
    return "| " + " | ".join("---" for _ in range(col_count)) + " |"


def _looks_like_header(cells: list[str]) -> bool:
    joined = "".join(cells)
    if any(k in joined for k in ("评分", "分值", "因素", "标准", "细则", "序号", "指标", "参数", "要求", "名称", "类别")):
        return True
    return not any(re.fullmatch(r"\d+(?:\.\d+)?分?", c) for c in cells if c)


def build_extract_windows(
    pages: list[str], *, limit: int = 2800, overlap: int = 240,
) -> list[tuple[int, str]]:
    """构造表格感知、带跨页续表表头与段间重叠的模型扫描窗口。"""
    units: list[tuple[int, str, tuple[str, str] | None]] = []
    active_header: tuple[int, list[str], str, str] | None = None

    for page_no, raw_page in enumerate(pages, start=1):
        text = str(raw_page or "").strip()
        if not text:
            continue
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        if not lines:
            continue
        units.append((page_no, f"[第 {page_no} 页]", None))
        in_table_on_page = False
        for idx, line in enumerate(lines):
            cells = _table_cells(line)
            if cells is None:
                in_table_on_page = False
                # 非表格正文出现超过一行时，结束跨页续表承接状态
                if idx > 0:
                    active_header = None
                units.append((page_no, line, None))
                continue
            col_count = len(cells)
            if not in_table_on_page:
                in_table_on_page = True
                if (
                    idx == 0
                    and active_header is not None
                    and active_header[0] == col_count
                    and cells != active_header[1]
                    and not _looks_like_header(cells)
                ):
                    _, h_cells, h_md, sep_md = active_header
                    units.append((page_no, h_md, (h_md, sep_md)))
                    units.append((page_no, sep_md, (h_md, sep_md)))
                    units.append((page_no, _md_row(cells), (h_md, sep_md)))
                else:
                    h_md = _md_row(cells)
                    sep_md = _md_sep(col_count)
                    active_header = (col_count, cells, h_md, sep_md)
                    units.append((page_no, h_md, (h_md, sep_md)))
                    units.append((page_no, sep_md, (h_md, sep_md)))
            else:
                if active_header is not None and active_header[0] == col_count:
                    _, _, h_md, sep_md = active_header
                    units.append((page_no, _md_row(cells), (h_md, sep_md)))
                else:
                    h_md = _md_row(cells)
                    sep_md = _md_sep(col_count)
                    active_header = (col_count, cells, h_md, sep_md)
                    units.append((page_no, h_md, (h_md, sep_md)))
                    units.append((page_no, sep_md, (h_md, sep_md)))

    packed: list[tuple[int, str]] = []
    buf_lines: list[str] = []
    buf_len = 0
    start_page = 0
    last_page = 0
    prose_tail: list[str] = []

    for page_no, text_line, table_ctx in units:
        add_len = len(text_line) + (1 if buf_lines else 0)
        if buf_lines and buf_len + add_len > limit:
            packed.append((start_page, "\n".join(buf_lines).strip()))
            buf_lines = []
            buf_len = 0
            start_page = page_no
            if table_ctx is not None:
                h_md, sep_md = table_ctx
                prefix = [f"[第 {page_no} 页]", h_md, sep_md]
                buf_lines.extend(prefix)
                buf_len = sum(len(x) for x in prefix) + len(prefix) - 1
            elif overlap > 0 and prose_tail:
                carried: list[str] = []
                carried_chars = 0
                for prev in reversed(prose_tail):
                    if carried_chars + len(prev) > overlap and carried:
                        break
                    carried.insert(0, prev)
                    carried_chars += len(prev) + 1
                if carried:
                    if not text_line.startswith("[第 "):
                        carried.append(f"[第 {page_no} 页]")
                    buf_lines.extend(carried)
                    buf_len = sum(len(x) for x in carried) + len(carried) - 1
        if not buf_lines:
            start_page = page_no
        if text_line in buf_lines[-2:] and (text_line.startswith("| ") and "---" in text_line or text_line.startswith("[第 ")):
            continue
        buf_lines.append(text_line)
        buf_len += len(text_line) + (1 if len(buf_lines) > 1 else 0)
        last_page = page_no
        if table_ctx is None and not text_line.startswith("[第 "):
            prose_tail.append(text_line)
            if len(prose_tail) > 12:
                prose_tail.pop(0)
        else:
            prose_tail.clear()

    if buf_lines:
        packed.append((start_page or last_page or 1, "\n".join(buf_lines).strip()))
    return packed


def _chunks(pages: list[str], *, limit: int = 2400) -> list[tuple[int, str]]:
    return build_extract_windows(pages, limit=limit)


def _compact(text: str) -> str:
    return re.sub(r"[\s|★]+", "", str(text or ""))


def resolve_quote_page(pages: list[str], quote: str, fallback_page: int, model_page: Any = None) -> int:
    """按 quote 在各页原文中精确定位 1-based 页码；优先校验模型给的页码，再全书查找。"""
    total = len(pages)
    if total == 0:
        return max(1, int(fallback_page or 1))
    needle = _compact(quote)
    candidates: list[int] = []
    try:
        mp = int(model_page)
        if 1 <= mp <= total:
            candidates.append(mp)
    except (TypeError, ValueError):
        mp = 0
    if 1 <= fallback_page <= total and fallback_page not in candidates:
        candidates.append(fallback_page)
    for p in range(1, total + 1):
        if p not in candidates:
            candidates.append(p)
    if needle and len(needle) >= 3:
        short = needle[:16]
        for p in candidates:
            hay = _compact(pages[p - 1])
            if needle in hay or (len(short) >= 4 and short in hay):
                return p
    if candidates:
        return candidates[0]
    return max(1, min(fallback_page, total))


def resolve_chunk_id(workflow: dict | None, file_id: str, pages: list[str], page: int, quote: str) -> str:
    """关联本标切片 chunk_id（形如 file_id:page:idx），供溯源与正文检索锚定。"""
    from icg.domain.technical_tender_index import chunk_pages

    chunks = ((workflow or {}).get("tender_index") or {}).get("chunks")
    if not isinstance(chunks, list) or not chunks:
        chunks = chunk_pages(pages, file_id=file_id)
    same_file = [c for c in chunks if not file_id or str(c.get("file_id") or "") == str(file_id)]
    pool = same_file or chunks
    same_page = [c for c in pool if int(c.get("page") or 0) == int(page)]
    needle = _compact(quote)[:16]
    if needle:
        for candidate in [*same_page, *pool]:
            if needle in _compact(candidate.get("text") or ""):
                return str(candidate.get("id") or "")
    if same_page:
        return str(same_page[0].get("id") or "")
    return f"{file_id}:{page}:0" if file_id else f":{page}:0"


def error_is_timeout(exc: BaseException | None) -> bool:
    """真实适配器超时识别：httpx.TimeoutException/TimeoutError/asyncio.TimeoutError
    以及被 ModelCallError 包装的 RetryableModelError('timeout') cause 链（ISSUE-060）。"""
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        name = type(current).__name__.lower()
        if "timeout" in name or "timedout" in name:
            return True
        message = str(current).lower()
        if "timeout" in message or "timed out" in message:
            return True
        current = current.__cause__ or (None if current.__suppress_context__ else current.__context__)
    return False


def _is_timeout(exc: BaseException) -> bool:
    return error_is_timeout(exc)


def _call_observability(model: Any, raw: str) -> dict:
    return {
        "finish_reason": str(getattr(model, "last_finish_reason", "") or ""),
        "completion_tokens": getattr(model, "last_completion_tokens", None),
        "raw_chars": len(raw or ""),
    }


def _compact_point_evidence(text: str) -> str:
    return re.sub(r"[\s、，,；;。.：:（）()【】\[\]/|｜-]+", "", str(text or ""))


def _point_supported_in_evidence(point: str, evidence: str) -> bool:
    """短得分要点必须能在同页证据中有序定位；改写幅度过大时宁可不挂载，不伪造溯源。"""
    needle = _compact_point_evidence(point)
    haystack = _compact_point_evidence(evidence)
    if len(needle) < 2 or not haystack:
        return False
    if needle in haystack:
        return True
    if len(needle) <= 5:
        return False
    matcher = SequenceMatcher(None, needle, haystack, autojunk=False)
    blocks = [block for block in matcher.get_matching_blocks() if block.size >= 3]
    if not blocks:
        return False
    coverage = sum(block.size for block in blocks) / len(needle)
    longest = max(block.size for block in blocks)
    return coverage >= 0.75 and longest >= 4


_SCORING_INSTRUCTION_NAME = __import__("re").compile(
    r"^(?:完全符合|完全满足|满足要求|得满分|每条|每少|每缺|扣完为止|最高\s*\d|满分|需提供|须提供|提供.*(?:合同|证明).*(?:复印件|盖章))"
)
_OBJECTIVE_SCORING_NAME = __import__("re").compile(
    r"^(?:业绩|类似业绩|项目业绩|企业业绩|投标人业绩|报价|价格|投标报价|投标总报价|报价得分|价格得分)$"
)
_OBJECTIVE_PERSONNEL_CRITERIA = __import__("re").compile(
    r"(?:人员|团队).*(?:证书|资格|人数|社保|证明|经验\s*\d|年以上|人以上)|(?:证书|资格|人数|社保|证明|经验\s*\d|年以上|人以上).*(?:人员|团队)"
)


def _rejectable_scoring_name(name: str, item: dict | None = None) -> str:
    text = __import__("re").sub(r"\s+", "", str(name or ""))
    if _SCORING_INSTRUCTION_NAME.search(text):
        return "scoring_instruction_not_item"
    if _OBJECTIVE_SCORING_NAME.fullmatch(text):
        return "objective_or_price_item"
    if item is not None and re.search(r"人员|团队", text):
        evidence = " ".join([
            str(item.get("criteria") or ""),
            " ".join(str(point or "") for point in item.get("points") or []),
        ])
        if _OBJECTIVE_PERSONNEL_CRITERIA.search(re.sub(r"\s+", "", evidence)):
            return "objective_or_price_item"
    # ISSUE-079：与规则侧共享的客观/报价判定兜底，防止变体名称仅在一侧被拦截。
    if item is not None:
        from icg.domain.scoring_table import objective_or_price_item
        evidence = str(item.get("criteria") or "") + " " + " ".join(str(point or "") for point in item.get("points") or [])
        if objective_or_price_item(name, evidence):
            return "objective_or_price_item"
    elif objective_or_price_item_fallback(name):
        return "objective_or_price_item"
    return ""


def objective_or_price_item_fallback(name: str) -> bool:
    from icg.domain.scoring_table import objective_or_price_item
    return objective_or_price_item(name, "")


def _verify_main_scoring_payload(payload: dict, pages: list[str]) -> tuple[dict, list[dict]]:
    items = payload.get("scoring")
    if not isinstance(items, list) or not items:
        return payload, []
    from icg.domain.scoring_table import verify_llm_scoring_items

    accepted_items: list[dict] = []
    rejected: list[dict] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        name = str(item.get("item") or "").strip()
        score = _score(item.get("score"))
        if not name or score is None:
            rejected.append({"item": name[:60], "quote": str(item.get("quote") or "")[:120],
                "reason": "missing_score" if score is None else "empty_item"})
            continue
        from icg.domain.scoring_table import infer_response_mode, scoring_volume
        volume = scoring_volume(
            name, str(item.get("criteria") or ""), str(item.get("category") or ""), str(item.get("quote") or ""),
        )
        response_mode = infer_response_mode(name, str(item.get("criteria") or ""), volume)
        if volume == "price":
            rejected.append({"item": name[:60], "quote": str(item.get("quote") or "")[:120],
                "reason": "objective_or_price_item", "volume": "price", "response_mode": "evidentiary"})
            continue
        reject_reason = _rejectable_scoring_name(name, item)
        if reject_reason:
            rejected.append({"item": name[:60], "quote": str(item.get("quote") or "")[:120],
                "reason": reject_reason, "volume": volume, "response_mode": response_mode})
            continue
        accepted, item_rejected = verify_llm_scoring_items([item], pages)
        if accepted:
            verified = dict(item)
            verified["volume"] = volume
            verified["response_mode"] = response_mode
            verified["score"] = accepted[0].score
            verified["page"] = accepted[0].page
            raw_points = verified.get("points") if isinstance(verified.get("points"), list) else []
            page_text = ""
            if isinstance(verified.get("page"), int) and 1 <= verified["page"] <= len(pages):
                page_text = str(pages[verified["page"] - 1] or "")
            evidence = chr(10).join([
                str(verified.get("quote") or ""),
                str(verified.get("criteria") or ""),
                page_text,
            ])
            verified["points"] = [
                str(point or "").strip() for point in raw_points
                if str(point or "").strip() and _point_supported_in_evidence(str(point or "").strip(), evidence)
            ]
            accepted_items.append(verified)
        else:
            reason = item_rejected[0].get("reason") if item_rejected else "score_not_in_source"
            rejected.append({"item": name[:60], "quote": str(item.get("quote") or "")[:120],
                "reason": str(reason or "score_not_in_source")})
    filtered = dict(payload)
    filtered["scoring"] = accepted_items
    return filtered, rejected


def _split_extract_blob(blob: str) -> list[str]:
    """高密度抽取块对半拆分：按行边界，保留中点重叠与页锚/续表表头。"""
    lines = [line for line in str(blob or "").splitlines() if line.strip()]
    if len(lines) < 2:
        return []
    middle = len(lines) // 2
    overlap = 2 if len(lines) >= 8 else 1
    first = lines[:min(len(lines), middle + overlap)]
    second_body = lines[max(0, middle - overlap):]

    page_anchor = ""
    header_pair: list[str] = []
    for index, line in enumerate(lines[:middle]):
        if line.startswith("[第 "):
            page_anchor = line
        following = lines[index + 1] if index + 1 < len(lines) else ""
        if line.startswith("|") and following.startswith("|") and "---" in following:
            header_pair = [line, following]
    context: list[str] = []
    if page_anchor:
        context.append(page_anchor)
    for line in header_pair:
        if line not in context:
            context.append(line)
    second = [line for line in context if line not in second_body[:4]] + second_body
    newline = chr(10)
    return [newline.join(first), newline.join(second)]

def _merge_extract_payloads(payloads: list[dict]) -> dict:
    """对半重试成功后合并 JSON 载荷；列表键拼接去重，标量取首个非空。"""
    merged: dict[str, Any] = {}
    for payload in payloads:
        for key, value in payload.items():
            if isinstance(value, list):
                bucket = merged.setdefault(key, [])
                markers = merged.setdefault("_markers_" + key, set())
                for item in value:
                    marker = __import__("json").dumps(item, ensure_ascii=False, sort_keys=True) if isinstance(item, (dict, list)) else str(item)
                    if marker not in markers:
                        markers.add(marker)
                        bucket.append(item)
            elif value not in (None, "", []) and key not in merged:
                merged[key] = value
    for key in list(merged):
        if key.startswith("_markers_"):
            merged.pop(key, None)
    return merged


def extract_with_model(pages: list[str], model: Any, on_chunk=None) -> dict[str, Any]:
    """按页/块调用本地模型。失败的块跳过，不把空结果当成已读完整份标。"""
    # 格式/填写样表只掩蔽模型输入，不改原始页文本；等长空白保持页内字符锚点不偏移，
    # 防止示例 SLA/驻场人数经 absorb_model_facts 覆盖正式全局事实表。
    from icg.domain.technical_clause_extract import mask_format_zones
    pages = mask_format_zones(pages)
    result: dict[str, Any] = {
        "who": "",
        "what": "",
        "period": "",
        "warranty": "",
        "sla": "",
        "on_site": "",
        "team": "",
        "models": [],
        "format_order": [],
        "items": [],
        "pages_read": 0,
        "extract_windows_attempted": 0,
        "extract_physical_pages": len(pages),
        "skip_reason": "",
        "timeout_count": 0,
        "chunks_attempted": 0,
        "extract_degraded": False,
        "truncated_chunks": 0,
        "parse_failed_chunks": 0,
        "chunk_failures": [],
        "scoring_rejected": [],
        "requirement_count": 0,
        "scoring_count": 0,
        "rejection_count": 0,
        # 技术评分兜底跳过判定的严格口径：只统计经原文验证且分卷为 technical 的主评分项。
        "technical_scoring_count": 0,
        # ISSUE-076：who 累积全部候选供角色锚定复核（首个非空块胜出的旧逻辑会把先出现的代理机构锁死）；
        # agency 承接模型识别到的招标代理机构。who 保留为首个不命中强代理特征的候选，兼容旧缓存。
        "who_candidates": [],
        "agency": "",
    }
    if not usable_local_model(model):
        result["skip_reason"] = "no local model"
        return result
    from icg.infra.openai_model import EXTRACT_CALL, call_with_profile

    seen: dict[str, dict] = {}
    seen_scoring_keys: set[tuple] = set()
    chunks = build_extract_windows(pages)
    total = len(chunks)
    timeouts = 0
    result["chunks_attempted"] = total
    result["extract_windows_attempted"] = total
    for index, (page_no, blob) in enumerate(chunks, start=1):
        if on_chunk is not None:
            on_chunk(index, total)
        try:
            raw = call_with_profile(model.suggest, EXTRACT_SYSTEM, f"起始页码 {page_no}：\n{blob[:8000]}", profile=EXTRACT_CALL)
            payload, parse_meta = _parse_payload_with_meta(str(raw or ""))
            observability = _call_observability(model, str(raw or ""))
            length_finish = observability.get("finish_reason") == "length"
            split_recovered = False
            split_observability: list[dict] = []
            if (parse_meta.get("truncated") or length_finish) and len(blob) > 800:
                split_payloads: list[dict] = []
                split_complete = True
                split_raw_chars = 0
                for part in _split_extract_blob(blob[:8000]):
                    try:
                        part_prompt = "起始页码 {}：".format(page_no) + chr(10) + part
                        part_raw = call_with_profile(model.suggest, EXTRACT_SYSTEM, part_prompt, profile=EXTRACT_CALL)
                        part_observability = _call_observability(model, str(part_raw or ""))
                        split_observability.append(part_observability)
                        part_payload, part_meta = _parse_payload_with_meta(str(part_raw or ""))
                        split_raw_chars += len(str(part_raw or ""))
                    except Exception:
                        split_complete = False
                        break
                    part_length_finish = part_observability.get("finish_reason") == "length"
                    if part_meta.get("truncated") or part_length_finish or not part_payload:
                        split_complete = False
                        continue
                    split_payloads.append(part_payload)
                if split_complete and len(split_payloads) == 2:
                    payload = _merge_extract_payloads([payload, *split_payloads])
                    split_recovered = True
                    parse_meta = {"raw_chars": split_raw_chars, "truncated": False, "parse_error": "", "salvaged": {}}
            if length_finish and not split_recovered:
                # finish_reason=length 即使 JSON 语法闭合也代表输出被截断；拆分未完整恢复时不得误标完整。
                parse_meta["truncated"] = True
        except Exception as exc:
            if _is_timeout(exc):
                timeouts += 1
            reason = type(exc).__name__
            if not result["skip_reason"]:
                result["skip_reason"] = reason
            result["chunk_failures"].append({
                "chunk": index, "page": page_no, "reason": reason,
                **_call_observability(model, ""),
            })
            continue
        if parse_meta.get("truncated"):
            result["truncated_chunks"] += 1
            failure_observability = dict(observability)
            if split_observability:
                failure_observability["split_finish_reasons"] = [item.get("finish_reason") or "" for item in split_observability]
                failure_observability["split_completion_tokens"] = [item.get("completion_tokens") for item in split_observability]
            result["chunk_failures"].append({
                "chunk": index, "page": page_no,
                "reason": "json_truncated_recovered" if payload else "json_truncated",
                **failure_observability,
            })
        if not payload:
            result["parse_failed_chunks"] += 1
            if not parse_meta.get("truncated"):
                result["chunk_failures"].append({
                    "chunk": index, "page": page_no,
                    "reason": parse_meta.get("parse_error") or "json_parse_failed",
                    **observability,
                })
            continue
        payload, scoring_rejected = _verify_main_scoring_payload(payload, pages)
        result["technical_scoring_count"] += sum(
            1 for item in payload.get("scoring") or []
            if isinstance(item, dict) and str(item.get("volume") or "") == "technical"
        )
        for rejected in scoring_rejected:
            result["scoring_rejected"].append({"chunk": index, "page": page_no, **rejected})
        result["pages_read"] += 1
        for key in ("what", "period", "warranty", "sla", "on_site", "team"):
            value = str(payload.get(key) or "").strip()
            if value and not result[key]:
                result[key] = value
        who_value = str(payload.get("who") or "").strip()
        if who_value and who_value not in result["who_candidates"]:
            result["who_candidates"].append(who_value)
        agency_value = str(payload.get("agency") or "").strip()
        if agency_value and not result["agency"]:
            result["agency"] = agency_value
        # who 保留为首个不命中强代理特征的候选（代理特征候选留给 tender_identity 复核排除）。
        if who_value and not result["who"]:
            from icg.domain.tender_identity import AGENCY_STRONG
            if not AGENCY_STRONG.search(who_value):
                result["who"] = who_value
        for model_name in payload.get("models") or []:
            clean_model = str(model_name or "").strip()
            if clean_model and clean_model not in result["models"]:
                result["models"].append(clean_model)
        for title in payload.get("format_order") or []:
            name = str(title or "").strip()
            if name and name not in result["format_order"]:
                result["format_order"].append(name)
        for item in _payload_items(payload):
            text = str(item.get("text") or "").strip()
            score_item_name = str(item.get("score_item") or "").strip()
            quote = str(item.get("quote") or text).strip()
            exact_page = resolve_quote_page(pages, quote, page_no, item.get("page"))
            if str(item.get("kind") or "") == "scoring" and score_item_name:
                compact_text = __import__("re").sub(r"\s+", "", text)
                if compact_text.startswith("的"):
                    text = score_item_name
                    item = {**item, "text": text}
                score_key = (score_item_name, str(item.get("score") or ("point:" + text)), item.get("volume"), exact_page, re.sub(r"\s+", "", quote))
                if score_key in seen_scoring_keys:
                    continue
                seen_scoring_keys.add(score_key)
            quote = str(item.get("quote") or text).strip()
            if not text:
                continue
            key = _matter_key(text)
            if not key:
                continue
            existing = None
            for candidate in seen.values():
                old = _matter_key(str(candidate.get("text") or ""))
                if candidate.get("kind") == item.get("kind") == "scoring":
                    same_source = (candidate.get("page") == exact_page
                                   and candidate.get("volume") == item.get("volume")
                                   and re.sub(r"\s+", "", str(candidate.get("quote") or "")) == re.sub(r"\s+", "", quote))
                    if not same_source:
                        continue
                    # A point and its own scored representative with the
                    # same matter text are one obligation; peers with
                    # distinct scoring spans must remain separate.
                    if candidate.get("score") != item.get("score") and not (
                        key == old and candidate.get("score_item") == item.get("score_item")
                        and (candidate.get("score_point") or item.get("score_point"))
                    ):
                        continue
                if key == old:
                    if _cross_score_item_conflict(candidate, item):
                        continue
                    existing = candidate
                    break
                if not _same(key, old):
                    continue
                candidate_is_point = candidate.get("score_point") is True
                item_is_point = item.get("score_point") is True
                candidate_is_representative = candidate.get("kind") == "scoring" and candidate.get("score") not in (None, "") and not candidate_is_point
                item_is_representative = item.get("kind") == "scoring" and item.get("score") not in (None, "") and not item_is_point
                if (candidate_is_point and item_is_representative) or (item_is_point and candidate_is_representative):
                    continue
                existing = candidate
                break
            if existing is not None:
                _merge_duplicate(existing, item, result, page=exact_page, quote=quote)
                continue
            role = str(item.get("role") or "response_mount").strip()
            if role not in ("response_mount", "rejection_constraint"):
                role = "response_mount"
            kind = str(item.get("kind") or "scoring").strip()
            if kind not in ("scoring", "spec"):
                kind = "scoring"
            exact_page = resolve_quote_page(pages, quote, page_no, item.get("page"))
            entry = {
                "text": text[:80],
                "quote": quote[:400],
                "page": exact_page,
                "kind": kind,
                "role": role,
            }
            entry.update({key: item[key] for key in EXTRA_KEYS if item.get(key) not in (None, "")})
            if _valid_score(entry.get("score")):
                entry["score_point"] = False
            result["items"].append(entry)
            seen[(key, len(result["items"]))] = entry
            if not (role == "response_mount" and kind == "scoring" and item.get("score") in (None, "")):
                result[LIST_OF_ROLE[(role, kind)]] += 1
    result["timeout_count"] = timeouts
    result["extract_degraded"] = bool((total > 0 and timeouts * 2 > total) or result["truncated_chunks"] or result["parse_failed_chunks"])
    if not result["who"] and result["who_candidates"]:
        # 全部候选均命中强代理特征时仍兜底回填首个候选（旧消费者兼容）；
        # 客户名落定由 tender_identity 角色锚定裁决，不采用此值。
        result["who"] = result["who_candidates"][0]
    if not result["items"] and not result["skip_reason"]:
        result["skip_reason"] = "model returned no items"
    return result


def clauses_from_model(payload: dict[str, Any]) -> list[TechnicalClause]:
    found: list[TechnicalClause] = []
    for item in payload.get("items") or []:
        extra = {key: item[key] for key in EXTRA_KEYS if item.get(key) not in (None, "")}
        if _valid_score(extra.get("score")):
            extra["score_point"] = False
        found.append(TechnicalClause(
            text=item["text"],
            page=int(item.get("page") or 1),
            quote=item.get("quote") or item["text"],
            kind=item.get("kind") or "scoring",
            extract_source="model",
            role=item.get("role") or "response_mount",
            extra=extra,
            sources=list(item.get("sources") or []),
        ))
    return found


def miss_patch(regex_clauses: list[TechnicalClause], model_clauses: list[TechnicalClause]) -> list[TechnicalClause]:
    """正则只补模型没抽到的要点，不覆盖模型主路径。"""
    source_points: dict[tuple[int, str], set[str]] = {}
    for clause in regex_clauses:
        anchor = (clause.page, _matter_key(clause.quote))
        source_points.setdefault(anchor, set()).add(_matter_key(clause.text))

    patched: list[TechnicalClause] = []
    for clause in regex_clauses:
        key = _matter_key(clause.text)
        anchor = (clause.page, _matter_key(clause.quote))
        shared_source = len(source_points[anchor]) > 1
        candidates = [
            item for item in model_clauses
            if item.role == clause.role
            and (
                item.kind == clause.kind
                or (clause.kind == "spec" and item.kind == "scoring")
            )
            and (
                _same(key, _matter_key(item.text))
                or (not shared_source and item.page == clause.page
                    and _same(_matter_key(item.quote), anchor[1]))
            )
        ]
        if len(candidates) == 1:
            target = candidates[0]
            for source in clause.sources:
                if source not in target.sources:
                    target.sources.append(source)
            continue
        clause.extract_source = "regex_patch"
        patched.append(clause)
    return patched


def _meaningful(value: Any) -> bool:
    text = str(value or "").strip()
    if not text:
        return False
    if re.match(r"^(?:无|未|没有|暂无|不涉及|未提及|未明确|无明确)", text):
        return False
    return not re.search(r"(?:无|未)[^。；，,]{0,12}(?:原文|要求|规定|信息)", text)


def _replace_placeholder(target: dict, key: str, value: Any) -> None:
    new = str(value or "").strip()
    old = str(target.get(key) or "").strip()
    if _meaningful(new) and (not old or not _meaningful(old)):
        target[key] = new


def absorb_model_facts(workflow: dict, payload: dict[str, Any]) -> None:
    facts = workflow.setdefault("technical_facts", {})
    promises = workflow.setdefault("technical_promises", {})
    if payload.get("who_candidates") or payload.get("who"):
        # ISSUE-076：模型 who 不再直写客户名——公告首页先出现代理机构时旧逻辑会把代理误锁为业主。
        # 候选清单交由 tender_identity 角色锚定裁决后写入 technical_identity，事实表从那里取。
        candidates = list(payload.get("who_candidates") or []) or [payload.get("who")]
        existing = list(facts.get("客户名候选") or [])
        for value in candidates:
            clean = str(value or "").strip()
            if clean and clean not in existing:
                existing.append(clean)
        if existing:
            facts["客户名候选"] = existing
    if payload.get("agency"):
        _replace_placeholder(facts, "代理机构候选", payload["agency"])
    if payload.get("what"):
        _replace_placeholder(facts, "项目理解", payload["what"])
    if payload.get("period"):
        _replace_placeholder(facts, "服务期", payload["period"])
    if payload.get("warranty"):
        _replace_placeholder(facts, "质保期", payload["warranty"])
    if payload.get("sla"):
        value = str(payload["sla"]).strip()
        # ISSUE-083 PR-2 S6：模型自由文本只作 SLA 候选，评分表行（如「服务方案 10 分」）
        # 绝不写入事实口径；取值顺序由 fact_sheet 按 sla_slots→账本→人工→候选裁决。
        try:
            from icg.domain.technical_fact_sheet import is_scoring_row_text
            scoring_row = is_scoring_row_text(value)
        except Exception:
            scoring_row = False
        if not scoring_row:
            _replace_placeholder(promises, "响应时限", value)
            _replace_placeholder(facts, "响应时限", value)
        else:
            audit = workflow.setdefault("fact_source_audit", [])
            audit.append({"kind": "scoring_row", "field": "响应时限", "text": value[:80]})
    if payload.get("on_site"):
        _replace_placeholder(facts, "驻场要求", payload["on_site"])
    if payload.get("team"):
        _replace_placeholder(facts, "团队要求", payload["team"])
    if payload.get("models"):
        models = list(facts.get("目标型号") or [])
        for name in payload.get("models") or []:
            clean = str(name or "").strip()
            if clean and clean not in models:
                models.append(clean)
        if models:
            facts["目标型号"] = models
    sidecar = workflow.setdefault("technical_sidecars", {"format_lines": [], "rejection_lines": []})
    order = sidecar.setdefault("format_lines", [])
    for title in payload.get("format_order") or []:
        line = str(title).strip()
        if line and line not in order:
            order.append(line)
    previous = workflow.get("technical_extract_model") or {}
    timeout_count = int(previous.get("timeout_count") or 0) + int(payload.get("timeout_count") or 0)
    chunks_attempted = int(previous.get("chunks_attempted") or 0) + int(payload.get("chunks_attempted") or 0)
    pages_read = int(previous.get("pages_read") or 0) + int(payload.get("pages_read") or 0)
    windows_attempted = int(previous.get("extract_windows_attempted") or 0) + int(payload.get("extract_windows_attempted") or payload.get("chunks_attempted") or 0)
    physical_pages = max(int(previous.get("extract_physical_pages") or 0), int(payload.get("extract_physical_pages") or 0))
    degraded = bool(previous.get("extract_degraded")) or bool(payload.get("extract_degraded"))
    if chunks_attempted and timeout_count * 2 > chunks_attempted:
        degraded = True
    truncated_chunks = int(previous.get("truncated_chunks") or 0) + int(payload.get("truncated_chunks") or 0)
    parse_failed_chunks = int(previous.get("parse_failed_chunks") or 0) + int(payload.get("parse_failed_chunks") or 0)
    if truncated_chunks or parse_failed_chunks:
        degraded = True
    workflow["technical_extract_model"] = {
        "used": bool(payload.get("items")) or bool(previous.get("used")),
        "pages_read": pages_read,
        "extract_windows_attempted": windows_attempted,
        "extract_physical_pages": physical_pages,
        "skip_reason": payload.get("skip_reason") or previous.get("skip_reason") or "",
        "item_count": int(previous.get("item_count") or 0) + len(payload.get("items") or []),
        **{
            key: int(previous.get(key) or 0) + int(payload.get(key) or 0)
            for key in ("requirement_count", "scoring_count", "technical_scoring_count", "rejection_count")
        },
        "timeout_count": timeout_count,
        "chunks_attempted": chunks_attempted,
        "truncated_chunks": truncated_chunks,
        "parse_failed_chunks": parse_failed_chunks,
        "chunk_failures": (list(previous.get("chunk_failures") or []) + list(payload.get("chunk_failures") or []))[-80:],
        "scoring_rejected": (list(previous.get("scoring_rejected") or []) + list(payload.get("scoring_rejected") or []))[-80:],
        "extract_degraded": degraded,
    }
    workflow["extract_degraded"] = degraded
    workflow["extract_timeout_count"] = timeout_count
