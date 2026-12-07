"""技术服务方案写作助手：按节取上下文、按节改写候选、写入前约束检查。"""
from __future__ import annotations

import re
from typing import Any

from icg.domain.domain import DomainError

REWRITE_RULES = (
    "只改本节正文，保留编号、标题与引用标记。不虚构能力、参数或资质；没有依据写【待确认】。"
    "不得违反废标清单，不得放宽本节硬约束。"
)


def section_heading(workflow: dict, title: str) -> dict | None:
    from icg.domain.technical_volume import _leaves, select_section

    hits = select_section(_leaves(workflow.get("technical_outline") or {}), (title or "").strip())
    return hits[0] if hits else None


def section_context(workflow: dict, title: str) -> dict[str, Any] | None:
    """本节挂载要点、要求编号、评分标准与全部废标条件。不是确认目录里的叶子节返回 None。"""
    from icg.domain.technical_digest import rejection_lines, scoring_criteria
    from icg.domain.technical_volume import _clauses, _requirement_ids, _section_points

    heading = section_heading(workflow, title)
    if heading is None:
        return None
    task = (workflow.get("response_tasks") or {}).get(heading.get("task_id") or "")
    rows = {row.get("id"): row for row in _clauses(workflow)}
    req_ids = list((task or {}).get("requirement_ids") or heading.get("requirement_ids") or [])
    if not req_ids and heading.get("requirement_id"):
        req_ids = [heading["requirement_id"]]
    req_rows = [rows[rid] for rid in req_ids if rid in rows]
    return {
        "heading": heading,
        "task": task,
        "rows": req_rows,
        "ids": _requirement_ids(req_rows, task),
        "points": _section_points(heading.get("title") or "", task, workflow),
        "criteria": scoring_criteria(req_rows),
        "rejections": rejection_lines(workflow),
    }


def context_block(context: dict) -> str:
    def block(lines: list[str]) -> str:
        return "\n".join(f"- {line}" for line in lines) if lines else "（无）"

    return "\n".join([
        f"【本节】{context['heading'].get('number') or ''} {context['heading'].get('title') or ''}".strip(),
        "【挂载要点】", block(context["points"]),
        "【评分标准】", block(context["criteria"]),
        "【废标清单（不得违反）】", block(context["rejections"]),
    ])


def splice_section(content: str, number: str, title: str, body: str, markers: frozenset | None = None) -> str:
    """把一节正文换成 body；边界以确认目录标题为准，正文内部编号小标题绝不截断。"""
    from icg.domain.technical_volume import replace_section_body

    current = str(content or "")
    marker = f"{number} {title}".strip()
    if marker not in {line.strip() for line in current.splitlines()}:
        raise DomainError(409, "REVISION_CONFLICT", "正文里找不到这一节的标题，请刷新后重试。")
    merged = replace_section_body(current, number, title, body.strip(), markers)
    return merged.rstrip("\n") + "\n"


def precheck(workflow: dict, context: dict, body: str, content: str = "") -> dict[str, Any]:
    """候选写入前跑废标约束检查：全部小节一起检查（本节换成候选），挂在别处的硬约束也算。"""
    from icg.domain.technical_constraint_check import evaluate_volume
    from icg.domain.technical_volume import _clauses, _leaf_key, _leaves, outline_heading_markers, section_body

    rows = {row.get("id"): row for row in _clauses(workflow)}
    tasks = workflow.get("response_tasks") or {}
    target = _leaf_key(context["heading"])
    markers = outline_heading_markers(workflow.get("technical_outline") or {})
    sections = []
    for item in _leaves(workflow.get("technical_outline") or {}):
        key = _leaf_key(item)
        task = tasks.get(item.get("task_id") or "")
        ids = list((task or {}).get("requirement_ids") or item.get("requirement_ids") or [])
        if not ids and item.get("requirement_id"):
            ids = [item["requirement_id"]]
        text = body if key == target else section_body(content, item.get("number") or "", item.get("title") or "", markers)
        sections.append({"key": key, "title": item.get("title") or "", "body": text,
                         "task": task if isinstance(task, dict) else None, "rows": [rows[i] for i in ids if i in rows]})
    result = evaluate_volume(workflow, sections)
    view = (result.get("sections") or {}).get(target) or {}
    return {
        "status": view.get("status") or "passed",
        "missing": [item.get("text") or "" for item in view.get("missing") or []],
        "conflicts": [item.get("text") or item.get("message") or "" for item in view.get("conflicts") or []],
        "notice": view.get("notice") or "",
    }


COMMITMENT = re.compile(
    r"(\d+(?:\.\d+)?)\s*(分钟|小时|个工作日|工作日|自然日|天|日|周|个月|月|年|%|％|人|名|次|台|套)"
    r"(?:\s*[/／]\s*(季度|年|月|周|天|日))?")


def _commitments(text: str) -> set[str]:
    return {f"{number}{unit.replace('％', '%')}{'/' + per if per else ''}" for number, unit, per in COMMITMENT.findall(text or "")}


NEGATED_LABEL = re.compile(r"(?:不|未|没有|无)(?:会|产生|出现|存在|发生|构成)*(?:正偏离|负偏离)")


def number_check(context: dict, body: str, original: str, content: str, chunks: list[dict], facts: list[dict]) -> dict[str, Any]:
    """候选写入前查数字：本节需求的偏离与数字口径沿用写入后的同一条规则（technical_volume.inconsistent）；
    候选里带单位的承诺数字须在本节原文、本章其他正文、需求与评分、挂载要点、已确认事实或检索片段里出现过。"""
    from icg.domain.technical_volume import LABEL, inconsistent

    def wrong_label(text: str, row: dict) -> bool:
        label = LABEL.get(row.get("response_type") or "")
        head = NEGATED_LABEL.sub("", (text or "").split("服务目标", 1)[0])
        return bool(label) and any(name in head and name != label for name in ("无偏离", "正偏离", "负偏离"))

    # 只报改写新引入的不一致：原文已不一致（如按提示不写偏离标签）时不算候选的问题；写错偏离标签总要报
    mismatched = [str(row.get("id") or "") for row in context.get("rows") or []
                  if (inconsistent(body, row) and not inconsistent(original, row))
                  or (wrong_label(body, row) and not wrong_label(original, row))]
    pool = " ".join([
        original or "", content or "",
        *[f"{row.get('text') or ''} {row.get('response') or ''}" for row in context.get("rows") or []],
        *(context.get("points") or []), *(context.get("criteria") or []),
        *[f"{fact.get('value') or ''}{fact.get('unit') or ''} {fact.get('text') or ''}" for fact in facts or []],
        *[str(chunk.get("content") or chunk.get("text") or "") for chunk in chunks or []],
    ])
    unsupported = sorted(_commitments(body) - _commitments(pool))
    return {"status": "needs_confirm" if mismatched or unsupported else "passed",
            "mismatched_requirements": mismatched, "unsupported": unsupported}


def _sources(chunks: list[dict]) -> list[dict]:
    return [{
        "name": str(chunk.get("name") or chunk.get("document_name") or "")[:120],
        "dataset_kind": str(chunk.get("dataset_kind") or ""),
        "score": round(float(chunk.get("score") or 0), 4),
    } for chunk in chunks[:5]]


class TechnicalSectionAssistant:
    def __init__(self, demo: Any, rewrite: Any = None) -> None:
        self.demo = demo
        self.selection = rewrite

    def rewrite(self, principal: Any, project_id: str, payload: dict) -> dict:
        from icg.domain.input_snapshot import project_input_fingerprint
        from icg.domain.technical_rag import knowledge_prompt_block, rag_summary, retrieve_for_section, section_query
        from icg.domain.technical_volume import SECTION_SYSTEM, _leaf_key, outline_heading_markers, section_body, strip_model_thinking
        from icg.infra.openai_model import SECTION_CALL, AuditIoLabel, call_with_profile

        section = (payload.get("section") or "").strip()
        instruction = (payload.get("instruction") or "").strip()
        mode = str(payload.get("mode") or "replace_section").strip() or "replace_section"
        if mode not in ("replace_section", "replace_selection", "insert_at_cursor"):
            raise DomainError(422, "VALIDATION_ERROR", "不支持的修改模式。")
        selected_text = str(payload.get("selected_text") or "")
        if not section or not instruction:
            raise DomainError(422, "VALIDATION_ERROR", "请选择小节并填写修改要求。")
        if mode == "replace_selection" and not selected_text.strip():
            raise DomainError(422, "VALIDATION_ERROR", "请选择要改写的文字。")
        state = self.demo.repository.read()
        project = self.demo._project(state, principal, project_id)
        if self.selection is not None and not self.selection._policy(state, project.company_id)["enabled"]:
            raise DomainError(403, "FORBIDDEN", "本公司已关闭对话助手。")
        from icg.domain.project_access import require_project_writer
        require_project_writer(state, principal, project_id)
        workflow = state.workflows.get(project_id) or {}
        outline = workflow.get("technical_outline") or {}
        chapter = state.chapters.get(outline.get("chapter_id") or "")
        if chapter is None or chapter.project_id != project_id:
            raise DomainError(404, "NOT_FOUND", "没有服务方案这一章。")
        self.demo._chapter_writer(state, principal, chapter)
        context = section_context(workflow, section)
        if context is None:
            raise DomainError(404, "NOT_FOUND", "没有这一节。")
        title = context["heading"].get("title") or ""
        markers = outline_heading_markers(outline)
        full_original = section_body(chapter.content or "", context["heading"].get("number") or "", title, markers)
        original = selected_text if mode == "replace_selection" else ("" if mode == "insert_at_cursor" else full_original)
        if mode == "replace_selection" and selected_text not in full_original:
            raise DomainError(409, "REVISION_CONFLICT", "选中的文字已变化，请重新选择后再试。")
        if not full_original.strip():
            raise DomainError(409, "REQUIREMENT_NOT_READY", "本节还没有正文，请先生成。")
        self.demo.require_allowed_model(project, state=state)
        provider = self.demo.resolve_model_provider(state, project_id, "chapter_generation")
        if not getattr(provider, "is_real_model", False):
            raise DomainError(502, "MODEL_UNAVAILABLE", "尚未接入真实大模型：写作助手不提供模拟修改。")
        fingerprint = project_input_fingerprint(state, project_id)
        base_revision = chapter.revision
        query = section_query(title, points=context["points"][:2])
        chunks, audit = retrieve_for_section(
            getattr(self.demo, "knowledge_base", None), project.company_id, query, workflow,
            breadcrumb=title, points=context["points"][:2],
        )
        output_rule = {
            "replace_section": "只输出修改后的本节正文，不输出标题。",
            "replace_selection": "只输出用来替换【选中文字】的那一段正文，不输出标题、说明或前后文。",
            "insert_at_cursor": "只输出可插入到当前位置的一段补充正文或表格，不输出标题、说明或前后文。",
        }[mode]
        user_lines = [
            context_block(context),
            "【知识库】", knowledge_prompt_block(chunks, workflow) or "（无命中）",
            "【当前正文】", full_original,
        ]
        if mode == "replace_selection":
            user_lines.extend(["【选中文字】", selected_text])
        user_lines.extend(["【修改要求】", instruction, "【规则】", REWRITE_RULES, output_rule])
        user = "\n".join(user_lines)
        try:
            with AuditIoLabel("SECTION"):
                body = strip_model_thinking(call_with_profile(provider.suggest, SECTION_SYSTEM, user, profile=SECTION_CALL))
        except DomainError:
            raise
        except Exception as error:
            raise DomainError(502, "MODEL_UNAVAILABLE", "本节修改失败，正文没有改动，可重试。") from error
        if len(body.strip()) < (20 if mode == "replace_section" else 1):
            raise DomainError(502, "MODEL_UNAVAILABLE", "模型返回的本节正文不完整，正文没有改动，可重试。")
        current = self.demo.repository.read()
        latest = current.chapters.get(chapter.id)
        if latest is None or latest.revision != base_revision or project_input_fingerprint(current, project_id) != fingerprint:
            raise DomainError(409, "VERSION_CONFLICT", "正文或项目资料在修改期间更新，请重新请求。")
        number = context["heading"].get("number") or ""
        facts = self.selection._sources(current, project_id, chapter.id, workflow)[0] if self.selection is not None else []
        others = splice_section(latest.content or "", number, title, "", markers)
        candidate_section_body = body.strip()
        if mode == "replace_selection":
            candidate_section_body = full_original.replace(selected_text, body.strip(), 1)
        elif mode == "insert_at_cursor":
            candidate_section_body = (full_original.rstrip() + "\n\n" + body.strip()).strip()
        return {
            "content": splice_section(latest.content or "", number, title, candidate_section_body, markers),
            "apply_mode": mode,
            "section": title,
            "section_key": _leaf_key(context["heading"]),
            "section_body": body.strip(),
            "original_body": original,
            "base_revision": base_revision,
            "input_fingerprint": fingerprint,
            "provider": getattr(provider, "name", "model"),
            "is_real_model": True,
            "source_scope": "section",
            "rag": rag_summary(audit),
            "sources": _sources(chunks),
            "precheck": precheck(workflow, context, candidate_section_body, latest.content or ""),
            "numbers": number_check(context, candidate_section_body, full_original, others, chunks, facts),
        }


    def apply(self, principal: Any, project_id: str, payload: dict) -> dict:
        """把写作助手候选按目录边界写入一节；同一事务完成锁/版本校验、版本快照、质量刷新与审计。"""
        from icg.domain.input_snapshot import project_input_fingerprint
        from icg.domain.domain import iso_time, new_id
        from icg.domain.technical_quality import evaluate_quality
        from icg.domain.technical_volume import _clauses, _leaf_key, outline_heading_markers, replace_section_body, section_body

        section = str(payload.get("section") or "").strip()
        mode = str(payload.get("mode") or "replace_section").strip()
        text = str(payload.get("text") or "").strip()
        if not section or not text:
            raise DomainError(422, "VALIDATION_ERROR", "请选择小节并提供写入文字。")
        if mode not in ("replace_section", "replace_selection", "insert_at_cursor"):
            raise DomainError(422, "VALIDATION_ERROR", "不支持的写入模式。")
        try:
            base_revision = int(payload.get("base_revision"))
        except (TypeError, ValueError):
            raise DomainError(422, "VALIDATION_ERROR", "缺少正文版本号。")

        def operation(state):
            project = self.demo._project(state, principal, project_id)
            from icg.domain.project_access import require_project_writer
            require_project_writer(state, principal, project_id)
            workflow = state.workflows.get(project_id) or {}
            outline = workflow.get("technical_outline") or {}
            chapter = state.chapters.get(outline.get("chapter_id") or "")
            if chapter is None or chapter.project_id != project_id:
                raise DomainError(404, "NOT_FOUND", "没有服务方案这一章。")
            self.demo._chapter_writer(state, principal, chapter)
            now = self.demo._now()
            lease = chapter.lock
            if lease is not None and lease.expires_at > now and lease.owner_id != principal.user.id:
                raise DomainError(423, "EDIT_LOCKED", "本章正由其他成员编辑，请稍后重试。")
            lease_token = str(payload.get("lease_token") or "").strip()
            # 与普通章节保存（commit_version）一致：编辑租约无条件强校验。
            # 未传令牌、令牌过期、同一账号另一会话持锁，都会在这里以 423 LOCK_LOST 拒绝。
            self.demo._lease(chapter, principal, lease_token)
            if chapter.revision != base_revision:
                raise DomainError(409, "VERSION_CONFLICT", "章节已更新，请刷新并核对最新版本。")
            heading = section_heading(workflow, section)
            if heading is None:
                raise DomainError(404, "NOT_FOUND", "没有这一节。")
            number, title = str(heading.get("number") or ""), str(heading.get("title") or "")
            markers = outline_heading_markers(outline)
            before_body = section_body(chapter.content or "", number, title, markers)
            # 撤销防覆盖：调用方声明期望的当前节正文（通常为助手写入后的正文）。
            # 该节被继续修改并提交后正文不再一致，拒绝覆盖人工成果（A→助手B→人工C 时撤销不得抹掉 C）。
            expected_current = payload.get("expected_current_body")
            if expected_current is not None and before_body != str(expected_current):
                raise DomainError(409, "UNDO_CONFLICT",
                                  "这一节在写入后已被继续修改，为避免覆盖人工修改，本次操作已取消；请核对最新正文后手动调整。")
            selected = str(payload.get("selected_text") or "")
            cursor_raw = payload.get("cursor_offset")
            try:
                cursor = max(0, min(len(before_body), int(cursor_raw))) if cursor_raw is not None else len(before_body)
            except (TypeError, ValueError):
                cursor = len(before_body)
            if mode == "replace_section":
                after_body = text
            elif mode == "replace_selection":
                if not selected:
                    raise DomainError(422, "VALIDATION_ERROR", "缺少被替换的选中文字。")
                positions: list[int] = []
                start_at = 0
                while True:
                    pos = before_body.find(selected, start_at)
                    if pos < 0:
                        break
                    positions.append(pos)
                    start_at = pos + 1
                if not positions:
                    raise DomainError(409, "REVISION_CONFLICT", "选中的文字已变化，请刷新后重试。")
                pos = min(positions, key=lambda item: abs(item - cursor))
                after_body = before_body[:pos] + text + before_body[pos + len(selected):]
            else:
                left, right = before_body[:cursor], before_body[cursor:]
                prefix = "" if not left or left.endswith(("\n", " ", "\t")) else "\n\n"
                suffix = "" if not right or right.startswith(("\n", " ", "\t")) else "\n\n"
                after_body = (left + prefix + text + suffix + right).strip()
            new_content = replace_section_body(chapter.content or "", number, title, after_body, markers)
            # 撤销防覆盖的契约基准：after_body 必须与落库正文逐字一致。
            # replace_section_body 组装时按行 split/join 会把候选文本里的 \r\n 规范成 LF，
            # 直接用规范前的 after_body 会让前端撤销时的 expected_current_body 永远对不上、
            # 包含 CRLF 的候选写入后无法撤销；这里从实际落库内容重新提取规范后的节正文。
            after_body = section_body(new_content, number, title, markers)
            # 与普通编辑提交一致：锁定段落必须原样保留（可挪位置），否则拒绝写入（CWE-863）。
            from icg.domain.paragraph_locks import refuse_locked_change
            refuse_locked_change(state, chapter, new_content)
            now_iso = iso_time(now)
            chapter.content = new_content
            chapter.revision += 1
            project.revision += 1
            project.last_accessed_at = now
            chapter.versions.append({
                "revision": chapter.revision, "content": chapter.content, "actor_id": principal.user.id,
                "created_at": now_iso, "version_origin": "assistant_edit", "edit_mode": "technical_section_apply",
                "note": f"写作助手{mode}写入：{title}",
            })
            draft = chapter.drafts.get(principal.user.id)
            if draft is not None and draft.base_revision <= base_revision:
                chapter.drafts.pop(principal.user.id, None)
            workflow["technical_quality"] = evaluate_quality(workflow, new_content)
            key = _leaf_key(heading)
            try:
                from icg.domain.technical_verifier import verify_sections
                rows_by_id = {row.get("id"): row for row in _clauses(workflow)}
                task = (workflow.get("response_tasks") or {}).get(heading.get("task_id") or "")
                req_ids = list((task or {}).get("requirement_ids") or heading.get("requirement_ids") or [])
                if not req_ids and heading.get("requirement_id"):
                    req_ids = [heading["requirement_id"]]
                verified = verify_sections(workflow, [{
                    "key": key, "title": title, "body": after_body,
                    "task": task if isinstance(task, dict) else None,
                    "rows": [rows_by_id[rid] for rid in req_ids if rid in rows_by_id],
                }])
                warnings = list((verified.get("sections") or {}).get(key) or [])
                if isinstance(task, dict):
                    import hashlib
                    task["verify_body_hash"] = hashlib.sha256(str(after_body or "").encode("utf-8")).hexdigest()
                    if warnings:
                        task["verify_warnings"] = warnings
                    else:
                        task.pop("verify_warnings", None)
                existing = workflow.setdefault("technical_verify", {})
                if isinstance(existing, dict):
                    sections = existing.setdefault("sections", {})
                    sections[key] = warnings
                    existing["summary"] = {
                        "checked": len(sections),
                        "warned": sum(1 for values in sections.values() if values),
                        "warnings": sum(len(values) for values in sections.values()),
                    }
            except Exception as exc:
                existing = workflow.setdefault("technical_verify", {})
                if isinstance(existing, dict):
                    existing["error"] = {
                        "at": now_iso,
                        "type": type(exc).__name__,
                        "message": str(exc)[:300],
                        "section_key": key,
                    }
            state.audit.append({
                "id": new_id("event"), "action": "technical_section.applied", "actor_id": principal.user.id,
                "chapter_id": chapter.id, "revision": chapter.revision, "created_at": now_iso,
                "details": {"project_id": project_id, "section": title, "section_key": key, "mode": mode,
                       **({"applied_revision": payload.get("applied_revision")} if payload.get("applied_revision") is not None else {})},
            })
            return {
                "chapter_id": chapter.id, "chapter_revision": chapter.revision, "project_revision": project.revision,
                "input_fingerprint": project_input_fingerprint(state, project_id),
                "section": title, "section_key": key, "mode": mode,
                "before_body": before_body, "after_body": after_body,
                "content": new_content, "technical_quality": workflow["technical_quality"],
            }

        return self.demo.repository.transaction(operation)
