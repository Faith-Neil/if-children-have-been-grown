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

    @property
    def text(self) -> str:
        return "".join(text for text, _ in self.runs)


def runs(text: str) -> list[tuple[str, bool]]:
    """“**加粗**”拆成加粗片段；单个 * 包着的强调和 `代码` 去掉符号保留文字。`<u>` 只留给编辑台，导出时去掉标签。"""
    text = re.sub(r"</?u>", "", text, flags=re.IGNORECASE)

    def clean(fragment: str) -> str:
        return _LEFTOVER.sub(lambda m: m.group(1) or m.group(2), fragment)

    out, last = [], 0
    for match in _BOLD.finditer(text):
        if match.start() > last:
            out.append((clean(text[last:match.start()]), False))
        out.append((clean(match.group(1) or match.group(2)), True))
        last = match.end()
    if last < len(text):
        out.append((clean(text[last:]), False))
    return [(t, b) for t, b in out if t] or [("", False)]


def _append_heading_blocks(result: list[Block], level: int, text: str, line_index: int) -> None:
    """标题进入 Word 前做确定性防污染：无编号一级标题降级加粗正文；超长/粘连正文标题拆分或降级。"""
    clean_text = str(text or "").strip()
    if not clean_text:
        return
    numbered = bool(re.match(r"^(?:第?[一二三四五六七八九十百]+[章节部分篇]|\d+(?:\.\d+)*)[、.\s]", clean_text))
    if level == 1 and not numbered and line_index > 0:
        result.append(Block("para", (line_index, line_index), runs=[(clean_text, True)]))
        return
    sentence_at = clean_text.find("。")
    too_long = len(clean_text) > 60
    if too_long or (sentence_at >= 0 and sentence_at < len(clean_text) - 1):
        prefix = clean_text[:sentence_at].strip() if sentence_at >= 0 else ""
        rest = clean_text[sentence_at + 1:].strip() if sentence_at >= 0 else ""
        if prefix and len(prefix) <= 60 and numbered and rest:
            result.append(Block("heading", (line_index, line_index), level=level, runs=runs(prefix)))
            result.append(Block("para", (line_index, line_index), runs=runs(rest)))
        else:
            result.append(Block("para", (line_index, line_index), runs=runs(clean_text)))
        return
    result.append(Block("heading", (line_index, line_index), level=level, runs=runs(clean_text)))


def _cells(line: str) -> list[str]:
    inner = line.strip()
    inner = inner[1:] if inner.startswith("|") else inner
    inner = inner[:-1] if inner.endswith("|") else inner
    return [cell.strip() for cell in inner.split("|")]


def blocks(content: str) -> list[Block]:
    lines = [] if content == "" else content.splitlines()
    result: list[Block] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        heading = _HEADING.match(line)
        if heading:
            _append_heading_blocks(result, len(heading.group(1)), heading.group(2), index)
            index += 1
            continue
        if _TABLE_ROW.match(line) and index + 1 < len(lines) and _TABLE_RULE.match(lines[index + 1]):
            start, rows = index, [_cells(line)]
            index += 2
            while index < len(lines) and _TABLE_ROW.match(lines[index]):
                rows.append(_cells(lines[index]))
                index += 1
            width = max(len(r) for r in rows)
            result.append(Block("table", (start, index - 1), rows=[r + [""] * (width - len(r)) for r in rows]))
            continue
        bullet, ordered = _BULLET.match(line), _ORDERED.match(line)
        if bullet:
            result.append(Block("bullet", (index, index), runs=runs(bullet.group(1))))
        elif ordered:
            result.append(Block("ordered", (index, index), runs=runs(ordered.group(2)), number=ordered.group(1)))
        else:
            result.append(Block("para", (index, index), runs=runs(line)))
        index += 1
    return result
