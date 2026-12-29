# 为什么有这个文件：技术分册抽出条款后，排成可确认的动态目录（1～4 级）。
# 它解决什么问题：按本次招标条款与规范编号拟草稿，不写死教程六块/单章硬模板；确认目录是生成前唯一用户闸门。

from __future__ import annotations

import re
from typing import Any

from icg.domain.domain import Chapter, DomainError, iso_time, new_id
from icg.domain.generation_context import plan_is_current, public_plan, writing_source_fingerprint

TITLE_LINE = re.compile(r"^(?:第[0-9一二三四五六七八九十]+[章节篇]\s*)?(技术服务方案|服务方案|技术方案)$")
HEADING_LINE = re.compile(r"^(\d+(?:\.\d+)*)\s+(\S.*)$")
EARLY = ("健康检查", "故障", "巡检", "例行", "升级", "性能")


def demote_colliding_body_lines(body: str, markers: frozenset) -> str:
    """正文写回新骨架前的消歧改写（ISSUE-083 封板）：逐行按行内归一化口径检查是否与
    任意新目录 marker 精确碰撞（重排后新编号标题与遗留正文同文子标题相撞的场景）。
    碰撞行改写为全角括号编号形式 `（N.N.N）标题`——保留原文字与层级语义，
    但绝不会再被 section_body 误认成目录标题行而截断/串章覆写真实正文。"""
    from icg.domain.technical_volume import normalize_heading_line
    rewritten: list[str] = []
    for line in str(body or "").splitlines():
        normalized = normalize_heading_line(line)
        if normalized and normalized in markers:
            match = re.match(r"^(\d+(?:\.\d+)*)\s+(.*)$", normalized)
            if match:
                rewritten.append(f"（{match.group(1)}）{match.group(2).strip()}")
                continue
        rewritten.append(line)
    return "\n".join(rewritten)


def _outline_source_key(item: dict) -> str:
    task_id = str(item.get("task_id") or "").strip()
    if task_id:
        return "task:" + task_id
    return "heading:" + str(item.get("number") or "") + " " + str(item.get("title") or "")


def _outline_title_key(title: str) -> str:
    return " ".join(str(title or "").split())


def _substantive_outline_body(body: str) -> bool:
    text = str(body or "").strip()
    return bool(text and text != "待补")


def migrate_outline_content(
    old_content: str,
    previous_outline: dict,
    cleaned: list[dict],
    skeleton_text: str,
    *,
    carried_orphans: list[dict] | None = None,
) -> dict:
    """按旧目录边界迁移正文，并把无法匹配到新目录的实质正文留在 orphaned_content。

    返回文本永远以新骨架为主；能按 task_id/标题匹配的节体原位回迁。匹配不上的
    旧节不静默丢弃：先保留为结构化孤本；用户后续重建同名标题时，回迁并消耗该孤本。"""
    from icg.domain.technical_volume import normalize_heading_line, ordered_outline_spans, outline_heading_markers, section_body_for

    previous_headings = list((previous_outline or {}).get("headings") or [])
    ordered = None
    if previous_headings and (old_content or "").strip():
        try:
            ordered = ordered_outline_spans(old_content, previous_outline)
        except DomainError as error:
            if (error.details or {}).get("reason") == "outline_boundary_ambiguous":
                raise  # Protect original text, never migrate guessed/empty section bodies.
    # Reparse with an unchanged visible directory must not reserialize a
    # user's written body (blank lines/formatting are data too). Only skip
    # migration if the real body still contains these headings in order.
    previous_keys = [normalize_heading_line(f"{item.get('number')} {item.get('title')}") for item in previous_headings]
    next_keys = [normalize_heading_line(f"{item.get('number')} {item.get('title')}") for item in cleaned]
    if previous_keys and previous_keys == next_keys and ordered is not None:
        return {"text": old_content or "", "orphaned_content": list(carried_orphans or [])}
    old_by_task = {
        str(item.get("task_id") or ""): item
        for item in previous_headings
        if item.get("task_id")
    }
    old_by_title: dict[str, list[dict]] = {}
    for item in previous_headings:
        if item.get("title"):
            old_by_title.setdefault(_outline_title_key(str(item.get("title") or "")), []).append(item)
    claiming_task_ids = {str(item["task_id"]) for item in cleaned if item.get("task_id")}
    carried = [dict(item) for item in carried_orphans or [] if isinstance(item, dict) and str(item.get("body") or "").strip()]
    carried_by_title: dict[str, list[int]] = {}
    for index, item in enumerate(carried):
        carried_by_title.setdefault(_outline_title_key(str(item.get("title") or "")), []).append(index)
    consumed_carried: set[int] = set()
    body_cache: dict[str, str] = {}

    def body_for(source: dict) -> str:
        key = _outline_source_key(source)
        if key not in body_cache:
            body_cache[key] = section_body_for(old_content or "", previous_outline or {}, source)
        return body_cache[key]

    new_markers = outline_heading_markers({"headings": cleaned})
    matched_sources: set[str] = set()
    preserved: dict[str, str] = {}
    for item in cleaned:
        title_key = _outline_title_key(str(item.get("title") or ""))
        source = old_by_task.get(str(item.get("task_id") or ""))
        if source is None:
            # A split preserves the former task id on one child. The ancestor
            # may retain its title, but must not copy the same text again.
            candidates = [candidate for candidate in old_by_title.get(title_key, [])
                          if str(candidate.get("task_id") or "") not in claiming_task_ids
                          and _outline_source_key(candidate) not in matched_sources]
            if len(candidates) == 1:
                source = candidates[0]
        body = ""
        if source and _outline_source_key(source) not in matched_sources:
            matched_sources.add(_outline_source_key(source))
            body = body_for(source)
        if not _substantive_outline_body(body):
            for orphan_index in reversed(carried_by_title.get(title_key) or []):
                if orphan_index in consumed_carried:
                    continue
                candidate = str(carried[orphan_index].get("body") or "")
                if _substantive_outline_body(candidate):
                    body = candidate
                    consumed_carried.add(orphan_index)
                    break
        if _substantive_outline_body(body):
            body = demote_colliding_body_lines(body, new_markers)
            # ISSUE-084 终验 P1-5 纵深防御：重排/换模后节号可能变化，迁移正文内嵌的
            # 模型硬编码子标题号必须按新节号同步重编，否则重排后倒挂告警永不消失。
            # 只对写作叶节（带 task/requirement 挂载）重编；章容器正文含子节结构标题，
            # 其编号由骨架行权威管理，绝不在此处改写。
            if item.get("task_id") or item.get("requirement_id"):
                from icg.domain.export_sanitizer import renumber_embedded_subheadings
                body = renumber_embedded_subheadings(body, str(item.get("number") or ""))
            preserved[str(item.get("number") or "") + " " + str(item.get("title") or "")] = body

    text = str(skeleton_text or "")
    if preserved:
        lines = text.splitlines()
        merged: list[str] = []
        for line in lines:
            merged.append(line)
            body = preserved.get(line.strip())
            if body:
                merged.append(body)
                merged.append("")
        text = "\n".join(merged).strip() + "\n"

    orphaned: list[dict] = []
    orphan_keys: set[str] = set()

    def append_orphan(record: dict) -> None:
        body = str(record.get("body") or "")
        if not _substantive_outline_body(body):
            return
        key = "|".join([
            str(record.get("number") or ""),
            _outline_title_key(str(record.get("title") or "")),
            body,
        ])
        if key in orphan_keys:
            return
        orphan_keys.add(key)
        orphaned.append(record)

    for index, item in enumerate(carried):
        if index not in consumed_carried:
            append_orphan(item)
    for source in previous_headings:
        key = _outline_source_key(source)
        if key in matched_sources:
            continue
        body = body_for(source)
        if not _substantive_outline_body(body):
            continue
        append_orphan({
            "number": str(source.get("number") or ""),
            "title": str(source.get("title") or ""),
            "task_id": str(source.get("task_id") or ""),
            "body": body,
            "reason": "heading_not_in_new_outline",
        })

    old_lines = str(old_content or "").splitlines()
    old_markers = outline_heading_markers(previous_outline or {})
    first_heading = next(
        (index for index, line in enumerate(old_lines) if normalize_heading_line(line) in old_markers),
        len(old_lines),
    )
    preamble = "\n".join(old_lines[:first_heading]).strip()
    if first_heading > 0 and _substantive_outline_body(preamble):
        # ISSUE-084 终验 P2-1：卷首导语（首个标题之前的正文）本来就属于卷首，
        # 大纲模式切换/重排后必须保留在迁移正文顶部，而不是丢进 orphaned_content 恢复列表。
        # 只有无法定位归属的正文段才进入孤池。导语前置于首个标题行之前，重复迁移幂等
        # （下次迁移时它仍位于首个标题之前，随迁移继续前滚，不会翻倍）。
        body_lines = text.splitlines()
        insert_at = next(
            (index for index, line in enumerate(body_lines) if normalize_heading_line(line) in new_markers),
            len(body_lines),
        )
        head = "\n".join(body_lines[:insert_at]).strip()
        tail = "\n".join(body_lines[insert_at:]).strip()
        if head:
            text = head + "\n\n" + preamble + "\n\n" + tail + ("\n" if tail else "")
        else:
            text = preamble + "\n\n" + tail + ("\n" if tail else "")
    return {"text": text, "orphaned_content": orphaned}


def detect_title(workflow: dict) -> str:
    """招标文件单独成行的标题优先。没有时用「服务方案」。"""
    for record in (workflow.get("files") or {}).values():
        for page in record.get("pages") or []:
            text = page if isinstance(page, str) else str(page.get("text") or "")
            for line in text.splitlines():
                matched = TITLE_LINE.match(line.strip())
                if matched:
                    return matched.group(1)
    return "服务方案"


def _sort_key(row: dict) -> tuple:
    text = row.get("text") or ""
    early = next((index for index, word in enumerate(EARLY) if word in text), len(EARLY))
    kind = 0 if row.get("section_kind") == "scoring" else 1
    return (early, kind, text)


def _spec_number(row: dict) -> str:
    path = row.get("section_path") or []
    return str(path[0]).strip() if path and path[0] else ""


def _number_key(value: str) -> tuple:
    parts = []
    for piece in value.split("."):
        try:
            parts.append((0, int(piece)))
        except ValueError:
            parts.append((1, piece))
    return tuple(parts)


def assign_numbers(items: list[dict]) -> list[dict]:
    """按 1～4 级顺序重新编号；跳级时自动补齐中间计数。"""
    counters = [0, 0, 0, 0]
    cleaned: list[dict] = []
    for item in items:
        level = int(item.get("level") or 0)
        if level not in (1, 2, 3, 4):
            raise DomainError(422, "VALIDATION_ERROR", "目录级别只能是一至四级。")
        for ancestor in range(level - 1):
            if counters[ancestor] == 0:
                counters[ancestor] = 1
        counters[level - 1] += 1
        for deeper in range(level, 4):
            counters[deeper] = 0
        number = ".".join(str(counters[index]) for index in range(level))
        node = {
            "level": level,
            "number": number,
            "title": item["title"],
            "requirement_id": item.get("requirement_id"),
            "task_id": item.get("task_id"),
            "requirement_ids": list(item.get("requirement_ids") or ([] if not item.get("requirement_id") else [item["requirement_id"]])),
            "score_refs": list(item.get("score_refs") or []),
            "mount_ids": list(item.get("mount_ids") or []),
            "constraint_ids": list(item.get("constraint_ids") or []),
        }
        for key in ("rendering_genre", "form_template_id", "scoring_item_id", "score_weight", "word_budget", "required_phrases", "grading_rubric", "requirement_anchor_id", "requirement_anchor_root", "requirement_anchor_binding_title", "secondary_scoring_item_ids"):
            if item.get(key) not in (None, "", [], {}):
                node[key] = item.get(key)
        cleaned.append(node)
    return enforce_leaf_mounts(cleaned)


def _is_leaf_at(headings: list[dict], index: int) -> bool:
    return index + 1 >= len(headings) or int(headings[index + 1].get("level") or 1) <= int(headings[index].get("level") or 1)


def enforce_leaf_mounts(headings: list[dict]) -> list[dict]:
    """结构不变量：拥有子章节的父节点绝不挂载条款、绝不生成写作任务（ISSUE-061）。
    父节点上的挂载一律下推到其首个叶子后代（保持顺序、去重）；没有叶子后代时
    挂载判无效退回未挂载池，由 confirm_directory 409 闸门与人工兜底，绝不留在父节点上。"""
    for index, item in enumerate(headings):
        if _is_leaf_at(headings, index):
            continue
        rids = list(item.get("requirement_ids") or [])
        if not rids and item.get("requirement_id"):
            rids = [item["requirement_id"]]
        extras = list(item.get("score_refs") or []) + list(item.get("mount_ids") or []) + list(item.get("constraint_ids") or [])
        if not rids and not extras and not item.get("task_id"):
            continue
        descendant = None
        base_level = int(item.get("level") or 1)
        for follow in range(index + 1, len(headings)):
            level = int(headings[follow].get("level") or 1)
            if level <= base_level:
                break
            if _is_leaf_at(headings, follow):
                descendant = headings[follow]
                break
        if descendant is not None and rids:
            merged = list(descendant.get("requirement_ids") or [])
            for rid in rids:
                if rid and rid not in merged:
                    merged.append(rid)
            descendant["requirement_ids"] = merged
            descendant["requirement_id"] = merged[0] if merged else None
        for key in ("score_refs", "mount_ids", "constraint_ids"):
            values = list(item.get(key) or [])
            if not values:
                continue
            if descendant is not None:
                target = list(descendant.get(key) or [])
                for value in values:
                    if value and value not in target:
                        target.append(value)
                descendant[key] = target
        item["requirement_ids"] = []
        item["requirement_id"] = None
        item["task_id"] = None
        item["score_refs"] = []
        item["mount_ids"] = []
        item["constraint_ids"] = []
    return headings


def arrange(rows: list[dict]) -> list[dict]:
    """动态 1～4 级目录：规范编号按树展开，评分主观分作叶子；不写死教程六块。"""
    numbered = [row for row in rows if _spec_number(row)]
    scoring = [row for row in rows if not _spec_number(row)]
    drafted: list[dict] = []
    seen_ancestors: set[str] = set()

    if numbered:
        drafted.append({"level": 1, "title": "技术规范响应", "requirement_id": None})
        for row in sorted(numbered, key=lambda item: _number_key(_spec_number(item))):
            number = _spec_number(row)
            parts = number.split(".")
            for depth in range(1, len(parts)):
                ancestor = ".".join(parts[:depth])
                if ancestor in seen_ancestors:
                    continue
                seen_ancestors.add(ancestor)
                drafted.append({
                    "level": min(depth + 1, 3),
                    "title": ancestor,
                    "requirement_id": None,
                })
            drafted.append({
                "level": min(len(parts) + 1, 4),
                "title": row.get("text") or number,
                "requirement_id": row.get("id"),
            })
            seen_ancestors.add(number)

    if scoring:
        drafted.append({
            "level": 1,
            "title": "评分主观分响应",
            "requirement_id": None,
        })
        for row in sorted(scoring, key=_sort_key):
            drafted.append({
                "level": 2,
                "title": row.get("text") or "",
                "requirement_id": row.get("id"),
            })

    if not drafted:
        return []
    # 规则草稿标题去重：同源条款常抽出同名行（如两处「运维服务范围」），
    # 重复章名会让目录校验 duplicate_titles 失败、确认被 409 拦截；同名叶子按出现顺序加序号后缀。
    counts: dict[str, int] = {}
    for item in drafted:
        title = str(item.get("title") or "")
        counts[title] = counts.get(title, 0) + 1
        if counts[title] > 1:
            item["title"] = f"{title}（{counts[title]}）"
    return assign_numbers(drafted)


def render(headings: list[dict]) -> str:
    lines = [f"{item['number']} {item['title']}" for item in headings]
    return ("\n".join(lines) + "\n") if lines else ""


def _clauses(workflow: dict) -> list[dict]:
    return [
        row for row in (workflow.get("requirements") or {}).values()
        # merged_into 短条款统一排除：目录校验、未挂载池与确认门禁只对保留的完整句记账，
        # 不得让已并入的短条款再占一个挂载名额或制造假「未挂载」拦截。
        if row.get("technical_clause") and row.get("status") != "rejected" and not row.get("merged_into")
    ]


def _chapter(state: Any, project_id: str, title: str) -> Chapter:
    chapters = [chapter for chapter in state.chapters.values()
                if chapter.project_id == project_id and chapter.volume == "technical"]
    if chapters:
        return chapters[0]
    chapter = Chapter(new_id("chapter"), project_id, title, "technical", "")
    state.chapters[chapter.id] = chapter
    return chapter


def write_outline_body(state: Any, chapter: Chapter, content: str, *,
                       actor_id: str = "system", now: float | None = None) -> bool:
    """Commit structure-induced body edits using the same chapter revision/history contract.

    The enclosing project transaction owns project revision and workflow writes.
    Preserve all private drafts so base-revision mismatch leads to the existing
    old-draft recovery UI and optimistic-lock rejection, never auto-overwrite.
    Legacy chapter bodies written without history are snapshotted before migration.
    """
    if (chapter.content or "") == content:
        return False
    from time import time
    from icg.domain.paragraph_keys import ensure as ensure_paragraphs

    stamp = iso_time(time() if now is None else now)
    previous_revision = int(getattr(chapter, "revision", 1) or 1)
    if not hasattr(chapter, "versions"):
        chapter.versions = []
    versions = chapter.versions
    latest = versions[-1] if versions else None
    latest_revision = int((latest or {}).get("revision") or 0)
    revision = max(previous_revision, latest_revision)
    if latest is None or latest_revision != previous_revision or (latest.get("content") or "") != (chapter.content or ""):
        # Never overwrite an older history record sharing the same revision
        # (pre-rc4 unversioned writes). Give the actual live body a distinct,
        # monotonic snapshot, then commit the new structure as the next version.
        revision = max(revision, latest_revision + 1)
        versions.append({"revision": revision, "content": chapter.content or "",
                         "actor_id": "system", "created_at": stamp,
                         "note": "目录更新前正式正文快照"})
    chapter.content = content
    chapter.revision = revision + 1
    versions.append({"revision": chapter.revision, "content": content, "actor_id": actor_id,
                     "created_at": stamp, "source": "system_generated", "note": "目录更新迁移正式正文"})
    ensure_paragraphs(chapter)
    stale = [uid for uid, draft in (getattr(chapter, "drafts", {}) or {}).items()
             if draft.base_revision == previous_revision]
    if stale:
        from icg.domain.notifications import notify
        notify(state, stale, "draft_expired", f"「{chapter.title}」的目录和正文已更新",
               f"当前正式正文为 v{chapter.revision}；你的旧草稿已保留，请核对合并后再改。",
               now=stamp, project_id=chapter.project_id, target_id=chapter.id)
    if hasattr(state, "audit"):
        state.audit.append({"id": new_id("event"), "action": "version.outline_migrate",
                            "actor_id": actor_id, "project_id": chapter.project_id,
                            "chapter_id": chapter.id, "revision": chapter.revision, "at": stamp,
                            "details": {"from_revision": previous_revision}})
    return True


def apply_technical_outline(state: Any, project_id: str, workflow: dict, model=None, *,
                            actor_id: str = "system", now: float | None = None) -> None:
    """抽出条款后建 ResponseTask + 主题目录草稿。已写的正文不覆盖。"""
    if model is not None:
        workflow["tree_model"] = model
    try:
        _fill_technical_outline(state, project_id, workflow, actor_id=actor_id, now=now)
    finally:
        # 工作流整份进 JSON。模型对象留下去时，MySQL 编码会抛 TypeError。
        workflow.pop("tree_model", None)


def _fill_technical_outline(state: Any, project_id: str, workflow: dict, *,
                            actor_id: str = "system", now: float | None = None) -> None:
    rows = _clauses(workflow)
    if not rows:
        workflow.pop("technical_outline", None)
        workflow.pop("response_tasks", None)
        return
    title = detect_title(workflow)
    from icg.domain.technical_digest_outline import plan_technical_outline
    plan = plan_technical_outline(workflow, model=workflow.get("tree_model"))
    headings = plan["headings"]
    if not headings:
        # 模型两阶段规划明确失败：绝不以空骨架覆盖已有目录草稿/正文，失败原因已落在 workflow 上。
        outline = workflow.get("technical_outline")
        if isinstance(outline, dict):
            outline["outline_source"] = workflow.get("outline_source") or outline.get("outline_source") or ""
            outline["tree_model_failed"] = bool(workflow.get("tree_model_failed"))
            outline["outline_reason"] = workflow.get("outline_reason") or ""
        return
    text = render(headings)
    chapter = _chapter(state, project_id, title)
    previous = (workflow.get("technical_outline") or {}).get("text") or ""
    current = chapter.content or ""
    old_outline = workflow.get("technical_outline") or {}
    orphans = list(old_outline.get("orphaned_content") or [])
    if current.strip() and current != previous:
        # The same migration path is used by the asynchronous orchestrator.
        # Without it the direct planner could publish new headings over old text.
        migration = migrate_outline_content(current, old_outline, headings, text, carried_orphans=orphans)
        next_content = migration["text"]
        orphans = migration["orphaned_content"]
        pending = list(workflow.get("needs_regeneration") or [])
        if chapter.id not in pending:
            pending.append(chapter.id)
        workflow["needs_regeneration"] = pending
    else:
        next_content = text
    write_outline_body(state, chapter, next_content, actor_id=actor_id, now=now)
    chapter.title = title
    for row in rows:
        row["chapter_id"] = chapter.id
    for task in (workflow.get("response_tasks") or {}).values():
        task["chapter_id"] = chapter.id
    workflow["chapter_order"] = [chapter.id]
    workflow["technical_outline"] = {
        "title": title,
        "chapter_id": chapter.id,
        "text": text,
        "outline_mode": workflow.get("outline_mode") or "topic",
        "outline_mode_reason": workflow.get("outline_mode_reason") or "",
        "headings": headings,
        "orphaned_content": orphans,
        "plan_validation": plan["validation"],
        "outline_source": workflow.get("outline_source") or "rule",
        "tree_model_failed": bool(workflow.get("tree_model_failed")),
        "outline_reason": workflow.get("outline_reason") or "",
    }


def _leaf_titles(content: str) -> set[str]:
    found = set()
    for line in (content or "").splitlines():
        matched = HEADING_LINE.match(line.strip())
        if matched:
            found.add(matched.group(2).strip())
    return found


def _mountable_clauses(workflow: dict) -> list[dict]:
    # ISSUE-076 T02：可挂载判定唯一口径委托 technical_scope，严禁本地再写一份过滤条件。
    from icg.domain.technical_scope import mount_candidates
    return mount_candidates(workflow)


def unassigned_pool(workflow: dict, headings: list[dict] | None = None) -> list[dict]:
    """返回当前目录中尚未挂载的评分点与技术要求（未挂载池）。"""
    items = headings if headings is not None else ((workflow.get("technical_outline") or {}).get("headings") or [])
    from icg.domain.technical_scope import primary_requirement_ids
    mounted = primary_requirement_ids(items)
    out: list[dict] = []
    for row in _mountable_clauses(workflow):
        rid = str(row.get("id") or "")
        if not rid or rid in mounted:
            continue
        source = row.get("source") or {}
        out.append({
            "requirement_id": rid,
            "digest_id": str(row.get("digest_id") or ""),
            "kind": "scoring" if row.get("section_kind") == "scoring" else "tech",
            "text": str(row.get("extracted_summary") or row.get("text") or ""),
            "score_item": str(row.get("score_item") or ""),
            "score": row.get("score") if isinstance(row.get("score"), (int, float)) else None,
            "source_page": source.get("page") or row.get("page"),
            "pool_origin": str(row.get("pool_origin") or ""),
        })
    return out


def uncovered(state: Any, project_id: str, workflow: dict) -> list[dict]:
    """未覆盖条款的精确差集（ISSUE-076 T02）。

    旧实现用条款原文去匹配短章节标题，几乎全量假阳性。统一口径：
    - 正文与目录文本一致（含改名后仍一致）：目录全部节点的挂载集合为 linked；
    - 正文被改过：逐个目录节点判定其「编号 标题」行是否仍存在于正文——存在的节点
      挂载计入 linked（用户在编辑台删掉标题行 → 该节条款重新算缺失，保留原意）；
    - missing = 可挂载条款（technical_scope 唯一口径）中 id 不在 linked 的行。
    """
    from icg.domain.technical_scope import primary_requirement_ids
    outline = workflow.get("technical_outline") or {}
    chapter = state.chapters.get(outline.get("chapter_id") or "")
    content = chapter.content if chapter is not None else ""
    stored = (outline.get("text") or "").strip()
    clauses = _mountable_clauses(workflow)
    headings = outline.get("headings") or []
    if content.strip() == stored and stored:
        linked = primary_requirement_ids(headings)
        return [row for row in clauses if str(row.get("id") or "") not in linked]
    content_lines = {line.strip() for line in (content or "").splitlines() if line.strip()}
    surviving = [
        item for item in headings
        if f"{item.get('number')} {item.get('title')}".strip() in content_lines
    ]
    linked = primary_requirement_ids(surviving)
    return [row for row in clauses if str(row.get("id") or "") not in linked]


def _sync_response_tasks(workflow: dict, headings: list[dict], chapter_id: str) -> None:
    """按最新目录节点同步维护 response_tasks：删掉的章节移出孤儿任务，新挂接章节补建任务。"""
    reqs = workflow.get("requirements") or {}
    existing_tasks = dict(workflow.get("response_tasks") or {})
    rejection_ids = [
        row["id"] for row in reqs.values()
        if row.get("is_rejection_criterion") and row.get("technical_clause")
        and row.get("requirement_type") != "qualification" and row.get("status") != "rejected"
    ]
    next_tasks: dict[str, dict] = {}
    used_task_ids: set[str] = set()

    for idx, item in enumerate(headings):
        is_leaf = idx + 1 >= len(headings) or headings[idx + 1]["level"] <= item["level"]
        if not is_leaf:
            # 父节点绝不兼作叶子任务：挂载已在 assign_numbers/enforce_leaf_mounts 下推，
            # 这里兜底清掉任何残留的父节点任务痕迹，plan_validation 与任务构建才一致。
            item["task_id"] = None
            item["requirement_id"] = None
            item["requirement_ids"] = []
            continue
        rids = list(item.get("requirement_ids") or [])
        if not rids and item.get("requirement_id"):
            rids = [item["requirement_id"]]
        if not rids and not (is_leaf and item.get("task_id") in existing_tasks):
            item["task_id"] = None
            continue
        candidate_tid = str(item.get("task_id") or "").strip()
        if not candidate_tid or candidate_tid in used_task_ids:
            candidate_tid = new_id("task")
        used_task_ids.add(candidate_tid)
        item["task_id"] = candidate_tid
        item["requirement_ids"] = rids
        item["requirement_id"] = rids[0] if rids else None
        old = existing_tasks.get(candidate_tid)
        default_points = [
            str((reqs.get(rid) or {}).get("extracted_summary") or (reqs.get(rid) or {}).get("text") or "")
            for rid in rids if reqs.get(rid)
        ]
        if old is not None and set(old.get("requirement_ids") or []) == set(rids):
            next_tasks[candidate_tid] = {
                **old,
                "title": item["title"],
                "theme": item["title"],
                "outline_number": item["number"],
                "requirement_ids": rids,
                "chapter_id": chapter_id,
            }
        else:
            next_tasks[candidate_tid] = {
                "task_id": candidate_tid,
                "title": item["title"],
                "theme": item["title"],
                "requirement_ids": rids,
                "response_strategy": "point_by_point",
                "response_points": default_points,
                "digest_refs": sorted({
                    str((reqs.get(rid) or {}).get("digest_id") or "")
                    for rid in rids if (reqs.get(rid) or {}).get("digest_id")
                }),
                "rejection_requirement_ids": list(rejection_ids),
                "constraint_ids": [],
                "generation_status": "pending",
                "response_status": "not_started",
                "verification_status": "unchecked",
                "outline_number": item["number"],
                "chapter_id": chapter_id,
            }
        metadata_keys = ("rendering_genre", "form_template_id", "scoring_item_id", "score_weight", "word_budget", "required_phrases", "grading_rubric", "requirement_anchor_id", "requirement_anchor_root", "requirement_anchor_binding_title", "secondary_scoring_item_ids")
        for key in metadata_keys:
            next_tasks[candidate_tid].pop(key, None)
        for key in metadata_keys:
            if item.get(key) not in (None, "", [], {}):
                next_tasks[candidate_tid][key] = item.get(key)
    workflow["response_tasks"] = next_tasks


def _obsolete_narrative_leaf(heading: dict, next_heading: dict | None, active_ids: set[str]) -> bool:
    if next_heading is not None and int(next_heading.get("level") or 0) > int(heading["level"]):
        return False
    attached_ids = set(heading.get("requirement_ids") or [])
    if heading.get("requirement_id"):
        attached_ids.add(heading["requirement_id"])
    return bool(
        attached_ids and attached_ids.isdisjoint(active_ids)
        and heading.get("rendering_genre", "narrative") == "narrative"
        and not heading.get("form_template_id") and not heading.get("scoring_item_id")
    )


def replace_outline(state: Any, project_id: str, workflow: dict, headings: list[dict], title: str | None = None, *,
                    actor_id: str = "system", now: float | None = None) -> Chapter:
    """按页面上的顺序和级别重排目录（1～4 级），同步更新 response_tasks 与未挂载池。已确认的目录改过之后要重新确认。"""
    outline = workflow.get("technical_outline") or {}
    chapter = state.chapters.get(outline.get("chapter_id") or "")
    if chapter is None:
        raise DomainError(409, "REQUIREMENT_NOT_READY", "目录还没有排出来。")
    known = {row.get("id") for row in _clauses(workflow)}
    # ISSUE-084 §7.2 风险 1：旧前端保存目录时不知道新增体裁/评分元数据，
    # 未显式传入的字段必须按 task_id（优先）或标题从上一版目录继承，防止保存即洗空。
    previous_headings = list(outline.get("headings") or [])
    previous_by_task = {
        str(old.get("task_id") or ""): old for old in previous_headings if old.get("task_id")
    }
    previous_by_title = {
        str(old.get("title") or ""): old for old in previous_headings if old.get("title")
    }
    metadata_keys = ("rendering_genre", "form_template_id", "scoring_item_id", "score_weight", "word_budget", "required_phrases", "grading_rubric", "requirement_anchor_id", "requirement_anchor_root", "requirement_anchor_binding_title", "secondary_scoring_item_ids")
    drafted: list[dict] = []
    for index, item in enumerate(headings):
        text = str(item.get("title") or "").strip()
        source = previous_by_task.get(str(item.get("task_id") or "")) or previous_by_title.get(text) or {}
        inherited: dict[str, Any] = {}
        for key in metadata_keys:
            if key in ("requirement_anchor_id", "requirement_anchor_root", "requirement_anchor_binding_title", "secondary_scoring_item_ids"):
                if source.get(key) not in (None, "", [], {}):
                    inherited[key] = source[key]
            elif key in item:
                if item.get(key) not in (None, "", [], {}):
                    inherited[key] = item.get(key)
            elif source.get(key) not in (None, "", [], {}):
                inherited[key] = source.get(key)
        if not text:
            raise DomainError(422, "VALIDATION_ERROR", "目录标题不能为空。")
        level = int(item.get("level") or 0)
        if level not in (1, 2, 3, 4):
            raise DomainError(422, "VALIDATION_ERROR", "目录级别只能是一至四级。")
        next_heading = headings[index + 1] if index + 1 < len(headings) else None
        if _obsolete_narrative_leaf({**item, **inherited}, next_heading, known):
            continue
        requirement_id = item.get("requirement_id") or None
        if requirement_id not in known:
            requirement_id = None
        requirement_ids: list[str] = []
        for rid in item.get("requirement_ids") or []:
            if rid in known and rid not in requirement_ids:
                requirement_ids.append(rid)
        if requirement_id and requirement_id not in requirement_ids:
            requirement_ids = [requirement_id, *requirement_ids]
        if not requirement_id and requirement_ids:
            requirement_id = requirement_ids[0]
        drafted.append({
            "level": level,
            "title": text,
            "requirement_id": requirement_id,
            "task_id": item.get("task_id"),
            "requirement_ids": requirement_ids,
            **inherited,
        })
    if not drafted:
        raise DomainError(422, "VALIDATION_ERROR", "目录至少留一条。")
    cleaned = assign_numbers(drafted)
    # ISSUE-076 T02 删章退回门禁：被删/换节章节退回未挂载池的条款打 pool_origin=user_removed，
    # 自动兜底挂载绝不再次挂走（confirm_directory 保持 409）；人工新挂/换节的挂载标 mount_origin=manual。
    from icg.domain.technical_scope import linked_requirement_ids
    previous_linked = linked_requirement_ids((previous_outline_headings := (workflow.get("technical_outline") or {}).get("headings") or []))
    next_linked = linked_requirement_ids(cleaned)
    removed_ids = previous_linked - next_linked
    added_ids = next_linked - previous_linked
    reqs = workflow.get("requirements") or {}
    for rid in removed_ids:
        row = reqs.get(rid)
        if isinstance(row, dict):
            row["pool_origin"] = "user_removed"
            row.pop("mount_origin", None)
    for rid in added_ids:
        row = reqs.get(rid)
        if isinstance(row, dict) and row.get("mount_origin") != "auto":
            row["mount_origin"] = "manual"
            row.pop("pool_origin", None)
    _sync_response_tasks(workflow, cleaned, chapter.id)
    if title and title.strip():
        chapter.title = title.strip()
    skeleton_text = render(cleaned)
    # 已生成正文保留：目录重排/重挂不得静默丢弃节体（真机数据丢失根因）。
    # 能按 task_id/标题匹配的正文迁回新节；删掉的标题若已有实质正文，结构化保留为
    # orphaned_content，用户重建同名标题时自动回迁，绝不用空骨架冲掉原始 chapter.content。
    # technical_outline.text 保持纯目录骨架；chapter.content 才承载迁移后的正文。
    # 两者混写会让后续重建把「正文等于目录文本」误判成未编辑骨架并再次覆盖正文。
    previous_outline = workflow.get("technical_outline") or {}
    migration = migrate_outline_content(
        chapter.content or "",
        previous_outline,
        cleaned,
        skeleton_text,
        carried_orphans=list(previous_outline.get("orphaned_content") or []),
    )
    orphaned_content = migration["orphaned_content"]
    write_outline_body(state, chapter, migration["text"], actor_id=actor_id, now=now)
    workflow["plan_confirmed"] = False
    previous = workflow.get("technical_outline") or {}
    # plan_validation 必须对最终合并树重算（ISSUE-061）：人工重排/重挂后旧校验快照
    # 与目录事实脱节，会出现「已挂载却仍报未挂载/未映射」的矛盾结论。
    from icg.domain.technical_response_plan import validate_plan
    rows = [row for row in (workflow.get("requirements") or {}).values()
            if row.get("technical_clause") and row.get("status") != "rejected"]
    validation_tasks = [
        task for task in (workflow.get("response_tasks") or {}).values()
        if task.get("requirement_ids") or (
            not task.get("scoring_item_id")
            and str(task.get("rendering_genre") or "narrative") not in ("commitment_letter", "deviation_table")
        )
    ]
    validation = validate_plan(rows, validation_tasks, cleaned)
    from icg.domain.technical_blueprint import attach_outline_warnings
    from icg.domain.outline_capacity import capacity_diagnostics
    validation = attach_outline_warnings(validation, cleaned)
    validation["capacity"] = capacity_diagnostics(workflow, cleaned, list((workflow.get("response_tasks") or {}).values()))
    if not validation["capacity"]["passed"]:
        validation.setdefault("issues", []).append("目录挂载容量不足或存在重复主响应")
        validation["passed"] = False
    from icg.domain.requirement_mirror_outline import attach_audit
    from icg.domain.technical_digest_outline import narrative_digest
    prior_anchor_plan = ((previous.get("plan_validation") or {}).get("anchor_audit") or
                         previous.get("outline_source") == "requirement_mirror")
    if prior_anchor_plan:
        attach_audit(narrative_digest(workflow, workflow.get("tender_digest") or {}), {"headings": cleaned, "validation": validation},
                     score_first=(previous.get("outline_mode") or workflow.get("outline_mode")) == "scoring_mirror")
        if "anchor_audit" not in validation:
            old_audit = (previous.get("plan_validation") or {}).get("anchor_audit") or {}
            validation["anchor_audit"] = {**old_audit, "passed": False}
            validation.setdefault("issues", []).append("原文需求清单版本已变化，需重新编排")
            validation["passed"] = False
    workflow["plan_validation"] = validation
    workflow["technical_outline"] = {
        "title": chapter.title,
        "chapter_id": chapter.id,
        "text": skeleton_text,
        "outline_mode": previous.get("outline_mode") or workflow.get("outline_mode") or "topic",
        "outline_mode_reason": previous.get("outline_mode_reason") or workflow.get("outline_mode_reason") or "",
        "headings": cleaned,
        "orphaned_content": orphaned_content,
        "plan_validation": validation,
        "outline_source": previous.get("outline_source") or workflow.get("outline_source") or "",
        "tree_model_failed": bool(previous.get("tree_model_failed") or workflow.get("tree_model_failed")),
        "outline_reason": previous.get("outline_reason") or workflow.get("outline_reason") or "",
    }
    return chapter


def require_model_outline_ready(workflow: dict) -> None:
    from icg.domain.technical_chapter_tree import TREE_PENDING

    outline = workflow.get("technical_outline") or {}
    if (workflow.get("tree_model_failed") or outline.get("tree_model_failed")
            or workflow.get("outline_reason") == TREE_PENDING or workflow.get("outline_mode_refresh_token")):
        raise DomainError(
            409, "REQUIREMENT_NOT_READY", "模型目录尚未成功生成，请等待编排完成或重新运行模型目录。",
            {"outline_reason": workflow.get("outline_reason") or outline.get("outline_reason") or "",
             "outline_model_error": workflow.get("outline_model_error") or {}},
        )


def confirm_directory(
    state: Any,
    principal: Any,
    project_id: str,
    workflow: dict,
    *,
    now: float,
    allow_unassigned: bool = False,
    auto_mount_unassigned: bool = False,
    acknowledge_scoring_missing: bool = False,
) -> Chapter:
    from icg.domain.workflow_guards import require_parse_confirmed
    require_parse_confirmed(workflow)
    require_model_outline_ready(workflow)
    if not _clauses(workflow):
        raise DomainError(409, "REQUIREMENTS_EMPTY", "还没有抽出技术条款，不能确认目录。")
    outline = workflow.get("technical_outline") or {}
    chapter = state.chapters.get(outline.get("chapter_id") or "")
    if chapter is None:
        raise DomainError(409, "REQUIREMENT_NOT_READY", "目录还没有排出来。")

    # ISSUE-076：评分表零命中门禁——原文存在评标/评分章节信号但结构化抽取（含 LLM 兜底）仍为 0 行时，
    # 绝不静默以 0 评分点进入写作；人工显式确认后放行。
    if workflow.get("scoring_extract_missing") and not acknowledge_scoring_missing:
        audit = workflow.get("scoring_extract_audit") or {}
        catalog_audit = workflow.get("scoring_catalog_audit") or {}
        raise DomainError(
            409,
            "SCORING_EXTRACT_MISSING",
            "评分原文覆盖不完整或存在待核验分值，请重新解析或显式确认后仅继续内部草稿。",
            {"signal_pages": list(audit.get("signal_pages") or []), "scoring_extract_audit": audit,
             "scoring_catalog_audit": catalog_audit},
        )

    # Structural cleanup can also be reached by the internal readiness
    # checks without a user. Attribute a system migration accurately instead
    # of dereferencing a missing principal. This is *not* approval authority.
    confirmer = getattr(principal, "user", None)
    migration_actor = getattr(confirmer, "id", None) or "system"
    headings = list(outline.get("headings") or [])
    active_ids = {row["id"] for row in _clauses(workflow)}
    retained = [
        heading for index, heading in enumerate(headings)
        if not _obsolete_narrative_leaf(
            heading, headings[index + 1] if index + 1 < len(headings) else None, active_ids,
        )
    ]
    if len(retained) < len(headings):
        chapter = replace_outline(state, project_id, workflow, retained, outline.get("title"), actor_id=migration_actor, now=now)
        outline = workflow.get("technical_outline") or {}
    if any(issue.startswith("空任务 ") for issue in (outline.get("plan_validation") or workflow.get("plan_validation") or {}).get("issues", [])):
        raise DomainError(409, "MATRIX_MAPPING_MISSING", "目录仍包含空挂载技术任务，请重新生成目录或修正挂载。")

    pool = unassigned_pool(workflow, outline.get("headings") or [])
    if pool:
        # ISSUE-076 T02：用户删章退回项（pool_origin=user_removed）是防误删漏响安全门禁——
        # 自动挂载绝不再次挂走，保持 409 由人工显式处理；其余池内条款走确定性自动挂载。
        reqs = workflow.get("requirements") or {}
        user_removed_ids = [
            item["requirement_id"] for item in pool
            if str((reqs.get(item["requirement_id"]) or {}).get("pool_origin") or "") == "user_removed"
        ]
        if auto_mount_unassigned and not user_removed_ids:
            from icg.domain.outline_auto_mount import auto_mount_remaining

            current_headings = [dict(h) for h in (outline.get("headings") or [])]
            tasks = list((workflow.get("response_tasks") or {}).values())
            auto_mount_remaining(workflow, current_headings, tasks)
            chapter = replace_outline(state, project_id, workflow, current_headings, outline.get("title"), actor_id=migration_actor, now=now)
            outline = workflow.get("technical_outline") or {}
            pool = unassigned_pool(workflow, outline.get("headings") or [])
        if pool and not allow_unassigned:
            details: dict = {"unassigned_requirements": pool}
            if user_removed_ids:
                details["user_removed_requirement_ids"] = user_removed_ids
            raise DomainError(
                409,
                "MATRIX_MAPPING_MISSING",
                f"还有 {len(pool)} 条评分点或技术要求未挂载到目录，请先挂载到章节或确认忽略。",
                details,
            )

    from icg.domain.outline_capacity import capacity_diagnostics
    capacity = capacity_diagnostics(workflow, outline.get("headings") or [],
                                    list((workflow.get("response_tasks") or {}).values()))
    if not capacity["passed"]:
        raise DomainError(
            409, "MATRIX_MAPPING_MISSING",
            "目录挂载容量不足或存在重复主响应，请拆分超载章节或修正挂载后再确认。",
            {"capacity": capacity},
        )
    # Origin-tagged source anchors must survive editing, even if rows still
    # exist in other headings or the user tries to ignore unassigned items.
    from icg.domain.requirement_mirror_outline import active_anchors, anchor_audit
    from icg.domain.technical_digest_outline import narrative_digest
    current_digest = narrative_digest(workflow, workflow.get("tender_digest") or {})
    previous_audit = (outline.get("plan_validation") or workflow.get("plan_validation") or {}).get("anchor_audit") or {}
    prior_anchor_plan = bool(previous_audit) or outline.get("outline_source") == "requirement_mirror"
    planned_anchor_ids = ({str(entry.get("anchor_id") or "") for entry in previous_audit.get("anchors") or []}
                          or {anchor["id"] for anchor in active_anchors(current_digest)})
    audit = None
    check_digest = current_digest
    # A fact-backed independent source anchor has no narrative leaf. Still
    # check that its confirmed source proof remains current at confirmation;
    # a changed/revoked fact must not disappear simply because no mirror exists.
    if prior_anchor_plan or current_digest.get("requirement_anchors"):
        from icg.domain.technical_source_map import build_source_map
        current_source = build_source_map(workflow, current_digest)
        check_digest = {**current_digest, "requirement_anchors": current_source["requirement_anchors"]}
        unresolved = [anchor["id"] for anchor in active_anchors(check_digest) if anchor.get("status") != "verified"]
        if unresolved:
            raise DomainError(409, "MATRIX_MAPPING_MISSING", "显性原文需求锚点尚未核验，请核对原文及事实。",
                              {"unresolved_anchor_ids": unresolved})
    if prior_anchor_plan or (planned_anchor_ids and any(h.get("requirement_anchor_id") for h in outline.get("headings") or [])):
        # Refresh only the source projection, without rewriting persisted
        # matrix or score facts during validation.
        audit = anchor_audit(check_digest, outline.get("headings") or [],
                             score_first=(outline.get("outline_mode") or workflow.get("outline_mode")) == "scoring_mirror")
        live_anchor_ids = {anchor["id"] for anchor in active_anchors(check_digest)}
        if live_anchor_ids != planned_anchor_ids:
            audit["passed"] = False
            audit["changed_source_anchor_ids"] = sorted(live_anchor_ids ^ planned_anchor_ids)
        if not audit["passed"]:
            raise DomainError(409, "MATRIX_MAPPING_MISSING", "显性原文需求锚点未完整保留，请核对目录或重新生成。",
                              {"anchor_audit": audit})
    # Only a real caller may confirm/freeze a writing plan. The public route
    # already authenticates and authorizes the project mutation; this guard
    # keeps internal readiness checks from turning a system actor into a signer.
    if not getattr(confirmer, "id", None):
        raise DomainError(403, "FORBIDDEN", "确认目录必须由具备权限的用户操作。")

    # Persist the capacity contract consumed by the actual generation prompt
    # guard; a manual re-confirm must not remove that safety check.
    validation = dict(outline.get("plan_validation") or workflow.get("plan_validation") or {})
    validation["capacity"] = capacity
    if audit is not None:
        validation["anchor_audit"] = audit
    outline["plan_validation"] = validation
    workflow["plan_validation"] = validation

    from icg.domain.technical_fact_sheet import freeze_global_fact_sheet
    from icg.domain.commitment_ledger import freeze_commitment_ledger
    from icg.domain.evidence_gate import enterprise_materials_view

    freeze_commitment_ledger(workflow, now=now, materials=enterprise_materials_view(state, project_id, workflow))
    freeze_global_fact_sheet(state, project_id, workflow, now=now)
    stamped = iso_time(now)
    saved = {
        "id": chapter.id, "fact_ids": [], "writing_points": "", "target_length": None,
        "confirmed_by": confirmer.id, "confirmed_by_name": confirmer.name,
        "confirmed_at": stamped, "confirmed_input_fingerprint": None,
        "confirmation_pending": False,
    }
    workflow["plan_confirmed"] = True
    workflow["outline_revision"] = int(workflow.get("outline_revision") or 0) + 1
    workflow["writing_plan"] = {
        "confirmed_by": confirmer.id,
        "confirmed_by_name": confirmer.name,
        "confirmed_at": stamped,
        "chapters": {chapter.id: saved},
    }
    # 确认时冻结节点 ↔ 挂接要求快照，供生成阶段使用。
    workflow["technical_outline_snapshot"] = {
        "title": outline.get("title") or chapter.title,
        "chapter_id": chapter.id,
        "headings": list(outline.get("headings") or []),
        "confirmed_at": stamped,
    }
    saved["confirmed_input_fingerprint"] = writing_source_fingerprint(state, project_id, chapter.id)
    return chapter


def public_rag_audit(workflow: dict) -> list[dict]:
    return [item for item in (workflow.get("technical_rag_audit") or []) if isinstance(item, dict)]


def public_tender_index(raw: Any) -> dict[str, Any] | None:
    """工作区只带索引名和片数。页正文留在 workflow，不进响应。"""
    if not isinstance(raw, dict):
        return None
    chunks = raw.get("chunks") if isinstance(raw.get("chunks"), list) else []
    count = raw.get("chunk_count")
    if not isinstance(count, int) or isinstance(count, bool):
        count = len(chunks)
    return {
        "backend": str(raw.get("backend") or ""),
        "dataset_name": str(raw.get("dataset_name") or ""),
        "chunk_count": count,
        "skip_reason": str(raw.get("skip_reason") or ""),
    }


def writer_model_label(stored: Any) -> dict[str, Any] | None:
    """读出名称和本地/真实标记。不把 provider 写回 workflow。"""
    if isinstance(stored, dict):
        name = str(stored.get("name") or stored.get("model") or "").strip()
        is_real = stored.get("is_real", stored.get("is_real_model", False))
        is_local = stored.get("is_local", stored.get("is_local_model", False))
    elif stored is None:
        return None
    else:
        name = str(
            getattr(stored, "display_name", "") or getattr(stored, "model", "") or getattr(stored, "name", "") or ""
        ).strip()
        is_real = bool(getattr(stored, "is_real_model", False) or getattr(stored, "is_real", False))
        is_local = bool(getattr(stored, "is_local", False) or getattr(stored, "is_local_model", False))
    if not name:
        return None
    return {"name": name, "is_real": bool(is_real), "is_local": bool(is_local)}


def reconcile_outline_state(state: Any, project_id: str, workflow: dict) -> dict[str, str] | None:
    """陈旧「模型正在编排目录」中间态自愈对账（ISSUE-061）。

    解析写回事务曾因登录会话过期整体回滚，tree_model_failed 没来得及落库，
    项目会永远停在 outline_source=rule + 「正在编排」的假中间态。这里按事实对账：
    当前项目若不存在活跃（非终态）解析任务，编排就不可能还在进行——
    接口层直接呈现失败态与「重新生成目录」语境，不再让用户空等。
    只读接口不反写 workflow；重跑解析/重跑目录成功后状态自然覆盖。"""
    from icg.domain.technical_chapter_tree import TREE_PENDING

    stored = workflow.get("technical_outline") or {}
    reason = str(stored.get("outline_reason") or workflow.get("outline_reason") or "")
    if reason != TREE_PENDING:
        return None
    if stored.get("tree_model_failed") or workflow.get("tree_model_failed"):
        return None
    active = any(
        job.get("project_id") == project_id and job.get("type") == "parse"
        and job.get("status") not in ("completed", "failed", "cancelled")
        for job in (getattr(state, "recoverable_jobs", None) or {}).values()
    )
    if active:
        return None
    latest_error = ""
    parse_jobs = [job for job in (getattr(state, "recoverable_jobs", None) or {}).values()
                  if job.get("project_id") == project_id and job.get("type") == "parse"]
    if parse_jobs:
        latest = sorted(parse_jobs, key=lambda job: str(job.get("created_at") or ""))[-1]
        latest_error = str((latest.get("error") or {}).get("message") or "")
    detail = f"（{latest_error[:80]}）" if latest_error else ""
    return {
        "outline_reason": f"模型目录编排已失败{detail}，请点击「重新生成目录」重试。",
    }


def workspace_fields(state: Any, project_id: str, workflow: dict) -> dict[str, Any]:
    from icg.domain.technical_sources import technical_only
    from icg.domain.technical_chapter_tree import TREE_PENDING
    from icg.domain.technical_fact_sheet import build_global_fact_sheet
    if not technical_only(state, project_id):
        effective_confirmed = bool(workflow.get("parse_confirmed")) and plan_is_current(state, project_id)
        return {
            "plan_confirmed": effective_confirmed,
            "plan_confirmed_effective": effective_confirmed,
            "technical_outline": None,
            "scoring_catalog": workflow.get("scoring_catalog") or [],
            "scoring_catalog_audit": workflow.get("scoring_catalog_audit") or {},
            "global_fact_sheet": build_global_fact_sheet(state, project_id, workflow),
            "technical_deviation_note": "",
            "technical_needs_review": [],
            "extract_degraded": False,
            "extract_timeout_count": 0,
            "extract_pages_read": 0,
            "extract_windows_attempted": 0,
            "outline_source": "",
            "tree_model_failed": False,
            "outline_reason": "",
        }
    stored = workflow.get("technical_outline")
    outline = None
    missing: list[str] = []
    stale_failed = reconcile_outline_state(state, project_id, workflow)
    if stored:
        pool = unassigned_pool(workflow, stored.get("headings") or [])
        missing = [row["id"] for row in uncovered(state, project_id, workflow)]
        outline = {
            "title": stored.get("title") or "",
            "chapter_id": stored.get("chapter_id") or "",
            "headings": list(stored.get("headings") or []),
            "plan_validation": stored.get("plan_validation") or workflow.get("plan_validation"),
            "orphaned_content": list(stored.get("orphaned_content") or []),
            "missing": missing,
            "unassigned_requirements": pool,
            "outline_mode": stored.get("outline_mode") or workflow.get("outline_mode") or "topic",
            "outline_mode_reason": stored.get("outline_mode_reason") or workflow.get("outline_mode_reason") or "",
            "outline_source": stored.get("outline_source") or workflow.get("outline_source") or "",
            "tree_model_failed": bool(stored.get("tree_model_failed") or workflow.get("tree_model_failed") or stale_failed),
            "outline_reason": str((stale_failed or {}).get("outline_reason") or stored.get("outline_reason") or workflow.get("outline_reason") or ""),
        }
    confirmed = bool(
        workflow.get("parse_confirmed") and workflow.get("plan_confirmed") and outline is not None
        and plan_is_current(state, project_id, str(outline.get("chapter_id") or ""))
        and not outline.get("tree_model_failed") and not workflow.get("outline_mode_refresh_token")
        and workflow.get("outline_reason") != TREE_PENDING
    )
    from icg.domain.technical_volume import deviation_note, review_titles
    from icg.domain.technical_rag import dataset_presence
    from icg.domain.technical_fact_sheet import build_global_fact_sheet
    content = ""
    if stored:
        chapter = state.chapters.get(stored.get("chapter_id") or "")
        content = chapter.content if chapter is not None else ""
    company_id = getattr(state.projects.get(project_id), "company_id", "") or ""
    review = list(review_titles(workflow, content) if stored else [])
    from icg.domain.technical_response_plan import coverage_rows
    from icg.domain.redline_board import build_redline_board
    from icg.domain.evidence_gate import enterprise_materials_view
    materials = enterprise_materials_view(state, project_id, workflow)
    releases = workflow.get("check_releases") or {}
    from icg.domain.input_snapshot import project_input_fingerprint
    release_fingerprint = project_input_fingerprint(state, project_id) if releases else None
    redline_board = (
        build_redline_board(workflow, outline, content, materials=materials, releases=releases, release_fingerprint=release_fingerprint)
        if stored else build_redline_board(workflow, {}, "")
    )
    from icg.domain.technical_verifier import effective_verify_warnings
    warnings = effective_verify_warnings(workflow, content, outline or {}) if stored else {}
    filtered_clause_rows = []
    for row in (workflow.get("requirements") or {}).values():
        scope = str(row.get("requirement_scope") or "")
        if scope not in ("non_technical", "fragment_filtered"):
            continue
        source = row.get("source") or {}
        source_file = (workflow.get("files") or {}).get(source.get("file_id")) or {}
        filtered_clause_rows.append({
            "requirement_id": str(row.get("id") or ""),
            "text": str(row.get("extracted_summary") or row.get("text") or ""),
            "requirement_scope": scope,
            "non_tech_category": str(row.get("non_tech_category") or ""),
            "fragment_reason": str(row.get("fragment_reason") or ""),
            "source_page": source.get("page"),
            "source_filename": source.get("filename") or source.get("file_name")
                               or source_file.get("filename") or source_file.get("name"),
        })
    return {
        "plan_confirmed": confirmed,
        "plan_confirmed_effective": confirmed,
        "technical_outline": outline,
        "global_fact_sheet": build_global_fact_sheet(state, project_id, workflow),
        "technical_deviation_note": deviation_note(workflow) if stored else "",
        "technical_needs_review": review,
        "technical_kb": dataset_presence(state, company_id, workflow),
        # ISSUE-083 PR-3：质量 8 条用户面退役；字段保留一个版本，恒为 null。
        "technical_quality": None,
        "response_tasks": [{**task, "verify_warnings": warnings.get(str(task.get("task_id") or ""), [])}
                           for task in (workflow.get("response_tasks") or {}).values()] if stored else [],
        "coverage_rows": coverage_rows(workflow, outline, content) if stored else [],
        "redline_board": redline_board,
        "filtered_clause_rows": filtered_clause_rows,
        "tender_digest": workflow.get("tender_digest"),
        "scoring_catalog": workflow.get("scoring_catalog") or [],
        "scoring_catalog_audit": workflow.get("scoring_catalog_audit") or {},
        "plan_validation": (stored or {}).get("plan_validation") or workflow.get("plan_validation"),
        "technical_rag_audit": public_rag_audit(workflow),
        "tender_index": public_tender_index(workflow.get("tender_index")),
        "writer_model": writer_model_label(workflow.get("writer_model")),
        "constraint_check": workflow.get("constraint_check"),
        "extract_degraded": bool(workflow.get("extract_degraded")),
        "scoring_extract_missing": bool(workflow.get("scoring_extract_missing")),
        "scoring_fallback_truncated": bool(workflow.get("scoring_fallback_truncated")),
        "chapter_summaries": dict(workflow.get("chapter_summaries") or {}),
        "technical_model_error": str(workflow.get("technical_model_error") or ""),
        "extract_timeout_count": int(workflow.get("extract_timeout_count") or 0),
        "extract_pages_read": int((workflow.get("technical_extract_model") or {}).get("pages_read") or 0),
        "extract_windows_attempted": int((workflow.get("technical_extract_model") or {}).get("extract_windows_attempted") or (workflow.get("technical_extract_model") or {}).get("chunks_attempted") or 0),
        "outline_source": (stored or {}).get("outline_source") or workflow.get("outline_source") or "",
        "tree_model_failed": bool((stored or {}).get("tree_model_failed") or workflow.get("tree_model_failed") or stale_failed),
        "outline_reason": str((stale_failed or {}).get("outline_reason") or (stored or {}).get("outline_reason") or workflow.get("outline_reason") or ""),
        "outline_model_error": dict(workflow.get("outline_model_error") or {}),
        # ISSUE-083 PR-2 §5.3：承诺账本（含 tier）进工作区载荷，供拍板抽屉展示。
        "commitment_ledger": ((workflow.get("technical_facts") or {}).get("commitment_ledger") or {}),
        # ISSUE-084 终验 P1-2：形式与格式要求数据本就解析入库（form_requirements），
        # 但 workspace_fields 从未序列化，前端「形式与格式要求」折叠组恒空。
        # 剥离 `_` 前缀内部桥接键（_linked_scoring_keys），契约字段原样透出。
        "form_requirements": [
            {key: value for key, value in item.items() if not str(key).startswith("_")}
            for item in (workflow.get("form_requirements") or []) if isinstance(item, dict)
        ],
        "form_compliance_checklist": [
            dict(item) for item in (workflow.get("form_compliance_checklist") or []) if isinstance(item, dict)
        ],
    }


def plan_result(state: Any, project_id: str, workflow: dict, chapter: Chapter, principal: Any, summary) -> dict:
    return {
        "plan_confirmed": True,
        "writing_plan": public_plan(workflow, state, project_id),
        "chapters": [summary(state, workflow, chapter, principal.user.id)],
    }
