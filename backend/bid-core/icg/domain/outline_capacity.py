# Why: keep semantic placement and feasibility separate.  The model supplies
# preferred topics; capacity expansion is deterministic, reviewable and never
# grants its own approval to an overloaded or incomplete plan.
from __future__ import annotations

from collections import Counter
import math
import re
from typing import Any

from icg.domain.domain import new_id


def _is_narrative(heading: dict) -> bool:
    return str(heading.get("rendering_genre") or "narrative") not in ("commitment_letter", "deviation_table")


def _leaf(heading: dict) -> bool:
    return bool(heading.get("task_id")) and _is_narrative(heading)


def count_limit(total: int, leaf_count: int) -> int:
    from icg.domain.technical_digest_outline import leaf_share_cap
    # For fewer than four integer obligations the smallest attainable nonempty
    # load is one.  Otherwise enforce the ratio (round down, not up).
    return max(1, math.floor(max(0, total) * leaf_share_cap(leaf_count)))


def prompt_capacity() -> int:
    from icg.domain.technical_section_prompt import user_prompt_budget
    # Reserve room for title, current facts, frozen commitments, red-lines and
    # output framing.  This is a conservative planning estimate, not a claim
    # that the actual assembled prompt fits (generation still audits it).
    budget = user_prompt_budget()
    return max(200, budget - min(2400, budget // 2))


def _row_text(row: dict) -> str:
    return str(row.get("extracted_summary") or row.get("text") or "").strip()


def requirement_cost(row: dict, points: list[str] | None = None) -> int:
    # Include the actual full scoring criteria and the longest source/point,
    # plus line/framing overhead.  Never rely on the old 60-char display prefix.
    text = max([len(_row_text(row)), *(len(str(p)) for p in points or [])])
    criteria = str(row.get("criteria") or "")
    score_title = str(row.get("score_item") or "")
    return max(100, text + len(criteria) + len(score_title) + 32)


def minimum_response_chars(row: dict) -> int:
    """Estimated minimum explanatory space per obligation; not a claimed actual answer length."""
    return max(90, min(400, len(_row_text(row)) // 2 + 80))


def _primary_ids(heading: dict) -> list[str]:
    return list(dict.fromkeys(str(rid) for rid in (
        *(heading.get("requirement_ids") or []),
        *([heading["requirement_id"]] if heading.get("requirement_id") else []),
    ) if rid))


def capacity_diagnostics(workflow: dict, headings: list[dict], tasks: list[dict] | None = None) -> dict[str, Any]:
    from icg.domain.technical_scope import mount_candidates
    rows = workflow.get("requirements") or {}
    leaves = [heading for heading in headings if _leaf(heading)]
    total = len({str(row.get("id")) for row in mount_candidates(workflow) if row.get("id")})
    tasks = tasks or []
    task_by_id = {str(task.get("task_id")): task for task in tasks}
    # Count only primary obligations -- form tasks and redline context are separate.
    ids_by_leaf = [_primary_ids(h) for h in leaves]
    total = max(total, len({rid for ids in ids_by_leaf for rid in ids}))
    limit = count_limit(total, len(leaves))
    max_chars = prompt_capacity()
    from icg.domain.technical_blueprint import (
        _explicit_capacity, _tender_page_cap, CHARS_PER_PAGE, RESERVE_RATIO, COMMITMENT_WORD_BUDGET,
    )
    explicit_words, explicit_pages = _explicit_capacity(workflow)
    explicit_pages = explicit_pages or _tender_page_cap(workflow)
    word_cap = explicit_words or explicit_pages * CHARS_PER_PAGE
    form_words = sum(COMMITMENT_WORD_BUDGET["target_words"] for heading in headings
                     if heading.get("rendering_genre") == "commitment_letter" and heading.get("task_id"))
    available_words = max(0, int(round(word_cap * (1 - RESERVE_RATIO))) - form_words) if word_cap else None
    minimum_words = 0
    loads: list[dict] = []
    overloaded: list[dict] = []
    seen: Counter = Counter()
    for heading, ids in zip(leaves, ids_by_leaf):
        task = task_by_id.get(heading.get("task_id")) or {}
        chars = sum(requirement_cost(rows.get(rid) or {}) for rid in ids)
        points = [str(p) for p in task.get("response_points") or []]
        # Additional score prompt lines or recovered score-only leaves cannot be
        # hidden merely because they lack a row id.
        chars = max(chars, sum(len(p) + 16 for p in points))
        output_words = math.ceil((sum(minimum_response_chars(rows.get(rid) or {}) for rid in ids) + 80) / 50) * 50
        minimum_words += output_words
        load = {"number": heading.get("number"), "task_id": heading.get("task_id"),
                "requirements": len(ids), "estimated_required_chars": chars,
                "estimated_minimum_response_chars": output_words}
        loads.append(load)
        if len(ids) > limit or chars > max_chars or output_words > 3200:
            overloaded.append(load)
        seen.update(ids)
    duplicate_ids = sorted(rid for rid, count in seen.items() if count > 1)
    output_conflict = available_words is not None and minimum_words > available_words
    return {"leaf_limit": limit, "prompt_required_chars_limit": max_chars,
            "obligations": total, "narrative_leaves": len(leaves), "loads": loads,
            "overloaded_leaves": overloaded, "duplicate_requirement_ids": duplicate_ids,
            "estimated_minimum_response_chars": minimum_words, "available_response_chars": available_words,
            "explicit_output_budget_conflict": output_conflict,
            "passed": not overloaded and not duplicate_ids and not output_conflict}


def _source_cluster(row: dict, text: str) -> tuple[str, str]:
    # Follow the tender's source location and the existing thematic vocabulary.
    # Exact source labels take precedence; do not hard-code products or projects.
    from icg.domain.technical_blueprint import point_themes
    path = row.get("section_path") or []
    if isinstance(path, str):
        path = [path]
    source = row.get("source") or {}
    file_id = str(source.get("file_id") or row.get("file_id") or "")
    path_key = "/".join(str(part) for part in path if part)
    themes = point_themes(text)
    # "逐项响应" alone is not a service-level deadline or response SLA.
    if "sla" in themes and not any(term in text for term in ("SLA", "服务级别", "响应时间", "响应时限", "到场", "到达", "故障", "小时", "分钟", "7×24")):
        themes.remove("sla")
    return (themes[0] if themes else "", file_id + "|" + path_key if path_key else file_id)


def _topic_name(units: list[dict], original: str, ordinal: int, used: set[str]) -> str:
    from icg.domain.technical_blueprint import THEMES
    theme_counts = Counter(unit["cluster"][0] for unit in units if unit["cluster"][0])
    theme = THEMES.get(theme_counts.most_common(1)[0][0], {}).get("label") if theme_counts else ""
    # Descriptive source-grounded subheading where the existing domain vocabulary
    # identifies a real theme; otherwise a neutral, numbered technical grouping
    # under the existing model/scoring topic. Never introduce a new requirement.
    base = f"{theme}实施要点" if theme else f"{original[:14]}响应要点"
    candidate = base
    suffix = ordinal
    while candidate in used:
        candidate = f"{base}（{suffix}）"
        suffix += 1
    used.add(candidate)
    return candidate


def _identity(heading: dict) -> tuple[str, str, str, str, str]:
    return (str(heading.get("title") or ""), str(heading.get("scoring_item_id") or ""),
            str(heading.get("rendering_genre") or "narrative"), str(heading.get("form_template_id") or ""),
            str(heading.get("requirement_anchor_id") or ""))


def _stable_task_ids(workflow: dict, headings: list[dict], tasks: list[dict]) -> None:
    previous = ((workflow.get("technical_outline") or {}).get("headings") or [])
    by_identity: dict[tuple[str, str, str, str, str], list[dict]] = {}
    for heading in previous:
        if heading.get("task_id"):
            by_identity.setdefault(_identity(heading), []).append(heading)
    reserved: set[str] = set()
    task_map = {task["task_id"]: task for task in tasks}
    # Exact matches first. A split may claim the old leaf's task_id once only,
    # preserving old text on the first child if the old leaf became a container.
    for heading in [h for h in headings if h.get("task_id")]:
        current = heading["task_id"]
        match = by_identity.get(_identity(heading)) or []
        if len(match) != 1:
            continue
        old = str(match[0].get("task_id") or "")
        if old and old not in reserved:
            reserved.add(old)
            heading["task_id"] = old
            task_map[current]["task_id"] = old
    for heading in [h for h in headings if h.get("task_id") and h.get("_split_from")]:
        if heading["task_id"] in reserved:
            continue
        match = by_identity.get(tuple(heading["_split_from"])) or []
        if len(match) != 1:
            continue
        old = str(match[0].get("task_id") or "")
        if old and old not in reserved:
            reserved.add(old)
            current = heading["task_id"]
            heading["task_id"] = old
            task_map[current]["task_id"] = old
    for heading in headings:
        heading.pop("_split_from", None)


def fit_capacity(workflow: dict, headings: list[dict], tasks: list[dict], digest: dict) -> tuple[list[dict], list[dict], dict]:
    """Deterministically partition overloaded leaf obligations and renumber.

    Existing scoring parents/subitems are preserved; no score or source row is
    invented. One requirement / all its digest points stay together. Splits
    stay inside the original semantic branch (level-three siblings at depth
    limit). The cap is recomputed if expansion crosses the quarter-share threshold.
    """
    from icg.domain.technical_digest import digest_index
    from icg.domain.technical_scope import mount_candidates
    from icg.domain.technical_digest_outline import _number_skeleton

    rows = workflow.get("requirements") or {}
    index = digest_index(digest)
    task_by_id = {task["task_id"]: task for task in tasks}
    total = max(len({r.get("id") for r in mount_candidates(workflow) if r.get("id")}),
                len({rid for heading in headings if _leaf(heading) for rid in _primary_ids(heading)}))
    max_chars = prompt_capacity()
    units_by_id: dict[str, list[dict]] = {}
    for heading in headings:
        if not _leaf(heading):
            continue
        task = task_by_id[heading["task_id"]]
        units: list[dict] = []
        for rid in _primary_ids(heading):
            row = rows.get(rid) or {}
            assigned_points = [
                dict(point) for point in heading.get("points") or []
                if isinstance(point, dict) and any(rid in (index.get(ref) or []) for ref in point.get("refs") or [])
            ]
            if not assigned_points and _row_text(row):
                assigned_points = [{"text": _row_text(row), "refs": [row["digest_id"]] if row.get("digest_id") else []}]
            point_texts = [str(point.get("text") or "") for point in assigned_points]
            refs = list(dict.fromkeys(ref for point in assigned_points for ref in point.get("refs") or []))
            units.append({"rid": rid, "points": assigned_points, "texts": point_texts, "refs": refs,
                          "cost": requirement_cost(row, point_texts), "output_cost": minimum_response_chars(row),
                          "cluster": _source_cluster(row, " ".join(point_texts) or _row_text(row))})
        units_by_id[heading["task_id"]] = units

    def partition(units: list[dict], limit: int, *, preserve_order: bool = False) -> list[list[dict]]:
        if not units:
            return [[]]
        if len(units) <= limit and sum(unit["cost"] for unit in units) <= max_chars and sum(unit["output_cost"] for unit in units) + 80 <= 3200:
            return [units]
        # Stable grouping by theme+source path, retaining source/contract order
        # within each group. First-fit same cluster; avoid opportunistic semantic
        # movement into unrelated score chapters to meet a count quota.
        clusters: dict[tuple, list[dict]] = {}
        for unit in units:
            clusters.setdefault(("",) if preserve_order else unit["cluster"], []).append(unit)
        groups: list[list[dict]] = []
        for cluster_units in clusters.values():
            current: list[dict] = []
            size = output_size = 0
            for unit in cluster_units:
                if current and (len(current) >= limit or size + unit["cost"] > max_chars
                                or output_size + unit["output_cost"] + 80 > 3200):
                    groups.append(current)
                    current, size, output_size = [], 0, 0
                current.append(unit)
                size += unit["cost"]
                output_size += unit["output_cost"]
            if current:
                groups.append(current)
        return groups

    leaf_count = sum(1 for h in headings if _leaf(h))
    limit = count_limit(total, leaf_count)
    anchored_task_ids = {h["task_id"] for h in headings if h.get("task_id") and h.get("requirement_anchor_id")}
    chunks = {key: partition(units, limit, preserve_order=key in anchored_task_ids) for key, units in units_by_id.items()}
    final_count = sum(len(values) for values in chunks.values())
    strict_limit = count_limit(total, final_count)
    if strict_limit < limit:
        limit = strict_limit
        chunks = {key: partition(units, limit, preserve_order=key in anchored_task_ids) for key, units in units_by_id.items()}

    result: list[dict] = []
    built_tasks: list[dict] = []
    used = {str(h.get("title") or "") for h in headings}
    split_count = 0

    def revised(heading: dict, task: dict, group: list[dict]) -> tuple[dict, dict]:
        rids = [unit["rid"] for unit in group]
        points = [point for unit in group for point in unit["points"]]
        texts = list(dict.fromkeys(text for unit in group for text in unit["texts"] if text))
        refs = list(dict.fromkeys(ref for unit in group for ref in unit["refs"]))
        h = dict(heading, requirement_id=rids[0] if rids else None, requirement_ids=rids, mount_ids=list(rids),
                 score_refs=[rid for rid in rids if rid in (heading.get("score_refs") or [])], points=points)
        # Preserve exact point data; group-specific split parts share the parent
        # score id, but the same actual requirement never becomes two tasks.
        t = dict(task, requirement_ids=list(rids), response_points=texts, digest_refs=refs)
        if h.get("auto_mounted_ids"):
            h["auto_mounted_ids"] = [rid for rid in h["auto_mounted_ids"] if rid in rids]
        return h, t

    for heading in headings:
        tid = heading.get("task_id")
        if not tid or tid not in chunks or len(chunks[tid]) == 1:
            result.append(dict(heading))
            if tid:
                built_tasks.append(dict(task_by_id[tid]))
            continue
        split_count += len(chunks[tid]) - 1
        task = task_by_id[tid]
        groups = chunks[tid]
        level = int(heading.get("level") or 1)
        # Respect existing maximum three-level directory structure. The original
        # score title is a container at levels 1/2 and stays intact at depth 3.
        if level < 3:
            container = {k: v for k, v in heading.items() if k not in (
                "task_id", "requirement_id", "requirement_ids", "mount_ids", "constraint_ids", "score_refs",
                "points", "auto_mounted_ids", "word_budget", "rendering_genre")}
            result.append(container)
        phrases_by_group: dict[int, list[str]] = {}
        for phrase in heading.get("required_phrases") or []:
            found = next((i for i, group in enumerate(groups, 1) if any(str(phrase) in
                         (" ".join(unit["texts"]) + " " + str((rows.get(unit["rid"]) or {}).get("criteria") or ""))
                         for unit in group)), 1)
            phrases_by_group.setdefault(found, []).append(phrase)
        for ordinal, group in enumerate(groups, 1):
            h, t = revised(heading, task, group)
            h["title"] = heading["title"] if ordinal == 1 and level >= 3 else _topic_name(group, heading["title"], ordinal, used)
            if level < 3 or ordinal > 1:
                h.pop("requirement_anchor_root", None)
                t.pop("requirement_anchor_root", None)
            h["level"] = min(3, level + 1)
            new_task_id = tid if ordinal == 1 else new_id("task")
            h["task_id"] = new_task_id
            t.update(task_id=new_task_id, title=h["title"], theme=h["title"])
            # Score weights on child writing tasks are budget weights only;
            # retain the full original scoring group on the container/digest.
            weight = heading.get("score_weight")
            if isinstance(weight, (int, float)) and weight > 0:
                share = round(weight * len(group) / len(units_by_id[tid]), 4)
                h["score_weight"] = t["score_weight"] = share
            # The original visual anchor belongs to the entire score item.
            # Do not replicate every unrelated anchor into every new writing leaf.
            for key in ("required_phrases", "grading_rubric"):
                h.pop(key, None)
                t.pop(key, None)
            if phrases_by_group.get(ordinal):
                h["required_phrases"] = t["required_phrases"] = phrases_by_group[ordinal]
            if ordinal == 1 and heading.get("grading_rubric"):
                h["grading_rubric"] = t["grading_rubric"] = heading["grading_rubric"]
            if ordinal == 1:
                h["_split_from"] = _identity(heading)
            result.append(h)
            built_tasks.append(t)

    result = _number_skeleton(result)
    for h in result:
        h.pop("leaf", None)
    _stable_task_ids(workflow, result, built_tasks)
    final_tasks = {t["task_id"]: t for t in built_tasks}
    for h in result:
        if h.get("task_id") in final_tasks:
            final_tasks[h["task_id"]]["outline_number"] = h["number"]
    audit = capacity_diagnostics(workflow, result, built_tasks)
    audit["additional_leaves"] = split_count
    return result, built_tasks, audit
