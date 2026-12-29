# 为什么有这个文件：从本标招标文件/技术规范书确定性预填技术栈、SLA 与服务模式。
# 它解决什么问题：模型读标首批占位句会锁死事实表，且合同模板中的条件驻场句容易被误当成本项目承诺。
from __future__ import annotations

import re
from typing import Any

# 通用运维技术栈词表；键为规范化名称，值为别名。只用于识别，不含任何项目业务事实。
STACK_VOCAB: dict[str, tuple[str, ...]] = {
    "AIX": ("AIX",), "CentOS": ("CentOS",), "RHEL": ("RHEL", "Red Hat Enterprise Linux"),
    "Linux": ("Linux",), "Windows Server": ("Windows Server",), "麒麟": ("银河麒麟", "麒麟"),
    "统信": ("统信UOS", "统信"), "SUSE": ("SUSE",), "Ubuntu": ("Ubuntu",),
    "Oracle": ("Oracle", "甲骨文"), "DB2": ("DB2",), "MySQL": ("MySQL",),
    "PostgreSQL": ("PostgreSQL",), "SQL Server": ("SQL Server",), "达梦": ("达梦", "DM"),
    "人大金仓": ("人大金仓", "Kingbase"), "OceanBase": ("OceanBase",), "GaussDB": ("GaussDB",),
    "Redis": ("Redis",), "MongoDB": ("MongoDB",),
    "WebSphere": ("WebSphere",), "WebLogic": ("WebLogic",), "Tomcat": ("Tomcat",),
    "JBoss": ("JBoss",), "Nginx": ("Nginx",), "Kafka": ("Kafka",), "RabbitMQ": ("RabbitMQ",),
    "TongWeb": ("TongWeb",), "Apusic": ("Apusic",),
    "IBM Power": ("IBM Power", "IBM小机", "IBM 小机"), "VMware": ("VMware",), "虚拟机": ("虚拟机",),
}

# ISSUE-076 T04：技术栈词表真相源迁移到 taxonomy JSON；Python 常量保留作空配置兜底。
def _load_stack_taxonomy() -> dict:
    import json
    from pathlib import Path
    path = Path(__file__).resolve().parent / "taxonomy" / "stack_taxonomy.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


_STACK_TAXONOMY = _load_stack_taxonomy()
for canonical, aliases in (_STACK_TAXONOMY.get("aliases") or {}).items():
    if isinstance(aliases, list) and aliases:
        STACK_VOCAB[str(canonical)] = tuple(str(item) for item in aliases if str(item).strip())
HYPERNYMS: dict[str, tuple[str, ...]] = {
    str(parent): tuple(str(child) for child in children)
    for parent, children in (_STACK_TAXONOMY.get("hypernyms") or {}).items()
    if isinstance(children, list)
}


_ALIASES: list[tuple[str, str]] = sorted(
    ((alias, canonical) for canonical, aliases in STACK_VOCAB.items() for alias in aliases),
    key=lambda item: len(item[0]), reverse=True,
)
# 中文/字母边界不能用 \b；这里显式排除前导 ASCII 字母数字，允许产品名与版本粘连（DB210.1）。
# 右侧同样要求 ASCII 边界，避免把 DMZ、OracleLinux 这类更长英文词切成技术栈别名。
# 字母版本后缀只对 Oracle 等明确使用该命名法的产品开放，且必须紧贴数字；PostgreSQL/MySQL 不适用。
_LETTER_SUFFIX_PRODUCTS = {"Oracle"}


def _alias_stack_pattern(alias: str, canonical: str) -> re.Pattern:
    version = r"\d+(?:\.\d+)*"
    if canonical in _LETTER_SUFFIX_PRODUCTS:
        version += r"(?:[cCgGiI])?"
    return re.compile(
        r"(?<![A-Za-z0-9])" + re.escape(alias) + r"([ \t]*" + version + r")?(?![A-Za-z0-9])",
        re.IGNORECASE,
    )


_ALIAS_PATTERNS: list[tuple[str, str, re.Pattern]] = [
    (alias, canonical, _alias_stack_pattern(alias, canonical)) for alias, canonical in _ALIASES
]
_CONDITIONAL_CLAUSE = re.compile(r"未要求驻场|不含本条|(?:如|若)(?:需|要求)驻场|(?:适用于|仅限)[^。；]{0,12}标段|视(?:情况|需要)")
_SLA_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:分钟|小时)\s*内?\s*(?:到达|到场|响应|赶到)")
_SLA_SENTENCE_RE = re.compile(
    r"\d+(?:\.\d+)?\s*(?:分钟|小时)\s*内?[^。；]{0,10}(?:到达|到场|响应|赶到|解决|恢复|修复)|"
    r"(?:到达|到场|响应|赶到|解决|恢复|修复)[^。；]{0,10}\d+(?:\.\d+)?\s*(?:分钟|小时)"
)


def _pages(workflow: dict | None) -> list[str]:
    files = (workflow or {}).get("files") or {}
    records = files.values() if isinstance(files, dict) else files
    out: list[str] = []
    for record in records:
        if not isinstance(record, dict) or record.get("file_role") not in ("tender", "tech_spec"):
            continue
        if record.get("superseded_by"):
            # 终修 #1：已废止（被新版替代）文件不再进入事实表预填语料。
            continue
        for page in record.get("pages") or []:
            if isinstance(page, dict):
                text = str(page.get("text") or "")
            else:
                text = str(page or "")
            if text.strip():
                out.append(text)
    return out


def _strip_format_zones(pages: list[str]) -> list[str]:
    """按精确字符区间剔除格式/样表区文本，保留同页区间前后的正常正文（ISSUE-079）。"""
    try:
        from icg.domain.technical_clause_extract import format_zone_offsets
    except Exception:
        return list(pages)
    offsets = format_zone_offsets(pages)
    if not any(offsets):
        return list(pages)
    out: list[str] = []
    for text, ranges in zip(pages, offsets):
        if not ranges:
            out.append(text)
            continue
        pieces: list[str] = []
        cursor = 0
        for start, end in sorted(ranges):
            start = max(0, min(int(start), len(text)))
            end = max(start, min(int(end), len(text)))
            if cursor < start:
                pieces.append(text[cursor:start])
            cursor = max(cursor, end)
        if cursor < len(text):
            pieces.append(text[cursor:])
        out.append("".join(pieces))
    return out


def _file_blobs(workflow: dict | None) -> list[str]:
    """按单文件把连续页文拼接成整段文本（页间补换行）。

    Devin Review 修复6：编号条款常跨页——上一页结尾的 6.2 驻场条款与下一页的
    「（未要求驻场的标段不含本条）」尾注必须落在同一分段，逐页切段会把尾注与主干拆开。
    """
    files = (workflow or {}).get("files") or {}
    records = files.values() if isinstance(files, dict) else files
    out: list[str] = []
    for record in records:
        if not isinstance(record, dict) or record.get("file_role") not in ("tender", "tech_spec"):
            continue
        if record.get("superseded_by"):
            continue
        pieces: list[str] = []
        for page in record.get("pages") or []:
            text = str(page.get("text") if isinstance(page, dict) else page or "")
            if text.strip():
                pieces.append(text.strip("\n"))
        # ISSUE-079：剔除格式/样表区文本——该区域是投标人填写模板，
        # 示例占位数值（样表 SLA/人数/证书）不得成为事实表证据覆盖正式需求事实。
        pieces = [piece for piece in _strip_format_zones(pieces) if piece.strip()]
        if pieces:
            out.append("\n".join(pieces))
    return out


def _canonical_hit(alias: str, version: str) -> tuple[str, str]:
    canonical = next((canon for item, canon in _ALIASES if item.lower() == alias.lower()), alias)
    canonical = STACK_VOCAB.get(canonical, (canonical,))[0] if canonical in STACK_VOCAB else canonical
    for canon, aliases in STACK_VOCAB.items():
        if alias in aliases or alias.lower() in tuple(x.lower() for x in aliases):
            canonical = canon
            break
    clean_version = re.sub(r"\s+", "", version or "")
    if clean_version.lower().endswith(("c", "g", "i")):
        clean_version = clean_version[:-1] + clean_version[-1].lower()
    return canonical, clean_version


def find_stack_term_matches(text: str) -> list[tuple[str, str, int, int]]:
    """返回 `(规范化词, 原文片段, start, end)`；长别名优先并跳过重叠命中。"""
    accepted: list[tuple[str, str, int, int]] = []
    occupied: list[tuple[int, int]] = []
    for alias, _canonical, pattern in _ALIAS_PATTERNS:
        for match in pattern.finditer(str(text or "")):
            start, end = match.span()
            if any(start < used_end and end > used_start for used_start, used_end in occupied):
                continue
            canonical, version = _canonical_hit(alias, match.group(1) or "")
            token = canonical + (" " + version if version else "")
            accepted.append((token, match.group(0), start, end))
            occupied.append((start, end))
    accepted.sort(key=lambda item: item[2])
    return accepted


def find_stack_terms(text: str) -> list[str]:
    """从任意文本识别规范化技术栈词；保留版本号，按首次出现顺序去重。"""
    found: list[str] = []
    for token, _raw, _start, _end in find_stack_term_matches(text):
        if token not in found:
            found.append(token)
    return found


def split_stack_token(token: str) -> tuple[str, str]:
    """把 find_stack_terms 输出拆成规范名与版本；兼容含空格产品名。"""
    text = str(token or "").strip()
    for canonical in sorted(STACK_VOCAB, key=len, reverse=True):
        if text == canonical:
            return canonical, ""
        if text.startswith(canonical + " "):
            return canonical, text[len(canonical):].strip()
    parts = text.split(None, 1)
    return parts[0], (parts[1].strip() if len(parts) > 1 else "")


def registered_stack(workflow: dict | None) -> dict[str, set[str]]:
    """招标原文、事实表技术路线与目标型号中已登记的技术栈及版本集合。"""
    corpus: list[str] = []
    for blob in _file_blobs(workflow):
        corpus.append(blob)
    try:
        from icg.domain.technical_fact_sheet import prompt_fact_sheet_json
        sheet = prompt_fact_sheet_json(workflow) if workflow else {}
        corpus.append(str(sheet.get("tech_route") or ""))
        corpus.extend(str(item or "") for item in sheet.get("target_models") or [])
    except Exception:
        pass
    out: dict[str, set[str]] = {}
    for token in find_stack_terms(chr(10).join(corpus)):
        canonical, version = split_stack_token(token)
        versions = out.setdefault(canonical, set())
        if version:
            versions.add(version.lower())
    return out


def stack_entailed(token: str, registered: dict[str, set[str]]) -> bool:
    """正文技术栈是否被已登记栈蕴涵：自身或登记下位词的上位概括可放行，未登记下位词不放行。"""
    canonical, _version = split_stack_token(token)
    if canonical in registered:
        return True
    children = HYPERNYMS.get(canonical) or ()
    return any(child in registered for child in children)


def unregistered_version(token: str, registered: dict[str, set[str]]) -> bool:
    """同规范技术栈已登记版本，而正文写了集合外版本。"""
    canonical, version = split_stack_token(token)
    if not version or canonical not in registered:
        return False
    versions = {str(item or "").lower() for item in registered.get(canonical) or set() if str(item or "").strip()}
    return bool(versions) and version.lower() not in versions


def stack_warning_occurrences(body: str, workflow: dict | None) -> list[tuple[str, str, str, int, int]]:
    """同一判定源返回 (类别, 展示名, 原文, start, end)，供位置级门禁与聚合核验共享。"""
    registered = registered_stack(workflow)
    occurrences = []
    for token, raw, start, end in find_stack_term_matches(body):
        if not stack_entailed(token, registered):
            occurrences.append(("unknown", token, raw, start, end))
        elif unregistered_version(token, registered):
            canonical, version = split_stack_token(token)
            known = "、".join(sorted(registered.get(canonical) or []))
            occurrences.append(("version", f"{canonical}{version}（已登记{known}）", raw, start, end))
    return occurrences


def extract_tech_stack(workflow: dict | None) -> list[str]:
    tokens: list[str] = []
    for page in _pages(workflow):
        for token in find_stack_terms(page):
            if token not in tokens:
                tokens.append(token)
            if len(tokens) >= 12:
                return tokens
    return tokens


def _sentences(text: str) -> list[str]:
    pieces = re.split(r"(?<=[。；;])|\n+", str(text or ""))
    return [piece.strip() for piece in pieces if piece.strip()]


# ---- ISSUE-069 T01：业务系统介绍结构化抽取 ----
# 系统介绍按标题边界读取（跨页表格不断章）；流量/接口等量化指标全技术需求章扫描。
_INTRO_HEAD = re.compile(r"情况介绍|系统建设内容|运维项目.{0,6}介绍|项目.{0,4}介绍")
_MAJOR_HEAD = re.compile(r"^(?:[一二三四五六七八九十]+[、.．]|\d+\s*[、.．]\s*\S|[（(][一二三四五六七八九十]+[）)])\s*\S")
_SYSTEM_NAME = re.compile(r"[\u4e00-\u9fffA-Za-z0-9]{2,30}(?:系统|平台)")
_GENERIC_SYSTEM_WORDS = frozenset({
    "信息系统", "运维平台", "应用系统", "业务系统", "管理系统", "系统平台", "服务平台",
    "技术平台", "云平台", "大平台", "新系统", "老系统", "本系统", "该系统", "各系统",
})
_TRAFFIC_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:MB|GB|M|G)(?:\s*/\s*月)?")
_INTERFACE_RE = re.compile(r"\d+\s*个(?:以内|以上|以下|左右|及以上|以下)?\s*接口")
_INTRO_MAX_LINES = 150


def _system_names_in(text: str) -> list[str]:
    names: list[str] = []
    for match in _SYSTEM_NAME.finditer(text):
        name = match.group(0)
        if name in _GENERIC_SYSTEM_WORDS or len(name) < 4:
            continue
        # 泛化后缀结尾但无专名前缀的不收（如"的信息系统"）
        if name[:-2] in _GENERIC_SYSTEM_WORDS or len(name[:-2]) < 2:
            continue
        if name not in names:
            names.append(name)
    return names


def extract_business_systems(workflow: dict | None) -> dict[str, object]:
    """抽取业务系统介绍：系统名清单 + 量化指标（流量/接口），供事实表 asset_profile 与 overview 节使用。

    实证（ISSUE-069 重庆中烟）：系统介绍表格横跨第 45-48 页，30MB/月在第 48 页运维任务、
    每年度5个以内接口开发在第 49 页运维内容——量化指标必须全章扫描，不能只看介绍窗口。
    抽不到就留空，严禁编造。
    """
    pages = _pages(workflow)
    systems: list[str] = []
    intro_summary = ""
    quantifiers: list[str] = []
    # 1. 标题边界读取介绍区：从「情况介绍」类标题到下一大标题，上限 150 行。
    collecting = False
    used = 0
    intro_lines: list[str] = []
    for page in pages:
        for raw in page.splitlines():
            line = raw.strip()
            if not line:
                continue
            if not collecting and _INTRO_HEAD.search(line) and len(line) <= 40:
                collecting = True
                continue
            if collecting:
                if used > 0 and _MAJOR_HEAD.match(line) and not _INTRO_HEAD.search(line):
                    collecting = False
                    break
                intro_lines.append(line)
                used += 1
                if used >= _INTRO_MAX_LINES:
                    collecting = False
                    break
        if not collecting and intro_lines:
            break
    intro_text = "\n".join(intro_lines)
    for name in _system_names_in(intro_text):
        if name not in systems:
            systems.append(name)
    # 跨页表格中的系统名（介绍区截断时兜底）：全书含「系统|平台」专名且出现在运维语境行。
    if len(systems) < 2:
        for page in pages:
            for raw in page.splitlines():
                line = raw.strip()
                if "运维" not in line and "监控" not in line and "采集" not in line:
                    continue
                for name in _system_names_in(line):
                    if name not in systems:
                        systems.append(name)
    # 2. 量化指标全章扫描：流量与接口写法兼容中间修饰词（5个以内接口开发）。
    for page in pages:
        for raw in page.splitlines():
            line = raw.strip()
            if not line:
                continue
            for match in _TRAFFIC_RE.finditer(line):
                token = match.group(0)
                if "/" in token and token not in quantifiers:
                    quantifiers.append(token)
            for match in _INTERFACE_RE.finditer(line):
                token = match.group(0)
                if token not in quantifiers:
                    quantifiers.append(token)
            if len(quantifiers) >= 8:
                break
    if intro_lines:
        intro_summary = "\n".join(intro_lines)[:400]
    return {"systems": systems[:12], "intro": intro_summary, "quantifiers": quantifiers[:8]}


# ---- ISSUE-069 T02：条件性驻场条款整条级豁免 ----
# 实证（重庆中烟）：合同 6.2 条跨两段三句，「（未要求驻场的标段不含本条）」尾注在第二段
# 末尾；按句号切分后主干句穿透进事实表。豁免判定必须按编号条款整条回溯，而非逐句。
_WHOLE_CLAUSE_EXEMPTION = re.compile(r"不含本条|不适用本条|未要求驻场")
_CLAUSE_ANCHOR = re.compile(r"(?m)^\s*(\d{1,2}\.\d{1,2})(?=[\s、.．，,])")
# Devin Review 二轮修复1：结构大标题是编号条款的硬边界——跨页续句能力保留，
# 但章/部分/附件/一级大标题出现时必须结束上一条编号条款，豁免作用域绝不延伸进下一章。
_STRUCTURE_BOUNDARY = re.compile(
    r"(?m)^\s*(?:第[一二三四五六七八九十百\d]+章|第[一二三四五六七八九十\d]+部分|附件[一二三四五六七八九十\d]*\s*$)"
)
_SENTENCE_MAX = 240


def split_numbered_clauses(text: str) -> list[tuple[str, str]]:
    """把页文按行首编号条款（6.2 / 10.1）切段，返回 (条号, 段文本) 清单。

    无条号的前导文本归入空条号段；尾注与主干因此同属一条，整条豁免判定才能回溯覆盖
    跨段条款（如 6.2 第一段现场值守 + 第二段末尾豁免尾注）。
    """
    body = str(text or "")
    anchors = list(_CLAUSE_ANCHOR.finditer(body))
    if not anchors:
        return [("", body)] if body.strip() else []
    boundaries = [hit.start() for hit in _STRUCTURE_BOUNDARY.finditer(body)]
    segments: list[tuple[str, str]] = []
    if anchors[0].start() > 0 and body[: anchors[0].start()].strip():
        segments.append(("", body[: anchors[0].start()]))
    for index, anchor in enumerate(anchors):
        end = anchors[index + 1].start() if index + 1 < len(anchors) else len(body)
        # 结构标题边界在段内出现时提前收束：边界及之后内容归入下一段处理。
        cut = next((pos for pos in boundaries if anchor.start() < pos < end), None)
        if cut is not None:
            end = cut
        segments.append((anchor.group(1), body[anchor.start():end]))
        if cut is not None:
            # 边界到下一个编号条款（或文末）之间的文本按无编号段独立处理，
            # 使下一章内容既不并入上一条豁免范围，也不丢失扫描。
            next_anchor = anchors[index + 1].start() if index + 1 < len(anchors) else len(body)
            tail = body[cut:next_anchor]
            if tail.strip():
                segments.append(("", tail))
    return segments


_TRAILER_NOTE = re.compile(r"^[（(][^。；]{0,40}[）)]\s*$")


def _exempted_in_segment(segment: str, numbered: bool) -> list[str]:
    """段内豁免原文片段：编号条款段命中豁免标注即整段豁免；无编号段按尾注回溯——
    括号尾注句（未要求驻场的标段不含本条类）只豁免其修饰的前一主干句，不整段连坐。"""
    if not _WHOLE_CLAUSE_EXEMPTION.search(segment):
        return []
    if numbered:
        return [segment]
    exempted: list[str] = []
    sentences = _sentences(segment)
    for index, sentence in enumerate(sentences):
        if not _WHOLE_CLAUSE_EXEMPTION.search(sentence):
            continue
        if _TRAILER_NOTE.match(sentence) and index > 0:
            exempted.append(sentences[index - 1])
        elif not _TRAILER_NOTE.match(sentence):
            # 豁免标注写在主干句句内（…驻场（未要求驻场的标段不含本条）。）：豁免本句。
            exempted.append(sentence)
    return exempted


def exempted_conditional_segments(workflow: dict | None) -> list[str]:
    """返回全书中被豁免标注（不含本条/不适用本条/未要求驻场）覆盖的条款原文片段。

    供解析层给命中这些片段的条款行打标，目录挂载与偏离表随之排除——招标原文已声明
    该条对本标段不适用，绝不能当成本项目承诺写进技术方案。编号条款整段豁免；
    无编号文本只回溯尾注修饰的单句，颗粒到句，不整页连坐。
    """
    out: list[str] = []
    wf = workflow if isinstance(workflow, dict) else {}
    blobs = _file_blobs(wf)
    corpus = "\n".join(blobs)
    remote_signal = bool(re.search(r"远程(?:服务|支持|运维)|非驻场|无需驻场|不要求驻场", corpus))
    hard_on_site = bool(re.search(
        r"(?:\d+\s*(?:人|名|位)[^。；\n]{0,10}(?:驻场|现场值守))|(?:驻场人数)|(?:驻场|现场值守)[^。；\n]{0,10}\d+\s*(?:人|名|位)",
        corpus,
    ))
    if hard_on_site and not remote_signal:
        return []
    for blob in blobs:
        for clause_no, segment in split_numbered_clauses(blob):
            out.extend(_exempted_in_segment(segment, numbered=bool(clause_no)))
    return out


def extract_service_profile(workflow: dict | None) -> dict[str, Any]:
    """抽取 SLA 与服务模式原文短句；合同模板里的条件排除句只进审计，绝不当承诺。

    ISSUE-069 T02：先按编号条款切段——段内任何位置命中整条豁免标注（不含本条/
    不适用本条/未要求驻场）即整段排除；不再按字符硬截断，收录的必须是完整句。
    """
    wf = workflow if isinstance(workflow, dict) else {}
    audit = wf.setdefault("fact_prefill_audit", {}) if isinstance(wf, dict) else {}
    skipped = audit.setdefault("skipped_conditional", [])
    try:
        from icg.domain.technical_fact_sheet import classify_period_role
    except Exception:
        classify_period_role = lambda _s: ""  # noqa: E731
    sla = ""
    sla_sentences: list[str] = []
    modes: list[str] = []
    period_facts: list[dict[str, str]] = []
    for blob in _file_blobs(wf):
        for clause_no, segment in split_numbered_clauses(blob):
            if clause_no and _WHOLE_CLAUSE_EXEMPTION.search(segment):
                # 整条豁免：从条号开头到下一条号前全部排除，审计保留条号与主干片段。
                head = re.sub(r"\s+", "", segment)[:60]
                item = f"{clause_no} {head}" if clause_no else head
                if item not in skipped and len(skipped) < 8:
                    skipped.append(item)
                continue
            sentences = _sentences(segment)
            # 无编号段逐句判定：句内条件豁免本句；括号尾注句回溯豁免其修饰的前一主干句。
            exempted_idx: set[int] = set()
            for index, sentence in enumerate(sentences):
                if _CONDITIONAL_CLAUSE.search(sentence) or _WHOLE_CLAUSE_EXEMPTION.search(sentence):
                    exempted_idx.add(index)
                    if _TRAILER_NOTE.match(sentence) and index > 0:
                        exempted_idx.add(index - 1)
            for index, sentence in enumerate(sentences):
                if index in exempted_idx:
                    item = sentence[:60]
                    if item not in skipped and len(skipped) < 8 and not _TRAILER_NOTE.match(sentence):
                        skipped.append(item)
                    continue
                if len(sentence) > _SENTENCE_MAX:
                    # 宁缺毋滥：超过上限的长句整体放弃，严禁截出半句注入事实表。
                    continue
                # ISSUE-083 PR-2 §5.1/S12：时间句打 period_type 语义角色——
                # 延保/预案期限/交付时限与服务期分角色，杜绝跨角色误报冲突。
                if re.search(r"(?:\d+|[零一二两三四五六七八九十]+)\s*(?:个工作日|工作日|天|日|周|个月|月|年)", sentence):
                    role = classify_period_role(sentence)
                    if role and len(period_facts) < 24:
                        item = {"text": sentence[:200], "period_type": role, "clause": clause_no}
                        if item not in period_facts:
                            period_facts.append(item)
                if _SLA_SENTENCE_RE.search(sentence) and sentence not in sla_sentences and len(sla_sentences) < 16:
                    sla_sentences.append(sentence)
                if not sla and _SLA_RE.search(sentence):
                    sla = sentence
                mode = ("7×24" in sentence and "远程" in sentence) or "临时现场" in sentence or "驻场" in sentence
                if mode and sentence not in modes and len(modes) < 3:
                    modes.append(sentence)
    return {"sla_response": sla, "sla_sentences": sla_sentences, "service_mode_snippets": "；".join(modes[:3]),
            "period_facts": period_facts}
