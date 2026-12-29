"""Source-backed second-anchor planning for the technical volume (ISSUE-084 RC5).

The digest is a derived source projection. Neither headings nor a model output
can manufacture obligations or repair unresolved source coordinates.
"""
from __future__ import annotations

from collections import defaultdict
import re
from typing import Any


def active_anchors(digest: dict) -> list[dict]:
    """Only narrative technical anchors participate in this writing plan.

    Non-technical anchors remain in the full source map. Keep unresolved
    technical anchors even without a matrix row, so missing extraction cannot
    silently become an empty, apparently successful mirror.
    """
    tech = [item for item in digest.get("tech") or [] if isinstance(item, dict)]
    by_rid = {str(item.get("requirement_id")): str(item.get("id")) for item in tech if item.get("requirement_id")}
    tech_refs = {str(item.get("id")) for item in tech if item.get("id")}
    anchors = []
    for anchor in digest.get("requirement_anchors") or []:
        if not isinstance(anchor, dict):
            continue
        if anchor.get("kind") not in {"explicit_requirement", "independent_obligation"}:
            continue
        if anchor.get("volume") not in (None, "", "technical"):
            continue
        if (anchor.get("status") == "exempted" and anchor.get("exempted_requirement_ids")
                and anchor.get("exemption_reason") in {"service_conditional_exempted",
                                                       "all_child_obligations_conditionally_exempted"}):
            # The current source projection proved the physical exemption;
            # retain its audit record but never mount an inapplicable duty.
            continue
        refs = set(str(ref) for ref in anchor.get("digest_ids") or []) & tech_refs
        refs.update(by_rid[rid] for rid in anchor.get("requirement_ids") or [] if rid in by_rid)
        # Don't let a nontechnical/constraint-only anchor become a writing leaf.
        # An explicitly unresolved technical anchor, however, is evidence of a gap.
        if not refs:
            if anchor.get("volume") != "technical":
                continue
            if anchor.get("kind") != "explicit_requirement" and anchor.get("status") != "unresolved":
                # Verified global constraints with a valid non-writing matrix
                # row are not a narrative leaf. Unresolved hard obligations
                # are never silently discarded.
                continue
            anchor = {**anchor, "status": "unresolved"}
        anchors.append({**anchor, "refs": [item["id"] for item in tech if item.get("id") in refs]})
    return anchors


def anchor_title(anchor: dict) -> str:
    # Source title is already produced by physical-source extraction. Do not
    # summarize it again or strip an actual SLA/asset numeric token.
    return re.sub(r"\s+", " ", str(anchor.get("title") or "")).strip()


def is_numbered_prose(anchor: dict) -> bool:
    """A true named source item is a visible heading. A numbered full prose
    obligation may bind directly to a uniquely related pre-existing score leaf
    (whose source scoring title remains visible); its quote stays in the audit.
    """
    title = anchor_title(anchor)
    quote = str(anchor.get("quote") or "")
    return bool(anchor.get("number") and not re.search(r"[|：:]", quote)
                and re.search(r"[。；;！？!?，,]", title))


def source_title_overlap(anchor: dict, title: str) -> int:
    from difflib import SequenceMatcher
    from icg.domain.scoring_mirror_outline import _signal_text
    left, right = _signal_text(anchor_title(anchor)), _signal_text(title)
    if not left or not right:
        return 0
    return SequenceMatcher(None, left, right, autojunk=False).find_longest_match().size


def _unique_title(title: str, used: set[str]) -> str:
    suffix = 2
    candidate = title
    while candidate in used:
        candidate = f"{title}（{suffix}）"
        suffix += 1
    used.add(candidate)
    return candidate


def _ordered_clusters(anchors: list[dict]) -> tuple[dict[str, list[dict]], dict[str, list[str]], list[str]]:
    by_id = {str(anchor.get("id") or ""): anchor for anchor in anchors}
    children: dict[str, list[dict]] = defaultdict(list)
    own: dict[str, list[str]] = {}
    errors = []
    for anchor in anchors:
        aid = str(anchor.get("id") or "")
        parent = str(anchor.get("parent_id") or "")
        if not aid or not anchor_title(anchor) or anchor.get("status") != "verified":
            errors.append(aid or "missing_anchor_id")
        if parent == aid and aid:
            errors.append(aid)
            parent = ""
        if parent and parent not in by_id:
            # The source parent may be a non-writing section heading.
            parent = ""
        children[parent].append(anchor)
        own[aid] = list(anchor["refs"])
    if len(by_id) != len(anchors):
        errors.append("duplicate_anchor_id")

    # Prefer the most specific child for refs repeated by its ancestor.
    # Shared refs across *independent* anchors are unresolved, not first-wins.
    for anchor in anchors:
        cursor = str(anchor.get("parent_id") or "")
        seen = {str(anchor.get("id") or "")}
        while cursor in by_id:
            if cursor in seen:
                errors.append(cursor)
                break
            seen.add(cursor)
            own[cursor] = [ref for ref in own[cursor] if ref not in anchor["refs"]]
            cursor = str(by_id[cursor].get("parent_id") or "")
    claimant: dict[str, str] = {}
    for aid, refs in own.items():
        for ref in refs:
            if ref in claimant:
                errors.extend([aid, claimant[ref]])
            claimant[ref] = aid
    return children, own, list(dict.fromkeys(errors))


def source_nodes(anchors: list[dict], *, levels: dict[str, int] | None = None,
                 used_titles: set[str] | None = None) -> tuple[dict[str, list[dict]], list[str]]:
    """Return source-ordered subtrees per root anchor; preserve unique primary owner.

    A root's own requirements go into a local execution child if explicit source
    children already exist. Its title remains visible once, never a free leaf.
    """
    used = used_titles if used_titles is not None else set()
    children, own, errors = _ordered_clusters(anchors)
    result: dict[str, list[dict]] = {}
    visited: set[str] = set()

    def emit(anchor: dict, level: int, nodes: list[dict]) -> None:
        aid = str(anchor.get("id") or "")
        if aid in visited or level > 3:
            errors.append(aid)
            return
        visited.add(aid)
        title = anchor_title(anchor)
        if not title:
            return
        descendants = children[aid]
        refs = own[aid]
        node = {"level": level, "title": _unique_title(title, used),
                "requirement_anchor_id": aid, "requirement_anchor_root": True,
                "anchor_refs": refs if not descendants else []}
        nodes.append(node)
        if descendants:
            if refs:
                if level == 3:
                    errors.append(aid)
                else:
                    nodes.append({"level": level + 1, "title": _unique_title(title + "实施要点", used),
                                  "requirement_anchor_id": aid, "anchor_refs": refs})
            for child in descendants:
                emit(child, level + 1, nodes)
        elif not refs:
            errors.append(aid)

    # The explicit source service sequence is the backbone; independent
    # preamble/acceptance terms retain their own order after that sequence.
    roots = sorted(children[""], key=lambda root: root.get("kind") != "explicit_requirement")
    for root in roots:
        aid = str(root.get("id") or "")
        nodes: list[dict] = []
        emit(root, int((levels or {}).get(aid, 1)), nodes)
        result[aid] = nodes
    errors.extend(str(anchor.get("id") or "") for anchor in anchors if anchor.get("id") not in visited)
    return result, list(dict.fromkeys(errors))


def anchored_mounts(skeleton: list[dict]) -> dict[str, list[str]]:
    return {node["number"]: list(node["anchor_refs"]) for node in skeleton
            if node.get("leaf") and node.get("anchor_refs")}


def anchor_audit(digest: dict, headings: list[dict], *, score_first: bool | None = None) -> dict[str, Any]:
    """Prove the title, order and actual primary response placement, not just names."""
    from icg.domain.technical_digest import digest_index

    anchors = active_anchors(digest)
    index = digest_index(digest)
    entries = []
    bad = []
    root_positions = {}
    from icg.domain.scoring_mirror_outline import technical_scoring_items
    actual_score_ids = [str(heading.get("scoring_item_id") or "") for heading in headings
                        if heading.get("level") == 1 and heading.get("scoring_item_id")
                        and str(heading.get("rendering_genre") or "narrative") == "narrative"]
    score_first = bool(actual_score_ids) if score_first is None else score_first
    score_roots = [str(item.get("id") or "") for item in technical_scoring_items(digest)] if score_first else []
    score_order_valid = score_roots == actual_score_ids
    for anchor in anchors:
        aid = str(anchor.get("id") or "")
        wanted_title = anchor_title(anchor)
        # A source-title collision can be disambiguated by a visible suffix.
        positions = [i for i, h in enumerate(headings) if h.get("requirement_anchor_id") == aid
                     and h.get("requirement_anchor_root")]
        wanted = {rid for ref in anchor["refs"] for rid in index.get(ref) or []}
        owned: set[str] = set()
        numbers: list[str] = []
        valid = bool(len(positions) == 1 and anchor.get("status") == "verified")
        if positions:
            start = positions[0]
            root = headings[start]
            actual_title = str(root.get("title") or "")
            source_title = actual_title == wanted_title or bool(re.fullmatch(re.escape(wanted_title) + r"（[0-9]+）", actual_title))
            # Only actual score subitem with an unambiguous numbered prose
            # relationship can retain its own title instead of a long sentence.
            alias_title = str(root.get("requirement_anchor_binding_title") or "")
            source_alias = bool(is_numbered_prose(anchor) and alias_title and actual_title == alias_title
                                and root.get("scoring_item_id") and source_title_overlap(anchor, actual_title) >= 2)
            valid = valid and (source_title or source_alias)
            level = int(root.get("level") or 1)
            stop = next((i for i in range(start + 1, len(headings)) if int(headings[i].get("level") or 1) <= level), len(headings))
            # At depth three capacity may add adjacent siblings carrying the
            # same anchor ID (the maximum automatic depth remains three).
            while stop < len(headings) and headings[stop].get("requirement_anchor_id") == aid and not headings[stop].get("requirement_anchor_root"):
                stop += 1
            for heading in headings[start:stop]:
                if heading.get("task_id"):
                    owned.update(heading.get("requirement_ids") or [])
                    numbers.append(str(heading.get("number") or ""))
            root_positions[aid] = start
        missing = sorted(wanted - owned)
        valid = valid and not missing
        entries.append({"anchor_id": aid, "status": "verified" if valid else "unresolved",
                        "requirement_ids": sorted(wanted), "missing_requirement_ids": missing,
                        "leaf_numbers": numbers, "source_title": wanted_title})
        if not valid:
            bad.append(aid)

    # The primary technical scoring branches may reorder functional anchors
    # across those branches; within each branch (or requirement-first) keep
    # source order and parent nesting. Cross-branch scoring order is separate.
    source_by_parent: dict[tuple, list[str]] = defaultdict(list)
    for anchor in anchors:
        aid = str(anchor.get("id") or "")
        if aid not in root_positions:
            continue
        position = root_positions[aid]
        parent = str(anchor.get("parent_id") or "")
        if parent in root_positions:
            parent_position = root_positions[parent]
            parent_level = int(headings[parent_position].get("level") or 1)
            if position <= parent_position or any(int(h.get("level") or 1) <= parent_level
                                                  for h in headings[parent_position + 1:position + 1]):
                bad.append(aid)
        chapter = next((h for h in reversed(headings[:position + 1]) if int(h.get("level") or 1) == 1), {})
        score = str(chapter.get("scoring_item_id") or "")
        source_score = str(headings[position].get("scoring_item_id") or "")
        if score_first and (bool(source_score) != bool(score) or (source_score and not (
                source_score == score or source_score.startswith(score + ".") or source_score.startswith(score + "-")))):
            bad.append(aid)
        kind = str(anchor.get("kind") or "") if not parent or parent not in root_positions else ""
        source_by_parent[(parent, score, kind)].append(aid)
    for sequence in source_by_parent.values():
        positions = [root_positions[aid] for aid in sequence]
        if positions != sorted(positions):
            bad.extend(sequence)
    return {"version": 1, "passed": not bad and score_order_valid, "anchors": entries,
            "expected_scoring_order": score_roots, "actual_scoring_order": actual_score_ids,
            "score_order_valid": score_order_valid, "unresolved_anchor_ids": list(dict.fromkeys(bad))}


def attach_audit(digest: dict, plan: dict, *, score_first: bool | None = None) -> dict:
    if not active_anchors(digest):
        return plan
    validation = plan.setdefault("validation", {})
    audit = anchor_audit(digest, plan.get("headings") or [], score_first=score_first)
    validation["anchor_audit"] = audit
    # Legacy free-topic lint rejects a long source sentence used as a title
    # and any title containing broad personnel vocabulary. Applying it to an
    # exact verified technical source heading (e.g. operator training) would
    # force the very paraphrasing this contract forbids. Never suppress other
    # warnings nor accept a manually invented heading.
    verified = {entry["anchor_id"] for entry in audit["anchors"] if entry["status"] == "verified"}
    source_titles = {str(heading.get("title") or "") for heading in plan.get("headings") or []
                     if heading.get("requirement_anchor_root") and heading.get("requirement_anchor_id") in verified}
    exact_title_warnings = {prefix + title for title in source_titles for prefix in ("人员或商务标题 ", "照抄要点 ")}
    previous_issues = validation.get("issues") or []
    validation["issues"] = [issue for issue in previous_issues if issue not in exact_title_warnings]
    # Preserve an explicit false state from other checks with no issues.
    if previous_issues and not validation["issues"] and audit["passed"]:
        validation["passed"] = True
    if not audit["passed"]:
        validation.setdefault("issues", []).append("显性原文锚点未完整保留或主响应挂载不一致")
        validation["passed"] = False
    return plan


def build_requirement_mirror(workflow: dict, digest: dict, model: Any = None) -> tuple[dict | None, dict | None]:
    """Build explicit source-order skeleton first, let model place only residual refs."""
    from icg.domain.scoring_mirror_outline import _numbered, _form_rows, _remember_packaging_form, _deviation_first
    from icg.domain.technical_digest import digest_index
    from icg.domain.technical_digest_outline import build_from_mounts, _stage_mount, _expected_refs

    anchors = active_anchors(digest)
    nodes_by_root, errors = source_nodes(anchors)
    if errors:
        return None, {"stage": "anchors", "unresolved_anchor_ids": errors}
    nodes = [node for subtree in nodes_by_root.values() for node in subtree]
    trailing, leading = [], []
    for form in _form_rows(workflow):
        genre = str(form.get("genre") or "")
        target = str(form.get("target_volume") or "technical")
        placement = str(form.get("placement") or "inline_section")
        if target in ("business", "packaging") or placement in ("business_volume", "packaging_check"):
            _remember_packaging_form(workflow, form)
            continue
        if genre not in ("commitment_letter", "deviation_table") or target not in ("technical", "both"):
            continue
        title = str(form.get("title") or ("承诺函" if genre == "commitment_letter" else "技术偏离表"))
        form_node = {"level": 1, "title": "《" + title.strip("《》") + "》",
                     "rendering_genre": genre, "form_template_id": str(form.get("template_id") or form.get("id") or "")}
        (leading if genre == "deviation_table" and _deviation_first(form) else trailing).append(form_node)
    skeleton = _numbered(leading + nodes + trailing)
    mounts = anchored_mounts(skeleton)
    assigned = {ref for refs in mounts.values() for ref in refs}
    residual = set(_expected_refs(digest)) - assigned
    if residual:
        # Only narrative residuals need model placement. A real model failure
        # cannot create a seemingly valid mirror by silently using auto-mount.
        if model is None:
            return None, {"stage": "anchors", "unmounted_digest_refs": sorted(residual)}
        tech = [item for item in digest.get("tech") or [] if item.get("id") in residual]
        scoring = [{**group, "points": [point for point in group.get("points") or [] if point.get("id") in residual]}
                   for group in digest.get("scoring") or []]
        residual_digest = {**digest, "tech": tech, "scoring": [group for group in scoring if group["points"]]}
        if set(_expected_refs(residual_digest)) != residual:
            return None, {"stage": "anchors", "unmounted_digest_refs": sorted(residual)}
        mount_skeleton = [node for node in skeleton if str(node.get("rendering_genre") or "narrative") not in ("commitment_letter", "deviation_table")]
        mapped, failure = _stage_mount(workflow, residual_digest, model, mount_skeleton, digest_index(residual_digest),
                                       discrete_share_cap=True, fit_capacity=True)
        if failure:
            return None, failure
        for key, refs in mapped.items():
            mounts.setdefault(key, []).extend(refs)
    return attach_audit(digest, build_from_mounts(workflow, digest, skeleton, mounts)), None
