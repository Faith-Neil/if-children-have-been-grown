# 为什么有这个文件：技术分册只抽取技术服务方案里要响应的事项。
# 它解决什么问题：目录标题和技术评分按语义留下，不靠整行标题或顿号；开标、评标、报价和表格碎片不进矩阵。

from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from icg.domain.domain import new_id

SPEC_LINE = re.compile(r"^(?:★\s*)?(\d+(?:\.\d+){0,3})[\s.、．]+(\S.{0,80})$")
LIST_SPLIT = re.compile(r"[、；;]")
LIST_HINT = re.compile(r"(?:应|须|需)(?:当)?(?:包含|包括)|(?:评分内容|详细评分|技术评分)\s*[:：]")
SKIP_TITLE = re.compile(r"定义|封面|目录|报价|价格|客观分|资质|资格|证书|社保|发票|照片")
PLAIN_SKIP = re.compile(r"^(封面|目录|目\s*录)$")
CHAPTER_TITLE = re.compile(r"^(?:第[0-9一二三四五六七八九十]+[章节篇]\s*)?(技术服务方案|服务方案|技术方案)$")
DROP = re.compile(
    r"评标|开标|投标函|投标保证金|保证金|招标代理|废标条件|资格|报价|价格|联合体|定标|投诉|"
    r"纪律|资金来源|踏勘|样品|法定代表人|授权委托|关联企业|股东|股权|中标候选人|公示|"
    r"澄清|异议|履约担保|投标有效期|语言文字|计量单位|转包|分包|评标委员会|公共资源交易|"
    r"电子签名|解密|投标文件|招标文件的|是否接受|是否采用|项目概况|项目联系|联系电话|"
    r"资金落实|最高投标限价|招标公告|投标截止|开标一览|投标人须知|合同授予|标包|"
    r"中标通知|投标预备|否决其投标|评分标准|分值构成"
)
FORMAT_HEAD = re.compile(r"投标文件格式|响应文件组成|编制顺序|按以下顺序编制")


# ---------------------------------------------------------------- 格式/样表区识别（ISSUE-079）
# 招标文件末尾的「投标文件格式/响应文件格式/格式范本/填写样表」区域是投标人填写模板，
# 其中的示例占位数值（样表 SLA、人数、证书示例）不是正式技术需求。一旦穿透为技术条款，
# 样表值会与正文需求章节的正式 SLA/人员事实冲突。这里做文档级区域识别：
# 区域起点为格式附录标题行，终点为强结构标题（评标办法/合同条款/需求章节），
# 供抽取挂载、清洗分流与事实预填统一消费；规则完全跨行业通用，不含任何样本专名。
_FORMAT_ZONE_START = re.compile(
    r"^\s*(?:第[一二三四五六七八九十百\d]+[章节篇]\s*[、.．]?\s*)?"
    r"(?:投标文件格式|响应文件格式|投标文件格式范本|投标函格式|报价文件格式|资格证明文件格式|格式范本)"
    r"(?:\s*[（(][^）)]{1,12}[）)])?\s*[：:]?\s*$"
)
_FORMAT_ZONE_END = re.compile(
    r"^\s*(?:第[一二三四五六七八九十百\d]+[章节篇]\s*[、.．]?\s*)?"
    r"(?:评标办法|评分办法|评审办法|合同条款|合同主要条款|采购需求|技术需求|招标需求|服务需求|项目需求)"
    r"(?:书|部分)?(?:\s*[（(][^）)]{1,12}[）)])?\s*[：:]?\s*$"
)
# 目录行的点线引导符/尾部页码永不成区域标题（如「第六章 投标文件格式…………64」）。
_TOC_LEADER_OR_PAGE = re.compile(r"(?:(?:[.·‥…⋯]\s*){2,}\d{0,4}|\s+\d{1,4}\s*(?:页)?)\s*$")


def _format_zone_start_line(line: str) -> bool:
    """独立成行的格式附录标题才开启样表区；目录行、内联提及与页码行一律拒绝。"""
    text = str(line or "").strip()
    return bool(text and not _TOC_LEADER_OR_PAGE.search(text) and _FORMAT_ZONE_START.match(text))


def _format_zone_end_line(line: str) -> bool:
    """独立成行的强结构章节标题才关闭样表区；目录行/页码行一律拒绝。"""
    text = str(line or "").strip()
    return bool(text and not _TOC_LEADER_OR_PAGE.search(text) and _FORMAT_ZONE_END.match(text))


ZoneRanges = list[tuple[int, int]]
ZoneOffsets = list[ZoneRanges]


def format_zone_offsets(pages: list[str]) -> ZoneOffsets:
    """逐页返回格式/样表区的精确 `(start, end)` 字符区间列表。

    区域自独立格式附录标题行行首起，至独立强结构标题行行首前结束；可跨页延续，
    也允许同一页内多次开闭。只有独占一行的明确标题才触发：含目录引导符或尾部页码的
    目录行绝不开启/关闭区域，正文偶然提及「投标文件格式」也不开启区域。
    """
    offsets: ZoneOffsets = []
    in_zone = False
    for raw_page in pages or []:
        text = str(raw_page or "")
        ranges: ZoneRanges = []
        zone_start = 0 if in_zone else None
        pos = 0
        for line in text.splitlines(keepends=True):
            line_start = pos
            stripped = line.strip()
            if stripped:
                if in_zone and zone_start is not None and _format_zone_end_line(stripped):
                    if line_start > zone_start:
                        ranges.append((zone_start, line_start))
                    in_zone = False
                    zone_start = None
                if not in_zone and _format_zone_start_line(stripped):
                    in_zone = True
                    zone_start = line_start
            pos += len(line)
        if in_zone and zone_start is not None and len(text) > zone_start:
            ranges.append((zone_start, len(text)))
        offsets.append(ranges)
    return offsets


def mask_format_zones(pages: list[str]) -> list[str]:
    """把格式/样表区字符替换为等长空白，供模型输入剔除样表且保持页内位置锚点。"""
    masked: list[str] = []
    for text, ranges in zip(pages or [], format_zone_offsets(pages)):
        if not ranges:
            masked.append(text)
            continue
        chars = list(text)
        for start, end in ranges:
            for index in range(max(0, start), min(len(chars), end)):
                if chars[index] not in ("\n", "\r"):
                    chars[index] = " "
        masked.append("".join(chars))
    return masked


def _coerce_zone_ranges(zone_entry, text: str) -> ZoneRanges:
    """规范化逐页区间；兼容旧版 int/None 页粒度表示，避免存量调用方误读。"""
    if zone_entry is None:
        return []
    if isinstance(zone_entry, int):
        return [(0 if zone_entry == 0 else min(zone_entry, len(text)), len(text))] if text else []
    ranges: ZoneRanges = []
    for item in zone_entry or []:
        try:
            start, end = item
        except (TypeError, ValueError):
            continue
        start = max(0, min(int(start), len(text)))
        end = max(start, min(int(end), len(text)))
        if end > start:
            ranges.append((start, end))
    return ranges


def _index_in_ranges(index: int, ranges: ZoneRanges) -> bool:
    return any(start <= index < end for start, end in ranges)


def quote_in_format_zone(pages: list[str], page: int, quote: str, offsets: list | None = None) -> bool:
    """引文是否确定落在格式/样表区内。

    优先用完整引文定位，再用去空白规范化全文定位。只有全部匹配位置都在样表区间内
    才返回 True；区外/区内同时命中或无法消歧时保守返回 False，绝不误删正式条款。
    """
    if not pages or not page or page < 1 or page > len(pages):
        return False
    zone = offsets if offsets is not None else format_zone_offsets(pages)
    if page - 1 >= len(zone):
        return False
    text = str(pages[page - 1] or "")
    ranges = _coerce_zone_ranges(zone[page - 1], text)
    probe = str(quote or "").strip()
    if not ranges or not probe:
        return False

    def all_indices(haystack: str, needle: str) -> list[int]:
        out: list[int] = []
        cursor = 0
        while needle:
            index = haystack.find(needle, cursor)
            if index < 0:
                break
            out.append(index)
            cursor = index + 1
        return out

    punctuation = str.maketrans({"（": "(", "）": ")", "：": ":", "，": ",", "；": ";"})
    normalized_text = text.translate(punctuation)
    normalized_probe = probe.translate(punctuation)
    indices = all_indices(normalized_text, normalized_probe)
    if indices:
        return all(_index_in_ranges(index, ranges) for index in indices)

    compact_chars: list[str] = []
    compact_to_original: list[int] = []
    for index, char in enumerate(normalized_text):
        if not char.isspace():
            compact_chars.append(char)
            compact_to_original.append(index)
    compact_page = "".join(compact_chars)
    compact_probe = re.sub(r"\s+", "", normalized_probe)
    if len(compact_probe) < 6:
        return False
    compact_indices = all_indices(compact_page, compact_probe)
    if not compact_indices:
        return False
    original_indices = [compact_to_original[index] for index in compact_indices if index < len(compact_to_original)]
    return bool(original_indices) and all(_index_in_ranges(index, ranges) for index in original_indices)


NUMBERED_CHILD = re.compile(r"^(?:\d+(?:\.\d+)*|[一二三四五六七八九十]+)[、.．]")
REJECT_LINE = re.compile(r"废标|否决|无效投标|投标无效")
SERVICE = re.compile(
    r"服务|维保|巡检|故障|监控|备份|恢复|升级|补丁|优化|性能|培训|应急|保密|质保|保修|"
    r"值守|整改|交付|现场|健康|数据库|中间件|操作系统|虚拟化|可用性|安全|知识|验收|"
    r"运维|实施|响应时限|响应时间|日志|架构|切换|演练"
)


@dataclass
class TechnicalClause:
    text: str
    page: int
    quote: str
    kind: str
    number: str = ""
    sources: list[dict] = field(default_factory=list)
    extract_source: str = ""
    role: str = "response_mount"
    extra: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.sources:
            self.sources = [{"page": self.page, "quote": self.quote, "kind": self.kind}]


def _matter_key(text: str) -> str:
    body = re.sub(r"^★?\s*\d+(?:\.\d+)*\s*", "", text.strip())
    body = re.sub(r"[\s、，,；;。.（）()【】\[\]/]", "", body)
    if body.endswith("服务") and len(body) > 4:
        body = body[:-2]
    return body


def _same(left: str, right: str) -> bool:
    if not left or not right:
        return False
    if left == right:
        return True
    short, long = (left, right) if len(left) <= len(right) else (right, left)
    return len(short) >= 4 and short in long


def _point(part: str, first: bool) -> str:
    text = part.strip().strip("。．.）)】」")
    text = re.sub(r"等$", "", text).strip()
    if first and "的" in text:
        text = text.rsplit("的", 1)[-1].strip()
    text = re.sub(r"^(和|及|与|或)+", "", text).strip()
    return text


def _noise(text: str) -> bool:
    compact = re.sub(r"[\s|]+", "", text)
    if len(compact) < 2:
        return True
    if text.count("|") >= 2 or re.fullmatch(r"[\d\s.、|★]+", text):
        # ISSUE-069：含真实分值形态的表格行不是噪声（DeepDOC 线性化评分表全是管道行）。
        if SCORE_VALUE.search(text) or SCORING_REVIEW_HINT.search(text):
            return False
        return True
    return False


def _service_title(text: str) -> str:
    """长句收成目录标题。评分要点本身已经很短时保持原词。"""
    title = re.sub(r"^[★\d.\s、．]+", "", text).strip(" |")
    title = re.split(r"[|。；;]", title)[0].strip()
    if len(title) <= 24:
        return title
    matched = SERVICE.search(title)
    if matched is None:
        return title[:24].strip()
    start = max(0, matched.start() - 6)
    return title[start:matched.end() + 8].strip("，,、的将应需为")[:24] or title[:24]


def _kept(text: str) -> bool:
    if SKIP_TITLE.search(text):
        return False
    if _scoring_exempt(text):
        return True
    if _noise(text) or DROP.search(text):
        return False
    return SERVICE.search(text) is not None


def split_subjective(line: str) -> list[str]:
    hint = LIST_HINT.search(line)
    if not hint or "|" in line or DROP.search(line) or SKIP_TITLE.search(line):
        return []
    enumeration = line[hint.end():].strip("：: ")
    if re.search(r"[，,。].+|从而|同时|以便|对于", enumeration):
        return []
    points = [_point(part, index == 0) for index, part in enumerate(LIST_SPLIT.split(enumeration))]
    if len(points) < 2 or not all(2 <= len(point) <= 40 and _kept(point) for point in points):
        return []
    return points



_TOC_DOT_LEADER = re.compile(r"[.…·]{4,}")
_TOC_CHAPTERS = re.compile(r"第[0-9一二三四五六七八九十百]+[章节篇]")
# 完整废标判定谓语：表格正文行出现「否决/无效/废标」处置即视为真实红线，不是表头碎片。
_REJECTION_DECISION = re.compile(r"否决其投标|按无效投标|作无效投标|无效投标处理|予以废标|按废标|废标处理|拒绝其投标")


def toc_noise_line(line: str) -> bool:
    """目录页噪声行：点线引导符或连续两个以上章/节名连排（如「第一章 招标公告 第二章 投标人须知」）。
    这类行即使含「无效/废标」字眼也只是目录条目，不是废标条款本体（ISSUE-061 实证噪声）。"""
    if _TOC_DOT_LEADER.search(line):
        return True
    # 含管道符的多列条款号/表头碎片（如「3.2.3 3.3.1 3.4.1 支付方式 投标有效期 | ……」）：
    # 条款表按行拆出时的表头残渣，不是废标红线本体（ISSUE-063 实证噪声）。
    # 但含完整废标判定的表格正文行必须保留（终审复核）：「3.2.3 | 投标保证金 | 未缴纳保证金的，否决其投标」
    # 是真实红线，不能因管道符+条款号形式被误丢；判定特征是出现「否决/无效/废标」的处置谓语。
    if line.count("|") >= 2 and re.search(r"\d+\.\d+", line):
        if not _REJECTION_DECISION.search(line):
            return True
    return len(_TOC_CHAPTERS.findall(line)) >= 2 and len(line) <= 80


def capture_pre_drop_lines(pages: list[str]) -> dict[str, list[str]]:
    """在 DROP 生效前抄下格式行和废标行。返回的条款列表不因此增加。"""
    format_lines: list[str] = []
    rejection_lines: list[str] = []
    collecting = False
    for text in pages:
        for raw in str(text).splitlines():
            line = raw.strip()
            if not line:
                continue
            if FORMAT_HEAD.search(line):
                collecting = True
                if line not in format_lines:
                    format_lines.append(line)
            elif collecting:
                if NUMBERED_CHILD.search(line) or SPEC_LINE.match(line):
                    if line not in format_lines:
                        format_lines.append(line)
                else:
                    collecting = False
            if REJECT_LINE.search(line) and DROP.search(line) and line not in rejection_lines:
                if not toc_noise_line(line):
                    rejection_lines.append(line)
    return {"format_lines": format_lines, "rejection_lines": rejection_lines}


def normalize_rejection_pair(text: str, quote: str) -> tuple[str, str]:
    """修复废标条目 text/quote 正反义错位（实证 {"text": "允许再分包", "quote": "不允许"}）：
    quote 是残缺短否定（不/未/禁止/不得 开头且不足 6 字）时，否定词必须并回 text，
    否则否定被截断反转后整条红线含义颠倒。"""
    clean_text = str(text or "").strip()
    clean_quote = str(quote or "").strip()
    if not clean_text or not clean_quote:
        return clean_text, clean_quote
    if len(clean_quote) <= 5 and re.match(r"^(?:不允许|不得|禁止|不应|不能|不|未)", clean_quote):
        if not clean_text.startswith(clean_quote) and not re.match(r"^(?:不|未|禁|应|须|需)", clean_text):
            # 否定词与被否定的动词词干重叠时去叠词：quote「不允许」+ text「允许再分包」→「不允许再分包」。
            # 词干是否定词之后的动词部分：「不允许」的词干是「允许」（只剥否定字），
            # 「不得/禁止」本身已含否定谓语、无词干可剥。
            if clean_quote.startswith(("不", "未")) and len(clean_quote) > 1:
                stem = clean_quote[1:]
            else:
                stem = ""
            tail = clean_text[len(stem):] if stem and clean_text.startswith(stem) else clean_text
            joined = clean_quote + tail
            if len(joined) <= 40:
                return joined, clean_quote
    # 完整句 quote 场景（实证 text=「接受联合体投标」 quote=「本招标项目不接受联合体投标」）：
    # quote 是长句、text 是事项名且 quote 中出现「不/未+text」的否定形态时，
    # 否定词必须并入 text，否则红线被读反（不接受 → 接受）。
    if len(clean_quote) > 5 and not re.match(r"^(?:不|未|禁|应|须|需)", clean_text):
        for neg in ("不", "未"):
            if f"{neg}{clean_text}" in clean_quote:
                merged = f"{neg}{clean_text}"
                if len(merged) <= 40:
                    return merged, clean_quote
    return clean_text, clean_quote


# ---- ISSUE-069 T01：确定性评分表抽取（表头状态机） ----
# 抽取器版本：解析逻辑升级时递增，随 workflow 落盘供 parse_review 提示重解析。
# tech-extract-3：列感知评分表解析（裸数字分值列/跨页续表/一格一行）+ 角色锚定身份抽取（ISSUE-076）。
EXTRACTOR_VERSION = "tech-extract-4"

_SCORE_PAREN = re.compile(r"[（(]\s*(\d+(?:\.\d+)?)\s*分(?!贝)\s*[）)]")
_SCORE_RANGE = re.compile(r"(\d+(?:\.\d+)?)\s*[-~～—]\s*(\d+(?:\.\d+)?)\s*分(?!贝)")
_SCORE_GAIN = re.compile(r"得\s*(\d+(?:\.\d+)?)\s*分(?!贝)")
_SCORE_TIME_BOUNDARY = r"(?!贝|[\d]|\s*(?:\d+(?:\.\d+)?\s*秒|钟|半))"
SCORE_CONNECT_SOURCE = (
    r"(?:(?:分值|本项|该项)\s*(?:为|计|占)|(?<!\w)为|(?<![预设审统合估共小总计算])计|占)"
    r"\s*(\d+(?:\.\d+)?)\s*分" + _SCORE_TIME_BOUNDARY
)
SCORE_CONNECT = re.compile(SCORE_CONNECT_SOURCE)
_SCORE_CONNECT = SCORE_CONNECT
_SCORE_TOTAL_LABEL_SOURCE = (
    r"(?:分值\s*(?:[：:]|为)\s*|本项\s*为\s*|该项\s*为\s*|满分\s*[：:]?\s*|最高\s*[：:]?\s*)"
    r"(\d+(?:\.\d+)?)\s*分" + _SCORE_TIME_BOUNDARY
)
_SCORE_TOTAL_LABEL = re.compile(_SCORE_TOTAL_LABEL_SOURCE)
SCORE_VALUE = re.compile(
    r"[（(]\s*\d+(?:\.\d+)?\s*分\s*[）)]"
    r"|\d+(?:\.\d+)?\s*[-~～—]\s*\d+(?:\.\d+)?\s*分"
    r"|得\s*\d+(?:\.\d+)?\s*分"
    r"|" + SCORE_CONNECT_SOURCE +
    r"|" + _SCORE_TOTAL_LABEL_SOURCE
)
_SCORING_HINT = re.compile(r"评分|得分|分值|评分标准|评分因素|评审因素|细则")
SCORING_REVIEW_HINT = re.compile(r"独立评审|横向对比|得\s*\d+(?:\.\d+)?\s*分")
_SCORING_TABLE_HEAD = re.compile(r"评分因素|评审因素|评分标准|评审标准|评分表|评审表|评标办法前附表|前附表|详细评审|打分")
_PART_CONTEXT = re.compile(r"(技术部分|商务部分|价格部分)")
_PART_VOLUMES = {"技术部分": "technical", "商务部分": "business", "价格部分": "price"}
_PART_TOTAL = re.compile(r"^[\d.\s、．()（）]*(技术部分|商务部分|价格部分)[（(]?\s*\d+(?:\.\d+)?\s*分?\s*[）)]?$")
_SUBJECTIVE_HINT = re.compile(r"详尽|合理|针对|完善|优劣|方案|保障|承诺|措施|理解|巡检|应急|服务")
_OBJECTIVE_ONLY = re.compile(r"投标报价|价格分|报价得分|资质|业绩|证书|社保|纳税|财务")
_REVIEW_METHOD_ONLY = re.compile(r"^(独立评审|横向对比|集体评审|比较评审)$")


def _project_paren_score_match(text: str):
    """标题/行首括号分值才是项目总分；细则中的档位或按次括号分值不优先。"""
    for matched in _SCORE_PAREN.finditer(text):
        prefix = text[:matched.start()]
        head = re.sub(r"^\d+(?:\.\d+)*[、.．\s]*", "", prefix).strip(" ，,；;。|")
        if not head:
            return matched
        if len(head) > 30 or re.search(r"[，,。；;：:]", prefix):
            continue
        if re.search(r"每|符合|达到|优秀|良好|一般|较差|合格|不合格|满足|计|扣", head):
            continue
        return matched
    return None


def _project_total_score_matches(text: str) -> list:
    """显式项目总分匹配：分值/本项/该项/满分/最高，或标题与行首括号分值。"""
    candidates = list(_SCORE_TOTAL_LABEL.finditer(text))
    paren = _project_paren_score_match(text)
    if paren is not None:
        candidates.append(paren)
    return sorted(candidates, key=lambda matched: matched.start())


def project_total_scores(text: str) -> list[float]:
    """按原文顺序返回显式项目总分；供规则抽取与模型核验共用。"""
    values: list[float] = []
    for matched in _project_total_score_matches(text):
        value = float(matched.group(1))
        if value not in values:
            values.append(value)
    return values


def _project_total_score_match(text: str):
    matches = _project_total_score_matches(text)
    return matches[0] if matches else None


def _score_match(text: str):
    """返回实际用于该项分值的那一个原文匹配；项目总分优先于按次/条件给分。"""
    matched = _project_total_score_match(text)
    if matched is not None:
        return matched
    for pattern in (_SCORE_PAREN, _SCORE_RANGE, _SCORE_GAIN, SCORE_CONNECT):
        matched = pattern.search(text)
        if matched:
            return matched
    return None


def _score_match_value(matched) -> float | None:
    if matched is None:
        return None
    group = 2 if matched.re is _SCORE_RANGE else 1
    return float(matched.group(group))


def _score_of(text: str) -> float | None:
    """评分单元格/短句的分值：区间形态取上限（0-2分 → 2）。"""
    return _score_match_value(_score_match(text))


def _strip_score(text: str, score_match=None) -> str:
    """只移除实际用作该评分项总分的原文片段，绝不清空细则中的按次给分。"""
    matched = score_match or _score_match(text)
    if matched is None:
        out = text
    else:
        out = text[:matched.start()] + text[matched.end():]
    return out.strip(" ，,；;。()（）|")


def _objective_row(line: str) -> bool:
    return bool(_OBJECTIVE_ONLY.search(line)) and not _SUBJECTIVE_HINT.search(line)


_SCORING_AREA_HINT = re.compile(r"评标办法|评分标准|评审标准|综合评分|详细评审|评分细则|评审因素|评分因素|评分表|评审表")
_NON_SCORING_AREA_HEAD = re.compile(
    r"^\s*(?:第[一二三四五六七八九十百千万0-9]+[章节篇部分]\s*)?"
    r"(?:合同(?:条款|主要条款|格式|协议书)|技术(?:规格|规范|需求|要求|标准和要求)|(?:项目|采购|服务|商务)(?:需求|要求)|"
    r"(?:服务|项目|质量|履约|交付)?验收(?:要求|标准|办法|流程|方案|方式|条件)?|服务考核(?:要求|标准|办法)?|"
    r"投标文件格式|附件|附表|投标人须知|投标须知)"
    r"(?:(?:及|与)[一-鿿]{1,12})*"
    r"(?:\s*$|[：:（(]|\s)"
)


def _non_scoring_area_heading(line: str) -> bool:
    """明确的非评分章节结构标题；带分值的评分项绝不被当作章节边界。"""
    from icg.domain.scoring_table import is_scoring_block_heading

    text = str(line or "").strip()
    scoring_heading = is_scoring_block_heading(text)
    markdown = bool(re.match(r"^#{1,6}\s+", text))
    text = re.sub(r"^#{1,6}\s+", "", text).rstrip("#").strip()
    compact = re.sub(r"[\s|]+", "", text)
    matched = _NON_SCORING_AREA_HEAD.match(text)
    score = SCORE_VALUE.search(text)
    if not matched:
        # An actual Markdown heading is a section boundary, except when
        # explicitly naming scoring or its technical/business/price subpart,
        # or itself bearing the score of a scoring item.
        return bool(markdown and not score and not scoring_heading
                    and compact not in {"技术部分", "商务部分", "价格部分"})
    # A score table may be introduced as an appendix headed by scoring.
    if re.match(r"^(?:附件|附表)", text) and (scoring_heading or _SCORING_AREA_HINT.search(text)):
        return False
    chapter_prefixed = bool(re.match(r"^\s*第[一二三四五六七八九十百千万0-9]+[章节篇部分]\s*", text))
    if score and score.start() < matched.end():
        return False
    if chapter_prefixed and (score or len(compact) > 40):
        return True
    return len(compact) <= 40 and not score


def _part_total_context(line: str) -> str:
    compact = re.sub(r"[\s|]+", "", str(line or ""))
    matched = _PART_TOTAL.match(compact)
    return matched.group(1) if matched else ""


def _scoring_area_start(line: str) -> bool:
    """混排抽取的评分区起点：评分章节词、评分表头或分区总分；分区总分形态与状态机一致。"""
    from icg.domain.scoring_table import is_scoring_block_heading

    text = str(line or "").strip()
    compact = re.sub(r"[\s|]+", "", text)
    if is_scoring_block_heading(text) or _SCORING_AREA_HINT.search(text):
        return True
    if _SCORING_TABLE_HEAD.search(text) and ("|" in text or len(compact) <= 30):
        return True
    return bool(_PART_TOTAL.match(compact))


def _same_physical_scoring_line(left: dict | None, right: dict | None) -> bool:
    return bool(left and right and left.get("page") == right.get("page")
                and left.get("line") is not None and left.get("line") == right.get("line"))


def distinct_scoring_sources(left: dict | None, right: dict | None, left_quote: str = "", right_quote: str = "") -> bool:
    """Different proven row/cell identities are independent unless same exact
    source text is an evidenced OCR duplicate. Never fuzzy-merge by labels."""
    if not left or not right:
        return False
    if left.get("file_id") and right.get("file_id") and left["file_id"] != right["file_id"]:
        return True
    if _same_physical_scoring_line(left, right):
        return left.get("cell", 0) != right.get("cell", 0)
    return not (left_quote and right_quote and _quote_key(left_quote) == _quote_key(right_quote))


def extract_scoring_rows(pages: list[str], *, include_non_mountable: bool = False) -> list[TechnicalClause]:
    """列感知评分表解析（scoring_table）优先，原表头状态机补漏。

    ISSUE-076：裸数字分值列、跨页合并单元格续表、一格一行变体由列映射解析覆盖；
    原状态机保留处理 CQ 式父子层级（14分父项下辖 0-2 分子项）与「得N分」形态。
    去重按评分项身份（_same 含前缀包含）：命中时状态机行的更长 score_item（带父项前缀）
    与空缺元数据并入列解析行，绝不重复计行。
    """
    from icg.domain.scoring_table import parse_scoring_tables, canonical_scoring_item

    def scoring_identity(text: str) -> str:
        # ISSUE-084 终验 P0-3：跨源身份先看规范项名——拼接格变体（项名＋合计分值＋明细后缀）
        # 与干净标题行归一身份，否则同一评分项在矩阵里双源并存、正文双倍重复写作。
        return _matter_key(canonical_scoring_item(text))

    def same_scoring_item(left: str, right: str) -> bool:
        """评分项身份：精确相等，或父前缀变体（服务方案-日常巡检方案）尾段与对方相等。
        不用子串包含——父子层级中「服务质量保证措施」与「服务质量保证措施-服务规范措施」
        是两个独立评分行，子串包含会让父行吸走子行。"""
        if not left or not right:
            return False
        if left == right:
            return True
        for prefixed, plain in ((left, right), (right, left)):
            if "-" in prefixed and prefixed.rsplit("-", 1)[-1] == plain:
                return True
        return False

    def loose_scoring_item(left: str, right: str) -> bool:
        for prefixed, plain in ((left, right), (right, left)):
            if len(plain) >= 3 and "-" not in prefixed and prefixed.startswith(plain):
                return True
            if (len(plain) >= 3 and "-" not in prefixed and plain in prefixed
                    and re.match(r"^(?:根据|依据|按照|结合|针对|对)", prefixed)):
                return True
        return False

    def mergeable_loose(clause: TechnicalClause, existing: TechnicalClause, left: str, right: str) -> bool:
        if not loose_scoring_item(left, right):
            return False
        if clause.extract_source == existing.extract_source or clause.page != existing.page:
            return False
        c_score, e_score = clause.extra.get("score"), existing.extra.get("score")
        if c_score is not None and e_score is not None and float(c_score) != float(e_score):
            return False
        c_quote, e_quote = str(clause.quote or ""), str(existing.quote or "")
        if not c_quote or not e_quote:
            return False
        return c_quote[:30] in e_quote or e_quote[:30] in c_quote or c_quote == e_quote

    table_rows, _audit = parse_scoring_tables(pages, include_non_mountable=include_non_mountable)
    found: list[TechnicalClause] = []
    for scoring_row in table_rows:
        found.append(TechnicalClause(
            text=scoring_row.item, page=scoring_row.page, quote=scoring_row.quote or scoring_row.item,
            kind="scoring", extract_source="scoring_table",
            extra={
                "score_item": scoring_row.item, "score": scoring_row.score, "criteria": scoring_row.criteria,
                "category": scoring_row.category, "volume": scoring_row.volume, "response_mode": scoring_row.response_mode,
                # ISSUE-084 §3.1：评分五件套与分区标签随行入矩阵——镜像大纲排节、目视锚定
                # 与评分备注形式约束闭环（form_requirements）都直接消费这些字段。
                "part_name": scoring_row.part_name, "scoring_physical_row": scoring_row.physical_row,
                "parent_summary": scoring_row.parent_summary,
                "sub_items": scoring_row.sub_items,
                "required_phrases": scoring_row.required_phrases,
                "remarks_constraints": scoring_row.remarks_constraints,
                "cross_references": scoring_row.cross_references,
                "evidence_format": scoring_row.evidence_format,
                "grading_rubric": scoring_row.grading_rubric,
            },
        ))
    machine_rows = _extract_scoring_rows_state_machine(pages, include_non_mountable=include_non_mountable)
    for clause in machine_rows:
        # OCR may split the score cell into the next physical line. The
        # state machine can then name the whole previous pipe row, losing
        # the actual factor. Bind it only when the unresolved column row
        # and standalone adjacent score line match exactly.
        if "|" in clause.text and re.fullmatch(r"(?:分值[：:]?\s*)?\d+(?:\.\d+)?\s*分", str(clause.quote or "").strip()):
            candidates = []
            page_lines = str(pages[clause.page - 1] or "").splitlines() if 1 <= clause.page <= len(pages) else []
            for pending in _audit.get("unresolved_rows") or []:
                line = pending.get("line")
                if (pending.get("page") == clause.page and isinstance(line, int) and 0 < line < len(page_lines)
                        and _quote_key(pending.get("quote") or "") == _quote_key(clause.text)
                        and page_lines[line].strip() == str(clause.quote or "").strip()):
                    candidates.append(pending)
            if len(candidates) == 1:
                pending = candidates[0]
                old_quote = clause.quote
                clause.text = pending["item"]
                clause.quote = pending["quote"] + "\n" + old_quote
                clause.extra["score_item"] = pending["item"]
                clause.extra["criteria"] = pending.get("criteria") or ""
                clause.extra["part_name"] = pending.get("part") or ""
                clause.extra["scoring_group"] = False
                clause.extra["scoring_physical_row"] = {key: pending[key] for key in ("page", "table", "line", "cell", "part")}
                clause.sources = [{"page": clause.page, "quote": clause.quote, "kind": "scoring"}]
            elif any(pending.get("page") == clause.page for pending in _audit.get("unresolved_rows") or []):
                continue  # unbound score is not a source-proven factor
        # A standalone grand total cannot lend its score to a preceding row.
        if re.fullmatch(r"(?:总分|评分总分|合计分值|合计)[（(:：]?\s*\d+(?:\.\d+)?\s*分[）)]?", re.sub(r"\s+", "", clause.quote or "")):
            continue
        # For an explicit score-column row, the column parser owns the label and
        # score. The state machine can mistake award conditions for another item.
        if clause.extra.get("scoring_physical_row") and any(
            row.page == clause.page and row.extract_source == "scoring_table"
            and (row.quote == clause.quote or _same_physical_scoring_line(
                row.extra.get("scoring_physical_row"), clause.extra.get("scoring_physical_row")))
            for row in found
        ):
            continue
        keys = {
            scoring_identity(clause.extra.get("score_item") or ""),
            scoring_identity(clause.text),
        } - {""}
        def volume_conflicts(existing: TechnicalClause) -> bool:
            if include_non_mountable and distinct_scoring_sources(
                    existing.extra.get("scoring_physical_row"), clause.extra.get("scoring_physical_row"),
                    existing.quote, clause.quote):
                return True
            # ISSUE-084 §3.2 尾项 #1：scoring_volume 不同的同名评分行（技术部分 团队配置(4分)
            # 与商务部分 团队配置(4分)）绝不合并互吞；任一方缺省不拦截（存量状态机行无 volume）。
            # ISSUE-084 封板 P0：无分区上下文时状态机把 volume 缺省为 technical——缺省值不算
            # 已确认，不得与已确认的 business/price 行分裂为两份重复评分项。
            left = str(clause.extra.get("volume") or "")
            right = str(existing.extra.get("volume") or "")
            if not (left and right and left in {"technical", "business", "price"}
                    and right in {"technical", "business", "price"} and left != right):
                return False
            if clause.extra.get("volume_defaulted") or existing.extra.get("volume_defaulted"):
                return False
            return True

        if clause.extra.get("scoring_group"):
            # 父项分组行必须保留独立承载总分；不能用“服务方案”短名前缀并入首个子项。
            hit = next(
                (existing for existing in found
                 if not volume_conflicts(existing)
                 and any(key == scoring_identity(existing.extra.get("score_item") or "")
                         or key == scoring_identity(existing.text)
                         for key in keys)),
                None,
            )
        else:
            hit = next(
                (existing for existing in found
                 if not volume_conflicts(existing)
                 and any(same_scoring_item(key, scoring_identity(existing.extra.get("score_item") or ""))
                         or same_scoring_item(key, scoring_identity(existing.text))
                         or mergeable_loose(clause, existing, key, scoring_identity(existing.extra.get("score_item") or ""))
                         or mergeable_loose(clause, existing, key, scoring_identity(existing.text))
                         for key in keys)),
                None,
            )
        if hit is None:
            found.append(clause)
            continue
        # 元数据合并：状态机行的父项前缀 score_item 更精确时采用；空缺字段互补。
        machine_item = str(clause.extra.get("score_item") or "")
        existing_item = str(hit.extra.get("score_item") or "")
        if machine_item and len(machine_item) > len(existing_item) and "-" in machine_item:
            hit.extra["score_item"] = machine_item
        for meta_key in ("criteria", "star", "scoring_group", "category", "volume", "response_mode"):
            value = clause.extra.get(meta_key)
            if value not in (None, "") and hit.extra.get(meta_key) in (None, ""):
                hit.extra[meta_key] = value
        # 缺省 volume 让位已确认 volume：合并后保留的一行必须携带真实分区上下文，
        # 避免商务分区行被缺省 technical 粘住而错误进入技术写作矩阵。
        if hit.extra.get("volume_defaulted") and not clause.extra.get("volume_defaulted") and clause.extra.get("volume"):
            hit.extra["volume"] = clause.extra["volume"]
            hit.extra.pop("volume_defaulted", None)
        if clause.extra.get("score") is not None and hit.extra.get("score") is None:
            hit.extra["score"] = clause.extra["score"]
    return found


def _extract_scoring_rows_state_machine(pages: list[str], *, include_non_mountable: bool = False) -> list[TechnicalClause]:
    """评分表头状态机：命中评分表头/评标办法评分区域后，数据行命中分值形态即抽出；
    区域外单行兜底仍要求评分关键词。商务/价格部分不混入技术评分。

    实证形态（ISSUE-069）：数据行只写 `（4分）/ 独立评审`、`横向对比…（0-2分）`、`得5分`，
    评分关键词仅在表头行；父子层级（14分服务方案下辖 7 个 0-2 分子项）须还原。
    单元格语义：部分总分格（技术部分（30分））与条款号格（2.2.4(1)）不是评分项，
    评分项取该行第一个跳过分值格之后的分值承载格，其余长格并入评分标准。
    """
    from icg.domain.scoring_table import detect_header, explicit_price_item, extract_remarks_constraints, part_hint_from_heading
    found: list[TechnicalClause] = []
    in_scoring = False
    part_context = ""
    table_number = 0
    section_number = ""
    idle = 0
    parent_item = ""
    parent_score: float | None = None
    mixed_entries = _embedded_mixed_entries(pages)
    mixed_lines = {(page, original) for page, original, _line, _hits, _part in mixed_entries}
    header_layout: tuple[int, dict[str, int]] | None = None
    structured_items: dict[tuple[int, str], tuple[str, float, str, tuple[int, dict[str, int]] | None]] = {}

    def part_total_cell(cell: str):
        return _PART_TOTAL.match(re.sub(r"[\s|]+", "", cell))

    for page_no, raw_page in enumerate(pages, start=1):
        page_lines = str(raw_page or "").splitlines()
        for line_index, raw in enumerate(page_lines):
            line = raw.strip()
            if not line:
                continue
            # OCR 分值噪声（1OO分/3 0 分）只规范化检测与解析面；quote 始终保留原文供追溯。
            original_line = line
            line = _normalized_embedded_score_text(line)
            compact = re.sub(r"[\s|]+", "", line)
            if len(compact) < 2:
                continue
            if _non_scoring_area_heading(line):
                in_scoring = False
                header_layout = None
                parent_item = ""
                parent_score = None
                continue
            part_hit = _PART_CONTEXT.search(line)
            if part_hit and len(compact) <= 24:
                part_context = part_hit.group(1)
                if _PART_TOTAL.match(compact):
                    in_scoring = True
                    idle = 0
                    continue
            # ISSUE-084 封板 P0：与 scoring_table 复用同一套标题分卷识别——`一、商务评分表`、
            # `商务及资质评分` 等结构/表题标题同样切换分区上下文，商务行不再被缺省成 technical。
            heading_part = part_hint_from_heading(line)
            if heading_part:
                if heading_part != part_context:
                    parent_item = ""
                    parent_score = None
                part_context = heading_part
            header_text = line[1:] if line.startswith("|") else line
            header_text = header_text[:-1] if header_text.endswith("|") else header_text
            header_cells = [cell.strip() for cell in header_text.split("|")] if "|" in line else []
            header_map = detect_header(header_cells) if header_cells and not SCORE_VALUE.search(line) else None
            if header_map or (_SCORING_TABLE_HEAD.search(line) and ("|" in line or len(compact) <= 30)):
                # Only a recognized factor/standard header authorizes repeated
                # OCR row geometry. Width includes any optional/empty columns.
                header_layout = (len(header_cells), header_map) if header_map and "factor" in header_map and "criteria" in header_map else None
                table_number += 1
                in_scoring = True
                idle = 0
                continue
            is_row = "|" in line or len(line) <= 120
            if in_scoring:
                hit_value = SCORE_VALUE.search(line)
                hit_review = SCORING_REVIEW_HINT.search(line)
                if hit_value or hit_review:
                    idle = 0
                else:
                    idle += 1
                    if idle >= 4:
                        in_scoring = False
                        header_layout = None
                        parent_item = ""
                        parent_score = None
                if not hit_value:
                    continue
            else:
                if not (SCORE_VALUE.search(line)
                        and (_SCORING_HINT.search(line) or SCORE_CONNECT.search(line) or _SCORE_TOTAL_LABEL.search(line))):
                    continue
            if not is_row:
                continue
            if _PART_TOTAL.match(compact):
                continue
            # Retain empty internal cells from merged table rows.
            table_line = line.strip()
            if table_line.startswith("|"):
                table_line = table_line[1:]
            if table_line.endswith("|"):
                table_line = table_line[:-1]
            cells = [cell.strip() for cell in table_line.split("|")]
            if "|" in line and re.fullmatch(r"\d+(?:\.\d+)+(?:\([^()]+\))?", cells[0]):
                section_number = cells[0]
            # 行内部分总分格先更新上下文（技术部分（30分）/商务部分（20分）常与本部分首项同行）。
            for cell in cells:
                matched_part = part_total_cell(cell)
                if matched_part:
                    if matched_part.group(1) != part_context:
                        # 跨分区父子层级绝不粘连：商务部分首项不得挂进技术部分父项。
                        parent_item = ""
                        parent_score = None
                    part_context = matched_part.group(1)
            normalized_line = _normalized_embedded_score_text(line)
            embedded_hits = _embedded_score_hits(normalized_line)
            if (len(line) >= 20 and len(embedded_hits) > 1
                    and (page_no, original_line) in mixed_lines
                    and "|" not in line):
                continue
            # ISSUE-084 终验 P0-2：商务/价格分区行不再解析即丢——无分值列评分表按分工红线
            # 整体让位状态机，若此处再跳过，商务资质/业绩行将没有任何解析器覆盖（结构性漏行）。
            # 行携带准确 volume 完整保留；技术挂载由下游 volume 门禁统一拦截。
            part_volume = _PART_VOLUMES.get(part_context, "")
            # 单元格归类：跳过分值格/条款号格/部分总分格；首个分值承载格为评分项。
            score_cells: list[tuple[str, float, object]] = []
            rest: list[str] = []
            for cell in cells:
                if part_total_cell(cell):
                    continue
                if re.fullmatch(r"\d+(?:\.\d+)*(?:\(\d+\))?", cell):
                    continue
                if _REVIEW_METHOD_ONLY.fullmatch(cell):
                    if len(cell) >= 2:
                        rest.append(cell)
                    continue
                cell_score_match = _score_match(cell)
                cell_score = _score_match_value(cell_score_match)
                if cell_score is not None:
                    score_cells.append((cell, cell_score, cell_score_match))
                elif len(cell) >= 4:
                    rest.append(cell)
            if not score_cells:
                continue
            label_cell, score, score_match = score_cells[0]
            label = _strip_score(label_cell, score_match)
            compact_label = re.sub(r"\s+", "", label)
            if not compact_label or len(compact_label) <= 2:
                try:
                    score_index = cells.index(label_cell)
                except ValueError:
                    score_index = 0
                previous_cells = [cell.strip() for cell in cells[:score_index] if cell.strip() and _score_match(cell) is None]
                if previous_cells:
                    fallback = re.sub(r"^\d+(?:\.\d+)*[、.．\s]*", "", previous_cells[-1]).strip(" ，,；;。")
                    if len(fallback) >= 2 and not fallback.startswith("的"):
                        label = fallback
                        compact_label = re.sub(r"\s+", "", label)
                if not compact_label or len(compact_label) <= 2:
                    # 合并行延续修复（ISSUE-084 终验 P0-2）：合并单元格纵向拆分会把分值独占一行
                    # （标题行「服务承诺」与下一行「（5分）」），向上最多两行找无分值的短标题行。
                    for back in range(line_index - 1, max(-1, line_index - 3), -1):
                        previous = page_lines[back].strip().strip("|").strip()
                        if not previous:
                            continue
                        prev_compact = re.sub(r"[\s|]+", "", previous)
                        if not prev_compact or len(prev_compact) > 30:
                            break
                        if SCORE_VALUE.search(previous) or _SCORING_TABLE_HEAD.search(previous):
                            break
                        if _PART_TOTAL.match(prev_compact) or re.fullmatch(r"[\d.\s、．()（）]+", previous):
                            break
                        if _PART_CONTEXT.fullmatch(prev_compact) or prev_compact in ("技术部分", "商务部分", "价格部分"):
                            break  # 分区标签行（技术部分）不是评分项标题，绝不借名造行。
                        candidate = re.sub(r"^\d+(?:\.\d+)*[、.．\s]*", "", previous).strip(" ，,；;。")
                        if len(candidate) >= 2 and re.search(r"[一-鿿A-Za-z]", candidate) and not candidate.startswith("的") and not _PART_CONTEXT.fullmatch(re.sub(r"[\s|]+", "", candidate)):
                            label = candidate
                            compact_label = re.sub(r"\s+", "", label)
                        break
            if compact_label.startswith("的"):
                # OCR/表格换行会把评分项主题切到上一行（如“……服务方案” + “的理解（4分）”）。
                # 分值后同一物理行常还接评分细则；先只取断行标题碎片，细则回到 criteria。
                broken_parts = re.split(r"[\s，,。；;：:|]", label, maxsplit=1)
                if len(broken_parts) == 2 and broken_parts[1].strip():
                    rest.insert(0, broken_parts[1].strip(" ，,；;。"))
                    label = broken_parts[0]
                    compact_label = re.sub(r"\s+", "", label)
                # 仅在上一行明显是未收尾的标题片段时补全；补不出完整主题则宁缺不造残缺评分项。
                prefix = ""
                for back in range(line_index - 1, max(-1, line_index - 4), -1):
                    previous = page_lines[back].strip().strip("|").strip()
                    if not previous:
                        continue
                    if "|" in previous:
                        pieces = [piece.strip() for piece in previous.strip("|").split("|") if piece.strip()]
                        previous = next((piece for piece in pieces if re.search(r"[一-鿿A-Za-z]", piece)), "")
                    previous = re.sub(r"^\d+(?:\.\d+)*[、.．\s]*", "", previous)
                    if not previous or re.search(r"[。；;！!？?]$", previous):
                        break
                    if _SCORING_TABLE_HEAD.search(previous) or _PART_TOTAL.match(re.sub(r"[\s|]+", "", previous)):
                        break
                    candidate = re.sub(r"[，,：:\s]+$", "", previous)
                    candidate = re.sub(r"[（(]\s*\d+(?:\.\d+)?\s*分\s*[）)]\s*$", "", candidate).strip()
                    if re.search(r"[一-鿿A-Za-z]", candidate):
                        prefix = candidate[-28:]
                        break
                if prefix:
                    label = (prefix + label).strip()
                    compact_label = re.sub(r"\s+", "", label)
                else:
                    continue
            if not compact_label or len(compact_label) < 2 or re.fullmatch(r"[\W_]+", compact_label):
                continue
            if len(cells) == 1:
                inline_label = re.match(r"^([^，。；;：:|\s]{2,30})[：:]\s*(.*)$", label)
                if inline_label:
                    label = inline_label.group(1)
                    inline_criteria = inline_label.group(2).strip(" ，,；;。")
                    if inline_criteria:
                        rest.insert(0, inline_criteria)
            extra_rest = [cell for cell, _sc, _match in score_cells[1:]]
            for cell in extra_rest:
                if len(cell) >= 4:
                    rest.append(cell)
            label = re.sub(r"^\d+(?:\.\d+)*[、.．\s]*", "", label).strip(" ，,；;。")
            if not label and rest:
                label = re.sub(r"^\d+(?:\.\d+)*[、.．\s]*", "", rest.pop(0)).strip(" ，,；;。")
            if not label or len(label) < 2:
                continue
            if len(label) > 60:
                label = label[:60]
            criteria = "；".join(piece for piece in rest if piece)[:400]
            if explicit_price_item(label):
                part_volume = "price"
            if not include_non_mountable and _objective_row(label) and part_volume not in {"business", "price"}:
                continue
            is_sub = bool(_SCORE_RANGE.search(label_cell)) and score <= 4
            physical_row = {
                "page": page_no,
                "table": table_number,
                "section": section_number,
                "line": line_index + 1,
                "cell": cells.index(label_cell) if label_cell in cells else 0,
                "part": part_context,
                "item": _matter_key(label),
                "score": score,
            } if "|" in line else None
            row_volume = part_volume or "technical"
            if physical_row:
                structured_items[(page_no, original_line)] = (_matter_key(label), score, part_context, header_layout)
                # The detached long-line scan intentionally ignores short pipe
                # rows. A repeated active header also proves short concatenated
                # rows, without reopening ordinary short award-condition cells.
                if header_layout and (page_no, original_line) not in mixed_lines and embedded_hits:
                    width, roles = header_layout
                    repeated_factor = len(embedded_hits) > 1 and len(cells) > width + roles["factor"]
                    standard_missing = ("remark" in roles and
                                        (roles["criteria"] >= len(cells) or not cells[roles["criteria"]].strip()))
                    if repeated_factor or standard_missing:
                        mixed_entries.append((page_no, original_line, normalized_line, embedded_hits, part_context))
            if score >= 3 and len(label) <= 24 and not is_sub:
                parent_item = label
                parent_score = score
                found.append(TechnicalClause(
                    text=label, page=page_no, quote=original_line.strip()[:400], kind="scoring",
                    extract_source="scoring_rule",
                    extra={"score_item": label, "score": score, "criteria": criteria, "scoring_group": True, "volume": row_volume,
                       "volume_defaulted": not part_volume, "scoring_physical_row": physical_row},
                ))
                continue
            if parent_item and (is_sub or score <= (parent_score or 0) / 2) and not label.startswith(parent_item):
                score_item = f"{parent_item}-{label[:16]}"
            else:
                score_item = label[:30]
                if score >= 3:
                    parent_item = ""
                    parent_score = None
            found.append(TechnicalClause(
                text=label, page=page_no, quote=original_line.strip()[:400], kind="scoring",
                extract_source="scoring_rule",
                extra={"score_item": score_item, "score": score, "criteria": criteria, "volume": row_volume,
                       "volume_defaulted": not part_volume, "scoring_physical_row": physical_row},
            ))

    for page_no, original_line, line, hits, part in mixed_entries:
        structured = structured_items.get((page_no, original_line))
        if structured:
            label, score, part, layout = structured
            covered = (_matter_key(label), score)
            primary = next((hit for hit in hits if (_matter_key(hit["item"]), hit["score"]) == covered), None)
            accepted = []
            primary_aligned = False
            cells = line.split("|")
            # Split only at repeated factor positions. A scoring standard or
            # remark which starts with a full-score award condition remains
            # inside that row. For unlabelled OCR retain the conservative
            # two-cell item/standard pair fallback.
            if primary is not None:
                primary_cell = line.count("|", 0, primary["start"])
                offset = 1 if line.startswith("|") else 0
                width = layout[0] if layout else 2
                roles = layout[1] if layout else {"factor": 0, "criteria": 1}
                primary_aligned = not layout or primary_cell == offset + roles["factor"]
                criteria_delta = roles["criteria"] - roles["factor"]
                accepted = [primary]
                expected_cell = primary_cell + width
                for hit in hits:
                    cell = line.count("|", 0, hit["start"])
                    criteria_cell = cell + criteria_delta
                    # The active header proves the factor role even when
                    # the final row's standard cell is missing. Headerless
                    # fallback still needs a nonempty following standard.
                    standard_proven = 0 <= criteria_cell < len(cells) and cells[criteria_cell].strip()
                    if (primary_aligned and cell == expected_cell and not hit["item"].startswith("的")
                            and (layout is not None or standard_proven)
                            and not line[line.rfind("|", 0, hit["start"]) + 1:hit["start"]].strip()):
                        accepted.append(hit)
                        expected_cell += width
            recovered = _embedded_rows_from_entries([(page_no, original_line, line, accepted, part)])
            if len(recovered) > 1 or (layout and primary_aligned and recovered):
                if layout and primary_aligned:
                    # Only the standard column belongs to criteria. Preserve
                    # formal remark constraints separately rather than parsing
                    # a remark's award score as an extra scoring item.
                    for row, hit in zip(recovered, accepted):
                        row_start = line.count("|", 0, hit["start"]) - roles["factor"]
                        criteria_idx = row_start + roles["criteria"]
                        # OCR can omit a trailing standard cell (and even its
                        # delimiter). Retain the proven scoring factor, without
                        # borrowing the neighbouring remark as its standard.
                        row.extra["criteria"] = (
                            cells[criteria_idx].strip()[:400] if 0 <= criteria_idx < len(cells) else ""
                        )
                        remark_idx = row_start + roles["remark"] if "remark" in roles else len(cells)
                        if 0 <= remark_idx < len(cells) and cells[remark_idx].strip():
                            constraints = extract_remarks_constraints(row.extra["criteria"] + "\n" + cells[remark_idx].strip())
                            if constraints:
                                row.extra["remarks_constraints"] = constraints
                # The structured primary's rest cells originally included all
                # concatenated rows. Rebind to the proven primary standard.
                for existing in found:
                    if (existing.page == page_no and existing.quote == original_line.strip()[:400]
                            and (_matter_key(existing.text), existing.extra["score"]) == covered):
                        existing.extra["criteria"] = recovered[0].extra["criteria"]
                        if recovered[0].extra.get("remarks_constraints"):
                            existing.extra["remarks_constraints"] = recovered[0].extra["remarks_constraints"]
            found.extend(row for row in recovered if (_matter_key(row.text), row.extra["score"]) != covered)
        else:
            found.extend(_embedded_rows_from_entries([(page_no, original_line, line, hits, part)]))
    return found

def _normalized_embedded_score_text(line: str) -> str:
    """规范化 OCR 分值噪声：1OO分→100分、3 0 分→30分；只处理分值括号/分字邻域。"""
    def fix_paren(match):
        digits = re.sub(r"[OＯ]", "0", match.group(1))
        digits = re.sub(r"\s+", "", digits)
        return f"（{digits}分）"
    text = re.sub(r"[（(]\s*([0-9OＯ\s]{1,8})\s*分\s*[）)]", fix_paren, line)
    text = re.sub(r"(?<=\d)\s+(?=\d\s*分)", "", text)
    from icg.domain.scoring_table import normalize_score_ocr
    return normalize_score_ocr(text)


_SCORE_GRADE_WORDS = frozenset({
    "优秀", "良好", "一般", "较差", "差", "优", "良", "中", "合格", "不合格",
    "基本满足", "完全满足", "部分满足", "不满足", "满足", "一档", "二档", "三档", "四档",
})


def _embedded_score_hits(line: str):
    pattern = re.compile(r"([一-鿿A-Za-z][一-鿿A-Za-z0-9_\- ]{1,28}?)（(\d+(?:\.\d+)?)分）")
    hits = []
    for hit in pattern.finditer(line):
        raw_item = hit.group(1).strip(" ，,；;。:：|")
        item = re.split(r"[\s|，,；;。:：]", raw_item)[-1]
        item = re.sub(r"^(?:序号|评分因素|评审因素|评分项目|分值|评分标准|评审标准|技术部分|商务部分|价格部分)+", "", item).strip(" ，,；;。:：|")
        item = item[-30:].strip(" ，,；;。:：|")
        if len(item) < 2 or _objective_row(item) or item in ("技术部分", "商务部分", "价格部分"):
            continue
        if item in _SCORE_GRADE_WORDS or re.fullmatch(r"(?:第)?[一二三四五六七八九十]+档", item):
            continue
        group_text = hit.group(1)
        item_offset = group_text.rfind(item)
        title_start = hit.start(1) + item_offset if item_offset >= 0 else hit.start()
        hits.append({"match": hit, "item": item, "score": float(hit.group(2)), "start": title_start})
    return hits


def _embedded_mixed_entries(pages: list[str]) -> list[tuple[int, str, str, list[dict], str]]:
    """返回混排抽取实际接收的物理行，供状态机只在确认接收后让位。"""
    from icg.domain.scoring_table import part_hint_from_heading

    entries: list[tuple[int, str, str, list[dict], str]] = []
    in_scoring_area = False
    part_context = ""
    for page_no, raw_page in enumerate(pages, start=1):
        page_text = str(raw_page or "")
        for raw in page_text.splitlines():
            original = raw.strip()
            if not original:
                continue
            if _scoring_area_start(original):
                in_scoring_area = True
            elif _non_scoring_area_heading(original):
                in_scoring_area = False
                part_context = ""
                continue
            part = _part_total_context(original) or part_hint_from_heading(original)
            compact = re.sub(r"[\s|]+", "", original)
            if not part and _PART_CONTEXT.fullmatch(compact):
                part = compact
            if part:
                part_context = part
            # ISSUE-084 终验 P0-2：商务/价格分区行不再丢弃，携带分区上下文入行；
            # 否则混排长行表中的商务资质/业绩评分项没有任何解析器覆盖（结构性漏行）。
            if not in_scoring_area or len(original) < 20:
                continue
            line = _normalized_embedded_score_text(original)
            hits = _embedded_score_hits(line)
            if len(hits) < 1 or (len(line) <= 400 and "|" in line):
                continue
            entries.append((page_no, original, line, hits, part_context))
    return entries


def _embedded_rows_from_entries(entries: list[tuple[int, str, str, list[dict], str]]) -> list[TechnicalClause]:
    """DeepDOC/OCR 混排长行表：仅评分区域内按分值边界拆分 `主题（N分）` 逻辑评分项。"""
    found: list[TechnicalClause] = []
    for page_no, _original, line, hits, part_context in entries:
        for index, hit in enumerate(hits):
            match = hit["match"]
            item = hit["item"]
            if item.startswith("的"):
                continue
            score = hit["score"]
            quote = line[hit["start"]:min(len(line), match.end() + 120)].strip()[:400]
            criteria_end = hits[index + 1]["start"] if index + 1 < len(hits) else len(line)
            if index + 1 < len(hits) and criteria_end <= match.end():
                criteria_end = max(criteria_end, int(hits[index + 1]["match"].start()))
            if criteria_end <= match.end():
                criteria_end = len(line)
            criteria = line[match.end():criteria_end].strip(" ，,；;|：:")[:400]
            part_volume = _PART_VOLUMES.get(part_context, "")
            found.append(TechnicalClause(
                text=item, page=page_no, quote=quote, kind="scoring", extract_source="scoring_rule",
                extra={"score_item": item, "score": score, "criteria": criteria,
                       "volume": part_volume or "technical", "volume_defaulted": not part_volume},
            ))
    return found


def _scoring_exempt(line: str) -> bool:
    """含真实分值形态且带服务语义的行，即使命中 DROP（评标委员会/评分标准字样）也不丢弃。"""
    if not (SCORE_VALUE.search(line) or SCORING_REVIEW_HINT.search(line)):
        return False
    return SERVICE.search(line) is not None or _SUBJECTIVE_HINT.search(line) is not None


def extract_technical_clauses(pages: list[str]) -> list[TechnicalClause]:
    lines: list[tuple[int, str]] = []
    for page_no, text in enumerate(pages, start=1):
        for raw in text.splitlines():
            line = raw.strip()
            if line:
                lines.append((page_no, line))
    found: list[TechnicalClause] = []
    skip_number: str | None = None
    skip_plain = False
    for page, line in lines:
        # A table's service description is a single source item. Its objects and
        # purpose clauses belong to the description, not to independent rows.
        cells = [cell.strip() for cell in line.split("|") if cell.strip()]
        if len(cells) == 3 and re.fullmatch(r"\d+(?:\.\d+)*[.、]?", cells[0]):
            title, description = cells[1:]
            if len(description) >= 12 and _kept(title) and not SCORE_VALUE.search(line):
                found.append(TechnicalClause(text=description, page=page, quote=line, kind="spec"))
                continue
        numbered = SPEC_LINE.match(line)
        if numbered:
            number, title = numbered.group(1), numbered.group(2).strip()
            if skip_number and not (number == skip_number or number.startswith(skip_number + ".")):
                skip_number = None
            if SKIP_TITLE.search(title) or DROP.search(title):
                skip_number = number
                skip_plain = False
                continue
            if skip_number:
                continue
            skip_plain = False
            if CHAPTER_TITLE.match(title) or not _kept(title):
                continue
            found.append(TechnicalClause(text=_service_title(title), page=page, quote=line, kind="spec", number=number))
            continue
        if CHAPTER_TITLE.match(line) or PLAIN_SKIP.match(line) or line.startswith("目录"):
            skip_plain = PLAIN_SKIP.match(line) is not None or line.startswith("目录")
            continue
        if skip_plain and not split_subjective(line):
            continue
        skip_plain = False
        points = split_subjective(line)
        if points:
            for point in points:
                found.append(TechnicalClause(text=point, page=page, quote=line, kind="spec"))
            continue
        if _kept(line) and (len(line) <= 80 or re.search(r"^(?:每|定期|按期|按月|按季度)", line)):
            # ISSUE-069：无评分信号的幸存行不再盲标 scoring（实证产生 55 行假评分行）；
            # 命中 DROP 但含真实分值形态的行由 _scoring_exempt 豁免救回。
            kind = "scoring" if (_SCORING_HINT.search(line) or SCORE_VALUE.search(line)) else "spec"
            text = line if kind == "spec" and re.search(r"[，。；]", line) else _service_title(line)
            found.append(TechnicalClause(text=text, page=page, quote=line, kind=kind))
    return _merge(found)


def _merge(clauses: list[TechnicalClause]) -> list[TechnicalClause]:
    merged: list[TechnicalClause] = []
    for clause in clauses:
        key = _matter_key(clause.text)
        hit = next((item for item in merged if _same(_matter_key(item.text), key)), None)
        if hit is None:
            merged.append(clause)
            continue
        for source in clause.sources:
            if source not in hit.sources:
                hit.sources.append(source)
        if clause.kind == "scoring" and hit.kind != "scoring":
            hit.text = clause.text
            hit.kind = "scoring"
    return merged


def _remember_extract(row: dict, clause: TechnicalClause) -> None:
    if not clause.extract_source or row.get("extract_source"):
        return
    row["extract_source"] = clause.extract_source
    row["page"] = clause.page


def _valid_score_value(value) -> bool:
    if value in (None, ""):
        return False
    try:
        float(value)
    except (TypeError, ValueError):
        return False
    return True


def _cross_score_item_conflict(row: dict, clause: TechnicalClause) -> bool:
    row_point = row.get("score_point") is True
    clause_point = clause.extra.get("score_point") is True
    row_rep = row.get("section_kind") == "scoring" and _valid_score_value(row.get("score")) and not row_point
    clause_rep = clause.kind == "scoring" and _valid_score_value(clause.extra.get("score")) and not clause_point
    if not ((row_point and clause_rep) or (clause_point and row_rep)):
        return False
    row_item = str(row.get("score_item") or "").strip()
    clause_item = str(clause.extra.get("score_item") or "").strip()
    return bool(row_item and clause_item and row_item != clause_item)


def _remember_scoring(row: dict, clause: TechnicalClause) -> None:
    """模型三张清单里的评分项、分值、评分标准与★标记，挂到要求行上供清单与目录使用。"""
    for key in ("score_item", "criteria", "star", "score_point", "response_mode", "part_name"):
        value = clause.extra.get(key)
        if value not in (None, "") and not row.get(key):
            row[key] = value
    # ISSUE-084 §3.1：评分五件套空缺互补上行——digest S 组、镜像大纲与红线台目视核验直接消费。
    for pack_key in ("parent_summary", "sub_items", "required_phrases", "remarks_constraints",
                     "cross_references", "evidence_format", "grading_rubric"):
        value = clause.extra.get(pack_key)
        if value not in (None, "", [], {}) and row.get(pack_key) in (None, "", [], {}):
            row[pack_key] = value
    if clause.extra.get("score") is not None and row.get("score") is None:
        row["score"] = clause.extra["score"]
    if row.get("section_kind") == "scoring" or row.get("score_item"):
        from icg.domain.scoring_table import infer_response_mode, scoring_volume
        from icg.domain.scoring_table import explicit_price_item
        volume = str(clause.extra.get("volume") or "")
        if explicit_price_item(str(row.get("score_item") or row.get("text") or "")):
            volume = "price"
        if volume not in {"technical", "business", "price"}:
            volume = scoring_volume(
                str(row.get("score_item") or row.get("text") or ""), str(row.get("criteria") or ""),
                str(clause.extra.get("category") or row.get("category") or ""), str((row.get("source") or {}).get("quote") or row.get("text") or ""),
                str(clause.extra.get("part_name") or row.get("part_name") or ""),
            )
        # Keep document route, source scoring volume and source category
        # distinct; a price score is not a technical category or a third volume.
        previous_volume = row.get("scoring_volume")
        row["scoring_volume"] = volume
        row["scoring_category"] = str(clause.extra.get("category") or row.get("scoring_category") or "")
        if not row.get("manually_edited"):
            row["volume"] = "technical" if volume == "technical" else "business"
            row["category"] = "technical" if volume == "technical" else "business"
        if volume in {"business", "price"} or previous_volume not in (None, "", volume) or str(row.get("response_mode") or "") not in {"narrative", "evidentiary", "hybrid"}:
            row["response_mode"] = infer_response_mode(str(row.get("score_item") or row.get("text") or ""), str(row.get("criteria") or ""), volume)
    if _valid_score_value(row.get("score")):
        row["score_point"] = False
        if (row.get("source") or {}).get("source_span_id"):
            row["source_span_id"] = row["source"]["source_span_id"]


def refresh_scoring_extract_gate(workflow: dict) -> None:
    """按当前有效招标文件重新聚合评分抽取缺失门禁。

    被新版替代或删除的文件只保留历史审计，不得继续参与当前门禁；否则旧版已抽出的
    评分行会错误放行新版“有评分信号但零抽出”的风险。
    """
    from icg.domain.tender_files import superseded

    files = workflow.get("files") if isinstance(workflow.get("files"), dict) else {}
    per_file = workflow.setdefault("scoring_extract_files", {})
    if not isinstance(per_file, dict):
        per_file = {}
        workflow["scoring_extract_files"] = per_file
    for stale_id in list(per_file):
        record = files.get(stale_id)
        if record is None or superseded(record) or str(record.get("file_role") or "tender") not in {"tender", "tech_spec", "clarification", "addendum"}:
            del per_file[stale_id]
    aggregate_signal_pages = sorted({page for item in per_file.values() for page in (item.get("signal_pages") or [])})
    aggregate_rows = sum(int(item.get("scoring_rows") or 0) for item in per_file.values())
    # ISSUE-084 封板：缺失门禁只统计技术评分行——商务/价格行保留在库但绝不掩盖
    # 技术评分缺失告警；存量无技术计数的文件审计回退全量计数（彼时商务行未入库，口径等价）。
    aggregate_technical_rows = sum(
        int(item.get("technical_scoring_rows", item.get("scoring_rows") or 0) or 0)
        for item in per_file.values()
    )
    latest_fallback = {"attempted": False, "accepted": 0, "rejected": 0, "error": ""}
    if per_file:
        latest = per_file[sorted(per_file)[-1]] if sorted(per_file) else {}
        latest_fallback = dict(latest.get("llm_fallback") or latest_fallback)
    aggregate_fallback_truncated = any(
        bool((item.get("llm_fallback") or {}).get("truncated"))
        for item in per_file.values()
    )
    workflow["scoring_extract_audit"] = {
        "signal_pages": aggregate_signal_pages,
        "table_rows": sum(int(item.get("table_rows") or 0) for item in per_file.values()),
        "scoring_rows": aggregate_rows,
        "technical_scoring_rows": aggregate_technical_rows,
        "files": per_file,
        "llm_fallback": latest_fallback,
        "scoring_fallback_truncated": aggregate_fallback_truncated,
    }
    catalog_files = workflow.get("scoring_catalog_files") or {}
    for stale_id in list(catalog_files):
        record = files.get(stale_id)
        if files and (record is None or superseded(record) or str(record.get("file_role") or "tender") not in {"tender", "tech_spec", "clarification", "addendum"}):
            del catalog_files[stale_id]
    partial = any(bool((item.get("catalog") or {}).get("incomplete")) for item in per_file.values())
    workflow["scoring_catalog_audit"] = {
        "files": {file_id: item.get("catalog") or {} for file_id, item in per_file.items()},
        "incomplete": partial,
    }
    workflow["scoring_extract_missing"] = bool((aggregate_signal_pages and aggregate_technical_rows == 0) or partial)
    workflow["scoring_fallback_truncated"] = aggregate_fallback_truncated
    # ISSUE-084 封板：文件替代/删除刷新门禁的同一时机，活跃形式库同步按有效文件重建——
    # 旧版独有的偏离表/承诺函模板随文件废止退出，新版规则自然顶替同模板旧规则。
    audit = workflow.get("form_extract_audit")
    try:
        from icg.domain.form_template_extract import rebuild_form_requirements
        rebuild_form_requirements(workflow)
        if isinstance(audit, dict):
            audit.pop("rebuild_error", None)
    except Exception as exc:
        # 重建失败不阻断评分门禁刷新，但必须显式落审计，杜绝静默降级。
        if not isinstance(audit, dict):
            audit = workflow.setdefault("form_extract_audit", {})
        audit["rebuild_error"] = f"{type(exc).__name__}: {str(exc).strip()[:160]}"


def _prune_sidecars_to_effective_files(workflow: dict) -> None:
    """替换/删除文件后，sidecar 结构化条目只保留当前有效文件；旧版废标残留不进入后续校验。"""
    try:
        from icg.domain.tender_files import effective_files
        valid_ids = {str(record.get("id") or "") for record in effective_files(workflow)}
    except Exception:
        valid_ids = set()
    if not valid_ids:
        return
    sidecar = workflow.get("technical_sidecars")
    if not isinstance(sidecar, dict):
        return
    items = sidecar.get("rejection_items")
    if isinstance(items, list):
        kept = []
        removed_quotes = set()
        for item in items:
            if not isinstance(item, dict):
                continue
            file_id = str(item.get("file_id") or "")
            if file_id and file_id not in valid_ids:
                if item.get("quote"):
                    removed_quotes.add(str(item.get("quote")))
                continue
            kept.append(item)
        sidecar["rejection_items"] = kept
        if removed_quotes and isinstance(sidecar.get("rejection_lines"), list):
            sidecar["rejection_lines"] = [line for line in sidecar["rejection_lines"] if str(line) not in removed_quotes]


def _quote_key(text: str) -> str:
    return re.sub(r"[\s|｜:：,，、;；。.()（）【】\[\]<>《》_\-—]+", "", str(text or ""))


def _same_source_line(left: str, right: str) -> bool:
    """规范化原文高度重合才视为同一评分行；标题级短碎片不足为凭。"""
    a, b = _quote_key(left), _quote_key(right)
    if min(len(a), len(b)) < 8:
        return False
    if a in b or b in a:
        return True
    matched = sum(block.size for block in SequenceMatcher(None, a, b).get_matching_blocks())
    return matched / min(len(a), len(b)) >= 0.75


def _row_score(text: str) -> float | None:
    piped = re.search(r"[|｜]\s*(\d+(?:\.\d+)?)\s*[|｜]", str(text or ""))
    return float(piped.group(1)) if piped else _score_of(str(text or ""))


def _compatible_scoring_key(left: str, right: str) -> bool:
    if _same(left, right):
        return True
    longest = max((block.size for block in SequenceMatcher(None, left, right).get_matching_blocks()), default=0)
    return longest >= 4 and longest / max(1, min(len(left), len(right))) >= 0.6


def _same_scoring_identity(scope: dict, key: str, item: str, score: float | None) -> bool:
    quoted_name = _quote_key(item)
    name_hit = _compatible_scoring_key(str(scope["key"]), key) or bool(len(quoted_name) >= 4 and quoted_name in str(scope.get("quote") or ""))
    if not name_hit:
        return False
    rejected_score = scope.get("score")
    return rejected_score is None or score is None or float(rejected_score) == float(score)


def _objective_rejection_scopes(payload: dict | None) -> list[dict]:
    """主模型评分审计明确拒绝的客观/报价项作用域（同页/同主题/同原文）。"""
    scopes: list[dict] = []
    if not isinstance(payload, dict):
        return scopes
    rejected = list(payload.get("scoring_rejected") or [])
    fallback = payload.get("scoring_fallback")
    if isinstance(fallback, dict):
        rejected.extend(fallback.get("rejected") or [])
    for item in rejected:
        if not isinstance(item, dict) or str(item.get("reason") or "") != "objective_or_price_item":
            continue
        name = str(item.get("item") or "").strip()
        key = _matter_key(name)
        if not key:
            continue
        try:
            page = int(item.get("page") or 0)
        except (TypeError, ValueError):
            page = 0
        quote = str(item.get("quote") or "")
        score = item.get("score") if _valid_score_value(item.get("score")) else _row_score(f"{name} {quote}")
        scopes.append({"page": page, "key": key, "quote": _quote_key(quote), "score": score})
    return scopes


def _filter_model_rejected_objective(scoring_clauses: list[TechnicalClause], payload: dict | None) -> list[TechnicalClause]:
    """评分单轨仲裁：模型审计已拒绝的同页/同主题客观项不得由规则侧补回。"""
    scopes = _objective_rejection_scopes(payload)
    if not scopes:
        return list(scoring_clauses)
    from icg.domain.scoring_table import objective_or_price_item
    kept: list[TechnicalClause] = []
    for clause in scoring_clauses:
        item = str(clause.extra.get("score_item") or clause.text or "")
        criteria = str(clause.extra.get("criteria") or "")
        volume = str(clause.extra.get("volume") or "")
        if volume in {"business", "price"}:
            # ISSUE-084 §3.2：模型“客观/报价项”拒收只表示不进入技术写作，
            # 商务/价格评分事实仍须保留给卷首评标索引；挂载由 volume 门禁拦截。
            kept.append(clause)
            continue
        key = _matter_key(item)
        quantified_objective = objective_or_price_item(item, criteria)
        # 拥有独立主观评审细则的评分行不是客观/报价项，同名称相近的拒收不传播。
        subjective_rules = bool(str(criteria).strip()) and not quantified_objective
        score_value = clause.extra.get("score")
        clause_score = float(score_value) if _valid_score_value(score_value) else _row_score(clause.quote or item)
        rejected = False
        for scope in scopes:
            try:
                same_row = (not scope["page"] or not clause.page
                            or abs(int(scope["page"]) - int(clause.page)) <= 1)
            except (TypeError, ValueError):
                same_row = True
            same_source_line = bool(same_row and scope.get("quote") and _same_source_line(str(scope["quote"]), clause.quote))
            if same_source_line and subjective_rules and not _same_scoring_identity(scope, key, item, clause_score):
                continue
            if not same_source_line and not _same(str(scope["key"]), str(key)):
                continue
            # 同页/相邻页且原文高度重合即确认同一评分行，严格服从模型客观拒收；
            # 否则仅明确客观量化计分，或可确认同一续表且无独立主观细则时才传播。
            if same_source_line or quantified_objective or (same_row and not subjective_rules):
                rejected = True
                break
        if not rejected:
            kept.append(clause)
    return kept


def _superseded_source_file_ids(workflow: dict, file_id: str) -> set[str]:
    """当前文件沿 supersedes_id 链向上追溯的旧版文件 ID。"""
    files = workflow.get("files") if isinstance(workflow.get("files"), dict) else {}
    out: set[str] = set()
    current = files.get(str(file_id)) or {}
    seen: set[str] = set()
    previous_id = str(current.get("supersedes_id") or "")
    while previous_id and previous_id not in seen:
        seen.add(previous_id)
        out.add(previous_id)
        previous = files.get(previous_id) or {}
        previous_id = str(previous.get("supersedes_id") or "")
    return out


def _is_superseded_history_row(workflow: dict, row: dict) -> bool:
    """是否属于旧版文件替代产生的历史行；人工 rejected 活跃行不在此列。"""
    if row.get("effective_status") == "superseded" or row.get("superseded_by_file"):
        return True
    source_file = str((row.get("source") or {}).get("file_id") or "")
    record = (workflow.get("files") or {}).get(source_file) or {}
    if record.get("superseded_by"):
        return True
    return row.get("status") == "rejected" and bool(row.get("pre_supersede"))


def _inactive_superseded_hit(workflow: dict, key: str, file_id: str) -> dict | None:
    """新版文件同 matter_key 命中旧版替代历史行；只用于审计，不参与活跃去重。"""
    if not key:
        return None
    old_files = _superseded_source_file_ids(workflow, file_id)
    if not old_files:
        return None
    for row in (workflow.get("requirements") or {}).values():
        if not isinstance(row, dict) or str(row.get("matter_key") or "") != key:
            continue
        if not _is_superseded_history_row(workflow, row):
            continue
        if str((row.get("source") or {}).get("file_id") or "") in old_files:
            return row
    return None


def _restore_superseded_user_removed(workflow: dict, row: dict, file_id: str) -> bool:
    """新版文件重解析命中历史行时，旧版语境 user_removed 回归可自动挂载池并留审计。"""
    if str(row.get("pool_origin") or "") != "user_removed":
        return False
    source_file = str((row.get("source") or {}).get("file_id") or "")
    if not source_file or source_file == str(file_id) or source_file not in _superseded_source_file_ids(workflow, file_id):
        return False
    row.pop("pool_origin", None)
    row["pool_restore_reason"] = "superseded_file_reparse"
    audit = workflow.setdefault("supersede_mount_audit", [])
    entry = {"requirement_id": row.get("id"), "old_file_id": source_file, "new_file_id": str(file_id), "action": "user_removed_reset"}
    if entry not in audit:
        audit.append(entry)
    return True


def apply_technical_extract(
    workflow: dict,
    file_id: str,
    pages: list[str],
    new_ids: set[str],
    model=None,
    *,
    model_payload: dict | None = None,
    scoring_fallback: dict | None = None,
) -> dict:
    """把抽出的条款写入矩阵。同一件事已有一行时，只追加来源，不另起一行。

    model_payload：事务外预跑 extract_with_model 的结果。传入后本函数不再调模型，
    避免长耗时 Ollama 占住 MemoryRepository 全局 RLock 卡住登录。
    scoring_fallback：事务外预跑的评分表零命中定向兜底结果（ISSUE-076），
    无本地模型时为 {"attempted": False, "error": "no local model"} 显式审计。
    """
    # technical_model_extract 在模块顶层引用本文件的条款类型，这里延后导入以免循环。
    from icg.domain.technical_model_extract import (
        absorb_model_facts,
        clauses_from_model,
        extract_with_model,
        miss_patch,
        resolve_chunk_id,
        usable_local_model,
    )

    regex_clauses = extract_technical_clauses(pages)
    full_scoring_clauses = extract_scoring_rows(pages, include_non_mountable=True)
    from icg.domain.scoring_table import objective_or_price_item
    zone_offsets = format_zone_offsets(pages)
    if any(zone_offsets):
        regex_clauses = [clause for clause in regex_clauses
                         if not quote_in_format_zone(pages, clause.page, clause.quote or clause.text, zone_offsets)]
        full_scoring_clauses = [clause for clause in full_scoring_clauses
                                if not quote_in_format_zone(pages, clause.page, clause.quote or clause.text, zone_offsets)]
    # Derive the matrix projection from the same physical source interpretation.
    # A separate name-based parser would collapse independently scored rows.
    scoring_clauses = [
        clause for clause in full_scoring_clauses
        if not (clause.extra.get("volume") == "technical" and objective_or_price_item(
            clause.extra.get("score_item") or clause.text, clause.extra.get("criteria") or ""))
    ]
    workflow["technical_extract_version"] = EXTRACTOR_VERSION
    workflow["technical_scoring_rows_extracted"] = len(scoring_clauses)
    # 完整性信号（ISSUE-076 通用化）：页内命中评标/评分章节词且（含分值形态或表头含分值列）。
    # 裸数字分值列的表不再漏信号；零命中时由事务外 LLM 兜底补救，仍为空则确认目录 409 门禁拦截。
    from icg.domain.scoring_table import scoring_signal
    signal = scoring_signal(pages)
    signal_pages = list(signal.get("pages") or [])
    workflow["technical_scoring_marker_pages"] = len(signal_pages)
    fresh = capture_pre_drop_lines(pages)
    sidecar = workflow.setdefault("technical_sidecars", {"format_lines": [], "rejection_lines": []})
    _prune_sidecars_to_effective_files(workflow)
    for key in ("format_lines", "rejection_lines"):
        bucket = sidecar.setdefault(key, [])
        for line in fresh[key]:
            if line not in bucket:
                bucket.append(line)
    payload = model_payload
    if payload is None and usable_local_model(model):
        payload = extract_with_model(pages, model)
    # ISSUE-076：角色锚定身份抽取——业主/代理机构/项目名按标签与句式锚定打分，
    # 多文件时按分数合并，杜绝公告首页先出现代理机构时误锁业主。
    # 裁决在 payload 解析之后执行，模型 who 候选才能参与加权（事务外预跑与直跑路径一致）。
    from icg.domain.tender_identity import extract_identity
    model_who_values = list((payload or {}).get("who_candidates") or [])
    if not model_who_values and (payload or {}).get("who"):
        model_who_values = [payload["who"]]
    identity = extract_identity(pages, model_who=model_who_values)
    stored_identity = workflow.get("technical_identity")
    if isinstance(stored_identity, dict) and stored_identity.get("client_name"):
        # 多文件合并：同一业主值累计加权；不同值按 client_evidence.score 较高者胜出。
        previous_score = float((stored_identity.get("client_evidence") or {}).get("score") or 0)
        current_score = float((identity.get("client_evidence") or {}).get("score") or 0)
        if current_score > previous_score:
            merged = dict(stored_identity)
            merged.update({key: identity.get(key) for key in ("client_name", "project_name", "client_evidence", "project_evidence") if identity.get(key)})
            if not merged.get("agency_name"):
                merged["agency_name"] = identity.get("agency_name") or ""
            candidates = list(stored_identity.get("candidates") or []) + list(identity.get("candidates") or [])
            merged["candidates"] = candidates[:40]
            workflow["technical_identity"] = merged
        else:
            merged = dict(stored_identity)
            if not merged.get("project_name") and identity.get("project_name"):
                merged["project_name"] = identity["project_name"]
                merged["project_evidence"] = identity.get("project_evidence") or {}
            if not merged.get("agency_name") and identity.get("agency_name"):
                merged["agency_name"] = identity["agency_name"]
            candidates = list(stored_identity.get("candidates") or []) + list(identity.get("candidates") or [])
            merged["candidates"] = candidates[:40]
            workflow["technical_identity"] = merged
    else:
        workflow["technical_identity"] = identity
    # 裁决结果写回 technical_facts：digest/写作提示等下游直接消费「客户名」，
    # 写回的是角色锚定裁决后的结论（非模型 who 原值），客户名候选仍保留在「客户名候选」。
    resolved_client = str((workflow.get("technical_identity") or {}).get("client_name") or "").strip()
    if resolved_client:
        workflow.setdefault("technical_facts", {})["客户名"] = resolved_client
    if payload is not None:
        absorb_model_facts(workflow, payload)
        model_clauses = clauses_from_model(payload)
        mounts = []
        rejection = sidecar.setdefault("rejection_lines", [])
        for clause in model_clauses:
            if clause.role == "rejection_constraint":
                line = (clause.quote or clause.text).strip()
                if line and line not in rejection:
                    rejection.append(line)
                items = sidecar.setdefault("rejection_items", [])
                if line and not any(item.get("quote") == line for item in items):
                    chunk_id = resolve_chunk_id(workflow, file_id, pages, clause.page, line)
                    item_text, item_quote = normalize_rejection_pair(clause.text, line)
                    items.append({
                        "text": item_text, "quote": item_quote, "page": clause.page,
                        "file_id": file_id, "chunk_id": chunk_id,
                        "category": clause.extra.get("category") or "",
                    })
                continue
            if any(zone_offsets) and quote_in_format_zone(pages, clause.page, clause.quote or clause.text, zone_offsets):
                continue
            mounts.append(clause)
        clauses = mounts + miss_patch(regex_clauses, model_clauses)
    else:
        clauses = regex_clauses
    # Explicit service requirements and independent hard obligations are
    # source-backed first-class rows, not model summaries or score placeholders.
    # The extraction map is checked against the full pages before any scoring
    # deduplication, so a same-named score row cannot consume the service row.
    from icg.domain.technical_source_map import anchor_matches_source, scan_requirement_anchors, is_structural_requirement_heading
    source_anchors = scan_requirement_anchors(pages, file_id)
    retained = []
    for candidate in clauses:
        if (candidate.kind != "scoring" and is_structural_requirement_heading(candidate.quote)
                and 1 <= candidate.page <= len(pages)
                and str(candidate.quote).strip() in (line.strip() for line in pages[candidate.page - 1].splitlines())):
            continue
        source_probe = {"file_id": file_id, "page": candidate.page, "quote": candidate.quote}
        matches = [anchor for anchor in source_anchors if anchor_matches_source(anchor, source_probe, pages)]
        # Repeated exact source quotes are still fully replaced by the distinct
        # physical anchor rows. A model quote with no unique source is not
        # assigned arbitrarily to either occurrence.
        identical = [anchor for anchor in source_anchors if anchor["page"] == candidate.page
                     and anchor["quote"] == str(candidate.quote).strip()]
        if len(matches) != 1 and not identical:
            retained.append(candidate)
    for anchor in source_anchors:
        if anchor.get("heading_only"):
            # This title is a structural source anchor, not a second obligation.
            # Its real child prose provides the requirement IDs in the map.
            continue
        retained.append(TechnicalClause(
            text=anchor["text"], page=anchor["page"], quote=anchor["quote"], kind="spec",
            number=anchor["number"], extract_source="source_requirement_anchor",
            extra={"requirement_anchor": anchor},
        ))
    clauses = retained
    scoring_clauses = _filter_model_rejected_objective(scoring_clauses, payload)
    # ISSUE-069：确定性评分表抽取与模型/正则结果按事项去重合并（已有优先，确定性补漏），
    # 模型超时或正则误杀时评分项仍进入矩阵。
    # Devin Review 修复3：评分行命中既有占位行时执行元数据合并补全（kind/score_item/score/criteria），
    # 而不是跳过——否则先占位的普通行吞掉评分行后分值与评分标准全部丢失。
    # 匹配纪律：评分项身份按 matter_key 精确相等；宽松包含只用于「无评分元数据的占位行」且
    # 每行至多补全一个评分项，绝不把 14 分/7 分下的独立子项折叠吞并。
    def _merge_scoring_metadata(target: TechnicalClause, source: TechnicalClause) -> None:
        if source.kind == "scoring":
            target.kind = "scoring"
        for meta_key in ("score_item", "criteria", "star", "score_point", "category", "volume", "response_mode", "part_name"):
            value = source.extra.get(meta_key)
            if value not in (None, "") and target.extra.get(meta_key) in (None, ""):
                target.extra[meta_key] = value
        # ISSUE-084 §3.1：五件套容器字段空缺互补——空列表/空 dict 不算有效值，绝不反向覆盖。
        for pack_key in ("parent_summary", "sub_items", "required_phrases", "remarks_constraints",
                         "cross_references", "evidence_format", "grading_rubric"):
            value = source.extra.get(pack_key)
            if value not in (None, "", [], {}) and target.extra.get(pack_key) in (None, "", [], {}):
                target.extra[pack_key] = value
        if source.extra.get("score") is not None and target.extra.get("score") is None:
            target.extra["score"] = source.extra["score"]
        if _valid_score_value(target.extra.get("score")):
            target.extra["score_point"] = False

    for clause in scoring_clauses:
        key = _matter_key(clause.extra.get("score_item") or clause.text)
        text_key = _matter_key(clause.text)

        def _exact_hit(candidate) -> bool:
            if candidate.extra.get("requirement_anchor"):
                return False
            ekey = _matter_key(candidate.extra.get("score_item") or candidate.text)
            etext = _matter_key(candidate.text)
            return bool((key and key in (ekey, etext)) or (text_key and text_key in (ekey, etext)))

        # Devin Review 二轮修复3：两阶段匹配——先遍历全集找精确身份匹配
        # （优先已标 scoring 或 score_item 精确一致的行），防止宽松匹配抢先劫持他页普通条款。
        # ISSUE-084 §3.2 尾项 #1：scoring_volume 不同的同名评分行绝不合并互吞。
        def _volume_conflicts(candidate) -> bool:
            left = str(clause.extra.get("volume") or "")
            right = str(candidate.extra.get("volume") or "")
            return bool(left and right and left in {"technical", "business", "price"}
                        and right in {"technical", "business", "price"} and left != right)

        physical_row = clause.extra.get("scoring_physical_row")

        def _same_source_row(candidate) -> bool:
            if not physical_row or candidate.page != clause.page:
                return False
            candidate_identity = candidate.extra.get("scoring_physical_row")
            if candidate_identity:
                return (_same_physical_scoring_line(candidate_identity, physical_row)
                        and candidate_identity.get("cell", 0) == physical_row.get("cell", 0))
            if not _exact_hit(candidate):
                return False
            quote = re.sub(r"[\s|]+", "", candidate.quote or "")
            original_quote = re.sub(r"[\s|]+", "", clause.quote or "")
            # Only use a quoted source anchor to override a conflicting volume.
            # A title alone is ambiguous when two sections use the same label.
            return len(quote) >= 12 and quote in original_quote and quote.count("分") > 0

        same_row_candidates = [candidate for candidate in clauses if _same_source_row(candidate)]
        exact_candidates = [
            candidate for candidate in clauses
            if _exact_hit(candidate) and not _volume_conflicts(candidate)
            and not distinct_scoring_sources(candidate.extra.get("scoring_physical_row"), physical_row, candidate.quote, clause.quote)
            and (not physical_row or candidate.page == clause.page
                 or bool(candidate.extra.get("scoring_physical_row")))
        ]
        target = None
        if len(same_row_candidates) == 1:
            target = same_row_candidates[0]
            if not clause.extra.get("volume_defaulted"):
                target.extra["volume"] = clause.extra["volume"]
            if _valid_score_value(clause.extra.get("score")):
                target.extra["score"] = clause.extra["score"]
        elif exact_candidates:
            target = next(
                (c for c in exact_candidates if c.kind == "scoring" or c.extra.get("score_item")),
                exact_candidates[0],
            )
        else:
            # 宽松补全兜底：仅限同一评分表上下文（同页）且无评分身份的占位行，
            # 禁止跨页劫持普通技术条款；每行至多补全一个评分项，独立子项不折叠。
            for existing in clauses:
                etext = _matter_key(existing.text)
                placeholder = not existing.extra.get("requirement_anchor") and not existing.extra.get("score_item") and existing.extra.get("score") is None
                same_table = existing.page is not None and clause.page is not None and existing.page == clause.page
                if placeholder and same_table and key and len(key) >= 4 and key in etext:
                    target = existing
                    break
        if target is not None:
            if physical_row:
                target.extra["scoring_physical_row"] = physical_row
            _merge_scoring_metadata(target, clause)
        else:
            clauses.append(clause)
    # ISSUE-076：零命中兜底——事务外预跑的定向 LLM 评分表抽取结果（quote 已逐条回原文校验）合并补漏。
    fallback_payload = scoring_fallback
    if fallback_payload is None and isinstance(payload, dict):
        fallback_payload = payload.get("scoring_fallback")
    fallback_accepted = []
    fallback_rejected = []
    if isinstance(fallback_payload, dict):
        fallback_rejected = list(fallback_payload.get("rejected") or [])
        from icg.domain.scoring_table import verify_llm_scoring_items
        for item in fallback_payload.get("items") or []:
            if not isinstance(item, dict):
                continue
            # Revalidate even precomputed recovery payloads against the
            # actual source pages (cached/legacy payloads may be stale).
            verified_rows, rejected = verify_llm_scoring_items([item], pages)
            if not verified_rows:
                fallback_rejected.extend(rejected)
                continue
            verified = verified_rows[0]
            item = {**item, "item": verified.item, "quote": verified.quote, "page": verified.page,
                    "score": verified.score, "criteria": verified.criteria}
            name = str(item.get("item") or "").strip()
            if not name:
                continue
            criteria = str(item.get("criteria") or "")[:400]
            category = str(item.get("category") or "")
            volume = str(item.get("volume") or "")
            if volume not in {"technical", "business", "price"}:
                from icg.domain.scoring_table import scoring_volume as _fallback_volume
                volume = _fallback_volume(name, criteria, category, str(item.get("quote") or name), str(item.get("part_name") or ""))
            clause = TechnicalClause(
                text=name, page=int(item.get("page") or 1), quote=str(item.get("quote") or name)[:400],
                kind="scoring", extract_source="scoring_llm_fallback",
                extra={
                    "score_item": name, "score": item.get("score"), "criteria": criteria,
                    "category": category, "volume": volume, "response_mode": str(item.get("response_mode") or ""),
                    "part_name": str(item.get("part_name") or ""),
                },
            )
            key = _matter_key(name)

            def _fallback_duplicate(existing) -> bool:
                if not key or key not in (_matter_key(existing.extra.get("score_item") or existing.text), _matter_key(existing.text)):
                    return False
                other = str(existing.extra.get("volume") or "")
                if volume in {"technical", "business", "price"} and other in {"technical", "business", "price"} and volume != other:
                    return False
                if existing.page != clause.page:
                    return False
                # Same label does not establish source identity. Preserve
                # independently verified rows with distinct evidence spans.
                return _same_source_line(existing.quote, clause.quote)

            if any(_fallback_duplicate(existing) for existing in clauses):
                continue
            clauses.append(clause)
            fallback_accepted.append(name)
    # 最终评分审计与缺失判定：列解析行 + 状态机行 + 模型兜底行合并后的技术评分行数为准。
    final_scoring_rows = [c for c in clauses if c.kind == "scoring"]
    # ISSUE-084 §3.1：状态机/模型兜底来源的评分行同样补齐五件套——列解析行已带显式值不受影响，
    # 缺失来源按 criteria/quote 确定性补齐，镜像大纲与红线台对全部评分行口径一致。
    from icg.domain.scoring_table import ensure_five_pack_extra
    for scoring_clause in final_scoring_rows:
        scoring_clause.extra["quote"] = scoring_clause.quote or ""
        ensure_five_pack_extra(scoring_clause.extra)
    # ISSUE-084 §3.1/§3.3 源 C：评分备注识别出的承诺函/盖章/第三方报告形式约束
    # 自动注册进 workflow["form_requirements"]（origin="scoring_remark"），
    # 形成「评分备注 → 形式库 → 蓝图排节 → 红线台核验」闭环；digest 建成后回填 S 编号。
    from icg.domain.form_template_extract import sync_scoring_remark_forms
    remark_form_stats = sync_scoring_remark_forms(workflow, final_scoring_rows, file_id)
    if remark_form_stats.get("scoring_remark_items"):
        form_audit = workflow.setdefault("form_extract_audit", {})
        form_audit["scoring_remark_forms"] = int(form_audit.get("scoring_remark_forms") or 0) + int(
            remark_form_stats.get("scoring_remark_items") or 0)
    from icg.domain.technical_digest import store_scoring_candidates
    catalog_audit = store_scoring_candidates(workflow, file_id, pages, full_scoring_clauses, final_scoring_rows)
    from icg.domain.scoring_table import parse_scoring_tables as _parse_scoring_tables
    table_row_count = len(_parse_scoring_tables(pages)[0])
    # ISSUE-084 封板：技术评分行数与全量评分行数拆分统计——缺失门禁与兜底只看技术卷，
    # 商务/价格评分表的存在绝不顶替技术评分抽取、也不掩盖技术评分缺失告警。
    from icg.domain.scoring_table import scoring_volume as _resolve_volume_rule

    def _clause_volume(clause) -> str:
        volume = str(clause.extra.get("volume") or "")
        if volume in {"technical", "business", "price"}:
            return volume
        return _resolve_volume_rule(
            str(clause.extra.get("score_item") or clause.text or ""),
            str(clause.extra.get("criteria") or ""),
            str(clause.extra.get("category") or ""),
            str(clause.quote or clause.text or ""),
            str(clause.extra.get("part_name") or ""),
        )

    technical_row_count = sum(1 for clause in final_scoring_rows if _clause_volume(clause) == "technical")
    # 多文件聚合：每个文件独立保存信号页与评分行审计，项目级缺失门禁按全部有效文件合并。
    # 后续上传无评分信号的技术规范书，绝不能把主文件已有的评分缺失门禁覆盖掉。
    file_audit = {
        "signal_pages": sorted(set(signal_pages) | set(catalog_audit.get("signal_pages") or [])),
        "catalog": catalog_audit,
        "table_rows": table_row_count,
        "scoring_rows": len(final_scoring_rows),
        "technical_scoring_rows": technical_row_count,
        "heuristic_rows": len(scoring_clauses) - table_row_count if len(scoring_clauses) >= table_row_count else 0,
        "model_rows": int((payload or {}).get("scoring_count") or 0) if isinstance(payload, dict) else 0,
        "llm_fallback": {
            "attempted": bool((fallback_payload or {}).get("attempted")),
            "accepted": len(fallback_accepted),
            "rejected": len(fallback_rejected),
            "error": str((fallback_payload or {}).get("error") or ""),
            "finish_reason": str((fallback_payload or {}).get("finish_reason") or ""),
            "completion_tokens": (fallback_payload or {}).get("completion_tokens"),
            "raw_chars": int((fallback_payload or {}).get("raw_chars") or 0),
            "truncated": bool((fallback_payload or {}).get("truncated")),
        } if fallback_payload is not None else {"attempted": False, "accepted": 0, "rejected": 0, "error": ""},
    }
    workflow.setdefault("scoring_extract_files", {})[str(file_id)] = file_audit
    refresh_scoring_extract_gate(workflow)
    if str(file_id) in (workflow.get("scoring_extract_files") or {}):
        workflow["scoring_extract_audit"]["llm_fallback"] = file_audit["llm_fallback"]
    # 活跃去重索引绝不收录 superseded/rejected 历史行：否则新版同 matter_key 会追加到
    # 旧行 sources 后静默消失，无法进入新版目录挂载池。人工 rejected 但未因文件替代失效的行
    # 仍保留原去重保护。
    # ISSUE-084 §3.2 尾项 #1：同一 matter_key 允许技术/商务/价格评分行各自独立成行
    # （卷首《评标索引表》可见全量评分），去重索引升级为一键多行。
    index: dict[str, list[dict]] = {}
    for existing_row in workflow["requirements"].values():
        if existing_row.get("technical_clause") and not _is_superseded_history_row(workflow, existing_row):
            index.setdefault(existing_row.get("matter_key"), []).append(existing_row)
    for clause in clauses:
        key = _matter_key(clause.text)
        chunk_id = resolve_chunk_id(workflow, file_id, pages, clause.page, clause.quote)
        source = {
            "file_id": file_id, "page": clause.page, "quote": clause.quote,
            "kind": clause.kind, "chunk_id": chunk_id,
        }
        if clause.extra.get("requirement_anchor"):
            source["requirement_anchor"] = clause.extra["requirement_anchor"]
        if clause.extra.get("scoring_physical_row"):
            source["scoring_physical_row"] = {"file_id": file_id, **clause.extra["scoring_physical_row"]}
        if clause.kind == "scoring" and _valid_score_value(clause.extra.get("score")):
            from icg.domain.technical_digest import scoring_source_id
            source["source_span_id"] = scoring_source_id(file_id, clause.page, source.get("scoring_physical_row"),
                                                        clause.quote, str(clause.extra.get("score_item") or clause.text), clause.extra["score"])
        if clause.extract_source:
            source["extract_source"] = clause.extract_source
        # Devin Review 二轮修复3：落库去重同样按评分项身份严格匹配——matter_key 精确相等才命中；
        # 宽松包含去重仅限同文件同页且双方均不涉及评分身份的行（正则/模型重复抽取同一条款的
        # 截断差异场景），严禁跨页或用包含关系把评分行折叠进普通技术条款。
        def _dedupe_hit() -> dict | None:
            clause_volume = str(clause.extra.get("volume") or "")

            def _volume_conflicts(row: dict) -> bool:
                # ISSUE-084 §3.2 尾项 #1：技术部分与商务/价格部分同名评分行各自独立成行；
                # 存量无 scoring_volume 的行与无 volume 的条款不拦截（读时兼容）。
                row_volume = str(row.get("scoring_volume") or "")
                scoring_pair = clause.kind == "scoring" and (row.get("section_kind") == "scoring" or row.get("score_item"))
                return bool(scoring_pair and clause_volume and row_volume
                            and clause_volume in {"technical", "business", "price"}
                            and row_volume in {"technical", "business", "price"}
                            and clause_volume != row_volume)

            for matter, rows in index.items():
                if not matter or not key:
                    continue
                for row in rows:
                    row_source = row.get("source") or {}
                    candidate_anchor = source.get("requirement_anchor")
                    row_anchor = row_source.get("requirement_anchor")
                    if candidate_anchor or row_anchor:
                        # Actual score rows and source-anchored service requirements
                        # are separate entities even where their titles coincide.
                        if clause.kind == "scoring" or row.get("section_kind") == "scoring":
                            continue
                        if candidate_anchor and row_anchor:
                            if candidate_anchor["id"] == row_anchor["id"]:
                                return row
                            continue
                        if candidate_anchor:
                            if anchor_matches_source(candidate_anchor, row_source, pages):
                                return row
                            continue
                        if row_anchor:
                            if anchor_matches_source(row_anchor, source, pages):
                                return row
                            continue
                    if str(matter) == key:
                        row_identity = (row.get("source") or {}).get("scoring_physical_row")
                        identity = source.get("scoring_physical_row")
                        if distinct_scoring_sources(row_identity, identity, str((row.get("source") or {}).get("quote") or ""), clause.quote):
                            continue
                        if _cross_score_item_conflict(row, clause) or _volume_conflicts(row):
                            continue
                        return row
                    row_source = row.get("source") or {}
                    scoring_involved = (
                        clause.kind == "scoring" or row.get("section_kind") == "scoring"
                        or row.get("score") is not None or bool(row.get("score_item"))
                    )
                    same_context = row_source.get("file_id") == file_id and row_source.get("page") == clause.page
                    if not scoring_involved and same_context and _same(str(matter), key):
                        return row
            return None
        superseded_history = _inactive_superseded_hit(workflow, key, file_id)
        hit = _dedupe_hit()
        if hit is not None:
            _restore_superseded_user_removed(workflow, hit, file_id)
            sources = hit.setdefault("sources", [])
            if source not in sources:
                sources.append(source)
            if source.get("scoring_physical_row") and not (hit.get("source") or {}).get("scoring_physical_row"):
                hit["source"] = dict(source)
            if source.get("requirement_anchor") and not (hit.get("source") or {}).get("requirement_anchor"):
                hit["source"] = dict(source)
                if not hit.get("manually_edited") and hit.get("status") != "confirmed":
                    hit["text"] = clause.text
                    hit["matter_key"] = key
                    hit["section_path"] = [clause.number] if clause.number else []
                    route = source["requirement_anchor"]["volume"]
                    hit["volume"] = route
                    hit["category"] = route
                    # This exact full source displaces the old fragment.
                    for stale_key in ("clause_cleaned", "clause_fragment", "fragment_reason", "source_fragment", "extracted_summary"):
                        hit.pop(stale_key, None)
            if clause.kind == "scoring" and hit.get("section_kind") != "scoring":
                hit["text"] = clause.text
                hit["section_kind"] = "scoring"
            _remember_extract(hit, clause)
            _remember_scoring(hit, clause)
            if clause.extra.get("list_point") and not hit.get("list_point"):
                hit["list_point"] = True
            continue
        sources = []
        seen_source_keys = set()
        for clause_source in (clause.sources or [source]):
            source_page = int(clause_source.get("page") or clause.page)
            source_quote = str(clause_source.get("quote") or clause.quote)
            source_key = (source_page, source_quote)
            if source_key in seen_source_keys:
                continue
            seen_source_keys.add(source_key)
            source_entry = {
                "file_id": file_id,
                "page": source_page,
                "quote": source_quote,
                "kind": str(clause_source.get("kind") or clause.kind),
                "chunk_id": resolve_chunk_id(workflow, file_id, pages, source_page, source_quote),
            }
            if (source_page, source_quote) == (source["page"], source["quote"]):
                source_entry.update(source)
            sources.append(source_entry)
        if (source.get("page"), source.get("quote")) not in seen_source_keys:
            sources.insert(0, source)
        source_volume = (source.get("requirement_anchor") or {}).get("volume") or "technical"
        row = {
            "id": new_id("req"),
            "text": clause.text,
            "category": source_volume,
            "volume": source_volume,
            "chapter_id": None,
            "status": "pending",
            "response": "",
            "reason": "",
            "evidence_ids": [],
            "source": dict(source),
            "sources": sources,
            "references": [],
            "reference_status": "none",
            "section_path": [clause.number] if clause.number else [],
            "section_kind": clause.kind,
            "score": None,
            "technical_clause": True,
            "matter_key": key,
        }
        _remember_extract(row, clause)
        _remember_scoring(row, clause)
        if clause.extra.get("list_point") and not row.get("list_point"):
            row["list_point"] = True
        workflow["requirements"][row["id"]] = row
        index.setdefault(key, []).append(row)
        new_ids.add(row["id"])
        if superseded_history is not None and _restore_superseded_user_removed(workflow, superseded_history, file_id):
            for entry in reversed(workflow.get("supersede_mount_audit") or []):
                if entry.get("requirement_id") == superseded_history.get("id") and not entry.get("new_requirement_id"):
                    entry["new_requirement_id"] = row["id"]
                    break
    # ISSUE-069 T02：整条豁免条款（「未要求驻场的标段不含本条」类）派生的条款行打标——
    # 招标原文已声明该条对本标段不适用，目录挂载/偏离表随之排除，不得当成本项目承诺。
    from icg.domain.technical_fact_prefill import exempted_conditional_segments
    shim = {"files": {file_id: {"file_role": "tender", "pages": [{"text": page} for page in pages]}}}
    exempted_segments = exempted_conditional_segments(shim)
    if exempted_segments:
        from icg.domain.technical_source_map import proven_conditional_exemption_anchors
        proven = proven_conditional_exemption_anchors(pages, file_id, source_anchors)
        compact_segments = [re.sub(r"[\s，,、；;。()（）:：|]+", "", seg) for seg in exempted_segments]
        for row in workflow["requirements"].values():
            source = row.get("source") or {}
            if (not row.get("technical_clause") or row.get("service_conditional_exempted")
                    or str(source.get("file_id") or "") != str(file_id)):
                continue
            source_anchor = source.get("requirement_anchor")
            if isinstance(source_anchor, dict):
                if source_anchor.get("id") in proven:
                    row["service_conditional_exempted"] = True
                continue
            quote = str(source.get("quote") or row.get("text") or "")
            needle = re.sub(r"[\s，,、；;。()（）:：|]+", "", quote)
            if len(needle) < 6:
                continue
            if any(needle in seg for seg in compact_segments):
                row["service_conditional_exempted"] = True
    from icg.domain.technical_digest import build_scoring_catalog
    build_scoring_catalog(workflow)
    return {"technical": True, "structured": True, "sections": 0, "extracted": len(clauses),
            "mandatory": 0, "by_section_kind": {}, "skipped_items": {}}
