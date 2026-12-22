# 为什么有这个文件：导出 .docx 落盘前的结构质量门禁（ISSUE-084 PR-3）。
# 它解决什么问题：坏包、章节标题丢失/跳号、表格超长裸占位符、内部锚点泄露曾在字节生成后才暴露；
# 这里在原子转正前重新打开 Zip 与 word/document.xml 硬核验，并对中文叙述区孤立拉丁词
# 按四层白名单产出精准审计提示（提示不阻断导出）。

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile, ZipFile

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_HEADING_STYLE = re.compile(r"^Heading([1-4])$")
_NUMBERED_HEADING = re.compile(r"^\s*(\d+(?:\.\d+)*)\s+")
_LATIN_TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9_$\-./]*")
_CJK = re.compile(r"[\u4e00-\u9fff]")
_PLACEHOLDER = re.compile(r"\[[^\]\n]*(?:占位符|待补|待填|TODO|FIXME)[^\]\n]*\]", re.IGNORECASE)
_INTERNAL_MARKERS = ("[[ref:", "[标:", "[片:", "[证:", "[标：", "[片：", "[证：")


def _raise_qa(errors: list[str]) -> None:
    from icg.domain.export_batch import ExportRenderError
    detail = "；".join(dict.fromkeys(errors))
    structural = any(str(item).startswith("章节") for item in errors)
    base = "导出结构 QA 未通过：章节标题缺失或编号跳号" if structural else "导出结构 QA 未通过：导出内容残留内部标记或占位符"
    suffix = f"（{detail}）" if detail else ""
    raise ExportRenderError("technical", base + suffix)


def _text(node: ET.Element) -> str:
    return "".join(item.text or "" for item in node.iter(W + "t"))


def _document_root(docx_bytes: bytes) -> tuple[ET.Element, str]:
    try:
        with ZipFile(BytesIO(docx_bytes)) as archive:
            bad = archive.testzip()
            if bad:
                _raise_qa([f"Word 包内文件损坏：{bad}"])
            raw = archive.read("word/document.xml")
    except BadZipFile:
        _raise_qa(["Word 文件不是完整合法的 docx 包"])
    except KeyError:
        _raise_qa(["Word 包缺少 word/document.xml"])
    try:
        return ET.fromstring(raw), raw.decode("utf-8", errors="replace")
    except ET.ParseError:
        _raise_qa(["word/document.xml 不是合法 XML"])


def _headings(root: ET.Element) -> list[dict]:
    out: list[dict] = []
    for paragraph in root.iter(W + "p"):
        style = paragraph.find(f"{W}pPr/{W}pStyle")
        if style is None:
            continue
        match = _HEADING_STYLE.match(str(style.get(W + "val") or ""))
        if not match:
            continue
        text = re.sub(r"\s+", " ", _text(paragraph)).strip()
        if text:
            out.append({"level": int(match.group(1)), "text": text})
    return out


def _norm_heading(text: str) -> str:
    return re.sub(r"[\s*`_#]+", "", str(text or "")).strip()


def _expected_headings(outline: dict | None) -> list[str]:
    expected: list[str] = []
    for heading in ((outline or {}).get("headings") or []):
        number = str(heading.get("number") or "").strip()
        title = str(heading.get("title") or "").strip()
        if not title:
            continue
        expected.append(_norm_heading(f"{number} {title}" if number else title))
    return [item for item in expected if item]


def _check_expected_headings(headings: list[dict], outline: dict | None) -> list[str]:
    expected = _expected_headings(outline)
    if not expected:
        return []
    actual = [_norm_heading(item["text"]) for item in headings]
    # 兼容历史手工分册：整册没有任何编号标题时，不能把后来生成的技术目录反向硬套到旧正文；
    # 只要文档已进入编号标题结构，确认目录的每个正式章节就必须按序出现。
    if not any(_NUMBERED_HEADING.match(item["text"]) for item in headings):
        return []
    missing: list[str] = []
    cursor = 0
    for want in expected:
        hit = -1
        for index in range(cursor, len(actual)):
            if actual[index] == want:
                hit = index
                break
        if hit < 0:
            missing.append(want)
        else:
            cursor = hit + 1
    if missing:
        return ["章节标题缺失或顺序不一致：" + "、".join(missing[:8])]
    return []


def _check_numbering(headings: list[dict]) -> list[str]:
    """校验全书编号标题是同父级从 1 连续递增的先序树；捕获跳号、重复与跨级悬空。"""
    errors: list[str] = []
    next_child: dict[tuple[int, ...], int] = {(): 1}
    active: list[int] = []
    seen: set[str] = set()
    for item in headings:
        match = _NUMBERED_HEADING.match(item["text"])
        if not match:
            continue
        number = match.group(1)
        parts = [int(part) for part in number.split(".")]
        parent = tuple(parts[:-1])
        if number in seen:
            errors.append(f"章节编号重复：{number}")
            continue
        if len(parts) > 1:
            if len(active) < len(parent) or active[:len(parent)] != list(parent):
                errors.append(f"章节编号跨级悬空或顺序倒挂：{number}")
                continue
        leaf = parts[-1]
        expected = next_child.get(parent, 1)
        if leaf != expected:
            if leaf > expected:
                errors.append(f"章节编号跳号：{number}（应为 {'.'.join(str(p) for p in (*parent, expected))}）")
            else:
                errors.append(f"章节编号重复或倒序：{number}")
            continue
        next_child[parent] = leaf + 1
        next_child.setdefault(tuple(parts), 1)
        active = parts
        seen.add(number)
    return errors[:8]


def _table_cells(root: ET.Element) -> list[str]:
    return [re.sub(r"\s+", " ", _text(cell)).strip() for cell in root.iter(W + "tc")]


def _check_tables_and_markers(root: ET.Element, raw_xml: str) -> list[str]:
    errors: list[str] = []
    leaked = [marker for marker in _INTERNAL_MARKERS if marker in raw_xml]
    if leaked:
        errors.append("正文或表格残留内部锚点/引用标记：" + "、".join(leaked))
    long_placeholders: list[str] = []
    for text in _table_cells(root):
        for match in _PLACEHOLDER.finditer(text):
            token = match.group(0)
            if len(token) > 16:
                long_placeholders.append(token[:36])
    if long_placeholders:
        errors.append("表格单元格残留超长裸占位符：" + "、".join(long_placeholders[:4]))
    return errors


def _vocabulary_terms() -> set[str]:
    path = Path(__file__).resolve().parents[1] / "taxonomy" / "tech_vocab.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        data = {}
    return {str(item).lower() for item in data.get("allowed_latin_abbreviations") or [] if str(item).strip()}


def _workflow_latin_terms(workflow: dict | None) -> set[str]:
    terms: set[str] = set()
    if not workflow:
        return terms

    def collect(value) -> None:
        if isinstance(value, str):
            terms.update(match.group(0).lower() for match in _LATIN_TOKEN.finditer(value))
        elif isinstance(value, dict):
            for item in value.values():
                collect(item)
        elif isinstance(value, (list, tuple)):
            for item in value:
                collect(item)

    for record in (workflow.get("files") or {}).values():
        if isinstance(record, dict):
            collect(record.get("pages") or [])
    sheet = workflow.get("global_fact_sheet_snapshot") or workflow.get("global_fact_sheet") or {}
    if isinstance(sheet, dict):
        collect(sheet.get("target_models") or [])
    return terms


def _engineering_identifier(token: str) -> bool:
    if re.fullmatch(r"[A-Z][A-Z0-9_$]{1,60}", token):
        return True
    if "_" in token or "$" in token:
        return True
    if re.fullmatch(r"[A-Za-z]{2,}-\d[\dA-Za-z-]*", token):
        return True
    if re.fullmatch(r"[A-Z]+\d+[A-Z0-9]*", token):
        return True
    if re.fullmatch(r"[A-Z0-9]+(?:/[A-Z0-9]+)+", token):
        return True
    return bool(re.fullmatch(r"[A-Z]+-[A-Z0-9]+(?:-[A-Z0-9]+)*", token))


def isolated_latin_warnings(text: str, workflow: dict | None = None) -> list[dict]:
    """中文叙述区孤立拉丁词审计；四层白名单命中任一层即放行，仅普通小写英语残留进提示。"""
    try:
        from icg.domain.taxonomy_data import dedicated_tool_terms, product_terms_index
        product_terms = {str(key).lower() for key in product_terms_index()}
        product_terms.update(str(key).lower() for key in dedicated_tool_terms())
    except Exception:
        product_terms = set()
    abbreviations = _vocabulary_terms()
    source_terms = _workflow_latin_terms(workflow)
    warnings: dict[str, dict] = {}
    for match in _LATIN_TOKEN.finditer(text or ""):
        token = match.group(0)
        left = (text or "")[max(0, match.start() - 16):match.start()]
        right = (text or "")[match.end():match.end() + 16]
        if not (_CJK.search(left) or _CJK.search(right)):
            continue
        lower = token.lower()
        if (_engineering_identifier(token) or lower in product_terms
                or lower in abbreviations or lower in source_terms):
            continue
        if not token.islower() or len(token) < 3:
            continue
        context = ((text or "")[max(0, match.start() - 24):match.end() + 24]).replace("\n", " ")
        entry = warnings.setdefault(lower, {"token": token, "count": 0, "context": context.strip()})
        entry["count"] += 1
    return list(warnings.values())


def verify_docx_structure(docx_bytes: bytes, outline: dict | None = None, workflow: dict | None = None) -> dict:
    """核验 docx 结构。标题/编号/占位符/内部标记违例抛 ExportRenderError；孤立拉丁词只返回审计提示。"""
    root, raw_xml = _document_root(docx_bytes)
    headings = _headings(root)
    errors: list[str] = []
    errors.extend(_check_expected_headings(headings, outline))
    errors.extend(_check_numbering(headings))
    errors.extend(_check_tables_and_markers(root, raw_xml))
    if errors:
        _raise_qa(errors)
    visible = "\n".join(_text(paragraph) for paragraph in root.iter(W + "p"))
    warnings = isolated_latin_warnings(visible, workflow)
    return {
        "ok": True,
        "heading_count": len(headings),
        "headings": [item["text"] for item in headings],
        "isolated_latin_warnings": warnings,
        "internal_marker_count": 0,
    }


def validate_docx_file(path: str | Path, *, outline: dict | None = None, workflow: dict | None = None) -> dict:
    """blob 原子落盘 validator：对磁盘 .tmp 文件重开 Zip 校验完整性，再执行结构 QA。"""
    target = Path(path)
    try:
        with ZipFile(target) as archive:
            bad = archive.testzip()
            if bad:
                _raise_qa([f"Word 包内文件损坏：{bad}"])
        data = target.read_bytes()
    except BadZipFile:
        _raise_qa(["Word 文件不是完整合法的 docx 包"])
    return verify_docx_structure(data, outline, workflow)


def docx_validator(*, outline: dict | None = None, workflow: dict | None = None, volume: str = "document"):
    """生成 infra.blob_store.put_blob 可直接接收的 validator 闭包；非阻断审计同步写入 workflow.export_qa_audit。"""
    def validate(path: str | Path) -> None:
        validate.result = validate_docx_file(path, outline=outline, workflow=workflow)
        if isinstance(workflow, dict):
            workflow.setdefault("export_qa_audit", {})[volume] = validate.result
    validate.result = None
    return validate
