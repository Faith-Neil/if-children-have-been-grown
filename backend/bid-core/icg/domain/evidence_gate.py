# 为什么有这个文件：Evidence Gate 是编造/越权措辞的唯一硬判定源（ISSUE-083 PR-2 §5.2）。
# 它解决什么问题：技术分册正文与招标原文、冻结账本、企业已登记档案三证据源对账；
# mode="heal" 在模型输出后自愈能修的，mode="block" 在导出前硬阻断；
# technical_verifier 只消费本模块结果，不再并存第二套编造判定。
from __future__ import annotations

import re
from typing import Any

# 类别 → 导出分层：
# INTERNAL_HARD：内部评审稿也硬阻断（T3 越权法律措辞 + SLA 负偏离）；
# 其余为 warning（可逐条审计放行），正式递交稿未放行即不过。
INTERNAL_HARD_CATEGORIES = frozenset({"legal_t3", "sla_deviation"})
GATE_ISSUE_CODE = "EVIDENCE_GATE"
_TENDER_QUOTE = re.compile(r"\[标:[^\]\n]*\][^\n|]*")
_QUOTED = re.compile(r"[「『\"“][^」』\"”\n]{0,400}[」』\"”]")
_PERCENT = re.compile(r"\d+(?:\.\d+)?\s*[%％]")
_PLACEHOLDER = re.compile(r"\[(?:表格占位符[^\]\n]*|资质占位符[^\]]*|待人工补充[^\]]*|待商务确认[^\]]*)\]")
# 拍板封板（#8）：证书命中必须具备持证声称语境——声称动词与证书后缀不得同时缺省。
# _CERT_STRONG：强证书名（ISO/CMMI/ITSS/等保/GB-IEC 标准号等）要求动词或后缀至少其一；
# _CERT_GENERIC：「系统集成」等通用工程术语必须动词+后缀同时具备，避免误伤
# 「采用系统集成方案完成数据交换」这类普通工程表述。替换区间仅限无证据的声称短语本身。
_CERT_TOKEN = r"(?:ISO\s?\d{3,6}|CMMI\s?(?:[一二三四五六七八九十123456789]{1,2}\s*级?)?|ITSS(?:\s*[一二三四五六七八九十123456789]{1,2}\s*级?)?|等保\s?(?:[一二三四五六七八九十123456789]{1,2}\s*级?)?|高新技术企业|软件能力成熟度|GB/?T\s?\d{3,6}|IEC\s?\d{3,6})"
_CERT_CLAIM_VERB = r"(?:通过|获得|取得|具备|持有|获证|取证)"
_CERT_SUFFIX = r"(?:认证证书|资质证书|认证|证书|资质|评估|测评|备案)"
# 终修 #2：带后缀与不带后缀模式明确分离，替换区间严格限于「声称动词 + 证书/体系标识
# + 认证/资质后缀」本体——后缀前的过渡字符非贪婪且不超过 12 字，严禁吞噬并列连接词
# 之后的交付动作（如「并每月提交巡检报告」）。
# 后缀前过渡字符不得跨过另一个证书标识；否则「ISO27001 和 ISO9001 认证」会被
# 当成一个替换区间，吞掉其中实际有证据的证书（终修 R26-R28 复核）。
_CERT_GAP = r"(?:(?!" + _CERT_TOKEN + r")[^。；;，,\n]){0,12}?"
_CERT_STRONG = re.compile(
    r"(?:" + _CERT_CLAIM_VERB + r"\s*" + _CERT_TOKEN + _CERT_GAP + _CERT_SUFFIX +
    r"|" + _CERT_TOKEN + _CERT_GAP + _CERT_SUFFIX +
    r"|" + _CERT_CLAIM_VERB + r"\s*" + _CERT_TOKEN + r")"
)
_CERT_GENERIC = re.compile(
    _CERT_CLAIM_VERB + r"[^。；;，,\n]{0,12}?系统集成[^。；;，,\n]{0,12}?" + _CERT_SUFFIX
)


def _level_number(text: str) -> str:
    """资质等级归一（中文/阿拉伯数字一至十 → 1..10）；无法解析返回空串。"""
    blob = re.sub(r"[\s级]", "", str(text or ""))
    if blob.isdigit():
        return str(int(blob))
    table = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
    if blob in table:
        return str(table[blob])
    if len(blob) == 2 and blob[0] == "十" and blob[1] in table:
        return str(10 + table[blob[1]])
    if len(blob) == 2 and blob[1] == "十" and blob[0] in table:
        return str(table[blob[0]] * 10)
    return ""


def _add_cert_token(out: set[str], base: str, level: str = "") -> None:
    normalized = re.sub(r"\s+", "", str(base or "")).upper()
    if not normalized:
        return
    out.add(normalized)
    number = _level_number(level)
    if number:
        # 分级证书同时保留基座与等级令牌：泛称「持有 ITSS」可被「ITSS 三级」佐证，
        # 但「ITSS 一级」绝不能被「ITSS 三级」或无等级证书佐证。
        out.add(normalized + "#L" + number)


def _cert_token_set(text: str) -> set[str]:
    """文本中出现的证书/体系标识规范化集合（去空白并大写，分级资质保留等级）：
    `ISO 27001` 与 `ISO27001` 归一为同一标识；`ITSS一级` 归一为 `ITSS#L1`。"""
    out: set[str] = set()
    blob = str(text or "")
    graded = re.compile(r"(CMMI|ITSS|等保)\s*([一二两三四五六七八九十123456789]{1,2})\s*级?", re.IGNORECASE)
    graded_spans: list[tuple[int, int]] = []
    for match in graded.finditer(blob):
        _add_cert_token(out, match.group(1), match.group(2))
        graded_spans.append(match.span())
    for match in re.finditer(_CERT_TOKEN, blob):
        if any(start <= match.start() and match.end() <= end for start, end in graded_spans):
            continue
        normalized = re.sub(r"\s+", "", match.group(0)).upper()
        embedded = re.fullmatch(r"(CMMI|ITSS|等保)([一二两三四五六七八九十123456789]{1,2})级?", normalized or "", re.IGNORECASE)
        if embedded:
            _add_cert_token(out, embedded.group(1), embedded.group(2))
        elif normalized:
            out.add(normalized)
    # 「系统集成」只有明确资质/证书/等级语境才作为证书令牌，普通工程方案表述不抽取。
    system = re.compile(r"系统集成(?:\s*([一二两三四五六七八九十123456789]{1,2})\s*级?)?(?=\s*(?:资质|证书|认证|评估))")
    for match in system.finditer(blob):
        _add_cert_token(out, "系统集成", match.group(1) or "")
    return out


def _sentences(text: str) -> list[tuple[int, int, str]]:
    out: list[tuple[int, int, str]] = []
    start = 0
    for match in re.finditer(r"[。；;！？!?\n]", str(text or "")):
        out.append((start, match.end(), str(text)[start:match.end()]))
        start = match.end()
    if start < len(str(text or "")):
        out.append((start, len(str(text)), str(text)[start:]))
    return [(s, e, t) for s, e, t in out if t.strip()]


def _protected_spans(text: str) -> list[tuple[int, int]]:
    spans = [m.span() for m in _TENDER_QUOTE.finditer(text)]
    spans += [m.span() for m in _QUOTED.finditer(text)]
    spans.sort()
    return spans


def _in_protected(spans: list[tuple[int, int]], start: int, end: int) -> bool:
    return any(s <= start and end <= e for s, e in spans)


def _file_superseded(record: dict) -> bool:
    """已被新版替代的废止文件（`superseded_by` 非空）——门禁与事实表一律不得再读。"""
    return bool((record or {}).get("superseded_by"))


def evidence_corpus(workflow: dict | None, materials: str = "") -> str:
    """三证据源合并语料：① 招标原文页（剔除已废止文件）② 冻结账本/事实表 ③ 企业已登记档案。
    materials 为门禁入口构造的企业资料视图（矩阵已绑定证据/拟派人员/公司证书产品材料）。"""
    wf = workflow or {}
    parts: list[str] = []
    files = wf.get("files") or {}
    records = files.values() if isinstance(files, dict) else files
    for record in records or []:
        if not isinstance(record, dict) or _file_superseded(record):
            continue
        for page in record.get("pages") or []:
            parts.append(str(page.get("text") if isinstance(page, dict) else page or ""))
    ledger = (wf.get("technical_facts") or {}).get("commitment_ledger") or wf.get("commitment_ledger") or {}
    for entry in (ledger.get("entries") or ledger.get("ledger_entries") or []):
        if isinstance(entry, dict):
            parts.extend(str(entry.get(k) or "") for k in ("frozen_value", "value", "text", "note"))
            baseline = entry.get("tender_baseline") or {}
            if isinstance(baseline, dict):
                parts.append(str(baseline.get("value") or ""))
    for key in ("global_fact_sheet_snapshot", "global_fact_sheet"):
        sheet = wf.get(key)
        if isinstance(sheet, dict):
            for value in sheet.values():
                if isinstance(value, dict):
                    parts.append(str(value.get("value") or ""))
                elif isinstance(value, (str, int, float)):
                    parts.append(str(value))
                elif isinstance(value, list):
                    parts.extend(str(v) for v in value)
    # ③ 企业已登记档案：证书库/产品库元数据与登记材料字段。
    for key in ("enterprise_materials", "project_materials", "company_materials", "materials",
                "materials_corpus", "knowledge_corpus", "library", "certificate_library",
                "registered_products", "product_registry", "staff_registry", "case_registry"):
        value = wf.get(key)
        if not value:
            continue
        if isinstance(value, str):
            parts.append(value)
        else:
            import json as _json
            try:
                parts.append(_json.dumps(value, ensure_ascii=False, default=str))
            except (TypeError, ValueError):
                parts.append(str(value))
    if str(materials or "").strip():
        parts.append(str(materials))
    return "\n".join(parts)


class EvidenceMaterials(str):
    """企业资料视图字符串，附带不参与正文拼接的结构化材料元数据。"""

    def __new__(cls, value: str, material_items: list[dict] | None = None, company_aliases: list[str] | None = None):
        obj = str.__new__(cls, value)
        obj.material_items = list(material_items or [])
        obj.company_aliases = list(company_aliases or [])
        return obj


def enterprise_materials_view(state: Any, project_id: str, workflow: dict | None) -> str:
    """门禁企业资料视图（终修 #4）：在项目与公司权限范围内汇总
    ① 矩阵已绑定证据（requirements.evidence_ids 指向的本公司已确认资料）；
    ② 已登记拟派人员（proposed_staff 指向的资料库人员，含证书行）；
    ③ 适用的公司证书/产品材料（本公司已确认的非历史类资料条目：名称+内容+类型元数据）。
    仅供参考与缺本项目协议的合作方材料复用 library_orchestrator 挂接资格口径一律排除；
    生成、检查、定稿三入口统一构造传入，绝不读写项目外/公司外资料。"""
    parts: list[str] = []
    material_items: list[dict] = []
    library = getattr(state, "library", None) or {}
    project = (getattr(state, "projects", None) or {}).get(project_id)
    company_id = str(getattr(project, "company_id", "") or "")
    deadline = str(getattr(project, "deadline", "") or "") or None
    wf = workflow or {}
    company_aliases: list[str] = []
    try:
        from icg.domain.company_settings import company_display_name
        display_name = company_display_name(state, company_id) if company_id else ""
        if str(display_name or "").strip():
            company_aliases.append(str(display_name).strip())
    except Exception:
        pass
    try:
        from icg.domain.generation_context import evidence_expired
    except Exception:
        def evidence_expired(_item: dict, _deadline: object) -> bool:
            return False
    try:
        from icg.domain.library_orchestrator import unusable_mount_error
    except Exception:
        def unusable_mount_error(_state: object, _project: object, _item: dict) -> tuple[str, str] | None:
            return None

    def usable(item: dict) -> bool:
        """本公司已确认、非历史、未过期且满足正式挂接资格（reference/partner 协议）。"""
        if not isinstance(item, dict) or str(item.get("company_id") or "") != company_id:
            return False
        if str(item.get("status") or "") != "confirmed" or str(item.get("type") or "") == "history":
            return False
        if evidence_expired(item, deadline):
            return False
        if project is not None and unusable_mount_error(state, project, item) is not None:
            return False
        return True

    emitted: set[str] = set()

    def emit(item_id: str, item: dict) -> None:
        key = str(item_id or id(item))
        if key in emitted:
            return
        emitted.add(key)
        holder = str(item.get("holder_name") or item.get("certificate_holder") or item.get("holder") or "").strip()
        material_items.append({
            "id": key,
            "type": str(item.get("type") or ""),
            "source_tier": str(item.get("source_tier") or "own"),
            "partner_entity_id": str(item.get("partner_entity_id") or ""),
            "holder": holder,
            "text": "\n".join(str(piece) for piece in (
                item.get("name") or "", item.get("type") or "", holder, item.get("content") or "",
            ) if str(piece or "").strip()),
        })
        parts.append(material_items[-1]["text"])

    for row in (wf.get("requirements") or {}).values():
        if not isinstance(row, dict):
            continue
        for evidence_id in row.get("evidence_ids") or []:
            item = library.get(evidence_id)
            if isinstance(item, dict) and usable(item):
                emit(str(evidence_id), item)
    for entry in (wf.get("proposed_staff") or []):
        if not isinstance(entry, dict):
            continue
        person_id = str(entry.get("person_id") or "")
        item = library.get(person_id)
        if isinstance(item, dict) and usable(item):
            emit(person_id, item)
    for item_id, item in library.items():
        if usable(item):
            emit(str(item_id), item)
    return EvidenceMaterials("\n".join(parts), material_items, company_aliases=company_aliases)


def _tender_corpus(workflow: dict | None) -> str:
    wf = workflow or {}
    parts: list[str] = []
    files = wf.get("files") or {}
    records = files.values() if isinstance(files, dict) else files
    for record in records or []:
        if not isinstance(record, dict) or _file_superseded(record) or record.get("file_role", "tender") not in ("tender", "tech_spec", "clarification", "addendum"):
            continue
        for page in record.get("pages") or []:
            parts.append(str(page.get("text") if isinstance(page, dict) else page or ""))
    return "\n".join(parts)



def _deviation_cell_roles(text: str) -> list[tuple[int, int, str]]:
    """Recognize deviation-table column roles from headers, preserving body offsets."""
    from icg.domain.deviation_renderer import infer_column_semantic_role
    roles: list[str] = []
    cells_out = []
    offset = 0
    for line in str(text or "").splitlines(keepends=True):
        if "|" not in line:
            roles = []
            offset += len(line)
            continue
        spans = []
        cursor = 0
        for match in re.finditer(r"(?<!\\)\|", line):
            spans.append((cursor, match.start()))
            cursor = match.end()
        spans.append((cursor, len(line.rstrip("\r\n"))))
        if spans and not line[spans[0][0]:spans[0][1]].strip():
            spans.pop(0)
        if spans and not line[spans[-1][0]:spans[-1][1]].strip():
            spans.pop()
        def role_for(header: str) -> str:
            compact = re.sub(r"\s+", "", header)
            if re.search(r"(?:采购|招标)(?:文件)?(?:原文|条文|条款|要求)", compact):
                return "tender_req"
            if re.search(r"(?:我方|供应商)(?:的)?(?:响应|应答)", compact):
                return "bid_response"
            return infer_column_semantic_role(header)
        headers = [role_for(line[a:b].strip()) for a, b in spans]
        if not roles and "tender_req" in headers and "bid_response" in headers:
            roles = headers
        elif roles and len(spans) == len(roles):
            cells_out.extend((offset + a, offset + b, role) for (a, b), role in zip(spans, roles))
        elif roles:
            # malformed row: keep it in the strict scanner rather than exempting the wrong cells
            roles = []
        offset += len(line)
    return cells_out


def _verified_tender_spans(text: str, workflow: dict | None) -> list[tuple[int, int]]:
    """Only a verbatim, traceable active tender excerpt is exempt, never just a header label."""
    def normalized(value: str) -> str:
        return re.sub(r"[\s*|]", "", value).strip("。；;")
    corpus = normalized(_tender_corpus(workflow))
    if not corpus:
        return []
    out = []
    for start, end, role in _deviation_cell_roles(text):
        if role != "tender_req":
            continue
        excerpt = normalized(re.sub(r"\[标:[^\]]*\]", "", text[start:end]))
        if len(excerpt) >= 4 and excerpt in corpus:
            out.append((start, end))
    return out


def _sla_scan_text(text: str, workflow: dict | None) -> str:
    # preserve exact character offsets for diagnostics and leave the table delimiters intact
    chars = list(text)
    for start, end in _verified_tender_spans(text, workflow):
        chars[start:end] = " " * (end - start)
    return "".join(chars)


def _hit_location(text: str, start: int, end: int) -> dict:
    role = next((role for a, b, role in _deviation_cell_roles(text) if a <= start and end <= b), "")
    headings = list(re.finditer(r"(?m)^[ \t]*(?:#{1,6}\s*)?(\d+(?:\.\d+){0,5})[ \t]+\S", text[:start]))
    return {"span": [start, end], "column_role": role, "section_no": headings[-1].group(1) if headings else ""}


# ---------------------------------------------------------------- 各类别检测

def legal_t3_hits(body: str, *, workflow: dict | None = None) -> list[dict]:
    """T3 法律/资金措辞：不在招标原文引文/引号内出现即命中（taxonomy 词表驱动）。"""
    from icg.domain.taxonomy_data import t3_legal_terms
    text = str(body or "")
    verified = _verified_tender_spans(text, workflow)
    # A mere quotation mark or marker is not proof of provenance. An explicit
    # source marker may contain a complete verbatim active tender clause; the
    # marker itself (not adjacent prose) is the only permitted quoted interval.
    corpus = re.sub(r"\s+", "", _tender_corpus(workflow))
    table_cells = [(a, b) for a, b, _ in _deviation_cell_roles(text)]
    for marked in re.finditer(r"\[标:([^\]\n]+)\]", text):
        if _in_protected(table_cells, marked.start(), marked.end()):
            continue
        excerpt = re.sub(r"\s+", "", marked.group(1)).strip("。；;")
        if len(excerpt) >= 8 and excerpt in corpus:
            verified.append(marked.span())
    hits: list[dict] = []
    for term in t3_legal_terms():
        for match in re.finditer(re.escape(term), text):
            if _in_protected(verified, match.start(), match.end()):
                continue
            cell = next((text[a:b].strip() for a, b, _ in _deviation_cell_roles(text) if a <= match.start() and match.end() <= b), "")
            hits.append({"category": "legal_t3", "excerpt": term,
                         "sentence": cell or _statement_span(text, match.start(), match.end()).strip(),
                         **_hit_location(text, match.start(), match.end()),
                         "missing_evidence": "tender_quote",
                         "message": f"T3 越权法律/资金措辞「{term}」：只允许出现在招标原文引用内"})
    return hits


def commitment_percent_hits(body: str, *, workflow: dict | None = None, materials: str = "") -> list[dict]:
    """承诺性/战绩性百分比必须有证据；监控告警阈值上下文明确放行（拍板修正 #2）。"""
    from icg.domain.taxonomy_data import commitment_percent_contexts, monitoring_context_terms
    text = str(body or "")
    corpus = evidence_corpus(workflow, materials)
    corpus_compact = re.sub(r"[\s%％]+", "", corpus)
    monitors = monitoring_context_terms()
    contexts = commitment_percent_contexts()
    hits: list[dict] = []
    for s, e, sentence in _sentences(text):
        if not _PERCENT.search(sentence):
            continue
        # 监控阈值上下文（CPU/内存/阈值/告警…）的百分比是工程写法，放行。
        if any(term in sentence for term in monitors):
            continue
        if not any(term in sentence for term in contexts):
            continue
        for match in _PERCENT.finditer(sentence):
            value = match.group(0)
            compact = re.sub(r"[\s%％]+", "", value)
            if compact and compact in corpus_compact:
                continue
            hits.append({"category": "commitment_percent", "excerpt": value.strip(),
                         "span": [s + match.start(), s + match.end()],
                         "sentence": sentence.strip()[:120],
                         "missing_evidence": "tender_or_ledger",
                         "message": f"承诺性百分比「{value.strip()}」在招标原文/冻结账本/企业档案中无证据"})
    return hits


def _sla_file_corpus(workflow: dict | None) -> str:
    wf = workflow or {}
    parts: list[str] = []
    files = wf.get("files") or {}
    records = files.values() if isinstance(files, dict) else files
    try:
        from icg.domain.technical_fact_sheet import is_scoring_row_text
    except Exception:
        def is_scoring_row_text(_text: str) -> bool:
            return False
    for record in records or []:
        if not isinstance(record, dict) or _file_superseded(record):
            # 已废止（被新版替代）文件严禁再进强约束基准——重冻账本也不得带回已替代条款。
            continue
        if str(record.get("file_role") or "tender") not in ("tender", "clarification", "addendum", "tech_spec"):
            continue
        for page in record.get("pages") or []:
            text = str(page.get("text") if isinstance(page, dict) else page or "")
            # 评分表行/评分加分条件不是强制义务，彻底退出 SLA 基准语料。
            kept = [line for line in text.splitlines() if line.strip() and not is_scoring_row_text(line)]
            parts.append("\n".join(kept))
    return "\n".join(parts)


def _active_ledger_entries(workflow: dict | None) -> list[dict]:
    wf = workflow or {}
    ledger = (wf.get("technical_facts") or {}).get("commitment_ledger") or wf.get("commitment_ledger") or {}
    out: list[dict] = []
    for entry in (ledger.get("entries") or ledger.get("ledger_entries") or []):
        if not isinstance(entry, dict):
            continue
        tier = str(entry.get("tier") or "T1").upper()
        if tier not in ("T0", "T1"):
            continue
        if str(entry.get("decision") or "") == "reject":
            continue
        out.append(entry)
    return out


def sla_baseline_corpus(workflow: dict | None) -> str:
    """强约束 SLA 基准语料（拍板封板 #4）：仅纳入
    ① 生效招标正文义务——招标/补遗/澄清/技术规格书文件页（辅助参考上传的合同模板、
       附件等 role 一律不纳入，避免辅助文件里的增强表述误拦合规正文）；
    ② 已生效/已批准账本承诺——tier 为 T0/T1 且未被拒绝（decision != reject），
       待拍板/已拒绝的 T2 与全部 T3 一律排除。
    比对时由 metric_slots.compare 按适用范围（dimension）与故障严重等级（severity）匹配。"""
    parts = [_sla_file_corpus(workflow)]
    for entry in _active_ledger_entries(workflow):
        parts.extend(str(entry.get(k) or "") for k in ("frozen_value", "value", "text"))
        baseline = entry.get("tender_baseline") or {}
        if isinstance(baseline, dict):
            parts.append(str(baseline.get("value") or ""))
    return "\n".join(parts)


def _slot_from_payload(payload: dict):
    try:
        from icg.domain.metric_slots import Interval, Slot
        value = payload.get("value") or {}
        unit = str(value.get("unit") or "")
        dimension = str(payload.get("dimension") or "")
        if not unit or not dimension:
            return None
        interval = Interval(value.get("low"), value.get("high"), unit, str(value.get("raw") or ""))
        return Slot(
            str(payload.get("kind") or "sla"), dimension, str(payload.get("severity") or "unknown"),
            interval, str(payload.get("raw") or ""), scope=str(payload.get("scope") or ""),
            direction=str(payload.get("direction") or ""),
        )
    except Exception:
        return None


def sla_baseline_slots(workflow: dict | None) -> list:
    """强约束基准的结构化槽位视图。

    新冻结账本优先读取条目内的显式 `metric_slots`（冻结时从完整源句派生，含 severity），
    不再把截断后的 baseline 重新当完整句猜测严重度；旧账本缺元数据时才回退文本解析。
    账本回读（source 反查/quote/baseline/冻结文本）严格套用与 `_sla_file_corpus` 一致的
    评分行/加分项排除：可选加分目标绝不是强制底线，否则合规正文被误阻断。
    """
    from icg.domain.metric_slots import prefer_specific_severity, sla_slots
    try:
        from icg.domain.technical_fact_sheet import is_scoring_row_text
    except Exception:
        def is_scoring_row_text(_text: str) -> bool:
            return False

    def mandatory_only(text: str) -> str:
        kept = [line for line in str(text or "").splitlines() if line.strip() and not is_scoring_row_text(line)]
        return "\n".join(kept)

    def source_slots(entry: dict) -> list:
        requirements = ((workflow or {}).get("requirements") or {})
        out = []
        for rid in entry.get("source_requirement_ids") or []:
            row = requirements.get(str(rid)) if isinstance(requirements, dict) else None
            if not isinstance(row, dict) or row.get("superseded_by") or str(row.get("effective_status") or "") == "superseded":
                continue
            source = row.get("source") or {}
            fragments = []
            for value in (source.get("quote"), row.get("extracted_summary"), row.get("text")):
                text = str(value or "")
                if text and text not in fragments:
                    fragments.append(text)
            for text in fragments:
                out.extend(sla_slots(mandatory_only(text)))
        return prefer_specific_severity(out)

    slots = list(sla_slots(_sla_file_corpus(workflow), source_context=True))
    for entry in _active_ledger_entries(workflow):
        payloads = [item for item in (entry.get("metric_slots") or []) if isinstance(item, dict)]
        explicit_slots = [item for item in (_slot_from_payload(payload) for payload in payloads) if item is not None]
        explicit_slots.extend(source_slots(entry))
        baseline = entry.get("tender_baseline") or {}
        baseline_value = str(baseline.get("value") or "") if isinstance(baseline, dict) else ""
        if explicit_slots:
            slots.extend(explicit_slots)
            # 显式槽位已经代表招标原义务；只有人工/历史冻结值改写了 baseline 时，
            # 才追加解析冻结文本，避免截断片段把严重度重新退化成 general。
            baseline_norm = re.sub(r"\s+", "", baseline_value)
            for text in [str(entry.get(k) or "") for k in ("frozen_value", "value", "text")]:
                if re.sub(r"\s+", "", text) != baseline_norm:
                    slots.extend(sla_slots(mandatory_only(text)))
            continue
        texts = [str(entry.get(k) or "") for k in ("frozen_value", "value", "text")]
        baseline_norm = re.sub(r"\s+", "", baseline_value)
        quote = str(baseline.get("quote") or "") if isinstance(baseline, dict) else ""
        for text in texts:
            if quote and re.sub(r"\s+", "", text) == baseline_norm:
                continue
            slots.extend(sla_slots(mandatory_only(text)))
        # 旧账本没有 metric_slots：baseline.value 往往只是截断片段，优先重读随账本
        # 保存的 source.quote 完整上下文；只有无 quote 的旧数据才退回片段解析。
        slots.extend(sla_slots(mandatory_only(quote or baseline_value)))
    deduped = []
    seen = set()
    for slot in slots:
        key = (slot.kind, slot.dimension, slot.severity, slot.scope, slot.value.low, slot.value.high, slot.value.unit)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(slot)
    return deduped


def sla_deviation_hits(body: str, *, workflow: dict | None = None) -> list[dict]:
    """Compare like-for-like obligations and report unresolved severity separately."""
    from dataclasses import replace
    from icg.domain.metric_slots import compare, memoized_sla_slots
    fact_slots = sla_baseline_slots(workflow)
    if not fact_slots:
        return []
    text = str(body or "")
    masked = _sla_scan_text(text, workflow)
    hits: list[dict] = []
    seen: set[tuple] = set()
    for slot in memoized_sla_slots(masked):
        compatible = [fact for fact in fact_slots if fact.dimension == slot.dimension and fact.value.unit == slot.value.unit]
        quote = slot.quote.strip()
        start = masked.find(quote)
        end = start + len(quote)
        location = _hit_location(text, start, end) if start >= 0 else {}
        sentence = quote
        if start >= 0:
            sentence = next((text[a:b].strip() for a, b, _ in _deviation_cell_roles(text)
                             if a <= start and end <= b), "") or _statement_span(text, start, end).strip()
        actual = {"low": slot.value.low, "high": slot.value.high, "unit": slot.value.unit, "raw": slot.value.raw}
        if slot.severity == "unknown":
            # Recover a unique severity only if this exact source excerpt can be located;
            # a coincidental numeric value alone is not a reliable grade attribution.
            local = re.sub(r"\s+", "", quote).strip("。；;")
            # A bare number plus action is too weak to infer which source grade was meant.
            discriminator = re.sub(r"\d+(?:\.\d+)?|分钟|小时|天|日|之?内|故障|响应|到场|到达|恢复|修复|处理|不超过|时间|时限", "", local)
            candidates = {
                fact.severity for fact in compatible
                if fact.severity not in ("unknown", "general")
                and len(discriminator) >= 3 and local in re.sub(r"\s+", "", fact.quote)
            }
            if len(candidates) == 1:
                slot = replace(slot, severity=next(iter(candidates)))
        matched = False
        ambiguous = []
        for fact in compatible:
            if slot.severity == "unknown" and fact.severity not in ("unknown", "general"):
                ambiguous.append(fact)
                continue
            effective_fact = fact
            # An unqualified source obligation is the fallback for this grade/scope,
            # not a global exception whenever any graded SLA exists. A matching grade
            # can supersede the default only in the scope it actually covers.
            if fact.severity == "unknown" and slot.severity not in ("unknown", "general"):
                if any(
                    item.severity == slot.severity
                    and (not item.scope or item.scope == slot.scope)
                    and (not fact.scope or not item.scope or item.scope == fact.scope)
                    for item in compatible
                ):
                    continue
                effective_fact = replace(fact, severity="general")
            verdict = compare(effective_fact, slot)
            if verdict != "disjoint":
                matched = True
            if verdict != "weaker":
                continue
            key = (slot.dimension, slot.severity, slot.value.low, slot.value.high, quote)
            if key in seen:
                continue
            seen.add(key)
            baseline = {"low": fact.value.low, "high": fact.value.high, "unit": fact.value.unit, "raw": fact.value.raw}
            hits.append({
                "category": "sla_deviation", "excerpt": quote[:200], "sentence": sentence,
                "dimension": slot.dimension, "severity_scope": slot.severity,
                "actual": actual, "baseline": baseline, "source_clause": fact.quote,
                **location,
                "missing_evidence": "tender_or_ledger",
                "message": f"SLA 负偏离：正文「{quote[:80]}」弱于基线「{fact.quote[:80]}」（{slot.dimension}）",
            })
            break
        if ambiguous and not matched:
            # Unknown/truncated grade is a review risk, not a fabricated hard SLA verdict.
            hits.append({
                "category": "sla_severity_unknown", "excerpt": quote[:200], "sentence": sentence,
                "dimension": slot.dimension, "severity_scope": "unknown", "actual": actual,
                "source_clause": "；".join(dict.fromkeys(fact.quote for fact in ambiguous))[:400],
                **location, "missing_evidence": "severity_context",
                "message": f"SLA 待核验：正文「{quote[:80]}」未明确适用故障等级，请核对来源条款。",
            })
    return hits


def _statement_span_bounds(text: str, start: int, end: int) -> tuple[str, int]:
    """命中声明所在的句号/分号/换行边界内文本及其起点；绝不跨句借用主体。"""
    for s, e, piece in _sentences(text):
        if s <= start and end <= e:
            return piece, s
    fallback_start = max(0, start - 80)
    return text[fallback_start:min(len(text), end + 80)], fallback_start


def _statement_span(text: str, start: int, end: int) -> str:
    return _statement_span_bounds(text, start, end)[0]


def _norm_entity(text: str) -> str:
    return re.sub(r"[\s，,。；;：:（）()《》「」『』\"'“”‘’、/|-]+", "", str(text or ""))


def _strip_entity_preposition(text: str) -> str:
    """持证主体前的轻介词不是公司名称的一部分（由/通过/经/受/以 + 全称）。"""
    return re.sub(r"^(?:通过|经过|由|经|受|以)", "", str(text or "").strip())


_SELF_HOLDER_TERMS = frozenset({"我公司", "本公司", "投标人", "我司", "我方"})
_ORG_HOLDER_SUFFIX = re.compile(r"公司|集团|研究院|设计院|事务所|中心|大学|医院|机构|联合体")


def _entity_alias_match(holder: str, aliases: list[str] | set[str]) -> bool:
    normalized = _norm_entity(holder)
    if not normalized:
        return False
    for item in aliases:
        alias = _norm_entity(item)
        if len(alias) < 2:
            continue
        if normalized == alias or (len(alias) >= 4 and normalized.startswith(alias)) or (len(normalized) >= 4 and alias.startswith(normalized)):
            return True
    return False


def _entity_alias_match_as_is_first(holder: str, aliases: list[str] | set[str]) -> bool:
    """先按原样名称匹配；未命中时才把句首轻介词视作语法成分剥离。"""
    if _entity_alias_match(holder, aliases):
        return True
    stripped = _strip_entity_preposition(str(holder or ""))
    return stripped != str(holder or "").strip() and _entity_alias_match(stripped, aliases)


def _external_org_holder(holder: str, company_aliases: list[str] | set[str]) -> bool:
    """own 层条目的显像持有人是外单位组织时才拦截；人员姓名不构成外单位。"""
    normalized = _norm_entity(holder)
    if not normalized or normalized in {_norm_entity(item) for item in _SELF_HOLDER_TERMS}:
        return False
    if not _ORG_HOLDER_SUFFIX.search(normalized):
        return False
    return not _entity_alias_match(normalized, company_aliases)


_COMPANY_LIKE = re.compile(
    r"[一-鿿A-Za-z0-9（）()]{1,40}?(?:有限责任公司|股份有限公司|有限公司|集团公司|集团|公司|研究院|设计院|事务所)"
)


def _company_like_names(statement: str) -> list[str]:
    """句内指名组织主体；泛称「合作方/伙伴公司」与本公司代称不算。"""
    names: list[str] = []
    for match in _COMPANY_LIKE.finditer(str(statement or "")):
        name = _norm_entity(_strip_entity_preposition(match.group(0)))
        if not name or re.search(r"(我公司|本公司|我司|伙伴公司|合作公司)$", name):
            continue
        if name not in names:
            names.append(name)
    return names


def _company_like_subject(statement: str) -> bool:
    return bool(_company_like_names(statement))


_CLAIM_SUBJECT_TERM = re.compile(r"合作方|联合体|分包|伙伴单位|伙伴公司|我公司|本公司|投标人|我司|我方")


def _claim_subject_text(statement: str, claim_offset: int | None = None) -> str:
    """返回紧邻支配当前证书动词的主体；前置「某公司的合作方…」定语不充当持证主体。"""
    text = str(statement or "")
    if claim_offset is None:
        verb = re.search(_CERT_CLAIM_VERB, text)
        if not verb:
            return ""
        prefix = text[:verb.start()]
    else:
        if claim_offset < 0 or re.match(_CERT_CLAIM_VERB, text[claim_offset:]) is None:
            return ""
        prefix = text[:claim_offset]
    clause = re.split(r"[，,；;：:\n]", prefix)[-1].strip()
    if not clause:
        return ""
    candidates: list[tuple[int, int, str]] = []
    for match in _COMPANY_LIKE.finditer(clause):
        name = str(match.group(0) or "").strip()
        if not name or re.search(r"(我公司|本公司|我司|伙伴公司|合作公司)$", name):
            continue
        candidates.append((match.end(), match.start(), name))
    for match in _CLAIM_SUBJECT_TERM.finditer(clause):
        if clause[:match.start()].endswith(("作为", "身为")):
            continue
        candidates.append((match.end(), match.start(), match.group(0)))
    if not candidates:
        return clause
    return max(candidates, key=lambda item: (item[0], item[1]))[2]


def _partner_materials_for(statement: str, items: list[dict], fallback: str, subject_text: str = "") -> str:
    """合作方声明只使用句内明确指向的合作实体材料；多合作方未指名时不得借用全量集合。"""
    partners = [item for item in items if str(item.get("source_tier") or "own") == "partner"]
    if not partners:
        return ""
    normalized_statement = _norm_entity(statement)
    partner_groups: dict[str, list[dict]] = {}
    for item in partners:
        entity_id = str(item.get("partner_entity_id") or "").strip()
        if entity_id:
            group_key = "entity\0" + entity_id
        else:
            group_key = "holder\0" + (_norm_entity(item.get("holder")) or str(item.get("id") or id(item)))
        partner_groups.setdefault(group_key, []).append(item)

    def exact_aliases(group: list[dict]) -> set[str]:
        return {
            alias
            for item in group
            for alias in {
                str(item.get("partner_entity_id") or "").strip(),
                str(item.get("holder") or "").strip(),
            }
            if len(alias) >= 2
        }

    entity_exact_keys: list[str] = []
    holder_exact_keys: list[str] = []
    for key, group in partner_groups.items():
        entity_aliases = {
            str(item.get("partner_entity_id") or "").strip()
            for item in group
            if len(str(item.get("partner_entity_id") or "").strip()) >= 2
        }
        if any(alias in str(statement or "") for alias in entity_aliases):
            entity_exact_keys.append(key)
            continue
        holder_aliases = exact_aliases(group) - entity_aliases
        if any(alias in str(statement or "") for alias in holder_aliases):
            holder_exact_keys.append(key)
    exact_keys = entity_exact_keys or (holder_exact_keys if len(holder_exact_keys) == 1 else [])
    matched: list[dict] = []
    if exact_keys:
        for key in exact_keys:
            matched.extend(partner_groups[key])
    else:
        normalized_hits: dict[str, set[str]] = {}
        alias_keys: dict[str, set[str]] = {}
        for key, group in partner_groups.items():
            aliases = {
                alias
                for item in group
                for alias in {
                    _norm_entity(item.get("partner_entity_id")),
                    _norm_entity(item.get("holder")),
                }
                if len(alias) >= 2
            }
            found = {alias for alias in aliases if alias in normalized_statement}
            if not found:
                continue
            normalized_hits[key] = found
            for alias in found:
                alias_keys.setdefault(alias, set()).add(key)
        if normalized_hits and not any(len(keys) > 1 for keys in alias_keys.values()):
            for key in normalized_hits:
                matched.extend(partner_groups[key])
    if not matched:
        # 只有一名合作实体且声明主体确实泛指「合作方」时，语义上唯一指向该实体。
        explicit_subject = bool(_company_like_names(subject_text)) if subject_text else _company_like_subject(statement)
        return fallback if len(partner_groups) == 1 and not explicit_subject else ""
    return "\n".join(str(item.get("text") or "") for item in matched)


def certification_hits(body: str, *, workflow: dict | None = None, materials: str = "") -> list[dict]:
    """证书/体系认证声明：企业已登记档案无此条目即缺口。
    证据核验按规范化证书/体系标识（`ISO27001`/`ISO 27001` 归一，分级资质保留等级）
    比对资料视图；本公司持证声明只能由本公司材料佐证，合作方材料只佐证合作方持证语境。"""
    text = str(body or "")
    # 证书标识比对只针对企业证据侧（资料视图 + 已登记档案字段）——
    # 招标原文出现的证书名是「要求」而非「持有证据」，不得据此放行。
    wf = workflow or {}
    registry_side = ""
    for key in ("enterprise_materials", "project_materials", "company_materials", "materials",
                "materials_corpus", "library", "certificate_library", "registered_products",
                "product_registry", "staff_registry", "case_registry"):
        value = wf.get(key)
        if not value:
            continue
        if isinstance(value, str):
            registry_side += "\n" + value
        else:
            import json as _json
            try:
                registry_side += "\n" + _json.dumps(value, ensure_ascii=False, default=str)
            except (TypeError, ValueError):
                registry_side += "\n" + str(value)
    material_items = list(getattr(materials, "material_items", []) or [])
    company_aliases = list(getattr(materials, "company_aliases", []) or [])
    if material_items and not company_aliases:
        company_aliases = list(dict.fromkeys(
            str(item.get("holder") or "").strip()
            for item in material_items
            if str(item.get("source_tier") or "own") != "partner" and str(item.get("holder") or "").strip()
        ))
    partner_items: list[dict] = []
    own_items: list[dict] = []
    if material_items:
        for item in material_items:
            tier = str(item.get("source_tier") or "own")
            if tier == "partner":
                partner_items.append(item)
                continue
            holder = str(item.get("holder") or "")
            if not _external_org_holder(holder, company_aliases):
                own_items.append(item)
        own_materials = "\n".join(str(item.get("text") or "") for item in own_items)
        partner_materials = "\n".join(str(item.get("text") or "") for item in partner_items)
        own_side = registry_side + "\n" + own_materials
        partner_side = partner_materials
    else:
        # 手工传入纯字符串资料视图时没有持有人元数据，按既有兼容口径全部视为本公司证据侧。
        own_side = registry_side + "\n" + str(materials or "")
        partner_side = own_side
    spans = _protected_spans(text)
    hits: list[dict] = []
    matches = list(_CERT_STRONG.finditer(text)) + list(_CERT_GENERIC.finditer(text))
    matches.sort(key=lambda m: m.start())
    for match in matches:
        if _in_protected(spans, match.start(), match.end()):
            continue
        phrase = match.group(0).strip()
        compact = re.sub(r"\s+", "", phrase)
        statement, statement_start = _statement_span_bounds(text, match.start(), match.end())
        normalized_statement = _norm_entity(statement)
        own_aliases = {
            alias
            for item in own_items
            for alias in {_norm_entity(item.get("holder"))}
            if alias and len(alias) >= 2 and alias not in {"我公司", "本公司", "投标人", "我司", "我方"}
        }
        own_aliases.update(
            alias for alias in (_norm_entity(item) for item in company_aliases)
            if alias and len(alias) >= 2
        )
        subject_text = _claim_subject_text(statement, match.start() - statement_start)
        subject_scope = subject_text or statement
        normalized_subject_scope = _norm_entity(subject_scope)
        if subject_text:
            named_own = _entity_alias_match_as_is_first(subject_text, own_aliases)
            own_subject = bool(re.search(r"我公司|本公司|投标人|我司", subject_text)) or named_own
            partner_subject = bool(re.search(r"合作方|联合体|分包|伙伴单位|伙伴公司", subject_text))
            company_subject = bool(_company_like_names(subject_text))
        else:
            named_own = any(alias in normalized_statement for alias in own_aliases)
            own_subject = bool(re.search(r"我公司|本公司|投标人|我司", statement)) or named_own
            partner_subject = bool(re.search(r"合作方|联合体|分包|伙伴单位|伙伴公司", statement))
            company_subject = _company_like_subject(statement)
        named_partner = any(
            alias and len(alias) >= 2 and alias in normalized_subject_scope
            for item in partner_items if material_items
            for alias in {_norm_entity(item.get("partner_entity_id")), _norm_entity(item.get("holder"))}
        )
        partner_claim = (partner_subject or named_partner or company_subject) and not own_subject
        if material_items:
            evidence_side = _partner_materials_for(statement, partner_items, partner_side, subject_text) if partner_claim else own_side
        else:
            evidence_side = partner_side if partner_claim else own_side
        evidence_tokens = _cert_token_set(evidence_side)
        evidence_compact = re.sub(r"\s+", "", evidence_side)
        phrase_tokens = _cert_token_set(phrase)
        if phrase_tokens and phrase_tokens <= evidence_tokens:
            continue
        if len(compact) >= 6 and compact[:12] in evidence_compact:
            continue
        hits.append({"category": "certification", "excerpt": phrase[:60],
                     "span": list(match.span()),
                     "missing_evidence": "enterprise_registry",
                     "message": f"资质/认证声明「{phrase[:40]}」未见于企业已登记档案"})
    return hits


def achievement_hits(body: str, *, workflow: dict | None = None, materials: str = "") -> list[dict]:
    """客户名/项目名/年份战绩与案例数量：证据源查无佐证即命中。"""
    from icg.domain.technical_verifier import _achievement_supported, _year_achievement_sentences
    text = str(body or "")
    corpus = evidence_corpus(workflow, materials)
    spans = _protected_spans(text)
    hits: list[dict] = []
    # Bind each qualifying sentence to its own physical occurrence instead
    # of text.find(sentence), which aliases repeated identical claims.
    for match in re.finditer(r"[^。；;\n]+[。；;]?", text):
        raw = match.group()
        sentences = _year_achievement_sentences(raw)
        if not sentences:
            continue
        sentence = sentences[0]
        pos = match.start() + len(raw) - len(raw.lstrip())
        if _achievement_supported(sentence, corpus):
            continue
        if pos >= 0 and _in_protected(spans, pos, pos + len(sentence)):
            continue
        hits.append({"category": "achievement", "excerpt": sentence[:80],
                     "span": [pos, pos + len(sentence)] if pos >= 0 else None,
                     "missing_evidence": "enterprise_registry",
                     "message": "过往战绩/案例表述未在证据源中找到佐证"})
    return hits


def person_name_hits(body: str, *, workflow: dict | None = None, materials: str = "") -> list[dict]:
    """未登记人员姓名：一处原文、一条可独立复核的命中，不跨位置放行。"""
    from icg.domain.personnel_name_guard import unregistered_person_name_occurrences
    text = str(body or "")
    corpus = evidence_corpus(workflow, materials)
    return [{
        "category": "person_name", "excerpt": name,
        "missing_evidence": "enterprise_registry",
        "sentence": _statement_span(text, start, end).strip(),
        **_hit_location(text, start, end),
        "message": f"疑似 AI 占位假人名/未登记人员姓名：{name}出现在人员配置/岗位语境，请人工复核真实人员材料",
    } for name, start, end in unregistered_person_name_occurrences(text, corpus)]


def foreign_stack_hits(body: str, *, workflow: dict | None = None) -> list[dict]:
    """未登记产品/版本由同一技术栈判定源定位到原文出现位置。"""
    from icg.domain.technical_fact_prefill import stack_warning_occurrences
    text = str(body or "")
    return [{
        "category": "foreign_stack", "excerpt": raw[:60],
        "missing_evidence": "enterprise_registry",
        "sentence": _statement_span(text, start, end).strip(),
        **_hit_location(text, start, end),
        "message": ("出现本标未登记技术栈：" if kind == "unknown" else "出现未登记软件版本号：") + display,
    } for kind, display, raw, start, end in stack_warning_occurrences(text, workflow)]


def placeholder_hits(body: str) -> list[dict]:
    """已自愈但未补齐的缺口占位（[资质占位符]/[待人工补充]/[待商务确认]）。"""
    hits = [{"category": "placeholder_gap", "excerpt": m.group(0)[:60],
             "span": list(m.span()), "missing_evidence": "table_completion" if m.group(0).startswith("[表格占位符") else "manual_completion",
             "sentence": _statement_span(str(body or ""), m.start(), m.end()).strip(),
             "message": f"正文遗留缺口占位符 {m.group(0)[:40]}，正式递交稿导出前须补齐"}
            for m in _PLACEHOLDER.finditer(str(body or ""))]
    return hits


def t2_pending_hits(workflow: dict | None) -> list[dict]:
    """未拍板的 T2 增值承诺（正式递交稿导出拦截；内部稿进红线台第 3 类）。"""
    wf = workflow or {}
    ledger = (wf.get("technical_facts") or {}).get("commitment_ledger") or wf.get("commitment_ledger") or {}
    hits: list[dict] = []
    for entry in (ledger.get("entries") or ledger.get("ledger_entries") or []):
        if not isinstance(entry, dict):
            continue
        tier = str(entry.get("tier") or "T1").upper()
        if tier != "T2" or entry.get("approved_by"):
            continue
        key = str(entry.get("entry_id") or entry.get("id") or entry.get("commitment_key") or "")
        hits.append({"category": "commitment_t2_pending", "excerpt": str(entry.get("frozen_value") or "")[:60],
                     "span": None, "entry_id": key,
                     "missing_evidence": "commitment_decision",
                     "message": f"T2 增值承诺「{str(entry.get('frozen_value') or '')[:40]}」未经商务拍板"})
    return hits


# ---------------------------------------------------------------- 执行点

_CATEGORY_HEALERS = {"certification", "achievement", "person_name", "commitment_percent"}


def scan_body(body: str, *, workflow: dict | None = None, materials: str = "") -> list[dict]:
    """单节正文全类别扫描（判定唯一入口；verifier 只消费，不另判）。"""
    text = str(body or "")
    if not text.strip():
        return []
    hits: list[dict] = []
    hits.extend(legal_t3_hits(text, workflow=workflow))
    hits.extend(sla_deviation_hits(text, workflow=workflow))
    hits.extend(commitment_percent_hits(text, workflow=workflow, materials=materials))
    hits.extend(certification_hits(text, workflow=workflow, materials=materials))
    hits.extend(achievement_hits(text, workflow=workflow, materials=materials))
    hits.extend(person_name_hits(text, workflow=workflow, materials=materials))
    hits.extend(foreign_stack_hits(text, workflow=workflow))
    hits.extend(placeholder_hits(text))
    return hits


def run_heal(body: str, *, workflow: dict | None = None,
             task: dict | None = None, materials: str = "") -> tuple[str, dict[str, Any]]:
    """mode="heal"：能自愈的直接改正文，结果随返回报告写 task.evidence_gate。"""
    text = str(body or "")
    report: dict[str, Any] = {"mode": "heal", "hits": [], "healed": [], "gaps": []}
    if not text.strip():
        return text, report
    hits = scan_body(text, workflow=workflow, materials=materials)
    # 重叠消解（拍板封板 #7）：外层整句替换（achievement）包裹内层短区间（认证/百分比）时，
    # 仅保留外层整句区间并丢弃被包含的内层区间；保证待替换区间严格互不重叠后再降序替换。
    healable = [
        hit for hit in hits
        if hit.get("span") and str(hit.get("category") or "") in _CATEGORY_HEALERS
    ]
    resolved: list[dict] = []
    for hit in healable:
        s, e = int(hit["span"][0]), int(hit["span"][1])
        if any(
            int(other["span"][0]) <= s and e <= int(other["span"][1])
            and (int(other["span"][0]), int(other["span"][1])) != (s, e)
            for other in healable
        ):
            hit["action"] = "absorbed"
            continue
        resolved.append(hit)
    final: list[dict] = []
    for hit in sorted(resolved, key=lambda h: -(int(h["span"][1]) - int(h["span"][0]))):
        s, e = int(hit["span"][0]), int(hit["span"][1])
        if any(s < int(kept["span"][1]) and int(kept["span"][0]) < e for kept in final):
            hit["action"] = "absorbed"
            continue
        final.append(hit)
    # 倒序替换保证 span 有效。
    for hit in sorted(final, key=lambda h: (h.get("span") or [0, 0])[0], reverse=True):
        span = hit.get("span")
        category = str(hit.get("category") or "")
        start, end = int(span[0]), int(span[1])
        if category == "certification":
            text = text[:start] + "[资质占位符：类型=证书]" + text[end:]
        elif category == "achievement":
            text = text[:start] + "[待人工补充：真实案例]" + text[end:]
        elif category == "person_name":
            name = str(hit.get("excerpt") or "")
            text = text[:start] + "岗位人员" + text[end:] if name else text
        elif category == "commitment_percent":
            text = text[:start] + "[待人工补充：可用性指标]" + text[end:]
        hit["action"] = "healed"
        report["healed"].append(hit)
    report["hits"] = hits
    report["gaps"] = [h for h in hits if h.get("action") != "healed"]
    return text, report


def hit_key_for(hit: dict, category: str) -> str:
    """每条门禁发现的稳定命中身份（终修 #5）：类别 + 命中位置（或 entry_id）+ 内容指纹。
    同章两节相同摘录的占位/命中按位置区分；待拍板承诺按 entry_id 区分——
    放行其一绝不连带放行其余。"""
    import hashlib
    span = hit.get("span")
    position = str(int(span[0])) if span else ""
    entry = str(hit.get("entry_id") or "")
    fingerprint = hashlib.sha1(str(hit.get("excerpt") or "").encode("utf-8")).hexdigest()[:8]
    return "|".join([str(category or ""), position or entry, fingerprint])


def gate_issue_id(code: str, category: str, chapter_id: str, quote: str, ordinal: int = 0,
                  hit_key: str = "") -> str:
    """Evidence Gate 条目的确定性 id：同一正文重复扫描得到同一 id，可按 id 稳定放行；
    同一位置同类重复命中以 ordinal 去重。读取侧对历史缺 id 条目用同一口径兜底。"""
    import hashlib
    seed = "|".join([str(code or ""), str(category or ""), str(chapter_id or ""), str(quote or "")[:200], str(ordinal), str(hit_key or "")])
    return "gate-" + hashlib.sha1(seed.encode("utf-8")).hexdigest()[:16]


def gate_issues_for_body(body: str, *, workflow: dict | None = None,
                         chapter_id: str = "", section_no: str = "", materials: str = "") -> list[dict]:
    """mode="block" 的单节判定：返回 check_orchestrator 形态的 issue dict（含必填 id）。"""
    issues: list[dict] = []
    ordinals: dict[str, int] = {}
    for hit in scan_body(body, workflow=workflow, materials=materials):
        category = str(hit.get("category") or "")
        severity = "blocker" if category in INTERNAL_HARD_CATEGORIES else "warning"
        quote = str(hit.get("excerpt") or "")[:200]
        seed_key = f"{category}|{quote}"
        ordinal = ordinals.get(seed_key, 0)
        ordinals[seed_key] = ordinal + 1
        hit_key = hit_key_for(hit, category)
        issues.append({
            "id": gate_issue_id(GATE_ISSUE_CODE, category, chapter_id, quote, ordinal, hit_key),
            "code": GATE_ISSUE_CODE,
            "severity": severity,
            "message": str(hit.get("message") or ""),
            "chapter_id": chapter_id or None,
            "details": {
                "gate_category": category,
                "section_no": section_no or str(hit.get("section_no") or ""),
                "quote": str(hit.get("excerpt") or "")[:200],
                **{field: hit[field] for field in (
                    "sentence", "span", "column_role", "actual", "baseline", "source_clause", "dimension", "severity_scope"
                ) if field in hit},
                "hit_key": hit_key,
                "missing_evidence": str(hit.get("missing_evidence") or ""),
            },
        })
    return issues


def gate_issues(workflow: dict | None, *, chapters: list[Any] | None = None,
                materials: str = "") -> list[dict]:
    """全书级 block 判定：逐章正文扫描 + T2 未拍板承诺。"""
    issues: list[dict] = []
    for chapter in chapters or []:
        content = str(getattr(chapter, "content", "") or "")
        chapter_id = str(getattr(chapter, "id", "") or "")
        issues.extend(gate_issues_for_body(content, workflow=workflow, chapter_id=chapter_id, materials=materials))
    for hit in t2_pending_hits(workflow):
        hit_key = hit_key_for(hit, "commitment_t2_pending")
        issues.append({
            "id": gate_issue_id(GATE_ISSUE_CODE, "commitment_t2_pending", "", str(hit.get("excerpt") or "")[:200],
                                hit_key=hit_key),
            "code": GATE_ISSUE_CODE,
            "severity": "warning",
            "message": str(hit.get("message") or ""),
            "details": {"gate_category": "commitment_t2_pending",
                        "quote": str(hit.get("excerpt") or ""),
                        "hit_key": hit_key,
                        "entry_id": str(hit.get("entry_id") or ""),
                        "missing_evidence": "commitment_decision"},
        })
    return issues


def internal_hard_blockers(issues: list[dict]) -> list[dict]:
    """内部评审稿也硬阻断的两类：T3 越权法律措辞 + SLA 负偏离。"""
    out: list[dict] = []
    for issue in issues or []:
        details = issue.get("details") or {}
        if details.get("gate_category") in INTERNAL_HARD_CATEGORIES:
            out.append(issue)
    return out
