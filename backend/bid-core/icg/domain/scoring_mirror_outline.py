# 为什么有这个文件：把可写技术评分项直接镜像为确认目录主干（ISSUE-084 PR-2）。
# 它解决什么问题：主题式模型骨架常常与评标办法顺序和评分项名称脱节，评委扫读时找不到得分点；
# 这里先用评分表确定性锁定一级/二级结构，模型只做非评分技术条款归类，骨架本身零幻觉。
from __future__ import annotations

import re
from typing import Any

TOPIC_FALLBACK_REASON = "本项目无细分技术评分表（最低价法或单一综合项），已自动回退主题目录模式"
MANUAL_TOPIC_REASON = "人工选择主题目录模式"
NARRATIVE_MODES = {"narrative", "hybrid"}
TECHNICAL_VOLUMES = {"", "technical"}
_BACKGROUND_HINT = re.compile(r"项目背景|项目理解|项目概况|建设背景|现状|资产范围|服务范围|采购范围|需求范围")
_GENERIC_SIGNAL_WORDS = re.compile(r"要求|服务|方案|条款|项目|工作|内容|进行|提供|相关|管理|实施|安排|措施|保障")


def _signal_text(value: Any) -> str:
    """相似度比较前剥离跨行业通用骨架词，避免仅凭“要求/方案/服务”误判相关。"""
    return _GENERIC_SIGNAL_WORDS.sub("", _clean_text(value))


def _obj_get(value: Any, key: str, default: Any = None) -> Any:
    if isinstance(value, dict):
        return value.get(key, default)
    return getattr(value, key, default)


def _clean_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def normalize_scoring_title(value: Any) -> str:
    """评分项原标题只做确定性规范化：剥离分值括号与带明确分隔符的枚举/序数前缀。

    只剥离完整序数标记（第三章、第1部分）或带分隔符的枚举前缀（三、3.、(3)、（三））；
    无分隔符的业务数字词（三级故障响应、7×24小时响应）原样保留，绝不误伤标题语义。"""
    text = _clean_text(value)
    text = re.sub(r"[（(]\s*(?:满分?\s*)?\d+(?:\.\d+)?\s*分\s*[)）]", "", text)
    text = re.sub(r"\b\d+(?:\.\d+)?\s*分\b", "", text)
    text = re.sub(r"^\s*[(（][0-9一二三四五六七八九十百]+[)）]\s*", "", text)
    text = re.sub(r"^第[0-9一二三四五六七八九十百]+(?:[章节篇项]|部分)[、.．\s]*", "", text)
    text = re.sub(r"^\s*\d+\.(?!\d)\s*", "", text)
    text = re.sub(r"^\s*\d+．(?!\d)\s*", "", text)
    text = re.sub(r"^\s*\d+[、\)）]\s*", "", text)
    text = re.sub(r"^\s*[一二三四五六七八九十百]+[、.．\)）]\s*", "", text)
    text = re.sub(r"\s+", " ", text).strip(" ，,；;：:。")
    return text or _clean_text(value) or "评分响应"


def _pages(workflow: dict) -> list[str]:
    pages: list[str] = []
    files = (workflow or {}).get("files") or {}
    records = files.values() if isinstance(files, dict) else files
    for record in records or []:
        if not isinstance(record, dict) or record.get("superseded_by"):
            continue  # 评分法检测只看当前有效招标文件，旧版废止页不得左右新模式选择。
        for page in record.get("pages") or []:
            pages.append(str(page.get("text") if isinstance(page, dict) else page or ""))
    return pages


def technical_scoring_items(digest: dict) -> list[dict]:
    """按评分表原顺序筛出需要进入技术卷自由写作的评分项。"""
    items: list[dict] = []
    for position, item in enumerate((digest or {}).get("scoring") or []):
        volume = str(_obj_get(item, "volume", "") or "").strip()
        mode = str(_obj_get(item, "response_mode", "") or "narrative").strip()
        if volume not in TECHNICAL_VOLUMES or mode not in NARRATIVE_MODES:
            continue
        copied = dict(item)
        copied["_source_order"] = position
        items.append(copied)
    return items


def _sub_items(group: dict) -> list[dict]:
    """只读取 T01 预冻结的显式 sub_items；points 是得分要点证据，不冒充评分子项层级。"""
    from icg.domain.scoring_table import subitem_required_phrases
    raw = _obj_get(group, "sub_items", []) or []
    out: list[dict] = []
    for index, item in enumerate(raw, start=1):
        if not isinstance(item, dict):
            continue
        copied = dict(item)
        if not copied.get("id"):
            raw_sub_id = str(copied.get("sub_id") or index).strip()
            group_id = str(group.get("id") or "").strip()
            copied["id"] = raw_sub_id if not group_id or raw_sub_id.startswith(group_id) else f"{group_id}.{raw_sub_id}"
        copied.setdefault("title", copied.get("item") or copied.get("text") or copied.get("id"))
        copied["required_phrases"] = subitem_required_phrases(copied) or list(copied.get("required_phrases") or [])
        out.append(copied)
    return out


def select_outline_mode(workflow: dict, requested_mode: str | None = None, *, digest: dict | None = None) -> dict[str, Any]:
    """选择评分镜像或主题目录模式。无细分技术评分表时优雅回退并给出用户可读原因。

    否决权只交给「明确标注」的单一来源/最低价评审法（勾选标记形态）；「技术部分：70%
    价格部分：30%」类百分比总述启发式不得压盖已成功解析的多条技术评分明细行——
    裸数字分值表同样是有细分评分表，镜像照常启用。"""
    from icg.domain.scoring_table import non_detailed_scoring_method
    from icg.domain.technical_digest import build_digest

    digest = digest if digest is not None else ((workflow or {}).get("tender_digest") or build_digest(workflow))
    from icg.domain.requirement_mirror_outline import active_anchors
    anchors = active_anchors(digest)
    scoring = technical_scoring_items(digest)
    pages = _pages(workflow)
    try:
        non_detailed = bool(non_detailed_scoring_method(pages))
    except Exception:
        non_detailed = False
    try:
        from icg.domain.scoring_table import _NON_COMPREHENSIVE_METHOD
        corpus = "\n".join(str(page or "") for page in pages)
        explicit_non_comprehensive = bool(_NON_COMPREHENSIVE_METHOD.search(corpus))
    except Exception:
        explicit_non_comprehensive = non_detailed
    # 纯权重/光秃分值行没有评审细则，不是可镜像对象；只有带细则文本或内嵌子项的
    # 技术评分行才计入镜像可行性，防止「评分因素 | 权重」汇总表误启评分镜像。
    detailed_rows = [
        item for item in scoring
        if str(item.get("criteria") or "").strip() or len(_sub_items(item)) >= 2
    ]
    detailed = len(detailed_rows) >= 2 or bool(
        len(detailed_rows) == 1 and len(_sub_items(detailed_rows[0])) >= 2
    )
    requested = str(requested_mode or "").strip() or None
    explicit_list = any(anchor.get("kind") == "explicit_requirement" for anchor in anchors)
    lock_anchors = bool(anchors) and ((detailed and not explicit_non_comprehensive) or explicit_list)
    if lock_anchors and detailed and not explicit_non_comprehensive:
        mode, reason = "scoring_mirror", "评分顺序为主干，显性需求原文清单为第二锚点"
    elif explicit_list:
        mode, reason = "topic", "无细分技术评分项，按已核对的显性需求原文顺序镜像"
    elif requested == "topic":
        mode, reason = "topic", MANUAL_TOPIC_REASON
    elif requested in (None, "scoring_mirror") and detailed and not explicit_non_comprehensive:
        mode, reason = "scoring_mirror", ""
    else:
        mode, reason = "topic", TOPIC_FALLBACK_REASON
    return {
        "outline_mode": mode,
        "requirement_mirror": lock_anchors,
        "unresolved_anchor_ids": [anchor["id"] for anchor in anchors if anchor.get("status") != "verified"],
        "outline_mode_reason": reason,
        "tech_scoring": scoring,
        "tech_scoring_count": len(scoring),
        "detailed_scoring": detailed,
        "non_detailed_scoring_method": non_detailed,
        "explicit_non_comprehensive_method": explicit_non_comprehensive,
    }


def _positive_score(value: Any) -> float:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0 else 0.0


def _group_score(group: dict) -> float:
    direct = _positive_score(group.get("score"))
    if direct:
        return direct
    return sum(_positive_score(item.get("score")) for item in _sub_items(group))


def _score_percent(score: Any, total_score: float) -> float | None:
    if not isinstance(score, (int, float)) or isinstance(score, bool) or score <= 0 or total_score <= 0:
        return None
    return round(float(score) * 100.0 / total_score, 2)


def _dedupe_title(title: str, used: set[str]) -> str:
    base = title.strip() or "评分响应"
    candidate = base
    suffix = 2
    while candidate in used:
        candidate = f"{base}（{suffix}）"
        suffix += 1
    used.add(candidate)
    return candidate


def _refs_from_sub_item(sub: dict) -> list[str]:
    refs: list[str] = []
    for key in ("refs", "digest_refs", "point_ids", "scoring_point_ids"):
        values = sub.get(key) or []
        if isinstance(values, str):
            values = [values]
        for value in values:
            ref = re.sub(r"\s", "", str(value or "").upper())
            if ref and ref not in refs:
                refs.append(ref)
    single = re.sub(r"\s", "", str(sub.get("point_id") or "").upper())
    if single and single not in refs:
        refs.append(single)
    return refs


def _cross_reference_ids(value: Any) -> list[str]:
    refs: list[str] = []
    for item in value or []:
        if isinstance(item, dict):
            raw = item.get("ref") or item.get("digest_id") or item.get("id") or item.get("target") or item.get("to")
        else:
            raw = item
        ref = re.sub(r"\s", "", str(raw or "").upper())
        if re.fullmatch(r"T-\d+", ref) and ref not in refs:
            refs.append(ref)
    return refs


def _form_rows(workflow: dict) -> list[dict]:
    rows = list((workflow or {}).get("form_requirements") or [])
    if rows:
        return [row for row in rows if isinstance(row, dict)]
    nested = (workflow or {}).get("form_template_extract") or {}
    if isinstance(nested, dict):
        return [row for row in (nested.get("form_requirements") or []) if isinstance(row, dict)]
    return []


def _remember_packaging_form(workflow: dict, form: dict) -> None:
    template_id = str(form.get("template_id") or form.get("id") or "")
    title = str(form.get("title") or template_id or "形式要求")
    checklist = workflow.setdefault("form_compliance_checklist", [])
    if not isinstance(checklist, list):
        workflow["form_compliance_checklist"] = checklist = []
    if any(str(item.get("template_id") or "") == template_id for item in checklist if isinstance(item, dict)):
        return
    checklist.append({
        "template_id": template_id,
        "title": title,
        "genre": str(form.get("genre") or ""),
        "target_volume": str(form.get("target_volume") or ""),
        "placement": str(form.get("placement") or ""),
        "reason": "商务卷或线下封装文书，不进入技术分册正文目录",
    })


def _matches_scoring(form: dict, group: dict, leaf_specs: list[dict]) -> bool:
    """评分备注桥接既可能存 S 编号，也可能存 `_linked_scoring_keys` 中的评分项原词。"""
    linked = {
        str(value or "") for key in ("linked_scoring_ids", "_linked_scoring_keys")
        for value in (form.get(key) or []) if str(value or "")
    }
    if not linked:
        return False
    ids = {str(group.get("id") or "")}
    ids.update(str(spec.get("scoring_item_id") or "") for spec in leaf_specs)
    if linked & ids:
        return True
    names = {
        normalize_scoring_title(group.get("item") or ""),
        _clean_text(group.get("item") or ""),
        *(normalize_scoring_title(spec.get("title") or "") for spec in leaf_specs),
    }
    normalized_linked = {normalize_scoring_title(value) for value in linked}
    return bool(normalized_linked & {name for name in names if name})


def _deviation_first(form: dict) -> bool:
    blob = " ".join(str(part or "") for part in (
        form.get("format_order"), form.get("position"), form.get("order_hint"),
        (form.get("fill_rules") or {}).get("format_order") if isinstance(form.get("fill_rules"), dict) else "",
    ))
    return bool(re.search(r"首章|卷首|最前|第一|first|front", blob, re.IGNORECASE))


def _numbered(nodes: list[dict]) -> list[dict]:
    counters = [0, 0, 0, 0]
    out = [dict(node) for node in nodes]
    for position, node in enumerate(out):
        level = int(node.get("level") or 1)
        counters[level - 1] += 1
        for deeper in range(level, 4):
            counters[deeper] = 0
        node["number"] = ".".join(str(value) for value in counters[:level])
        node["leaf"] = position + 1 >= len(out) or int(out[position + 1].get("level") or 1) <= level
    return out


def _merge_mounts(base: dict[str, list[str]], extra: dict[str, list[str]]) -> dict[str, list[str]]:
    used = {ref for refs in base.values() for ref in refs}
    merged = {node: list(refs) for node, refs in base.items()}
    for node, refs in (extra or {}).items():
        bucket = merged.setdefault(node, [])
        for ref in refs or []:
            if ref in used or ref in bucket:
                continue
            bucket.append(ref)
            used.add(ref)
    return merged


def _independent_tech_refs(digest: dict, scoring: list[dict], leaf_specs_by_group: dict[str, list[dict]]) -> tuple[list[str], list[str]]:
    """识别与所有评分叶零词面信号的独立技术条款。

    只把「完全无重叠」的条款预置为独立章；有任何相似信号的条款仍交给模型/自动挂载，
    避免用脆弱词表把语义相关条款误拆出评分主干。返回 (前置背景范围 refs, 后置保障 refs)。
    """
    from icg.domain.outline_auto_mount import dice

    contexts: list[str] = []
    for group in scoring:
        group_text = " ".join([
            str(group.get("item") or ""),
            *(str(point.get("text") or point.get("quote") or "") for point in (group.get("points") or [])),
        ])
        for spec in leaf_specs_by_group.get(str(group.get("id") or "")) or []:
            contexts.append(_signal_text(str(spec.get("title") or "") + " " + group_text))
    explicit: set[str] = set()
    for group in scoring:
        explicit.update(_cross_reference_ids(group.get("cross_references")))
    background: list[str] = []
    guarantee: list[str] = []
    for item in digest.get("tech") or []:
        ref = str(item.get("id") or "")
        text = _clean_text(item.get("text") or item.get("quote") or "")
        if not ref or not text or ref in explicit:
            continue
        signal = _signal_text(text)
        if not signal:
            continue
        best = max((dice(signal, context) for context in contexts if context), default=0.0)
        if best > 0.0:
            continue
        if _BACKGROUND_HINT.search(text):
            background.append(ref)
        else:
            guarantee.append(ref)
    if len(background) < 2:
        guarantee = background + guarantee
        background = []
    return background, guarantee


def _model_tech_mounts(workflow: dict, digest: dict, skeleton: list[dict], model: Any, *, exclude_refs: set[str] | None = None) -> tuple[dict[str, list[str]], dict[str, Any] | None]:
    """模型只做 T-xx → 已锁定镜像叶子的归类；评分 S 编号不进模型输入。"""
    excluded = set(exclude_refs or set())
    tech_items = [item for item in (digest.get("tech") or []) if str(item.get("id") or "") not in excluded]
    if model is None or not any(item.get("id") for item in tech_items):
        return {}, None
    try:
        from icg.domain.technical_digest import digest_index
        from icg.domain.technical_digest_outline import _stage_mount
        tech_digest = {**digest, "scoring": [], "tech": tech_items}
        return _stage_mount(workflow, tech_digest, model, skeleton, digest_index(tech_digest),
                            discrete_share_cap=True, fit_capacity=True)
    except Exception as exc:
        from icg.domain.technical_digest_outline import _error_detail
        return {}, {"stage": "mount", **_error_detail(exc)}


def build_scoring_mirror_tree(workflow: dict, digest: dict, model: Any = None) -> dict[str, Any]:
    """按评分表原顺序生成镜像树，并返回与主题模式一致的 tasks/headings/validation。"""
    from icg.domain.technical_digest import digest_index
    from icg.domain.technical_digest_outline import build_from_mounts, narrative_digest
    from icg.domain.outline_auto_mount import dice

    digest = narrative_digest(workflow, digest)
    scoring = technical_scoring_items(digest)
    if not scoring:
        raise ValueError("scoring mirror requires technical narrative scoring items")
    index = digest_index(digest)
    total_score = sum(_group_score(item) for item in scoring)

    nodes: list[dict] = []
    mounts: dict[str, list[str]] = {}
    leaf_specs_by_group: dict[str, list[dict]] = {}
    used_titles: set[str] = set()

    def add_node(level: int, title: str, **meta: Any) -> dict:
        node = {"level": level, "title": _dedupe_title(title, used_titles)}
        for key, value in meta.items():
            if value not in (None, "", [], {}):
                node[key] = value
        nodes.append(node)
        return node

    for group in scoring:
        group_id = str(group.get("id") or "")
        parent_title = normalize_scoring_title(group.get("item") or group_id)
        add_node(
            1, parent_title,
            scoring_item_id=group_id,
            score_weight=_score_percent(_group_score(group), total_score),
            required_phrases=list(group.get("required_phrases") or []),
            grading_rubric=dict(group.get("grading_rubric") or {}) if isinstance(group.get("grading_rubric"), dict) else group.get("grading_rubric") or "",
        )
        subs = _sub_items(group)
        leaf_specs: list[dict] = []
        if len(subs) >= 2:
            for position, sub in enumerate(subs):
                sub_id = str(sub.get("id") or sub.get("sub_id") or f"{group_id}.{position + 1}")
                sub_score = sub.get("score")
                spec = {
                    "scoring_item_id": sub_id,
                    "mirror_key": f"{group_id}::{position}",
                    "title": normalize_scoring_title(sub.get("title") or sub.get("item") or sub.get("text") or sub_id),
                    "refs": _refs_from_sub_item(sub),
                    "sub": sub,
                    "score": sub_score,
                    "required_phrases": list(sub.get("required_phrases") or []),
                    "grading_rubric": sub.get("grading_rubric") if sub.get("grading_rubric") not in (None, "") else group.get("grading_rubric"),
                }
                leaf_specs.append(spec)
        else:
            # 没有明确子项时创建结构化执行叶。标题采用评分项语境下的通用执行语义，
            # 不引入任何行业硬编码；父章只承载层级，不直接挂任务。
            spec = {
                "scoring_item_id": group_id,
                "mirror_key": f"{group_id}::0",
                "title": parent_title + "实施安排",
                "refs": [str(point.get("id") or "") for point in (group.get("points") or []) if point.get("id")] or [group_id],
                "sub": {},
                "score": _group_score(group),
                "required_phrases": list(group.get("required_phrases") or []),
                "grading_rubric": group.get("grading_rubric"),
            }
            leaf_specs.append(spec)
        # 无显式映射且子项与得分要点数量一致时，按原顺序一一对应（T01 拆分保序契约）。
        point_ids = [str(point.get("id") or "") for point in (group.get("points") or [])]
        if len(leaf_specs) > 1 and len(point_ids) == len(leaf_specs):
            for spec, point_id in zip(leaf_specs, point_ids):
                if not spec["refs"] and point_id:
                    spec["refs"] = [point_id]
        # Pin every actual score point to its own scoring parent's hierarchy.
        # Explicit source mappings win. An unmatched point cannot be pronounced
        # covered merely because the parent title exists: choose the best source
        # title/criteria match within this same score (stable order on ties).
        assigned = {ref for spec in leaf_specs for ref in spec["refs"]}
        available_points = {str(point.get("id") or ""): point for point in group.get("points") or []}
        if group_id in assigned:
            assigned.update(available_points)
        for point_id, point in available_points.items():
            if not point_id or point_id in assigned:
                continue
            best = max(leaf_specs, key=lambda spec: dice(
                str(point.get("text") or point.get("quote") or ""),
                str(spec.get("title") or "") + " " + str((spec.get("sub") or {}).get("criteria") or ""),
            ))
            best["refs"].append(point_id)

        for spec in leaf_specs:
            leaf = add_node(
                2, spec["title"],
                rendering_genre="narrative",
                scoring_item_id=spec["scoring_item_id"],
                score_weight=_score_percent(spec.get("score"), total_score),
                required_phrases=spec.get("required_phrases") or [],
                grading_rubric=spec.get("grading_rubric") or "",
                mirror_key=spec["mirror_key"],
            )
        leaf_specs_by_group[group_id] = leaf_specs

    # Explicit functional anchors may not be flattened into score execution
    # text. Source-verified cross references take precedence; absent explicit
    # references, only an unambiguous exact source title establishes a score
    # association. Other source anchors retain their own visible chapter.
    from icg.domain.requirement_mirror_outline import (active_anchors, source_nodes, anchored_mounts, attach_audit, anchor_title,
                                                       is_numbered_prose, source_title_overlap)
    anchors = active_anchors(digest)
    anchor_refs = {ref for anchor in anchors for ref in anchor.get("refs") or []}
    independent_anchor_nodes: list[dict] = []
    if anchors:
        root_anchors = [anchor for anchor in anchors
                        if not anchor.get("parent_id") or anchor.get("parent_id") not in {a["id"] for a in anchors}]
        groups_for_anchor: dict[str, str] = {}
        secondaries: dict[str, list[str]] = {}
        alias_nodes: dict[str, dict] = {}
        child_parents = {str(anchor.get("parent_id") or "") for anchor in anchors}
        for anchor in root_anchors:
            aid = anchor["id"]
            refs = set(anchor["refs"])
            # Include all descendant refs so a parent grouping title cannot hide
            # explicit cross-reference evidence on a physical child row.
            frontier = [aid]
            seen_parents = set()
            while frontier:
                parent = frontier.pop()
                if parent in seen_parents:
                    continue
                seen_parents.add(parent)
                for child in anchors:
                    if child.get("parent_id") == parent and child["id"] != aid:
                        refs.update(child["refs"])
                        if child["id"] not in frontier:
                            frontier.append(child["id"])
            explicit = [str(g.get("id") or "") for g in scoring
                        if refs.intersection(_cross_reference_ids(g.get("cross_references")))]
            title = anchor_title(anchor)
            textual = [str(g.get("id") or "") for g in scoring
                       if len(title) >= 4 and title in " ".join([
                           normalize_scoring_title(g.get("item")), str(g.get("criteria") or ""),
                           *(str(spec.get("title") or "") for spec in leaf_specs_by_group.get(str(g.get("id") or "")) or [])
                       ])]
            # A verified explicit many-to-many association gets a single primary
            # (first physical score), others recorded as secondary references.
            matches = explicit or (textual if len(textual) == 1 else [])
            if is_numbered_prose(anchor) and aid not in child_parents and anchor.get("kind") == "explicit_requirement":
                # Long numbered prose can be expressed by a related explicit
                # scoring leaf; no free-form lexical fallback on named anchors.
                candidates = [(source_title_overlap(anchor, node["title"]), node)
                              for node in nodes if node.get("mirror_key")]
                best_strength = max((strength for strength, _ in candidates), default=0)
                best = [node for strength, node in candidates if strength == best_strength and strength >= 2]
                if len(best) == 1 and not best[0].get("requirement_anchor_id"):
                    target = best[0]
                    group_id = str(target.get("mirror_key") or "").split("::", 1)[0]
                    if not matches or group_id == matches[0]:
                        alias_nodes[aid] = target
                        target.update(requirement_anchor_id=aid, requirement_anchor_root=True,
                                      requirement_anchor_binding_title=target["title"], anchor_refs=anchor["refs"])
                        if len(matches) > 1:
                            target["secondary_scoring_item_ids"] = matches[1:]
                        continue
            if matches and anchor.get("kind") != "independent_obligation":
                groups_for_anchor[aid] = matches[0]
                if len(matches) > 1:
                    secondaries[aid] = matches[1:]
        if any(anchor.get("status") != "verified" for anchor in anchors):
            workflow["scoring_mirror_mount_fallback"] = {"stage": "anchors", "unresolved_anchor_ids": [
                anchor["id"] for anchor in anchors if anchor.get("status") != "verified"]}
            return {"tasks": [], "headings": [], "validation": {"passed": False, "issues": ["显性原文锚点待核验"]}}
        subtrees, errors = source_nodes([anchor for anchor in anchors if anchor["id"] not in alias_nodes],
                                        levels={aid: 2 for aid in groups_for_anchor}, used_titles=used_titles)
        if errors:
            workflow["scoring_mirror_mount_fallback"] = {"stage": "anchors", "unresolved_anchor_ids": errors}
            return {"tasks": [], "headings": [], "validation": {"passed": False, "issues": ["显性原文锚点待核验"]}}
        insert_for_group: dict[str, list[dict]] = {}
        for aid, subtree in subtrees.items():
            group_id = groups_for_anchor.get(aid)
            if group_id:
                for node in subtree:
                    # Association is structural; no fabricated sub-score.
                    node["scoring_item_id"] = group_id
                    if secondaries.get(aid):
                        node["secondary_scoring_item_ids"] = secondaries[aid]
                insert_for_group.setdefault(group_id, []).extend(subtree)
            else:
                independent_anchor_nodes.extend(subtree)
        expanded_nodes = []
        current_group = ""
        for position, node in enumerate(nodes):
            if node["level"] == 1:
                current_group = str(node.get("scoring_item_id") or "")
            expanded_nodes.append(node)
            if position == len(nodes) - 1 or nodes[position + 1]["level"] == 1:
                expanded_nodes.extend(insert_for_group.get(current_group, []))
        nodes = expanded_nodes

    # 与全部评分叶完全零词面信号的强制技术条款不挤压评分主干：背景/资产范围类前置
    # 项目理解章，其余收束为评分章后的独立技术保障章。存在任一相似信号的条款仍走模型/自动挂载。
    background_refs, guarantee_refs = _independent_tech_refs(digest, scoring, leaf_specs_by_group)
    background_refs = [ref for ref in background_refs if ref not in anchor_refs]
    guarantee_refs = [ref for ref in guarantee_refs if ref not in anchor_refs]
    independent_refs = {"background": background_refs, "guarantee": guarantee_refs}
    background_nodes: list[dict] = []
    guarantee_nodes: list[dict] = []
    if background_refs:
        background_nodes = [
            {"level": 1, "title": _dedupe_title("项目理解与总体实施方案", used_titles)},
            {"level": 2, "title": _dedupe_title("项目背景与范围理解", used_titles), "rendering_genre": "narrative", "_independent_bucket": "background"},
        ]
    if guarantee_refs:
        guarantee_nodes = [
            {"level": 1, "title": _dedupe_title("技术保障与合规响应", used_titles)},
            {"level": 2, "title": _dedupe_title("独立技术保障要求", used_titles), "rendering_genre": "narrative", "_independent_bucket": "guarantee"},
        ]

    # Step 3：形式体裁节挂载。先收集，偏离表可按 format_order 放首/末；承诺函追加到绑定评分章末尾。
    forms = _form_rows(workflow)
    commitment_forms: list[tuple[dict, str]] = []
    deviation_forms: list[dict] = []
    for form in forms:
        genre = str(form.get("genre") or "")
        target = str(form.get("target_volume") or "technical")
        placement = str(form.get("placement") or "inline_section")
        if target in ("business", "packaging") or placement in ("business_volume", "packaging_check"):
            _remember_packaging_form(workflow, form)
            continue
        if genre == "commitment_letter" and target in ("technical", "both"):
            matched_group = ""
            for group in scoring:
                if _matches_scoring(form, group, leaf_specs_by_group.get(str(group.get("id") or "")) or []):
                    matched_group = str(group.get("id") or "")
                    break
            commitment_forms.append((form, matched_group))
        elif genre == "deviation_table" and target == "technical" and placement == "inline_section":
            deviation_forms.append(form)

    # 在评分主干后追加承诺函：绑定评分项时插入对应一级章末尾，未绑定时收束到全书末尾独立形式节。
    # 为避免复杂树插入造成编号错乱，先按「插入位置 -> 节点」重组原 nodes 序列，再统一编号。
    insert_after_group: dict[str, list[dict]] = {}
    trailing_forms: list[dict] = []
    for form, group_id in commitment_forms:
        node = {
            "level": 2 if group_id else 1,
            "title": "《" + str(form.get("title") or "承诺函").strip("《》") + "》",
            "rendering_genre": "commitment_letter",
            "form_template_id": str(form.get("template_id") or form.get("id") or ""),
            "scoring_item_id": group_id or None,
            "form_template": form,
        }
        if group_id:
            insert_after_group.setdefault(group_id, []).append(node)
        else:
            trailing_forms.append(node)

    deviation_nodes: list[dict] = []
    for form in deviation_forms:
        deviation_nodes.append({
            "level": 1,
            "title": "《" + str(form.get("title") or "技术偏离表").strip("《》") + "》",
            "rendering_genre": "deviation_table",
            "form_template_id": str(form.get("template_id") or form.get("id") or ""),
            "form_template": form,
        })

    # 重组节点：一级章结束后插入其承诺函；首章偏离表前置，其余偏离表和未绑定承诺函后置。
    # Score-first keeps the physical scoring sequence as the first response
    # backbone; independent functional anchors are visible after it.
    original_nodes = (list(nodes) + independent_anchor_nodes + background_nodes + guarantee_nodes
                      if anchors else background_nodes + list(nodes) + guarantee_nodes)
    nodes = []
    if any(_deviation_first(form) for form in deviation_forms):
        nodes.extend(deviation_nodes)
        deviation_nodes = []
    current_group = ""
    for position, node in enumerate(original_nodes):
        if int(node.get("level") or 1) == 1:
            current_group = str(node.get("scoring_item_id") or "")
        nodes.append(node)
        next_node = original_nodes[position + 1] if position + 1 < len(original_nodes) else None
        group_closed = next_node is None or int(next_node.get("level") or 1) == 1
        if group_closed and current_group in insert_after_group:
            nodes.extend(insert_after_group[current_group])
    nodes.extend(trailing_forms)
    nodes.extend(deviation_nodes)

    skeleton = _numbered(nodes)
    # 形式节插入后统一重排编号；mirror_key 是内部稳定键，避免靠标题反查造成挂载错位。
    number_by_mirror_key = {
        str(item.get("mirror_key") or ""): str(item.get("number") or "")
        for item in skeleton if item.get("mirror_key")
    }
    mounts = anchored_mounts(skeleton)

    def mount_refs(number: str, refs: list[str]) -> None:
        if not number:
            return
        bucket = mounts.setdefault(number, [])
        for ref in refs:
            if ref in index and ref not in bucket and ref not in anchor_refs:
                bucket.append(ref)

    for group in scoring:
        group_id = str(group.get("id") or "")
        specs = leaf_specs_by_group.get(group_id) or []
        for spec in specs:
            mount_refs(number_by_mirror_key.get(str(spec.get("mirror_key") or ""), ""), list(spec.get("refs") or []))
        if specs:
            cross_refs = _cross_reference_ids(group.get("cross_references"))
            mount_refs(number_by_mirror_key.get(str(specs[0].get("mirror_key") or ""), ""), cross_refs)
    for item in skeleton:
        bucket_name = str(item.get("_independent_bucket") or "")
        refs = independent_refs.get(bucket_name) or []
        if not refs or not item.get("leaf"):
            continue
        number = str(item.get("number") or "")
        bucket = mounts.setdefault(number, [])
        for ref in refs:
            if ref not in bucket:
                bucket.append(ref)

    # 剩余 T-xx：模型可用时仅用阶段二 MOUNT_SYSTEM 归类；失败显式记录，build_from_mounts 再做确定性兜底。
    mount_skeleton = [
        node for node in skeleton
        if (str(node.get("rendering_genre") or "narrative") == "narrative" or not node.get("leaf"))
        and not node.get("_independent_bucket")
    ]
    model_mounts, mount_failure = _model_tech_mounts(
        workflow, digest, mount_skeleton, model,
        exclude_refs={ref for refs in mounts.values() for ref in refs},
    )
    if mount_failure:
        workflow["scoring_mirror_mount_fallback"] = mount_failure
    else:
        workflow.pop("scoring_mirror_mount_fallback", None)
    mounts = _merge_mounts(mounts, model_mounts)

    plan = build_from_mounts(workflow, digest, skeleton, mounts)
    task_by_id = {str(task.get("task_id") or ""): task for task in (plan.get("tasks") or [])}
    for group in scoring:
        for spec in leaf_specs_by_group.get(str(group.get("id") or "")) or []:
            # Reflow can renumber and split leaves; never locate old ordinal
            # against the changed tree and seed an unrelated task.
            candidates = [task for task in task_by_id.values() if task.get("scoring_item_id") == spec.get("scoring_item_id")
                          and task.get("rendering_genre") == "narrative" and not task.get("response_points")]
            if len(candidates) != 1:
                continue
            task = candidates[0]
            sub = spec.get("sub") or {}
            seed = _clean_text(
                sub.get("criteria") or group.get("parent_summary") or group.get("criteria") or spec.get("title") or ""
            )
            if seed:
                task["response_points"] = [seed]

    # Source-only score groups may receive a seed after initial fit. Recheck
    # final prompt estimation against that complete task set.
    from icg.domain.outline_capacity import capacity_diagnostics
    validation = plan.get("validation") or {}
    original_capacity = validation.get("capacity") or {}
    final_capacity = capacity_diagnostics(workflow, plan.get("headings") or [], plan.get("tasks") or [])
    final_capacity["additional_leaves"] = original_capacity.get("additional_leaves", 0)
    validation["capacity"] = final_capacity
    if not final_capacity["passed"] and original_capacity.get("passed", True):
        validation.setdefault("issues", []).append("评分源文字与挂载容量超出单节可行预算")
        validation["passed"] = False

    # No title-only waiver: build_from_mounts validates the final primary
    # mount IDs and actual digest references after all deterministic reflow.
    # A recovered group without requirement rows is represented by its source
    # score metadata and seed; do not invent requirement IDs.

    for item in plan.get("headings") or []:
        if str(item.get("rendering_genre") or "") in ("commitment_letter", "deviation_table"):
            item["word_budget"] = {"min_words": 400, "target_words": 650, "max_words": 900} if item.get("rendering_genre") == "commitment_letter" else {"min_words": 0, "target_words": 0, "max_words": 0}
            task = task_by_id.get(str(item.get("task_id") or ""))
            if isinstance(task, dict):
                task["word_budget"] = dict(item["word_budget"])
    return attach_audit(digest, plan, score_first=True)
