# 为什么有这个文件：招标形式要求与格式模板语义提取（ISSUE-084 §3.3）。
# 它解决什么问题：格式区样表、签署盖章/份数/电子版指令与评分备注形式约束过去散落在正文噪声里，
# 偏离表靠固定表名硬匹配、承诺函靠运气；这里 100% 依靠结构拓扑特征 + 列角色语义 + 可选 LLM JSON 精修
# （无模型时确定性兜底），跨 IT、医疗、工程、制造、政务全行业通用，0 样本硬编码、0 固定表名匹配。

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

# ---------------------------------------------------------------- 列语义角色分类器
# 角色映射只看列头语义词，绝不按表名/样本名；优先级保证复合词（偏离说明/投标参数/招标条款号）归位正确。
_ROLE_SEQ = re.compile(r"^(序号|编号|项号|no\.?|#)$|^序号")
_ROLE_DEVIATION = re.compile(r"偏离|偏差|响应情况|应答情况|符合性|是否满足|满足情况|响应状态|符合程度")
_ROLE_PAGE_REF = re.compile(r"页码|所在章节|对应章节|索引位置|证明文件位置|所在页|章节索引")
_ROLE_CLAUSE = re.compile(r"条款号|章节号|条号|指标项号|条款编号|条目号")
_ROLE_BID = re.compile(r"投标|应答|响应|实现方式|自报|申报")
_ROLE_TENDER = re.compile(r"招标|采购需求|需求|规格|参数|要求|技术标准|评审内容|功能|服务内容|标准")
_ROLE_REMARK = re.compile(r"备注|说明|佐证")

VALID_ROLES = {"seq", "clause_no", "tender_req", "bid_response", "deviation_status", "section_page_ref", "remark", "custom"}
VALID_GENRES = {"deviation_table", "commitment_letter", "structured_form", "formal_deliverable", "signature_seal", "electronic_file"}
VALID_VOLUMES = {"technical", "business", "both", "packaging"}
VALID_PLACEMENTS = {"inline_section", "standalone_attachment", "business_volume", "packaging_check"}


def classify_column_role(header: str) -> str:
    """单个表头格 → ColumnSemanticRole；复合词按特异性优先裁决。"""
    compact = re.sub(r"\s+", "", str(header or ""))
    if not compact:
        return "custom"
    if _ROLE_SEQ.search(compact):
        return "seq"
    if _ROLE_DEVIATION.search(compact):
        return "deviation_status"
    if _ROLE_PAGE_REF.search(compact):
        return "section_page_ref"
    if _ROLE_CLAUSE.search(compact):
        return "clause_no"
    if _ROLE_BID.search(compact):
        return "bid_response"
    if _ROLE_TENDER.search(compact):
        return "tender_req"
    if _ROLE_REMARK.search(compact):
        return "remark"
    return "custom"


def classify_table_columns(headers: list[str], sample_rows: list[list[str]] | None = None,
                           nearby_notes: str = "") -> list[dict]:
    """任意管道表表头 → 列语义角色映射（ColumnSemanticRole）。

    纯结构语义分类，不看表名：同一张表叫《偏离表》《应答表》《附件五》还是无标题，角色判定一致。
    """
    columns: list[dict] = []
    for header in headers or []:
        text = str(header or "").strip()
        if not text:
            continue
        role = classify_column_role(text)
        columns.append({
            "raw_header": text,
            "semantic_role": role if role in VALID_ROLES else "custom",
            "required": role not in {"remark", "custom"},
        })
    return columns


def table_is_deviation(columns: list[dict], nearby_notes: str = "") -> bool:
    """通用 deviation_table 判定：tender_req（或 clause_no）+ bid_response + deviation_status
    （或表注含正负偏离/逐条响应填写规则）——无论表名叫什么都成立。"""
    roles = {str(column.get("semantic_role") or "") for column in columns or []}
    has_req = "tender_req" in roles or "clause_no" in roles
    has_response = "bid_response" in roles
    has_deviation = "deviation_status" in roles or bool(
        re.search(r"正偏离|负偏离|无偏离|逐条响应|逐条应答|点对点", str(nearby_notes or ""))
    )
    return bool(has_req and has_response and has_deviation)


def table_is_structured_form(columns: list[dict]) -> bool:
    """≥2 个业务属性列且不含 deviation_status 列 → structured_form。"""
    roles = [str(column.get("semantic_role") or "") for column in columns or []]
    if "deviation_status" in roles:
        return False
    content = [role for role in roles if role not in {"seq", "remark"}]
    return len(content) >= 2


# ---------------------------------------------------------------- 信函拓扑识别器
_SALUTATION = re.compile(r"(?m)^\s*(致\s*[：:][^\n]{1,60}|敬启者\s*[：:]?)\s*$")
_FIRST_PERSON = re.compile(r"(我方|本公司|我公司|本单位|我司)[^。；;\n]{0,80}(承诺|声明|保证)|(承诺|声明|保证)[^。；;\n]{0,40}(我方|本公司|我公司|本单位|我司)")
_CLOSING = re.compile(r"特此承诺|特此声明|谨此保证|特此保证")
_SIGNATURE_LINE = re.compile(r"(投标人|供应商|法定代表人|授权代表|委托代理人)[^\n]{0,30}(盖章|签字|签章)|(盖章|签字|签章)[^\n]{0,12}(?:日期|年\s*月\s*日)")
_MANDATE_SENTENCE = re.compile(r"(?:我方|本公司|我公司|本单位|我司)[^。；;\n]{0,120}(?:承诺|声明|保证)[^。；;\n]{0,80}")


def detect_letter_structure(block_text: str) -> dict:
    """信函四要素拓扑：致送称呼行 + 第一人称承诺引导 + 特此承诺结语 + 签署盖章块。
    命中 ≥2 项判定 commitment_letter；授权委托书/投标函报价主函不吞（另行标记 target_volume）。"""
    text = str(block_text or "")
    salutation_match = _SALUTATION.search(text)
    first_person = bool(_FIRST_PERSON.search(text))
    closing_match = _CLOSING.search(text)
    signature_lines = [line.strip() for line in text.splitlines() if _SIGNATURE_LINE.search(line)]
    hits = sum([bool(salutation_match), first_person, bool(closing_match), bool(signature_lines)])
    mandates: list[str] = []
    for matched in _MANDATE_SENTENCE.finditer(text):
        sentence = matched.group(0).strip(" ，,；;。")[:120]
        if sentence and sentence not in mandates:
            mandates.append(sentence)
    first_line = next((line.strip() for line in text.splitlines() if line.strip()), "")
    delegation_title = bool(re.fullmatch(r"(?:(?:法定代表人|法人)授权(?:委托)?书|授权(?:委托)?书|委托代理书)", first_line))
    delegation_body = bool(re.search(
        r"本授权委托书|"
        r"(?:兹|现|特)?(?:委托|授权)[^。；;\n]{1,24}(?:代理|代表)[^。；;\n]{0,24}(?:投标|开标|澄清|响应文件)|"
        r"(?:作为|为)[^。；;\n]{0,18}(?:全权)?(?:代表|代理人)[^。；;\n]{0,24}(?:投标|开标|澄清|响应文件)",
        text,
    ))
    return {
        "hits": hits,
        "is_letter": hits >= 2 and not _credential_heading(first_line),
        "salutation": (salutation_match.group(1).strip() if salutation_match else "")[:60],
        "body_mandates": mandates[:6],
        "closing_phrase": (closing_match.group(0) + "。") if closing_match else "",
        "signature_block": signature_lines[:6],
        # 承诺函正文提及「原厂授权书」只是旁证材料，不能把整封信误判成行政授权委托书。
        "delegation_letter": delegation_title or delegation_body,
        "bid_letter": bool(re.search(r"投标函|报价函|开标一览", text)),
    }


# ---------------------------------------------------------------- 签署/份数/电子版/第三方交付提取器
_EVERY_PAGE_SEAL = re.compile(r"(?:每页|逐页)[^。；;\n]{0,8}(?:盖章|加盖公章|印章)")
_PAGING_SEAL = re.compile(r"骑缝章")
_OFFICIAL_SEAL = re.compile(r"加盖公章|投标人公章|鲜章|加盖[^。；;\n]{0,8}章")
_LEGAL_SIGN = re.compile(r"法定代表人[^。；;\n]{0,16}(?:签字|签章)|授权代表[^。；;\n]{0,8}(?:签字|签章)")
_COPIES = re.compile(r"正本\s*[一二三四五六七八九十\d]+\s*份|副本\s*[一二三四五六七八九十\d]+\s*份")
_ELECTRONIC_MEDIA = re.compile(r"U\s*盘|U盘|光盘|电子[版文件]|移动存储")
_ELECTRONIC_FORMAT = re.compile(r"PDF|pdf|Word|word|WORD|可编辑|扫描件|签章扫描")
_FORMAL_DOC = re.compile(r"检测报告|测试报告|检验报告|公证书|审计报告|原厂授权|授权证明")
_FORMAL_INSTRUCTION = re.compile(r"(?:须|需|应|必须)?[^。；;\n]{0,12}(?:提供|出具|提交|附)[^。；;\n]{0,24}(?:检测报告|测试报告|检验报告|公证书|审计报告|原厂授权|授权证明)")


def extract_seal_rule(text: str) -> dict:
    """签署盖章硬规则：每页盖章/骑缝章/公章/法代签字/正副本份数。"""
    blob = str(text or "")
    rule = {
        "every_page_seal": bool(_EVERY_PAGE_SEAL.search(blob)),
        "paging_seal": bool(_PAGING_SEAL.search(blob)),
        "official_seal": bool(_OFFICIAL_SEAL.search(blob)),
        "legal_rep_sign": bool(_LEGAL_SIGN.search(blob)),
    }
    details: list[str] = []
    for sentence in re.split(r"(?<=[。；;])|\n", blob):
        piece = sentence.strip()
        if len(piece) < 4:
            continue
        if re.search(r"盖章|公章|鲜章|骑缝|签字|签章|正本|副本", piece):
            trimmed = piece[:120]
            if trimmed not in details:
                details.append(trimmed)
    copies = _COPIES.findall(blob)
    if copies:
        rule["copies"] = copies
    if details:
        rule["detail"] = "；".join(details[:6])[:300]
    return rule if any(rule.get(key) for key in ("every_page_seal", "paging_seal", "official_seal", "legal_rep_sign", "copies")) else {}


def extract_electronic_spec(text: str) -> dict:
    """电子版/U盘/格式与一致性要求。"""
    blob = str(text or "")
    media = sorted({match.group(0) for match in _ELECTRONIC_MEDIA.finditer(blob)})
    formats = sorted({match.group(0).upper() if match.group(0).lower() in {"pdf", "word"} else match.group(0)
                      for match in _ELECTRONIC_FORMAT.finditer(blob)})
    consistency = bool(re.search(r"与纸质[^。；;\n]{0,12}一致|内容一致|保持一致", blob))
    if not media and not formats:
        return {}
    if not re.search(r"电子|U\s*盘|U盘|光盘|扫描件|可编辑", blob):
        return {}
    return {"media": media, "formats": formats, "consistency": consistency}


_DELIVERABLE_LEADING = re.compile(
    r"必须|须|需|应|要求|提供|出具|提交|附上|附加|附|复印件|扫描件|原件|加盖|盖章|的|和|及|与|或|投标人|供应商|我方|本公司"
)


def _deliverable_subject(piece: str, doc_start: int, doc_text: str) -> str:
    """交付物具体主题：文件类型词前的归一化限定语（性能/可靠性/出厂……）。

    身份键只看主题不看整句——同一报告两处不同措辞提及自然去重为一条，
    性能测试报告与可靠性测试报告等同类型不同报告各自独立成项。
    限定语取紧跟类型词的名词段：句首主语（投标人）与动作词（提供/出具）一律剥掉。"""
    prefix_run = re.search(r"([一-鿿A-Za-z0-9]{1,10})$", piece[:doc_start])
    subject = prefix_run.group(1) if prefix_run else ""
    cut = 0
    for matched in _DELIVERABLE_LEADING.finditer(subject):
        if matched.start() == cut:
            cut = matched.end()
        else:
            break
    subject = subject[cut:]
    return (subject + doc_text) if subject else doc_text


def extract_formal_deliverables(text: str) -> list[dict]:
    """第三方检测报告/公证书/原厂授权交付指令。"""
    found: list[dict] = []
    for sentence in re.split(r"(?<=[。；;])|\n", str(text or "")):
        piece = sentence.strip()
        if len(piece) < 6 or not _FORMAL_INSTRUCTION.search(piece) or re.search(r"无需|无须|不必|不要求|可自行|可选择|可以提供|可提供|可能(?:需要|需|会|要)?\s*(?:提供|提交|出具|附)|如适用|如有需要", piece):
            continue
        doc = _FORMAL_DOC.search(piece)
        if doc is not None:
            entry = {"object": _deliverable_subject(piece, doc.start(), doc.group(0)), "text": piece[:200]}
            if entry not in found:
                found.append(entry)
    return found[:6]


# ---------------------------------------------------------------- 分卷/摆放位置裁决（通用语义，不按表名）
_TECH_HINT = re.compile(r"技术|规格|参数|需求条款|实施方案|服务方案|运维")
_BIZ_HINT = re.compile(r"商务|报价|价格|资格|资信|财务|业绩")
_PACK_HINT = re.compile(r"封装|密封|装订|正本|副本|骑缝|递交|递交方式")


def infer_target_volume(text: str) -> str:
    blob = str(text or "")
    if _PACK_HINT.search(blob) and not (_TECH_HINT.search(blob) or _BIZ_HINT.search(blob)):
        return "packaging"
    tech = bool(_TECH_HINT.search(blob))
    biz = bool(_BIZ_HINT.search(blob))
    if tech and biz:
        return "both"
    if biz:
        return "business"
    return "technical"


# 表格首格/签署位常见填充词（投 标 人、供应商、日期、盖章处等），绝不是模板名。
_FILLER_TOKEN = re.compile(r"^(投\s*标\s*人|供\s*应\s*商|采\s*购\s*人|招\s*标\s*人|代\s*理\s*机\s*构|日\s*期|签\s*字|盖\s*章|备\s*注|法\s*定\s*代\s*表\s*人)\s*[:：]?\s*$")
# 表单/章节标题形态：含表/函/书/格式/承诺/证明/一览等名词，或编号式小节标题（九、…/附件 N/（1）…）。
_FORM_HEADING_HINT = re.compile(r"表|函|书|格式|承诺|证明|一览|清单|声明|附件")
_NUMBERED_HEADING = re.compile(r"^(?:第?\s*[一二三四五六七八九十\d]+\s*[、.．．]|\(?[一二三四五六七八九十\d]+\)|附件\s*[一二三四五六七八九十\dA-Za-z]*)")


def _credential_heading(line: str) -> bool:
    title = _NUMBERED_HEADING.sub("", line.strip()).strip(" 《》：:")
    return bool(re.fullmatch(
        r"(?:企业|法人|单位|供应商)?(?:营业执照|事业单位法人证书|组织机构代码证|税务登记证|资质证书)"
        r"(?:副本|复印件|扫描件|原件)?",
        title,
    ))


def _invalid_form_title(text: str) -> bool:
    compact = re.sub(r"\s+", "", text).strip("《》：:")
    return bool(
        not compact or "|" in compact or _FILLER_TOKEN.fullmatch(compact)
        or re.fullmatch(r"[第章节一二三四五六七八九十0-9０-９.．、…⋯·—_/（）()年月日-]+", compact)
        or re.fullmatch(r"序号|名称|单位|日期|签字|盖章|签章|备注|项目名称|项目编号|联系人|联系电话", compact)
    )


def _is_form_heading(line: str) -> bool:
    """判断一行是否像表单/格式章节标题：短、无句读收尾、含表单名词或为编号式标题。"""
    text = str(line or "").strip().strip("《》\"'“”")
    if not text or len(text) > 40 or len(text) < 2:
        return False
    if re.search(r"[。；;，,]$", text) or re.search(r"^(?:注[：:]?|说明[：:]?|致[：:]|填写说明|请|须|应|(?:投标人|供应商)(?:应|须|请|需))|(?:填写|填列|填报|详见|见下表|如下表|按要求|签字盖章)$", text):
        return False
    if _invalid_form_title(text):
        return False
    return bool(_FORM_HEADING_HINT.search(text) or _NUMBERED_HEADING.match(text))


def _nearest_form_heading(units: list[dict], index: int) -> str:
    """向上回溯最近的表单/章节标题：跨越夹在标题与表格之间的填写说明/注行，
    绝不拿表格首格填充词（投 标 人 等）充当模板名。"""
    scanned_units = 0
    scanned_lines = 0
    for back in range(index - 1, -1, -1):
        unit = units[back]
        if unit.get("kind") == "table":
            break  # 已越过上一张表，再往上是别的模板
        scanned_units += 1
        if scanned_units > 4 or scanned_lines > 14:
            break
        for line in reversed(unit.get("lines") or []):
            scanned_lines += 1
            text = str(line or "").strip().strip("《\"'“”")
            if not text:
                continue
            if _is_form_heading(text):
                return text[:40]
            if scanned_lines > 14:
                break
    return ""


def _title_or_heading(units: list[dict], index: int) -> str:
    """表格模板名兜底链：相邻短标题 → 上行回溯章节标题；填充词一律视为无效标题。"""
    title = str((units[index] or {}).get("title") or "").strip()
    if title and not _invalid_form_title(title):
        return title
    return _nearest_form_heading(units, index)


def _deviation_placement(volume: str) -> str:
    """偏离表是应答内容而非封装件：技术卷内联成节，商务偏离表进商务分册。"""
    if volume in ("technical", "both"):
        return "inline_section"
    if volume == "business":
        return "business_volume"
    return "standalone_attachment"


def _stable_template_id(genre: str, title: str, columns: list[dict], extra: str = "") -> str:
    key = "|".join([
        str(genre or ""), re.sub(r"\s+", "", str(title or "")),
        ",".join(str(column.get("raw_header") or "") for column in columns or []),
        re.sub(r"\s+", "", str(extra or ""))[:80],
    ])
    return "form-" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:10]


def _cells_of(line: str) -> list[str] | None:
    stripped = line.strip()
    if "|" not in stripped:
        return None
    parts = [cell.strip() for cell in stripped.strip("|").split("|")]
    if len(parts) < 2:
        return None
    if all(re.fullmatch(r":?-{2,}:?", cell or "") for cell in parts if cell):
        return None
    return parts


def _is_separator(line: str) -> bool:
    stripped = line.strip().strip("|")
    return bool(stripped) and all(re.fullmatch(r":?-{2,}:?", cell.strip() or "") for cell in stripped.split("|") if cell.strip())


# ---------------------------------------------------------------- 格式区候选模板单元切分
def format_zone_blocks(pages: list[str]) -> list[dict]:
    """按 format_zone_offsets 精确切出格式区文本块（页号 + 起止 + 原文）。"""
    from icg.domain.technical_clause_extract import format_zone_offsets

    blocks: list[dict] = []
    for page_index, ranges in enumerate(format_zone_offsets(pages), start=1):
        text = str(pages[page_index - 1] or "") if page_index - 1 < len(pages) else ""
        for start, end in ranges or []:
            body = text[max(0, start):min(len(text), end)]
            if body.strip():
                blocks.append({"page": page_index, "start": start, "end": end, "text": body})
    return blocks


def split_candidate_units(block_text: str) -> list[dict]:
    """格式区文本 → 候选模板单元：连续管道表行聚为 table 单元，行间文字聚为 text 单元，
    表前最近的短标题行并入该表单元（样表标题不依赖固定表名）。"""
    units: list[dict] = []
    text_buffer: list[str] = []
    table_buffer: list[str] = []

    def flush_text() -> None:
        if text_buffer:
            units.append({"kind": "text", "lines": list(text_buffer)})
            text_buffer.clear()

    def flush_table() -> None:
        if table_buffer:
            units.append({"kind": "table", "lines": list(table_buffer)})
            table_buffer.clear()

    for raw in str(block_text or "").splitlines():
        line = raw.strip()
        if not line:
            flush_table()
            flush_text()
            continue
        if _cells_of(line) is not None or _is_separator(line):
            flush_text()
            table_buffer.append(line)
            continue
        flush_table()
        text_buffer.append(line)
    flush_table()
    flush_text()
    # 表前短标题并入表格单元（标题 ≤40 字、非句子）。
    merged: list[dict] = []
    for unit in units:
        if unit["kind"] == "table" and merged and merged[-1]["kind"] == "text":
            previous_lines = merged[-1]["lines"]
            if previous_lines:
                tail = previous_lines[-1].strip().strip("：:")
                if _is_form_heading(tail):
                    unit["title"] = tail
                    merged[-1]["lines"] = previous_lines[:-1]
                    if not merged[-1]["lines"]:
                        merged.pop()
        merged.append(unit)
    return merged


def _table_rows(lines: list[str]) -> tuple[list[str], list[list[str]]]:
    """首行表头 + 后续数据行（跳过分隔行）。"""
    rows: list[list[str]] = []
    headers: list[str] = []
    for line in lines:
        if _is_separator(line):
            continue
        cells = _cells_of(line)
        if cells is None:
            continue
        if not headers:
            headers = cells
        else:
            rows.append(cells)
    return headers, rows


def _notes_around(units: list[dict], index: int) -> str:
    """表格单元前后文字块的填写说明（正偏离/负偏离/逐条响应等规则常写在表外）。"""
    notes: list[str] = []
    for neighbour in (units[index - 1] if index > 0 else None, units[index + 1] if index + 1 < len(units) else None):
        if neighbour and neighbour["kind"] == "text":
            notes.extend(neighbour["lines"][:8])
    return "\n".join(notes)[:400]


def extract_fill_rules(notes: str) -> dict:
    """填写规则字面值与覆盖范围：无偏离/正偏离/负偏离枚举、仅填偏离还是逐条全填。"""
    blob = str(notes or "")
    rules: dict[str, Any] = {}
    comply = re.search(r"无偏离|完全响应|满足", blob)
    exceed = re.search(r"正偏离|优于", blob)
    if comply:
        rules["comply_label"] = comply.group(0)
    if exceed:
        rules["exceed_label"] = exceed.group(0)
    deviate = re.search(r"负偏离|不满足|低于", blob)
    if deviate:
        rules["deviate_label"] = deviate.group(0)
    if re.search(r"仅.{0,4}偏离|只.{0,4}偏离|不需要逐条|无需逐条", blob):
        rules["scope_mode"] = "deviations_only"
    elif re.search(r"逐条|逐项|全部|所有条款", blob):
        rules["scope_mode"] = "all"
    return rules


# ---------------------------------------------------------------- 主提取：三源合一
def _form_item(genre: str, title: str, origin: str, file_id: str, page: int, quote: str, **fields) -> dict:
    item = {
        "template_id": "", "genre": genre, "title": str(title or "")[:80], "origin": origin,
        "target_volume": fields.pop("target_volume", "technical"),
        "placement": fields.pop("placement", "inline_section"),
        "columns": fields.pop("columns", []) or [],
        "fill_rules": fields.pop("fill_rules", {}) or {},
        "salutation": fields.pop("salutation", ""),
        "body_mandates": fields.pop("body_mandates", []) or [],
        "closing_phrase": fields.pop("closing_phrase", ""),
        "signature_block": fields.pop("signature_block", []) or [],
        "seal_rule": fields.pop("seal_rule", {}) or {},
        "electronic_spec": fields.pop("electronic_spec", {}) or {},
        "linked_scoring_ids": fields.pop("linked_scoring_ids", []) or [],
        "source_ref": {"file_id": str(file_id or ""), "page": int(page or 1), "quote": str(quote or "")[:400]},
    }
    for key, value in fields.items():
        if value not in (None, "", [], {}):
            item[key] = value
    extra = item.get("salutation") or json.dumps(item.get("seal_rule") or {}, ensure_ascii=False)[:60] \
        or json.dumps(item.get("electronic_spec") or {}, ensure_ascii=False)[:60] or ""
    # Stable identity remains derived from the original source title, including
    # legacy unnamed packaging requirements. The nonempty display label is a
    # genre name, not a fabricated form title from the document.
    item["template_id"] = _stable_template_id(genre, item["title"], item["columns"], extra)
    if not item["title"]:
        item["title"] = {"signature_seal": "签署盖章要求", "electronic_file": "电子文件要求"}.get(genre, "")
    return item


def _letter_title_start(chunk: str) -> bool:
    first = next((line.strip().strip("：:") for line in str(chunk or "").splitlines() if line.strip()), "")
    return bool(len(first) <= 40 and re.search(r"(?:承诺|声明|保证|授权)(?:函|书)\s*$|委托代理书\s*$", first))


def _group_letter_chunks(text_units: list[str]) -> list[str]:
    """把空行切碎的信函碎片按结构边界重新分组。

    空行只是排版，不是信件边界：标题/称呼开启一封，结语或签章标记其完成；
    完成后再遇到新标题/称呼才切分下一封。非信函文字仍按原碎片透传给识别器过滤。"""
    groups: list[str] = []
    current: list[str] = []
    current_letter = False
    complete = False

    def flush() -> None:
        nonlocal current, current_letter, complete
        if current:
            groups.append("\n".join(current))
        current = []
        current_letter = False
        complete = False

    for raw in text_units:
        chunk = str(raw or "").strip()
        if not chunk:
            continue
        title_start = _letter_title_start(chunk)
        salutation = bool(_SALUTATION.search(chunk))
        starts_letter = title_start or salutation
        closing_or_signature = bool(_CLOSING.search(chunk) or _SIGNATURE_LINE.search(chunk))
        if starts_letter:
            if current and (not current_letter or complete or ((title_start or salutation) and _SALUTATION.search("\n".join(current)))):
                flush()
            if not current:
                current_letter = True
                complete = closing_or_signature
            current.append(chunk)
            complete = complete or closing_or_signature
            continue
        if current:
            current.append(chunk)
            complete = complete or closing_or_signature
        else:
            groups.append(chunk)
    flush()
    return groups


def _forms_from_zone_block(block: dict, file_id: str) -> tuple[list[dict], dict]:
    """格式区单块 → deviation_table / structured_form / commitment_letter / signature_seal / electronic_file。"""
    items: list[dict] = []
    stats = {"tables": 0, "letters": 0}
    units = split_candidate_units(block["text"])
    page = int(block.get("page") or 1)
    whole_text = str(block.get("text") or "")
    for index, unit in enumerate(units):
        if unit["kind"] != "table":
            continue
        headers, rows = _table_rows(unit["lines"])
        if len(headers) < 2:
            continue
        notes = _notes_around(units, index)
        columns = classify_table_columns(headers, rows[:3], notes)
        if not columns:
            continue
        # ISSUE-084 终验 P1-1：模板名不得拿表格首格填充词（投 标 人）充当；
        # 相邻短行无效时向上回溯最近的表单/章节标题。
        title = _title_or_heading(units, index) or "表单标题待核验"
        quote = (title + "\n" if title else "") + "\n".join(unit["lines"][:2])
        volume_text = title + "\n" + notes + "\n" + " ".join(headers)
        stats["tables"] += 1
        if table_is_deviation(columns, notes):
            # ISSUE-084 终验 P1-1：偏离表是应答正文不是封装附件——技术偏离表内联成节
            # 才能织入镜像大纲（原硬编码 standalone_attachment 导致 0 形式节织入）。
            deviation_volume = infer_target_volume(volume_text)
            items.append(_form_item(
                "deviation_table", title, "format_zone", file_id, page, quote,
                target_volume=deviation_volume, placement=_deviation_placement(deviation_volume),
                columns=columns, fill_rules=extract_fill_rules(notes),
            ))
        elif table_is_structured_form(columns) and (title != "表单标题待核验" or any(str(column.get("semantic_role") or "") not in {"custom", "seq", "remark"} for column in columns)):
            items.append(_form_item(
                "structured_form", title, "format_zone", file_id, page, quote,
                target_volume=infer_target_volume(volume_text), placement="standalone_attachment",
                columns=columns, fill_rules=extract_fill_rules(notes),
            ))
    # 信函识别以文本单元为主，整块兜底（防止表间穿插文字被切散漏检）。
    # 遍历全部独立文本候选：命中排除项（授权委托书等行政文书）仅 continue 跳过，
    # 绝不 break 终止扫描——同一块内空行分隔的多封信函各自独立登记；
    # 整块回退只补充未被单元解析命中的碎片信函，已识别信函按身份键去重不重复合并。
    def _letter_key(structure: dict) -> str:
        parts = [
            str(structure.get("salutation") or ""),
            str((structure.get("body_mandates") or [""])[0]),
            str(structure.get("closing_phrase") or ""),
        ]
        return re.sub(r"\s+", "", "|".join(parts))

    text_units = ["\n".join(unit["lines"]) for unit in units if unit["kind"] == "text"]
    registered_keys: set[str] = set()

    def register_letter(chunk: str) -> bool:
        """登记一封独立信函；返回值表示该碎片已被信函边界认领。"""
        structure = detect_letter_structure(chunk)
        if not structure["is_letter"]:
            return False
        stats["letters"] += 1
        if structure["delegation_letter"]:
            return True  # 授权委托书是固定行政文书；仍算已认领碎片，避免拼进复合幽灵信函
        key = _letter_key(structure)
        if key and key in registered_keys:
            return True
        first_line = next((line.strip() for line in chunk.splitlines() if line.strip()), "")
        title = first_line.strip("：:")[:40] if _is_form_heading(first_line) else "表单标题待核验"
        # ISSUE-084 终验 P1-1：承诺函卷归属只看标题与承诺事项本身——格式区尾部的
        # 封装/递交说明混入 chunk 会把技术卷内联承诺函误判为独立封装件。
        volume_text = "\n".join(
            [title] + [str(mandate) for mandate in (structure.get("body_mandates") or [])]
            + [str(structure.get("closing_phrase") or "")]
        )
        volume = "business" if structure["bid_letter"] else infer_target_volume(volume_text)
        # 卷归属与放置成对判定：技术卷承诺函内联成节，商务函件进商务分册，封装件保持独立附件。
        letter_placement = (
            "inline_section" if volume in ("technical", "both")
            else "business_volume" if volume == "business" else "standalone_attachment"
        )
        items.append(_form_item(
            "commitment_letter", title, "format_zone", file_id, page, chunk.strip()[:200],
            target_volume=volume, placement=letter_placement,
            salutation=structure["salutation"], body_mandates=structure["body_mandates"],
            closing_phrase=structure["closing_phrase"] or "特此承诺。",
            signature_block=structure["signature_block"],
        ))
        if key:
            registered_keys.add(key)
        return True

    # 空行只代表排版分段，不代表信件边界。先按「标题/称呼 → 结语/签章」
    # 重新分组，再逐封识别；既不一信碎成多份，也不把相邻两封拼成第三份。
    for chunk in _group_letter_chunks(text_units):
        register_letter(chunk)
    # 格式区内的签署/电子版指令一并提取（常作为格式说明附在样表区）。
    seal = extract_seal_rule(whole_text)
    if seal:
        items.append(_form_item(
            "signature_seal", "", "format_zone", file_id, page, str(seal.get("detail") or whole_text)[:200],
            target_volume="packaging", placement="packaging_check", seal_rule=seal,
        ))
    spec = extract_electronic_spec(whole_text)
    if spec:
        items.append(_form_item(
            "electronic_file", "", "format_zone", file_id, page, whole_text[:200],
            target_volume="packaging", placement="packaging_check", electronic_spec=spec,
        ))
    for deliverable in extract_formal_deliverables(whole_text):
        items.append(_form_item(
            "formal_deliverable", deliverable["object"], "format_zone", file_id, page, deliverable["text"],
            target_volume="technical", placement="inline_section",
            fill_rules={"deliverable_object": deliverable["object"], "instruction": deliverable["text"]},
        ))
    return items, stats


def _outside_zone_pages(pages: list[str]) -> list[str]:
    """格式区字符等长替换为空白后的页文本（源 B 只扫格式区外）。"""
    from icg.domain.technical_clause_extract import mask_format_zones

    return mask_format_zones(pages)


def _forms_from_body_instructions(pages: list[str], file_id: str) -> tuple[list[dict], dict]:
    """源 B：投标人须知前附表/编制要求/封装签署章节的签署盖章、份数、电子版、第三方交付指令。"""
    items: list[dict] = []
    stats = {"instruction_pages": 0}
    masked = _outside_zone_pages(pages)
    seal_evidence: list[tuple[int, str]] = []
    electronic_evidence: list[tuple[int, str]] = []
    for page_no, text in enumerate(masked, start=1):
        blob = str(text or "")
        page_hit = False
        for raw in blob.splitlines():
            line = raw.strip()
            if len(line) < 6:
                continue
            if re.search(r"盖章|公章|鲜章|骑缝|签字|签章|正本|副本|装订|密封", line):
                seal_evidence.append((page_no, line[:160]))
                page_hit = True
            if re.search(r"U\s*盘|U盘|光盘|电子版|电子文件|扫描件|可编辑", line) and _ELECTRONIC_FORMAT.search(line):
                electronic_evidence.append((page_no, line[:160]))
                page_hit = True
        for deliverable in extract_formal_deliverables(blob):
            items.append(_form_item(
                "formal_deliverable", deliverable["object"], "body_instruction", file_id, page_no, deliverable["text"],
                target_volume="technical", placement="inline_section",
                fill_rules={"deliverable_object": deliverable["object"], "instruction": deliverable["text"]},
            ))
            page_hit = True
        if page_hit:
            stats["instruction_pages"] += 1
    if seal_evidence:
        page, first = seal_evidence[0]
        merged_text = "\n".join(line for _page, line in seal_evidence[:20])
        rule = extract_seal_rule(merged_text)
        if rule:
            items.append(_form_item(
                "signature_seal", "", "body_instruction", file_id, page, first,
                target_volume="packaging", placement="packaging_check", seal_rule=rule,
            ))
    if electronic_evidence:
        page, first = electronic_evidence[0]
        merged_text = "\n".join(line for _page, line in electronic_evidence[:20])
        spec = extract_electronic_spec(merged_text)
        if spec:
            items.append(_form_item(
                "electronic_file", "", "body_instruction", file_id, page, first,
                target_volume="packaging", placement="packaging_check", electronic_spec=spec,
            ))
    return items, stats


FORM_REFINE_SYSTEM = (
    "你在看一份招标文件的格式模板候选清单（JSON，含表头列名、信函片段与填写说明摘录）。"
    "只做轻量语义校验并输出 JSON：{\"forms\": [{\"template_id\": 原值照抄, "
    "\"genre\": deviation_table/commitment_letter/structured_form/formal_deliverable/signature_seal/electronic_file 之一, "
    "\"target_volume\": technical/business/both/packaging 之一, "
    "\"columns\": [{\"raw_header\": 原表头照抄, \"semantic_role\": seq/clause_no/tender_req/bid_response/deviation_status/section_page_ref/remark/custom 之一}], "
    "\"fill_rules\": {\"comply_label\": 无偏离类字面值, \"exceed_label\": 正偏离类字面值, \"deviate_label\": 负偏离类字面值, \"scope_mode\": all/deviations_only}}]}。"
    "只修正明确错误的列角色与分卷；不确定的字段原样保留；严禁新增候选里没有的模板、表头或规则。"
)


def _compact_for_model(items: list[dict]) -> str:
    summary: list[dict] = []
    for item in items[:24]:
        summary.append({
            "template_id": item.get("template_id"), "genre": item.get("genre"),
            "title": item.get("title"), "target_volume": item.get("target_volume"),
            "columns": [{"raw_header": column.get("raw_header"), "semantic_role": column.get("semantic_role")}
                        for column in (item.get("columns") or [])[:12]],
            "fill_rules": item.get("fill_rules") or {},
            "quote": str((item.get("source_ref") or {}).get("quote") or "")[:120],
        })
    return json.dumps(summary, ensure_ascii=False)


def refine_forms_with_model(items: list[dict], model: Any, audit: dict) -> list[dict]:
    """本地模型轻量 JSON 精修：只覆盖合法枚举值，绝不新增/删除模板；异常显式落审计不吞错。"""
    from icg.domain.technical_model_extract import usable_local_model

    if not items:
        audit["model"] = "skipped_empty"
        return items
    if not usable_local_model(model):
        audit["model"] = "no local model"
        return items
    from icg.infra.openai_model import EXTRACT_CALL, call_with_profile
    from icg.domain.technical_model_extract import _parse_payload_with_meta

    try:
        raw = call_with_profile(model.suggest, FORM_REFINE_SYSTEM, _compact_for_model(items), profile=EXTRACT_CALL)
    except Exception as exc:
        audit["model"] = "error"
        from icg.infra.safe_diagnostics import safe_exception
        audit["model_error"] = safe_exception(exc)[:160]
        return items
    payload, parse_meta = _parse_payload_with_meta(str(raw or ""))
    forms = payload.get("forms") if isinstance(payload, dict) else None
    if not isinstance(forms, list):
        audit["model"] = "error"
        audit["model_error"] = str(parse_meta.get("parse_error") or "json_parse_failed")[:160]
        return items
    by_id = {str(entry.get("template_id") or ""): entry for entry in forms if isinstance(entry, dict)}
    refined = 0
    for item in items:
        patch = by_id.get(str(item.get("template_id") or ""))
        if patch is None:
            continue
        genre = str(patch.get("genre") or "")
        # The model cannot turn a letter into a table (or a rule into a letter)
        # without corresponding physical source topology.
        original_genre = item.get("genre")
        table_genres = {"structured_form", "deviation_table"}
        if genre in table_genres and original_genre in table_genres:
            item["genre"] = genre
        volume = str(patch.get("target_volume") or "")
        if volume in VALID_VOLUMES:
            item["target_volume"] = volume
        role_patch = {str(column.get("raw_header") or ""): str(column.get("semantic_role") or "")
                      for column in (patch.get("columns") or []) if isinstance(column, dict)}
        for column in item.get("columns") or []:
            role = role_patch.get(str(column.get("raw_header") or ""))
            if role in VALID_ROLES:
                column["semantic_role"] = role
                column["required"] = role not in {"remark", "custom"}
        if item["genre"] in table_genres:
            if table_is_deviation(item.get("columns") or [], str((item.get("source_ref") or {}).get("quote") or "")):
                item["genre"] = "deviation_table"
            elif original_genre != "deviation_table":
                item["genre"] = "structured_form"
            else:
                item["genre"] = original_genre
        if item["genre"] != original_genre:
            extra = item.get("salutation") or json.dumps(item.get("seal_rule") or {}, ensure_ascii=False)[:60]
            item["template_id"] = _stable_template_id(item["genre"], item["title"], item.get("columns") or [], extra)
        if item["genre"] in {"deviation_table", "commitment_letter"}:
            item["placement"] = _deviation_placement(item["target_volume"])
        elif item["genre"] == "structured_form":
            item["placement"] = "standalone_attachment"
        elif item["genre"] in {"signature_seal", "electronic_file"}:
            item["target_volume"] = "packaging"
            item["placement"] = "packaging_check"
        elif item["genre"] == "formal_deliverable":
            item["placement"] = _deviation_placement(item["target_volume"])
        rules = patch.get("fill_rules")
        if isinstance(rules, dict):
            for key in ("comply_label", "exceed_label", "deviate_label", "not_applicable_label"):
                value = str(rules.get(key) or "").strip()
                if value and len(value) <= 12:
                    item.setdefault("fill_rules", {})[key] = value
            if str(rules.get("scope_mode") or "") in {"all", "deviations_only"}:
                item.setdefault("fill_rules", {})["scope_mode"] = str(rules["scope_mode"])
        refined += 1
    audit["model"] = "ok"
    audit["model_refined"] = refined
    audit["model_finish_reason"] = str(getattr(model, "last_finish_reason", "") or "")
    return items


def extract_form_requirements(pages: list[str], file_id: str = "", model: Any = None) -> dict:
    """形式模板语义提取主入口（源 A 格式区 + 源 B 区外指令；源 C 评分备注走 sync_scoring_remark_forms）。

    格式区在此只做形式要求分流提取，技术矩阵与全局事实表仍由 mask_format_zones 隔离，互不污染。
    返回 {"items": [...], "audit": {...}}；无模型时确定性结构分类独立完成，审计显式记录。
    """
    audit: dict[str, Any] = {
        "file_id": str(file_id or ""), "zone_blocks": 0, "tables": 0, "letters": 0,
        "body_instruction_pages": 0, "items": 0, "model": "not_attempted", "model_error": "",
    }
    items: list[dict] = []
    for block in format_zone_blocks(pages):
        audit["zone_blocks"] += 1
        found, stats = _forms_from_zone_block(block, file_id)
        audit["tables"] += int(stats.get("tables") or 0)
        audit["letters"] += int(stats.get("letters") or 0)
        items.extend(found)
    body_items, body_stats = _forms_from_body_instructions(pages, file_id)
    audit["body_instruction_pages"] = int(body_stats.get("instruction_pages") or 0)
    items.extend(body_items)
    items = refine_forms_with_model(items, model, audit)
    # 同模板去重（template_id 内容寻址稳定）：跨块重复命中合并列与规则。
    merged: dict[str, dict] = {}
    for item in items:
        key = str(item.get("template_id") or "")
        existing = merged.get(key)
        if existing is None:
            merged[key] = item
            continue
        _merge_one(existing, item)
    result = list(merged.values())
    audit["items"] = len(result)
    return {"items": result, "audit": audit}


def _merge_one(target: dict, source: dict) -> None:
    """同 template_id 形式要求合并：空缺互补、列表去重追加，绝不覆盖已有显式值。"""
    for key in ("salutation", "closing_phrase", "title"):
        if not target.get(key) and source.get(key):
            target[key] = source[key]
    for key in ("body_mandates", "signature_block", "linked_scoring_ids", "_linked_scoring_keys"):
        bucket = target.setdefault(key, [])
        for value in source.get(key) or []:
            if value not in bucket:
                bucket.append(value)
    for key in ("fill_rules", "seal_rule", "electronic_spec"):
        merged = dict(source.get(key) or {})
        merged.update({k: v for k, v in (target.get(key) or {}).items() if v not in (None, "", [], {})})
        target[key] = merged
    target_columns = {str(column.get("raw_header") or "") for column in target.get("columns") or []}
    for column in source.get("columns") or []:
        if str(column.get("raw_header") or "") not in target_columns:
            target.setdefault("columns", []).append(column)


def rebuild_form_requirements(workflow: dict) -> dict:
    """活跃形式库重建：workflow["form_requirements"] 仅由当前未废止有效文件的逐文件结果合并而成。

    - 被新版替代（superseded_by）或已删除文件的桶整体退出，旧版独有模板同步从活跃库消失；
    - 同 template_id 跨文件命中时按文件先后倒序合并——补遗/新版排序在后、先合并入，
      其显式填写规则优先（旧文件结果只补空缺），同模板被新版更新规则时自然以新版为准；
    - 文件缺失记录（单元测试裸 workflow）不修剪，保证逐文件桶读时兼容。
    """
    per_file = workflow.get("form_requirement_files")
    if not isinstance(per_file, dict):
        per_file = {}
        workflow["form_requirement_files"] = per_file
    files = workflow.get("files") if isinstance(workflow.get("files"), dict) else {}
    try:
        from icg.domain.tender_files import order as file_order, superseded
    except Exception:  # pragma: no cover - 防御性兜底，tender_files 始终可用
        file_order, superseded = None, None
    if files:
        for stale_id in list(per_file):
            record = files.get(stale_id)
            if record is None or (superseded is not None and superseded(record)):
                del per_file[stale_id]
    ordering = file_order(workflow) if file_order is not None else {}
    # 倒序遍历（补遗/新版在前）：先出现的显式值经 _merge_one 空缺互补语义自然优先。
    ordered_ids = sorted(per_file, key=lambda fid: ordering.get(fid, (0, 0)), reverse=True)
    merged: dict[str, dict] = {}
    sequence: list[str] = []
    import copy
    for file_id in ordered_ids:
        for item in per_file.get(file_id) or []:
            if not isinstance(item, dict) or not item.get("template_id"):
                continue
            key = str(item["template_id"])
            existing = merged.get(key)
            if existing is None:
                # 活跃库是逐文件桶之外的独立聚合视图；合并绝不能回写/污染只读源桶，
                # 否则已废止旧文件规则会滞留到后续重解析结果里。
                merged[key] = copy.deepcopy(item)
                sequence.append(key)
            else:
                _merge_one(existing, item)
    active = [merged[key] for key in sequence]
    workflow["form_requirements"] = active
    # 跨文件共享模板先取 _linked_scoring_keys 并集，再按当前 digest 统一派生 S 编号；
    # digest 尚未建成时保留已合并的显式 linked_scoring_ids，不虚构编号。
    link_scoring_form_ids(workflow)
    return {"files": len(ordered_ids), "items": len(active)}


def store_file_form_items(workflow: dict, file_id: str, items: list[dict]) -> dict:
    """重解析单文件时整桶替换该文件的形式提取结果（源 A/B），随后按有效文件重建活跃形式库。

    必须在同次解析的评分备注合并（add_file_form_items）之前执行，
    否则整桶替换会冲掉刚刚并入的源 C 条目。"""
    per_file = workflow.setdefault("form_requirement_files", {})
    if not isinstance(per_file, dict):
        per_file = {}
        workflow["form_requirement_files"] = per_file
    per_file[str(file_id)] = [
        item for item in items or [] if isinstance(item, dict) and item.get("template_id")
    ]
    return rebuild_form_requirements(workflow)


def add_file_form_items(workflow: dict, file_id: str, items: list[dict]) -> dict:
    """同次解析的追加来源（源 C 评分备注）按 template_id 并入该文件桶，随后重建活跃形式库。"""
    per_file = workflow.setdefault("form_requirement_files", {})
    if not isinstance(per_file, dict):
        per_file = {}
        workflow["form_requirement_files"] = per_file
    bucket = per_file.setdefault(str(file_id), [])
    by_id = {str(item.get("template_id") or ""): item for item in bucket if isinstance(item, dict)}
    added = 0
    merged = 0
    for item in items or []:
        if not isinstance(item, dict) or not item.get("template_id"):
            continue
        existing = by_id.get(str(item["template_id"]))
        if existing is None:
            bucket.append(item)
            by_id[str(item["template_id"])] = item
            added += 1
        else:
            _merge_one(existing, item)
            merged += 1
    stats = rebuild_form_requirements(workflow)
    stats["added"] = added
    stats["merged"] = merged
    stats["total"] = len(workflow.get("form_requirements") or [])
    return stats


def merge_form_requirements(workflow: dict, items: list[dict]) -> dict:
    """兼容包装：按条目的 source_ref.file_id 路由进逐文件桶后重建活跃库。

    跨文件、跨重解析不重复（template_id 内容寻址）；重解析请改用 store_file_form_items
    以获得整桶替换语义。"""
    grouped: dict[str, list[dict]] = {}
    for item in items or []:
        if not isinstance(item, dict) or not item.get("template_id"):
            continue
        file_id = str((item.get("source_ref") or {}).get("file_id") or "")
        grouped.setdefault(file_id, []).append(item)
    added = 0
    merged = 0
    for file_id, group in grouped.items():
        stats = add_file_form_items(workflow, file_id, group)
        added += int(stats.get("added") or 0)
        merged += int(stats.get("merged") or 0)
    return {"added": added, "merged": merged, "total": len(workflow.get("form_requirements") or [])}


def sync_scoring_remark_forms(workflow: dict, scoring_rows: list, file_id: str) -> dict:
    """源 C：评分备注形式约束 → form_requirements（origin="scoring_remark"）。

    承诺函/声明书类约束生成 commitment_letter，第三方报告/证明生成 formal_deliverable，
    盖章约束并入 signature_seal；linked_scoring_keys 记录评分项身份，digest 建成后回填 S-id，
    形成「评分备注 → 形式库 → 蓝图排节 → 红线台核验」全自动闭环。
    """
    items: list[dict] = []
    for clause in scoring_rows or []:
        extra = getattr(clause, "extra", None) or (clause if isinstance(clause, dict) else {})
        remarks = extra.get("remarks_constraints") or []
        if not remarks:
            continue
        score_item = str(extra.get("score_item") or getattr(clause, "text", "") or "")[:60]
        volume = str(extra.get("volume") or getattr(clause, "volume", "") or "")
        if volume not in {"technical", "business", "price"}:
            from icg.domain.scoring_table import scoring_volume
            volume = scoring_volume(
                score_item,
                str(extra.get("criteria") or ""),
                str(extra.get("category") or ""),
                str(extra.get("quote") or getattr(clause, "quote", "") or ""),
                str(extra.get("part_name") or ""),
            )
        business_side = volume in {"business", "price"}
        target_volume = "business" if business_side else "technical"
        placement = "business_volume" if business_side else "inline_section"
        page = int(getattr(clause, "page", 0) or 1)
        for constraint in remarks:
            kind = str((constraint or {}).get("kind") or "")
            obj = str((constraint or {}).get("object") or "")
            text = str((constraint or {}).get("text") or "")
            if not text:
                continue
            if kind == "commitment_letter":
                item = _form_item(
                    "commitment_letter", obj, "scoring_remark", file_id, page, text,
                    target_volume=target_volume, placement=placement,
                    body_mandates=[text], closing_phrase="特此承诺。",
                )
            elif kind == "formal_deliverable":
                item = _form_item(
                    "formal_deliverable", obj, "scoring_remark", file_id, page, text,
                    target_volume=target_volume, placement=placement,
                    fill_rules={"deliverable_object": obj, "instruction": text},
                )
            elif kind == "seal":
                item = _form_item(
                    "signature_seal", "", "scoring_remark", file_id, page, text,
                    target_volume="packaging", placement="packaging_check",
                    seal_rule={"official_seal": True, "detail": text[:200]},
                )
            else:
                continue
            if score_item and not business_side:
                item["_linked_scoring_keys"] = [score_item]
            items.append(item)
    # 源 C 条目并入本文件桶（重解析整桶替换后随本文件重新生成），再按有效文件重建活跃库；
    # `_linked_scoring_keys` 随条目本身进桶，跨模板合并与未来重建都不丢评分链。
    stats = dict(add_file_form_items(workflow, str(file_id), items))
    stats["scoring_remark_items"] = len(items)
    return stats


def link_scoring_form_ids(workflow: dict) -> int:
    """digest 建成后回填：linked_scoring_keys（评分项名）→ tender_digest 的 S 编号。"""
    forms = workflow.get("form_requirements") or []
    if not forms:
        return 0
    digest = workflow.get("tender_digest") or {}
    # ISSUE-084 终验 P1-1：桥接键与 digest 规范项名同一把尺（scoring_item_key），
    # 拼接格变体/空格噪声/父项前缀差异不再导致 _linked_scoring_keys 永远对不上 S 编号。
    from icg.domain.scoring_table import scoring_item_key
    group_ids: dict[str, set[str]] = {}
    for group in digest.get("scoring") or []:
        # `_linked_scoring_keys` 只由技术评分行派生；回填 S 编号时也必须只看技术卷。
        # 否则技术/商务同名评分行会让技术承诺函错链到先出现的商务 S 编号。
        volume = str(group.get("volume") or "")
        if volume not in {"", "technical"}:
            continue
        name = scoring_item_key(str(group.get("item") or ""))
        if name and group.get("id"):
            group_ids.setdefault(name, set()).add(str(group["id"]))
    linked = 0
    for item in forms:
        if not isinstance(item, dict):
            continue
        keys = item.get("_linked_scoring_keys") or []
        ids: list[str] = []
        for key in keys:
            normalized = scoring_item_key(str(key or ""))
            matches = group_ids.get(normalized, set())
            if not matches and "-" in normalized:
                # 状态机父子复合键（父项-子项）按首段退化匹配父组，桥接不因层级后缀失效。
                matches = group_ids.get(normalized.split("-", 1)[0], set())
            group_id = next(iter(matches)) if len(matches) == 1 else None
            if group_id and group_id not in ids:
                ids.append(group_id)
        if keys and digest and item.get("linked_scoring_ids") != ids:
            item["linked_scoring_ids"] = ids
        if ids:
            linked += 1
    return linked
