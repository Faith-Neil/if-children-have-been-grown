# 为什么有这个文件：导出 .docx 前的确定性净化管道（export_sanitizer）。
# 它解决什么问题：
# 1. 剥离模型在正文首行重复输出的节标题（真机 24/30 节重复）；
# 2. 清除内部标记：[标:...]、[片:...]、[证:...] 引用、[medium] 风险标签、32 位十六进制文档 ID、「需要核对」核验标记；
# 3. 收敛 Markdown 残留：<br>、---、$$、孤立 **、反引号，防止源码裸露进 Word；
# 4. 在写入 docx 前对整册 markdown 做最后统一净化，与编辑台保持同一份真相源（编辑台看到什么，导出就是什么，只是更干净）。

from __future__ import annotations

import re

# 内部引用标记：[标:xxx]、[片:xxx]、[证:xxx]（允许中文冒号）
_CITATION_TOKEN = r"(?:\[\s*(?:标|片|证)\s*[:：][^\[\]\n]*\]|［\s*(?:标|片|证)\s*[:：][^［］\n]*］|【\s*(?:标|片|证)\s*[:：][^【】\n]*】)"
_CITATION = re.compile(_CITATION_TOKEN)
# 风险等级标签：[medium]、[high]、[low]（大小写不敏感）
_RISK_TAG = re.compile(r"\[(?:high|medium|low)\]", re.IGNORECASE)
# 32 位十六进制文档/chunk ID
_HEX_ID = re.compile(r"(?<![0-9a-fA-F])[0-9a-f]{32}(?![0-9a-fA-F])")
# 跨章动态锚点：导出期必须保留给 docx 超链接渲染，不能被通用 hex ID 清理截断。
_SECTION_REF_ANCHOR = re.compile(r"\[\[ref:[^\[\]\n]{1,160}\]\]")
# 核验标记行
_REVIEW_MARK = re.compile(r"^\s*需要核对\s*$")
_REVIEW_INLINE = re.compile(r"[（(【\[]\s*需要核对\s*[）)】\]]")
# Prompt 内部标签括注与中文匿名句柄：导出前必须完全清除
_INTERNAL_LABEL_PAREN = re.compile(r"[（(]\s*(?:本标切片|本标项目事实|企业资料|企业权威资料|检索切片|参考实践|同类服务参考|故障处置参考)\s*\d*\s*[:：]?[^）)]{0,80}[）)]")
_CN_HANDLE = re.compile(r"【(?:参考实践|故障处置参考|同类服务参考)\s*\d+】")
_PREP_CITATION = re.compile(
    r"(?:依据|根据|按照|参照|参考|借鉴|如|结合|沿用)[ \t]*(?:" + _CITATION_TOKEN + r")+[ \t]*"
    r"(?:中的|内的|所述的|所示的|所列的|中|内|所述|所示|所列|的)?"
)
# HTML 换行
_BR = re.compile(r"<br\s*/?>", re.IGNORECASE)
# 数学块/孤立美元符号
_DOLLAR = re.compile(r"(?<![A-Za-z0-9_])\${1,2}(?![A-Za-z0-9_])")
# 水平分割线（单独一行 --- 或 ***，但表格分隔行 |---| 除外）
_HR = re.compile(r"^\s*(?:-{3,}|_{3,}|\*{3,})\s*$")
# Markdown 强调符号（导出 Word 不允许裸源码；只去符号，不删文字）
_MD_STRONG = re.compile(r"(?<!\*)\*\*([^*\n|]{2,45})\*\*(?!\*)")
_MD_STRONG_TOKEN = re.compile(r"\*{2,}")
_INTERNAL_SECTION_REF = re.compile(r"(?<![A-Z0-9])(?:[TSR]-\d+(?:-\d+)?)(?![A-Z0-9])")
_QUOTE_PREFIX = re.compile(r"^>\s?")
_EMPTY_PARENS = re.compile(r"[（(]\s*[）)]")
# 行首残留 markdown 标题符号（正文里的 #### 不应作为标题裸露，导出器有自己的标题体系）
_MD_HEADING = re.compile(r"^(#{4,8})\s+")


def preserve_table_citation_labels(markdown: str) -> str:
    """表格里的引用不是正文噪音，而是依据来源；表头引用剥空后由列义兜底，正文引用尽量保留可读名。"""
    lines = []
    raw_lines = (markdown or "").splitlines()
    for line_index, line in enumerate(raw_lines):
        stripped = line.strip()
        if stripped.startswith("|") and stripped.endswith("|") and not _is_table_rule(stripped):
            next_line = raw_lines[line_index + 1].strip() if line_index + 1 < len(raw_lines) else ""
            is_header = bool(re.match(r"^\|?\s*:?-{2,}", next_line))

            def repl(match: re.Match) -> str:
                # Internal payload is not an authorized public label.
                return "" if is_header else "待核验"

            line = _CITATION.sub(repl, line)
        lines.append(line)
    return "\n".join(lines)


def enforce_export_consistency(text: str) -> str:
    """只做与项目事实无关的模板噪声清理；业务数字/SLA/年限由生成侧与 Verifier 负责。"""
    # CVE-2025-XXXX 是模型常见的过期模板占位，不是真实漏洞编号；真实 CVE 编号不碰。
    return text.replace("CVE-2025-XXXX", "最新披露的相关安全漏洞")


def inject_scoring_scorecard(markdown: str, scoring_rules: list[dict] | None, *, scoring_index_enabled: bool = False) -> str:
    """旧评分对照节局部补丁；启用卷首《评标索引表》后自动旁路，统一到 scoring_index_docx。"""
    if scoring_index_enabled or not scoring_rules:
        return markdown
    lines = markdown.splitlines()
    for index, line in enumerate(lines):
        if not re.match(r"^#{1,3}\s*\d+\s+.*评分对照", line.strip()):
            continue
        following = "\n".join(lines[index:index + 80])
        section_no = (re.match(r"^#{1,3}\s*(\d+)", line.strip()) or [None, "8"])[1]
        if all((not str(rule.get("item") or "")) or f"## {section_no}.{pos} {str(rule.get('item') or '')}" in following for pos, rule in enumerate(scoring_rules[:4], start=1)):
            return markdown
        blocks = []
        for pos, rule in enumerate(scoring_rules[:4], start=1):
            item = str(rule.get("item") or "")
            score = str(rule.get("score") or "")
            rule_text = re.sub(r"(?<!（)加(\d+(?:-\d+)?)分", lambda match: "（加" + match.group(1) + "分）", str(rule.get("rule") or ""))
            decision = str(rule.get("decision") or "")
            blocks.extend([
                f"## {section_no}.{pos} {item}（{score}）",
                f"评分规则：{rule_text}",
                f"投标响应决策：{decision}。",
                "",
            ])
        return "\n".join(lines[:index + 1] + ["", *blocks] + lines[index + 1:])
    return markdown


def _strip_citation_phrases(match) -> str:
    token = match.group(0)
    return "招标文件" if "[标" in token or "[标：" in token else ""


# 内部机器承诺键泄露兜底（ISSUE-082）：承诺账本 sha 键/点号命名空间键绝不进导出稿。
_MACHINE_KEY = re.compile(
    r"[（(【\[]?\s*(?:"
    r"(?:sla|redline|headcount|frequency|warranty|deliverable|service_duration|delivery_deadline"
    r"|technical_spec|qualification_or_case|commitment)\.[0-9a-zA-Z_.]{1,40}"
    r"|技术规范[0-9a-zA-Z_]{4,24}"
    r")\s*[)）】\]]?"
)
_CN_PLACEHOLDER = re.compile(r"【\s*待人工补充\s*[：:]\s*([^】\n]{0,80}?)】")


def strip_internal_markers(text: str) -> str:
    """清除引用、风险标签、hex ID、核验标记。保留占位符【待确认】/[待人工补充]（那是给用户看的）。"""
    out = _PREP_CITATION.sub(_strip_citation_phrases, str(text or ""))
    protected_refs: list[str] = []

    def stash_ref(match: re.Match) -> str:
        protected_refs.append(match.group(0))
        return f"\x00ICGREF{len(protected_refs) - 1}\x00"

    out = _SECTION_REF_ANCHOR.sub(stash_ref, out)
    out = _CN_PLACEHOLDER.sub(lambda m: "[待人工补充：" + m.group(1).strip() + "]", out)
    out = _MACHINE_KEY.sub("", out)
    out = _INTERNAL_LABEL_PAREN.sub("", out)
    out = _CN_HANDLE.sub("", out)
    out = _CITATION.sub("", out)
    out = _RISK_TAG.sub("", out)
    out = _HEX_ID.sub("", out)
    for index, value in enumerate(protected_refs):
        out = out.replace(f"\x00ICGREF{index}\x00", value)
    out = _REVIEW_INLINE.sub("", out)
    out = re.sub(r"[ 	]+([，。；：、])", lambda m: m.group(1), out)
    out = re.sub(r"([，。；：、])[ 	]*", lambda m: m.group(1), out)
    return out


def normalize_markdown_noise(text: str, *, keep_bold: bool = False) -> str:
    """收敛 Markdown 噪声；表格行里的 <br> 必须变成单元格内分号，不能炸断表格。"""
    lines = []
    for line in str(text or "").splitlines():
        lines.append(_BR.sub("；" if "|" in line else "\n", line))
    out = "\n".join(lines)
    out = _DOLLAR.sub("", out)
    if keep_bold:
        kept: list[str] = []
        def stash(match: re.Match) -> str:
            kept.append(match.group(0))
            return f"\x00B{len(kept) - 1}\x00"
        out = _MD_STRONG.sub(stash, out)
        out = _MD_STRONG_TOKEN.sub("", out)
        for index, value in enumerate(kept):
            out = out.replace(f"\x00B{index}\x00", value)
    else:
        out = _MD_STRONG.sub(r"\1", out)
        out = _MD_STRONG_TOKEN.sub("", out)
    out = _INTERNAL_SECTION_REF.sub("", out)
    out = re.sub(r"(响应|落实|对照|满足)\s*[、，,\s]*中", r"\1招标文件中", out)
    out = out.replace("满足中", "满足招标文件要求").replace("符合中", "符合招标文件要求")
    out = out.replace("招标文件中标关键条款", "招标文件关键条款")
    out = _EMPTY_PARENS.sub("", out)
    return out


def strip_duplicate_title(body: str, title: str) -> str:
    """模型常在正文首行重复输出节标题（原样或稍加 markdown 符号）。首行与节标题规范化后相同则剥掉。"""
    if not body or not title:
        return body
    lines = body.splitlines()
    index = 0
    while index < len(lines) and not lines[index].strip():
        index += 1
    if index >= len(lines):
        return body
    first = lines[index].strip().lstrip("#* >").strip()
    want = re.sub(r"[\s#*]", "", title)
    got = re.sub(r"[\s#*]", "", first)
    # 首行也可能带编号（如「3.2 数据库巡检」），编号已在导出标题体系里，一并剥离
    got = re.sub(r"^\d+(?:\.\d+)*", "", got)
    if got and got == re.sub(r"^\d+(?:\.\d+)*", "", want):
        lines.pop(index)
        return "\n".join(lines).lstrip("\n")
    return body


# ISSUE-079/084：导出层 Markdown 星号噪声清理安全网。合法闭合的 **核心短语** 保留给
# docx_markdown.runs 渲染为 Word 原生粗体；只剥孤立未闭合星号、单星号强调与行首伪标题星号，
# 不触碰数字间乘号（7*24/5*8 形态：星号两侧均为数字）。
_STAR_SPAN = re.compile(r"(?<![\d*])\*([^*\n]{1,60})\*(?![\d*])")
_STAR_LINE_PREFIX = re.compile(r"(?m)^(\s*)\*([^*\n]{2,60})\*(\s*[:：]?\s*)$")
_LEGAL_STRONG = re.compile(r"(?<!\*)\*\*([^*\n|]{2,45})\*\*(?!\*)")
_STRONG_PLACEHOLDER = "\x00ICGSTRONG{}\x00"
_TECH_TOKEN_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_./\\-?"
_SQL_COUNT_FUNCTIONS = {"COUNT", "SUM", "AVG", "MIN", "MAX"}


def _technical_wildcard(text: str, start: int, end: int) -> bool:
    """判断单个 `*` 是否属于 SQL/命令行通配符，而不是 Markdown 强调残留。"""
    before = text[start - 1] if start > 0 else ""
    after = text[end] if end < len(text) else ""
    if before.isdigit() and after.isdigit():
        return True
    line_start = text.rfind("\n", 0, start) + 1
    line_end = text.find("\n", end)
    prefix = text[line_start:start]
    suffix = text[end:line_end if line_end >= 0 else len(text)]
    if re.search(r"\b(?:COUNT|SUM|AVG|MIN|MAX)\s*\(\s*$", prefix, re.IGNORECASE) and re.match(r"\s*\)", suffix):
        return True
    # SELECT projections may include columns and qualified wildcards separated by comma.
    if re.search(r"\bSELECT\s+[^;]*$", prefix, re.IGNORECASE) and not re.search(r"\bFROM\b", prefix, re.IGNORECASE):
        if re.match(r"\s*(?:,|FROM\b)", suffix, re.IGNORECASE) and re.search(r"(?:\bSELECT\s+|,\s*|\b\w+\.\s*)$", prefix, re.IGNORECASE):
            return True
    if before.isspace() and (after.isspace() or not after):
        line_start = text.rfind("\n", 0, start) + 1
        line_end = text.find("\n", end)
        if line_end < 0:
            line_end = len(text)
        prefix = text[line_start:start]
        suffix = text[end:line_end]
        if re.search(r"(?<![A-Za-z0-9_])(?:select|delete)\s+$", prefix, re.IGNORECASE) and re.match(r"\s*from\b", suffix, re.IGNORECASE):
            return True
        command = r"(?:rm|ls|dir|copy|xcopy|move|del|cat|type|scp|rsync|kubectl|docker|grep|findstr|find|curl|get-childitem|get-item|terraform|ansible)"
        return bool(re.search(r"(?:sudo\s+)?\b" + command + r"(?:\s+[A-Za-z0-9_./\\:?%+=,-]+)*\s*$", prefix, re.IGNORECASE))
    if before == "(" and after == ")":
        cursor = start - 2
        while cursor >= 0 and text[cursor].isalpha():
            cursor -= 1
        if text[cursor + 1:start - 1].upper() in _SQL_COUNT_FUNCTIONS:
            return True
    left = start
    while left > 0 and text[left - 1] in _TECH_TOKEN_CHARS:
        left -= 1
    right = end
    while right < len(text) and text[right] in _TECH_TOKEN_CHARS:
        right += 1
    token = text[left:start] + "*" + text[end:right]
    if token.count("*") != 1:
        return False
    if re.fullmatch(r"\*\.[A-Za-z0-9]{1,12}", token):
        return True
    return bool(re.fullmatch(r"[A-Za-z0-9_./\\?-]*\*[A-Za-z0-9_./\\?-]*", token) and re.search(r"[./\\]", token))


def _legal_strong_content(text: str) -> bool:
    value = str(text or "").strip()
    return bool(value) and value == str(text or "")


def strip_literal_stars(text: str) -> str:
    """剥孤立星号与伪标题星号；保留合法闭合粗体、数字乘号及受保护的技术通配符。"""
    value = str(text or "")
    if not value or ("*" not in value):
        return value

    kept: list[str] = []

    def stash(match: re.Match) -> str:
        content = match.group(1)
        if not _legal_strong_content(content):
            return content
        kept.append(match.group(0))
        return _STRONG_PLACEHOLDER.format(len(kept) - 1)

    value = _STAR_LINE_PREFIX.sub(lambda m: m.group(1) + m.group(2) + m.group(3), value)
    value = _LEGAL_STRONG.sub(stash, value)

    wildcard_parts: list[str] = []
    wildcard_cursor = 0
    wildcard_count = 0
    for match in re.finditer(r"\*", value):
        if not _technical_wildcard(value, match.start(), match.end()):
            continue
        wildcard_parts.append(value[wildcard_cursor:match.start()])
        wildcard_parts.append(f"\x00ICGWILD{wildcard_count}\x00")
        wildcard_count += 1
        wildcard_cursor = match.end()
    if wildcard_count:
        wildcard_parts.append(value[wildcard_cursor:])
        value = "".join(wildcard_parts)

    previous = None
    for _ in range(3):
        if value == previous:
            break
        previous = value
        value = _STAR_SPAN.sub(lambda m: m.group(1), value)

    def strip_group(match: re.Match) -> str:
        token = match.group(0)
        if token == "*" and _technical_wildcard(value, match.start(), match.end()):
            return token
        return ""

    value = re.sub(r"\*+", strip_group, value)
    for index, strong in enumerate(kept):
        value = value.replace(_STRONG_PLACEHOLDER.format(index), strong)
    for index in range(wildcard_count):
        value = value.replace(f"\x00ICGWILD{index}\x00", "*")
    return value


def sanitize_body(text: str, *, title: str = "") -> str:
    """节级净化：剥重复标题 → 清内部标记 → 收敛 markdown 噪声 → 清核验标记行。"""
    out = strip_duplicate_title(str(text or ""), title)
    out = normalize_written_markdown(out)
    out = strip_internal_markers(out)
    out = clean_internal_scars_and_ai_noise(out)
    out = normalize_markdown_noise(out, keep_bold=True)
    lines = []
    for line in out.splitlines():
        if _REVIEW_MARK.match(line):
            continue
        if _HR.match(line):
            continue
        line = _MD_HEADING.sub("", line)
        lines.append(line.rstrip())
    out = "\n".join(lines)
    out = strip_literal_stars(out)
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out.strip()


# ---------------------------------------------------------------- ISSUE-065 确定性写作清洗
_PIPE_VARIANTS = str.maketrans({"⎮": "|", "｜": "|"})
_AI_META = re.compile(r"无任何虚构与夸大|不引用历史项目[、，].*不编造人员数量或能力参数|不编造人员数量或能力参数")
_INTERNAL_ANNOTATION = re.compile(r"[（(]\s*按标[:：][^）)]*[）)]")
_DUPLICATE_WORD = re.compile(r"([\u4e00-\u9fff]{2,6})([、，,；;])\1\2")

# 模型照抄写作模板时留下的字面占位符与元标注（纯格式噪声）。
_TEMPLATE_META_PHRASES = (
    "（主责叶子节输出）", "（主责叶子节）", "（主表 · 按本节业务定制）",
    "（核心主表）", "（非主责节不得重复）",
)
_TEMPLATE_NAME_TOKENS = ("【机制/要点名】", "【机制名】")
_TEMPLATE_BOLD_PREFIX = re.compile(r"(?m)^(?P<list>[-*+]\s+)?\*\*【机制(?:/要点名)?】\*\*\s*[：:]\s*")


def normalize_table_pipe_chars(text: str) -> str:
    """统一模型误输出的 Unicode/全角表格竖线为 ASCII `|`。"""
    return str(text or "").translate(_PIPE_VARIANTS)


def _cells(line: str) -> list[str]:
    value = line.strip()
    if value.startswith("|"):
        value = value[1:]
    if value.endswith("|"):
        value = value[:-1]
    return [part.strip() for part in value.split("|")]


def _cell_count(line: str) -> int:
    return len(_cells(line)) if "|" in line else 0


def _continuation_closes(lines: list[str], start: int) -> bool:
    for pos in range(start, min(len(lines), start + 8)):
        probe = lines[pos].strip()
        if not probe or probe.startswith("#"):
            return False
        if probe.endswith("|") or probe.count("|") >= 2:
            return True
    return False


def _split_table_cells(line: str) -> list[str]:
    inner = line.strip()
    inner = inner[1:] if inner.startswith("|") else inner
    inner = inner[:-1] if inner.endswith("|") else inner
    return [part.strip() for part in inner.split("|")]


_ORDERED_PIECE = re.compile(r"^\s*(\d{1,2})(?:\.(?!\d)|[)）、])\s*(.+?)\s*$")
_ORDERED_PREFIX = re.compile(r"^\s*\d{1,2}(?:\.(?!\d)|[)）、])\s*")


def _ordered_piece(line: str) -> tuple[bool, str]:
    match = _ORDERED_PIECE.match(line or "")
    return (bool(match), match.group(2).strip() if match else str(line or "").strip())


def _format_table_row(cells: list[str], width: int) -> str:
    clean = [re.sub(r"\s+", " ", str(cell or "")).strip() for cell in cells]
    if len(clean) < width:
        clean.extend([""] * (width - len(clean)))
    elif len(clean) > width:
        clean = [*clean[:width - 1], "；".join(part for part in clean[width - 1:] if part)]
    return "| " + " | ".join(clean[:width]) + " |"


def _repair_table_block(header: str, rule: str, data_lines: list[str]) -> tuple[list[str], int]:
    """按表头列数重切数据行；完整管道行/省略行首竖线的数据行绝不吞进上一行。"""
    width = max(1, len(_split_table_cells(header)))
    out = [_format_table_row(_split_table_cells(header), width), rule.strip()]
    current: list[str] | None = None
    open_list = False
    consumed = 0

    def finish() -> None:
        nonlocal current, open_list
        if current is not None:
            out.append(_format_table_row(current, width))
        current = None
        open_list = False

    for raw in data_lines:
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            finish()
            break
        if _is_table_rule(stripped):
            consumed += 1
            continue
        has_pipe = "|" in stripped
        ordered, ordered_text = _ordered_piece(stripped)
        cells = _split_table_cells(stripped) if has_pipe else []
        full_pipe_row = stripped.startswith("|") and stripped.endswith("|") and len(cells) >= 2
        missing_leading_row = (
            has_pipe and not stripped.startswith("|") and not ordered
            and len(cells) >= width
        )
        trailing_continuation = (
            current is not None and stripped.endswith("|")
            and stripped.count("|") == 1 and not stripped.startswith("|")
            and len(cells) < width
        )
        new_row = False
        if has_pipe and not trailing_continuation:
            if current is None:
                new_row = full_pipe_row or missing_leading_row or stripped.startswith("|")
            elif full_pipe_row or missing_leading_row:
                new_row = True
            elif len(current) >= width and not (ordered and open_list):
                new_row = True

        if new_row:
            finish()
            current = cells[:]
            open_list = bool(current and _ORDERED_PREFIX.match(current[-1]))
            if stripped.endswith("|") and len(current) >= width:
                finish()
            consumed += 1
            continue

        if current is None:
            break

        if not has_pipe:
            if ordered and (open_list or len(current) < width):
                piece = ordered_text
                if piece:
                    current[-1] = (current[-1].rstrip() + "；" + piece) if current[-1].strip() else piece
                consumed += 1
                continue
            if len(current) < width:
                piece = stripped
                current[-1] = (current[-1].rstrip() + "；" + piece) if current[-1].strip() else piece
                consumed += 1
                continue
            finish()
            break

        work = stripped[:-1] if stripped.endswith("|") else stripped
        parts = [part.strip() for part in work.split("|")]
        if parts and parts[0] == "":
            parts = parts[1:]
        if not parts:
            consumed += 1
            continue
        first_ordered, first_text = _ordered_piece(parts[0])
        first = first_text if first_ordered and open_list else parts[0]
        if first:
            current[-1] = (current[-1].rstrip() + "；" + first) if current[-1].strip() else first
        for part in parts[1:]:
            if len(current) < width:
                current.append(part)
            elif part:
                current[-1] = (current[-1].rstrip() + "；" + part) if current[-1].strip() else part
        open_list = bool(current and re.search(r"\d{1,2}(?:\.(?!\d)|[)）、])\s*[^；|]*$", current[-1]))
        if stripped.endswith("|") and len(current) >= width:
            finish()
        consumed += 1

    finish()
    return out, consumed


def repair_broken_markdown_tables(text: str) -> str:
    """修复表格单元格硬换行；只做结构修复，不改写业务事实内容。"""
    lines = normalize_table_pipe_chars(text).splitlines()
    result: list[str] = []
    index = 0
    while index < len(lines):
        stripped = lines[index].strip()
        next_line = normalize_table_pipe_chars(lines[index + 1]).strip() if index + 1 < len(lines) else ""
        looks_header = "|" in stripped and not _is_table_rule(stripped) and next_line and _is_table_rule(next_line)
        if not looks_header:
            result.append(lines[index])
            index += 1
            continue
        data_start = index + 2
        data: list[str] = []
        cursor = data_start
        while cursor < len(lines):
            probe = normalize_table_pipe_chars(lines[cursor]).strip()
            data.append(normalize_table_pipe_chars(lines[cursor]))
            cursor += 1
            if not probe or probe.startswith("#"):
                break
            if "|" not in probe and not _ORDERED_PREFIX.match(probe):
                # 普通行可能是续行；继续多看一行，若再无表格特征则由状态机精确截停。
                if cursor >= len(lines) or ("|" not in normalize_table_pipe_chars(lines[cursor]) and not _ORDERED_PREFIX.match(lines[cursor])):
                    break
        repaired, consumed = _repair_table_block(stripped, next_line, data)
        if result and result[-1].strip():
            result.append("")
        result.extend(repaired)
        index = data_start + consumed
        if consumed == 0:
            index = data_start
        if index < len(lines) and lines[index].strip():
            result.append("")
        elif index < len(lines) and not lines[index].strip():
            result.append("")
            index += 1
    return "\n".join(result)

def dedupe_tender_quote_blocks(text: str) -> str:
    """同一章节/输入片段中，归一化后完全相同的招标引用行只保留首次出现。"""
    seen: set[str] = set()
    out: list[str] = []
    for line in str(text or "").splitlines():
        stripped = line.strip()
        if re.match(r"^(?:#{1,6}\s*)?\d+(?:\.\d+)*\s+\S", stripped):
            seen.clear()
        if "[标:" not in stripped and "[标：" not in stripped:
            out.append(line)
            continue
        sources = "；".join(re.findall(r"\[(?:标|证)[:：]([^\]\n]+)\]", stripped))
        core = re.sub(r"\[(?:标|证)[:：][^\]\n]+\]", "", stripped)
        # 去重键只归一化行首 Markdown 引用/列表符号与空白；数值符号、百分号、
        # 小数点和技术符号都属于正文语义，绝不能被归并掉。溯源标识不同也不去重。
        core = re.sub(r"^\s*(?:>\s*)?(?:[-*+]\s+)?", "", core)
        key = sources + "|" + re.sub(r"\s+", "", core)
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        out.append(line)
    return "\n".join(out)


def clean_internal_scars_and_ai_noise(text: str) -> str:
    """清理按标内部标注、无主语残句、AI 自证尾句和相邻叠字。"""
    out = _INTERNAL_ANNOTATION.sub("", str(text or ""))
    out = re.sub(r"(?m)^\s*明确规定[:：]", "招标文件明确规定：", out)
    out = re.sub(r"(?m)^\s*要求[:：]", "招标文件要求：", out)
    def strip_ai_clause(line: str) -> str:
        if line.strip().startswith("|"):
            return line
        pieces = re.split(r"([。！？；])", line)
        kept: list[str] = []
        for pos in range(0, len(pieces), 2):
            clause = pieces[pos]
            terminator = pieces[pos + 1] if pos + 1 < len(pieces) else ""
            probe = clause + terminator
            if _AI_META.search(probe) and re.search(r"虚构|夸大|自证|不引用历史项目", probe):
                continue
            kept.append(probe)
        return "".join(kept).strip()

    lines = []
    for line in out.splitlines():
        cleaned = strip_ai_clause(line)
        if not cleaned and _AI_META.search(line):
            continue
        lines.append(_DUPLICATE_WORD.sub(r"\1\2", cleaned))
    return "\n".join(lines)


def normalize_section_subheadings(text: str, chapter_number: str | int, *, protected_headings: set[str] | frozenset[str] | None = None) -> str:
    """一级章内乱序数字子标题做同级纠偏；不给普通短行或未编号标题自动强加 N.k。"""
    parent = str(chapter_number or "").split(".")[0]
    if not parent.isdigit():
        return str(text or "")
    protected = set(protected_headings or set())
    lines = str(text or "").splitlines()
    out = list(lines)
    expected = 1

    def ordered_list_context(index: int, value: int) -> bool:
        stripped = lines[index].strip()
        if re.search(r"[：:]\s*$", stripped):
            return True
        prev = lines[index - 1].strip() if index > 0 else ""
        nxt = lines[index + 1].strip() if index + 1 < len(lines) else ""
        prev_match = re.match(r"^(\d{1,2})[.)、]\s+", prev)
        next_match = re.match(r"^(\d{1,2})[.)、]\s+", nxt)
        return bool(
            (prev_match and int(prev_match.group(1)) == value - 1)
            or (next_match and int(next_match.group(1)) == value + 1)
        )

    for index, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped in protected or stripped.startswith(("|", "- ", "* ", ">")):
            continue
        if re.match(r"^表\s*\d+\s*[：:]", stripped):
            continue
        match = re.match(r"^(?:#{1,6}\s*)?(\d+(?:\.\d+)*)[.、]?\s+(\S.{0,48})$", stripped)
        if not match:
            continue
        number, title = match.group(1), match.group(2).strip()
        if re.search(r"[。；;！？]$", title):
            continue
        leaf_value = int(number.split(".")[-1]) if number.split(".")[-1].isdigit() else 0
        if "." not in number and ordered_list_context(index, leaf_value):
            continue
        bounded = (index == 0 or not lines[index - 1].strip()) and (index + 1 == len(lines) or not lines[index + 1].strip())
        first = number.split(".")[0]
        hash_prefix = re.match(r"^(#{1,6}\s*)", stripped)
        prefix = hash_prefix.group(1) if hash_prefix else ""
        if "." in number and first != parent:
            corrected = parent + number[len(first):]
            out[index] = f"{prefix}{corrected} {title}"
            continue
        has_chapter_prefix = number.startswith(parent + ".")
        if not has_chapter_prefix and not ("." not in number and bounded):
            continue
        out[index] = f"{parent}.{expected} {title}"
        expected += 1
    return "\n".join(out)


def renumber_embedded_subheadings(text: str, section_number: str | int) -> str:
    """ISSUE-084 终验 P1-5 纵深防御：按所属节号对正文内嵌子标题做确定性归一化重编。

    生成正文里的小节号是模型硬编码文本（非渲染自动编号），小模型在开头章节常把
    `1.1.1` 错写成 `2.1.1` 甚至跨章倒挂；写回与大纲重排不会触达内嵌文本。
    这里把「节号 + 一级」深度的编号标题行按出现顺序统一重编为 `节号.1、节号.2…`：
    - 只处理带编号标题形态的行（短标题、无句读收尾、空行夹持或 # 前缀）；
    - 有序列表上下文、表格行、围栏代码块、引用行一律不动；
    - 其他深度（兄弟节号/更深层级/单层数字）保持原样，宁可不改也不错改。
    """
    section = str(section_number or "").strip().strip(".")
    if not section or not all(piece.isdigit() for piece in section.split(".")):
        return str(text or "")
    depth = len(section.split(".")) + 1
    lines = str(text or "").splitlines()
    out = list(lines)
    in_code = False
    expected = 1
    dotted_line = re.compile(r"^\d+(?:\.\d+)+\s+\S")

    def adjacent_dotted(idx: int) -> bool:
        """紧邻上下行也是点号数字行：软件版本号/工具清单成簇出现（2.3.4 数据库客户端 /
        5.6.1 备份工具），与孤立小节标题的结构形态完全不同，严禁按标题重编。"""
        for neighbor in (idx - 1, idx + 1):
            if 0 <= neighbor < len(lines) and dotted_line.match(lines[neighbor].strip()):
                return True
        return False

    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code = not in_code
            continue
        if in_code or not stripped or stripped.startswith(("|", "- ", "* ", ">")):
            continue
        match = re.match(r"^(#{1,6}\s*)?(\d+(?:\.\d+)+)\s+(\S.{0,48})$", stripped)
        if not match:
            continue
        number, title = match.group(2), match.group(3).strip()
        if re.search(r"[。；;，,：:]$", title):
            continue
        if re.match(r"^[节章节\s]", title):
            continue  # 「2.1.3 节/章节所述…」是交叉引用句不是标题
        if len(number.split(".")) != depth:
            continue
        # 两层及以上编号在自然段中几乎只以标题形态出现；有序列表项是单层数字天然排除。
        hash_prefix = match.group(1) or ""
        if not hash_prefix and adjacent_dotted(index):
            continue  # 版本号/工具清单行：无 Markdown 标题标记且数字行成簇，保持原样不改写。
        if number.startswith(section + ".") and number == f"{section}.{expected}":
            expected += 1
            continue
        out[index] = f"{hash_prefix}{section}.{expected} {title}"
        expected += 1
    return "\n".join(out)

_MD_INNER_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_POLLUTED_NK_PREFIX = re.compile(r"^(\d+\.\d+)\s+(.+)$")


def strip_template_meta_and_placeholders(text: str) -> str:
    """清除模型照抄 Prompt 模板产生的字面量与元标注。"""
    out = str(text or "")
    out = _TEMPLATE_BOLD_PREFIX.sub(lambda match: (match.group("list") or ""), out)
    for token in _TEMPLATE_NAME_TOKENS:
        out = out.replace(token + "：", "").replace(token + ":", "").replace(token, "")
    for phrase in _TEMPLATE_META_PHRASES:
        out = out.replace(phrase, "")
    out = out.replace("核心主表：", "").replace("核心主表:", "")
    out = re.sub(r"(?m)^\s*[-*+]\s*\*\*\s*\*\*\s*$", "", out)
    out = re.sub(r"(?m)^\s*\*\*\s*\*\*\s*$", "", out)
    return out


def normalize_inner_markdown_headings(text: str, *, preserve_unnumbered: bool = False) -> str:
    """叶子节正文内的裸 `###`/`####` 剥井号并转加粗独立行；合法卷标题保留。

    商务卷允许用户显式编排无编号 `##`/`###` 节（如企业资质、授权文件）；这些短标题
    是交付结构而不是模型伪标题，导出时必须保留给 docx 渲染为原生 Heading2/3。"""
    out: list[str] = []
    for line in str(text or "").splitlines():
        match = _MD_INNER_HEADING.match(line.strip())
        if not match:
            out.append(line)
            continue
        title = match.group(2).strip()
        if re.match(r"^\d+(?:\.\d+)+\s+\S", title) or (len(match.group(1)) == 1 and re.match(r"^\d+\s+\S", title)):
            out.append(line.rstrip())
            continue
        if preserve_unnumbered and len(match.group(1)) in (2, 3):
            out.append(line.rstrip())
            continue
        out.append(("**" + title.strip("# ") + "**") if title else "")
    return "\n".join(out)


def strip_polluted_number_prefixes(text: str) -> str:
    """清除 `1.1 ---`、`1.2 ###`、`1.6 1. ...` 这类外层污染编号。"""
    out: list[str] = []
    for line in str(text or "").splitlines():
        stripped = line.strip()
        match = _POLLUTED_NK_PREFIX.match(stripped)
        if match:
            rest = match.group(2).strip()
            if (_HR.match(rest) or rest.startswith("#") or rest.startswith(("【机制", "**【机制"))
                    or re.match(r"^\d{1,2}[.)、]\s+", rest)):
                line = line[:len(line) - len(line.lstrip())] + rest
        out.append(line)
    return "\n".join(out)


def dedupe_exact_duplicate_paragraphs(text: str) -> str:
    """同一节内 40 字以上完全重复的正文段落只保留首次出现。"""
    seen: set[str] = set()
    out: list[str] = []
    for line in str(text or "").splitlines():
        stripped = line.strip()
        heading_boundary = bool(re.match(r"^#{1,6}\s+\S", stripped))
        if not heading_boundary:
            numbered = re.match(r"^(\d+(?:\.\d+)*)\s+(\S.{0,60})$", stripped)
            heading_boundary = bool(numbered and not re.search(r"[。；;，,：:！？]$", numbered.group(2)))
        if heading_boundary:
            seen.clear()
        key = re.sub(r"\s+", "", stripped)
        if (len(key) >= 40 and not stripped.startswith(("|", "#", "- ", "* "))
                and not re.match(r"^\d+[.)、]\s+", stripped)):
            if key in seen:
                continue
            seen.add(key)
        out.append(line)
    return "\n".join(out)


# ISSUE-069 T03：补「主责章节」字面量与防守型 prompt 回声（不额外承诺/已在前文详述类）——
# 重庆中烟实证这些回声在编辑台与导出稿中真实出现，且「主责章节」不匹配旧的 主责(?:叶子)?节。
_META_STRONG = re.compile(
    r"写作规划卡|规划卡要求|主责(?:叶子)?章节?|非主责|主责输出|核心主表|不设表|不输出.{0,6}主表|不重复描述"
    r"|已在前文详述|本节不再重复"
)
# Devin Review 修复5：「不额外承诺/不新增资源承诺/杜绝超额承诺」具有合法业务边界语义
# （如「不额外承诺驻场服务」是服务范围澄清），不得无条件整句删除；
# 只有同句带明显写作/Prompt 回声上下文时才判为元说明。
_META_ECHO_PROMISE = re.compile(r"不额外承诺|不新增资源承诺|杜绝.{0,6}超额承诺")
_META_ECHO_CONTEXT = re.compile(
    r"未列入的资源|未列入的服务|超出范围|超出本节|全局项目事实|已确立的|写作要求|"
    r"本节服务将严格遵循|前文已详述|不重复展开|本节不再"
)
_META_AMBIGUOUS = re.compile(r"形成互补")
_META_DOC_CONTEXT = re.compile(r"本节|本表|本章|章节|第[一二三四五六七八九十\d]+章|前文|后文|他节|其他章节|分工|详述|展开|规划|主表")
_META_CONDITIONAL = re.compile(r"本节|本表|不输出|不设|不展开|不另行|不重复|主表")


def is_meta_commentary_sentence(sentence: str) -> bool:
    """判断一句话是不是写作规划元说明；歧义短语必须有章节分工上下文。"""
    if _META_STRONG.search(sentence):
        return True
    promise_hit = _META_ECHO_PROMISE.search(sentence)
    if promise_hit and (
        _META_ECHO_CONTEXT.search(sentence)
        # 句首即防守型否定（无肯定承诺内容）：整句就是回声残余，如「不新增资源承诺，杜绝超额承诺。」
        or promise_hit.start() <= 3
    ):
        return True
    if _META_AMBIGUOUS.search(sentence) and _META_DOC_CONTEXT.search(sentence):
        return True
    return "因招标文件未明确" in sentence and bool(_META_CONDITIONAL.search(sentence))

_FORMAT_PLACEHOLDER = re.compile(r"〔(?:指标|日期|本标对应平台)〕")
_PSEUDO_CITATION = re.compile(r"\[标[:：][a-z]*_[a-z_]+\]")


def unwrap_quoted_tables(text: str) -> str:
    """引用块里混入表格时抽出整段表格；表格前保留空行，避免导出器看不见。"""
    lines = str(text or "").splitlines()
    out: list[str] = []
    index = 0
    while index < len(lines):
        if not lines[index].lstrip().startswith(">"):
            out.append(lines[index]); index += 1; continue
        end = index
        block: list[str] = []
        while end < len(lines) and lines[end].lstrip().startswith(">"):
            block.append(re.sub(r"^\s*>\s?", "", lines[end])); end += 1
        has_table = any("|" in line for line in block) and any(_is_table_rule(line) for line in block)
        if has_table:
            if out and out[-1].strip(): out.append("")
            out.extend(block)
        else:
            out.extend(lines[index:end])
        index = end
    return "\n".join(out)


def normalize_table_cell_breaks(text: str) -> str:
    """表格单元格内 <br> 与多步编号收敛为中文分号，绝不把表格行炸断。"""
    lines = str(text or "").splitlines()
    out = list(lines)

    def clean_cell(cell: str) -> str:
        value = _BR.sub("；", str(cell or ""))
        pieces = []
        for piece in value.split("；"):
            piece = re.sub(r"^\s*(?:\d{1,2}(?:\.(?!\d)|[、)）])\s*|[•·●]\s*|[-*]\s+)", "", piece).strip()
            if piece: pieces.append(piece)
        return "；".join(pieces)

    def clean_row(line: str) -> str:
        cells = _split_table_cells(line)
        return "| " + " | ".join(clean_cell(cell) for cell in cells) + " |"

    index = 0
    while index < len(lines):
        if "|" in lines[index] and index + 1 < len(lines) and _is_table_rule(lines[index + 1]):
            out[index] = clean_row(lines[index])
            cursor = index + 2
            while cursor < len(lines) and lines[cursor].strip() and "|" in lines[cursor]:
                if not _is_table_rule(lines[cursor]): out[cursor] = clean_row(lines[cursor])
                cursor += 1
            index = cursor
        else:
            index += 1
    return "\n".join(out)


def _delete_meta_sentences(line: str) -> str:
    if line.strip().startswith("|"):
        return line
    parts = re.split(r"([。！？；;])", line)
    kept: list[str] = []
    for pos in range(0, len(parts), 2):
        clause = parts[pos]
        end = parts[pos + 1] if pos + 1 < len(parts) else ""
        sentence = clause + end
        if is_meta_commentary_sentence(sentence):
            continue
        kept.append(sentence)
    return "".join(kept).strip()


def strip_model_meta_commentary(text: str) -> str:
    """删除模型把写作约束复述进正文的元说明；合法的招标事实承诺句不误删。"""
    out: list[str] = []
    for raw in str(text or "").splitlines():
        stripped = raw.strip()
        probe = stripped.replace("**", "")
        if stripped.startswith(">") and re.match(r"^>\s*(?:注|说明|特别说明|提示)", probe) and re.search(r"本节|本表|主责|后续章节|前序章节|不重复|互补|规划卡", probe):
            continue
        if stripped.startswith("✅") and re.search(r"主责|主表", stripped):
            continue
        line = re.sub(r"（主责节台账）|（全文完[^）]*）|共约\d+字", "", raw)
        line = _PSEUDO_CITATION.sub("", line)
        line = _delete_meta_sentences(line)
        if line.strip() or not stripped:
            out.append(line.rstrip())
    return "\n".join(out)


def normalize_list_structure(text: str) -> str:
    """嵌套黑点分组头改为加粗独立行，子项全部降为一级无序列表。"""
    lines = str(text or "").splitlines()
    out: list[str] = []
    child = re.compile(r"^\s+(?:[-*+•]\s+|\d+[.)、]\s+)(.+?)\s*$")
    parent = re.compile(r"^\s*[-*+•]\s+(?:\*\*)?(.{1,30}?)(?:\*\*)?\s*[：:]\s*(?:\*\*)?\s*$")
    for index, raw in enumerate(lines):
        line = raw
        match = parent.match(line)
        is_parent = bool(match and index + 1 < len(lines) and (child.match(lines[index + 1]) or lines[index + 1].lstrip().startswith("- ")))
        if is_parent:
            if out and out[-1].strip(): out.append("")
            line = "**" + match.group(1).strip().strip("*") + "：**"
        else:
            nested = child.match(line)
            if nested:
                line = "- " + nested.group(1).strip()
            elif re.match(r"^\s*•\s+", line):
                line = re.sub(r"^\s*•\s+", "- ", line)
            elif re.match(r"^\s{2,}[-*+]\s+", line):
                line = re.sub(r"^\s{2,}[-*+]\s+", "- ", line)
        if line.count("**") % 2:
            at = line.rfind("**")
            line = line[:at] + line[at + 2:]
        long_bold = re.match(r"^\*\*([^*]{60,})\*\*$", line.strip())
        if long_bold:
            line = long_bold.group(1)
        out.append(line.rstrip())
    return "\n".join(out)


def _table_signatures(text: str) -> list[str]:
    lines = str(text or "").splitlines()
    found: list[str] = []
    for index in range(len(lines) - 1):
        if "|" in lines[index] and _is_table_rule(lines[index + 1]):
            found.append("|".join(re.sub(r"\s+", "", cell) for cell in lines[index].strip().strip("|").split("|")))
    return found


def find_format_defects(body: str) -> list[str]:
    """导出/质检共用的硬格式缺陷清单；只报告，不在导出层编造替代事实。"""
    text = str(body or "")
    defects: list[str] = []
    if any("|" in line and _BR.search(line) for line in text.splitlines()):
        defects.append("表格单元格残留 <br>，会破坏 Word 表格结构")
    if re.search(r"(?m)^\s*>\s*\|", text):
        defects.append("表格被包在引用块内，无法正确导出为 Word 表格")
    if re.search(r"(?m)^\s{2,}(?:[-*+•]|\d+[.)、])\s+", text):
        defects.append("存在嵌套列表，投标正文只允许一级列表")
    for line in text.splitlines():
        if line.strip().startswith("|"):
            continue
        parts = re.split(r"([。！？；;])", line)
        for pos in range(0, len(parts), 2):
            sentence = parts[pos] + (parts[pos + 1] if pos + 1 < len(parts) else "")
            if is_meta_commentary_sentence(sentence):
                defects.append("正文残留写作规划/主责表格等元说明")
                break
        if line.count("**") % 2:
            defects.append("存在未闭合的 Markdown 加粗标记")
            break
    signatures = _table_signatures(text)
    if any(signatures.count(signature) >= 2 for signature in set(signatures)):
        defects.append("同一节出现重复表头，疑似两份正文拼接")
    if _FORMAT_PLACEHOLDER.search(text):
        defects.append("正文照抄了历史参考占位符，请按全局项目事实改写或标[待人工补充]")
    return list(dict.fromkeys(defects))


def normalize_written_markdown(text: str, *, chapter_number: str | int = "", protected_headings: set[str] | frozenset[str] | None = None,
                               preserve_unnumbered_headings: bool = False) -> str:
    """逐节落库与导出共用的确定性正文规范化入口。"""
    out = unwrap_quoted_tables(str(text or ""))
    out = strip_model_meta_commentary(out)
    out = strip_template_meta_and_placeholders(out)
    out = strip_polluted_number_prefixes(out)
    out = dedupe_tender_quote_blocks(out)
    out = normalize_inner_markdown_headings(out, preserve_unnumbered=preserve_unnumbered_headings)
    out = normalize_list_structure(out)
    out = repair_broken_markdown_tables(out)
    out = normalize_table_cell_breaks(out)
    out = clean_internal_scars_and_ai_noise(out)
    out = dedupe_exact_duplicate_paragraphs(out)
    out = "\n".join(line for line in out.splitlines() if not (_HR.match(line) and not line.strip().startswith("|")))
    if chapter_number:
        out = normalize_section_subheadings(out, chapter_number, protected_headings=protected_headings)
    return out.strip()


_PIPE_LINE = None


def _is_pipe_line(line: str) -> bool:
    stripped = line.strip()
    return stripped.startswith("|") or (stripped.count("|") >= 2 and not stripped.startswith("#"))


def _is_table_rule(line: str) -> bool:
    stripped = line.strip().strip("|")
    cells = [c.strip() for c in stripped.split("|")]
    return bool(cells) and all(c and set(c) <= set("-: ") and "-" in c for c in cells)


def clean_orphan_pipe_lines(text: str) -> str:
    """合法 markdown 表格（表头行+分隔行+数据行）原样保留交给导出器转 Word 原生表格；
    落单的管道行（被截断的半截表格、缺分隔行的伪表格）把 | 转成全角⎮，杜绝源码裸露。"""
    lines = text.splitlines()
    n = len(lines)
    in_table: list[bool] = [False] * n
    index = 0
    while index < n:
        if _is_pipe_line(lines[index]) and index + 1 < n and _is_table_rule(lines[index + 1]):
            j = index
            while j < n and (_is_pipe_line(lines[j]) or _is_table_rule(lines[j])) and lines[j].strip():
                in_table[j] = True
                j += 1
            index = j
        else:
            index += 1
    out_lines = []
    for i, line in enumerate(lines):
        if line.strip() and _is_pipe_line(line) and not in_table[i] and not _is_table_rule(line):
            parts = [part.strip() for part in line.strip().strip("|").split("|") if part.strip()]
            cleaned = "；".join(parts) if parts else line.replace("|", "")
            out_lines.append(cleaned)
        else:
            out_lines.append(line)
    return "\n".join(out_lines)


def fill_citation_empty_table_cells(text: str) -> str:
    """引用标签剥离后，表格单元格不得空白；表头按列义补齐，正文空单元格才回填章节正文。"""
    header_fallback = ["事项", "响应要求", "服务措施", "执行记录", "依据来源", "交付物"]
    out_lines = []
    raw_lines = text.splitlines()
    for line_index, line in enumerate(raw_lines):
        stripped = line.strip()
        if stripped.startswith("|") and stripped.endswith("|") and not _is_table_rule(stripped):
            parts = stripped.strip("|").split("|")
            if any(not part.strip() for part in parts):
                next_line = raw_lines[line_index + 1].strip() if line_index + 1 < len(raw_lines) else ""
                is_header = bool(re.match(r"^\|?\s*:?-{2,}", next_line))
                fixed = []
                for cell_index, part in enumerate(parts):
                    if part.strip():
                        fixed.append(part)
                    elif is_header:
                        fixed.append(" " + (header_fallback[cell_index] if cell_index < len(header_fallback) else "说明") + " ")
                    else:
                        # Empty table cells are not evidence of a response.
                        fixed.append(" ")
                line = "|" + "|".join(fixed) + "|"
        out_lines.append(line)
    return "\n".join(out_lines)


def infer_table_basis_cells(text: str) -> str:
    """仅在“合规条款”表内补齐依据来源；依据名从本节上下文动态提取，不写死项目/机构名。"""
    lines = text.splitlines()
    out_lines: list[str] = []
    in_compliance_table = False
    for index, line in enumerate(lines):
        stripped = line.strip()
        is_table = stripped.startswith("|") and stripped.endswith("|")
        next_line = lines[index + 1].strip() if index + 1 < len(lines) else ""
        if is_table and "合规条款" in stripped and re.match(r"^\|?\s*:?-{2,}", next_line):
            in_compliance_table = True
            out_lines.append(line)
            continue
        if in_compliance_table and (not is_table):
            in_compliance_table = False
        if in_compliance_table and is_table and "详见对应章节正文" in stripped and not _is_table_rule(stripped) and "合规条款" not in stripped:
            parts = stripped.strip("|").split("|")
            subject = " ".join(part.strip() for part in parts[:-1])
            context = "\n".join(lines[max(0, index - 30):index])
            quoted = re.findall(r"《([^》]{2,60})》", context)
            basis = ""
            if "招投标法" in subject:
                basis = next((f"《{name}》" for name in quoted if "招投标法" in name), "招标文件评标与合规条款")
            elif "第三方披露" in subject or "安全协议" in subject:
                basis = next((f"《{name}》" for name in quoted if "安全协议" in name), "招标文件信息安全与保密条款")
            elif "保密" in subject or "泄露" in subject:
                basis = next((f"《{name}》" for name in quoted if "保密" in name), "保密协议及招标文件保密条款")
            if basis:
                parts[-1] = " " + basis + " "
                line = "|" + "|".join(parts) + "|"
        out_lines.append(line)
    return "\n".join(out_lines)


def _opening_subject(title: str) -> str:
    pairs = (
        (("故障", "应急"), "应急体系"), (("重保", "驻场"), "驻场服务安排"),
        (("团队", "人员"), "服务团队"), (("沟通",), "沟通机制"),
        (("保密", "合规"), "保密合规体系"), (("成果", "交付"), "交付保障机制"),
        (("评分",), "评分响应方案"), (("DBA",), "DBA服务方案"),
        (("维保", "巡检", "执行标准"), "运维服务体系"), (("服务",), "服务方案"),
    )
    for words, subject in pairs:
        if any(word in title for word in words):
            return subject
    return "本节方案"


def deformalize_section_openings(markdown: str) -> str:
    """非第 1 节禁止机械地用「本项目…」开篇。保留事实，只替换起始主语。"""
    lines = markdown.splitlines()
    section_index = 0
    pending_title = ""
    pending_heading = -1
    for index, line in enumerate(lines):
        stripped = line.strip()
        heading = re.match(r"^#{1,6}\s*(\d+(?:\.\d+)*)\s+(.+)$", stripped)
        if heading:
            section_index += 1
            pending_title = heading.group(2).strip()
            pending_heading = index
            continue
        if pending_heading < 0 or not stripped or stripped.startswith(("#", "|", "---")):
            continue
        first_content_index = index
        if section_index > 1 and stripped.startswith("本项目"):
            subject = _opening_subject(pending_title)
            replaced = re.sub(
                r"^本项目(针对|面向|聚焦|严格|在|将|所|的)?",
                lambda m: subject + (m.group(1) or ""),
                stripped,
                count=1,
            )
            replaced = replaced.replace(subject + "所", "我司所")
            lines[first_content_index] = replaced
        pending_heading = -1
    return "\n".join(lines)


def sanitize_markdown(markdown: str, *, preserve_unnumbered_headings: bool = False) -> str:
    """整册 markdown 出口净化（标题行/表格行结构保留，只处理正文行内的内部标记与噪声）。"""
    markdown = unwrap_quoted_tables(markdown)
    markdown = normalize_written_markdown(markdown, preserve_unnumbered_headings=preserve_unnumbered_headings)
    markdown = preserve_table_citation_labels(markdown)
    out = strip_internal_markers(markdown)
    out = clean_internal_scars_and_ai_noise(out)
    out = normalize_markdown_noise(out, keep_bold=True)
    out = enforce_export_consistency(out)
    lines = []
    for line in out.splitlines():
        if _REVIEW_MARK.match(line):
            continue
        if _HR.match(line) and not line.strip().startswith("|"):
            continue
        line = _QUOTE_PREFIX.sub("", line)
        lines.append(line.rstrip())
    out = "\n".join(lines)
    out = re.sub(r"\n{3,}", "\n\n", out)
    out = fill_citation_empty_table_cells(out)
    out = infer_table_basis_cells(out)
    out = deformalize_section_openings(out)
    out = clean_orphan_pipe_lines(out)
    out = strip_literal_stars(out)
    return out
