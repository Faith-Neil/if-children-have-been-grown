# 为什么有这个文件：列感知评分表解析——按表头列同义词映射解析任意形态的评标办法/评分表。
# 它解决什么问题：旧状态机只认「（N分）/N-M分/得N分」分值形态，`| 评审因素 | 评分标准 | 分值 |` 表的
# 裸数字分值列、跨页合并单元格续表、一格一行变体会整体抽成 0 行且信号失真；这里按列语义解析，
# 与具体行业、具体招标样本无关。

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

FACTOR_HEADS = ("评分因素", "评审因素", "评分项目", "评审项目", "评分内容", "评审内容", "评价指标", "考核内容", "评分项", "指标名称", "评分细项")
CRITERIA_HEADS = ("评分标准", "评审标准", "评分细则", "评审细则", "评分办法", "评分方法", "评分说明", "评分依据")
SCORE_HEADS = ("分值", "分数", "满分", "标准分", "权重", "分值范围", "得分范围", "最高得分")
CATEGORY_HEADS = ("评分类别", "评审类别", "类别", "评分模块")
NUMBER_HEADS = ("序号", "条款号", "编号")
REMARK_HEADS = ("备注", "评审备注", "评分备注", "备注说明")
SCORING_SECTION_HINT = re.compile(r"评标办法|评分标准|评审标准|综合评分|详细评审|评分细则|评审因素|评分因素|评分表|评审表")

_SCORE_PAREN = re.compile(r"[（(]\s*(\d+(?:\.\d+)?)\s*分(?!贝)\s*[）)]")
_SCORE_RANGE = re.compile(r"(\d+(?:\.\d+)?)\s*[-~～—]\s*(\d+(?:\.\d+)?)\s*分(?!贝)")
_SCORE_GAIN = re.compile(r"得\s*(\d+(?:\.\d+)?)\s*分(?!贝)")
_SCORE_PLAIN = re.compile(r"^(\d+(?:\.\d+)?)\s*分?$")
_SCORE_FULL = re.compile(r"满分\s*(\d+(?:\.\d+)?)")
_SCORE_MAX = re.compile(r"最高\s*(\d+(?:\.\d+)?)\s*分(?!贝)")
_SCORE_MAX_STRICT = re.compile(r"最高\s*(\d+(?:\.\d+)?)\s*分(?!贝)")
_PART_TOTAL = re.compile(r"^[\d.\s、．()（）]*(技术部分|商务部分|价格部分)[（(]?\s*\d+(?:\.\d+)?\s*分?\s*[）)]?$")
_BUSINESS_HINT = re.compile(r"商务|价格|报价|资信|资质|业绩")
_SUBJECTIVE_HINT = re.compile(r"详尽|合理|针对|完善|优劣|方案|保障|承诺|措施|理解|巡检|应急|服务")
_STRUCTURAL_HEAD = re.compile(r"^第[0-9一二三四五六七八九十百]+[章节篇]|^[一二三四五六七八九十]+、")
# 评分表标题行（非篇章结构标题）：`2方案服务评分表`、`3.商务及资质评分`、资信评分表 等短行。
# 它们是分表边界与分区上下文来源；句读长文（含。；或超 30 字）绝不误判。
_SCORING_TABLE_TITLE = re.compile(
    r"^(?:\d+(?:\.\d+)*[、.．\s]*|[（(]\d+[)）]\s*)?[^|。；;，,]{0,24}?"
    r"(?:评分表|评审表|评分细则|评审细则|评标办法|评分办法|评价办法|评分标准|评审标准)\s*$"
)
def is_scoring_block_heading(text: str) -> bool:
    """Recognize an actual score-section title, not a prose reference or a scored item.

    The same title predicate opens scope in the table parser, embedded score
    state machine and signal detection (including Markdown heading prefixes).
    """
    line = re.sub(r"^#{1,6}\s+", "", str(text or "").strip()).rstrip("#").strip().rstrip("：:").strip()
    if not line or len(line) > 40 or re.search(r"[|。；;，,]|\d+(?:\.\d+)?\s*分", line):
        return False
    body = re.sub(r"^(?:第[0-9一二三四五六七八九十百]+[章节篇]\s*|[一二三四五六七八九十]+、\s*|\d+(?:\.\d+)*[、.．\s]*)", "", line)
    if re.match(r"^(?:请|须|应|可)?(?:参照|参见|详见|按照|依据|根据|见|执行|采用)", body):
        return False
    return bool(_SCORING_TABLE_TITLE.fullmatch(line) or SCORING_SECTION_HINT.fullmatch(body)
                or (_STRUCTURAL_HEAD.match(line) and SCORING_SECTION_HINT.search(body)))


_LLM_DOWNWARD_LINES = 3
_PAGE_NOISE = re.compile(r"^第\s*\d+\s*页|^\d{1,3}\s*$|^-+\s*\d+\s*-+$")


@dataclass
class ScoringSubItem:
    """评分细则单格内嵌层级子项（ISSUE-084 §3.1）：序号切片 + 内嵌小分 + 短标题。"""

    sub_id: str
    marker: str
    title: str
    score: float | None = None
    criteria: str = ""

    def as_dict(self) -> dict:
        result = {
            "sub_id": self.sub_id, "marker": self.marker, "title": self.title,
            "score": self.score, "criteria": self.criteria,
        }
        result["required_phrases"] = subitem_required_phrases(result)
        return result


@dataclass
class ScoringRow:
    item: str
    score: float | None
    criteria: str
    category: str
    page: int
    quote: str
    source: str = "table"  # table / flat / heuristic / llm
    volume: str = "technical"  # technical / business / price（ISSUE-083 PR-3）
    response_mode: str = "narrative"  # narrative / evidentiary / hybrid（ISSUE-084 前向兼容）
    part_name: str = ""  # 评分表分区上下文（技术部分/商务部分/价格部分，ISSUE-084 §3.2）
    remarks: str = ""  # 备注列原文（独立成字段，绝不混入分值/criteria 解析、不继承上一行空白备注）
    # ---- 五件套层级树（ISSUE-084 §3.1，读时派生、跨行业通用） ----
    parent_summary: str = ""
    sub_items: list[dict] = field(default_factory=list)
    required_phrases: list[str] = field(default_factory=list)
    remarks_constraints: list[dict] = field(default_factory=list)
    cross_references: list[dict] = field(default_factory=list)
    evidence_format: list[str] = field(default_factory=list)
    grading_rubric: dict = field(default_factory=dict)
    # Physical identity survives adapter merges; file/version is bound by the
    # extraction caller. Display names are never the sole source identity.
    physical_row: dict[str, Any] = field(default_factory=dict)


_OCR_SCORE_TOKEN = re.compile(r"([0-9OＯ][0-9OＯ.\s]*?)\s*分")


def normalize_score_ocr(text: str) -> str:
    """分值上下文 OCR 数字归一：数字串整体位于「分」前且至少含一个阿拉伯数字时，
    字母 O/Ｏ 归一为 0、数字间空白折叠（1OO分 → 100分、3 0 分 → 30分）。
    普通正文里的字母 O（型号、ISO 等）不在「分」字邻域，绝不被改写。"""
    def fix(match):
        token = match.group(1)
        if not re.search(r"\d", token):
            return match.group(0)
        compact = token.replace("O", "0").replace("Ｏ", "0")
        compact = re.sub(r"\s+", "", compact)
        if not re.fullmatch(r"\d+(?:\.\d+)?", compact):
            return match.group(0)
        return compact + "分"
    return _OCR_SCORE_TOKEN.sub(fix, str(text or ""))


def parse_score(cell: str) -> float | None:
    """解析分值单元格：裸数字、N分、N-M分（取上限）、满分N、最高N分。"""
    text = normalize_score_ocr(str(cell or "").strip())
    if not text or len(text) > 40:
        return None
    from icg.domain.metric_slots import _NUM, _num
    chinese = re.fullmatch(rf"(?:满分|最高)?[（(]?({_NUM})分[）)]?", text)
    if chinese:
        value = _num(chinese.group(1))
        if value is not None:
            return float(value)
    matched = _SCORE_PLAIN.match(text)
    if matched:
        return float(matched.group(1))
    matched = _SCORE_PAREN.search(text)
    if matched:
        return float(matched.group(1))
    matched = _SCORE_RANGE.search(text)
    if matched:
        return float(matched.group(2))
    matched = _SCORE_GAIN.search(text)
    if matched:
        return float(matched.group(1))
    matched = _SCORE_FULL.search(text)
    if matched:
        return float(matched.group(1))
    matched = _SCORE_MAX.search(text)
    if matched:
        return float(matched.group(1))
    return None


def _cells(line: str) -> list[str] | None:
    stripped = line.strip()
    if "|" not in stripped:
        return None
    if stripped.startswith("|") and stripped.endswith("|"):
        parts = [c.strip() for c in stripped[1:-1].split("|")]
    else:
        parts = [c.strip() for c in stripped.split("|")]
    if len(parts) < 2:
        return None
    if all(re.fullmatch(r":?-{2,}:?", c or "") for c in parts if c):
        return None
    return parts


def _head_role(cell: str) -> str:
    """单元格对应的列角色。去空白后按同义词包含匹配，短格优先精确。"""
    compact = re.sub(r"\s+", "", str(cell or ""))
    if not compact or len(compact) > 12:
        return ""
    for head in NUMBER_HEADS:
        if compact == head or compact.startswith(head):
            return "number"
    # 「评分因素及权重」首先是因素列，不能因为含“权重”被误判成分值列。
    for head in FACTOR_HEADS:
        if head in compact:
            return "factor"
    for head in SCORE_HEADS:
        if head in compact:
            return "score"
    for head in CRITERIA_HEADS:
        if head in compact:
            return "criteria"
    for head in CATEGORY_HEADS:
        if compact == head or compact.startswith(head):
            return "category"
    # 备注列显式归角色：承诺函/否则不得分等硬约束必须进五件套备注提取，
    # 绝不并入评分标准文本污染分值解析。
    for head in REMARK_HEADS:
        if compact == head or compact.startswith(head):
            return "remark"
    return ""


def detect_header(cells: list[str]) -> dict[str, int] | None:
    """表头行识别：必须有 factor 或 criteria，且有 score 列（或 factor+criteria 两列齐备）。返回 col_map。"""
    col_map: dict[str, int] = {}
    for idx, cell in enumerate(cells):
        role = _head_role(cell)
        if role and role not in col_map:
            col_map[role] = idx
    has_factor = "factor" in col_map
    has_criteria = "criteria" in col_map
    has_score = "score" in col_map
    if has_score and (has_factor or has_criteria):
        return col_map
    if has_factor and has_criteria:
        return col_map
    return None


def weight_only_header(cells: list[str], col_map: dict[str, int] | None = None) -> bool:
    """纯权重汇总表表头：只有评分对象 + 权重列，没有评审细则列。

    这类表常用于招标文件前部总述（技术 60 / 商务 10 / 价格 30），不是逐项评分办法；
    绝不能被当作可镜像的评分明细表。"""
    mapping = col_map if col_map is not None else detect_header(cells)
    if not mapping or "criteria" in mapping or "score" not in mapping:
        return False
    score_idx = mapping["score"]
    return score_idx < len(cells) and "权重" in re.sub(r"\s+", "", str(cells[score_idx] or ""))


def weight_only_row_has_detail(cells: list[str], col_map: dict[str, int]) -> bool:
    """权重候选表的数据行带有未映射实质描述列时，它不是纯汇总表。

    表头变体（如空白第三列）可能只映射出「因素 + 权重」；只要行内额外列出现
    非数字、非序号的分档/方法描述，就恢复按明细评分表解析，绝不整表误杀。"""
    mapped = set(col_map.values())
    for index, cell in enumerate(cells):
        if index in mapped:
            continue
        compact = re.sub(r"\s+", "", str(cell or ""))
        if len(compact) >= 4 and parse_score(compact) is None and not re.fullmatch(r"[\d.\s、．()（）-]+", compact):
            return True
    return False


def has_verified_technical_scoring(table_rows: list, model_payload: dict | None) -> bool:
    """技术评分兜底跳过判定：只看技术分卷，商务/价格同名或计数不得顶替。"""
    for row in table_rows or []:
        volume = getattr(row, "volume", None)
        if volume is None and isinstance(row, dict):
            volume = row.get("volume")
        if str(volume or "") == "technical":
            return True
    try:
        return int((model_payload or {}).get("technical_scoring_count") or 0) > 0
    except (TypeError, ValueError):
        return False


# 明确商务资质主语：项名以注册资本/案例/资质/业绩/资信等客观资信名词开头时，
# 描述里再出现「服务/技术/方案」等泛词也不得反判为技术评分（ISSUE-084 终验 P0-2）。
_BUSINESS_SUBJECT = re.compile(
    r"^(?:注册资本|注册资金|合同案例|项目案例|类似案例|工程案例|企业资质|人员资质|系统资质|体系资质|"
    r"资质证书|企业资信|资信|信誉|类似业绩|项目业绩|企业业绩|投标人业绩|合同业绩|业绩|财务状况|财务审计)"
)


def _is_business(category: str, factor: str) -> bool:
    joined = f"{category} {factor}"
    if not _BUSINESS_HINT.search(joined):
        return False
    if _BUSINESS_SUBJECT.match(re.sub(r"\s+", "", str(factor or ""))):
        return True
    return not _SUBJECTIVE_HINT.search(joined)


_PRICE_FORMULA = re.compile(
    r"评标基准价|基准价|偏差率|报价得分|价格得分|价格分|投标报价.{0,24}(?:公式|计算|得分)|"
    r"(?:报价|价格).{0,12}(?:计算公式|评分公式|得分计算)|(?:评标价格|有效报价).{0,20}(?:平均|最低|基准)"
)
_PRICE_ITEM = re.compile(r"^(?:报价|价格|投标报价|投标总报价|报价得分|价格得分|报价部分|价格部分|价格分)$")
_EVIDENCE_HINT = re.compile(
    r"证书|资格证|职称|学历|社保|业绩|案例|合同|证明|检测报告|审计报告|人数|年以上|人以上|得分"
)
_NARRATIVE_HINT = re.compile(
    r"方案|计划|措施|服务|保障|实施|运维|应急|巡检|培训|组织|管理|理解|分析|流程|制度|质量|安全|团队|人员配置|人员配备|岗位配置"
)


def price_formula_item(item: str, criteria: str = "", quote: str = "") -> bool:
    """通用价格公式检测器：只看报价得分/基准价/偏差率等公式语义，不绑定行业或样本。"""
    compact_item = re.sub(r"\s+", "", str(item or ""))
    evidence = re.sub(r"\s+", "", " ".join(str(part or "") for part in (criteria, quote)))
    return bool(
        _PRICE_ITEM.fullmatch(compact_item)
        or _PRICE_FORMULA.search(compact_item)
        or (_PRICE_FORMULA.search(evidence) and re.search(r"报价|价格", compact_item + evidence[:80]))
    )


def explicit_price_item(item: str) -> bool:
    """Recognize explicit price row titles independently of merged section cells."""
    title = re.sub(r"\s+", "", canonical_scoring_item(item))
    return bool(re.fullmatch(r"(?:投标总?|评审)?(?:报价|价格)(?:得分|评分|部分)?", title))


def scoring_volume(item: str, criteria: str = "", category: str = "", quote: str = "", part_name: str = "") -> str:
    """评分行三分流：技术 / 商务 / 价格。缺省按分区上下文与公式语义读时推断。

    ISSUE-084 §3.2 尾项 #2：part_name（评分表分区标签）置顶裁决——即便细分类别列写
    「服务保障/综合实力」等中性词，商务/价格分区标签也 100% 锁定对应 volume，绝不漂进技术分册。
    """
    if explicit_price_item(item):
        return "price"
    compact_part = re.sub(r"[\s|]+", "", str(part_name or ""))
    # 分区标签识别放宽中间夹词形态：商务资质评分表/商务及资质评分/资信评分 等同样锁定分区。
    if re.search(r"商务部分|商务评审|商务评分|商务标|商务[^，、。；]{0,5}(?:评分|评审|评价)|资信[^，、。；]{0,4}(?:评分|评审)|资质评分", compact_part):
        return "business"
    if re.search(r"价格部分|报价部分|价格评审|价格评分|(?:价格|报价)[^，、。；]{0,5}(?:评分|评审)", compact_part):
        return "price"
    compact_item = re.sub(r"\s+", "", str(item or ""))
    compact_category = re.sub(r"\s+", "", str(category or ""))
    evidence = " ".join(str(part or "") for part in (item, criteria, category, quote))
    if price_formula_item(item, criteria, quote) or re.search(r"价格部分|报价部分", compact_category):
        return "price"
    if re.search(r"商务部分", compact_category):
        return "business"
    # 项名先规范化再分流：拼接格变体（项名+合计分值+细则）里的「服务/技术」泛词不得参与裁决。
    compact_canonical = re.sub(r"\s+", "", canonical_scoring_item(item))
    explicit_technical = bool(re.search(r"技术部分|技术评审|技术评分", compact_part + compact_category))
    if not explicit_technical and _BUSINESS_SUBJECT.match(compact_canonical):
        return "business"
    if _is_business(category, canonical_scoring_item(item)) and not re.search(r"方案|服务|运维|实施|保障|措施|团队|人员配置", compact_canonical):
        return "business"
    # 纯客观业绩/资质类不属于技术方案写作；人员量化细则若属于技术评分章仍保持 technical。
    if re.fullmatch(r"(?:业绩|类似业绩|项目业绩|企业业绩|投标人业绩|类似项目业绩|合同业绩)", compact_canonical):
        return "business"
    return "technical"


def infer_response_mode(item: str, criteria: str = "", volume: str = "") -> str:
    """ISSUE-084 前向轻量字段：叙述型 / 举证型 / 混合型，读时按规则推断。"""
    if volume == "price":
        return "evidentiary"
    blob = re.sub(r"\s+", "", str(item or "") + str(criteria or ""))
    narrative = bool(_NARRATIVE_HINT.search(blob))
    evidentiary = bool(_EVIDENCE_HINT.search(blob) or objective_or_price_item(item, criteria))
    if volume == "business":
        # Business routing excludes technical mounts independently of
        # response mode. Actual narrative + documentary evidence may coexist.
        explicit_evidence = bool(re.search(r"证书|资格证|职称|学历|社保|业绩|案例|合同|证明|检测报告|审计报告|人数|年以上|人以上", blob))
        return "hybrid" if narrative and explicit_evidence else "evidentiary"
    if narrative and evidentiary:
        return "hybrid"
    if evidentiary:
        return "evidentiary"
    if narrative:
        return "narrative"
    return "hybrid"


# ---------------------------------------------------------------- 评分五件套层级树（ISSUE-084 §3.1）
# 单格评分细则常内嵌同级序号层级（（一）（二）/（1）（2）/①②③/1、2、）。这里按四族序号
# 优先级择一切片，全部带连续递增守卫，彻底排除 1.5倍、7×24、2.2.4条 等数值/条号干扰；
# 规则只依赖序号拓扑与通用句式，不含任何行业、样本或固定表名。
_CN_DIGIT = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_CIRCLED = {"①": 1, "②": 2, "③": 3, "④": 4, "⑤": 5, "⑥": 6, "⑦": 7, "⑧": 8, "⑨": 9, "⑩": 10}
_MARKER_A = re.compile(r"[（(]\s*([一二三四五六七八九十]{1,3})\s*[）)]")
_MARKER_B = re.compile(r"[（(]\s*(\d{1,2})\s*[）)](?!\s*分)")
_MARKER_C = re.compile(r"[①②③④⑤⑥⑦⑧⑨⑩]")
# 族 D 硬守卫：行首或分号/换行后的点顿号序号，序号后必须紧跟非数字词，
# 从根上排除小数（1.5倍）、乘式（7×24）与条号（2.2.4条）。
_MARKER_D = re.compile(r"(?:^|[\n；;：:。])\s*(\d{1,2})\s*[、．.]\s*(?=[^\d\s.、．])", re.MULTILINE)


def _cn_number(text: str) -> int | None:
    """中文小写数字（一~九十九）转整数；不认识的串返回 None。"""
    body = str(text or "").strip()
    if not body:
        return None
    if body in _CN_DIGIT:
        return _CN_DIGIT[body]
    if body == "十":
        return 10
    if body.startswith("十") and len(body) == 2 and body[1] in _CN_DIGIT:
        return 10 + _CN_DIGIT[body[1]]
    if len(body) == 2 and body[0] in _CN_DIGIT and body[1] == "十":
        return _CN_DIGIT[body[0]] * 10
    if len(body) == 3 and body[0] in _CN_DIGIT and body[1] == "十" and body[2] in _CN_DIGIT:
        return _CN_DIGIT[body[0]] * 10 + _CN_DIGIT[body[2]]
    return None


def _ascending_run(candidates: list[tuple[int, int, int, str]]) -> list[tuple[int, int, int, str]]:
    """从 (start, end, value, marker) 候选中挑出以 1 起、连续递增的最长序号段。

    只有真序号序列才满足「1 紧随其后是 2」；引用性编号（详见（三）条）与散点数值
    无法构成该拓扑，自然被拒绝。
    """
    best: list[tuple[int, int, int, str]] = []
    run: list[tuple[int, int, int, str]] = []
    for candidate in candidates:
        if run and candidate[2] == run[-1][2] + 1:
            run.append(candidate)
        else:
            if len(run) >= 2 and run[0][2] == 1 and len(run) > len(best):
                best = list(run)
            run = [candidate] if candidate[2] == 1 else []
    if len(run) >= 2 and run[0][2] == 1 and len(run) > len(best):
        best = list(run)
    return best


def _family_candidates(text: str) -> dict[str, list[tuple[int, int, int, str]]]:
    found: dict[str, list[tuple[int, int, int, str]]] = {"A": [], "B": [], "C": [], "D": []}
    for matched in _MARKER_A.finditer(text):
        value = _cn_number(matched.group(1))
        if value is not None:
            found["A"].append((matched.start(), matched.end(), value, matched.group(0)))
    occupied = [(start, end) for start, end, _value, _marker in found["A"]]

    def overlaps(start: int, end: int) -> bool:
        return any(start < span[1] and span[0] < end for span in occupied)

    for matched in _MARKER_B.finditer(text):
        if overlaps(matched.start(), matched.end()):
            continue
        found["B"].append((matched.start(), matched.end(), int(matched.group(1)), matched.group(0)))
    for matched in _MARKER_C.finditer(text):
        found["C"].append((matched.start(), matched.end(), _CIRCLED[matched.group(0)], matched.group(0)))
    for matched in _MARKER_D.finditer(text):
        # end() 不含行首/分号前导：切片边界从序号本体起算，前导符号留给上一段。
        start = matched.start(1)
        found["D"].append((start, matched.end(), int(matched.group(1)), matched.group(0).strip()))
    return found


def _subitem_title(segment: str) -> str:
    """子项短标题：取冒号/逗号/句号前名词主干，剥掉内嵌分值形态，控制在 4～22 字。"""
    head = re.split(r"[：:，,。；;]", segment.strip(), maxsplit=1)[0]
    head = re.sub(r"[（(]\s*\d+(?:\.\d+)?\s*分\s*[）)]", "", head)
    head = re.sub(r"\d+(?:\.\d+)?\s*[-~～—]\s*\d+(?:\.\d+)?\s*分", "", head)
    head = head.strip(" ，,；;。、（）()")
    if len(head) > 22:
        head = head[:22].strip(" ，,、的")
    return head


def parse_criteria_hierarchy(criteria: str, total_score: float | None = None) -> dict:
    """评分细则单格内嵌层级解析：四族同级递增序号按 A→B→C→D 优先级择一匹配切片。

    返回 {"parent_summary": 首个序号前总述, "sub_items": [ScoringSubItem dict], "family": 命中文族}；
    无有效层级时 sub_items 为空、parent_summary 为空串（调用方回退使用完整 criteria）。
    """
    text = str(criteria or "").strip()
    empty = {"parent_summary": "", "sub_items": [], "family": ""}
    if len(text) < 8:
        return empty
    candidates = _family_candidates(text)
    for family in ("A", "B", "C", "D"):
        run = _ascending_run(candidates[family])
        if len(run) < 2:
            continue
        first_start = run[0][0]
        parent = text[:first_start].strip(" ，,；;。：:")
        items: list[dict] = []
        for index, (start, end, value, marker) in enumerate(run):
            tail = run[index + 1][0] if index + 1 < len(run) else len(text)
            segment = text[end:tail].strip(" ，,；;。\n")
            if not segment:
                continue
            # 子项内嵌小分只看切片前段（防把后续子项或档位分错挂到本项）。
            window = segment[:80]
            sub_score: float | None = None
            paren = _SCORE_PAREN.search(window)
            ranged = _SCORE_RANGE.search(window)
            gain = _SCORE_GAIN.search(window)
            if paren is not None and (ranged is None or paren.start() <= ranged.start()):
                sub_score = float(paren.group(1))
            elif ranged is not None:
                sub_score = float(ranged.group(2))
            elif gain is not None:
                sub_score = float(gain.group(1))
            items.append(ScoringSubItem(
                sub_id=f"{value}", marker=marker.strip(), title=_subitem_title(segment),
                score=sub_score, criteria=segment[:300],
            ).as_dict())
        if len(items) < 2:
            return empty
        return {"parent_summary": parent[:200], "sub_items": items, "family": family}
    # 族 E·加分制流水句（ISSUE-084 终验 P1-3）：无编号、以分号/句号分隔、逐段「……，加N分」
    # 的并列加分构型。只在四族编号全部落空后尝试；每个子项段必须自带 加N分 分值形态，
    # 档位评分（得N分）、扣分规则与普通长句绝不误切，编号列举构型的既有成功率不受影响。
    bonus = re.compile(r"加\s*(\d+(?:\.\d+)?)\s*分(?!贝)")
    segments = [seg.strip(" ，,；;。\n") for seg in re.split(r"[；;。]\s*", text) if seg.strip(" ，,；;。\n")]
    bonus_count = sum(1 for seg in segments if bonus.search(seg))
    if len(segments) >= 2 and bonus_count >= 2 and len(segments) - bonus_count <= 1:
        items = []
        parent = ""
        for seg in segments:
            matched = bonus.search(seg)
            if matched is None:
                if not items and not parent:
                    parent = seg
                elif items:
                    items[-1]["criteria"] = (items[-1]["criteria"] + "；" + seg)[:300]
                continue
            # 冒号引导的加分导语（按以下内容累计加分：……）属于总述不是首个子项标题，
            # 只在导语含评分/加分动作词时剥离，普通「标题：说明」构型绝不误切。
            if not items and not parent:
                intro = re.match(r"^(.{2,60}?)[：:](.+)$", seg)
                if intro and re.search(r"加分|评分|评审|累计|按以下|依据|按照", intro.group(1)):
                    parent = intro.group(1).strip(" ，,；;。")
                    seg = intro.group(2).strip(" ，,；;。")
                    matched = bonus.search(seg) or matched
            items.append(ScoringSubItem(
                sub_id=f"E{len(items) + 1}", marker="", title=_subitem_title(seg),
                score=float(matched.group(1)), criteria=seg[:300],
            ).as_dict())
        if len(items) >= 2:
            return {"parent_summary": parent[:200], "sub_items": items, "family": "E"}
    return empty


# 打分套话：不是评标对象本身，进 required_phrases 只会稀释评委目视锚点。
_GRADING_CLICHE = re.compile(
    r"方案合理|内容完整|得满分|酌情扣分|横向对比|酌情|打分|评分|得分|扣分|不得分|"
    r"完全响应|完全符合|优秀|良好|一般|较差|合格|不合格|^(?:优|良|中|差)$"
)


def _clean_phrase(text: str) -> str:
    phrase = re.sub(r"[（(]\s*\d+(?:\.\d+)?\s*分\s*[）)]", "", str(text or ""))
    phrase = re.sub(r"\d+(?:\.\d+)?\s*[-~～—]\s*\d+(?:\.\d+)?\s*分", "", phrase)
    phrase = phrase.strip(" ，,；;。、：:（）()的")
    phrase = re.sub(r"^(?:但不限于|不限于|至少包括|例如|如|以及|并且)\s*", "", phrase)
    phrase = re.sub(r"^提供给[^，。；、]{1,24}?的(?=.{2,})", "", phrase)
    # 并列宾语尾部的评审动作词（评审/评价/考核）不是评标对象本体，剥掉保留名词主干。
    for tail in ("评审", "评价", "考核"):
        if phrase.endswith(tail) and len(phrase) - len(tail) >= 2:
            phrase = phrase[: -len(tail)]
            break
    return phrase


def _phrase_ok(phrase: str) -> bool:
    if not (2 <= len(phrase) <= 30):
        return False
    if _GRADING_CLICHE.search(phrase):
        return False
    return bool(re.search(r"[一-鿿A-Za-z]", phrase))


def extract_required_phrases(parent_summary: str, sub_items: list[dict], criteria: str) -> list[str]:
    """评委目视锚点短语：并列宾语词组（围绕/包含/涵盖/针对……）+ 子项标题合并去重，剔除打分套话。"""
    phrases: list[str] = []

    def add(phrase: str) -> None:
        cleaned = _clean_phrase(phrase)
        if _phrase_ok(cleaned) and cleaned not in phrases:
            phrases.append(cleaned)

    for source in (parent_summary, criteria if not parent_summary else ""):
        for matched in re.finditer(r"(?:围绕|包含|涵盖|针对|包括|主要包括)(?:但不限于)?([^。；;：:\n]{2,120}?)(?:进行|开展|予以|等|，|。|；|：|$)", str(source or "")):
            body = matched.group(1)
            for piece in re.split(r"[、，,]|\s*(?:以及|及)\s*|\s(?:和|与)\s", body):
                add(piece)
    for item in sub_items or []:
        for phrase in subitem_required_phrases(item):
            add(phrase)
    return phrases[:12]



def subitem_required_phrases(item: dict) -> list[str]:
    """Only use the local sub-item's own title/criteria, never the parent's other tiers."""
    fields = item or {}
    criteria = str(fields.get("criteria") or "")
    title = _clean_phrase(str(fields.get("title") or ""))
    local = extract_required_phrases("", [], criteria)
    context = re.sub(r"\s+", "", criteria + title)
    for raw in fields.get("required_phrases") or []:
        phrase = _clean_phrase(raw)
        if phrase and _phrase_ok(phrase) and re.sub(r"\s+", "", phrase) in context and phrase not in local:
            local.append(phrase)
    if _phrase_ok(title) and title not in local:
        local.insert(0, title)
    # Bonus conditions include the operative duration; scoring syntax is not a visual anchor.
    for match in re.finditer(r"增加\s*\d+(?:\.\d+)?\s*(?:个)?(?:月|年|天|日)(?:及以上|以上)?", criteria):
        phrase = _clean_phrase(match.group())
        if _phrase_ok(phrase) and phrase not in local:
            local.append(phrase)
    return local


_TIER_LABEL = re.compile(r"(一档|二档|三档|四档|五档|第[一二三四五]档|优秀|良好|优|良|中|一般|合格|较差|差|不合格)")
_TIER_SCORE_RANGE = re.compile(r"(\d+(?:\.\d+)?)\s*[-~～—]\s*(\d+(?:\.\d+)?)\s*分")
_TIER_SCORE_SINGLE = re.compile(r"(?:得|计|为)\s*(\d+(?:\.\d+)?)\s*分")
_DEDUCTION_RULE = re.compile(r"每(缺|少|有一处|项|处|个|条|次)[^。；;]{0,16}?扣\s*(\d+(?:\.\d+)?)\s*分")
_ZERO_REDLINE = re.compile(r"(未提供|不提供|缺少|缺失|缺项|漏项|否则|未附|未按要求提供)[^。；;]{0,40}?(不得分|计\s*0\s*分|按\s*0\s*分|为\s*0\s*分)")


def extract_grading_rubric(criteria: str) -> dict:
    """赋分逻辑结构化：tiered 档位区间 / deduction 扣分规则 / zero_redlines 一票归零。"""
    text = str(criteria or "")
    tiers: list[dict] = []
    for segment in re.split(r"[。；;\n]", text):
        piece = segment.strip()
        if not piece:
            continue
        label = _TIER_LABEL.search(piece)
        if label is None:
            continue
        # 单字档位词只在词首或紧跟标点时成立，防止「优先/良好性」等普通词误中。
        if len(label.group(1)) == 1 and label.start() > 0 and re.search(r"[一-鿿]", piece[label.start() - 1]):
            continue
        ranged = _TIER_SCORE_RANGE.search(piece)
        single = _TIER_SCORE_SINGLE.search(piece)
        if ranged is None and single is None:
            continue
        entry = {"label": label.group(1), "description": piece[:60]}
        if ranged is not None:
            entry["min"], entry["max"] = float(ranged.group(1)), float(ranged.group(2))
        else:
            entry["score"] = float(single.group(1))
        tiers.append(entry)
    deductions = [
        {"trigger": matched.group(0)[:40], "amount": float(matched.group(2)),
         "capped": bool(re.search(r"扣完为止|扣完即止|扣完即停", text))}
        for matched in _DEDUCTION_RULE.finditer(text)
    ]
    zero_redlines = [matched.group(0)[:80] for matched in _ZERO_REDLINE.finditer(text)]
    kinds = sum([bool(tiers), bool(deductions), bool(zero_redlines)])
    if kinds > 1:
        rubric_type = "mixed"
    elif tiers:
        rubric_type = "tiered"
    elif deductions:
        rubric_type = "deduction"
    elif zero_redlines:
        rubric_type = "zero_redlines"
    else:
        rubric_type = "flat"
    return {"type": rubric_type, "tiers": tiers, "deductions": deductions, "zero_redlines": zero_redlines}


_COMMITMENT_DOC = re.compile(r"承诺函|承诺书|声明书|声明函|保证书")
_FORMAL_DOC = re.compile(r"检测报告|测试报告|检验报告|公证书|公证文件|审计报告|原厂授权|授权证明|证明文件")
_SCAN_DOC = re.compile(r"截图|架构图|拓扑图|系统图")
_CERT_DOC = re.compile(r"证书|资质证明|资格证明")
_CONTRACT_DOC = re.compile(r"合同|发票|中标通知书")
_PROVIDE_VERB = re.compile(r"(?:须|需|应|必须|要求)?.{0,10}(?:提供|出具|提交|附|附上|附加)")
_SEAL_RULE = re.compile(r"加盖[^。；;]{0,12}(?:公章|鲜章|印章|骑缝章)|公章|鲜章")


def extract_remarks_constraints(criteria: str) -> list[dict]:
    """评分标准/备注列硬形式约束：承诺函、盖章、第三方证明——供 form_requirements 自动桥接。"""
    constraints: list[dict] = []
    seen: set[str] = set()

    def add(kind: str, obj: str, sentence: str) -> None:
        key = f"{kind}:{obj}"
        if key in seen:
            return
        seen.add(key)
        constraints.append({
            "kind": kind, "object": obj, "text": sentence[:240],
            "zero_score_if_missing": bool(re.search(r"不得分|计\s*0\s*分|按\s*0\s*分", sentence)),
        })

    for sentence in re.split(r"(?<=[。；;])|\n", str(criteria or "")):
        piece = sentence.strip()
        if len(piece) < 4:
            continue
        if not _PROVIDE_VERB.search(piece) and not _SEAL_RULE.search(piece):
            continue
        doc = _COMMITMENT_DOC.search(piece)
        if doc is not None:
            add("commitment_letter", doc.group(0), piece)
            continue
        formal = _FORMAL_DOC.search(piece)
        if formal is not None:
            add("formal_deliverable", formal.group(0), piece)
            continue
        scan = _SCAN_DOC.search(piece)
        cert = _CERT_DOC.search(piece)
        contract = _CONTRACT_DOC.search(piece)
        if scan is not None:
            add("evidence_attachment", scan.group(0), piece)
        elif cert is not None and re.search(r"复印件|扫描件|加盖|盖章", piece):
            add("evidence_attachment", cert.group(0), piece)
        elif contract is not None and re.search(r"复印件|扫描件|加盖|盖章|附", piece):
            add("evidence_attachment", contract.group(0), piece)
        elif scan is None and cert is None and contract is None and re.search(r"加盖|盖章|公章|鲜章", piece):
            add("seal", "公章", piece)
    return constraints


_CROSS_REF = re.compile(r"(详见|参见|见|参照)\s*(第[0-9一二三四五六七八九十百]+章(?:第[0-9一二三四五六七八九十百]+节)?|附件\s*[0-9一二三四五六七八九十]+)")


def extract_cross_references(criteria: str) -> list[dict]:
    """条款映射引用（详见第X章第Y节/见附件N）。"""
    found: list[dict] = []
    for matched in _CROSS_REF.finditer(str(criteria or "")):
        entry = {"text": matched.group(0)[:60], "target": matched.group(2)}
        if entry not in found:
            found.append(entry)
    return found[:6]


def infer_evidence_format(criteria: str, remarks: list[dict], volume: str) -> list[str]:
    """举证形式枚举：scheme_narrative / commitment_letter / certificate_scan /
    contract_invoice / test_report / screenshot_architecture。"""
    text = str(criteria or "")
    formats: list[str] = []

    def add(kind: str) -> None:
        if kind not in formats:
            formats.append(kind)

    for constraint in remarks or []:
        kind = str((constraint or {}).get("kind") or "")
        obj = str((constraint or {}).get("object") or "")
        if kind == "commitment_letter":
            add("commitment_letter")
        elif kind == "formal_deliverable":
            if re.search(r"检测|测试|检验", obj):
                add("test_report")
            else:
                add("certificate_scan")
        elif kind == "evidence_attachment":
            if re.search(r"截图|架构图|拓扑", obj):
                add("screenshot_architecture")
            elif re.search(r"合同|发票", obj):
                add("contract_invoice")
            else:
                add("certificate_scan")
    if re.search(r"截图|架构图|拓扑图", text):
        add("screenshot_architecture")
    if re.search(r"检测报告|测试报告|检验报告", text):
        add("test_report")
    if re.search(r"合同|发票|中标通知书", text) and re.search(r"业绩|案例|复印|扫描", text):
        add("contract_invoice")
    if re.search(r"证书|资格证|职称|学历", text):
        add("certificate_scan")
    if not formats and volume == "technical":
        add("scheme_narrative")
    return formats


def build_scoring_five_pack(row: ScoringRow) -> ScoringRow:
    """评分五件套抽取器（ISSUE-084 §3.1）：层级树 + 目视锚点短语 + 赋分结构 + 备注形式约束 + 引用/举证。

    幂等：显式已置的非空值保留，空缺部分按 criteria/quote 确定性补齐。
    """
    criteria_text = str(row.criteria or "") or str(row.quote or "")
    # 备注列只服务形式约束/举证形式/一票否决提取；评分层级与目视锚点必须只从
    # criteria 解析，避免「（一）提交签字版承诺函；（二）附公章」被拆成假评分小节。
    remark_text = str(row.remarks or "").strip()
    constraint_text = f"{criteria_text}；{remark_text}" if criteria_text and remark_text else (remark_text or criteria_text)
    hierarchy = parse_criteria_hierarchy(criteria_text, row.score)
    if not row.parent_summary and hierarchy["parent_summary"]:
        row.parent_summary = hierarchy["parent_summary"]
    if not row.sub_items and hierarchy["sub_items"]:
        row.sub_items = hierarchy["sub_items"]
    for sub in row.sub_items or []:
        if isinstance(sub, dict):
            local = subitem_required_phrases(sub)
            if local or "required_phrases" not in sub:
                sub["required_phrases"] = local
    if not row.required_phrases:
        row.required_phrases = extract_required_phrases(row.parent_summary, row.sub_items, criteria_text)
    if not row.grading_rubric:
        row.grading_rubric = extract_grading_rubric(constraint_text)
    if not row.remarks_constraints:
        row.remarks_constraints = extract_remarks_constraints(constraint_text)
    if not row.cross_references:
        row.cross_references = extract_cross_references(criteria_text)
    if not row.evidence_format:
        row.evidence_format = infer_evidence_format(constraint_text, row.remarks_constraints, row.volume)
    return row


def five_pack_fields(item: str, score: float | None, criteria: str, category: str = "",
                     quote: str = "", volume: str = "technical", part_name: str = "") -> dict:
    """从散字段构造五件套（供非表来源评分行补齐，状态机/模型兜底路径同源）。"""
    row = ScoringRow(
        item=str(item or ""), score=score, criteria=str(criteria or ""), category=str(category or ""),
        page=1, quote=str(quote or ""), volume=volume if volume in {"technical", "business", "price"} else "technical",
        part_name=str(part_name or ""),
    )
    build_scoring_five_pack(row)
    return {
        "parent_summary": row.parent_summary, "sub_items": row.sub_items,
        "required_phrases": row.required_phrases, "remarks_constraints": row.remarks_constraints,
        "cross_references": row.cross_references, "evidence_format": row.evidence_format,
        "grading_rubric": row.grading_rubric,
    }


FIVE_PACK_KEYS = (
    "parent_summary", "sub_items", "required_phrases", "remarks_constraints",
    "cross_references", "evidence_format", "grading_rubric",
)


def ensure_five_pack_extra(extra: dict) -> dict:
    """评分 extra 缺哪个五件套字段补哪个；已有显式值绝不覆盖。"""
    if not isinstance(extra, dict):
        return extra
    missing = [key for key in FIVE_PACK_KEYS if not extra.get(key)]
    if not missing:
        return extra
    built = five_pack_fields(
        str(extra.get("score_item") or ""), extra.get("score"), str(extra.get("criteria") or ""),
        str(extra.get("category") or ""), str(extra.get("quote") or ""), str(extra.get("volume") or "technical"),
        str(extra.get("part_name") or ""),
    )
    for key in missing:
        if built.get(key):
            extra[key] = built[key]
    return extra



def annotate_scoring_row(row: ScoringRow) -> ScoringRow:
    """补齐 ScoringRow 的三分流与响应模式派生字段（人工显式值优先）。"""
    row.volume = row.volume if row.volume in {"technical", "business", "price"} else scoring_volume(row.item, row.criteria, row.category, row.quote, row.part_name)
    if explicit_price_item(row.item):
        row.volume = "price"
    elif row.volume == "technical":
        inferred = scoring_volume(row.item, row.criteria, row.category, row.quote, row.part_name)
        row.volume = inferred
    # dataclass 默认 narrative 只是缺省占位，不代表人工显式选择；缺省值仍按语义重推断。
    row.response_mode = infer_response_mode(row.item, row.criteria, row.volume) if row.response_mode in {"", "narrative"} or row.response_mode not in {"narrative", "evidentiary", "hybrid"} else row.response_mode
    build_scoring_five_pack(row)
    return row


def _row_from_cells(
    cells: list[str], col_map: dict[str, int], prev: dict[str, str], page_no: int, line: str,
    part_context: str = "",
) -> tuple[ScoringRow | None, dict[str, str]]:
    """按列映射解析数据行。左缺格（合并单元格/rowspan）继承上一行；多出的格并入 criteria。

    part_context 在首次 annotate 前绑定：商务/价格分区标签置顶锁定 volume，
    分区下行（如商务部分的价格评估）绝不被公式语义提前定性后粘住。"""
    ncols = max(col_map.values()) + 1
    values: dict[str, str] = dict(prev)
    row_cells = list(cells)
    if len(row_cells) < ncols:
        missing = ncols - len(row_cells)

        def alignment_evidence(candidate: list[str]) -> int:
            rank = 0
            factor_idx = col_map.get("factor")
            score_idx = col_map.get("score")
            number_idx = col_map.get("number")
            if factor_idx is not None:
                value = candidate[factor_idx].strip()
                if value:
                    if re.search(r"[一-鿿A-Za-z]", value) and not _SCORE_PLAIN.fullmatch(value):
                        rank += 3
                    elif _SCORE_PLAIN.fullmatch(value):
                        rank -= 4
            if score_idx is not None:
                value = candidate[score_idx].strip()
                if _SCORE_PLAIN.fullmatch(normalize_score_ocr(value)):
                    rank += 5
                elif parse_score(value) is not None:
                    rank += 2
                elif value:
                    rank -= 4
            if number_idx is not None and candidate[number_idx].strip():
                rank += 2 if re.fullmatch(r"[0-9.、．()（）]+", candidate[number_idx].strip()) else -1
            return rank

        # An omitted trailing cell and a left-rowspan absence are different.
        # Prefer a right alignment only when the role evidence supports it.
        candidates = [
            [""] * offset + row_cells + [""] * (missing - offset)
            for offset in range(missing + 1)
        ]
        aligned = max(candidates, key=lambda candidate: (alignment_evidence(candidate), -candidates.index(candidate)))
    else:
        aligned = row_cells[:ncols]
    extra_cells = row_cells[ncols:] if len(row_cells) > ncols else []
    for role, idx in col_map.items():
        if role == "remark":
            continue  # 备注列不进跨行继承缓存：空白备注就是无备注，绝不沿用上一行
        if idx < len(aligned) and aligned[idx]:
            values[role] = aligned[idx]
    number = values.get("number", "")
    factor = values.get("factor", "")
    criteria = values.get("criteria", "")
    explicit_factor = col_map.get("factor") is not None and bool(aligned[col_map["factor"]].strip())
    if explicit_factor and "criteria" in col_map and not aligned[col_map["criteria"]].strip():
        criteria = ""
        values.pop("criteria", None)
    category = values.get("category", "")
    # 本行显式出现的格优先于继承：逐列用 aligned 刷新。
    for role, idx in col_map.items():
        if idx < len(aligned) and aligned[idx]:
            if role == "number":
                number = aligned[idx]
            elif role == "factor":
                factor = aligned[idx]
            elif role == "criteria":
                criteria = aligned[idx]
            elif role == "category":
                category = aligned[idx]
    # 拼接格拆分（ISSUE-084 终验 P0-3）：评审因素格常把「项名＋合计N分＋全部细则」一格装下。
    # 项名与细则必须确定性分离——项名进三分流与跨源去重身份，明细回 criteria 供五件套层级解析；
    # 部分总分格（技术部分（30分））不是评分项，绝不参与拆分。
    # ISSUE-084 封板 P1：拆分前先留存标题/细则边界总分候选（如 （10分））——拆分会把该标注
    # 剥入明细，空分值列行的分值取数将退化为细则里第一条加分/扣分条件分（得2分）。
    boundary_total: float | None = None
    if factor and not bool(_PART_TOTAL.match(re.sub(r"[\s|]+", "", factor))):
        boundary_total = title_boundary_score(factor)
        split_item, split_detail = split_scoring_item_text(factor)
        if split_item and split_detail:
            factor = split_item
            criteria = (split_detail + "；" + criteria).strip("；") if criteria else split_detail
    # 备注列只读本行显式格（rowspan 左缺对齐后仍为本行内容），空白即无备注；
    # 独立传给五件套备注/证据提取器，绝不并入 criteria 污染分值解析。
    remark = ""
    remark_idx = col_map.get("remark")
    if remark_idx is not None and remark_idx < len(aligned) and aligned[remark_idx]:
        remark = re.sub(r"\s+", " ", aligned[remark_idx]).strip()[:240]
    # 行尾多出的格：末格为裸数字时按位置分值列对待（表头分值格缺失/合并的变体），
    # 否则并入 criteria。
    positional_score: float | None = None
    if extra_cells:
        tail = extra_cells[-1].strip()
        bare = _SCORE_PLAIN.match(tail)
        if bare and len(extra_cells) == 1:
            positional_score = float(bare.group(1))
            extra_cells = extra_cells[:-1]
        if extra_cells:
            criteria = (criteria + "；" + "；".join(c for c in extra_cells if c)).strip("；")
    # 分值：score 列优先，其次行尾位置分值，最后 factor/criteria 内嵌分值形态。
    # 部分总分格（技术部分（30分））的分值不属于本行评分项，不得作为行分值来源。
    factor_is_part_total = bool(_PART_TOTAL.match(re.sub(r"[\s|]+", "", factor)))
    score: float | None = None
    score_from_column = False
    score_idx = col_map.get("score")
    if score_idx is not None and score_idx < len(aligned) and aligned[score_idx]:
        score = parse_score(aligned[score_idx])
        score_from_column = score is not None
    if score is None and positional_score is not None:
        score = positional_score
        score_from_column = True
    # 标题边界总分候选：优先级位于显式分值列与位置分之后、细则内单条条件分之前。
    if score is None and boundary_total is not None:
        score = boundary_total
    if score is None:
        for text in ("" if factor_is_part_total else factor, criteria):
            if not text:
                continue
            found = parse_score(text)
            if found is not None:
                score = found
                break
    if score is None:
        return None, values
    # 分工红线：表头无分值列、分值只能从内嵌形态（（N分）/N-M分）抠出的表，是 CQ 式父子层级
    # 内嵌分值表——状态机（technical_clause_extract）是它的权威解析器，列解析整体让位，
    # 避免产生无父项上下文的劣化重复行。列解析的主战场是带分值列语义的表（裸数字列/表头变体）。
    if not score_from_column and score_idx is None:
        return None, values
    # 评分项名：factor 列；若 factor 是部分总分（技术部分（30分））或非内容格，回退 criteria 首句。
    item = re.sub(r"[（(]\s*\d+(?:\.\d+)?\s*分\s*[）)]", "", factor).strip(" ，,；;。")
    item = re.sub(r"\d+(?:\.\d+)?\s*[-~～—]\s*\d+(?:\.\d+)?\s*分", "", item).strip(" ，,；;。")
    item = re.sub(r"^\d+(?:\.\d+)*[、.．\s]*", "", item).strip()
    item = re.sub(r"[（(]\s*[）)]", "", item).strip(" ，,；;。")
    if factor_is_part_total:
        item = ""
    if not item and criteria:
        first = re.split(r"[，,。；;]", criteria)[0].strip()
        first = re.sub(r"[（(]\s*\d+(?:\.\d+)?\s*分\s*[）)]", "", first).strip(" ，,；;。")
        first = re.sub(r"\d+(?:\.\d+)?\s*[-~～—]\s*\d+(?:\.\d+)?\s*分", "", first).strip(" ，,；;。")
        first = re.sub(r"[（(]\s*[）)]", "", first).strip(" ，,；;。")
        item = first[:30]
    if not item or len(item) < 2:
        return None, values
    if len(item) > 60:
        item = item[:60]
    clean_criteria = re.sub(r"\s+", " ", criteria).strip()[:400]
    row = ScoringRow(
        item=item, score=score, criteria=clean_criteria, category=category.strip(),
        page=page_no, quote=line.strip()[:400], source="table",
        part_name=str(part_context or ""), remarks=remark,
    )
    return annotate_scoring_row(row), values


_SCORING_INSTRUCTION_ITEM = re.compile(
    r"^(?:完全符合|完全满足|满足要求|得满分|每条|每少|每缺|扣完为止|最高\s*\d|满分|需提供|须提供|提供.*(?:合同|证明).*(?:复印件|盖章))"
)
# ISSUE-079：客观/报价类评分项名单与模型核验侧对齐并扩展——业绩/报价类纯客观项
# 与人数/年限/证书/社保类客观人员加分项不得通过规则路径绕过进入技术评分矩阵。
_OBJECTIVE_ITEM = re.compile(
    r"^(?:业绩|类似业绩|项目业绩|企业业绩|投标人业绩|类似项目业绩|合同业绩|"
    r"报价|价格|投标报价|投标总报价|报价得分|价格得分|报价部分|价格部分)$"
)
# 客观人员加分项特征：评分项涉及人员/团队，且细则必须用人数阈值、证书数量、社保或年限
# 直接对应确定分值（得 X 分/每提供一项得 X 分/最高得 X 分/得满分）。仅出现「人数」「证书」
# 不构成客观项；酌情评分、横向对比、合理性评审等主观或混合细则保留为技术评分项。
_OBJECTIVE_PERSONNEL_MEASURE = re.compile(
    r"(?:\d+(?:\.\d+)?\s*(?:人|名)以上|人数\s*\d+|人以上|证书|资格证|职称|学历|社保|经验\s*\d|年以上)"
)
_DETERMINISTIC_SCORE_RULE = re.compile(
    r"得\s*\d+(?:\.\d+)?\s*分|"
    r"每(?:满足|提供|具备|具有|增加).{0,24}?得\s*\d+(?:\.\d+)?\s*分|"
    r"最高\s*(?:得)?\s*\d+(?:\.\d+)?\s*分|得满分"
)
_SUBJECTIVE_REVIEW_HINT = re.compile(
    r"酌情|横向对比|综合评审|合理性|优劣|先进性|可行性|针对性|完整性|完善性|完备性|科学性|可操作性"
)
_PERSONNEL_ITEM = re.compile(r"人员|团队|项目负责人|项目经理")


def _objective_personnel_quantified(item: str, criteria: str) -> bool:
    """人员类确定性量化计分规则才是客观项；主观/混合评审不误杀。"""
    compact_item = re.sub(r"\s+", "", str(item or ""))
    compact_criteria = re.sub(r"\s+", "", str(criteria or ""))
    if not compact_criteria or not _PERSONNEL_ITEM.search(compact_item):
        return False
    if _SUBJECTIVE_REVIEW_HINT.search(compact_criteria):
        return False
    return bool(
        _OBJECTIVE_PERSONNEL_MEASURE.search(compact_criteria)
        and _DETERMINISTIC_SCORE_RULE.search(compact_criteria)
    )


def objective_or_price_item(item: str, criteria: str = "") -> bool:
    """规则侧与模型侧共享的客观/报价评分项判定（ISSUE-079 统一收口）。"""
    text = re.sub(r"\s+", "", str(item or ""))
    if _OBJECTIVE_ITEM.fullmatch(text):
        return True
    return _objective_personnel_quantified(item, criteria)


# ---------------------------------------------------------------- 评分项名规范化（ISSUE-084 终验 P0-3）
# 真实评分表常把「项名 + 合计N分 + 全部细则」拼接进同一格；模型/状态机行也会把分值与明细后缀
# 粘进项名。这里把项名与明细确定性拆开：项名是评标对象名词本身，明细回到 criteria 供五件套解析。
# 规则只依赖合计/分值/标点/数字金额的通用拓扑，不含任何行业、样本或固定表名。
_ITEM_TOTAL_CUT = re.compile(r"[，,：:；;。\s]*(?:合计|共计|总计)\s*\d+(?:\.\d+)?\s*分(?:\s*[：:、，,。；;]\s*)?")
_ITEM_PAREN_SCORE = re.compile(r"[（(]\s*\d+(?:\.\d+)?\s*分\s*[）)]")
_ITEM_RANGE_SCORE = re.compile(r"\d+(?:\.\d+)?\s*[-~～—]\s*\d+(?:\.\d+)?\s*分")
_ITEM_FULL_SCORE = re.compile(r"满分\s*\d+(?:\.\d+)?\s*分?")
# 数字金额边界：「注册资本500万-1000万……」这类项名与金额直接相邻的构型，
# 项名是金额前的中文名词主干；单位守卫防止「数据库2.0方案」被误切。
_ITEM_DIGIT_AMOUNT = re.compile(r"^([一-鿿][一-鿿A-Za-z]{1,13}?)(?=\d+(?:\.\d+)?\s*(?:万|元|年|人|名|个|项|次|分|%|％))")


def title_boundary_score(text: str) -> float | None:
    """标题/细则边界处的总分候选：项名之后、评分细则之前的第一个分值标注
    （（N分）/满分N分/N-M分/合计N分）。空分值列行的行分值取数用它优先于细则内
    单条加分/扣分条件分；无边界标注时返回 None，绝不从句中后段猜测。"""
    raw = normalize_score_ocr(re.sub(r"\s+", " ", str(text or "")).strip())
    if not raw:
        return None
    working = re.sub(r"^\d+(?:\.\d+)*[、.．]\s*", "", raw).strip()
    candidates: list[tuple[int, str]] = []
    for pattern in (_ITEM_TOTAL_CUT, _ITEM_PAREN_SCORE, _ITEM_FULL_SCORE, _ITEM_RANGE_SCORE):
        for match in pattern.finditer(working):
            if match.start() >= 2:
                candidates.append((match.start(), match.group(0)))
    if not candidates:
        return None
    _pos, token = min(candidates, key=lambda pair: pair[0])
    parsed = parse_score(token)
    if parsed is not None:
        return parsed
    digit = re.search(r"\d+(?:\.\d+)?", token)
    return float(digit.group(0)) if digit else None


def split_scoring_item_text(text: str) -> tuple[str, str]:
    """拼接格拆分：返回 (规范项名, 明细后缀)。无拼接痕迹时明细为空串、项名即原文清洗结果。"""
    raw = normalize_score_ocr(re.sub(r"\s+", " ", str(text or "")).strip())
    if not raw:
        return "", ""
    working = re.sub(r"^\d+(?:\.\d+)*[、.．]\s*", "", raw).strip()
    detail_parts: list[str] = []
    total = _ITEM_TOTAL_CUT.search(working)
    if total is not None:
        head = working[:total.start()]
        tail = working[total.end():].strip(" ，,；;。：:")
        if tail:
            detail_parts.append(tail)
    else:
        head = working
    # 首个内嵌分值标注（（N分）/满分N分/N-M分）是项名与细则的边界：标注后的内容属于细则，
    # 不能留在项名里与后续明细粘连；行首即分值（（4分）独立评审）时无项名可切，仅剥标注。
    score_marks = sorted(
        [m for pattern in (_ITEM_PAREN_SCORE, _ITEM_FULL_SCORE, _ITEM_RANGE_SCORE) for m in pattern.finditer(head)],
        key=lambda m: m.start(),
    )
    remainder = ""
    boundary = next((m for m in score_marks if m.start() >= 2), None)
    if boundary is not None:
        trailing = head[boundary.end():].strip(" ，,；;。：:")
        if trailing:
            remainder = trailing
        head = head[:boundary.start()]
    else:
        head = _ITEM_PAREN_SCORE.sub("", head)
        head = _ITEM_FULL_SCORE.sub("", head)
        head = _ITEM_RANGE_SCORE.sub("", head)
    head = re.sub(r"^\d+(?:\.\d+)*[、.．\s]+", "", head).strip(" ，,；;。")
    item = head
    punct = re.search(r"[，,：:；;。]", head)
    if punct is not None and punct.start() >= 2:
        punct_tail = head[punct.end():].strip(" ，,；;。：:")
        # ISSUE-084 封板 P0：冒号/分隔符后段只是简短子标题（接口规范/兼容要求，无评分细则
        # 或分值描述证据）时，它是项名组成部分而非可剥离明细——`技术能力：接口规范` 与
        # `技术能力：兼容要求` 是两个独立评分项，截成同一键 `技术能力` 会合并丢分。
        tail_compact = re.sub(r"[\s，,、；;。()（）:：|]", "", punct_tail)
        has_detail_evidence = bool(re.search(r"\d|得分|加分|扣分|满分|分值|评分|计分|打分|否则|不得分", punct_tail))
        short_subtitle = bool(punct_tail) and not has_detail_evidence and len(tail_compact) <= 8
        if not short_subtitle:
            item = head[:punct.start()]
            remainder = (punct_tail + "；" + remainder).strip("；") if remainder else (punct_tail or remainder)
    amount = _ITEM_DIGIT_AMOUNT.match(item)
    # 数字金额边界只在拼接长句上生效：短项名内含服务年限/人数（如「3年运维方案」）绝不误切。
    if amount is not None and len(item) >= 8 and len(item) - len(amount.group(1)) >= 3:
        leading = amount.group(1)
        amount_tail = item[len(leading):].strip(" ，,；;。：:")
        remainder = (amount_tail + "；" + remainder).strip("；") if remainder else amount_tail
        item = leading
    if remainder:
        detail_parts.insert(0, remainder)
    item = item.strip(" ，,；;。、（）()：:")
    if len(item) > 60:
        item = item[:60].strip(" ，,、的")
    detail = "；".join(part for part in detail_parts if part)
    return item, detail[:400]


def canonical_scoring_item(text: str) -> str:
    """评分项规范名：剥离拼接的合计分值与明细后缀后的评标对象名词本身。"""
    item, _detail = split_scoring_item_text(text)
    if item:
        return item
    fallback = re.sub(r"\s+", " ", str(text or "")).strip().strip(" ，,；;。")
    return fallback[:60]


def scoring_item_key(text: str) -> str:
    """跨来源评分项身份键：规范名去空白标点。同一评标对象的拼接/干净变体归一键。"""
    return re.sub(r"[\s，,、；;。()（）:：|]+", "", canonical_scoring_item(text))


def _scoring_item_key(text: str) -> str:
    return re.sub(r"[\s，,、；;。()（）:：|]+", "", str(text or ""))


def _merge_scoring_row(target: ScoringRow, source: ScoringRow) -> None:
    """同一评分项的重复代表行合并：保留首行身份，细则取更完整者，五件套互补，绝不整行丢弃证据。"""
    if not str(target.criteria or "").strip() and str(source.criteria or "").strip():
        target.criteria = source.criteria
    elif len(str(source.criteria or "")) > len(str(target.criteria or "")) + 40:
        target.criteria = source.criteria
    if not target.part_name and source.part_name:
        target.part_name = source.part_name
    if not target.category and source.category:
        target.category = source.category
    if not target.remarks and source.remarks:
        target.remarks = source.remarks
    if len(source.sub_items or []) > len(target.sub_items or []):
        target.sub_items = source.sub_items
        target.parent_summary = target.parent_summary or source.parent_summary
    for key in ("required_phrases", "evidence_format", "remarks_constraints", "cross_references"):
        merged = list(getattr(target, key, None) or [])
        for value in getattr(source, key, None) or []:
            if value not in merged:
                merged.append(value)
        setattr(target, key, merged)
    if not target.grading_rubric and source.grading_rubric:
        target.grading_rubric = source.grading_rubric


def normalize_scoring_rows(rows: list[ScoringRow], *, include_non_mountable: bool = False) -> list[ScoringRow]:
    """评分项代表行归一：说明行不独立计分；同一评分项同一总分合并为一条（证据互补不丢失）。"""
    normalized: list[ScoringRow] = []
    seen: dict[tuple, ScoringRow] = {}
    for row in rows:
        annotate_scoring_row(row)
        item = re.sub(r"\s+", "", str(row.item or ""))
        if _SCORING_INSTRUCTION_ITEM.search(item):
            continue
        if not include_non_mountable and objective_or_price_item(row.item, row.criteria) and row.volume == "technical":
            continue  # 技术客观项不进入旧技术写作视图；全量清册仍需保留。
        if row.volume == "technical" and objective_or_price_item(row.item, row.criteria):
            row.response_mode = "evidentiary"
        # Exact same normalized source quote is a duplicated OCR representation.
        # Distinct criteria or physical cells must not be collapsed by name/score.
        key = (row.volume, scoring_item_key(row.item), row.score)
        if include_non_mountable:
            key += (re.sub(r"\s+", "", row.quote), re.sub(r"\s+", "", row.criteria))
        if key in seen:
            _merge_scoring_row(seen[key], row)
            continue
        seen[key] = row
        normalized.append(row)
    return normalized


def part_hint_from_heading(text: str) -> str:
    """结构标题/评分表标题行声明的默认分区（技术部分/商务部分/价格部分）。

    只有明确指向单一分区时才生效；「技术、商务及价格评分」这类综合标题保持中性，
    交由表内分区列或独立分区标签决定。非标题行（句读长文、普通正文）一律返回空串。
    状态机（technical_clause_extract）复用同一识别，保证跨解析器分区上下文一致。
    """
    line = re.sub(r"^#{1,6}\s+", "", str(text or "").strip()).rstrip("#").strip()
    if not line:
        return ""
    if not (_STRUCTURAL_HEAD.match(line) or is_scoring_block_heading(line)):
        return ""
    value = re.sub(r"[\s|]+", "", line)
    # 括号内只是标题修饰语（如「技术人员配置」），不参与分区并列判断；
    # 「技术、商务及价格评分」这类括号外的明确并列仍保持中性。
    structural = re.sub(r"（[^）]*）|\([^)]*\)", "", value)
    broad = [bool(re.search(r"技术", structural)), bool(re.search(r"商务", structural)), bool(re.search(r"价格|报价", structural))]
    if sum(broad) > 1:
        return ""
    parts: list[str] = []
    # 中间夹词形态一并识别：商务资质评分表/商务及资质评分/资信评分/价格计算评分 等。
    if re.search(r"技术部分|技术评审|技术评分|技术标|技术[^，、。；]{0,5}(?:评分|评审|评价)", structural):
        parts.append("技术部分")
    if re.search(r"商务部分|商务评审|商务评分|商务标|商务[^，、。；]{0,5}(?:评分|评审|评价)|资信[^，、。；]{0,4}(?:评分|评审)|资质评分", structural):
        parts.append("商务部分")
    if re.search(r"价格部分|价格评审|价格评分|报价部分|(?:价格|报价)[^，、。；]{0,5}(?:评分|评审|评价)", structural):
        parts.append("价格部分")
    return parts[0] if len(parts) == 1 else ""


def parse_scoring_tables(pages: list[str], *, include_non_mountable: bool = False) -> tuple[list[ScoringRow], dict]:
    """列感知评分表解析主入口。跨页续表：活动表头在换页后同列数时保持；
    遇连续 ≥2 行长度 >30 的非表格正文、新表头或结构标题结束。返回 (rows, audit)。"""
    from icg.domain.technical_clause_extract import _non_scoring_area_heading

    rows: list[ScoringRow] = []
    audit: dict[str, Any] = {"non_technical_rows": 0, "skipped_objective": 0, "tables": 0}
    active_map: dict[str, int] | None = None
    active_weight_only = False
    prev_values: dict[str, str] = {}
    prose_run = 0
    part_context = ""
    pending_part = ""
    table_width = 0
    table_sequence = 0
    pending_candidates: list[dict] = []
    headerless_scoring = False

    def end_table(clear_pending: bool = False) -> None:
        nonlocal active_map, active_weight_only, prev_values, prose_run, part_context, pending_part, table_width, headerless_scoring
        active_map = None
        table_width = 0
        active_weight_only = False
        prev_values = {}
        prose_run = 0
        # 表内继承分区随表结束；跨表头分区状态只在明确离开当前评分片段时清空。
        part_context = ""
        if clear_pending:
            pending_part = ""
            headerless_scoring = False

    def title_part(text: str) -> str:
        return part_hint_from_heading(text)

    def standalone_part(text: str) -> str:
        """完整的独立分区标签；评分细则正文里偶然提到“商务部分”绝不切换分区。"""
        compact = re.sub(r"[\s|]+", "", str(text or ""))
        matched = _PART_TOTAL.match(compact)
        if matched:
            return matched.group(1)
        if compact in ("技术部分", "商务部分", "价格部分"):
            return compact
        return ""

    for page_no, raw_page in enumerate(pages, start=1):
        for line_no, raw in enumerate(str(raw_page or "").splitlines(), start=1):
            line = raw.strip()
            if not line:
                continue
            if _PAGE_NOISE.match(line) or len(line) <= 2:
                continue  # 页眉页脚短行忽略不计，不中断续表
            cells = _cells(line)
            if cells is None:
                # Share the semantic non-scoring boundary with the embedded
                # score state machine. Plain OCR headings and Markdown
                # headings are equally authoritative section boundaries.
                if _non_scoring_area_heading(line):
                    end_table(clear_pending=True)
                    continue
                heading = re.sub(r"^#{1,6}\s+", "", line).rstrip("#").strip()
                label_part = standalone_part(heading)
                scoring_heading = is_scoring_block_heading(line)
                structural_boundary = bool(_STRUCTURAL_HEAD.match(heading)
                                           and not re.search(r"\d+(?:\.\d+)?\s*分(?!钟|贝|米)", heading))
                if not label_part and (structural_boundary or scoring_heading):
                    end_table(clear_pending=True)
                    # A new scoring heading explicitly reopens scope; other
                    # structural headings end it, including headerless mode.
                    pending_part = title_part(heading)
                    headerless_scoring = scoring_heading
                    continue
                if label_part:
                    if active_map is not None:
                        # 独立分区标签同时服务两类后续内容：同表头续行立即切换当前分区；
                        # 紧随其后、列结构不同的新表头也可继承同一个标签。继承缓存绝不跨分区沿用。
                        part_context = label_part
                        pending_part = label_part
                        prev_values = {}
                        prose_run = 0
                    else:
                        pending_part = label_part
                    continue
                if active_map is not None or headerless_scoring:
                    if len(line) > 30:
                        prose_run += 1
                        if prose_run >= 2:
                            end_table(clear_pending=True)
                    continue
                # 非表格行：一格一行表头探测在下方单独处理
                continue
            # 分隔行跳过
            if all(re.fullmatch(r":?-{2,}:?", c or "") for c in cells if c):
                continue
            header = detect_header(cells)
            if header is not None:
                continued = "续" in line or active_map == header
                active_map = header
                table_width = len(cells)
                table_sequence += 1
                active_weight_only = weight_only_header(cells, header)
                prev_values = {}
                prose_run = 0
                if not continued:
                    # pending_part 是当前评分分区的跨表头继承状态，不是一次性标签；
                    # 只有结构标题、表内明确切分区或离开评分区域才改变它。
                    part_context = pending_part
                audit["tables"] += 1
                continue
            if active_map is None:
                # Some OCR sources retain the scored rows but lose the table
                # header. Accept only source-declared scoring context and
                # exact numbered factor | score | total geometry. Both score
                # cells must carry explicit point units, never ordinary
                # quantities from a requirements or quotation table.
                if headerless_scoring and len(cells) == 4 and re.fullmatch(r"\d+", cells[0].strip()):
                    body, score_cell, total_cell = (str(value).strip() for value in cells[1:])
                    score_match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*分", score_cell)
                    total_match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*分", total_cell)
                    if score_match and total_match and 0 < float(score_match.group(1)) <= float(total_match.group(1)):
                        name, criteria = split_scoring_item_text(body)
                        score = float(score_match.group(1))
                        boundary = title_boundary_score(body)
                        if name and len(name) >= 2 and (boundary is None or boundary == score):
                            row = annotate_scoring_row(ScoringRow(
                                item=name[:60], score=score, criteria=criteria[:400], category=pending_part,
                                page=page_no, quote=line[:400], source="table", part_name=pending_part,
                                physical_row={"page": page_no, "line": line_no, "cell": 1, "layout": "headerless",
                                              "part": pending_part, "item": scoring_item_key(name), "score": score},
                            ))
                            rows.append(row)
                            prose_run = 0
                            if row.volume in {"business", "price"}:
                                audit["non_technical_rows"] += 1
                continue
            if active_weight_only:
                prose_run = 0
                if weight_only_row_has_detail(cells, active_map):
                    active_weight_only = False
                else:
                    continue  # 权重汇总行不是逐项评审细则，不参与评分明细与镜像触发。
            # With an explicit score column, a flattened OCR line can hold
            # several logical rows. Only split on a complete repeated header
            # geometry and score/factor evidence, never on a condition score
            # inside a standard or remark.
            cell_groups = [(0, cells)]
            if table_width and "score" in active_map and "factor" in active_map and len(cells) > table_width:
                score_col, factor_col = active_map["score"], active_map["factor"]

                def proved_group(group: list[str]) -> bool:
                    return (max(score_col, factor_col) < len(group)
                            and bool(re.search(r"[一-鿿A-Za-z]", group[factor_col]))
                            and bool(_SCORE_PLAIN.fullmatch(normalize_score_ocr(group[score_col].strip()))))

                groups = [(start, cells[start:start + table_width]) for start in range(0, len(cells), table_width)]
                if len(groups) > 1 and all(proved_group(group) for _, group in groups):
                    cell_groups = groups
            prose_run = 0
            for cell_offset, group_cells in cell_groups:
                # 部分上下文：技术部分/商务部分/价格部分切换。逐格识别部分总分格
                # （常与本部分首项同行，如 `2.2.4(2) | 商务部分（20分） | 人员配置（4分） | …`）。
                part_switched = False
                for cell in group_cells:
                    compact_cell = re.sub(r"[\s|]+", "", cell)
                    cell_part = _PART_TOTAL.match(compact_cell)
                    if cell_part:
                        part_context = cell_part.group(1)
                        part_switched = True
                    elif re.fullmatch(r"[\d.\s、．()（）]*(?:技术部分|商务部分|价格部分)", compact_cell):
                        part_context = re.search(r"技术部分|商务部分|价格部分", compact_cell).group(0)
                        part_switched = True
                if part_switched:
                    # 表内分区单元格明确切换后，后续换表头也应继承“当前实际分区”；
                    # 普通同表头数据行不消费这个跨表头状态。
                    pending_part = part_context
                group_quote = "|".join(group_cells) if len(cell_groups) > 1 else line
                row, prev_values = _row_from_cells(group_cells, active_map, prev_values, page_no, group_quote, part_context)
                if row is None:
                    score_idx = active_map.get("score")
                    factor_idx = active_map.get("factor")
                    # An explicit factor with an absent score is a visible unresolved
                    # source row, not silent success. Empty merged continuation cells
                    # are not score rows.
                    if (score_idx is not None and factor_idx is not None
                            and factor_idx < len(group_cells)
                            and re.search(r"[一-鿿A-Za-z]", group_cells[factor_idx])
                            and not _PART_TOTAL.match(re.sub(r"[\s|]+", "", group_cells[factor_idx]))):
                        criteria_idx = active_map.get("criteria")
                        pending_candidates.append({"page": page_no, "table": table_sequence, "line": line_no,
                                                   "cell": cell_offset + factor_idx, "part": part_context,
                                                   "item": group_cells[factor_idx][:80], "quote": group_quote[:400],
                                                   "criteria": group_cells[criteria_idx][:400] if criteria_idx is not None and criteria_idx < len(group_cells) else ""})
                    continue
                row.physical_row = {"page": page_no, "table": table_sequence, "line": line_no,
                                    "cell": cell_offset + active_map.get("factor", 0),
                                    "part": part_context, "item": scoring_item_key(row.item), "score": row.score}
                # ISSUE-084 §3.2 尾项 #2：分区标签显式落行并拼入类别，part_name 置顶锁定商务/价格分流，
                # 带细分类别的商务评分行绝不混入技术卷。
                row.part_name = part_context
                if part_context and part_context not in row.category:
                    row.category = f"{part_context}·{row.category}" if row.category else part_context
                annotate_scoring_row(row)
                # ISSUE-084 §3.2 尾项 #1：商务/价格评分行不再解析即丢，携带准确 volume 完整保留；
                # 技术挂载由下游 technical_scope.scoring_volume_allows_mount 统一拦截，
                # 卷首《评标索引表》因此可见技术 + 商务 + 价格全量评分清单。
                if row.volume in {"business", "price"}:
                    audit["non_technical_rows"] += 1
                rows.append(row)

    # 一格一行形态：≥2 个连续表头词行 → 列数 k，后续按 k 行一组，组内 score 列可解析才接受。
    rows.extend(_parse_line_by_line(pages, audit))
    # ISSUE-084 §3.2：skipped_business 更名 non_technical_rows；保留同名兼容别名，
    # 旧审计消费者（含既有测试）读取口径不变——计数含义为「识别为商务/价格的评分行」，
    # 区别仅在行不再被丢弃而是携带 volume 完整保留。
    audit["skipped_business"] = audit.get("non_technical_rows", 0)
    audit["unresolved_rows"] = pending_candidates
    if include_non_mountable:
        duplicate_quotes = {}
        for row in rows:
            key = (row.volume, scoring_item_key(row.item), row.score, re.sub(r"\s+", "", row.quote))
            duplicate_quotes.setdefault(key, []).append(row)
        audit["ambiguous_duplicates"] = [
            {"item": group[0].item, "score": group[0].score, "volume": group[0].volume,
             "quote": group[0].quote, "page": group[0].page, "physical_rows": [row.physical_row for row in group]}
            for group in duplicate_quotes.values() if len(group) > 1
            and len({(row.page, row.physical_row.get("line"), row.physical_row.get("cell")) for row in group}) > 1
        ]
    return normalize_scoring_rows(rows, include_non_mountable=include_non_mountable), audit


def _parse_line_by_line(pages: list[str], audit: dict) -> list[ScoringRow]:
    found: list[ScoringRow] = []
    for page_no, raw_page in enumerate(pages, start=1):
        indexed_lines = [(n, ln.strip()) for n, ln in enumerate(str(raw_page or "").splitlines(), 1) if ln.strip()]
        lines = [ln for _, ln in indexed_lines]
        idx = 0
        while idx < len(lines):
            roles: list[str] = []
            start = idx
            while idx < len(lines) and "|" not in lines[idx]:
                role = _head_role(lines[idx])
                if not role:
                    break
                roles.append(role)
                idx += 1
            if len(roles) < 2 or "score" not in roles or ("factor" not in roles and "criteria" not in roles):
                idx = start + 1
                continue
            col_count = len(roles)
            score_pos = roles.index("score")
            factor_pos = roles.index("factor") if "factor" in roles else None
            criteria_pos = roles.index("criteria") if "criteria" in roles else None
            while idx + col_count <= len(lines):
                group = lines[idx:idx + col_count]
                if any("|" in g or _head_role(g) for g in group):
                    break
                score = parse_score(group[score_pos]) if score_pos < len(group) else None
                if score is None:
                    break
                factor = group[factor_pos] if factor_pos is not None else ""
                criteria = group[criteria_pos] if criteria_pos is not None else ""
                item = re.sub(r"[（(]\s*\d+(?:\.\d+)?\s*分\s*[）)]", "", factor).strip(" ，,；;。")
                if not item and criteria:
                    item = re.split(r"[，,。；;]", criteria)[0].strip()[:30]
                if len(item) < 2:
                    break
                line_row = annotate_scoring_row(ScoringRow(
                    item=item[:60], score=score, criteria=criteria[:400], category="",
                    page=page_no, quote="\n".join(group)[:400], source="table",
                    physical_row={"page": page_no, "line": indexed_lines[idx][0], "cell": 0, "layout": "flat"},
                ))
                if line_row.volume in {"business", "price"}:
                    audit["non_technical_rows"] += 1
                found.append(line_row)
                idx += col_count
            # 无论是否抽到行，指针都继续前进
    return found


_NON_COMPREHENSIVE_METHOD = re.compile(r"(?:单一来源|最低价评[标审]法|最低价评分法|最低评标价法)\s*[（(]?\s*[√●☑✓]|（√）\s*(?:单一来源|最低价)")
_PERCENT_SUMMARY = re.compile(r"(?:价格|报价|技术|服务|商务)[^\n]{0,12}\d+(?:\.\d+)?\s*%")


def non_detailed_scoring_method(pages: list[str]) -> bool:
    """非综合评分/无逐项细则文件：明确单一来源或最低价，或只有须知百分比摘要。"""
    corpus = "\n".join(str(page or "") for page in pages)
    if _NON_COMPREHENSIVE_METHOD.search(corpus):
        return True
    percent_hits = len(_PERCENT_SUMMARY.findall(corpus))
    detailed_forms = len(re.findall(r"[（(]\s*\d+(?:\.\d+)?\s*分\s*[）)]", corpus))
    return percent_hits >= 2 and detailed_forms == 0


def scoring_signal(pages: list[str]) -> dict:
    """评分章节信号：页内命中评标/评分章节词，且（含分值形态或表头含分值列）。
    不再要求 SCORE_VALUE 字面形态——裸数字分值列的表同样算有信号。"""
    from icg.domain.technical_clause_extract import SCORE_VALUE, _non_scoring_area_heading

    signal_pages: list[int] = []
    has_table_header = False
    has_score_forms = False
    non_detailed = non_detailed_scoring_method(pages)
    for page_no, raw_page in enumerate(pages, start=1):
        text = str(raw_page or "")
        heading_proved = any(is_scoring_block_heading(raw) for raw in text.splitlines())
        if not SCORING_SECTION_HINT.search(text) and not heading_proved:
            continue
        score_form = bool(SCORE_VALUE.search(text))
        if heading_proved and not score_form:
            # Headerless explicit point cells are a signal only within
            # the positively recognized scoring block, not a later checklist.
            in_block = False
            for raw in text.splitlines():
                line = raw.strip()
                if _non_scoring_area_heading(line):
                    in_block = False
                elif is_scoring_block_heading(line):
                    in_block = True
                elif _STRUCTURAL_HEAD.match(line) and not re.search(r"\d+(?:\.\d+)?\s*分(?!钟|贝|米)", line):
                    in_block = False
                elif in_block and (cells := _cells(line)) is not None and len(cells) == 4:
                    if re.fullmatch(r"\d+", cells[0].strip()) and all(
                        re.fullmatch(r"\d+(?:\.\d+)?\s*分", cell.strip()) for cell in cells[2:]
                    ):
                        score_form = True
                        break
        header_form = False
        for raw in text.splitlines():
            cells = _cells(raw.strip())
            if cells and detect_header(cells) and "score" in detect_header(cells):
                header_form = True
                break
        if non_detailed and not header_form:
            continue
        if score_form or header_form:
            signal_pages.append(page_no)
            has_table_header = has_table_header or header_form
            has_score_forms = has_score_forms or score_form
    return {"pages": signal_pages, "has_table_header": has_table_header, "has_score_forms": has_score_forms, "non_detailed": non_detailed}


SCORING_FALLBACK_SYSTEM = (
    "你在读一份招标文件的评标办法/评分标准章节原文（块内带 [第 P 页] 页锚，表格用 Markdown 表呈现）。"
    "只输出 JSON：{\"scoring\": [{\"item\": \"评分项名称\", \"score\": 分值数字或null, "
    "\"criteria\": \"评分标准原文\", \"quote\": \"原文逐字短句\", \"page\": 页码整数}]}。"
    "只收技术评分（技术方案、服务方案等主观分），不收报价、资质、业绩分。"
    "quote 必须是原文逐字片段，严禁复制整段 criteria；禁止编造本块没有的评分项、分值和标准；合同或通用条款块无真实分值/评分标准时必须输出空数组。"
)


def verify_llm_scoring_items(items: list[dict], pages: list[str]) -> tuple[list[ScoringRow], list[dict]]:
    """逐条以完整 quote 回原文定位，并核验评分项、细则与分值边界。

    只接受能在原文具体行/段落中同时印证的模型结果；分值使用独立数字边界，
    防止模型用 `2` 蹭原文编号 `20`。无法核验的项目进入 rejected 审计。
    """
    from difflib import SequenceMatcher
    from icg.domain.technical_clause_extract import SCORE_CONNECT, project_total_scores
    from icg.domain.technical_model_extract import _compact

    def loose(text: str) -> str:
        return re.sub(r"[\s\W_]+", "", str(text or "")).lower()

    def longest_common(left: str, right: str) -> int:
        if not left or not right:
            return 0
        return SequenceMatcher(None, left, right).find_longest_match(0, len(left), 0, len(right)).size

    def decimal_token(value: object):
        from decimal import Decimal, InvalidOperation
        try:
            return Decimal(str(value).strip().rstrip("分"))
        except (InvalidOperation, AttributeError):
            return None

    def explicit_line_scores(line: str) -> list[object]:
        """行内明示分值（括号分、区间分、得分、满分/最高分、名称N分、分值单元格、整行N分）；序号不作为分值。
        逐物理行解析，多行窗口绝不合并成一行导致分值互相挤占。"""
        labelled_pattern = re.compile(
            r"(?:分值\s*[：:]?\s*(\d+(?:\.\d+)?)\s*分?"
            r"|" + SCORE_CONNECT.pattern + r")"
        )
        found: list[object] = []
        for piece in str(line or "").splitlines():
            whole = re.fullmatch(r"\s*(?:满分?\s*)?(\d+(?:\.\d+)?)\s*分\s*", piece.strip())
            if whole:
                token = decimal_token(whole.group(1))
                if token is not None:
                    found.append(token)
            # 「异地恢复演练 3分」：短名称后紧跟行尾 N分 是可归属的明示分值；
            # 给分条件句（符合要求/动作短语/得扣结构）与含“满”的写法绝不算数。
            inline_named = re.fullmatch(r"\s*([^，。；;：:|\s\d]{2,20}?)\s*(\d+(?:\.\d+)?)\s*分\s*", piece)
            if (inline_named and "满" not in inline_named.group(1)
                    and not scoring_condition_name(inline_named.group(1), piece)):
                token = decimal_token(inline_named.group(2))
                if token is not None:
                    found.append(token)
            for labelled in labelled_pattern.finditer(piece):
                token = decimal_token(next(group for group in labelled.groups() if group is not None))
                if token is not None:
                    found.append(token)
            cells = _cells(piece) or []
            numeric_positions: list[tuple[int, object]] = []
            for position, cell in enumerate(cells):
                compact = str(cell or "").strip()
                if re.fullmatch(r"满分?\s*\d+(?:\.\d+)?\s*分?", compact):
                    value = parse_score(compact)
                    token = decimal_token(value) if value is not None else None
                    if token is not None:
                        found.append(token)
                elif _SCORE_PLAIN.match(compact):
                    value = parse_score(compact)
                    token = decimal_token(value) if value is not None else None
                    if token is not None:
                        numeric_positions.append((position, token))
            if numeric_positions:
                # 表格首列常常是序号。只有纯数字序号（如 `1`）才不能单独充当分值证据；
                # 带明确单位的 `5分` 即使在首列也仍是分值。多个裸数字时以最后一个作分值候选。
                first_position, _first_token = numeric_positions[0]
                first_is_plain_sequence = False
                if cells and first_position < len(cells):
                    first_is_plain_sequence = bool(re.fullmatch(r"\d+", str(cells[first_position] or "").strip()))
                if len(numeric_positions) > 1 or first_position != 0 or not first_is_plain_sequence:
                    found.append(numeric_positions[-1][1])
        # 括号/满分/得分等模式在完整窗口文本上匹配：\s 天然跨物理行，
        # PDF 抽取断行的「（\n3分）」仍可归属，又不跨表格列位置拼分。
        for pattern in (_SCORE_PAREN, _SCORE_GAIN, _SCORE_FULL, _SCORE_MAX_STRICT):
            for match in pattern.finditer(line):
                value = decimal_token(match.group(1))
                if value is not None:
                    found.append(value)
        for match in _SCORE_RANGE.finditer(line):
            value = decimal_token(match.group(2))
            if value is not None:
                found.append(value)
        return found

    def starts_new_scoring_item(line: str, next_line: str | None = None) -> bool:
        """续行边界：出现新序号，或“名称：…分/满分…”这类独立评分条目时，绝不视为上一项续行。"""
        text = str(line or "").strip().strip("|").strip()
        if not text:
            return False
        raw = str(line or "").strip()
        if raw.startswith("|"):
            cells = _cells(raw) or []
            # Markdown 表格中第一列非空通常是新评分项行；合并单元格续行第一列通常为空。
            # 序号是否有分值语义不影响“换行”这个事实，不能跨行拼凑两个表格评分项。
            if cells and str(cells[0] or "").strip():
                return True
        # 独立分值行与通用评分字段行是上一评分项续行，绝不是新评分项起点。
        if re.fullmatch(r"(?:满分?\s*)?\d+(?:\.\d+)?\s*分?", text):
            return False
        if re.match(r"^(?:评分标准|评审标准|评分细则|评审细则|分值)\s*[：:]", text):
            return False
        if re.match(r"^(?:\d+(?:\.\d+)*|[一二三四五六七八九十]+)[、.．)）](?!\d)\s*\S+", text):
            return True
        next_text = str(next_line or "").strip().strip("|").strip()
        if (next_text and re.match(r"^(?:评分标准|评审标准|评分细则|评审细则|分值)\s*[：:]", next_text)
                and re.fullmatch(r"[^：:，。；;|\s]{2,30}", text)):
            # 「数据库恢复方案」这种短独立标题本身没有编号和冒号；只有它紧接着
            # 「评分标准：…」时才构成新评分项边界，避免普通续行被误切。
            return True
        label = re.match(r"^([^：:，。；;|]{2,30})[：:]", text)
        if label and (explicit_line_scores(text) or re.search(r"方案|计划|措施|保障|服务|配置|团队", label.group(1))):
            return True
        if named_score_title(text):
            return True
        return False

    def named_score_title(text: str) -> bool:
        """「容灾演练 满分3分」「容灾方案（3分）」这类无编号、无冒号但自带名称与分值的独立标题。"""
        titled = re.fullmatch(
            r"([^，。；;：:|\s]{2,20}?)\s*(?:满分\s*\d+(?:\.\d+)?\s*分?|最高\s*\d+(?:\.\d+)?\s*分|[（(]\s*\d+(?:\.\d+)?\s*分\s*[）)])",
            text,
        )
        if titled:
            name = titled.group(1)
            return not scoring_condition_name(name, text)
        inline = re.fullmatch(r"([^，。；;：:|\s\d]{2,20}?)\s*(\d+(?:\.\d+)?)\s*分", text)
        return bool(inline and "满" not in inline.group(1)
                    and not scoring_condition_name(inline.group(1), text))

    def scoring_condition_name(name: str, full_text: str = "") -> bool:
        """名称实为给分条件句：「满足上述要求」「响应时间符合要求」「提供有效演练记录…未提供不得分」。
        条件动词在句首作谓语、回指词、主语后的「符合要求/达到标准」谓语、动作动词开头的
        动作短语、或后文带得扣分结构——均是细则延续而非新条目名称；
        「需求符合度（3分）」这类含条件词素的名词仍是合法名称。"""
        if re.search(r"[得扣加减计]$|每", name):
            return True
        if re.search(r"^(?:满足|符合|达到|全部响应|完全响应)|上述|前述|以上要求|以上条款", name):
            return True
        if re.search(r"(?:满足|符合|达到)(?:要求|标准)", name):
            return True
        # 简写评分档次（内容详实5分/内容基本完整3分/其余情况0分）是上一评分项的细则，
        # 不是新的评分项名称；这些短语描述质量档次而非独立对象。
        # 只识别完整的档次表达；名词性评分维度（数据完整性、其他情况说明）必须保留为标题。
        if re.search(r"详实|基本完整|内容完整|优秀|良好|较好|不足|其余情况$|其他情况$|达到要求", name):
            return True
        if re.search(r"(?:完整性|合理性)(?:高|强|好|不足)$", name):
            return True
        if re.match(r"^(?:提供|提交|具备|覆盖|建立|配备|安排|完成|实现|编制|制定|组织)", name):
            return True
        if full_text and re.search(r"不得分|未提供|扣\s*\d|倒扣", full_text):
            return True
        return False

    def repeated_part_empty_factor_continuation(line: str, previous_line: str) -> bool:
        """无表头表格里，首列重复同一分区且评分因素列为空的行是当前条目续行。"""
        current_cells = _cells(str(line or "").strip()) or []
        previous_cells = _cells(str(previous_line or "").strip()) or []
        if len(current_cells) < 3 or len(previous_cells) < 2:
            return False
        current_part = re.sub(r"[\s|]+", "", str(current_cells[0] or ""))
        previous_part = re.sub(r"[\s|]+", "", str(previous_cells[0] or ""))
        if not (current_part == previous_part
                and current_part in ("技术部分", "商务部分", "价格部分")
                and not str(current_cells[1] or "").strip()):
            return False
        # 无表头时列序未知：上一行第二列是纯分值，说明该列是分值列而非评分因素列。
        # 四列及以上（分区、分值、评分因素、细则）时，评分因素列填入内容即为新条目，
        # 不因该行没重复写分值而并入上一项；三列（名称与细则合用一列）时，
        # 空分值的短行无法区分新名称与细则续写，保留续行例外。
        if re.fullmatch(r"(?:满分?\s*)?\d+(?:\.\d+)?\s*分?", str(previous_cells[1] or "").strip()):
            if len(current_cells) >= 4 and str(current_cells[2] or "").strip():
                return False
        # 续行例外只适用于真正承接上文细则的行。若后续单元格已经写出
        # 另一个“评分项名称+分值”（无论合写还是分列），它就是新条目边界。
        remainder = [str(cell or "").strip() for cell in current_cells[1:] if str(cell or "").strip()]
        def named_score_cell(cell: str) -> bool:
            without_score = _SCORE_PAREN.sub("", cell)
            if _SCORE_PAREN.search(cell) and re.search(r"[一-鿿A-Za-z]", without_score):
                return True
            inline = re.fullmatch(r"([^，。；;：:|\s]{2,30}?)\s*\d+(?:\.\d+)?\s*分", str(cell or "").strip())
            if inline and re.search(r"方案|计划|措施|保障|服务|配置|团队", inline.group(1)):
                return True
            # 三列表把名称、满分与细则合写一列：「异地恢复演练 满分3分；提交数据库切换记录」，
            # 列首的名称+明示分值组合即为新评分项，与后续细则正文无关。
            prefixed = re.match(
                r"^([^，。；;：:|\s]{2,20}?)\s*(?:满分\s*\d+(?:\.\d+)?\s*分?|最高\s*\d+(?:\.\d+)?\s*分|[（(]\s*\d+(?:\.\d+)?\s*分\s*[）)])",
                cell,
            )
            if prefixed:
                if not scoring_condition_name(prefixed.group(1), cell):
                    return True
            return False
        if any(named_score_cell(cell) for cell in remainder):
            return False
        itemish = any(re.fullmatch(r"[^，。；;：:|\s]{2,30}", cell) and re.search(r"方案|计划|措施|保障|服务|配置|团队", cell) for cell in remainder)
        explicit_score = any(parse_score(cell) is not None or _SCORE_FULL.search(cell) or _SCORE_GAIN.search(cell) for cell in remainder)
        return not (itemish and explicit_score)

    def hard_section_boundary(line: str) -> bool:
        """独立分区标签或章节结构标题：任何方向的补齐都绝不跨越。"""
        text = str(line or "").strip()
        if not text:
            return False
        cells = _cells(text)
        if cells is not None and len(cells) >= 2:
            # 多列表格行靠列位置表达语义；去掉竖线后的拼接文本绝不参与分区总分判定，
            # 避免「技术部分｜空｜空｜5」这类分值续行被误认成分区总分硬边界。
            # 但逐格写出分区及总分的单元格（如「商务部分（20分）」）无论位于哪一列，
            # 都是真实的分区切换边界，技术评分项绝不可借用其分值或后续细则。
            for cell in cells:
                compact_cell = re.sub(r"[\s|]+", "", str(cell or ""))
                if _PART_TOTAL.fullmatch(compact_cell):
                    return True
                # 带标题附注的分区总分（「商务部分（20分，分项见下）」）同样是硬边界；
                # 必须紧跟带“分”单位的分值，「见招标文件技术部分2.1节」这类引用绝不匹配。
                partition_prefix = re.match(
                    r"^[\d.\s、．()（）]*(?:技术部分|商务部分|价格部分)[（(]?\s*\d+(?:\.\d+)?\s*分",
                    compact_cell,
                )
                if partition_prefix:
                    suffix = compact_cell[partition_prefix.end():]
                    # 「分（含20分）以上」仍是细则比较条件，不是独立分区标题；
                    # 注释收尾（分项见下）和句末标点才构成分区边界。
                    valid_annotation = bool(re.match(r"[（）(),，,；;：:]", suffix))
                    comparison_condition = bool(re.match(
                        r"(?:（含|\(含|以上|以下|方可|才可|方能|才能)", suffix
                    ))
                    if not suffix or (valid_annotation and not comparison_condition):
                        return True
            return bool(_STRUCTURAL_HEAD.match(text))
        compact = re.sub(r"[\s|]+", "", text)
        return bool(_STRUCTURAL_HEAD.match(text) or _PART_TOTAL.match(compact)
                    or compact in ("技术部分", "商务部分", "价格部分"))

    def upward_item_start(lines: list[str], quote_line_index: int) -> int | None:
        """quote 只摘细则行时，向上找同一条目的名称/分值起始行；不越过分区或结构标题。"""
        for index in range(quote_line_index - 1, max(-1, quote_line_index - 4), -1):
            line = lines[index]
            compact = re.sub(r"[\s|]+", "", line)
            if _STRUCTURAL_HEAD.match(line) or _PART_TOTAL.match(compact) or compact in ("技术部分", "商务部分", "价格部分"):
                return None
            following = lines[index + 1] if index + 1 < len(lines) else None
            if (starts_new_scoring_item(line, following)
                    and not (index > 0 and repeated_part_empty_factor_continuation(line, lines[index - 1]))):
                return index
        return None

    def quote_line_hits(lines: list[str], needle: str) -> list[tuple[int, int]]:
        """完整规范化 quote 在连续原文行中的命中起止行。单行是 quote 子串不等于 quote 命中。"""
        compact_lines = [_compact(line) for line in lines]
        joined = "".join(compact_lines)
        ends: list[int] = []
        cursor = 0
        for compact in compact_lines:
            cursor += len(compact)
            ends.append(cursor)
        hits: list[tuple[int, int]] = []
        search_at = 0
        while needle:
            match_at = joined.find(needle, search_at)
            if match_at < 0:
                break
            match_end = match_at + len(needle) - 1
            start_line = next((index for index, end in enumerate(ends) if end > match_at), None)
            end_line = next((index for index, end in enumerate(ends) if end > match_end), None)
            if start_line is not None and end_line is not None:
                hits.append((start_line, end_line))
            search_at = match_at + 1
        return hits

    def fuzzy_quote_line_hit(lines: list[str], needle: str) -> tuple[int, int] | None:
        """OCR 跨列插入/格内断字时的有序近似定位。

        精确子串仍是首选；这里只作为兜底。SequenceMatcher 的匹配块必须在原文中保持
        与 quote 相同的先后顺序，因此不是松散关键词集合；再用高覆盖率与最小锚长防止
        通用样板话冒充定位。覆盖不足或只剩零散短锚时仍判 quote_not_found。
        """
        if len(needle) < 12:
            return None
        compact_lines = [_compact(line) for line in lines]
        joined = "".join(compact_lines)
        if not joined:
            return None
        matcher = SequenceMatcher(None, needle, joined, autojunk=False)
        blocks = [block for block in matcher.get_matching_blocks() if block.size]
        significant = [block for block in blocks if block.size >= 4]
        if not significant:
            return None
        coverage = sum(block.size for block in significant) / len(needle)
        longest = max(block.size for block in significant)
        if coverage < 0.8 or longest < 8:
            return None
        first = significant[0]
        last = significant[-1]
        start_pos = first.b
        end_pos = last.b + last.size - 1
        ends: list[int] = []
        cursor = 0
        for compact in compact_lines:
            cursor += len(compact)
            ends.append(cursor)
        start_line = next((index for index, end in enumerate(ends) if end > start_pos), None)
        end_line = next((index for index, end in enumerate(ends) if end > end_pos), None)
        if start_line is None or end_line is None:
            return None
        return start_line, end_line

    def score_has_boundary(score: float, context: str) -> bool:
        # 先抽取完整数字 token 再按数值比较：2.50 与 2.5 等价，
        # 但 20 永远不等于 2，不能靠字符串边界形式凑配。
        from decimal import Decimal, InvalidOperation
        try:
            wanted = Decimal(str(score).strip().rstrip("分"))
        except (InvalidOperation, AttributeError):
            return False
        for token in re.findall(r"(?<!\d)(\d+(?:\.\d+)?)(?!\d)", str(context or "")):
            try:
                if Decimal(token) == wanted:
                    return True
            except InvalidOperation:
                continue
        return False

    def text_evidence(value: str, context: str, *, min_len: int) -> bool:
        needle = loose(value)
        hay = loose(context)
        if not needle:
            return True
        if needle in hay:
            return True
        common = longest_common(needle, hay)
        threshold = min(len(needle), min_len)
        return common >= threshold or SequenceMatcher(None, needle, hay).ratio() >= 0.62

    accepted: list[ScoringRow] = []
    rejected: list[dict] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        quote = str(item.get("quote") or "").strip()
        name = str(item.get("item") or "").strip()
        criteria = str(item.get("criteria") or "").strip()
        reason = ""
        needle = _compact(quote)
        hit_page = 0
        context = ""
        candidates: list[tuple[int, str, str]] = []
        seen_candidates: set[tuple[int, str]] = set()

        def add_candidate(page_index: int, first_line: str, candidate: str, self_scored: bool = False) -> None:
            key = (page_index, candidate)
            if key not in seen_candidates:
                seen_candidates.add(key)
                candidates.append((page_index, first_line, candidate, self_scored))

        if len(needle) >= 3:
            for idx, page in enumerate(pages, start=1):
                page_lines = [line.strip() for line in str(page or "").splitlines() if line.strip()]
                # 先要求完整规范化 quote 在原文中连续命中；跨列 OCR 失败时再用有序高覆盖
                # 近似定位。只有定位真实起止行后，才允许从起始行向上补齐同一评分项名称/分值。
                line_hits = quote_line_hits(page_lines, needle)
                if not line_hits:
                    fuzzy_hit = fuzzy_quote_line_hit(page_lines, needle)
                    line_hits = [fuzzy_hit] if fuzzy_hit is not None else []
                for quote_start, quote_end in line_hits:
                    following = page_lines[quote_start + 1] if quote_start + 1 < len(page_lines) else None
                    first_is_item_boundary = (starts_new_scoring_item(page_lines[quote_start], following)
                        and not (quote_start > 0 and repeated_part_empty_factor_continuation(page_lines[quote_start], page_lines[quote_start - 1])))
                    start_index = quote_start
                    if not first_is_item_boundary:
                        item_start = upward_item_start(page_lines, quote_start)
                        if item_start is not None and item_start < quote_start:
                            start_index = item_start
                    # quote 自身也不得跨进下一评分项；连续命中只是定位前提，条目边界仍然优先。
                    crosses_item_boundary = False
                    for line_index in range(start_index + 1, quote_end + 1):
                        following = page_lines[line_index + 1] if line_index + 1 < len(page_lines) else None
                        if hard_section_boundary(page_lines[line_index]) or (
                                starts_new_scoring_item(page_lines[line_index], following)
                                and not repeated_part_empty_factor_continuation(page_lines[line_index], page_lines[line_index - 1])):
                            crosses_item_boundary = True
                            break
                    if crosses_item_boundary:
                        continue
                    # 向下补齐细则使用以引文结束行为起点的独立预算，不被向上补齐的标题行挤占。
                    following_parts: list[str] = []
                    for end in range(quote_end + 1, min(len(page_lines), quote_end + 1 + _LLM_DOWNWARD_LINES)):
                        following = page_lines[end + 1] if end + 1 < len(page_lines) else None
                        if hard_section_boundary(page_lines[end]) or (
                                starts_new_scoring_item(page_lines[end], following)
                                and not repeated_part_empty_factor_continuation(page_lines[end], page_lines[end - 1])):
                            break
                        following_parts.append(page_lines[end])
                    add_candidate(idx, page_lines[start_index],
                                  "\n".join(page_lines[start_index:quote_end + 1] + following_parts))
                    if start_index != quote_start:
                        # 向上补齐只是补证据；引文自身包含独立评分项的可归属明示分值时，
                        # 以引文起始行的候选必须保留，避免上一项标题的分值否决本可独立核实的评分项。
                        # 纯细则引文不带可归属分值，仍受同一评分项标题的分值冲突约束，
                        # 防止「2小时」这类时限数字冒充分值。
                        quote_window = "\n".join(page_lines[quote_start:quote_end + 1] + following_parts)
                        if explicit_line_scores(quote_window):
                            add_candidate(idx, page_lines[quote_start], quote_window, self_scored=True)
        if not candidates:
            reason = "quote_not_found"
        score = item.get("score")
        score_value: float | None = None
        if score not in (None, ""):
            try:
                score_value = float(str(score).strip().rstrip("分"))
            except (TypeError, ValueError):
                score_value = None
                if not reason:
                    reason = "invalid_score"

        def validate_context(candidate: str) -> str:
            if len(name) < 2:
                return "empty_item"
            if score_value is not None:
                wanted_score = decimal_token(score_value)
                explicit_scores = explicit_line_scores(candidate)
                first_piece = str(candidate or "").splitlines()[0] if str(candidate or "").splitlines() else ""
                total_scores = [decimal_token(value) for value in project_total_scores(first_piece)]
                total_scores = [value for value in total_scores if value is not None]
                compact_first_piece = re.sub(r"\s+", "", first_piece)
                partition_scores = [
                    decimal_token(match.group(2))
                    for match in re.finditer(r"(技术部分|商务部分|价格部分)[（(]?(\d+(?:\.\d+)?)分", compact_first_piece)
                ]
                partition_scores = [value for value in partition_scores if value is not None]
                # 分区总分不能借给具体评分项；但跨列 OCR 常把分区总分与首个评分项挤进
                # 同一物理行，不能反过来吞掉行内真实条目分值。评分项自身的标题括号分值
                # （服务质量保证措施（7分））仍是可归属总分，不按分区总分剔除。
                if partition_scores:
                    item_total_scores = [value for value in total_scores if value not in partition_scores]
                    attributable_scores = item_total_scores or [value for value in explicit_scores if value not in partition_scores]
                else:
                    attributable_scores = total_scores or explicit_scores
                if wanted_score is None or wanted_score not in attributable_scores:
                    return "score_not_in_source"
            if not text_evidence(name, candidate, min_len=4):
                return "item_not_in_source"
            if criteria and len(loose(criteria)) >= 4 and not text_evidence(criteria, candidate, min_len=6):
                return "criteria_not_in_source"
            return ""

        if not reason and candidates:
            # 命中 quote 的局部窗先逐项校验；只有能同时印证名称、细则和
            # 独立分值边界的窗口才可接收，再从合格窗口中选最短。若某个候选窗起始行（例如分区总分）
            # 与模型分值冲突，只跳过这个错误候选，不让它否决能够核实该项的准确候选；
            # 若 quote 真正所在行自身冲突，则所有准确候选都会冲突并拒收。
            wanted = decimal_token(score_value) if score_value is not None else None
            ordered = sorted(candidates, key=lambda pair: len(pair[2]))
            failure = ""
            for idx, first_line, candidate, self_scored in ordered:
                explicit = explicit_line_scores(first_line)
                if explicit and wanted is not None and wanted not in explicit:
                    failure = "score_conflicts_source"
                    continue
                if self_scored and wanted is not None:
                    # 不含标题的候选必须带有与模型分值相等的可归属明示分值；
                    # 仅凭窗口里存在另一处分值不能放宽校验，防止「2小时」冒充分值。
                    window_scores = explicit_line_scores(candidate)
                    if wanted not in window_scores:
                        failure = "score_conflicts_source"
                        continue
                failure = validate_context(candidate)
                if not failure:
                    hit_page = idx
                    context = candidate
                    break
            if not context:
                reason = failure or "item_not_in_source"
        if reason:
            rejected.append({"item": name[:60], "quote": quote[:120], "reason": reason})
            continue
        explicit_mode = str(item.get("response_mode") or "")
        row = annotate_scoring_row(ScoringRow(
            item=name[:60], score=score_value,
            criteria=criteria[:400],
            category=str(item.get("category") or "")[:120], page=hit_page or int(item.get("page") or 1),
            quote=quote[:400], source="llm",
            volume=str(item.get("volume") or "technical"),
            response_mode=explicit_mode,
        ))
        if explicit_mode in {"narrative", "evidentiary", "hybrid"}:
            row.response_mode = explicit_mode
        accepted.append(row)
    return accepted, rejected


def extract_scoring_with_model(pages: list[str], signal_pages: list[int], model: Any, *, all_volumes: bool = False) -> dict:
    """零命中兜底：对信号页 ±1 页窗口做定向 LLM 评分表抽取。无本地模型显式记录，不吞错。"""
    from icg.domain.technical_model_extract import usable_local_model

    if not usable_local_model(model):
        return {"attempted": False, "items": [], "rejected": [], "error": "no local model"}
    from icg.infra.openai_model import EXTRACT_CALL, call_with_profile

    total = len(pages)
    wanted: set[int] = set()
    for page in signal_pages:
        for candidate in (page - 1, page, page + 1):
            if 1 <= candidate <= total:
                wanted.add(candidate)
    from icg.domain.technical_model_extract import _parse_payload_with_meta

    system = SCORING_FALLBACK_SYSTEM
    windows: list[tuple[int, str]] = []
    if all_volumes:
        system = system.replace("只收技术评分（技术方案、服务方案等主观分），不收报价、资质、业绩分。",
                                "逐项收录技术、商务、价格评分（含客观分），保留真实物理行；分区小计和满分说明不是评分项。")
        # No first-N-page blind spot: partition all signal-neighbour pages into
        # bounded overlapping windows, preserving page anchors. Very long OCR
        # lines can exceed a window, so use overlap instead of dropping tail.
        for page in sorted(wanted):
            body = str(pages[page - 1] or "")
            for offset in range(0, max(1, len(body)), 6500):
                start = max(0, offset - 1000)
                end = min(len(body), offset + 7500)
                windows.append((page, f"[第 {page} 页]\n{body[start:end]}"))
    else:
        blob_parts = []
        for page in sorted(wanted):
            blob_parts.extend([f"[第 {page} 页]", str(pages[page - 1] or "")[:6000]])
        windows.append((min(wanted) if wanted else 1, "\n".join(blob_parts)[:16000]))
    items = []
    errors = []
    raw_chars = 0
    finish_reasons = []
    completion_tokens = []
    truncated = False
    for page_no, blob in windows:
        try:
            raw = call_with_profile(model.suggest, system, f"起始页码 {page_no}：\n{blob}", profile=EXTRACT_CALL)
        except Exception as exc:
            errors.append(f"{type(exc).__name__}: {str(exc).strip()[:160]}")
            continue
        raw_chars += len(str(raw or ""))
        finish_reasons.append(str(getattr(model, "last_finish_reason", "") or ""))
        tokens = getattr(model, "last_completion_tokens", None)
        if isinstance(tokens, int):
            completion_tokens.append(tokens)
        payload, parse_meta = _parse_payload_with_meta(str(raw or ""))
        part_items = payload.get("scoring") if isinstance(payload, dict) else None
        if isinstance(part_items, list):
            items.extend(part_items)
        if not str(raw or "").strip():
            errors.append("empty_model_output")
        elif not payload:
            errors.append(str(parse_meta.get("parse_error") or "json_parse_failed"))
        if parse_meta.get("truncated") or finish_reasons[-1] == "length":
            errors.append("json_truncated_recovered")
            truncated = True
    if not windows:
        errors.append("empty_source_window")
    prefiltered: list[dict] = []
    price_rejected: list[dict] = []
    for raw_item in items:
        if not isinstance(raw_item, dict):
            continue
        volume = scoring_volume(
            str(raw_item.get("item") or ""), str(raw_item.get("criteria") or ""),
            str(raw_item.get("category") or ""), str(raw_item.get("quote") or ""),
        )
        if volume == "price" and not all_volumes:
            price_rejected.append({"item": str(raw_item.get("item") or "")[:60], "quote": str(raw_item.get("quote") or "")[:120],
                                   "reason": "objective_or_price_item", "volume": "price",
                                   "response_mode": "evidentiary"})
            continue
        raw_item = dict(raw_item)
        raw_item["volume"] = volume
        raw_item["response_mode"] = infer_response_mode(str(raw_item.get("item") or ""), str(raw_item.get("criteria") or ""), volume)
        prefiltered.append(raw_item)
    accepted, rejected = verify_llm_scoring_items(prefiltered, pages)
    rejected.extend(price_rejected)
    # Independent windows may emit the same quoted row. Preserve source
    # distinctions through page/quote, never name-only dedup.
    unique = {}
    for row in accepted:
        key = (row.volume, row.page, row.item, row.score, re.sub(r"\s+", "", row.quote))
        unique.setdefault(key, row)
    accepted = list(unique.values())
    return {
        "attempted": True,
        "items": [
            {"item": row.item, "score": row.score, "criteria": row.criteria, "quote": row.quote, "page": row.page,
             "volume": row.volume, "response_mode": row.response_mode}
            for row in accepted
        ],
        "rejected": rejected,
        "error": "; ".join(dict.fromkeys(errors))[:200],
        "finish_reason": "length" if "length" in finish_reasons else (finish_reasons[-1] if finish_reasons else ""),
        "completion_tokens": sum(completion_tokens) if completion_tokens else None,
        "raw_chars": raw_chars,
        "truncated": truncated,
        "windows_attempted": len(windows),
    }
