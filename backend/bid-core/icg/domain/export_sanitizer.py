# 为什么有这个文件：导出 .docx 前的确定性净化管道（export_sanitizer）。
# 它解决什么问题：
# 1. 剥离模型在正文首行重复输出的节标题（真机 24/30 节重复）；
# 2. 清除内部标记：[标:...]、[片:...]、[证:...] 引用、[medium] 风险标签、32 位十六进制文档 ID、「需要核对」核验标记；
# 3. 收敛 Markdown 残留：<br>、---、$$、孤立 **、反引号，防止源码裸露进 Word；
# 4. 在写入 docx 前对整册 markdown 做最后统一净化，与编辑台保持同一份真相源（编辑台看到什么，导出就是什么，只是更干净）。

from __future__ import annotations

import re

# 内部引用标记：[标:xxx]、[片:xxx]、[证:xxx]（允许中文冒号）
_CITATION = re.compile(r"\[(?:标|片|证)[:：][^\]\n]{0,80}\]")
_CITATION_LABELED = re.compile(r"\[(?:标|片|证)[:：]([^\]\n]{0,80})\]")
# 风险等级标签：[medium]、[high]、[low]（大小写不敏感）
_RISK_TAG = re.compile(r"\[(?:high|medium|low)\]", re.IGNORECASE)
# 32 位十六进制文档/chunk ID
_HEX_ID = re.compile(r"(?<![0-9a-fA-F])[0-9a-f]{32}(?![0-9a-fA-F])")
# 核验标记行
_REVIEW_MARK = re.compile(r"^\s*需要核对\s*$")
# HTML 换行
_BR = re.compile(r"<br\s*/?>", re.IGNORECASE)
# 数学块/孤立美元符号
_DOLLAR = re.compile(r"(?<![A-Za-z0-9_])\${1,2}(?![A-Za-z0-9_])")
# 水平分割线（单独一行 --- 或 ***，但表格分隔行 |---| 除外）
_HR = re.compile(r"^\s*(?:-{3,}|_{3,}|\*{3,})\s*$")
# Markdown 强调符号（导出 Word 不允许裸源码；只去符号，不删文字）
_MD_STRONG = re.compile(r"\*\*([^*\n]+)\*\*")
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
                label = (match.group(1) or "").strip()
                if label and not re.fullmatch(r"[0-9a-fA-F]{16,32}", label):
                    return label
                return "" if is_header else "详见对应章节正文"

            line = _CITATION_LABELED.sub(repl, line)
        lines.append(line)
    return "\n".join(lines)


def enforce_export_consistency(text: str) -> str:
    """只做与项目事实无关的模板噪声清理；业务数字/SLA/年限由生成侧与 Verifier 负责。"""
    # CVE-2025-XXXX 是模型常见的过期模板占位，不是真实漏洞编号；真实 CVE 编号不碰。
    return text.replace("CVE-2025-XXXX", "最新披露的相关安全漏洞")


def inject_scoring_scorecard(markdown: str, scoring_rules: list[dict] | None) -> str:
    """在评分对照节开头补齐 30/30/20/20 四大评分项的显性小节标题与加分规则。"""
    if not scoring_rules:
        return markdown
    lines = markdown.splitlines()
    for index, line in enumerate(lines):
        if not re.match(r"^#{1,3}\s*\d+\s+.*评分对照", line.strip()):
            continue
        following = "\n".join(lines[index:index + 80])
        if "昆航DBA服务需求" in following and "数据库每月巡检" in following:
            return markdown
        section_no = (re.match(r"^#{1,3}\s*(\d+)", line.strip()) or [None, "8"])[1]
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


def strip_internal_markers(text: str) -> str:
    """清除引用、风险标签、hex ID、核验标记。保留占位符【待确认】/[待人工补充]（那是给用户看的）。"""
    out = _CITATION.sub("", text)
    out = _RISK_TAG.sub("", out)
    out = _HEX_ID.sub("", out)
    return out


def normalize_markdown_noise(text: str) -> str:
    """把不适合裸露进 Word 的符号转成形：<br>→换行、$$ 清除、Markdown 强调只留文字。"""
    out = _BR.sub("\n", text)
    out = _DOLLAR.sub("", out)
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


def sanitize_body(text: str, *, title: str = "") -> str:
    """节级净化：剥重复标题 → 清内部标记 → 收敛 markdown 噪声 → 清核验标记行。"""
    out = strip_duplicate_title(str(text or ""), title)
    out = normalize_written_markdown(out)
    out = strip_internal_markers(out)
    out = clean_internal_scars_and_ai_noise(out)
    out = normalize_markdown_noise(out)
    lines = []
    for line in out.splitlines():
        if _REVIEW_MARK.match(line):
            continue
        if _HR.match(line):
            continue
        line = _MD_HEADING.sub("", line)
        lines.append(line.rstrip())
    out = "\n".join(lines)
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out.strip()


# ---------------------------------------------------------------- ISSUE-065 确定性写作清洗
_PIPE_VARIANTS = str.maketrans({"⎮": "|", "｜": "|"})
_AI_META = re.compile(r"无任何虚构与夸大|不引用历史项目[、，].*不编造人员数量或能力参数|不编造人员数量或能力参数")
_INTERNAL_ANNOTATION = re.compile(r"[（(]\s*按标[:：][^）)]*[）)]")
_DUPLICATE_WORD = re.compile(r"([\u4e00-\u9fff]{2,6})([、，,；;])\1\2")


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


def repair_broken_markdown_tables(text: str) -> str:
    """修复表格单元格硬换行造成的断表，并补标准分隔行与表格上下空行。"""
    lines = normalize_table_pipe_chars(text).splitlines()
    rows: list[str] = []
    index = 0
    active_width: int | None = None
    while index < len(lines):
        line = lines[index]
        stripped = line.strip()
        if not stripped.startswith("|"):
            rows.append(line)
            active_width = None
            index += 1
            continue
        if _is_table_rule(stripped):
            active_width = max(1, _cell_count(stripped))
            rows.append(line)
            index += 1
            continue
        if active_width is None:
            active_width = max(1, _cell_count(stripped))
        width = active_width
        current = stripped
        index += 1
        while index < len(lines):
            if current.endswith("|") and _cell_count(current) >= width:
                break
            probe = lines[index].strip()
            if not probe or probe.startswith("#"):
                break
            if probe.startswith("|") and probe.endswith("|") and _cell_count(probe) >= width:
                break
            if not _continuation_closes(lines, index):
                break
            piece = re.sub(r"^\d{1,2}[.)、]\s*", "", probe.strip())
            if piece:
                # 列边界：续行第一段只属于当前未闭合单元格；第一段之后出现的 `|`
                # 是后续列分隔符，必须原样保留，不能再折叠成单元格文本。
                if "|" in piece:
                    first, rest = piece.split("|", 1)
                    first = first.strip()
                    if first:
                        current = current.rstrip() + ("；" if not current.endswith("；") else "") + first
                    current = current.rstrip() + " | " + rest.strip()
                else:
                    current = current.rstrip() + ("；" if not current.endswith("；") else "") + piece.strip()
            index += 1
        if "|" in current:
            cells = [re.sub(r"\s+", " ", cell).strip() for cell in current.strip().strip("|").split("|")]
            current = "| " + " | ".join(cells) + " |"
        rows.append(current)
    fixed: list[str] = []
    in_table = False
    for pos, line in enumerate(rows):
        stripped = line.strip()
        pipe = stripped.startswith("|") and stripped.endswith("|")
        rule = _is_table_rule(stripped)
        if pipe and not in_table:
            if fixed and fixed[-1].strip():
                fixed.append("")
            in_table = True
        if pipe and not rule:
            nxt = rows[pos + 1].strip() if pos + 1 < len(rows) else ""
            prev_pipe = pos > 0 and rows[pos - 1].strip().startswith("|")
            fixed.append(line)
            if not prev_pipe and nxt.startswith("|") and not _is_table_rule(nxt):
                fixed.append("| " + " | ".join("---" for _ in range(max(1, _cell_count(stripped)))) + " |")
            continue
        if not pipe and in_table:
            if stripped:
                fixed.append("")
            in_table = False
        fixed.append(line)
    return "\n".join(fixed)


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
    """章内独立二级标题重排为连续 `N.1/N.2`；目录真实标题与连续 SOP 步骤列表不受影响。"""
    parent = str(chapter_number or "").split(".")[0]
    if not parent.isdigit():
        return str(text or "")
    protected = set(protected_headings or set())
    lines = str(text or "").splitlines()
    out = list(lines)
    expected = 1
    for index, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped in protected or stripped.startswith(("|", "- ", "* ", ">")):
            continue
        match = re.match(r"^(#{1,6})\s*(\d+(?:\.\d+)*|\d+)[.、]?\s+(\S.{0,48})$", stripped)
        prefix = ""
        title = ""
        if match:
            prefix, title = match.group(1), match.group(3).strip()
        else:
            match = re.match(r"^(\d+(?:\.\d+)*)[.、]?\s+(\S.{0,42})$", stripped)
            bounded = (index == 0 or not lines[index - 1].strip()) and (index + 1 == len(lines) or not lines[index + 1].strip())
            if match and bounded and not re.search(r"[。；;！？]$", match.group(2)):
                title = match.group(2).strip()
            elif not match:
                # 未编号短标题：空行后出现、无句读、下一行是正文或表格。
                prev_blank = index > 0 and not lines[index - 1].strip()
                following = ""
                for probe in lines[index + 1:index + 4]:
                    if probe.strip():
                        following = probe.strip()
                        break
                if (prev_blank and following and 2 <= len(stripped) <= 36
                        and not re.search(r"[。；;，,：:！？、]$", stripped)
                        and not re.match(r"^(本项目|我司|我们|按照|根据|针对|通过|建立|实施|提供|完成)", stripped)):
                    title = stripped
        if not title:
            continue
        replacement = f"{parent}.{expected} {title}"
        out[index] = (prefix + " " if prefix else "") + replacement
        expected += 1
    return "\n".join(out)


def normalize_written_markdown(text: str, *, chapter_number: str | int = "", protected_headings: set[str] | frozenset[str] | None = None) -> str:
    """ISSUE-065 逐节落库与导出共用的确定性正文规范化入口。"""
    out = dedupe_tender_quote_blocks(str(text or ""))
    out = repair_broken_markdown_tables(out)
    out = clean_internal_scars_and_ai_noise(out)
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
                        fixed.append(" 详见对应章节正文 ")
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


def sanitize_markdown(markdown: str) -> str:
    """整册 markdown 出口净化（标题行/表格行结构保留，只处理正文行内的内部标记与噪声）。"""
    markdown = normalize_written_markdown(markdown)
    markdown = preserve_table_citation_labels(markdown)
    out = strip_internal_markers(markdown)
    out = clean_internal_scars_and_ai_noise(out)
    out = normalize_markdown_noise(out)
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
    return out
