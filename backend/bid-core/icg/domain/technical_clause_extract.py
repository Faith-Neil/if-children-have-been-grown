# 为什么有这个文件：技术分册只抽取技术服务方案里要响应的事项。
# 它解决什么问题：目录标题和技术评分按语义留下，不靠整行标题或顿号；开标、评标、报价和表格碎片不进矩阵。

from __future__ import annotations

import re
from dataclasses import dataclass, field

from icg.domain.domain import new_id

SPEC_LINE = re.compile(r"^(?:★\s*)?(\d+(?:\.\d+){0,3})[\s.、．]+(\S.{0,80})$")
LIST_SPLIT = re.compile(r"[、，,；;]")
LIST_HINT = re.compile(r"应包含|包括|服务方案|评分内容|详细评分|技术评分|服务内容")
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
NUMBERED_CHILD = re.compile(r"^(?:\d+(?:\.\d+)*|[一二三四五六七八九十]+)[、.．]")
REJECT_LINE = re.compile(r"废标|否决")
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
    if not LIST_SPLIT.search(line) or DROP.search(line) or SKIP_TITLE.search(line):
        return []
    if not LIST_HINT.search(line) and not SERVICE.search(line):
        return []
    points = []
    for index, part in enumerate(LIST_SPLIT.split(line)):
        text = _point(part, index == 0)
        if 2 <= len(text) <= 40 and _kept(text):
            points.append(text)
    return points if len(points) >= 2 else []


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
EXTRACTOR_VERSION = "tech-extract-2"

_SCORE_PAREN = re.compile(r"[（(]\s*(\d+(?:\.\d+)?)\s*分\s*[）)]")
_SCORE_RANGE = re.compile(r"(\d+(?:\.\d+)?)\s*[-~～—]\s*(\d+(?:\.\d+)?)\s*分")
_SCORE_GAIN = re.compile(r"得\s*(\d+(?:\.\d+)?)\s*分")
SCORE_VALUE = re.compile(
    r"[（(]\s*\d+(?:\.\d+)?\s*分\s*[）)]"
    r"|\d+(?:\.\d+)?\s*[-~～—]\s*\d+(?:\.\d+)?\s*分"
    r"|得\s*\d+(?:\.\d+)?\s*分"
)
_SCORING_HINT = re.compile(r"评分|得分|分值|评分标准|评分因素|评审因素|细则")
SCORING_REVIEW_HINT = re.compile(r"独立评审|横向对比|得\s*\d+(?:\.\d+)?\s*分")
_SCORING_TABLE_HEAD = re.compile(r"评分因素|评审因素|评分标准|评审标准|评分表|评审表|评标办法前附表|前附表|详细评审|打分")
_PART_CONTEXT = re.compile(r"(技术部分|商务部分|价格部分)")
_PART_TOTAL = re.compile(r"^[\d.\s、．()（）]*(技术部分|商务部分|价格部分)[（(]?\s*\d+(?:\.\d+)?\s*分?\s*[）)]?$")
_SUBJECTIVE_HINT = re.compile(r"详尽|合理|针对|完善|优劣|方案|保障|承诺|措施|理解|巡检|应急|服务")
_OBJECTIVE_ONLY = re.compile(r"投标报价|价格分|报价得分|资质|业绩|证书|社保|纳税|财务")
_REVIEW_METHOD_ONLY = re.compile(r"^(独立评审|横向对比|集体评审|比较评审)$")


def _score_of(text: str) -> float | None:
    """评分单元格/短句的分值：区间形态取上限（0-2分 → 2）。"""
    matched = _SCORE_PAREN.search(text)
    if matched:
        return float(matched.group(1))
    matched = _SCORE_RANGE.search(text)
    if matched:
        return float(matched.group(2))
    matched = _SCORE_GAIN.search(text)
    if matched:
        return float(matched.group(1))
    return None


def _strip_score(text: str) -> str:
    out = _SCORE_PAREN.sub("", text)
    out = _SCORE_RANGE.sub("", out)
    out = _SCORE_GAIN.sub("", out)
    return out.strip(" ，,；;。()（）|")


def _objective_row(line: str) -> bool:
    return bool(_OBJECTIVE_ONLY.search(line)) and not _SUBJECTIVE_HINT.search(line)


def extract_scoring_rows(pages: list[str]) -> list[TechnicalClause]:
    """评分表头状态机：命中评分表头/评标办法评分区域后，数据行命中分值形态即抽出；
    区域外单行兜底仍要求评分关键词。商务/价格部分不混入技术评分。

    实证形态（ISSUE-069）：数据行只写 `（4分）/ 独立评审`、`横向对比…（0-2分）`、`得5分`，
    评分关键词仅在表头行；父子层级（14分服务方案下辖 7 个 0-2 分子项）须还原。
    单元格语义：部分总分格（技术部分（30分））与条款号格（2.2.4(1)）不是评分项，
    评分项取该行第一个跳过分值格之后的分值承载格，其余长格并入评分标准。
    """
    found: list[TechnicalClause] = []
    in_scoring = False
    part_context = ""
    idle = 0
    parent_item = ""
    parent_score: float | None = None

    def part_total_cell(cell: str):
        return _PART_TOTAL.match(re.sub(r"[\s|]+", "", cell))

    for page_no, raw_page in enumerate(pages, start=1):
        for raw in str(raw_page or "").splitlines():
            line = raw.strip()
            if not line:
                continue
            compact = re.sub(r"[\s|]+", "", line)
            if len(compact) < 2:
                continue
            part_hit = _PART_CONTEXT.search(line)
            if part_hit and len(compact) <= 24:
                part_context = part_hit.group(1)
                if _PART_TOTAL.match(compact):
                    in_scoring = True
                    idle = 0
                    continue
            if _SCORING_TABLE_HEAD.search(line) and ("|" in line or len(compact) <= 30):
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
                        parent_item = ""
                        parent_score = None
                if not hit_value:
                    continue
            else:
                if not (_SCORING_HINT.search(line) and SCORE_VALUE.search(line)):
                    continue
            if not is_row or len(line) > 400:
                continue
            if _objective_row(line):
                continue
            if _PART_TOTAL.match(compact):
                continue
            cells = [cell.strip() for cell in line.strip().strip("|").split("|") if cell.strip()]
            if not cells:
                continue
            # 行内部分总分格先更新上下文（技术部分（30分）/商务部分（20分）常与本部分首项同行）。
            for cell in cells:
                matched_part = part_total_cell(cell)
                if matched_part:
                    part_context = matched_part.group(1)
            if part_context in ("商务部分", "价格部分"):
                continue
            # 单元格归类：跳过分值格/条款号格/部分总分格；首个分值承载格为评分项。
            score_cells: list[tuple[str, float]] = []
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
                cell_score = _score_of(cell)
                if cell_score is not None:
                    score_cells.append((cell, cell_score))
                elif len(cell) >= 4:
                    rest.append(cell)
            if not score_cells:
                continue
            label_cell, score = score_cells[0]
            label = _strip_score(label_cell)
            extra_rest = [cell for cell, _sc in score_cells[1:]]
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
            if _objective_row(label):
                continue
            is_sub = bool(_SCORE_RANGE.search(line)) and score <= 4
            if score >= 3 and len(label) <= 24 and not is_sub:
                parent_item = label
                parent_score = score
                found.append(TechnicalClause(
                    text=label, page=page_no, quote=line.strip()[:400], kind="scoring",
                    extract_source="scoring_rule",
                    extra={"score_item": label, "score": score, "criteria": criteria, "scoring_group": True},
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
                text=label, page=page_no, quote=line.strip()[:400], kind="scoring",
                extract_source="scoring_rule",
                extra={"score_item": score_item, "score": score, "criteria": criteria},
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
            # ISSUE-069：拆分要点只在原文带评分信号时标 scoring，否则按 spec 技术事项处理。
            point_kind = "scoring" if (_SCORING_HINT.search(line) or SCORE_VALUE.search(line)) else "spec"
            for point in points:
                # ISSUE-069：枚举拆分要点（应包含A、B、C）是招标原文列举的独立响应事项，
                # 标记 list_point 防止清洗合并链路把同类名词短语并入补全长句。
                found.append(TechnicalClause(text=point, page=page, quote=line, kind=point_kind, extra={"list_point": True}))
            continue
        if _kept(line) and len(line) <= 80:
            # ISSUE-069：无评分信号的幸存行不再盲标 scoring（实证产生 55 行假评分行）；
            # 命中 DROP 但含真实分值形态的行由 _scoring_exempt 豁免救回。
            kind = "scoring" if (_SCORING_HINT.search(line) or SCORE_VALUE.search(line)) else "spec"
            found.append(TechnicalClause(text=_service_title(line), page=page, quote=line, kind=kind))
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


def _remember_scoring(row: dict, clause: TechnicalClause) -> None:
    """模型三张清单里的评分项、分值、评分标准与★标记，挂到要求行上供清单与目录使用。"""
    for key in ("score_item", "criteria", "star"):
        value = clause.extra.get(key)
        if value not in (None, "") and not row.get(key):
            row[key] = value
    if clause.extra.get("score") is not None and row.get("score") is None:
        row["score"] = clause.extra["score"]


def apply_technical_extract(
    workflow: dict,
    file_id: str,
    pages: list[str],
    new_ids: set[str],
    model=None,
    *,
    model_payload: dict | None = None,
) -> dict:
    """把抽出的条款写入矩阵。同一件事已有一行时，只追加来源，不另起一行。

    model_payload：事务外预跑 extract_with_model 的结果。传入后本函数不再调模型，
    避免长耗时 Ollama 占住 MemoryRepository 全局 RLock 卡住登录。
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
    scoring_clauses = extract_scoring_rows(pages)
    workflow["technical_extract_version"] = EXTRACTOR_VERSION
    workflow["technical_scoring_rows_extracted"] = len(scoring_clauses)
    # 完整性信号：页内同时出现评分表头字样与分值形态却一行评分都没抽出来时，
    # 说明评分表抽取失败，解析完成消息必须按降质明示（ISSUE-069 实证：重庆中烟 22-28 页零抽取）。
    marker_pages = sum(
        1 for page in pages
        if _SCORING_TABLE_HEAD.search(str(page or "")) and SCORE_VALUE.search(str(page or ""))
    )
    workflow["technical_scoring_marker_pages"] = marker_pages
    workflow["scoring_extract_missing"] = bool(marker_pages and not scoring_clauses)
    fresh = capture_pre_drop_lines(pages)
    sidecar = workflow.setdefault("technical_sidecars", {"format_lines": [], "rejection_lines": []})
    for key in ("format_lines", "rejection_lines"):
        bucket = sidecar.setdefault(key, [])
        for line in fresh[key]:
            if line not in bucket:
                bucket.append(line)
    payload = model_payload
    if payload is None and usable_local_model(model):
        payload = extract_with_model(pages, model)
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
            mounts.append(clause)
        clauses = mounts + miss_patch(regex_clauses, model_clauses)
    else:
        clauses = regex_clauses
    # ISSUE-069：确定性评分表抽取与模型/正则结果按事项去重合并（已有优先，确定性补漏），
    # 模型超时或正则误杀时评分项仍进入矩阵。
    # Devin Review 修复3：评分行命中既有占位行时执行元数据合并补全（kind/score_item/score/criteria），
    # 而不是跳过——否则先占位的普通行吞掉评分行后分值与评分标准全部丢失。
    # 匹配纪律：评分项身份按 matter_key 精确相等；宽松包含只用于「无评分元数据的占位行」且
    # 每行至多补全一个评分项，绝不把 14 分/7 分下的独立子项折叠吞并。
    def _merge_scoring_metadata(target: TechnicalClause, source: TechnicalClause) -> None:
        if source.kind == "scoring":
            target.kind = "scoring"
        for meta_key in ("score_item", "criteria", "star"):
            value = source.extra.get(meta_key)
            if value not in (None, "") and target.extra.get(meta_key) in (None, ""):
                target.extra[meta_key] = value
        if source.extra.get("score") is not None and target.extra.get("score") is None:
            target.extra["score"] = source.extra["score"]

    for clause in scoring_clauses:
        key = _matter_key(clause.extra.get("score_item") or clause.text)
        text_key = _matter_key(clause.text)

        def _exact_hit(candidate) -> bool:
            ekey = _matter_key(candidate.extra.get("score_item") or candidate.text)
            etext = _matter_key(candidate.text)
            return bool((key and key in (ekey, etext)) or (text_key and text_key in (ekey, etext)))

        # Devin Review 二轮修复3：两阶段匹配——先遍历全集找精确身份匹配
        # （优先已标 scoring 或 score_item 精确一致的行），防止宽松匹配抢先劫持他页普通条款。
        exact_candidates = [c for c in clauses if _exact_hit(c)]
        target = None
        if exact_candidates:
            target = next(
                (c for c in exact_candidates if c.kind == "scoring" or c.extra.get("score_item")),
                exact_candidates[0],
            )
        else:
            # 宽松补全兜底：仅限同一评分表上下文（同页）且无评分身份的占位行，
            # 禁止跨页劫持普通技术条款；每行至多补全一个评分项，独立子项不折叠。
            for existing in clauses:
                etext = _matter_key(existing.text)
                placeholder = not existing.extra.get("score_item") and existing.extra.get("score") is None
                same_table = existing.page is not None and clause.page is not None and existing.page == clause.page
                if placeholder and same_table and key and len(key) >= 4 and key in etext:
                    target = existing
                    break
        if target is not None:
            _merge_scoring_metadata(target, clause)
        else:
            clauses.append(clause)
    index = {row.get("matter_key"): row for row in workflow["requirements"].values() if row.get("technical_clause")}
    for clause in clauses:
        key = _matter_key(clause.text)
        chunk_id = resolve_chunk_id(workflow, file_id, pages, clause.page, clause.quote)
        source = {
            "file_id": file_id, "page": clause.page, "quote": clause.quote,
            "kind": clause.kind, "chunk_id": chunk_id,
        }
        if clause.extract_source:
            source["extract_source"] = clause.extract_source
        # Devin Review 二轮修复3：落库去重同样按评分项身份严格匹配——matter_key 精确相等才命中；
        # 宽松包含去重仅限同文件同页且双方均不涉及评分身份的行（正则/模型重复抽取同一条款的
        # 截断差异场景），严禁跨页或用包含关系把评分行折叠进普通技术条款。
        def _dedupe_hit() -> dict | None:
            for matter, row in index.items():
                if not matter or not key:
                    continue
                if str(matter) == key:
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
        hit = _dedupe_hit()
        if hit is not None:
            sources = hit.setdefault("sources", [])
            if source not in sources:
                sources.append(source)
            if clause.kind == "scoring" and hit.get("section_kind") != "scoring":
                hit["text"] = clause.text
                hit["section_kind"] = "scoring"
            _remember_extract(hit, clause)
            _remember_scoring(hit, clause)
            if clause.extra.get("list_point") and not hit.get("list_point"):
                hit["list_point"] = True
            continue
        row = {
            "id": new_id("req"),
            "text": clause.text,
            "category": "technical",
            "volume": "technical",
            "chapter_id": None,
            "status": "pending",
            "response": "",
            "reason": "",
            "evidence_ids": [],
            "source": {"file_id": file_id, "page": clause.page, "quote": clause.quote, "chunk_id": chunk_id},
            "sources": [source],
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
        index[key] = row
        new_ids.add(row["id"])
    # ISSUE-069 T02：整条豁免条款（「未要求驻场的标段不含本条」类）派生的条款行打标——
    # 招标原文已声明该条对本标段不适用，目录挂载/偏离表随之排除，不得当成本项目承诺。
    from icg.domain.technical_fact_prefill import exempted_conditional_segments
    shim = {"files": {file_id: {"file_role": "tender", "pages": [{"text": page} for page in pages]}}}
    exempted_segments = exempted_conditional_segments(shim)
    if exempted_segments:
        compact_segments = [re.sub(r"[\s，,、；;。()（）:：|]+", "", seg) for seg in exempted_segments]
        for row in workflow["requirements"].values():
            if not row.get("technical_clause") or row.get("service_conditional_exempted"):
                continue
            quote = str((row.get("source") or {}).get("quote") or row.get("text") or "")
            needle = re.sub(r"[\s，,、；;。()（）:：|]+", "", quote)
            if len(needle) < 6:
                continue
            if any(needle in seg for seg in compact_segments):
                row["service_conditional_exempted"] = True
    return {"technical": True, "structured": True, "sections": 0, "extracted": len(clauses),
            "mandatory": 0, "by_section_kind": {}, "skipped_items": {}}
