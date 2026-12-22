# 为什么有这个文件：统一生成、解析与断链扫描跨章动态节号锚点 [[ref:task_id]]。
# 它解决什么问题：编辑台重排目录后章号漂移导致静态引用断链；防止导出稿残留内部锚点标记；
# 同时为自由正文中的“第 X.Y 节”引用提供外部文献白名单豁免的断链扫描。

import re
from typing import Any

# 锚点模式：[[ref:task_123]] 或 [[ref:任何不含方括号字符的ID]]
_REF_PATTERN = re.compile(r"\[\[ref:([^\[\]]+?)\]\]")
# 章节号引用模式：第 4 节 / 第 1.2.3 节 / 第1.2节 / X.Y 节（含无点号一级章）
_SECTION_REF_PATTERN = re.compile(r"第\s*(\d+(?:\.\d+)*)\s*节")
# 外部文献前置词白名单（关键词须与引用紧邻且同属一句才豁免，详见 _EXEMPT_MAX_GAP）
_EXEMPT_PREFIXES = (
    "招标文件", "采购文件", "磋商文件", "询价文件", "比选文件", "谈判文件",
    "技术规范", "需求书", "任务书", "合同", "协议", "附件", "附表", "前附表",
    "须知", "评标办法", "评分表", "标准", "规范", "GB", "ISO", "IEC",
    "法", "条例", "规定", "办法", "细则",
)
# 豁免判定窗口：白名单关键词末端与 "第 X.Y 节" 的 "第" 之间的最大间隔字符数。
# 真实外部引用形态为「招标文件第 X 节」「合同第 X 节」「GB 标准第 X 节」，关键词与引用紧邻；
# 而散文中的噪声词（如"另有规定"）与后续引用之间通常隔有整句或长距离。
_EXEMPT_MAX_GAP = 8
# 句末标点：关键词与引用之间出现句末标点即判定分属两句，不豁免
_SENTENCE_ENDINGS = ("。", "！", "？", "；", "\n")


def format_section_ref(task_id: str) -> str:
    """生成跨章动态锚点标记。"""
    return f"[[ref:{task_id}]]"


def _build_task_index(outline: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """建立 task_id -> heading 的实时索引。"""
    index: dict[str, dict[str, Any]] = {}
    for heading in (outline or {}).get("headings") or []:
        task_id = str(heading.get("task_id") or "").strip()
        if task_id:
            index[task_id] = heading
    return index


def resolve_section_refs(
    text: str,
    outline: dict[str, Any],
    *,
    for_docx_hyperlink: bool = False,
) -> tuple[str, list[dict[str, Any]]]:
    """将文本中的 [[ref:task_id]] 动态锚点替换为实时章号。

    行为：
    - 命中有效 task_id 时替换为 heading["number"]；自动折叠相邻重复的 "第"/"节"
      （例如 "详见第 [[ref:task_1]] 节" 渲染为 "详见第 2.3 节"）。
    - task_id 不存在（被删节）时安全替换为 "相关章节"，不裸露标记，并追加断链审计。
    - for_docx_hyperlink=True 时不在此处替换，保留原始标记供 docx 渲染层转为
      指向 _Sec_<task_id> 书签的 Word 原生超链接（由 infra/docx_style 负责）。

    返回 (resolved_text, audit_entries)。
    """
    if for_docx_hyperlink:
        return text, []

    index = _build_task_index(outline)
    audit: list[dict[str, Any]] = []

    def _replace(match: re.Match[str]) -> str:
        task_id = match.group(1).strip()
        heading = index.get(task_id)
        if heading is not None:
            number = str(heading.get("number") or "").strip()
            if number:
                return number
        # 被删节或编号缺失：安全回退，不暴露内部锚点
        audit.append({"kind": "dangling_anchor", "task_id": task_id})
        return "相关章节"

    resolved = _REF_PATTERN.sub(_replace, text or "")
    # 折叠因替换产生的重复量词：第 第 / 节 节 / 第 X 节 节 -> 第 X 节
    resolved = re.sub(r"第\s*第\s*", "第", resolved)
    resolved = re.sub(r"节\s*节\s*", "节", resolved)
    resolved = re.sub(r"第\s*(\d+(?:\.\d+)*)\s*节\s*节", r"第 \1 节", resolved)
    return resolved, audit


def scan_internal_section_refs(
    content: str,
    outline: dict[str, Any],
) -> list[dict[str, Any]]:
    """扫描自由正文中的内部节号引用断链。

    - 匹配 "第 X 节" / "第 X.Y 节" / "第X.Y节" 模式（含一级章与三级 "X.Y.Z"）。
    - 命中前视 20 字白名单（招标文件/合同/标准等）时标记 exempt，不计断链。
    - 目标节号不在当前 outline 正式标题集合中时记为 broken。
    - 返回审计条目列表，每项含 kind / section_ref / position / context / exempt_prefix。
    """
    valid_numbers: set[str] = set()
    for heading in (outline or {}).get("headings") or []:
        num = str(heading.get("number") or "").strip()
        if num:
            valid_numbers.add(num)

    results: list[dict[str, Any]] = []
    text = content or ""
    for match in _SECTION_REF_PATTERN.finditer(text):
        section_ref = match.group(1)
        start = match.start()
        # 前置词白名单豁免：关键词须与引用紧邻（间隔 <= _EXEMPT_MAX_GAP）且间隔段不含句末标点。
        # 真实外部引用为「招标文件第 X 节」的紧邻形态；散文噪声词（如"另有规定。…"）
        # 与后续引用之间隔有句末标点或长距离，不触发豁免，防止跨引用豁免污染。
        search_start = max(0, start - (_EXEMPT_MAX_GAP + 12))
        prefix = text[search_start:start]
        exempt_prefix = ""
        for p in _EXEMPT_PREFIXES:
            kw_pos = prefix.rfind(p)
            if kw_pos < 0:
                continue
            segment = prefix[kw_pos + len(p):]
            if len(segment) > _EXEMPT_MAX_GAP:
                continue
            if any(end in segment for end in _SENTENCE_ENDINGS):
                continue
            exempt_prefix = p
            break
        is_valid = section_ref in valid_numbers
        context_start = max(0, start - 30)
        context_end = min(len(text), match.end() + 20)
        entry: dict[str, Any] = {
            "kind": "internal_section_ref",
            "section_ref": section_ref,
            "position": start,
            "context": text[context_start:context_end].replace("\n", " "),
            "valid": is_valid,
        }
        if exempt_prefix:
            entry["exempt"] = True
            entry["exempt_prefix"] = exempt_prefix
        elif not is_valid:
            entry["broken"] = True
        results.append(entry)
    return results
