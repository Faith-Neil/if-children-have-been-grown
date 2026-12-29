# 为什么有这个文件：初始编目阶段的确定性自动兜底挂载（ISSUE-076 T02）。
# 它解决什么问题：模型完成初次挂载后，残余合法技术条款过去要么倾倒进「其他服务承诺」兜底章、
# 要么逼用户逐条手动拖拽。这里用语义/词面/主题/同源的确定性打分（字符 bigram Dice，零模型调用）
# 把剩余条款自动归入最匹配叶子节并标注自动归属；用户删章退回项（pool_origin=user_removed）
# 绝不进入本模块——安全门禁在 confirm_directory。
# 红线：只在初始编目（build_from_mounts/apply_response_plan）调用，严禁在 replace_outline 自动挂走。

from __future__ import annotations

import re
from typing import Any

from icg.domain.technical_digest_outline import BANNED_CHAPTER_TITLES, leaf_share_cap
from icg.domain.technical_scope import primary_requirement_ids, mount_candidates
from icg.domain.outline_capacity import count_limit, prompt_capacity, requirement_cost


def _bigrams(text: str) -> set[str]:
    compact = re.sub(r"\s+", "", str(text or ""))
    if len(compact) < 2:
        return {compact} if compact else set()
    return {compact[i:i + 2] for i in range(len(compact) - 1)}


def dice(left: str, right: str) -> float:
    """字符 bigram Dice 相似度，确定性、与语言模型无关。"""
    a, b = _bigrams(left), _bigrams(right)
    if not a or not b:
        return 0.0
    return 2.0 * len(a & b) / (len(a) + len(b))


def _row_text(row: dict) -> str:
    return str(row.get("extracted_summary") or row.get("text") or "")


def _themes_of(text: str) -> set[str]:
    from icg.domain.technical_blueprint import THEMES
    blob = str(text or "")
    return {key for key, item in THEMES.items() if any(word in blob for word in item["keywords"])}


def _is_leaf(headings: list[dict], index: int) -> bool:
    level = int(headings[index].get("level") or 0)
    return index + 1 >= len(headings) or int(headings[index + 1].get("level") or 0) <= level


def _leaf_nodes(headings: list[dict]) -> list[dict]:
    """有 task_id 的叶子节，标题不在兜底禁用名单。"""
    leaves: list[dict] = []
    for index, item in enumerate(headings):
        if not _is_leaf(headings, index):
            continue
        if not item.get("task_id") or str(item.get("rendering_genre") or "narrative") in ("commitment_letter", "deviation_table"):
            continue
        if str(item.get("title") or "") in BANNED_CHAPTER_TITLES:
            continue
        leaves.append(item)
    return leaves


def auto_mount_remaining(workflow: dict, headings: list[dict], tasks: list[dict], *, cap_share: float | None = None, for_capacity_reflow: bool = False) -> dict:
    """对未挂进目录的剩余合法技术条款，按确定性打分归入最匹配叶子节。

    分数（全部字符 bigram Dice 或 0/1 信号，确定性）：
    total = .35*s_neighbor + .25*s_title + .25*s_theme + .15*s_src（+评分点同组 0.5 加成）。
    total ≥ 0.12 → confidence=normal；0 < total < 0.12 → 仍挂最优叶子、confidence=low；
    total == 0 → 留池 reason=no_signal。同分取叶子编号字典序最小（确定性）。
    容量：leaf_share_cap(leaf_count)（或调用方 cap_share）满则取次优。
    """
    reqs = workflow.get("requirements") or {}
    leaves = _leaf_nodes(headings)
    result: dict[str, Any] = {"mounted": [], "unplaced": []}
    if not leaves:
        for row in mount_candidates(workflow):
            if str(row.get("id") or "") not in primary_requirement_ids(headings):
                result["unplaced"].append({"rid": str(row.get("id") or ""), "reason": "no_leaf"})
        return result

    task_by_id = {str(task.get("task_id") or ""): task for task in tasks}
    leaf_state: list[dict[str, Any]] = []
    for leaf in leaves:
        rids = [str(rid) for rid in (leaf.get("requirement_ids") or []) if rid]
        texts = [_row_text(reqs.get(rid) or {}) for rid in rids if reqs.get(rid)]
        leaf_state.append({
            "leaf": leaf,
            "number": str(leaf.get("number") or ""),
            "rids": list(rids),
            "texts": texts,
            "title_blob": str(leaf.get("title") or "") + " " + " ".join(str(p) for p in (leaf.get("points") or []) if isinstance(p, str)),
            "score_items": {
                str((reqs.get(rid) or {}).get("score_item") or "")
                for rid in rids if (reqs.get(rid) or {}).get("score_item")
            },
        })
    total_rows = max(1, len(mount_candidates(workflow)))
    cap = cap_share if cap_share is not None else leaf_share_cap(len(leaf_state))
    cap_count = count_limit(total_rows, len(leaf_state))
    if cap_share is not None:  # Callers may tighten, never bypass, the real cap.
        cap_count = min(cap_count, max(1, int(total_rows * cap)))
    max_chars = prompt_capacity()

    result["passes"] = 0
    for pass_no in range(3):
        result["passes"] = pass_no + 1
        result["unplaced"] = []
        already = primary_requirement_ids(headings)
        remaining = [row for row in mount_candidates(workflow) if str(row.get("id") or "") not in already]
        if not remaining:
            break
        mounted_before = len(result["mounted"])
        for row in remaining:
            rid = str(row.get("id") or "")
            text = _row_text(row)
            row_themes = _themes_of(text + " " + str(row.get("score_item") or ""))
            source = row.get("source") or {}
            row_page = source.get("page") or row.get("page")
            row_section = (row.get("section_path") or [None])[0]
            row_score_item = str(row.get("score_item") or "")

            scored: list[tuple[float, str, dict[str, Any], float, float, float, float, float]] = []
            for state in leaf_state:
                s_neighbor = max((dice(text, mounted) for mounted in state["texts"]), default=0.0)
                s_title = dice(text, state["title_blob"])
                leaf_themes = _themes_of(state["title_blob"] + " " + " ".join(state["texts"]))
                s_theme = 1.0 if row_themes and row_themes & leaf_themes else 0.0
                s_src = 0.0
                for mounted_rid in state["rids"]:
                    mounted_row = reqs.get(mounted_rid) or {}
                    mounted_source = mounted_row.get("source") or {}
                    if row_page and (mounted_source.get("page") or mounted_row.get("page")) == row_page and (
                        not source.get("file_id") or source.get("file_id") == mounted_source.get("file_id")
                    ):
                        s_src = 1.0
                        break
                    if row_section and (mounted_row.get("section_path") or [None])[0] == row_section:
                        s_src = 1.0
                        break
                bonus = 0.5 if row_score_item and row_score_item in state["score_items"] else 0.0
                total = 0.35 * s_neighbor + 0.25 * s_title + 0.25 * s_theme + 0.15 * s_src + bonus
                scored.append((total, state["number"], state, s_neighbor, s_title, s_theme, s_src, bonus))
            scored.sort(key=lambda item: (-item[0], item[1]))
            if not scored or scored[0][0] <= 0.0:
                result["unplaced"].append({"rid": rid, "reason": "no_signal"})
                continue
            chosen = None
            for candidate in scored:
                if candidate[0] <= 0.0:
                    break
                if len(candidate[2]["rids"]) < cap_count and sum(
                    requirement_cost(reqs.get(existing) or {}) for existing in candidate[2]["rids"]
                ) + requirement_cost(row) <= max_chars:
                    chosen = candidate
                    break
            if chosen is None:
                if not for_capacity_reflow:
                    result["unplaced"].append({"rid": rid, "reason": "capacity_exhausted"})
                    continue
                # 初编目只记录语义候选，紧接着由确定性 reflow 扩叶并重新校验。
                # 此参数不供目录确认/人工操作使用。
                chosen = scored[0]
            total, _number, state, s_neighbor, s_title, s_theme, s_src, bonus = chosen
            confidence = "normal" if total >= 0.12 else "low"
            leaf = state["leaf"]
            leaf.setdefault("requirement_ids", []).append(rid)
            leaf.setdefault("mount_ids", []).append(rid)
            if row.get("section_kind") == "scoring":
                leaf.setdefault("score_refs", []).append(rid)
            leaf["requirement_id"] = leaf["requirement_ids"][0] if leaf["requirement_ids"] else leaf.get("requirement_id")
            leaf.setdefault("auto_mounted_ids", []).append(rid)
            digest_id = row.get("digest_id")
            if text:
                leaf.setdefault("points", []).append({"text": text, "refs": [digest_id] if digest_id else []})
            task = task_by_id.get(str(leaf.get("task_id") or ""))
            if task is not None:
                task.setdefault("requirement_ids", [])
                if rid not in task["requirement_ids"]:
                    task["requirement_ids"].append(rid)
                summary = str(row.get("extracted_summary") or row.get("text") or "")
                task.setdefault("response_points", [])
                if summary and summary not in task["response_points"]:
                    task["response_points"].append(summary)
                if digest_id and digest_id not in task.setdefault("digest_refs", []):
                    task["digest_refs"].append(digest_id)
            row["mount_origin"] = "auto"
            row["auto_mount_confidence"] = confidence
            state["rids"].append(rid)
            state["texts"].append(text)
            if row_score_item:
                state["score_items"].add(row_score_item)
            result["mounted"].append({
                "rid": rid, "leaf_number": state["number"], "score": round(total, 4),
                "confidence": confidence,
                "basis": {
                    "neighbor": round(s_neighbor, 3), "title": round(s_title, 3),
                    "theme": s_theme, "source": s_src, "group_bonus": bonus,
                },
            })
        if len(result["mounted"]) == mounted_before:
            break
    return result
