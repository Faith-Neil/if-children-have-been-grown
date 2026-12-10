# 为什么有这个文件：按角色锚定从招标原文抽取业主（招标人/采购人）、招标代理机构与项目名称。
# 它解决什么问题：公告/前附表同时出现业主与代理机构时，首个非空块胜出的旧逻辑会把代理机构误当业主、
# 把「招标代理服务」误当项目名；这里用角色标签锚定 + 句式锚定 + 打分，通用适配任意行业招标文件。
# 红线：词表只表达角色/语言本体，严禁硬编码任何具体客户、代理机构或项目名。

from __future__ import annotations

import re
from dataclasses import dataclass, field

OWNER_LABELS = ("招标人", "采购人", "发包人", "甲方", "业主单位", "业主", "使用单位", "采购单位", "建设单位", "委托人")
# 长标签先匹配：「招标代理机构」含「招标代理」，「采购代理机构」含「代理机构」。
AGENCY_LABELS = ("招标代理机构", "采购代理机构", "招标代理", "采购代理", "代理机构", "咨询单位", "咨询机构", "受托方", "受托人", "代理人")
PROJECT_LABELS = ("项目名称", "采购项目名称", "招标项目名称", "标段名称", "包名称", "工程名称")
# 表单字段标签绝不能被当作字段值。它们既可能作为邻格表头出现，也可能在空值表中串行。
FORM_FIELD_LABELS = frozenset({
    "项目编号", "采购编号", "招标编号", "项目名称", "采购项目名称", "招标项目名称", "标段名称", "包名称", "包号",
    "预算金额", "最高限价", "采购人", "招标人", "代理机构", "招标代理机构", "采购代理机构",
    "联系人", "联系电话", "地址", "时间", "日期", "开标时间", "条款号", "条款名称", "编列内容",
})

# 强代理特征：命中即高度疑似代理机构（用于模型候选排除与警示）。
AGENCY_STRONG = re.compile(r"招标代理|采购代理|代理(?:有限|股份)?公司|受托")
# 弱代理特征：咨询/项目管理/造价类词——合法业主也可能含这些词（如项目管理办公室），只罚分不排除。
AGENCY_VALUE_HINT = re.compile(r"代理|咨询|造价|受托|项目管理(?:有限|股份)?公司")
PROJECT_VALUE_BAD = re.compile(r"代理服务|服务费|招标代理|咨询服务费|保证金")

# 句式锚定
ENTRUST = re.compile(r"受\s*(.{2,40}?)\s*(?:的)?委托")
PAREN_OWNER = re.compile(r"(.{2,40}?)\s*[（(]\s*(?:招标人|采购人|发包人|业主)\s*[）)]")
PAREN_AGENCY = re.compile(r"(.{2,40}?)\s*[（(]\s*(?:招标代理机构|采购代理机构|代理机构|招标代理)\s*[）)]")
ANNOUNCE_TITLE = re.compile(r"关于\s*(.{2,60}?)\s*(?:的)?(?:公开招标|邀请招标|招标|采购|竞争性磋商|竞争性谈判)")

# 值截断：首个句读/括号/管道或表单字段词之前。
_VALUE_CUT = re.compile(r"[，,。；;（(|｜]|\s{2,}|地址|电话|联系人|邮编|传真|邮箱|网址|盖章|签字")
_FORM_TAIL = re.compile(r"[（(]?(?:盖章|签字|签章)[）)]?\s*$")
# 表格逐格渲染时的结构性填充行：它们不是任何字段的值。
_FORM_FILLER_LINES = frozenset({"条款号", "条款名称", "编列内容", "内容", "说明", "备注", "序号"})

MAX_VALUE_LEN = 60


@dataclass
class IdentityCandidate:
    role: str  # owner / agency / project
    value: str
    page: int
    quote: str
    score: float
    reasons: list[str] = field(default_factory=list)


def _clean_value(raw: str) -> str:
    text = str(raw or "").strip().strip("：: \t")
    cut = _VALUE_CUT.search(text)
    if cut and cut.start() >= 2:
        text = text[:cut.start()]
    text = _FORM_TAIL.sub("", text).strip().strip("：:，,。；; ")
    if len(text) > MAX_VALUE_LEN:
        text = text[:MAX_VALUE_LEN]
    return text


def _viable(value: str) -> bool:
    if not (2 <= len(value) <= MAX_VALUE_LEN):
        return False
    if re.fullmatch(r"[\d\s.、/\-—]+", value):
        return False
    compact = re.sub(r"\s+", "", value).strip("：:")
    if compact in _FORM_FILLER_LINES or compact in FORM_FIELD_LABELS:
        return False
    if any(compact.startswith(label) and compact[len(label):] in ("", "：", ":") for label in FORM_FIELD_LABELS):
        return False
    return bool(re.search(r"[一-鿿A-Za-z]", value))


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


def _label_in_cell(cell: str, labels: tuple[str, ...]) -> str:
    """单元格以标签开头（可带冒号），返回匹配到的最长标签。"""
    compact = re.sub(r"\s+", "", cell)
    for label in labels:  # labels 已按长度降序排列调用方负责
        if compact == label or compact.startswith(label + "：") or compact.startswith(label + ":"):
            return label
    return ""


def _bare_label_in_cell(cell: str, labels: list[str]) -> str:
    """纵向表头专用：只允许裸字段标签（可带末尾冒号/空白），严禁把行内键值当表头。"""
    compact = re.sub(r"\s+", "", str(cell or "")).strip().rstrip("：:")
    for label in labels:
        if compact == label:
            return label
    return ""


def _sort_labels(labels: tuple[str, ...]) -> list[str]:
    return sorted(labels, key=len, reverse=True)


def _scan_label_value(pages: list[str]) -> list[tuple[str, str, str, int, str, bool]]:
    """扫描三种形态的 标签→值。返回 (role_hint_label, value, quote, page, form, row_has_agency_or_fee)。
    role_hint_label 是命中的原始标签，由调用方归类 owner/agency/project。"""
    hits: list[tuple[str, str, str, int, str, bool]] = []
    all_labels = _sort_labels(OWNER_LABELS + AGENCY_LABELS + PROJECT_LABELS)
    value_row_labels = _sort_labels(tuple(set(all_labels) | set(FORM_FIELD_LABELS)))
    for page_no, raw_page in enumerate(pages, start=1):
        lines = [ln.strip() for ln in str(raw_page or "").splitlines()]
        # 形态零：表头行 + 下一行值行的纵向表格。DeepDOC/OCR 常把
        # `| 项目名称 | 项目编号 |` 与真实值拆成两行；不能把邻格标签当值。
        table_rows = [_cells(line) for line in lines]
        for row_idx, cells in enumerate(table_rows[:-1]):
            if not cells:
                continue
            label_positions = [(ci, _bare_label_in_cell(cell, all_labels)) for ci, cell in enumerate(cells)]
            label_positions = [(ci, label) for ci, label in label_positions if label]
            if len(label_positions) < 1:
                continue
            non_header_cells = [
                cell for cell in cells
                if cell.strip()
                and not _bare_label_in_cell(cell, all_labels)
                and re.sub(r"[\s：:]+$", "", re.sub(r"\s+", "", cell)) not in FORM_FIELD_LABELS
                and re.sub(r"[\s：:]+$", "", re.sub(r"\s+", "", cell)) not in _FORM_FILLER_LINES
                and not re.fullmatch(r"\d+(?:\.\d+)*", cell.strip())
            ]
            if non_header_cells:
                continue
            for probe_idx in range(row_idx + 1, min(row_idx + 4, len(table_rows))):
                value_cells = table_rows[probe_idx]
                if not value_cells:
                    if re.fullmatch(r"[|\s:\-]+", lines[probe_idx] or ""):
                        continue
                    break
                if any(_bare_label_in_cell(cell, value_row_labels) for cell in value_cells):
                    break
                if not (1 <= len(value_cells) <= len(cells)):
                    continue
                for ci, label in label_positions:
                    if ci >= len(value_cells):
                        continue
                    value = _clean_value(value_cells[ci])
                    if _viable(value):
                        quote = (lines[row_idx] + " " + lines[probe_idx]).strip()[:200]
                        hits.append((label, value, quote, page_no, "table_transpose", False))
                break
        for idx, line in enumerate(lines):
            row_context = line
            cells = _cells(line)
            if cells:
                # 形态一/二：表格相邻单元格（标签格 + 值格），或单元格内 标签：值。
                for ci, cell in enumerate(cells):
                    label = _label_in_cell(cell, all_labels)
                    if not label:
                        continue
                    value = ""
                    after = re.sub(r"\s+", "", cell)[len(label):].lstrip("：:")
                    if after:
                        value = _clean_value(after)
                    else:
                        for nxt in cells[ci + 1:]:
                            probe = re.sub(r"[\s：:]+$", "", re.sub(r"\s+", "", nxt))
                            if probe in all_labels or probe in FORM_FIELD_LABELS:
                                break
                            if nxt.strip():
                                value = _clean_value(nxt)
                                break
                    if _viable(value):
                        row_flags = any(_label_in_cell(c, _sort_labels(AGENCY_LABELS)) for c in cells if c is not cell) or "服务费" in row_context
                        hits.append((label, value, line.strip()[:200], page_no, "table", row_flags))
                continue
            # 形态三：纯文本 标签：值。
            matched = re.search(r"(?:^|[\s|])(" + "|".join(re.escape(x) for x in all_labels) + r")\s*[:：]\s*(\S.{0,80}?)\s*$", line)
            if matched:
                label, raw_value = matched.group(1), matched.group(2)
                value = _clean_value(raw_value)
                if _viable(value):
                    row_flags = "服务费" in row_context or bool(PAREN_AGENCY.search(line))
                    hits.append((label, value, line.strip()[:200], page_no, "plain", row_flags))
                continue
            # 形态四：一格一行——整行就是标签（可带冒号无值）。表格按单元格逐行渲染时，
            # 标签行与值行之间常隔着结构性填充行（条款号/条款名称/编列内容/序号数字），
            # 向前看最多 4 行取第一个非填充且非角色标签的行为值；先遇到其他角色标签则判无值。
            compact = re.sub(r"[\s：:]+$", "", re.sub(r"\s+", "", line))
            if compact in all_labels and idx + 1 < len(lines):
                value = ""
                value_line = ""
                for lookahead in range(idx + 1, min(idx + 5, len(lines))):
                    probe = lines[lookahead]
                    if not probe:
                        continue
                    probe_compact = re.sub(r"[\s：:]+$", "", re.sub(r"\s+", "", probe))
                    if probe_compact in all_labels:
                        break
                    if probe_compact in _FORM_FILLER_LINES or re.fullmatch(r"\d+(?:\.\d+)*", probe.strip()):
                        continue
                    value = _clean_value(probe)
                    value_line = probe
                    break
                if _viable(value):
                    hits.append((compact, value, (line + " " + value_line).strip()[:200], page_no, "linepair", "服务费" in row_context))
    return hits


def _scan_sentence_anchors(pages: list[str]) -> list[tuple[str, str, int, str]]:
    """句式锚定：返回 (role, value, page, quote)。role ∈ owner/agency。"""
    hits: list[tuple[str, str, int, str]] = []
    for page_no, raw_page in enumerate(pages, start=1):
        for raw in str(raw_page or "").splitlines():
            line = raw.strip()
            if not line:
                continue
            for match in ENTRUST.finditer(line):
                value = _clean_value(match.group(1))
                if _viable(value):
                    hits.append(("owner", value, page_no, line.strip()[:200]))
            for match in PAREN_OWNER.finditer(line):
                value = _clean_value(match.group(1))
                if _viable(value):
                    hits.append(("owner", value, page_no, line.strip()[:200]))
            for match in PAREN_AGENCY.finditer(line):
                value = _clean_value(match.group(1))
                if _viable(value):
                    hits.append(("agency", value, page_no, line.strip()[:200]))
    return hits


def _role_of(label: str) -> str:
    if label in AGENCY_LABELS:
        return "agency"
    if label in PROJECT_LABELS:
        return "project"
    return "owner"


def extract_identity(pages: list[str], *, model_who: list[str] | None = None) -> dict:
    """角色锚定身份抽取。返回 {client_name, project_name, agency_name, client_evidence,
    project_evidence, candidates, warnings}。无标签锚定时宁缺不编（全返回空）。"""
    candidates: list[IdentityCandidate] = []

    for label, value, quote, page_no, form, row_flags in _scan_label_value(pages):
        role = _role_of(label)
        score = 3.0
        reasons = [f"label:{label}"]
        if page_no <= 3:
            score += 1.0
            reasons.append("early_page")
        if form == "plain":
            score += 1.0
            reasons.append("explicit_inline")
        if role == "owner":
            if AGENCY_VALUE_HINT.search(value):
                score -= 5.0
                reasons.append("agency_value_hint_penalty")
            if row_flags:
                score -= 4.0
                reasons.append("agency_row_penalty")
        elif role == "project":
            if PROJECT_VALUE_BAD.search(value):
                score -= 8.0
                reasons.append("project_bad_value_penalty")
        candidates.append(IdentityCandidate(role=role, value=value, page=page_no, quote=quote, score=score, reasons=reasons))

    for role, value, page_no, quote in _scan_sentence_anchors(pages):
        score = 4.0
        reasons = ["sentence_anchor"]
        if role == "owner" and AGENCY_VALUE_HINT.search(value):
            score -= 5.0
            reasons.append("agency_value_hint_penalty")
        candidates.append(IdentityCandidate(role=role, value=value, page=page_no, quote=quote, score=score, reasons=reasons))

    # 同一值多次出现：每次额外出现 +0.5（上限 +2），按角色分别累计。
    for role in ("owner", "agency", "project"):
        counts: dict[str, int] = {}
        role_hits = [c for c in candidates if c.role == role]
        for cand in role_hits:
            counts[cand.value] = counts.get(cand.value, 0) + 1
        seen_once: set[str] = set()
        for cand in role_hits:
            if counts.get(cand.value, 0) > 1:
                extra = min(2.0, 0.5 * (counts[cand.value] - 1))
                if cand.value not in seen_once:
                    cand.score += extra
                    cand.reasons.append("repeated")
                    seen_once.add(cand.value)

    # 先定代理机构，再排除与其同值的业主候选（防止代理被同时当作业主）。
    def best(role: str) -> IdentityCandidate | None:
        pool = [c for c in candidates if c.role == role]
        if not pool:
            return None
        return sorted(pool, key=lambda c: (-c.score, c.page))[0]

    agency = best("agency")

    # 模型 who 候选：按出现频次 +1/次（上限 +2）；命中强代理特征或等于已识别代理一律排除。
    if model_who:
        freq: dict[str, int] = {}
        order: list[str] = []
        for raw in model_who:
            value = _clean_value(raw)
            if not _viable(value):
                continue
            if value not in freq:
                order.append(value)
            freq[value] = freq.get(value, 0) + 1
        for value in order:
            if AGENCY_STRONG.search(value):
                continue
            if agency and value == agency.value:
                continue
            bonus = min(2.0, 1.0 * freq[value])
            existing = [c for c in candidates if c.role == "owner" and c.value == value]
            if existing:
                for cand in existing:
                    cand.score += bonus
                    if "model_who" not in cand.reasons:
                        cand.reasons.append("model_who")
            else:
                candidates.append(IdentityCandidate(
                    role="owner", value=value, page=1, quote=f"model_who:{value}",
                    score=bonus, reasons=["model_who"],
                ))

    owner_pool = [c for c in candidates if c.role == "owner"]
    if agency:
        owner_pool = [c for c in owner_pool if c.value != agency.value]
    owner = sorted(owner_pool, key=lambda c: (-c.score, c.page))[0] if owner_pool else None

    project_pool = [c for c in candidates if c.role == "project" and not PROJECT_VALUE_BAD.search(c.value)]
    project = sorted(project_pool, key=lambda c: (-c.score, c.page))[0] if project_pool else None
    if project is None:
        # 公告标题兜底：「关于 X 的招标/采购公告」。
        for page_no, raw_page in enumerate(pages[:5], start=1):
            for raw in str(raw_page or "").splitlines()[:20]:
                match = ANNOUNCE_TITLE.search(raw.strip())
                if match:
                    value = _clean_value(match.group(1))
                    if _viable(value) and not PROJECT_VALUE_BAD.search(value) and len(value) >= 4:
                        project = IdentityCandidate(role="project", value=value, page=page_no,
                                                    quote=raw.strip()[:200], score=1.5, reasons=["announce_title"])
                        break
            if project is not None:
                break

    result = {
        "client_name": owner.value if owner else "",
        "project_name": project.value if project else "",
        "agency_name": agency.value if agency else "",
        "client_evidence": {"page": owner.page, "quote": owner.quote, "score": owner.score, "reasons": list(owner.reasons)} if owner else {},
        "project_evidence": {"page": project.page, "quote": project.quote, "score": project.score, "reasons": list(project.reasons)} if project else {},
        "candidates": [
            {"role": c.role, "value": c.value, "page": c.page, "score": round(c.score, 2), "reasons": list(c.reasons)}
            for c in sorted(candidates, key=lambda c: (-c.score, c.page))[:30]
        ],
    }
    result["warnings"] = identity_warnings(result["client_name"], result["project_name"], result)
    return result


def identity_warnings(client_name: str, project_name: str, identity: dict) -> list[str]:
    """显性警示：业主疑似代理、项目名疑似代理服务费条目、业主含咨询/项目管理特征时提醒人工复核。
    合法咨询类业主不被误杀：只要业主标签锚定且不等于代理机构，名称保留，仅警示。"""
    warnings: list[str] = []
    client = str(client_name or "").strip()
    project = str(project_name or "").strip()
    agency = str((identity or {}).get("agency_name") or "").strip()
    if client:
        if agency and client == agency:
            warnings.append(f"采购人疑似为招标代理机构：{client}，请核对。")
        elif AGENCY_STRONG.search(client):
            warnings.append(f"采购人疑似为招标代理机构：{client}，请核对。")
        elif re.search(r"咨询|造价|项目管理", client):
            warnings.append(f"采购人名称含咨询/项目管理特征：{client}，请人工复核是否为招标代理机构。")
    if project and PROJECT_VALUE_BAD.search(project):
        warnings.append(f"项目名称疑似为代理服务费条目：{project}，请核对。")
    return warnings
