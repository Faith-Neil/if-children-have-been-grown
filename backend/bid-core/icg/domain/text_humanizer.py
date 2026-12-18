"""生成后置确定性去痕器（humanizer pass，ISSUE-079）。

为什么有这个文件：模板拼接与大模型写作会在正文中留下机械痕迹——重复片段、
中文叠词病句、星号冒号引导小标题、悬空占位与起承转合废句。这些痕迹是
「AI 味」的直接来源，且导出层不应承担内容级清洗责任。

它解决什么问题：在写作链路末端做确定性去痕——只删机械重复与病句，
绝不篡改任何真实 SLA 数值、技术栈版本号与表格结构。所有规则跨行业通用，
不含任何样本专名。

分层原则：本模块是**内容层**去痕（重复片段/叠词/废句/悬空占位）；
星号→标题/加粗的渲染归导出层（export_sanitizer）。本模块会把意外残留的
`*短语：*`/ `**短语：**` 行首小标题规范化为标准编号外的小节引导句或纯文本，
避免字面星号流入导出层。
"""
from __future__ import annotations

import re

# ---------------------------------------------------------------- 起承转合废句与 AI 八股高频空词
# 只删除整句级别的模板化起收句，不做词级替换（避免误伤正常表述）。
_AI_OPENER_PATTERNS = [
    re.compile(r"^(?:我们|我方)?将构建统一、稳定、可扩展[^。\n]{0,60}。(?=\s|$)", re.MULTILINE),
    re.compile(r"^本节与前文[^。\n]{0,50}?形成有机(?:协同|联动)[^。\n]{0,30}。(?=\s|$)", re.MULTILINE),
    re.compile(r"^本节内容与前述章节[^。\n]{0,50}。(?=\s|$)", re.MULTILINE),
]
# 「本项目严格遵循……」可能是真实合规承诺的开头，不允许整句盲删。
# 只有不含具体标准/法规/等级/量化指标的空洞套话才清除；含等保三级、ITSS、
# 具体国标编号、法规名称或明确 SLA/比例承诺时原样保留实质承诺。
_STRICT_COMPLIANCE_OPENER = re.compile(
    r"^(?:本项目|本方案|我公司|我方)?(?:严格遵循|充分响应|始终秉承|全面贯彻)[^。\n]{0,80}。(?=\s|$)",
    re.MULTILINE,
)
_SUBSTANTIVE_COMMITMENT = re.compile(
    r"等保\s*(?:[一二三四五六七八九十\d]+)\s*级|ITSS|ITIL|ISO\s*\d+|IEC\s*\d+|"
    r"GB\s*/?\s*T?\s*\d+|GB/T\s*\d+|《[^》\n]{2,80}》|"
    r"网络安全法|数据安全法|个人信息保护法|密码法|保密法|招标投标法|政府采购法|"
    r"\d+(?:\.\d+)?\s*(?:分钟|小时|个工作日|工作日|天|日|周|个月|月|年|%|％|名|人|次|份|套|个)|"
    r"每(?:日|天|周|月|季度|半年|年)|"
    r"(?:[一二三四五六七八九十\d]+级|甲级|乙级|A级|B级|C级)|"
    r"(?:故障|迁移|割接|部署|安装调试|调优|安全加固|培训|文档交付|通过验收|验收合格|巡检|备份|恢复)"
)

# 段尾悬空占位：只删除明确无内容的模板示例占位（字面「具体项」或空标签）。
# 具名缺口（如「实际监控接口地址」）是真实人工待补信息，句中、段尾、独立行都必须完整保留。
_DANGLING_PLACEHOLDER = re.compile(r"\[待人工补充(?:(?:[：:]\s*具体项\s*)|(?:[：:]?\s*))\]")

# 星号冒号引导小标题：行首的 `*短语：*` 或 `**短语：**`
_STAR_HEADING = re.compile(r"^(?:\s*)\*{1,2}([^*\n]{2,40})\*{1,2}[ \t]*[:：]?\s*$", re.MULTILINE)
# 行内残余的 `*...*` 包裹（非乘号 7*24/5*8 场景）
_INLINE_STAR_SPAN = re.compile(r"(?<![\d*])\*{1,2}([^*\n]{1,60})\*{1,2}(?![\d*])")

# 中文叠词病句：2-6 字名词短语紧邻重复（如「服务团队团队」「运维团队团队」）。
# 保守规则：仅在重复单元为 2-4 个汉字且整体不构成合法词（叠音词如「人人」「事事」为 1 字，不覆盖）时处理。
_REPEAT_SUFFIX = re.compile(r"([\u4e00-\u9fff]{2,4})(\1)(?=[\u4e00-\u9fff，。；：、]|$)")

# 模板拼贴重复：同一段内「短语A：内容；短语A：」或紧邻重复的引导短语。
_DUP_LEADIN = re.compile(r"([一-鿿]{2,12}[：:][^；。\n]{0,80}[；;])\s*\1?")

# 内部机器承诺键泄露（ISSUE-082）：承诺账本 sha 键与点号命名空间键不得进入交付正文，
# 含其括号包裹形态，如「技术规范b9fd67b2」「（sla.response）」「redline.908e5b68」。
_MACHINE_KEY = re.compile(
    r"[（(【\[]?\s*(?:"
    r"(?:sla|redline|headcount|frequency|warranty|deliverable|service_duration|delivery_deadline"
    r"|technical_spec|qualification_or_case|commitment)\.[0-9a-zA-Z_.]{1,40}"
    r"|技术规范[0-9a-zA-Z_]{4,24}"
    r")\s*[)）】\]]?"
)
# 模型偶发用中文方括号输出占位符：统一规范为导出层识别的人工补录占位符。
_CN_PLACEHOLDER = re.compile(r"【\s*待人工补充\s*[：:]\s*([^】\n]{0,80}?)】")


def _fix_reduplication(text: str) -> str:
    """消除「服务团队团队」型叠词：仅当短语以名词后缀收尾且重复紧邻时合并。"""
    def _merge(match: re.Match) -> str:
        unit = match.group(1)
        # 常见名词后缀单元才合并（团队/体系/机制/方案/平台/系统/流程/服务/管理等），
        # 避免误伤「研究研究」「商量商量」等合法动词重叠（本场景为书面标书，极少出现）。
        if unit[-1] in "队系制案台统程务理度网链层库心部组段点线面体":
            return unit + match.group(0)[len(unit) * 2:]
        return match.group(0)

    return _REPEAT_SUFFIX.sub(_merge, text)


def _normalize_star_headings(text: str) -> str:
    """行首星号冒号小标题规范化为无星号的加粗引导句（去掉星号，保留文字与冒号）。"""
    return _STAR_HEADING.sub(lambda m: m.group(1).strip() + "：", text)


def _strip_inline_stars(text: str) -> str:
    """清除行内残余星号包裹（保留内容文字）。不触碰数字间乘号（7*24）。"""
    previous = None
    out = text
    # 多轮处理嵌套/相邻情形
    for _ in range(3):
        if out == previous:
            break
        previous = out
        out = _INLINE_STAR_SPAN.sub(lambda m: m.group(1), out)
    return out


def _dedupe_template_collage(text: str) -> str:
    """消除同段内重复拼贴的完整引导标签；分级标签与表格单元格不得误并。

    标签只能从行首或 `；/。/，/,` 后的明确句段边界提取，且按最长完整标签精确比较。
    因此「一级响应时限」与「二级响应时限」是不同标签；表格行逐单元格独立处理，
    不跨列寻找重复。
    """
    boundary_label = re.compile(r"(?:(?<=^)|(?<=[；。，,;]))[ 	]*([一-鿿A-Za-z0-9]{2,12}[：:])", re.MULTILINE)

    def dedupe_segment(segment: str) -> str:
        matches = list(boundary_label.finditer(segment))
        if len(matches) < 2:
            return segment
        seen: dict[str, int] = {}
        removals: list[tuple[int, int]] = []
        for match in matches:
            label = match.group(1)
            # 只接受含中文字符的自然语言引导标签；HH:MM 时刻与 IPv6 分段不是标签。
            if not re.search(r"[一-鿿]", label):
                continue
            start, end = match.span(1)
            previous = seen.get(label)
            if previous is not None and start - previous <= 100:
                removals.append((start, end))
            else:
                seen[label] = start
        if not removals:
            return segment
        out = segment
        for start, end in sorted(removals, reverse=True):
            out = out[:start] + out[end:]
        return out

    out_lines: list[str] = []
    for line in text.splitlines():
        if "|" in line:
            out_lines.append("|".join(dedupe_segment(cell) for cell in line.split("|")))
        else:
            out_lines.append(dedupe_segment(line))
    return "\n".join(out_lines)


def _remove_ai_openers(text: str) -> str:
    """清理空洞套话；含事实/SLA/技术义务的句子保留或仅剥离无损前缀。"""

    def clean_sentence(match: re.Match) -> str:
        sentence = match.group(0)
        if not _SUBSTANTIVE_COMMITMENT.search(sentence):
            return ""
        # 可无损拆分时只去掉套话前缀；逗号/分号必须位于书名号、括号、引号外部。
        depth = 0
        quote_close = ""
        split_at = -1
        pairs = {"《": "》", "（": "）", "(": ")"}
        closers = set(pairs.values())
        quote_pairs = {"“": "”", '"': '"', "「": "」"}
        for index, char in enumerate(sentence):
            if quote_close:
                if char == quote_close:
                    quote_close = ""
                continue
            if char in quote_pairs:
                quote_close = quote_pairs[char]
                continue
            if char in pairs:
                depth += 1
                continue
            if char in closers:
                depth = max(0, depth - 1)
                continue
            if depth == 0 and char in ("，", ",", "；", ";"):
                split_at = index
                break
        if split_at >= 0:
            prefix, suffix = sentence[:split_at], sentence[split_at + 1:]
            if _SUBSTANTIVE_COMMITMENT.search(prefix):
                return sentence
            suffix = suffix.strip()
            if suffix:
                return suffix
        return sentence

    out = _STRICT_COMPLIANCE_OPENER.sub(clean_sentence, text)
    for pattern in _AI_OPENER_PATTERNS:
        out = pattern.sub(clean_sentence, out)
    return out


def _clean_dangling_placeholders(text: str) -> str:
    """删除段尾悬空的旧式「[待人工补充：...]」占位（保留三类结构化占位符）。"""
    return _DANGLING_PLACEHOLDER.sub("", text)


def humanize_text(text: str) -> str:
    """对单节正文做确定性去痕。只删机械痕迹，不改事实内容。

    处理顺序：模板拼贴去重 → 叠词修复 → 星号小标题规范化 → 行内星号清除
    → AI 起承废句删除 → 悬空占位清理 → 多余空行压缩。
    """
    value = str(text or "")
    if not value.strip():
        return value
    value = _dedupe_template_collage(value)
    value = _fix_reduplication(value)
    value = _normalize_star_headings(value)
    value = _strip_inline_stars(value)
    value = _remove_ai_openers(value)
    value = _clean_dangling_placeholders(value)
    value = _CN_PLACEHOLDER.sub(lambda m: "[待人工补充：" + m.group(1).strip() + "]", value)
    value = _MACHINE_KEY.sub("", value)
    # 压缩 3 个及以上连续换行为 2 个
    value = re.sub(r"\n{3,}", "\n\n", value)
    # 清理行尾空格
    value = re.sub(r"[ \t]+\n", "\n", value)
    return value


def humanize_chapters(chapters: list[dict]) -> dict:
    """对整卷章节列表批量去痕，返回审计摘要。绝不修改表格行结构。"""
    stats = {"sections": 0, "changed": 0, "chars_removed": 0}
    for chapter in chapters or []:
        content = str((chapter or {}).get("content") or "")
        if not content.strip():
            continue
        cleaned = humanize_text(content)
        stats["sections"] += 1
        if cleaned != content:
            stats["changed"] += 1
            stats["chars_removed"] += len(content) - len(cleaned)
            chapter["content"] = cleaned
    return stats
