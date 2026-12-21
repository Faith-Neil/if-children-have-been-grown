# 为什么有这个文件：L3 写后静默自愈（ISSUE-083 PR-2 §4.4）——
# 模型输出后立即以确定性规则修正自称、机械前缀、表格占位与伪标题，
# 不靠模型自觉；正文层绝不单独再造一套硬污染词删除（见 §4.4 第 5 条）。
from __future__ import annotations

import re
from typing import Any

# ---------------------------------------------------------------- 保护区间
# `[标:…]` 招标原文引文、引号内原文、合同条款引用一律不改写。
_TENDER_QUOTE = re.compile(r"\[标:[^\]\n]*\]")
_QUOTED = re.compile(r"[「『\"“][^」』\"”\n]{0,400}[」』\"”]")
_CONTRACT_REF = re.compile(r"(?:合同|承诺函|招标文件)[^。\n]{0,20}(?:条款|附件|约定|引用)[^\n]{0,60}")

# 句首/主语位置的自称（乙方仅在指投标人口径时替换——按词表不区分语境时，
# 受保护区间与「乙方（中标人）」类法律原文引用天然不命中）。
# 只排除拉丁词边界误伤；「我方在/本公司建立/乙方负责」等后接中文谓语是正常替换对象。
_SELF_NAMES = re.compile(r"(?<![A-Za-z0-9_])(?:我方|本方|我公司|本公司|乙方)(?![A-Za-z0-9_])")

# 机械应答前缀：行首/句首「我方应答：完全响应」「响应：满足」等。
_MECHANICAL_PREFIX = re.compile(
    r"(?:^|(?<=[。！？\n]))\s*(?:我方|我公司|投标人)?\s*(?:应答|响应)\s*[:：]\s*"
    r"(?:完全响应|完全满足|满足|响应|完全应答)[。，,；;]?\s*",
)

_PSEUDO_HEADING = re.compile(r"^(#{3,6}\s+|(?:\d+\.){2,}\d*\s+|\d+[、.]\s+)(?P<body>.+?)\s*$")
_SENTENCE_END = re.compile(r"[。！？!?；;:：）)】\]”'\"']$")
_PIPE_ROW = re.compile(r"^\s*\|.*\|\s*$")
_TABLE_RULE = re.compile(r"^\s*\|?[\s:|-]+\|?[\s:|-]*$")
_PLACEHOLDER_CELL = re.compile(r"待[^，。|;]{0,10}(?:补充|填写|完善|确认)|占位|XXX+|xxxx+|＿{2,}|_{3,}")


def bidder_self_name(workflow: dict | None) -> str:
    """投标人自称口径：公司配置（导出设置/公司名）优先，默认「我公司」，不写死。"""
    wf = workflow or {}
    settings = wf.get("export_settings") or {}
    if isinstance(settings, dict):
        configured = str(settings.get("bidder_self_name") or settings.get("self_name") or "").strip()
        if configured:
            return configured
    return "我公司"


def _protected_spans(text: str) -> list[tuple[int, int]]:
    spans = [match.span() for match in _TENDER_QUOTE.finditer(text)]
    spans += [match.span() for match in _QUOTED.finditer(text)]
    spans += [match.span() for match in _CONTRACT_REF.finditer(text)]
    spans.sort()
    return spans


def _outside_protected(text: str, spans: list[tuple[int, int]], start: int, end: int) -> bool:
    return all(end <= s or start >= e for s, e in spans)


def _unify_self_name(text: str, name: str) -> tuple[str, int]:
    if name in ("我方", "本方", "我公司", "本公司", "乙方"):
        # 目标名本身在替换集合内时跳过同形替换，避免无谓改写计数。
        pass
    spans = _protected_spans(text)
    out: list[str] = []
    last = 0
    count = 0
    for match in _SELF_NAMES.finditer(text):
        if not _outside_protected(text, spans, match.start(), match.end()):
            continue
        if match.group(0) == name:
            continue
        out.append(text[last:match.start()])
        out.append(name)
        last = match.end()
        count += 1
    out.append(text[last:])
    return "".join(out), count


def _strip_mechanical_prefix(text: str) -> tuple[str, int]:
    def repl(match: re.Match) -> str:
        prefix_char = text[max(0, match.start() - 1):match.start()]
        return "\n" if prefix_char == "\n" or match.group(0).startswith("\n") else ""

    stripped, count = _MECHANICAL_PREFIX.subn("", text)
    # 句首删除后可能留下孤立的承接空白行。
    stripped = re.sub(r"\n{3,}", "\n\n", stripped)
    return stripped, count


def _collapse_table_placeholders(text: str) -> tuple[str, int]:
    """表格单元格内超长占位符收敛为 `[待人工补充]`。
    拍板红线（封板 #6）：仅当单元格确实包含占位符标记（`[待人工补充…]` /
    `[表格占位符…]` / `[资质占位符…]` / `【待人工补充…】` / 待填写/待确认/XXX 等）
    且超长时才收敛；无占位符的普通长单元格（实施/验收说明等）严禁截断。"""
    lines = text.splitlines()
    changed = 0
    for index, line in enumerate(lines):
        if not _PIPE_ROW.match(line) or _TABLE_RULE.match(line):
            continue
        inner = line.strip().strip("|")
        cells = inner.split("|")
        rebuilt: list[str] = []
        touched = False
        for cell in cells:
            raw = cell.strip()
            if len(raw) > 16 and _PLACEHOLDER_CELL.search(raw):
                rebuilt.append(" [待人工补充] ")
                touched = True
            else:
                rebuilt.append(cell if cell.startswith(" ") or not raw else " " + raw + " ")
        if touched:
            changed += 1
            lines[index] = "|" + "|".join(rebuilt) + "|"
    return "\n".join(lines), changed


def _demote_pseudo_headings(text: str) -> tuple[str, int]:
    """整句式/超长伪标题降级为正文行并补句号；正式章标题（# / ##）不动。"""
    lines = text.splitlines()
    changed = 0
    for index, line in enumerate(lines):
        match = _PSEUDO_HEADING.match(line.strip())
        if not match:
            continue
        body = match.group("body").strip()
        if not body:
            continue
        sentence_style = bool(re.search(r"[。！？；;，,]", body)) or len(body) > 24 or body.endswith(("：", ":"))
        if not sentence_style:
            continue
        # 剥掉伪标题自带的编号/井号前缀（与 docx_markdown._demote_to_para 同语义）。
        body = re.sub(r"^(?:第?[一二三四五六七八九十百]+[章节部分篇]|\d+(?:\.\d+)*)[、.\s]+", "", body).strip() or body
        if not _SENTENCE_END.search(body):
            body += "。"
        lines[index] = body
        changed += 1
    return "\n".join(lines), changed


def heal_section_body(text: str, *, workflow: dict | None = None,
                      bidder_name: str | None = None) -> tuple[str, dict[str, Any]]:
    """L3 写后静默自愈：模型输出后、落盘前调用。

    红线：本层严禁一刀切删除全大写英文+下划线/数字组合或 `sql\\w+`——
    MON_GET_DATABASE / HADR_STATE / SQL0964C / APT_CONFIG_FILE 等合法工程指令
    原样保留；跨产品事实记号净化只在 §3.7 RAG 切片入 Prompt 前执行。
    """
    body = str(text or "")
    name = str(bidder_name or "").strip() or bidder_self_name(workflow)
    report: dict[str, Any] = {"bidder_self_name": name, "actions": {}}
    body, count = _strip_mechanical_prefix(body)
    report["actions"]["mechanical_prefix"] = count
    body, count = _unify_self_name(body, name)
    report["actions"]["self_name"] = count
    body, count = _collapse_table_placeholders(body)
    report["actions"]["table_placeholders"] = count
    body, count = _demote_pseudo_headings(body)
    report["actions"]["pseudo_headings"] = count
    report["changed"] = bool(sum(report["actions"].values()))
    return body, report
