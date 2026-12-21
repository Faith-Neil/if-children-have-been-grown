# 为什么有这个文件：列感知评分表解析——按表头列同义词映射解析任意形态的评标办法/评分表。
# 它解决什么问题：旧状态机只认「（N分）/N-M分/得N分」分值形态，`| 评审因素 | 评分标准 | 分值 |` 表的
# 裸数字分值列、跨页合并单元格续表、一格一行变体会整体抽成 0 行且信号失真；这里按列语义解析，
# 与具体行业、具体招标样本无关。

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

FACTOR_HEADS = ("评分因素", "评审因素", "评分项目", "评审项目", "评分内容", "评审内容", "评价指标", "考核内容", "评分项", "指标名称", "评分细项")
CRITERIA_HEADS = ("评分标准", "评审标准", "评分细则", "评审细则", "评分办法", "评分说明", "评分依据")
SCORE_HEADS = ("分值", "分数", "满分", "标准分", "权重", "分值范围", "得分范围", "最高得分")
CATEGORY_HEADS = ("评分类别", "评审类别", "类别", "评分模块")
NUMBER_HEADS = ("序号", "条款号", "编号")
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
_LLM_DOWNWARD_LINES = 3
_PAGE_NOISE = re.compile(r"^第\s*\d+\s*页|^\d{1,3}\s*$|^-+\s*\d+\s*-+$")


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


def parse_score(cell: str) -> float | None:
    """解析分值单元格：裸数字、N分、N-M分（取上限）、满分N、最高N分。"""
    text = str(cell or "").strip()
    if not text or len(text) > 40:
        return None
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


def _is_business(category: str, factor: str) -> bool:
    joined = f"{category} {factor}"
    return bool(_BUSINESS_HINT.search(joined)) and not _SUBJECTIVE_HINT.search(joined)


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


def scoring_volume(item: str, criteria: str = "", category: str = "", quote: str = "") -> str:
    """评分行三分流：技术 / 商务 / 价格。缺省按分区上下文与公式语义读时推断。"""
    compact_item = re.sub(r"\s+", "", str(item or ""))
    compact_category = re.sub(r"\s+", "", str(category or ""))
    evidence = " ".join(str(part or "") for part in (item, criteria, category, quote))
    if price_formula_item(item, criteria, quote) or re.search(r"价格部分|报价部分", compact_category):
        return "price"
    if re.search(r"商务部分", compact_category):
        return "business"
    if _is_business(category, item) and not re.search(r"方案|服务|运维|实施|保障|措施|团队|人员配置", compact_item):
        return "business"
    # 纯客观业绩/资质类不属于技术方案写作；人员量化细则若属于技术评分章仍保持 technical。
    if re.fullmatch(r"(?:业绩|类似业绩|项目业绩|企业业绩|投标人业绩|类似项目业绩|合同业绩)", compact_item):
        return "business"
    return "technical"


def infer_response_mode(item: str, criteria: str = "", volume: str = "") -> str:
    """ISSUE-084 前向轻量字段：叙述型 / 举证型 / 混合型，读时按规则推断。"""
    if volume in {"business", "price"}:
        return "evidentiary"
    blob = re.sub(r"\s+", "", str(item or "") + str(criteria or ""))
    narrative = bool(_NARRATIVE_HINT.search(blob))
    evidentiary = bool(_EVIDENCE_HINT.search(blob) or objective_or_price_item(item, criteria))
    if narrative and evidentiary:
        return "hybrid"
    if evidentiary:
        return "evidentiary"
    if narrative:
        return "narrative"
    return "hybrid"


def annotate_scoring_row(row: ScoringRow) -> ScoringRow:
    """补齐 ScoringRow 的三分流与响应模式派生字段（人工显式值优先）。"""
    row.volume = row.volume if row.volume in {"technical", "business", "price"} else scoring_volume(row.item, row.criteria, row.category, row.quote)
    if row.volume == "technical":
        inferred = scoring_volume(row.item, row.criteria, row.category, row.quote)
        row.volume = inferred
    # dataclass 默认 narrative 只是缺省占位，不代表人工显式选择；缺省值仍按语义重推断。
    row.response_mode = infer_response_mode(row.item, row.criteria, row.volume) if row.response_mode in {"", "narrative"} or row.response_mode not in {"narrative", "evidentiary", "hybrid"} else row.response_mode
    return row


def _row_from_cells(
    cells: list[str], col_map: dict[str, int], prev: dict[str, str], page_no: int, line: str,
) -> tuple[ScoringRow | None, dict[str, str]]:
    """按列映射解析数据行。左缺格（合并单元格/rowspan）继承上一行；多出的格并入 criteria。"""
    ncols = max(col_map.values()) + 1
    values: dict[str, str] = dict(prev)
    row_cells = list(cells)
    if len(row_cells) < ncols:
        # 左缺：现存格对齐右侧列，左侧缺失格继承上一行。
        offset = ncols - len(row_cells)
        aligned = [""] * offset + row_cells
    else:
        aligned = row_cells[:ncols]
    extra_cells = row_cells[ncols:] if len(row_cells) > ncols else []
    for role, idx in col_map.items():
        if idx < len(aligned) and aligned[idx]:
            values[role] = aligned[idx]
    number = values.get("number", "")
    factor = values.get("factor", "")
    criteria = values.get("criteria", "")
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


def _scoring_item_key(text: str) -> str:
    return re.sub(r"[\s，,、；;。()（）:：|]+", "", str(text or ""))


def normalize_scoring_rows(rows: list[ScoringRow]) -> list[ScoringRow]:
    """评分项代表行归一：说明行不独立计分；同一评分项同一总分只保留一条。"""
    normalized: list[ScoringRow] = []
    seen: set[tuple[str, float | None]] = set()
    for row in rows:
        annotate_scoring_row(row)
        item = re.sub(r"\s+", "", str(row.item or ""))
        if _SCORING_INSTRUCTION_ITEM.search(item) or objective_or_price_item(row.item, row.criteria):
            continue
        key = (_scoring_item_key(row.item), row.score)
        if key in seen:
            continue
        seen.add(key)
        normalized.append(row)
    return normalized


def parse_scoring_tables(pages: list[str]) -> tuple[list[ScoringRow], dict]:
    """列感知评分表解析主入口。跨页续表：活动表头在换页后同列数时保持；
    遇连续 ≥2 行长度 >30 的非表格正文、新表头或结构标题结束。返回 (rows, audit)。"""
    rows: list[ScoringRow] = []
    audit: dict[str, Any] = {"skipped_business": 0, "skipped_objective": 0, "tables": 0}
    active_map: dict[str, int] | None = None
    prev_values: dict[str, str] = {}
    prose_run = 0
    part_context = ""
    pending_part = ""

    def end_table(clear_pending: bool = False) -> None:
        nonlocal active_map, prev_values, prose_run, part_context, pending_part
        active_map = None
        prev_values = {}
        prose_run = 0
        # 表内继承分区随表结束；跨表头分区状态只在明确离开当前评分片段时清空。
        part_context = ""
        if clear_pending:
            pending_part = ""

    def title_part(text: str) -> str:
        """结构标题声明的默认分区。只有明确指向单一分区时才生效；
        「技术、商务及价格评分」这类综合标题保持中性，交由表内分区列或独立分区标签决定。"""
        value = re.sub(r"[\s|]+", "", str(text or ""))
        # 括号内只是标题修饰语（如「技术人员配置」），不参与分区并列判断；
        # 「技术、商务及价格评分」这类括号外的明确并列仍保持中性。
        structural = re.sub(r"（[^）]*）|\([^)]*\)", "", value)
        broad = [bool(re.search(r"技术", structural)), bool(re.search(r"商务", structural)), bool(re.search(r"价格|报价", structural))]
        if sum(broad) > 1:
            return ""
        parts: list[str] = []
        if re.search(r"技术部分|技术评审|技术评分|技术标", structural):
            parts.append("技术部分")
        if re.search(r"商务部分|商务评审|商务评分|商务标", structural):
            parts.append("商务部分")
        if re.search(r"价格部分|价格评审|价格评分|报价部分", structural):
            parts.append("价格部分")
        return parts[0] if len(parts) == 1 else ""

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
        for raw in str(raw_page or "").splitlines():
            line = raw.strip()
            if not line:
                continue
            if _PAGE_NOISE.match(line) or len(line) <= 2:
                continue  # 页眉页脚短行忽略不计，不中断续表
            cells = _cells(line)
            if cells is None:
                if _STRUCTURAL_HEAD.match(line):
                    end_table(clear_pending=True)
                    # 进入新的结构标题即离开上一独立分区标签；标题自身声明的分区随后重新生效。
                    pending_part = title_part(line)
                    continue
                label_part = standalone_part(line)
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
                if active_map is not None:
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
                prev_values = {}
                prose_run = 0
                if not continued:
                    # pending_part 是当前评分分区的跨表头继承状态，不是一次性标签；
                    # 只有结构标题、表内明确切分区或离开评分区域才改变它。
                    part_context = pending_part
                audit["tables"] += 1
                continue
            if active_map is None:
                continue
            if len(cells) != (max(active_map.values()) + 1) and len(cells) > (max(active_map.values()) + 1):
                pass  # 多格并入 criteria，仍按本表解析
            prose_run = 0
            # 部分上下文：技术部分/商务部分/价格部分切换。逐格识别部分总分格
            # （常与本部分首项同行，如 `2.2.4(2) | 商务部分（20分） | 人员配置（4分） | …`）。
            part_switched = False
            for cell in cells:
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
            row, prev_values = _row_from_cells(cells, active_map, prev_values, page_no, line)
            if row is None:
                continue
            row.category = row.category or part_context
            subjective_row = bool(_SUBJECTIVE_HINT.search(f"{row.item} {row.criteria}"))
            if _is_business(row.category, row.item) or (part_context in ("商务部分", "价格部分") and not subjective_row):
                audit["skipped_business"] += 1
                continue
            rows.append(row)

    # 一格一行形态：≥2 个连续表头词行 → 列数 k，后续按 k 行一组，组内 score 列可解析才接受。
    rows.extend(_parse_line_by_line(pages, audit))
    return normalize_scoring_rows(rows), audit


def _parse_line_by_line(pages: list[str], audit: dict) -> list[ScoringRow]:
    found: list[ScoringRow] = []
    for page_no, raw_page in enumerate(pages, start=1):
        lines = [ln.strip() for ln in str(raw_page or "").splitlines() if ln.strip()]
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
                if _is_business("", item):
                    audit["skipped_business"] += 1
                else:
                    found.append(ScoringRow(
                        item=item[:60], score=score, criteria=criteria[:400], category="",
                        page=page_no, quote="\n".join(group)[:400], source="table",
                    ))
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
    from icg.domain.technical_clause_extract import SCORE_VALUE

    signal_pages: list[int] = []
    has_table_header = False
    has_score_forms = False
    non_detailed = non_detailed_scoring_method(pages)
    for page_no, raw_page in enumerate(pages, start=1):
        text = str(raw_page or "")
        if not SCORING_SECTION_HINT.search(text):
            continue
        score_form = bool(SCORE_VALUE.search(text))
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


def extract_scoring_with_model(pages: list[str], signal_pages: list[int], model: Any) -> dict:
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
    blob_parts: list[str] = []
    for page in sorted(wanted):
        blob_parts.append(f"[第 {page} 页]")
        blob_parts.append(str(pages[page - 1] or "")[:6000])
    blob = "\n".join(blob_parts)[:16000]
    try:
        raw = call_with_profile(model.suggest, SCORING_FALLBACK_SYSTEM, f"起始页码 {min(wanted) if wanted else 1}：\n{blob}", profile=EXTRACT_CALL)
    except Exception as exc:
        return {"attempted": True, "items": [], "rejected": [], "error": f"{type(exc).__name__}: {str(exc).strip()[:160]}"}
    from icg.domain.technical_model_extract import _parse_payload

    from icg.domain.technical_model_extract import _parse_payload_with_meta

    payload, parse_meta = _parse_payload_with_meta(str(raw or ""))
    items = payload.get("scoring") if isinstance(payload, dict) else None
    if not isinstance(items, list):
        items = []
    prefiltered: list[dict] = []
    price_rejected: list[dict] = []
    for raw_item in items:
        if not isinstance(raw_item, dict):
            continue
        volume = scoring_volume(
            str(raw_item.get("item") or ""), str(raw_item.get("criteria") or ""),
            str(raw_item.get("category") or ""), str(raw_item.get("quote") or ""),
        )
        if volume == "price":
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
    error = ""
    if not str(raw or "").strip():
        error = "empty_model_output"
    elif not payload:
        error = str(parse_meta.get("parse_error") or "json_parse_failed")
    elif parse_meta.get("truncated"):
        error = "json_truncated_recovered"
    return {
        "attempted": True,
        "items": [
            {"item": row.item, "score": row.score, "criteria": row.criteria, "quote": row.quote, "page": row.page,
             "volume": row.volume, "response_mode": row.response_mode}
            for row in accepted
        ],
        "rejected": rejected,
        "error": error,
        "finish_reason": str(getattr(model, "last_finish_reason", "") or ""),
        "completion_tokens": getattr(model, "last_completion_tokens", None),
        "raw_chars": len(str(raw or "")),
        "truncated": bool(parse_meta.get("truncated")),
    }
