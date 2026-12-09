# 为什么有这个文件：招标文件解析作为后台任务运行，页面按任务进度显示（APP-M2-T020 / PRD v1.8 §5.12.4、§5.2.1）。
# 它解决什么问题：原先“开始解析”在一次请求里同步做完；扫描件交给 RAGFlow DeepDOC 后要几分钟，请求等满 ICG_TENDER_REMOTE_WAIT
# 仍没结果就返回“RAGFlow 解析中”，要人隔一会儿再点一次。现在启动后立即返回任务编号（202），后台线程按原解析流程反复取 RAGFlow 结果，
# 直到全部文件取回、失败、被取消或等满上限；每一步写入任务事件，页面经 SSE 实时看到，断线时改为轮询同一任务。
# 解析本身仍走 TenderOrchestrator.parse（同一套权限、版本、事务与抽取），这里只负责编排与进度，不另写一份解析。

from __future__ import annotations

import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from .domain import DomainError, Principal, iso_time, new_id
from .idempotency import fingerprint, lookup, remember, validate_key

TERMINAL = {"completed", "failed", "cancelled"}


def poll_seconds() -> float:
    try:
        return max(0.05, float(os.environ.get("ICG_PARSE_JOB_POLL_SECONDS", "10")))
    except ValueError:
        return 10.0


def max_wait_seconds() -> float:
    try:
        return max(1.0, float(os.environ.get("ICG_PARSE_JOB_MAX_WAIT_SECONDS", "1800")))
    except ValueError:
        return 1800.0


def _mirror(job: dict) -> dict:
    """任务列表（GET /api/v1/jobs、工作区 jobs）用的摘要，与同步任务同一形状。"""
    return {key: job.get(key) for key in ("id", "project_id", "type", "status", "progress", "message",
                                          "created_at", "completed_at", "error")} | {"recoverable": False}


ORPHAN_MESSAGE = "解析进程已重启或任务线程丢失，原任务中断；请重新开始解析。"
ORPHAN_ERROR = {"code": "PARSER_INTERRUPTED", "message": ORPHAN_MESSAGE}


def _syncs_job_table(repository: Any) -> bool:
    """demo_job 是 MySQL 表；内存单测仓储没有该表，额外全态事务会拖慢后台线程启动。"""
    return hasattr(repository, "save_job") and getattr(repository, "mode", "") != "memory"


def completion_for(requirements: int, facts: int, signal: dict) -> tuple[str, str, dict | None]:
    """抽取大面积超时、评分表疑似未抽出或目录模型失败时，完成态必须带降质码，不能写成干净的解析完成。"""
    extract_degraded = bool(signal.get("extract_degraded"))
    tree_failed = bool(signal.get("tree_model_failed"))
    scoring_missing = bool(signal.get("scoring_extract_missing"))
    scoring_truncated = bool(signal.get("scoring_fallback_truncated"))
    chunks_attempted = int(signal.get("chunks_attempted") or 0)
    pages_read = int(signal.get("pages_read") or 0)
    low_coverage = chunks_attempted >= 4 and pages_read * 2 < chunks_attempted
    if not extract_degraded and not tree_failed and not scoring_missing and not scoring_truncated and not low_coverage:
        message = f"解析完成：{requirements} 条条款、{facts} 项事实，须人工逐项核对后确认。"
        return "completed", message, None
    timeout_count = int(signal.get("timeout_count") or 0)
    parts = ["解析结束，结果降质。"]
    if extract_degraded:
        parts.append(f"抽取条款有 {timeout_count} 块超时，只读完 {pages_read} 块，不能当作完整抽取。")
    elif low_coverage:
        parts.append(f"抽取覆盖不足：{chunks_attempted} 块只读完 {pages_read} 块，不能当作完整抽取。")
    if scoring_missing:
        parts.append("原文含评分表但评分项疑似未抽出（已尝试模型定向兜底仍未抽出），评分响应无法挂载，建议重新解析。")
    if scoring_truncated:
        parts.append("评分表模型兜底输出被截断，评分项可能不完整，请核对或重新解析。")
    if tree_failed:
        parts.append("编排目录的模型失败，目录是规则兜底。")
    message = "".join(parts)
    code = "EXTRACT_DEGRADED" if (extract_degraded or scoring_missing or scoring_truncated or low_coverage) else "TREE_MODEL_FAILED"
    return "completed", message, {"code": code, "message": message}


class ParseJobRunner:
    """每个进程一个；部署为单进程（/health 的 single_process）。
    长耗时解析只在本类线程池里跑，不占 FastAPI 请求线程；进程崩溃留下的
    running/queued 任务在启动时与再次 start 时收口为 failed，避免 UI 卡死。"""

    def __init__(self, workflow: Any, jobs: Any) -> None:
        self.workflow = workflow
        self.jobs = jobs
        self.demo = workflow.demo
        self.repository = workflow.repository
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="parse-job")
        self._running: set[str] = set()
        self._lock = threading.Lock()

    def fail_orphans(self) -> int:
        """进程接线时调用：上一进程留下的非终态 parse 任务一律标失败。"""
        count = 0

        def operation(state):
            nonlocal count
            for job in list(state.recoverable_jobs.values()):
                if job.get("type") != "parse" or job.get("status") in TERMINAL:
                    continue
                self._fail_orphan_job(state, job)
                count += 1
            return count

        self.repository.transaction(operation)
        return count

    def _fail_orphan_job(self, state, job: dict) -> None:
        previous = job["status"]
        now = iso_time(self.demo._now())
        job.update(status="failed", progress=100, message=ORPHAN_MESSAGE,
                   completed_at=now, error=dict(ORPHAN_ERROR))
        self.jobs._append(job, "job.status_changed", payload={"from": previous, "to": "failed"})
        self.jobs._append(job, "job.failed",
                          payload={"status": "failed", "completed_at": now, "error": ORPHAN_ERROR["code"]})
        state.jobs[job["id"]] = _mirror(job)

    def _is_live(self, job_id: str) -> bool:
        with self._lock:
            return job_id in self._running

    # ------------------------------------------------------------ 启动

    def start(self, principal: Principal, project_id: str, payload: dict, expected: str | None, key: str | None) -> dict:
        key = validate_key(key)
        request_fingerprint = fingerprint("parse.job", payload, expected)

        def operation(state):
            project = self.demo._project(state, principal, project_id)
            self.workflow._authorize(state, principal, project_id, "parse.run", payload)
            replay = lookup(state, project_id, principal.user.id, key, request_fingerprint, self.demo._now())
            if replay is not None:
                return replay
            active = next((j for j in state.recoverable_jobs.values()
                           if j.get("project_id") == project_id and j.get("type") == "parse"
                           and j.get("status") not in TERMINAL), None)
            if active is not None:
                if self._is_live(active["id"]):
                    return self._public(active)  # 同一项目只跑一个解析任务，重复点击回到原任务
                # 进程崩溃或线程丢失后的僵尸任务：收口后允许重新开跑
                self._fail_orphan_job(state, active)
            self.workflow._version(project.revision, expected)
            workflow = state.workflows.get(project_id) or {}
            files = workflow.get("files") or {}
            selected = payload.get("file_ids")
            selected = list(files) if selected is None else selected
            if not selected or len(selected) != len(set(selected)):
                raise DomainError(422, "FILES_REQUIRED", "请选择至少一份未重复的招标文件。")
            if any(identity not in files for identity in selected):
                raise DomainError(404, "NOT_FOUND", "所选文件不存在或不属于本项目。")
            now = iso_time(self.demo._now())
            job_id = new_id("job")
            job = {"id": job_id, "project_id": project_id, "type": "parse", "status": "queued", "progress": 0,
                   "message": f"已排队：解析 {len(selected)} 份招标文件。", "created_at": now, "completed_at": None,
                   "error": None, "events": [], "recoverable": True, "live": True,
                   "created_by": principal.user.id, "file_ids": payload.get("file_ids"),
                   "service": payload.get("service") or "auto"}
            state.recoverable_jobs[job_id] = job
            state.jobs[job_id] = _mirror(job)
            body = self._public(job)
            remember(state, project_id, principal.user.id, key, request_fingerprint, body, self.demo._now())
            return body

        body = self.repository.transaction(operation)
        if _syncs_job_table(self.repository):
            self.repository.save_job({
                "id": body["id"], "job_type": "parse", "project_id": body["project_id"],
                "status": body["status"], "progress": body["progress"], "step_name": body["message"],
                "created_by": principal.user.id, "created_at": body["created_at"], "recoverable": True,
            })
        self.submit(body["id"], principal)
        return body

    def submit(self, job_id: str, principal: Principal) -> None:
        # 后台执行与写回一律使用任务执行身份：启动请求的完整鉴权已在 start/retry 入口完成，
        # 解析（含目录编排回写）可能跨过登录会话 30 分钟过期点，写回不得因此丢产出（ISSUE-061）。
        from .domain import task_principal
        principal = task_principal(principal)
        with self._lock:
            if job_id in self._running:
                return
            self._running.add(job_id)
        self._executor.submit(self._run, job_id, principal)

    def _public(self, job: dict) -> dict:
        from .recoverable_jobs import _public
        return _public(job)

    # ------------------------------------------------------------ 后台执行

    def _update(self, job_id: str, change) -> dict | None:
        """在一个事务里改任务并同步任务列表摘要；返回改后的任务副本。"""
        def operation(state):
            job = state.recoverable_jobs.get(job_id)
            if job is None:
                return None
            change(state, job)
            state.jobs[job_id] = _mirror(job)
            return dict(job)
        updated = self.repository.transaction(operation)
        if updated is not None and _syncs_job_table(self.repository) and hasattr(self.repository, "update_job_progress"):
            self.repository.update_job_progress(
                job_id, int(updated.get("progress") or 0), status=updated.get("status"),
                step_name=updated.get("message"), error_json=updated.get("error"),
                result_json={"sections": updated.get("sections")} if updated.get("sections") else None,
            )
        return updated

    def _progress(self, job_id: str, progress: int, message: str) -> dict | None:
        def change(state, job):
            if job["status"] in TERMINAL:
                return
            job["progress"] = max(job.get("progress", 0), min(99, progress))
            job["message"] = message
            self.jobs._append(job, "job.progress", payload={"progress": job["progress"], "message": message})
        return self._update(job_id, change)

    def _finish(self, job_id: str, status: str, message: str, error: dict | None = None) -> None:
        def change(state, job):
            if job["status"] in TERMINAL:
                return
            previous = job["status"]
            now = iso_time(self.demo._now())
            job.update(status=status, progress=100, message=message, completed_at=now, error=error)
            self.jobs._append(job, "job.status_changed", payload={"from": previous, "to": status})
            if status == "completed":
                self.jobs._append(job, "job.progress", payload={"progress": 100, "message": message})
                self.jobs._append(job, "job.completed", payload={
                    "status": "completed", "completed_at": now,
                    "error": (error or {}).get("code"), "message": message,
                })
            else:
                self.jobs._append(job, "job.failed", payload={"status": "failed", "completed_at": now,
                                                               "error": (error or {}).get("code", "INTERNAL_ERROR")})
        self._update(job_id, change)

    def _status(self, job_id: str) -> str | None:
        job = self.repository.read().recoverable_jobs.get(job_id)
        return job.get("status") if job else None

    def _run(self, job_id: str, principal: Principal) -> None:
        try:
            self._loop(job_id, principal)
        except Exception:  # 未预料的异常：任务如实记失败，不留在“进行中”
            self._finish(job_id, "failed", "解析任务异常中断，请重试；已取回的结果保留。",
                         {"code": "INTERNAL_ERROR", "message": "解析任务异常中断。"})
        finally:
            with self._lock:
                self._running.discard(job_id)
            if self._status(job_id) == "queued":
                self.submit(job_id, principal)  # 结束前恰好被重试：接着执行，不留在排队

    def _loop(self, job_id: str, principal: Principal) -> None:
        def begin(state, job):
            if job["status"] != "queued":
                return
            job["status"] = "running"
            job["message"] = "正在提取文字与抽取条款。"
            self.jobs._append(job, "job.status_changed", payload={"from": "queued", "to": "running"})
            self.jobs._append(job, "job.progress", payload={"progress": 5, "message": job["message"]})
            job["progress"] = 5
        job = self._update(job_id, begin)
        if job is None or job["status"] != "running":
            return
        project_id = job["project_id"]
        payload = {"file_ids": job["file_ids"]} if job.get("file_ids") is not None else {}
        if job.get("service") not in (None, "auto"):
            payload["service"] = job["service"]  # 换服务重试（PRD §5.2.1 异常与边界）
        started = time.monotonic()
        attempt = 0
        while True:
            if self._status(job_id) != "running":
                return  # 已取消
            attempt += 1
            settled: list[list[str]] = []

            def outline_ready(result, settled=settled):
                settled.append(self._settle(job_id, project_id, payload, result))

            try:
                result = self._parse_once(principal, project_id, payload, job_id, outline_ready)
            except DomainError as error:
                self._drop_inner_job({"job": {"id": (error.details or {}).get("job_id")}})
                self._finish(job_id, "failed", error.message, {"code": error.code, "message": error.message})
                return
            pending = settled[0] if settled else self._settle(job_id, project_id, payload, result)
            if not pending:
                return
            waited = time.monotonic() - started
            if waited >= max_wait_seconds():
                message = (f"{len(pending)} 份文件在 RAGFlow 识别已超过 {int(waited // 60)} 分钟仍未完成，任务停止；"
                           "可稍后重试接着取回结果。")
                self._finish(job_id, "failed", message, {"code": "PARSER_UNAVAILABLE", "message": message})
                return
            share = min(1.0, waited / max_wait_seconds())
            self._progress(job_id, 10 + int(share * 80),
                           f"RAGFlow 正在识别 {len(pending)} 份文件的版面与文字（已等待 {int(waited)} 秒，第 {attempt} 次取回）。")
            time.sleep(poll_seconds())

    def _settle(self, job_id: str, project_id: str, payload: dict, result: dict) -> list[str]:
        """抽取与目录都落库、没有待取回文件时收口为完成；返回仍在 RAGFlow 识别的文件。
        矩阵检索、本标索引在目录就绪之后才跑，不计入解析作业。"""
        self._drop_inner_job(result)
        pending = self._pending_files(project_id, payload)
        if not pending:
            requirements = len(result.get("requirements") or [])
            facts = len(result.get("facts") or [])
            status, message, error = completion_for(requirements, facts, self._honesty(project_id))
            self._finish(job_id, status, message, error)
        return pending

    def _on_stage(self, job_id: str, stage: str, message: str, fraction: float = 0.0) -> None:
        if stage == "tree":
            progress = 96
        else:
            bounded = min(1.0, max(0.0, float(fraction or 0)))
            progress = 30 + int(bounded * 62)
        self._progress(job_id, progress, message)

    def _honesty(self, project_id: str) -> dict:
        workflow = self.repository.read().workflows.get(project_id) or {}
        model = workflow.get("technical_extract_model") or {}
        outline = workflow.get("technical_outline") or {}
        return {
            "extract_degraded": bool(workflow.get("extract_degraded")),
            "timeout_count": int(workflow.get("extract_timeout_count") or model.get("timeout_count") or 0),
            "pages_read": int(model.get("pages_read") or 0),
            "chunks_attempted": int(model.get("chunks_attempted") or 0),
            "scoring_extract_missing": bool(workflow.get("scoring_extract_missing")),
            "scoring_fallback_truncated": bool(workflow.get("scoring_fallback_truncated")),
            "tree_model_failed": bool(outline.get("tree_model_failed") or workflow.get("tree_model_failed")),
            "outline_source": outline.get("outline_source") or workflow.get("outline_source") or "",
        }

    def _parse_once(self, principal: Principal, project_id: str, payload: dict, job_id: str | None = None,
                    on_outline_ready=None) -> dict:
        """按当前项目版本调用一次原解析；期间别人改了项目（版本冲突）时用新版本重试。"""
        bound_job = job_id

        def on_stage(stage, message, fraction=0.0):
            if bound_job:
                self._on_stage(bound_job, stage, message, fraction)

        for _ in range(3):
            revision = self.repository.read().projects[project_id].revision
            try:
                return self.workflow.parse(
                    principal, project_id, dict(payload), str(revision), new_id("parse-job-call"),
                    on_stage=on_stage, on_outline_ready=on_outline_ready,
                )
            except DomainError as error:
                if error.code != "VERSION_CONFLICT":
                    raise
        raise DomainError(409, "VERSION_CONFLICT", "解析期间项目被反复修改，请稍后重试。")

    def _drop_inner_job(self, result: dict) -> None:
        """每次调用原解析会记一条同步解析任务。外层可恢复任务已代表这次解析，不能从列表里删掉。"""
        inner = (result.get("job") or {}).get("id")
        if not inner:
            return

        def operation(state):
            if inner in state.recoverable_jobs:
                return None
            state.jobs.pop(inner, None)
            return None

        self.repository.transaction(operation)

    def _pending_files(self, project_id: str, payload: dict) -> list[str]:
        files = (self.repository.read().workflows.get(project_id) or {}).get("files") or {}
        selected = payload.get("file_ids") or list(files)
        return [identity for identity in selected if (files.get(identity) or {}).get("status") == "parsing_remote"]
