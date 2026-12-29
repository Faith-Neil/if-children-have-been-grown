# 为什么有这个文件：导出时把正文里的 Markdown 转成 Word 样式（PRD v1.8 §5.9.1 规则 1、6；平台默认模板预置一至八级标题；APP-M2-T196）。
# 它解决什么问题：
# 1. “#”～“########”转成一至八级标题（一至三级进目录，四至八级只用标题样式）；
# 2. 系统生成章节（点对点应答、评审索引表、偏离表、年度服务计划表、证明材料清单）是 Markdown 表格，转成真正的 Word 表格，
#    原先导出后是一行行“| … |”文字；
# 3. “- ”“* ”“1. ”列表转成带项目符号或编号的段落；“**加粗**”转成加粗文字，其余残留的 Markdown 符号去掉；
# 4. 每个块记下它覆盖的正文行号，附件扫描件按行号插在对应块之后（表格中间的行号也排到表格之后）。

from __future__ import annotations

import re
from dataclasses import dataclass, field

_HEADING = re.compile(r"^(#{1,8})\s+(.+?)\s*#*\s*$")
_TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$")
_TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")
_BULLET = re.compile(r"^\s*[-*+]\s+(.+)$")
_ORDERED = re.compile(r"^\s*(\d{1,3})[.)、]\s+(.+)$")
_BOLD = re.compile(r"\*\*(.+?)\*\*|__(.+?)__")
_LEFTOVER = re.compile(r"(?<!\d)\*(?!\s)(.+?)(?<!\s)\*(?!\d)|`([^`]+)`")


@dataclass
class Block:
    kind: str                      # heading / para / bullet / ordered / table
    lines: tuple[int, int]         # 覆盖的正文行号（含两端）
    level: int = 0
    runs: list[tuple[str, bool]] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)
    number: str = ""
    bookmark_id: str = ""          # 正式章节稳定书签（_Sec_*），由 docx_style 写双书签
    cell_xml_runs: dict[tuple[int, int], list[tuple[str, bool]]] = field(default_factory=dict)  # 表格单元格富文本 runs

    @property
    def text(self) -> str:
        return "".join(text for text, _ in self.runs)


def runs(text: str) -> list[tuple[str, bool]]:
    """“**加粗**”拆成加粗片段；单个 * 包着的强调和 `代码` 去掉符号保留文字。`<u>` 只留给编辑台，导出时去掉标签。"""
    text = re.sub(r"</?u>", "", text, flags=re.IGNORECASE)

    def clean(fragment: str) -> str:
        # Use the same technical wildcard grammar as the export sanitizer.
        from icg.domain.export_sanitizer import _technical_wildcard
        def preserve(match: re.Match) -> str:
            if match.group(2) is not None:
                return match.group(2)
            if _technical_wildcard(fragment, match.start(), match.start() + 1) or _technical_wildcard(fragment, match.end() - 1, match.end()):
                return match.group(0)
            return match.group(1)
        return _LEFTOVER.sub(preserve, fragment)

    out, last = [], 0
    for match in _BOLD.finditer(text):
        if match.start() > last:
            out.append((clean(text[last:match.start()]), False))
        out.append((clean(match.group(1) or match.group(2)), True))
        last = match.end()
    if last < len(text):
        out.append((clean(text[last:]), False))
    return [(t, b) for t, b in out if t] or [("", False)]


_SENTENCE_PUNCT = re.compile(r"[。！？；;，,]")
_NUM_PREFIX = re.compile(r"^\d+(?:\.\d+)*[.、]?\s+")


def heading_identity(text: str) -> str:
    """目录身份比较键：忽略 Markdown/空白差异，但完整保留标题自带逗号等标点。"""
    return re.sub(r"[\s#*`_]+", "", str(text or "")).strip()


def _confirmed_keys(confirmed_headings=None) -> set[str]:
    if not confirmed_headings:
        return set()
    if isinstance(confirmed_headings, str):
        confirmed_headings = [confirmed_headings]
    return {key for key in (heading_identity(item) for item in confirmed_headings) if key}


def _demote_to_para(result: list[Block], clean_text: str, line_index: int) -> None:
    """整句式伪标题降级为正文；剥掉其携带的编号前缀，避免正文出现游离编号。"""
    body = _NUM_PREFIX.sub("", clean_text).strip() or clean_text
    result.append(Block("para", (line_index, line_index), runs=runs(body)))


def _official_heading(numbered_match: re.Match | None, level: int) -> bool:
    """确认目录生成的正式章节标题形态：`#`/`##` 且编号不超过两段（`3`、`3.2`）。

    这类标题由确认目录产出、供偏离表/追溯表引用，严禁降级与重编号；
    `###` 及以下层级或 ≥3 段编号一律视为正文内部子标题。
    """
    if not numbered_match or level > 2:
        return False
    token = numbered_match.group(0).strip("、. ")
    return token[:1].isdigit() and token.count(".") <= 1


def _append_heading_blocks(result: list[Block], level: int, text: str, line_index: int,
                           confirmed: set[str] | None = None) -> None:
    """标题进入 Word 前做确定性防污染：无编号一级标题降级加粗正文；整句式/超长/引导语伪标题降级正文。"""
    clean_text = str(text or "").strip()
    if not clean_text:
        return
    if heading_identity(clean_text) in (confirmed or set()):
        result.append(Block("heading", (line_index, line_index), level=level, runs=runs(clean_text)))
        return
    numbered_match = re.match(r"^(?:第?[一二三四五六七八九十百]+[章节部分篇]|\d+(?:\.\d+)*)[、.\s]", clean_text)
    numbered = bool(numbered_match)
    if level == 1 and not numbered and line_index > 0:
        result.append(Block("para", (line_index, line_index), runs=[(clean_text, True)]))
        return
    # 整句式伪标题（ISSUE-082）：超 24 字、含句读标点、或以「如下：」类引导语收尾的
    # 「标题」一律降级正文，绝不进 Word Heading 与目录；编号+短前缀+长正文才允许拆分。
    # 正式章节标题（# / ## 且编号 ≤2 段）仅按句读标点降级，不因超长误伤——
    # 偏离表/追溯表按确认目录编号引用。
    official = _official_heading(numbered_match, level)
    sentence_at = clean_text.find("。")
    too_long = len(clean_text) > 24 and not official
    sentence_style = bool(_SENTENCE_PUNCT.search(clean_text)) or clean_text.endswith(("：", ":"))
    if too_long or sentence_style:
        prefix = clean_text[:sentence_at].strip() if sentence_at >= 0 else ""
        rest = clean_text[sentence_at + 1:].strip() if sentence_at >= 0 else ""
        if prefix and len(prefix) <= 24 and numbered and rest and not _SENTENCE_PUNCT.search(prefix):
            result.append(Block("heading", (line_index, line_index), level=level, runs=runs(prefix)))
            result.append(Block("para", (line_index, line_index), runs=runs(rest)))
        else:
            _demote_to_para(result, clean_text, line_index)
        return
    result.append(Block("heading", (line_index, line_index), level=level, runs=runs(clean_text)))


def _cells(line: str) -> list[str]:
    inner = line.strip()
    inner = inner[1:] if inner.startswith("|") else inner
    inner = inner[:-1] if inner.endswith("|") else inner
    return [cell.strip() for cell in inner.split("|")]


def _renumber_headings(result: list[Block], confirmed: set[str] | None = None) -> None:
    """正文内部编号子标题按同一父级出现顺序连续重排，消灭伪标题降级后的跳号。

    只处理内部子标题（`###` 及以下层级，或 ≥3 段编号）；`#`/`##` 且 ≤2 段的
    确认目录正式章标题不重排——偏离表/追溯表按确认编号引用。重排某内部标题时，
    其更深下级标题的父前缀按新编号级联迁移（`3.2.2.1` 随 `3.2.2`→`3.2.1` 变为 `3.2.1.1`）。
    """
    counters: dict[str, int] = {}
    prefix_map: dict[str, str] = {}
    for block in result:
        if block.kind != "heading":
            continue
        match = re.match(r"^(\d+(?:\.\d+)*)([、.\s]\s*)(.+)$", block.text)
        if not match:
            continue
        old_number = match.group(1)
        parts = old_number.split(".")
        if heading_identity(block.text) in (confirmed or set()):
            if block.level <= 2 and len(parts) <= 2:
                counters.clear()
                prefix_map.clear()
            elif len(parts) >= 2:
                parent = ".".join(parts[:-1])
                counters[parent] = max(counters.get(parent, 0), int(parts[-1]))
            continue
        official = block.level <= 2 and len(parts) <= 2
        # 先按已生效的父级重排映射级联迁移（孙级随父级改号换前缀）
        for old_prefix in sorted(prefix_map, key=len, reverse=True):
            if old_number == old_prefix or old_number.startswith(old_prefix + "."):
                old_number = prefix_map[old_prefix] + old_number[len(old_prefix):]
                parts = old_number.split(".")
                break
        if official or len(parts) < 2:
            if official:
                counters.clear()
                prefix_map.clear()
            continue
        parent = ".".join(parts[:-1])
        counters[parent] = counters.get(parent, 0) + 1
        new_number = parent + "." + str(counters[parent])
        if new_number == match.group(1):
            continue
        prefix_map[match.group(1)] = new_number
        if block.runs:
            literal = match.group(1)
            first_text, first_bold = block.runs[0]
            if first_text.startswith(literal):
                block.runs = [(new_number + first_text[len(literal):], first_bold), *block.runs[1:]]
            elif block.text.startswith(literal):
                block.runs = [(new_number + block.text[len(literal):], False)]


def blocks(content: str, confirmed_headings=None) -> list[Block]:
    confirmed = _confirmed_keys(confirmed_headings)
    lines = [] if content == "" else content.splitlines()
    result: list[Block] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        heading = _HEADING.match(line)
        if heading:
            _append_heading_blocks(result, len(heading.group(1)), heading.group(2), index, confirmed)
            index += 1
            continue
        if _TABLE_ROW.match(line) and index + 1 < len(lines) and _TABLE_RULE.match(lines[index + 1]):
            start, rows = index, [_cells(line)]
            index += 2
            while index < len(lines) and _TABLE_ROW.match(lines[index]):
                rows.append(_cells(lines[index]))
                index += 1
            width = max(len(r) for r in rows)
            padded = [r + [""] * (width - len(r)) for r in rows]
            cell_runs = {
                (row_index, cell_index): runs(cell)
                for row_index, row in enumerate(padded)
                for cell_index, cell in enumerate(row)
                if "**" in cell or "__" in cell
            }
            result.append(Block("table", (start, index - 1), rows=padded, cell_xml_runs=cell_runs))
            continue
        bullet, ordered = _BULLET.match(line), _ORDERED.match(line)
        if bullet:
            result.append(Block("bullet", (index, index), runs=runs(bullet.group(1))))
        elif ordered:
            result.append(Block("ordered", (index, index), runs=runs(ordered.group(2)), number=ordered.group(1)))
        else:
            result.append(Block("para", (index, index), runs=runs(line)))
        index += 1
    _renumber_headings(result, confirmed)
    return result
