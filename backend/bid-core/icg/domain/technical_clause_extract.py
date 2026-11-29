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
    if _noise(text) or DROP.search(text) or SKIP_TITLE.search(text):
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
            for point in points:
                found.append(TechnicalClause(text=point, page=page, quote=line, kind="scoring"))
            continue
        if _kept(line) and len(line) <= 80:
            found.append(TechnicalClause(text=_service_title(line), page=page, quote=line, kind="scoring"))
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
        hit = next((row for matter, row in index.items() if _same(str(matter), key)), None)
        if hit is not None:
            sources = hit.setdefault("sources", [])
            if source not in sources:
                sources.append(source)
            if clause.kind == "scoring" and hit.get("section_kind") != "scoring":
                hit["text"] = clause.text
                hit["section_kind"] = "scoring"
            _remember_extract(hit, clause)
            _remember_scoring(hit, clause)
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
        workflow["requirements"][row["id"]] = row
        index[key] = row
        new_ids.add(row["id"])
    return {"technical": True, "structured": True, "sections": 0, "extracted": len(clauses),
            "mandatory": 0, "by_section_kind": {}, "skipped_items": {}}
