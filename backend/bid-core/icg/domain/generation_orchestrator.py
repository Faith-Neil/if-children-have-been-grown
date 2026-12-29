# 为什么有这个文件：由 workflow_orchestrator / generation_service 解耦抽取的领域子编排服务（BE-TECH-DEBT-03）。
# 它解决什么问题：
# 1. 章节大模型生成任务编排（APP-M2-T126）、生成候选结果归档与状态流转；
# 2. 写作提示词预算管理（APP-M2-T124），对接 DynamicPromptContextManager 与敏感项目本地模型硬门禁（check_sensitive_model_gate）；
# 3. 编辑台 AI 伴写、回答卡片与招标文件切片注入等协同能力治理。

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
import time
from copy import deepcopy
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
from pathlib import PurePosixPath
from typing import Any, Callable

from icg.domain.domain import Chapter, DemoService, DemoState, DomainError, Principal, iso_time, new_id
from icg.domain.ports import ParserProvider
from icg.domain.input_snapshot import project_input_fingerprint
from icg.domain.sla import SlaService, public_sla, resolve_variables, sla_facts, sla_issues
from icg.domain.generation_context import (
    build_generation_context,
    chapter_plan,
    evidence_expired,
    plan_is_current,
    project_facts,
    public_plan,
    refuse_source_change,
    render_model_input,
    require_ready,
    resolve_fact_variables,
    validate_model_output,
    writing_source_fingerprint,
)
from icg.domain.project_access import (
    VOLUMES,
    writable,
    lead,
    volume_owner,
    require_lead,
    require_chapter,
    chapter_structure,
    chapter_edit,
    chapter_permissions,
    project_permissions,
    public_team,
)
from icg.domain.outline_plan import OutlinePlanService, OutlinePlanError, infer_chapter_type
from icg.domain.answer_card import AnswerCardService
from icg.infra.tender_retrieval import TenderRetrievalService
from icg.domain.editor_ai_context import build_editor_prompt_context
from icg.domain.parsing import LocalTextParser
from icg.domain.idempotency import lookup, remember
from icg.domain.prompt_budget import (
    DEFAULT_MAX_CONTEXT_TOKENS,
    DynamicPromptContextManager,
    TokenBudgetUsage,
    check_sensitive_model_gate,
    compute_context_fingerprint,
)


def merge_volume_tasks(live: dict, fresh: dict, touched: list[str]) -> dict:
    """只换本次重写过的节，生成期间别的节的人工确认不被快照冲掉；废标检查覆盖全部小节，没重写的节也换成本次结果。"""
    merged = {tid: dict(task) for tid, task in live.items()}
    for tid, task in merged.items():
        if isinstance(fresh.get(tid), dict) and "constraint_check" in fresh[tid]:
            task["constraint_check"] = fresh[tid]["constraint_check"]
    merged.update({tid: fresh[tid] for tid in touched if tid in fresh})
    return merged


class GenerationOrchestratorMixin:
    """章节生成与 AI 伴写领域编排 Mixin。"""

    def assistant_query(
        self,
        principal: Principal,
        project_id: str,
        query: str,
        knowledge_base_enabled: bool = True,
    ) -> dict:
        return self.answer_card.process_query(principal, project_id, query, knowledge_base_enabled)

    def insert_answer_card(
        self,
        principal: Principal,
        project_id: str,
        chapter_id: str,
        card_data: dict[str, Any],
        lease_token: str,
        item_id: str | None = None,
        insert_mode: str = "append",
        target_paragraph: str | None = None,
    ) -> dict[str, Any]:
        return self.answer_card.insert_answer_card(
            principal=principal,
            project_id=project_id,
            chapter_id=chapter_id,
            card_data=card_data,
            lease_token=lease_token,
            item_id=item_id,
            insert_mode=insert_mode,
            target_paragraph=target_paragraph,
        )

    def general_chat(
        self,
        principal: Principal,
        project_id: str,
        query: str,
        knowledge_base_enabled: bool = True,
        chapter_id: str | None = None,
        history: list[dict[str, str]] | None = None,
        chapter_title: str | None = None,
        selected_text: str | None = None,
        scene: str | None = None,
        lease_token: str | None = None,
        injected_tender_clauses: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        return self.answer_card.general_chat(
            principal=principal,
            project_id=project_id,
            query=query,
            knowledge_base_enabled=knowledge_base_enabled,
            chapter_id=chapter_id,
            history=history,
            chapter_title=chapter_title,
            selected_text=selected_text,
            scene=scene,
            lease_token=lease_token,
            injected_tender_clauses=injected_tender_clauses,
        )

    def ask_assistant(
        self,
        principal: Principal,
        project_id: str,
        query: str,
        knowledge_base_enabled: bool = True,
        chapter_id: str | None = None,
        history: list[dict[str, str]] | None = None,
        chapter_title: str | None = None,
        selected_text: str | None = None,
        scene: str | None = None,
        lease_token: str | None = None,
        injected_tender_clauses: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        return self.general_chat(
            principal=principal,
            project_id=project_id,
            query=query,
            knowledge_base_enabled=knowledge_base_enabled,
            chapter_id=chapter_id,
            history=history,
            chapter_title=chapter_title,
            selected_text=selected_text,
            scene=scene,
            lease_token=lease_token,
            injected_tender_clauses=injected_tender_clauses,
        )

    def editor_ai_chat(
        self,
        principal: Principal,
        project_id: str,
        query: str,
        chapter_id: str,
        chapter_title: str | None = None,
        selected_text: str | None = None,
        scene: str | None = None,
        lease_token: str | None = None,
        knowledge_base_enabled: bool = True,
        history: list[dict[str, str]] | None = None,
        injected_tender_clauses: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        return self.demo.chat_editor_context(
            principal=principal,
            project_id=project_id,
            query=query,
            chapter_id=chapter_id,
            chapter_title=chapter_title,
            selected_text=selected_text,
            scene=scene,
            lease_token=lease_token,
            knowledge_base_enabled=knowledge_base_enabled,
            history=history,
            injected_tender_clauses=injected_tender_clauses,
        )

    def accept_ai_suggestion(
        self,
        principal: Principal,
        project_id: str,
        chapter_id: str,
        lease_token: str,
        base_revision: int,
        suggested_text: str,
        paragraph_id: str | None = None,
        original_text: str | None = None,
        citations: list[dict[str, Any]] | None = None,
        input_fingerprint: str | None = None,
    ) -> dict[str, Any]:
        return self.demo.accept_ai_suggestion(
            principal=principal,
            project_id=project_id,
            chapter_id=chapter_id,
            lease_token=lease_token,
            base_revision=base_revision,
            suggested_text=suggested_text,
            paragraph_id=paragraph_id,
            original_text=original_text,
            citations=citations,
            input_fingerprint=input_fingerprint,
        )

    def compliance_cross_check(
        self,
        principal: Principal,
        project_id: str,
        chapter_id: str,
        model_config_id: str | None = None,
        strict_mode: bool = True,
    ) -> dict[str, Any]:
        return self.demo.compliance_cross_check(
            principal=principal,
            project_id=project_id,
            chapter_id=chapter_id,
            model_config_id=model_config_id,
            strict_mode=strict_mode,
        )

    def match_snippets(
        self,
        principal: Principal,
        project_id: str,
        chapter_id: str | None = None,
        chapter_title: str | None = None,
        scoring_points: list[str] | None = None,
        query: str | None = None,
        limit: int = 5,
        min_score: float = 0.05,
        model_config_id: str | None = None,
        snippet_store: Any | None = None,
    ) -> dict[str, Any]:
        return self.demo.match_snippets(
            principal=principal,
            project_id=project_id,
            chapter_id=chapter_id,
            chapter_title=chapter_title,
            scoring_points=scoring_points,
            query=query,
            limit=limit,
            min_score=min_score,
            model_config_id=model_config_id,
            snippet_store=snippet_store,
        )

    def search_tender_slices(
        self,
        principal: Principal,
        project_id: str,
        query: str,
        enabled: bool | None = None,
        top_k: int = 10,
        clause_type: str | None = None,
    ) -> dict[str, Any]:
        return self.tender_retrieval.search(
            principal=principal,
            project_id=project_id,
            query=query,
            enabled=enabled,
            top_k=top_k,
            clause_type=clause_type,
        ).to_dict()

    def inject_tender_clauses(
        self,
        principal: Principal,
        project_id: str,
        chapter_id: str,
        slice_ids: list[str] | None = None,
        slices: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        return self.tender_retrieval.inject_clauses_to_chapter(
            principal=principal,
            project_id=project_id,
            chapter_id=chapter_id,
            slice_ids=slice_ids,
            slices=slices,
        )

    def get_injected_tender_clauses(
        self, principal: Principal, project_id: str, chapter_id: str
    ) -> list[dict[str, Any]]:
        return self.tender_retrieval.get_injected_clauses(principal, project_id, chapter_id)

    def clear_injected_tender_clauses(
        self, principal: Principal, project_id: str, chapter_id: str
    ) -> bool:
        return self.tender_retrieval.clear_injected_clauses(principal, project_id, chapter_id)

    def set_tender_indexing_switch(
        self, principal: Principal, project_id: str, enabled: bool
    ) -> bool:
        return self.tender_retrieval.set_feature_switch(principal, project_id, enabled)

    def get_tender_indexing_switch(self, project_id: str) -> bool:
        return self.tender_retrieval.get_feature_switch(project_id)

    def build_editor_prompt_context(
        self,
        project_id: str,
        chapter_id: str,
        query: str,
        selected_text: str | None = None,
        chapter_title: str | None = None,
        scene: str | None = None,
        knowledge_base_enabled: bool = True,
        injected_tender_clauses: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        from icg.domain.editor_ai_context import build_editor_prompt_context

        state = self.demo.repository.read()
        return build_editor_prompt_context(
            state=state,
            project_id=project_id,
            chapter_id=chapter_id,
            query=query,
            selected_text=selected_text,
            chapter_title=chapter_title,
            scene=scene,
            knowledge_base_enabled=knowledge_base_enabled,
            evidence_service=getattr(self.demo, "evidence_service", None),
            injected_tender_clauses=injected_tender_clauses,
        )

    def start_chapter_generation(
        self,
        project_id: str,
        chapter_id: str,
        principal: Principal,
        sync_execute: bool = False,
        max_context_tokens: int | None = None,
        snippet_matches: list[dict] | None = None,
        auto_remediate: bool = False,
    ) -> dict[str, Any]:
        return self.demo.start_chapter_generation(
            project_id=project_id,
            chapter_id=chapter_id,
            principal=principal,
            sync_execute=sync_execute,
            max_context_tokens=max_context_tokens,
            snippet_matches=snippet_matches,
            auto_remediate=auto_remediate,
        )

    def batch_generate_chapters(
        self,
        project_id: str,
        chapter_ids: list[str],
        principal: Principal,
        sync_execute: bool = False,
        max_context_tokens: int | None = None,
        snippet_matches_by_chapter: dict[str, list[dict]] | None = None,
    ) -> dict[str, Any]:
        return self.demo.batch_generate_chapters(
            project_id=project_id,
            chapter_ids=chapter_ids,
            principal=principal,
            sync_execute=sync_execute,
            max_context_tokens=max_context_tokens,
            snippet_matches_by_chapter=snippet_matches_by_chapter,
        )

    def schedule_batch_pipeline(
        self,
        project_id: str,
        principal: Principal,
        concurrency_limit: int = 2,
        priority_threshold: str | None = None,
        sync_execute: bool = False,
        chapter_ids: list[str] | None = None,
        max_context_tokens: int | None = None,
    ) -> dict[str, Any]:
        return self.demo.schedule_batch_pipeline(
            project_id=project_id,
            principal=principal,
            concurrency_limit=concurrency_limit,
            priority_threshold=priority_threshold,
            sync_execute=sync_execute,
            chapter_ids=chapter_ids,
            max_context_tokens=max_context_tokens,
        )

    def validate_chapter_content(
        self,
        project_id: str,
        chapter_id: str,
        principal: Principal,
        content: str | None = None,
    ) -> dict[str, Any]:
        return self.demo.validate_chapter_content(
            project_id=project_id,
            chapter_id=chapter_id,
            principal=principal,
            content=content,
        )

    def remediate_chapter_candidate(
        self,
        project_id: str,
        chapter_id: str,
        principal: Principal,
        content: str | None = None,
        candidate: dict[str, Any] | None = None,
        max_rounds: int = 3,
        auto_save: bool = True,
        provider: Any | None = None,
    ) -> dict[str, Any]:
        return self.demo.remediate_chapter_candidate(
            project_id=project_id,
            chapter_id=chapter_id,
            principal=principal,
            content=content,
            candidate=candidate,
            max_rounds=max_rounds,
            auto_save=auto_save,
            provider=provider,
        )

    def assemble_writing_prompt_plan(
        self,
        project_id: str,
        chapter_id: str,
        principal: Principal | None = None,
        max_context_tokens: int | None = None,
        snippet_matches: list[dict] | None = None,
    ) -> dict[str, Any]:
        return self.demo.assemble_writing_prompt_plan(
            project_id=project_id,
            chapter_id=chapter_id,
            principal=principal,
            max_context_tokens=max_context_tokens,
            snippet_matches=snippet_matches,
        )

    def generate(self, principal: Principal, project_id: str, payload: dict, expected: str | None, key: str | None):
        state = self.repository.read()
        project = state.projects.get(project_id)
        if project is not None and not project.is_deleted:
            from icg.domain.technical_sources import technical_only
            workflow = self._workflow(state, project_id)
            if technical_only(state, project_id) and workflow.get("technical_outline"):
                return self._generate_technical_unlocked(principal, project_id, payload, expected, key)
        snapshot, previous = self._preflight(principal, project_id, "chapter.generate", payload, expected, key)
        if previous:
            return previous
        project = self.demo._project(snapshot, principal, project_id)
        self.demo.require_allowed_model(project, state=snapshot)
        workflow = self._workflow(snapshot, project_id)
        if not workflow["parse_confirmed"]:
            raise DomainError(409, "PARSE_NOT_CONFIRMED", "解析确认后才能生成章节候选。")
        chapters = self._ordered_chapters(snapshot, project_id, workflow)
        selected = payload.get("chapter_ids")
        if selected is not None:
            if not selected or len(selected) != len(set(selected)) or set(selected) - {c.id for c in chapters}:
                raise DomainError(404, "NOT_FOUND", "所选章节不存在或不属于本项目。")
            chapters = [c for c in chapters if c.id in selected]
        candidates = {}

        def check_model_access():
            current = self.repository.read()
            actual_project = self.demo._project(current, principal, project_id)
            self._authorize(current, principal, project_id, "chapter.generate", payload)
            self.demo.require_allowed_model(actual_project, state=current)
            if self._fingerprint(current, project_id) != self._fingerprint(snapshot, project_id):
                raise DomainError(409, "VERSION_CONFLICT", "项目输入在生成期间发生变化，不能继续把旧资料交给模型或保存候选。")

        for chapter in chapters:
            assembled = build_generation_context(
                snapshot, project_id, chapter, self.demo._now(), evidence_service=self.demo.evidence_service
            )
            require_ready(assembled)
            input_snapshot = assembled["input_snapshot"]
            context = render_model_input(input_snapshot)
            instruction = "按本章已确认条款、响应、证据和事实组织候选；不能编造证据与承诺。引用事实保留变量，不能改取值。"
            refuse_source_change(input_snapshot["plan"]["writing_points"], input_snapshot)
            check_model_access()
            provider = self.demo.resolve_model_provider(snapshot, project_id, "chapter_generation")
            try:
                content = provider.suggest(instruction, context)
            except DomainError:
                raise
            except Exception as error:
                raise DomainError(502, "MODEL_UNAVAILABLE", "候选生成失败，正式正文没有修改。") from error
            check_model_access()
            validate_model_output(snapshot, project_id, content, input_snapshot)
            input_snapshot.update(model_input=context, model_instruction=instruction)
            candidates[chapter.id] = {
                "id": new_id("candidate"),
                "content": content,
                "base_revision": chapter.revision,
                "input_fingerprint": self._fingerprint(snapshot, project_id),
                "provider": getattr(provider, "name", "injected"),
                "is_real_model": bool(getattr(provider, "is_real_model", False)),
                "created_at": iso_time(self.demo._now()),
                "source_scope": "whole_chapter",
                "input_snapshot": input_snapshot,
            }

        def operation(state, project, current):
            self.demo.require_allowed_model(project, state=state)
            if self._fingerprint(state, project_id) != self._fingerprint(snapshot, project_id):
                raise DomainError(409, "VERSION_CONFLICT", "项目资料在生成期间更新，请重新生成候选。")
            for chapter in chapters:
                actual = state.chapters.get(chapter.id)
                if actual is None or actual.revision != chapter.revision:
                    raise DomainError(409, "VERSION_CONFLICT", "正文在生成期间更新，请重新生成候选。")
                require_ready(build_generation_context(state, project_id, actual, self.demo._now()))
            current["candidates"].update(candidates)
            job = self._job(state, project_id, "generate", "章节候选已生成；需在编辑台人工核对、取得编辑权后提交。")
            return {
                "job": job,
                "chapters": [
                    self._chapter_summary(state, current, state.chapters[c.id], principal.user.id)
                    for c in chapters
                ],
            }

        return self._write(principal, project_id, "chapter.generate", payload, expected, key, operation)

    def _generate_technical_unlocked(self, principal: Principal, project_id: str, payload: dict,
                                     expected: str | None, key: str | None) -> dict:
        """检索与按节写正文在锁外跑；短事务只写回章节与任务状态。"""
        snapshot, previous = self._preflight(principal, project_id, "chapter.generate", payload, expected, key)
        if previous:
            return previous
        workflow = self._workflow(snapshot, project_id)
        drafted = self._draft_technical_volume(snapshot, workflow, principal, payload)

        def operation(state, project, actual):
            return self._apply_technical_volume(state, actual, principal, drafted)

        return self._write(principal, project_id, "chapter.generate", payload, expected, key, operation)

    def prepare_technical_stream(self, principal: Principal, project_id: str, payload: dict,
                                 expected: str | None, key: str | None) -> dict:
        """推送开始前的核对。失败按 HTTP 状态抛出，不进事件流。"""
        from icg.domain.technical_sources import technical_only
        from icg.domain.technical_volume import _leaves, assert_ready, ordered_outline_spans, select_section

        snapshot, previous = self._preflight(principal, project_id, "chapter.generate", payload, expected, key)
        if previous:
            return {"previous": previous}
        workflow = self._workflow(snapshot, project_id)
        from icg.domain.workflow_guards import require_parse_confirmed
        require_parse_confirmed(workflow)
        if not technical_only(snapshot, project_id) or not workflow.get("technical_outline"):
            raise DomainError(409, "REQUIREMENT_NOT_READY", "目录还没确认。")
        assert_ready(snapshot, project_id, workflow)
        section = (payload.get("section") or "").strip()
        if section and not select_section(_leaves(workflow["technical_outline"]), section):
            raise DomainError(404, "NOT_FOUND", "没有这一节。")
        requested_sections = [str(item or "").strip() for item in (payload.get("sections") or []) if str(item or "").strip()]
        if requested_sections and not section:
            all_headings = _leaves(workflow["technical_outline"])
            matched = [item for item in all_headings if any(select_section([item], wanted) for wanted in requested_sections)]
            if not matched:
                raise DomainError(404, "NOT_FOUND", "没有找到指定的小节。")
        if section or requested_sections or payload.get("retry_failed"):
            outline = workflow["technical_outline"]
            chapter = snapshot.chapters.get(outline.get("chapter_id") or "")
            if chapter is not None and (chapter.content or "").strip():
                ordered_outline_spans(chapter.content, outline)
        return {
            "generation_cas": technical_generation_anchor(snapshot, project_id),
            "snapshot": snapshot, "workflow": workflow, "payload": payload, "expected": expected,
            "key": key, "principal": principal, "project_id": project_id,
        }

    def confirm_technical_task(self, principal: Principal, project_id: str, task_id: str, payload: dict,
                               expected: str | None, key: str | None) -> dict:
        """人工确认一节。只认已生成的节；项目只读成员在 _authorize 被拒，没有本章编辑权的成员在这里被拒。"""
        def operation(state, project, workflow):
            chapter = state.chapters.get((workflow.get("technical_outline") or {}).get("chapter_id") or "")
            if chapter is None:
                raise DomainError(404, "NOT_FOUND", "没有服务方案这一章。")
            require_chapter(state, principal, chapter)
            task = (workflow.get("response_tasks") or {}).get(task_id)
            if task is None:
                raise DomainError(404, "NOT_FOUND", "没有这一节。")
            if task.get("generation_status") != "generated":
                raise DomainError(409, "SECTION_NOT_GENERATED", "这一节还没生成成功，不能确认。")
            from icg.domain.technical_response_plan import body_hash, confirm_text

            outline = workflow.get("technical_outline") or {}
            heading = next((item for item in outline.get("headings") or [] if item.get("task_id") == task_id), {})
            body = confirm_text(chapter.content or "", outline, heading)
            if body is None:
                raise DomainError(409, "REVISION_CONFLICT", "正文里找不到这一节的标题，不能确认。请恢复标题或重新生成这一节。")
            before = task.get("pre_confirm_status") if task.get("response_status") == "confirmed" else task.get("response_status")
            task.update(response_status="confirmed", confirmed_by=principal.user.id,
                        confirmed_at=iso_time(self.demo._now()), pre_confirm_status=before,
                        confirmed_hash=body_hash(body))
            return {}

        return self._write(principal, project_id, f"technical_task.confirm:{task_id}", payload, expected, key, operation)

    def dismiss_technical_task_warnings(self, principal: Principal, project_id: str, task_id: str, payload: dict,
                                        expected: str | None, key: str | None) -> dict:
        """核验警示人工消警：规则核验存在合理噪声（如"每月/1个月内"语境数字），
        用户核对无误后把指定警示（或全部）标记为已忽略，覆盖视图不再显示待复核红标。
        警示原文留档在 dismissed_warnings 审计，不是删除证据。"""
        def operation(state, project, workflow):
            chapter = state.chapters.get((workflow.get("technical_outline") or {}).get("chapter_id") or "")
            if chapter is None:
                raise DomainError(404, "NOT_FOUND", "没有服务方案这一章。")
            require_chapter(state, principal, chapter)
            task = (workflow.get("response_tasks") or {}).get(task_id)
            if task is None:
                raise DomainError(404, "NOT_FOUND", "没有这一节。")
            from icg.domain.technical_verifier import effective_verify_warnings
            outline = workflow.get("technical_outline") or {}
            current = list(effective_verify_warnings(workflow, chapter.content or "", outline).get(task_id) or [])
            if not current:
                raise DomainError(409, "NO_WARNINGS", "这一节没有待复核的核验警示。")
            requested = [str(w) for w in (payload.get("warnings") or []) if str(w).strip()]
            targets = requested or current
            unknown = [w for w in targets if w not in current]
            if unknown:
                raise DomainError(422, "VALIDATION_ERROR", "部分警示不存在或已被忽略。")
            dismissed = list(task.get("dismissed_warnings") or [])
            dismissed.extend(w for w in targets if w not in dismissed)
            task["dismissed_warnings"] = dismissed
            task["dismissed_warnings_by"] = principal.user.id
            task["dismissed_warnings_at"] = iso_time(self.demo._now())
            return {}

        return self._write(principal, project_id, f"technical_task.dismiss_warnings:{task_id}", payload, expected, key, operation)

    def iter_technical_stream(self, prepared: dict, cancel: Any = None, progress_barrier: Any = None):
        """先推节级 delta，整次完成后才写入章节。cancel 置位或断开后不写入。

        progress_barrier 是消费侧进度落库的同步确认边界：write_volume 期间事件经 inbox 异步消费，
        最后一节的进度行可能尚未落库。commit_volume 提交正文前必须等待消费侧确认全部已发事件，
        确认失败（进度落库失败/消费侧丢失）则正文不得提交，防止「正文已写但任务记录失败」的分裂。"""
        import queue
        import threading

        previous = prepared.get("previous")
        if previous:
            chapters = previous.get("chapters") or []
            chapter_id = chapters[0].get("id") if chapters else ""
            yield {
                "event": "volume.done", "replay": True, "chapter_id": chapter_id or "",
                "revision": previous.get("revision"), "failed": [],
            }
            return
        from icg.domain.technical_volume import write_volume

        snapshot = prepared["snapshot"]
        workflow = prepared["workflow"]
        generation_cas = prepared.get("generation_cas")
        payload = prepared["payload"]
        project_id = prepared["project_id"]
        principal = prepared["principal"]
        inbox: queue.Queue = queue.Queue()

        def on_event(event: dict) -> None:
            if progress_barrier is not None:
                progress_barrier.emitted()
            inbox.put(event)

        def work() -> None:
            try:
                provider = None
                if hasattr(self.demo, "resolve_model_provider"):
                    try:
                        provider = self.demo.resolve_model_provider(snapshot, project_id, "chapter_generation")
                    except Exception:
                        provider = None
                generation_anchors = _generation_anchors(workflow)
                result = write_volume(
                    snapshot, project_id, workflow, (payload.get("section") or "").strip() or None, provider,
                    knowledge_base=getattr(self.demo, "knowledge_base", None),
                    on_event=on_event, cancel=cancel,
                    retry_failed=bool(payload.get("retry_failed")),
                    sections=list(payload.get("sections") or []) or None,
                    actor_id=principal.user.id,
                )
                if cancel is not None and cancel.is_set():
                    inbox.put({"event": "volume.cancelled", "chapter_id": result.get("chapter_id") or ""})
                    return
                if progress_barrier is not None:
                    try:
                        progress_barrier.wait_caught_up()
                    except Exception as barrier_error:
                        # 进度落库未经确认，正文严禁提交；消费侧已按失败终态收尾，这里只需不提交。
                        inbox.put({"event": "volume.failed",
                                   "message": getattr(barrier_error, "message", None) or "生成进度未能写入任务存储，正文不予提交。"})
                        return
                # 等待进度落库确认期间用户可能已取消：落盘正文前必须重检取消信号，不得越过取消覆盖正文
                if cancel is not None and cancel.is_set():
                    inbox.put({"event": "volume.cancelled", "chapter_id": result.get("chapter_id") or ""})
                    return
                drafted_chapter = snapshot.chapters[result["chapter_id"]]
                drafted = {
                    "result": result,
                    "content": drafted_chapter.content,
                    "revision": drafted_chapter.revision,
                    "response_tasks": workflow.get("response_tasks"),
                    "technical_rag_audit": workflow.get("technical_rag_audit"),
                    "technical_quality": None,
                    "writer_model": workflow.get("writer_model"),
                    "needs_regeneration": workflow.get("needs_regeneration"),
                    "constraint_check": workflow.get("constraint_check"),
                    "chapter_summaries": workflow.get("chapter_summaries"),
                    "volume_writing_ledger": workflow.get("volume_writing_ledger"),
                    "technical_verify": workflow.get("technical_verify"),
                    "writing_blueprints": workflow.get("writing_blueprints"),
                    "document_blueprint": workflow.get("document_blueprint"),
                    "rag_usage_ledger": workflow.get("rag_usage_ledger"),
                    "chapter_memory": workflow.get("chapter_memory"),
                    "cross_dedupe_audit": workflow.get("cross_dedupe_audit"),
                    "fact_source_audit": workflow.get("fact_source_audit"),
                    **_draft_ledger_payload(workflow, generation_anchors),
                    "generation_cas": generation_cas,
                }
                def live_revision() -> str:
                    return str(self.repository.read().projects[project_id].revision)

                def commit_volume(expected: str) -> dict:
                    if cancel is not None and cancel.is_set():
                        raise DomainError(409, "GENERATION_CANCELLED", "生成已取消，正文不再提交。")
                    return self._write(
                        principal, project_id, "chapter.generate", payload, expected, prepared["key"],
                        lambda state, project, actual: self._apply_technical_volume(state, actual, principal, drafted),
                        fingerprint_expected=prepared["expected"],
                    )

                try:
                    saved = commit_volume(live_revision())
                except DomainError as error:
                    if error.code != "VERSION_CONFLICT":
                        raise
                    saved = commit_volume(live_revision())
                inbox.put({
                    "event": "volume.done", "replay": False, "chapter_id": result["chapter_id"],
                    "revision": saved.get("revision"), "failed": list(result.get("failed") or []),
                })
            except Exception as exc:
                from icg.infra.safe_diagnostics import redact_text, safe_exception
                if isinstance(exc, DomainError):
                    message = redact_text(exc.message, (principal.session_token,))
                else:
                    import logging
                    logging.getLogger(__name__).error("generation failed: %s", safe_exception(exc))
                    message = f"本节生成失败（{type(exc).__name__}）"
                if isinstance(exc, DomainError) and exc.code == "NOT_FOUND":
                    # 任务执行身份下会话过期不再阻断写回；NOT_FOUND 只可能是项目被删、
                    # 跨公司/被移出成员或发起人账号被停用锁定——如实区分权限事实，不混为会话问题。
                    message = ("正文提交被拒绝：项目已删除、归属已变更或发起人账号已停用，"
                               "已生成的各节正文以逐节落库为准保留在本卷，请核对后处理。")
                inbox.put({"event": "volume.failed", "message": message})
            finally:
                inbox.put(None)

        threading.Thread(target=work, daemon=True).start()
        while True:
            item = inbox.get()
            if item is None:
                return
            yield item

    def _draft_technical_volume(self, state, workflow, principal: Principal, payload: dict) -> dict:
        from icg.domain.technical_volume import write_volume
        chapter_id = (workflow.get("technical_outline") or {}).get("chapter_id") or ""
        chapter = state.chapters.get(chapter_id)
        project_id = chapter.project_id if chapter is not None else ""
        provider = None
        if project_id and hasattr(self.demo, "resolve_model_provider"):
            try:
                provider = self.demo.resolve_model_provider(state, project_id, "chapter_generation")
            except Exception:
                provider = None
        knowledge_base = getattr(self.demo, "knowledge_base", None)
        generation_anchors = _generation_anchors(workflow)
        generation_cas = technical_generation_anchor(state, project_id)
        result = write_volume(
            state, project_id, workflow, (payload.get("section") or "").strip() or None, provider,
            knowledge_base=knowledge_base,
            retry_failed=bool(payload.get("retry_failed")),
            sections=list(payload.get("sections") or []) or None,
            actor_id=principal.user.id,
        )
        drafted_chapter = state.chapters[result["chapter_id"]]
        return {
            **_draft_ledger_payload(workflow, generation_anchors),
            "generation_cas": generation_cas,
            "result": result,
            "content": drafted_chapter.content,
            "revision": drafted_chapter.revision,
            "response_tasks": workflow.get("response_tasks"),
            "technical_rag_audit": workflow.get("technical_rag_audit"),
            "technical_quality": None,
            "writer_model": workflow.get("writer_model"),
            "needs_regeneration": workflow.get("needs_regeneration"),
            "constraint_check": workflow.get("constraint_check"),
            "chapter_summaries": workflow.get("chapter_summaries"),
            "volume_writing_ledger": workflow.get("volume_writing_ledger"),
            "technical_verify": workflow.get("technical_verify"),
            "writing_blueprints": workflow.get("writing_blueprints"),
            "document_blueprint": workflow.get("document_blueprint"),
            "rag_usage_ledger": workflow.get("rag_usage_ledger"),
            "chapter_memory": workflow.get("chapter_memory"),
            "cross_dedupe_audit": workflow.get("cross_dedupe_audit"),
            "fact_source_audit": workflow.get("fact_source_audit"),
        }

    def _apply_technical_volume(self, state, actual, principal: Principal, drafted: dict) -> dict:
        result = drafted["result"]
        chapter = state.chapters.get(result["chapter_id"])
        if chapter is None:
            raise DomainError(404, "NOT_FOUND", "没有服务方案这一章。")
        if drafted.get("generation_cas") is not None:
            assert_technical_generation_anchor(state, chapter.project_id, drafted["generation_cas"])
        chapter.content = drafted["content"]
        # 版本号严禁从启动快照回写（drafted["revision"] 是生成开始时快照章节 +1）：
        # 逐节落库期间 live 版本已单调推进（如 r11→r12→r13），快照覆盖会让版本倒退（回退到 r11/r12），
        # 编辑台乐观锁与导出留痕全部失真。必须以数据库当前实时版本单调递增。
        chapter.revision = int(getattr(chapter, "revision", 0) or 0) + 1
        # 质量 8 条用户面已退役：即使历史工作流仍有旧键，也不能被草稿合并原样保留。
        actual.pop("technical_quality", None)
        live_tasks = dict(actual.get("response_tasks") or {})
        for key in VOLUME_DRAFT_KEYS:
            if drafted.get(key) is not None:
                actual[key] = drafted[key]
        if result.get("volume_loop_recorded"):
            # write_volume 在生成快照里登记的循环事实不会随草稿整体回写（避免覆盖生成期间
            # 人工队列处理结果）；在提交事务内对 live workflow 重新登记同一事实。
            # 必须在草稿 constraint_check 合并后登记，缺口才能进入本次循环事实。
            from icg.domain.technical_volume import _record_volume_loop
            _record_volume_loop(state, chapter.project_id, actual, chapter, principal.user.id)
        # 承诺账本随正文持久化（ISSUE-083 PR-2 封板 #5）——防覆盖守卫：
        # 生成期间若发生了更新的人工拍板（账本版本变化）或事实表编辑（哈希变化），
        # 绝不以生成快照的旧账本覆盖更新的活态状态。
        drafted_ledger = drafted.get("commitment_ledger")
        if isinstance(drafted_ledger, dict):
            live_ledger_version = _ledger_version(actual)
            live_sheet_hash = _fact_sheet_hash(actual.get("global_fact_sheet"))
            anchor_version = drafted.get("commitment_ledger_anchor", -1)
            anchor_sheet = drafted.get("fact_sheet_anchor", "")
            if live_ledger_version == anchor_version and live_sheet_hash == anchor_sheet:
                facts = actual.setdefault("technical_facts", {})
                if isinstance(facts, dict):
                    facts["commitment_ledger"] = deepcopy(drafted_ledger)
        anchor = drafted.get("fact_sheet_anchor")
        fact_changed = anchor is not None and anchor != _fact_sheet_hash(actual.get("global_fact_sheet"))
        touched = result.get("task_ids")
        if touched is not None and drafted.get("response_tasks") is not None:
            actual["response_tasks"] = merge_volume_tasks(live_tasks, drafted["response_tasks"], touched)
        if fact_changed:
            actual.pop("technical_verify", None)
            for task in (actual.get("response_tasks") or {}).values():
                task.pop("verify_body_hash", None)
                task.pop("verify_warnings", None)
        message = "技术分册已写入当前正文。" if not result["failed"] else "有的节没有生成成功，这些节保持原样，其他节已写入。"
        quality = result.get("quality") or {}
        if quality.get("warning"):
            message = f"{message} {quality['warning']} 允许导出，须可见警告。"
        from icg.domain.technical_constraint_check import completion_message
        message = completion_message(message, result.get("constraint_check"))
        job = self._job(state, chapter.project_id, "generate", message)
        return {"job": job, "chapters": [self._chapter_summary(state, actual, chapter, principal.user.id)]}


def technical_generation_anchor(state, project_id: str) -> dict:
    """CAS over authoritative writing source and the expected committed chapter.
    Only this session's successful per-section writes advance the chapter token.
    Generated response projections / progress are not part of the source token."""
    from icg.domain.technical_fact_sheet import prompt_fact_sheet_json
    workflow = state.workflows.get(project_id) or {}
    chapter_id = str((workflow.get("technical_outline") or {}).get("chapter_id") or "")
    chapter = state.chapters.get(chapter_id)
    if chapter is None:
        raise DomainError(409, "REQUIREMENT_NOT_READY", "没有服务方案这一章。")
    return {
        "chapter_id": chapter_id,
        "chapter_revision": chapter.revision,
        "chapter_content_hash": _fact_sheet_hash({"content": chapter.content or ""}),
        "plan_source": writing_source_fingerprint(state, project_id, chapter_id),
        "plan_confirmed": plan_is_current(state, project_id, chapter_id),
        "fact_sheet": _fact_sheet_hash(prompt_fact_sheet_json(workflow, state=state, project_id=project_id)),
        "manual_fact_sheet": _fact_sheet_hash(workflow.get("global_fact_sheet")),
        "ledger_version": _ledger_version(workflow),
    }


def assert_technical_generation_anchor(state, project_id: str, anchor: dict) -> None:
    if technical_generation_anchor(state, project_id) != anchor:
        raise DomainError(409, "INPUT_FINGERPRINT_STALE",
                          "生成期间目录、事实、承诺或正文已更新；停止旧输入写回，已提交小节请核对后重新生成。",
                          {"reason": "generation_input_stale"})


def _fact_sheet_hash(sheet: Any) -> str:
    """事实表版本锚点哈希：生成开始与落盘时各算一次，不一致即视为生成期间发生过人工编辑。"""
    if not isinstance(sheet, dict):
        return ""
    try:
        return hashlib.sha1(json.dumps(sheet, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()
    except (TypeError, ValueError):
        return ""


def _ledger_version(workflow: Any) -> int:
    if not isinstance(workflow, dict):
        return -1
    ledger = (workflow.get("technical_facts") or {}).get("commitment_ledger") or {}
    return int(ledger.get("version") or 0) if isinstance(ledger, dict) else -1


def _generation_anchors(workflow: Any) -> dict:
    """生成开始前捕获的账本/事实表锚点（ISSUE-083 PR-2 封板 #5）。"""
    return {
        "ledger_version": _ledger_version(workflow),
        "fact_sheet_hash": _fact_sheet_hash((workflow or {}).get("global_fact_sheet") if isinstance(workflow, dict) else None),
    }


def _draft_ledger_payload(workflow: Any, anchors: dict) -> dict:
    """随正文草稿携带的账本快照与锚点：写回时仅在活态账本/事实表未变动时落库。"""
    ledger = ((workflow or {}).get("technical_facts") or {}).get("commitment_ledger")
    return {
        "commitment_ledger": deepcopy(ledger) if isinstance(ledger, dict) else None,
        "commitment_ledger_anchor": (anchors or {}).get("ledger_version", -1),
        "fact_sheet_anchor": (anchors or {}).get("fact_sheet_hash", ""),
    }


VOLUME_DRAFT_KEYS = (
    "response_tasks", "technical_rag_audit", "writer_model",
    "needs_regeneration", "constraint_check", "chapter_summaries", "volume_writing_ledger",
    "technical_verify", "writing_blueprints", "document_blueprint", "rag_usage_ledger", "chapter_memory",
    # ISSUE-083 PR-2：跨章去重与事实来源拒收的工作区级审计随草稿持久化，不回退丢失。
    "cross_dedupe_audit", "fact_source_audit",
)


class GenerationOrchestrator(GenerationOrchestratorMixin):
    """章节生成独立领域编排服务。"""

    def __init__(self, workflow: Any = None):
        self._workflow_service = workflow

    def __getattr__(self, name: str) -> Any:
        if hasattr(self, "_workflow_service") and self._workflow_service is not None and hasattr(self._workflow_service, name):
            return getattr(self._workflow_service, name)
        raise AttributeError(f"'{type(self).__name__}' object has no attribute '{name}'")
