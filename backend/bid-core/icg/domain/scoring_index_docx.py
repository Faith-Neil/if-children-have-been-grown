# 为什么有这个文件：在 Word 目录后合成卷首《评标索引表》（ISSUE-084 PR-3）。
# 它解决什么问题：评委纸质翻评时无法把评分项快速定位到本标章节；这里按评分项 volume/response_mode
# 生成技术分册实时章号超链接、PAGEREF 动态页码、混合项双链标注与商务/价格分册指引。

from __future__ import annotations

import re
from typing import Any
from xml.sax.saxutils import escape

from icg.infra.docx_style import DEFAULT_DOCX_STYLE, DocxStyle, _run, section_bookmark_name


def _get(value: Any, key: str, default: Any = None) -> Any:
    if isinstance(value, dict):
        return value.get(key, default)
    return getattr(value, key, default)


def scoring_items(workflow: dict) -> list[dict]:
    """卷首索引消费的全量评分清单：技术叙述项取 digest（保留 S 编号映射），
    商务/价格项从技术矩阵现状补齐——它们不进技术目录挂载，但必须给评委分册指引。"""
    digest = (workflow or {}).get("tender_digest") or {}
    items = [item for item in (digest.get("scoring") or []) if isinstance(item, dict)]
    if "scoring_catalog" in (workflow or {}) and isinstance(workflow.get("scoring_catalog"), list):
        # Catalog is the all-volume source ledger, including rows intentionally
        # absent from technical narrative. Keep the digest's section-mapping
        # identity and points only when exact source/digest identity is proven.
        by_source = {str(item.get("source_span_id")): item for item in items if item.get("source_span_id")}
        by_digest = {str(item.get("id")): item for item in items if item.get("id")}
        out = []
        for row in workflow["scoring_catalog"]:
            if not isinstance(row, dict) or row.get("score") in (None, ""):
                continue
            match = by_source.get(str(row.get("id") or "")) or by_digest.get(str(row.get("digest_id") or ""))
            merged = {**(match or {}), **row}
            if match:
                merged["id"] = match["id"]
                merged["points"] = list(match.get("points") or [])
                merged["requirement_ids"] = list(dict.fromkeys([
                    *(row.get("requirement_ids") or []), *_requirement_ids(match),
                ]))
            out.append(merged)
        return out
    if not items:
        items = [item for item in ((workflow or {}).get("scoring_rows") or (workflow or {}).get("scoring") or []) if isinstance(item, dict)]
    from icg.domain.scoring_table import scoring_item_key as _item_key
    seen = {
        (str(item.get("volume") or item.get("scoring_volume") or ""), _item_key(str(item.get("item") or item.get("score_item") or "")), str(item.get("score") or ""))
        for item in items
    }
    files = (workflow or {}).get("files") if isinstance((workflow or {}).get("files"), dict) else {}
    from icg.domain.scoring_table import infer_response_mode, scoring_item_key
    from icg.domain.technical_digest import scoring_volume_for_row
    supplemental: list[dict] = []
    for row in ((workflow or {}).get("requirements") or {}).values():
        if not isinstance(row, dict) or row.get("status") == "rejected" or row.get("merged_into"):
            continue
        if row.get("section_kind") != "scoring" and not row.get("score_item"):
            continue
        source_file = str((row.get("source") or {}).get("file_id") or row.get("file_id") or "")
        if source_file and isinstance(files.get(source_file), dict) and files[source_file].get("superseded_by"):
            continue
        name = str(row.get("score_item") or "").strip()
        if not name:
            continue
        volume = scoring_volume_for_row(row)
        if volume == "technical":
            continue  # 技术项必须由 digest 提供 S 编号与子项映射，不能用矩阵行替代。
        # 规范项名键去重：矩阵行的拼接格变体与 digest 干净项名归一键，索引表绝不重复出项。
        key = (volume, scoring_item_key(name), str(row.get("score") or ""))
        if key in seen:
            continue
        seen.add(key)
        mode = str(row.get("response_mode") or "") or infer_response_mode(
            name, str(row.get("criteria") or ""), volume,
        )
        supplemental.append({
            "id": str(row.get("digest_id") or row.get("id") or ""),
            "item": name, "score": row.get("score"), "criteria": str(row.get("criteria") or ""),
            "volume": volume, "response_mode": mode,
        })
    return items + supplemental


def has_scoring_index_entries(workflow: dict) -> bool:
    return bool(scoring_items(workflow))


def _norm_scoring_id(value: Any) -> str:
    return re.sub(r"[^0-9A-Za-z]", "", str(value or "").upper())


def _point_ids(item: dict) -> list[str]:
    return [str(point.get("id") or "") for point in (item.get("points") or []) if isinstance(point, dict) and str(point.get("id") or "").strip()]


def _sub_items(item: dict) -> list[dict]:
    return [sub for sub in (item.get("sub_items") or []) if isinstance(sub, dict)]


def _sub_item_ids(item: dict) -> list[str]:
    group_id = str(item.get("id") or item.get("scoring_item_id") or "")
    ids: list[str] = []
    for sub in _sub_items(item):
        explicit = str(sub.get("id") or sub.get("scoring_item_id") or "").strip()
        if explicit:
            ids.append(explicit)
            continue
        sub_id = str(sub.get("sub_id") or "").strip()
        if group_id and sub_id:
            ids.append(f"{group_id}.{sub_id}")
    return ids


def _requirement_ids(item: dict) -> set[str]:
    ids = {str(point.get("requirement_id") or "") for point in (item.get("points") or []) if isinstance(point, dict)}
    ids.update(str(value) for value in (item.get("requirement_ids") or []) if str(value or "").strip())
    for sub in _sub_items(item):
        ids.update(str(value) for value in (sub.get("requirement_ids") or []) if str(value or "").strip())
        ids.update(str(point.get("requirement_id") or "") for point in (sub.get("points") or []) if isinstance(point, dict))
    ids.discard("")
    return ids


def _heading_requirements(heading: dict) -> set[str]:
    ids = {str(value) for value in (heading.get("requirement_ids") or []) if str(value or "").strip()}
    if heading.get("requirement_id"):
        ids.add(str(heading.get("requirement_id")))
    return ids


def _heading_matches(item: dict, outline: dict) -> list[dict]:
    group_norm = _norm_scoring_id(item.get("id") or item.get("scoring_item_id"))
    sub_aliases = {_norm_scoring_id(value) for value in _sub_item_ids(item)}
    point_aliases = {_norm_scoring_id(value) for value in _point_ids(item)}
    aliases = {group_norm} | sub_aliases | point_aliases
    aliases.discard("")
    wanted_requirements = _requirement_ids(item)
    headings = list((outline or {}).get("headings") or [])
    matches: list[dict] = []
    leaf_matches: list[dict] = []
    ancestry: list[dict] = []
    for index, heading in enumerate(headings):
        level = int(heading.get("level") or 1)
        while len(ancestry) >= level:
            ancestry.pop()
        parent = ancestry[-1] if ancestry else {}
        parent_group = _norm_scoring_id(parent.get("scoring_item_id"))
        ancestry.append(heading)
        if not str(heading.get("number") or "").strip():
            continue
        scoring_id = _norm_scoring_id(heading.get("scoring_item_id"))
        direct = False
        if scoring_id and scoring_id in aliases:
            # 子项局部号（"1"/"2"）跨评分组可能重号；全限定 S-01.1 或父章属于本组时才认直接映射。
            qualified = bool(group_norm and scoring_id.startswith(group_norm) and scoring_id != group_norm)
            direct = scoring_id not in sub_aliases or scoring_id == group_norm or qualified or parent_group == group_norm
        shared = bool(wanted_requirements and _heading_requirements(heading) & wanted_requirements)
        if not (direct or shared):
            continue
        matches.append(heading)
        is_leaf = index + 1 >= len(headings) or int(headings[index + 1].get("level") or 1) <= level
        if is_leaf:
            leaf_matches.append(heading)
    return leaf_matches or matches


def _mode_and_volume(item: dict) -> tuple[str, str]:
    volume = str(item.get("volume") or item.get("scoring_volume") or "").strip()
    mode = str(item.get("response_mode") or "").strip()
    if volume not in {"technical", "business", "price"} or mode not in {"narrative", "evidentiary", "hybrid"}:
        from icg.domain.scoring_table import infer_response_mode, scoring_volume
        inferred_volume = scoring_volume(
            str(item.get("item") or item.get("score_item") or ""),
            str(item.get("criteria") or ""),
            str(item.get("category") or ""),
            str(item.get("quote") or ""),
        )
        volume = volume if volume in {"technical", "business", "price"} else inferred_volume
        mode = mode if mode in {"narrative", "evidentiary", "hybrid"} else infer_response_mode(
            str(item.get("item") or item.get("score_item") or ""), str(item.get("criteria") or ""), volume)
    return mode, volume


def _score_text(value: Any) -> str:
    if value in (None, ""):
        return ""
    try:
        number = float(value)
        text = str(int(number)) if number.is_integer() else f"{number:g}"
    except (TypeError, ValueError):
        text = str(value)
    return text if text.endswith("分") else text + "分"


def _matching_sub_item(item: dict, heading: dict) -> dict | None:
    heading_id = _norm_scoring_id(heading.get("scoring_item_id"))
    if not heading_id:
        return None
    for sub in _sub_items(item):
        candidates = {
            _norm_scoring_id(sub.get("id")),
            _norm_scoring_id(sub.get("scoring_item_id")),
            _norm_scoring_id(sub.get("sub_id")),
            _norm_scoring_id(f"{item.get('id')}.{sub.get('sub_id')}"),
        }
        if heading_id in candidates:
            return sub
    return None


def _sub_title(item: dict, heading: dict) -> str:
    sub = _matching_sub_item(item, heading)
    if sub is not None:
        return str(sub.get("title") or "").strip()
    heading_id = _norm_scoring_id(heading.get("scoring_item_id"))
    for point in (item.get("points") or []):
        if isinstance(point, dict) and heading_id == _norm_scoring_id(point.get("id")):
            return str(point.get("text") or "").strip()[:32]
    return ""


def _row_score(item: dict, heading: dict) -> str:
    sub = _matching_sub_item(item, heading)
    if sub is not None and sub.get("score") not in (None, ""):
        return _score_text(sub.get("score"))
    return _score_text(item.get("score"))


def _has_explicit_sub_score(item: dict, heading: dict) -> bool:
    sub = _matching_sub_item(item, heading)
    return sub is not None and sub.get("score") not in (None, "")


def outline_available_anchors(outline: dict | None) -> set[str]:
    """已确认目录在正文中可稳定生成的 `_Sec_*` 书签集合；四级标题可引用但不进 TOC。"""
    anchors: set[str] = set()
    for heading in ((outline or {}).get("headings") or []):
        number = str(heading.get("number") or "").strip()
        try:
            level = int(heading.get("level") or 1)
        except (TypeError, ValueError):
            level = 1
        if number and level <= 4:
            anchor = section_bookmark_name(number)
            if anchor:
                anchors.add(anchor)
    return anchors


def index_row_plan(workflow: dict, outline: dict) -> list[dict[str, Any]]:
    """把评分清单展开为卷首索引行；测试与 XML 渲染共用同一确定性映射。"""
    plan: list[dict[str, Any]] = []
    for item in scoring_items(workflow):
        mode, volume = _mode_and_volume(item)
        item_name = str(item.get("item") or item.get("score_item") or "评分项").strip() or "评分项"
        matches = _heading_matches(item, outline or {}) if volume == "technical" else []
        if volume == "technical" and mode in {"narrative", "hybrid"} and matches:
            explicitly_scored = [heading for heading in matches if _has_explicit_sub_score(item, heading)]
            if len(matches) > 1 and not explicitly_scored:
                first = matches[0]
                plan.append({
                    "item": item_name, "score": _score_text(item.get("score")), "volume": volume,
                    "response_mode": mode, "heading": first, "headings": matches,
                    "number": str(first.get("number") or "").strip(),
                    "title": str(first.get("title") or "").strip(),
                })
                continue
            for heading in matches:
                extra = _sub_title(item, heading)
                label = item_name + (f"／{extra}" if extra and extra not in item_name else "")
                plan.append({
                    "item": label, "score": _row_score(item, heading), "volume": volume,
                    "response_mode": mode, "heading": heading,
                    "number": str(heading.get("number") or "").strip(),
                    "title": str(heading.get("title") or "").strip(),
                })
            continue
        plan.append({
            "item": item_name, "score": _score_text(item.get("score")), "volume": volume,
            "response_mode": mode, "heading": None, "number": "", "title": "",
        })
    return plan


def _fonts(style: DocxStyle) -> tuple[Any, float]:
    return style.table_font, style.table_pt


def _pageref(anchor: str, style: DocxStyle) -> str:
    font, pt = _fonts(style)
    return (f'<w:r><w:rPr></w:rPr><w:fldChar w:fldCharType="begin"/></w:r>'
            f'<w:r><w:rPr></w:rPr><w:instrText xml:space="preserve"> PAGEREF {escape(anchor)} \\h </w:instrText></w:r>'
            '<w:r><w:fldChar w:fldCharType="separate"/></w:r>'
            + _run("", font, pt) +
            '<w:r><w:fldChar w:fldCharType="end"/></w:r>')


def _hyperlink(anchor: str, text: str, style: DocxStyle) -> str:
    font, pt = _fonts(style)
    return (f'<w:hyperlink w:anchor="{escape(anchor)}" w:history="1">'
            + _run(text, font, pt) + '</w:hyperlink>')


def _cell(xml: str, width: int = 2400) -> str:
    return f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/></w:tcPr><w:p>{xml}</w:p></w:tc>'


def _text_cell(text: str, style: DocxStyle, *, bold: bool = False, width: int = 2400) -> str:
    font, pt = _fonts(style)
    return _cell(_run(text, font, pt, bold=bold), width)


def _row_headings(row: dict) -> list[dict]:
    headings = [heading for heading in (row.get("headings") or []) if isinstance(heading, dict)]
    if headings:
        return headings
    if row.get("number"):
        return [{"number": row.get("number"), "title": row.get("title") or ""}]
    return []


def _join_xml(parts: list[str], separator: str) -> str:
    return separator.join(part for part in parts if part)


def _location_xml(row: dict, style: DocxStyle, available_anchors: set[str] | None = None) -> tuple[str, str]:
    """返回（对应章节列 XML、页码列 XML）；只为实际会写出的 `_Sec_*` 书签生成链接与 PAGEREF。"""
    font, pt = _fonts(style)
    volume, mode = row["volume"], row["response_mode"]
    if volume == "price":
        return _run("详见《报价文件 / 开标一览表》", font, pt), _run("详见报价文件", font, pt)
    if volume == "business" or mode == "evidentiary":
        return _run("详见《商务分册》资信及证明材料相关章节", font, pt), _run("详见商务分册", font, pt)
    headings = _row_headings(row)
    if not headings:
        return _run("详见本册相关章节", font, pt), _run("待排版更新", font, pt)

    location_parts: list[str] = []
    page_parts: list[str] = []
    for index, heading in enumerate(headings):
        number = str(heading.get("number") or "").strip()
        title = str(heading.get("title") or "").strip()
        anchor = section_bookmark_name(number) if number else ""
        chapter_text = f"第 {number} 节 {title}".strip()
        linkable = bool(anchor and (available_anchors is None or anchor in available_anchors))
        if mode == "hybrid" and index == 0:
            chapter_text = "技术方案详见本册" + chapter_text
        if linkable:
            location_parts.append(_hyperlink(anchor, chapter_text, style))
            page_parts.append(_pageref(anchor, style))
        else:
            location_parts.append(_run(chapter_text, font, pt))
            page_parts.append(_run("待排版更新", font, pt))
    separator = _run("；", font, pt)
    page_separator = _run(" / ", font, pt)
    location = _join_xml(location_parts, separator)
    page = _join_xml(page_parts, page_separator)
    if mode == "hybrid":
        location += _run("；客观业绩/证书原件详见《商务分册》对应证明材料节", font, pt)
        page += _run(" / 商务分册", font, pt)
    return location, page


def _resolve_style(style: DocxStyle | dict | None) -> DocxStyle:
    if isinstance(style, DocxStyle):
        return style
    if isinstance(style, dict):
        from icg.infra.docx_template import style_from_dict
        return style_from_dict(style) or DEFAULT_DOCX_STYLE
    return DEFAULT_DOCX_STYLE


def build_scoring_index_xml(workflow: dict, outline: dict | None, *, style: DocxStyle | dict | None = None,
                            available_anchors: set[str] | None = None) -> str:
    """生成插入目录后、正文第一章前的卷首《评标索引表》XML；无评分清单时返回空串。"""
    rows = index_row_plan(workflow, outline or {})
    if not rows:
        return ""
    if available_anchors is None:
        available_anchors = outline_available_anchors(outline)
    chosen = _resolve_style(style)
    font, pt = chosen.table_font, chosen.table_pt
    borders = "".join(f'<w:{edge} w:val="single" w:sz="4" w:color="777777"/>'
                      for edge in ("top", "left", "bottom", "right", "insideH", "insideV"))
    xml = (
        '<w:p><w:pPr><w:pageBreakBefore/><w:spacing w:before="120" w:after="180"/><w:jc w:val="center"/></w:pPr>'
        + _run("评标索引表", chosen.h2_font, chosen.h2_pt, bold=True) + '</w:p>'
        '<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/><w:tblBorders>' + borders + '</w:tblBorders></w:tblPr>'
        '<w:tblGrid><w:gridCol w:w="2300"/><w:gridCol w:w="800"/><w:gridCol w:w="4200"/><w:gridCol w:w="1400"/></w:tblGrid>'
    )
    headers = ("评分项", "分值", "对应章节", "页码")
    widths = (2300, 800, 4200, 1400)
    xml += '<w:tr><w:trPr><w:tblHeader/></w:trPr>' + "".join(
        _text_cell(text, chosen, bold=True, width=width) for text, width in zip(headers, widths)) + '</w:tr>'
    for row in rows:
        location, page = _location_xml(row, chosen, available_anchors)
        xml += '<w:tr>'
        xml += _text_cell(str(row.get("item") or ""), chosen, width=2300)
        xml += _text_cell(str(row.get("score") or ""), chosen, width=800)
        xml += _cell(location, 4200)
        xml += _cell(page, 1400)
        xml += '</w:tr>'
    xml += '</w:tbl>'
    xml += '<w:p><w:pPr><w:spacing w:before="0" w:after="0"/></w:pPr><w:r><w:br w:type="page"/></w:r></w:p>'
    return xml


def scoring_index_xml(workflow: dict, outline: dict | None, *, style: DocxStyle | dict | None = None) -> str:
    """兼容语义化别名；与 build_scoring_index_xml 同一实现。"""
    return build_scoring_index_xml(workflow, outline, style=style)
