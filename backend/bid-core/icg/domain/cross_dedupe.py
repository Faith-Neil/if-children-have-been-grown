# 为什么有这个文件：跨节/跨章段落级去重（ISSUE-083 PR-2 §5.4）。
# 它解决什么问题：同一机制在多节整段复述稀释篇幅；按蓝图归属保留原段、
# 非归属节替换为「相关机制见 X.Y 节」承接句，每次替换留存审计日志。
# 拍板红线：SimHash 相似度 ≥ 0.78 且段落 ≥ 120 字才判重；含 Markdown 表格、
# 独立产品名或专属评分点的段落禁止替换；数值冲突段不去重，交 metric_slots.compare。
from __future__ import annotations

import hashlib
import re
from typing import Any

SIMILARITY_THRESHOLD = 0.78
MIN_PARAGRAPH_CHARS = 120
_REFERENCE_TEMPLATE = "相关机制详见第 {section} 节。"
_LEGACY_REFERENCE_TEMPLATE = "相关机制见 {section} 节。"

_SENTENCE_END = re.compile(r"[。！？!?]")
_TABLE_LINE = re.compile(r"^\s*\|.*\|\s*$", re.M)
_SCORING_MARK = re.compile(r"评分|得分|分值|\d+(?:\.\d+)?\s*分")
_NUMERIC_DENSE = re.compile(r"\d+(?:\.\d+)?\s*(?:分钟|小时|天|日|周|个月|月|年|人|名|次|%|％)")


def _norm(text: str) -> str:
    return re.sub(r"[^一-龥A-Za-z0-9]+", "", str(text or "")).lower()


def _ngrams(text: str, n: int = 5) -> set[int]:
    compact = _norm(text)
    return {hash(compact[i:i + n]) for i in range(max(0, len(compact) - n + 1))}


def _simhash(text: str) -> int:
    vector = [0] * 64
    for gram in _ngrams(text):
        digest = int(hashlib.sha1(str(gram).encode()).hexdigest(), 16)
        for bit in range(64):
            vector[bit] += 1 if (digest >> bit) & 1 else -1
    return sum(1 << bit for bit in range(64) if vector[bit] > 0)


def _similarity(left: int, right: int) -> float:
    return (64 - bin(left ^ right).count("1")) / 64.0


def _paragraphs(body: str) -> list[tuple[int, int, str]]:
    """按空行/结构行切段，返回 [(start, end, text)]（含表格行的段落整段保留）。"""
    out: list[tuple[int, int, str]] = []
    start = 0
    text = str(body or "")
    for match in re.finditer(r"\n{2,}|\Z", text):
        seg = text[start:match.start()]
        if seg.strip():
            out.append((start, match.start(), seg))
        start = match.end()
    return out


def _protected(paragraph: str, *, product_terms: set[str], scoring_point: bool) -> bool:
    """Markdown 表格、独立产品名、专属评分点段落一律不替换。"""
    if _TABLE_LINE.search(paragraph):
        return True
    if scoring_point:
        return True
    if product_terms:
        low = paragraph.lower()
        if any(term and term in low for term in product_terms):
            return True
    return False


def _numeric_conflict_candidate(paragraph: str) -> bool:
    """数值冲突段（同一 SLA 多节写法不同）不去重，交 metric_slots.compare。"""
    return len(_NUMERIC_DENSE.findall(paragraph)) >= 2


def _section_spans(content: str, leaves: list[dict], markers: frozenset) -> dict[str, tuple[int, int]]:
    """按大纲标题行一次性解析每个叶子节在整章正文内的全局 (start, end) 边界。
    start 为标题行结束位置（含换行），end 为下一个目录标题行的起始位置或文末。
    段落去重的替换区间必须落在所属节边界内，严禁在整章文本上子串搜索首个匹配。"""
    from icg.domain.technical_volume import normalize_heading_line
    lines = content.splitlines(keepends=True)
    offsets: list[int] = []
    pos = 0
    for line in lines:
        offsets.append(pos)
        pos += len(line)
    heading_lines: list[tuple[int, str]] = []
    for index, line in enumerate(lines):
        normalized = normalize_heading_line(line)
        if normalized in markers:
            heading_lines.append((index, normalized))
    spans: dict[str, tuple[int, int]] = {}
    for leaf in leaves:
        number = str(leaf.get("number") or "").strip()
        title = str(leaf.get("title") or "").strip()
        marker = normalize_heading_line(f"{number} {title}")
        hit = next((index for index, normalized in heading_lines if normalized == marker), None)
        if hit is None:
            continue
        start = offsets[hit] + len(lines[hit])
        nxt = next((index for index, _ in heading_lines if index > hit), None)
        end = offsets[nxt] if nxt is not None else len(content)
        spans[number] = (start, end)
    return spans


def dedupe_cross_sections(content: str, outline: dict, *, workflow: dict | None = None,
                          now_iso: str = "", editable_sections: set | None = None,
                          ordered_spans: dict[str, tuple[int, int, int]] | None = None) -> tuple[str, list[dict[str, Any]]]:
    """跨节段落去重。返回 (新正文, 审计记录)。

    归属判定：蓝图 owned_themes 覆盖段内关键词的节为归属节；无归属信号时
    按目录顺序先出现的节保留原段，其余节替换为承接句。
    editable_sections 限定本轮允许改写正文的节编号集合；未列出的节仍作为
    只读参考参与归属与相似判定，但其正文绝不替换。None 表示全部可编辑。
    """
    from icg.domain.technical_volume import _leaves, normalize_heading_line, outline_heading_markers, section_body

    markers = outline_heading_markers(outline or {})
    leaves = _leaves(outline or {})
    if len(leaves) < 2:
        return str(content or ""), []

    product_terms: set[str] = set()
    try:
        from icg.domain.taxonomy_data import product_terms_index
        product_terms = {term.lower() for term in product_terms_index() if len(term) >= 2}
    except Exception:
        product_terms = set()

    blueprint = ((workflow or {}).get("document_blueprint") or {}).get("sections") or {}
    if ordered_spans is not None:
        spans = {
            str(leaf.get("number") or "").strip(): ordered_spans[normalize_heading_line(
                f"{leaf.get('number')} {leaf.get('title')}")][1:]
            for leaf in leaves
        }
    else:
        spans = _section_spans(str(content or ""), leaves, markers)
    paragraphs: list[dict[str, Any]] = []
    for order, leaf in enumerate(leaves):
        number = str(leaf.get("number") or "")
        title = str(leaf.get("title") or "")
        span = spans.get(number.strip())
        if span is None:
            continue
        body = str(content or "")[span[0]:span[1]]
        if not body.strip():
            continue
        key = str(leaf.get("task_id") or leaf.get("requirement_id") or number)
        entry = blueprint.get(key) or blueprint.get(number) or {}
        scoring_points = [re.sub(r"\s+", "", str(p or "")) for p in (entry.get("scoring_lines") or []) if str(p or "").strip()]
        theme_words: set[str] = set()
        try:
            from icg.domain.technical_blueprint import THEMES
            for theme in (entry.get("owned_themes") or entry.get("themes") or []):
                theme_words.update(str(w) for w in (THEMES.get(str(theme), {}).get("words") or THEMES.get(str(theme), {}).get("label") or "").split() if w)
                label = str(THEMES.get(str(theme), {}).get("label") or "")
                if label:
                    theme_words.add(label)
        except Exception:
            theme_words = set(str(t) for t in (entry.get("owned_themes") or entry.get("themes") or []))
        for s, e, para in _paragraphs(body):
            text = para.strip()
            if len(_norm(text)) < MIN_PARAGRAPH_CHARS:
                continue
            s += span[0]
            e += span[0]
            scoring_point = any(sp and sp[:20] in _norm(text) for sp in scoring_points) or bool(_SCORING_MARK.search(text))
            theme_hits = sum(1 for word in theme_words if word and word in text)
            paragraphs.append({
                "section": number, "title": title, "order": order, "key": key,
                "task_id": str(leaf.get("task_id") or "").strip(),
                "start": s, "end": e, "text": text, "theme_hits": theme_hits,
                "hash": _simhash(text),
                "protected": _protected(text, product_terms=product_terms, scoring_point=scoring_point),
                "numeric": _numeric_conflict_candidate(text),
            })

    # 相似段落聚类（相似度 ≥0.78 才判重）。
    clusters: list[list[dict]] = []
    for para in paragraphs:
        placed = False
        for cluster in clusters:
            if _similarity(para["hash"], cluster[0]["hash"]) >= SIMILARITY_THRESHOLD:
                cluster.append(para)
                placed = True
                break
        if not placed:
            clusters.append([para])

    audits: list[dict[str, Any]] = []
    for cluster in clusters:
        if len(cluster) < 2:
            continue
        # 数值冲突段不参与去重（交 metric_slots.compare 判冲突）。
        cluster = [item for item in cluster if not item["numeric"]]
        if len(cluster) < 2:
            continue
        # 归属判定：蓝图 owned_themes 命中数最高的节为归属节（单点归属）；
        # 无归属信号时保护段优先，否则按目录顺序先出现者保留。
        owner = max(cluster, key=lambda item: (item["theme_hits"], -item["order"]))
        if owner["theme_hits"] == 0:
            owner = next((item for item in cluster if item["protected"]), None) or min(cluster, key=lambda item: item["order"])
        for item in cluster:
            if item is owner or item["protected"]:
                continue
            if editable_sections is not None and str(item["section"]).strip() not in editable_sections:
                # 只读参考节参与归属与相似判定，但绝不替换其正文。
                continue
            owner_task_id = str(owner.get("task_id") or "").strip()
            if owner_task_id:
                from icg.domain.section_refs import format_section_ref
                reference = _REFERENCE_TEMPLATE.format(section=format_section_ref(owner_task_id))
            else:
                reference = _LEGACY_REFERENCE_TEMPLATE.format(section=owner["section"] or owner["title"])
            fingerprint = hashlib.sha256(_norm(item["text"]).encode("utf-8")).hexdigest()[:16]
            similarity = _similarity(item["hash"], owner["hash"])
            audits.append({
                "action": "cross_dedupe_replace",
                "from_section": item["section"],
                "to_section": owner["section"],
                "fingerprint": fingerprint,
                "replacement": reference,
                "similarity": round(similarity, 4),
                "at": now_iso or "",
                "_span": (item["start"], item["end"]),
            })

    if not audits:
        return str(content or ""), audits

    # 段落区间已是全书全局坐标（限定在所属节边界内解析）；按起始偏移降序应用，
    # 保证前方替换不影响后方区间。未选中/保留节绝不替换。
    replacements: list[tuple[int, int, str]] = []
    for audit in audits:
        span = audit.get("_span")
        if span:
            replacements.append((int(span[0]), int(span[1]), str(audit["replacement"])))
    new_content = str(content or "")
    for start, end, rep in sorted(replacements, key=lambda item: item[0], reverse=True):
        new_content = new_content[:start] + rep + new_content[end:]
    for audit in audits:
        audit.pop("_span", None)
    return new_content, audits
