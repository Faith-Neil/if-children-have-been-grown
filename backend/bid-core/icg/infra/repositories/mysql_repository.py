# 为什么有这个文件：MySQL 连接与全量聚合持久化仓储（MysqlConnectionRepository）。
# 它解决什么问题：集中管理 MySQL 事务、连接池惰性初始化、会话/租约/回执同步，并代理至各领域实体的子仓储。

from __future__ import annotations

from dataclasses import replace

import json
from datetime import datetime
import threading
from threading import Lock
from typing import Any, Callable, TypeVar

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from icg.domain.domain import Chapter, DemoState, DomainError, Lease, Project, iso_time
from icg.infra.mysql_gate import create_mysql_engine, RECEIPT_TTL
from icg.infra.memory_repository import MemoryRepository, seed_state
from icg.infra.repositories.common import as_timestamp, parse_db_timestamp, utc_naive, json_value
from icg.infra.repositories.chapters import merge_meta, read_chapter, save_chapter, commit_chapter_version, chapter_snapshot, save_chapters_diff
from icg.infra.repositories.checks_exports import (
    save_check, read_check, list_checks_by_project, delete_check, check_snapshot, save_checks_diff,
    save_export, read_export, update_export_status, list_exports_by_project, delete_export,
)
from icg.infra.repositories.library import (
    save_library_item, read_library_item, list_library_items, delete_library_item,
    commit_library_revision, list_library_revisions,
)
from icg.infra.repositories.sla import (
    save_sla_template, read_sla_template, list_sla_templates, delete_sla_template,
)
from icg.infra.repositories.jobs import (
    save_workflow, read_workflow, delete_workflow,
    save_job, read_job, update_job_progress, list_jobs_by_project, delete_job,
)
from icg.infra.repositories.projects import project_snapshot, team_snapshot, save_projects
from icg.infra.repositories.model_config import save_model_configs
from icg.infra.repositories.state_entries import StateEntryStore, dumps as entry_dumps, loads as entry_loads, snapshot as entry_snapshot
from icg.infra.repositories import hot_reads

T = TypeVar("T")


def lease_snapshot(state: DemoState) -> dict:
    """提取状态中所有租约快照。"""
    snapshot = {}
    for chapter_id, chapter in state.chapters.items():
        lease = chapter.lock
        snapshot[chapter_id] = None if lease is None else (
            lease.token, lease.owner_id, lease.session_token, float(lease.expires_at),
            lease.acquired_at, lease.heartbeat_at, lease.lock_reason,
            lease.taken_over_from_user_id, lease.takeover_reason,
            lease.released_at, lease.release_reason, lease.company_id, lease.record_version,
        )
    return snapshot


def same_receipt(previous: dict, receipt: dict) -> bool:
    """比对两个幂等回执是否完全一致。"""
    return (previous.get("fingerprint") == receipt.get("fingerprint")
            and previous.get("result") == receipt.get("result"))


_lease_snapshot = lease_snapshot
_same_receipt = same_receipt


class MysqlConnectionRepository:
    """MySQL 持久化仓储。"""
    mode = "mysql"

    def __init__(self, url: str):
        self._url = url
        self._engine = None
        self._engine_lock = Lock()
        # 生产环境不加载合成种子数据（示例公司、项目、账号、资料）：库里有什么就是什么，管理员首次登录时初始化。
        from icg.domain.domain import DemoState, _production_mode
        production = _production_mode()
        initial = DemoState() if production else seed_state()
        # 开发种子是热路径鉴权的只读兜底；不要每次从聚合内存态深拷贝整库。
        self._development_seed_accounts = {} if production else dict(initial.accounts)
        self._memory = MemoryRepository(initial)
        # 其余业务状态（工作流、账号、资料库、任务、审计等）按条目写入 demo_state_entry（ISSUE-041）。
        self._entries = StateEntryStore()
        self._entry_context = threading.local()

    @property
    def engine(self):
        if self._engine is not None:
            return self._engine
        with self._engine_lock:
            if self._engine is None:
                engine = create_mysql_engine(self._url)
                try:
                    with engine.connect() as connection:
                        connection.exec_driver_sql("SELECT 1")
                except Exception:
                    engine.dispose()
                    raise
                self._engine = engine
            return self._engine

    def read_auth_state(self, token: str) -> DemoState:
        return hot_reads.read_auth_state(self, token)

    def read_session_state(self, principal: Any, project_id: str | None = None) -> DemoState:
        return hot_reads.read_session_state(self, principal, project_id)

    def read_project_brief_state(self, project_id: str, principal: Any) -> DemoState:
        return hot_reads.read_project_brief_state(self, project_id, principal)

    def read_project_state(self, project_id: str, principal: Any) -> DemoState:
        return hot_reads.read_project_state(self, project_id, principal)

    def read_service_store(self, entry_id: str) -> dict:
        return hot_reads.read_service_store(self, entry_id)

    def touch_project_access(self, project_id: str, accessed_at: float, *, status: str | None = None) -> None:
        with self.engine.begin() as connection:
            available = hot_reads.project_column_names(self, connection)
            assignments = []
            params: dict[str, Any] = {"id": project_id}
            if "last_accessed_at" in available:
                assignments.append("last_accessed_at = :accessed_at")
                params["accessed_at"] = utc_naive(accessed_at)
            if status and "status" in available:
                assignments.append("status = :status")
                params["status"] = status
            if assignments:
                connection.execute(text("UPDATE demo_project SET " + ", ".join(assignments) + " WHERE id = :id"), params)

    def list_project_summaries(self, user: Any, *, page: int | None, page_size: int,
                               sort: str, keyword: str, status: str, response: Any, sensitive: str = "") -> dict:
        state = DemoState()
        with self.engine.begin() as connection:
            hot_reads.load_projects(connection, self, state)
        from icg.domain.project_access import is_platform_super, member
        superuser = is_platform_super(user)
        rows = [project for project in state.projects.values()
                if not project.is_deleted and (
                    superuser or (project.company_id == user.company_id
                                  and member(state, project.id, user.id)))]
        needle = (keyword or "").strip().lower()
        if needle:
            rows = [project for project in rows if needle in (project.name or "").lower()
                    or needle in (project.tender_number or "").lower()]
        if status:
            rows = [project for project in rows if project.status == status]
        if sensitive == "sensitive":
            rows = [project for project in rows if bool(project.sensitive)]
        elif sensitive == "normal":
            rows = [project for project in rows if not bool(project.sensitive)]
        key = sort if sort in ("last_accessed_at", "updated_at", "created_at") else "last_accessed_at"
        rows.sort(key=lambda project: getattr(project, key, None) or 0, reverse=True)
        total = len(rows)
        if page is not None:
            size = max(1, min(int(page_size or 20), 100))
            start = (max(1, int(page)) - 1) * size
            rows = rows[start:start + size]
        else:
            size = page_size
        return {"projects": [response(project) for project in rows], "total": total,
                "page": page, "page_size": size, "sort": key, "keyword": keyword or "", "status": status or "",
                "sensitive": sensitive or ""}

    def read_chapter(self, chapter_id: str) -> dict | None:
        return read_chapter(self.engine, chapter_id)

    def save_chapter(self, chapter: Chapter | dict, expected_revision: int | None = None, updated_at: datetime | None = None) -> None:
        save_chapter(self.engine, chapter, expected_revision=expected_revision, updated_at=updated_at)

    def commit_chapter_version(self, chapter_id: str, content: str, expected_revision: int,
                               new_revision: int, created_by: str,
                               updated_at: datetime | None = None) -> dict:
        return commit_chapter_version(self.engine, chapter_id, content, expected_revision,
                                      new_revision, created_by, updated_at=updated_at)

    def save_check(self, check_data: dict, updated_at: datetime | None = None) -> None:
        save_check(self.engine, check_data, updated_at=updated_at)

    def read_check(self, check_id: str) -> dict | None:
        return read_check(self.engine, check_id)

    def list_checks_by_project(self, project_id: str, volume_id: str | None = None, limit: int = 50, offset: int = 0) -> list[dict]:
        return list_checks_by_project(self.engine, project_id, volume_id=volume_id, limit=limit, offset=offset)

    def delete_check(self, check_id: str) -> bool:
        return delete_check(self.engine, check_id)

    def save_export(self, export_data: dict, updated_at: datetime | None = None) -> None:
        save_export(self.engine, export_data, updated_at=updated_at)

    def read_export(self, export_id: str) -> dict | None:
        return read_export(self.engine, export_id)

    def update_export_status(self, export_id: str, status: str, file_path: str | None = None, file_size: int | None = None) -> bool:
        return update_export_status(self.engine, export_id, status, file_path=file_path, file_size=file_size)

    def list_exports_by_project(self, project_id: str, export_type: str | None = None, limit: int = 50, offset: int = 0) -> tuple[list[dict], int]:
        return list_exports_by_project(self.engine, project_id, export_type=export_type, limit=limit, offset=offset)

    def delete_export(self, export_id: str) -> bool:
        return delete_export(self.engine, export_id)

    def save_library_item(self, item_data: dict, expected_revision: int | None = None, updated_at: datetime | None = None) -> None:
        save_library_item(self.engine, item_data, expected_revision=expected_revision, updated_at=updated_at)

    def read_library_item(self, item_id: str) -> dict | None:
        return read_library_item(self.engine, item_id)

    def list_library_items(self, company_id: str, category: str | None = None, status: str | None = None, limit: int = 50, offset: int = 0) -> tuple[list[dict], int]:
        return list_library_items(self.engine, company_id, category=category, status=status, limit=limit, offset=offset)

    def delete_library_item(self, item_id: str) -> bool:
        return delete_library_item(self.engine, item_id)

    def commit_library_revision(self, item_id: str, payload: dict, expected_revision: int, new_revision: int, changed_by: str, change_reason: str | None = None, updated_at: datetime | None = None) -> dict:
        return commit_library_revision(self.engine, item_id, payload, expected_revision, new_revision, changed_by, change_reason=change_reason, updated_at=updated_at)

    def list_library_revisions(self, item_id: str) -> list[dict]:
        return list_library_revisions(self.engine, item_id)

    def save_sla_template(self, template_data: dict, expected_revision: int | None = None, updated_at: datetime | None = None) -> None:
        save_sla_template(self.engine, template_data, expected_revision=expected_revision, updated_at=updated_at)

    def read_sla_template(self, template_id: str) -> dict | None:
        return read_sla_template(self.engine, template_id)

    def list_sla_templates(self, company_id: str, level: str | None = None) -> list[dict]:
        return list_sla_templates(self.engine, company_id, level=level)

    def delete_sla_template(self, template_id: str) -> bool:
        return delete_sla_template(self.engine, template_id)

    def save_workflow(self, workflow_data: dict, expected_revision: int | None = None, updated_at: datetime | None = None) -> None:
        save_workflow(self.engine, workflow_data, expected_revision=expected_revision, updated_at=updated_at)

    def read_workflow(self, project_id: str) -> dict | None:
        return read_workflow(self.engine, project_id)

    def delete_workflow(self, project_id: str) -> bool:
        return delete_workflow(self.engine, project_id)

    def save_job(self, job_data: dict, updated_at: datetime | None = None) -> None:
        save_job(self.engine, job_data, updated_at=updated_at)

    def read_job(self, job_id: str) -> dict | None:
        return read_job(self.engine, job_id)

    def update_job_progress(self, job_id: str, progress: int, status: str | None = None, step_name: str | None = None, error_json: Any = None, result_json: Any = None, updated_at: datetime | None = None) -> bool:
        return update_job_progress(self.engine, job_id, progress, status=status, step_name=step_name, error_json=error_json, result_json=result_json, updated_at=updated_at)

    def list_jobs_by_project(self, project_id: str, job_type: str | None = None, status: str | None = None, limit: int = 50, offset: int = 0) -> tuple[list[dict], int]:
        return list_jobs_by_project(self.engine, project_id, job_type=job_type, status=status, limit=limit, offset=offset)

    def delete_job(self, job_id: str) -> bool:
        return delete_job(self.engine, job_id)

    def read(self):
        state = self._memory.read()
        self._entry_context.keys = None
        self._load_shared(state, set())
        state.cap_receipts = False
        return state

    def touch_session(self, token: str, at: float | None = None) -> None:
        """滑动续期定向写入：行级原子合并，绝不整行覆盖、绝不回退时间戳。

        进程内存只反映本进程见过的令牌；重启后内存为空，若从内存序列化整行覆盖，
        会把其他在线用户的会话时间戳从 MySQL 记录里抹掉（等同于强制登出）。
        因此在独立短事务内 SELECT ... FOR UPDATE 锁定这一条 session_times 记录，
        读出库中全部现有令牌，仅对目标 token 写入单调不回退的 max(existing, new)，
        再写回并递增 rev；记录不存在时才插入。全程不加载全库业务状态。
        写入失败只记告警不阻断请求：续期丢失的最坏结果是会话按时过期，属安全方向退化。"""
        import logging
        import time as _time
        moment = float(at if at is not None else _time.time())
        try:
            with self.engine.begin() as connection:
                row = connection.execute(text(
                    "SELECT body FROM demo_state_entry WHERE scope = 'service_store' AND entry_id = 'session_times' FOR UPDATE"
                )).one_or_none()
                if row is None:
                    body = entry_dumps({"tokens": {token: moment}})
                    connection.execute(text(
                        "INSERT INTO demo_state_entry (scope, entry_id, rev, body, updated_at) "
                        "VALUES ('service_store', 'session_times', 1, :body, NOW(6))"
                    ), {"body": body})
                    merged_tokens = {token: moment}
                else:
                    raw = row[0]
                    stored = entry_loads(raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else raw) or {}
                    tokens = dict(stored.get("tokens") or {})
                    existing = tokens.get(token)
                    # 单调不回退：时钟回拨或乱序续期绝不让会话活动时间变早。
                    tokens[token] = max(float(existing), moment) if isinstance(existing, (int, float)) else moment
                    merged_tokens = tokens
                    body = entry_dumps({"tokens": tokens})
                    connection.execute(text(
                        "UPDATE demo_state_entry SET body = :body, rev = rev + 1, updated_at = NOW(6) "
                        "WHERE scope = 'service_store' AND entry_id = 'session_times'"
                    ), {"body": body})
        except Exception as error:
            logging.getLogger("icg").warning("session touch persist skipped: %s", type(error).__name__)
            merged_tokens = {token: moment}
        # 内存侧与库中合并结果对齐（本进程后续读取一致；多出的其他令牌无害，下次条目加载会校准）。
        self._memory.merge_session_times(merged_tokens)

    def transaction(self, operation: Callable[..., T]) -> T:
        loaded_project_ids: set[str] = set()
        loaded_chapter_ids: set[str] = set()
        loaded_check_ids: set[str] = set()
        entry_keys: list = []
        entry_updates: dict = {}

        captured: dict[str, DemoState] = {}

        def wrapped(state: DemoState) -> T:
            captured["state"] = state
            self._entry_context.keys = entry_keys
            self._load_shared(state, loaded_project_ids, loaded_chapter_ids, loaded_check_ids)
            state.cap_receipts = False
            before_sessions = dict(state.sessions)
            before_receipts = {key: dict(receipt) for key, receipt in state.workflow_receipts.items()}
            before_leases = lease_snapshot(state)
            before_projects = project_snapshot(state)
            before_teams = team_snapshot(state)
            # 按值快照：更新接口原地修改配置对象，浅拷贝会让前后相同、修改永远写不进库
            before_configs = {cid: replace(cfg) for cid, cfg in state.model_configs.items()}
            before_bindings = dict(state.project_model_configs)
            before_chapters = chapter_snapshot(state)
            before_checks = check_snapshot(state)
            before_entries = entry_snapshot(state)
            result = operation(state)
            self._save_shared(
                before_sessions, dict(state.sessions), before_receipts, state.workflow_receipts,
                before_leases, lease_snapshot(state),
                before_projects, project_snapshot(state), before_teams, team_snapshot(state),
                loaded_project_ids,
                before_configs, dict(state.model_configs),
                before_bindings, dict(state.project_model_configs),
                before_chapters, chapter_snapshot(state), state.chapters, loaded_chapter_ids,
                before_checks, check_snapshot(state), state.checks, loaded_check_ids,
                before_entries, entry_snapshot(state), entry_updates,
            )
            state.sessions.clear()
            state.workflow_receipts.clear()
            for chapter in state.chapters.values():
                chapter.lock = None
            state.cap_receipts = True
            return result

        try:
            result = self._memory.transaction(wrapped)
        except BaseException:
            self._entries.forget(entry_keys)
            raise
        self._entries.commit(entry_updates)
        # 合并重试写库的 session_times 必须立刻同步进内存工作快照：
        # 否则内存里仍是本事务合并前的旧令牌映射，下一次事务会以旧快照 diff 覆盖数据库，
        # 把并发实例刚写入的续期时间戳回退掉。非冲突路径写回内容相同，是无害恒等操作。
        merged_key = ("service_store", "session_times")
        merged_update = entry_updates.get(merged_key)
        if merged_update is not None and "state" in captured:
            merged_body = entry_loads(merged_update[1]) or {}
            store = captured["state"].service_stores.setdefault("session_times", {})
            store["tokens"] = dict(merged_body.get("tokens") or {})
        return result

    def _load_shared(self, state: DemoState, loaded_project_ids: set[str],
                     loaded_chapter_ids: set[str] | None = None,
                     loaded_check_ids: set[str] | None = None) -> None:
        with self.engine.begin() as connection:
            connection.execute(text("DELETE FROM idempotency_receipt WHERE expires_at <= NOW(6)"))
            sessions = connection.execute(text("SELECT token, user_id FROM user_session")).all()
            receipts = connection.execute(text(
                "SELECT scope_id, user_id, idempotency_key, fingerprint, result_json, created_at "
                "FROM idempotency_receipt"
            )).all()
            try:
                leases = connection.execute(text(
                    "SELECT chapter_id, token, owner_id, session_token, expires_at, "
                    "acquired_at, heartbeat_at, lock_reason, taken_over_from_user_id, "
                    "takeover_reason, released_at, release_reason, company_id, record_version "
                    "FROM chapter_lease WHERE released_at IS NULL"
                )).all()
                loaded = {
                    row[0]: Lease(
                        token=row[1],
                        owner_id=row[2],
                        session_token=row[3],
                        expires_at=as_timestamp(row[4]),
                        acquired_at=as_timestamp(row[5]) if row[5] else None,
                        heartbeat_at=as_timestamp(row[6]) if row[6] else None,
                        lock_reason=row[7],
                        taken_over_from_user_id=row[8],
                        takeover_reason=row[9],
                        released_at=as_timestamp(row[10]) if row[10] else None,
                        release_reason=row[11],
                        company_id=row[12],
                        record_version=int(row[13]) if row[13] is not None else 1,
                    )
                    for row in leases
                }
            except Exception:
                leases = connection.execute(text(
                    "SELECT chapter_id, token, owner_id, session_token, expires_at FROM chapter_lease"
                )).all()
                loaded = {
                    chapter_id: Lease(token, owner_id, session_token, as_timestamp(expires_at))
                    for chapter_id, token, owner_id, session_token, expires_at in leases
                }
            try:
                projects = connection.execute(text(
                    "SELECT id, name, company_id, revision, tender_number, deadline, is_sensitive, "
                    "tender_type, budget_amount_cents, deadline_at, security_level, industry, is_archived, "
                    "created_by, created_at, updated_by, updated_at, record_version, is_deleted, last_accessed_at, status "
                    "FROM demo_project"
                )).all()
                has_full_project_schema = True
            except Exception:
                projects = connection.execute(text(
                    "SELECT id, name, company_id, revision, tender_number, deadline, is_sensitive FROM demo_project"
                )).all()
                has_full_project_schema = False
            teams = connection.execute(text(
                "SELECT project_id, team_json FROM demo_project_team"
            )).all()
        state.sessions = {token: user_id for token, user_id in sessions}
        state.workflow_receipts = {
            (scope_id, user_id, key): {
                "fingerprint": fingerprint,
                "result": json_value(result_json),
                "created_at": as_timestamp(created_at),
            }
            for scope_id, user_id, key, fingerprint, result_json, created_at in receipts
        }
        for chapter_id, chapter in state.chapters.items():
            chapter.lock = loaded.get(chapter_id)
        loaded_project_ids.clear()
        loaded_project_ids.update(project_id for project_id, *_rest in projects)
        if has_full_project_schema:
            for (
                project_id, name, company_id, revision, tender_number, deadline, sensitive,
                tender_type, budget_amount_cents, deadline_at, security_level, industry, is_archived,
                created_by, created_at, updated_by, updated_at, record_version, is_deleted,
                last_accessed_at, status
            ) in projects:
                state.projects[project_id] = Project(
                    id=project_id,
                    name=name,
                    company_id=company_id,
                    revision=int(revision),
                    tender_number=tender_number or "",
                    deadline=deadline or "",
                    sensitive=bool(sensitive),
                    tender_type=tender_type or "comprehensive",
                    budget_amount_cents=int(budget_amount_cents) if budget_amount_cents is not None else 0,
                    deadline_at=parse_db_timestamp(deadline_at),
                    security_level=security_level or "internal",
                    industry=industry or "it",
                    is_archived=bool(is_archived),
                    created_by=created_by or "",
                    created_at=parse_db_timestamp(created_at),
                    updated_by=updated_by or "",
                    updated_at=parse_db_timestamp(updated_at),
                    record_version=int(record_version) if record_version is not None else 1,
                    is_deleted=bool(is_deleted),
                    last_accessed_at=parse_db_timestamp(last_accessed_at),
                    status=status or "preparing",
                )
        else:
            for project_id, name, company_id, revision, tender_number, deadline, sensitive in projects:
                state.projects[project_id] = Project(
                    project_id, name, company_id, int(revision),
                    tender_number or "", deadline or "", bool(sensitive),
                )
        for project_id, team_json in teams:
            state.project_teams[project_id] = json_value(team_json)
        try:
            with self.engine.begin() as connection:
                configs = connection.execute(text(
                    "SELECT id, company_id, name, provider, base_url, model, encrypted_api_key, "
                    "api_key_masked, is_local, allow_sensitive, stream_enabled, json_mode_enabled, "
                    "revision, timeout_seconds, max_tokens, fallback_config_id FROM demo_model_config"
                )).all()
                bindings = connection.execute(text(
                    "SELECT project_id, model_config_id FROM demo_project_model_config"
                )).all()
            from icg.infra.model_config_storage import ModelConfig
            for (cid, company_id, name, provider, base_url, model, encrypted_api_key,
                 api_key_masked, is_local, allow_sensitive, stream_enabled, json_mode_enabled,
                 revision, timeout_seconds, max_tokens, fallback_config_id) in configs:
                state.model_configs[cid] = ModelConfig(
                    id=cid, company_id=company_id, name=name, provider=provider,
                    base_url=base_url, model=model, encrypted_api_key=encrypted_api_key,
                    api_key_masked=api_key_masked, is_local=bool(is_local),
                    allow_sensitive=bool(allow_sensitive), stream_enabled=bool(stream_enabled),
                    json_mode_enabled=bool(json_mode_enabled), revision=int(revision),
                    timeout_seconds=float(timeout_seconds), max_tokens=int(max_tokens),
                    fallback_config_id=fallback_config_id,
                )
            for pid, mid in bindings:
                state.project_model_configs[pid] = mid
        except Exception:
            pass
        try:
            with self.engine.begin() as connection:
                chapters_rows = connection.execute(text(
                    "SELECT id, project_id, volume, title, content, revision, assignee_id, updated_at "
                    "FROM demo_chapter"
                )).all()
                versions_rows = connection.execute(text(
                    "SELECT id, chapter_id, version_number, content, created_by, created_at, meta "
                    "FROM demo_chapter_version ORDER BY version_number ASC"
                )).all()
            versions_by_cid: dict[str, list[dict]] = {}
            for vid, cid, v_num, v_content, v_actor, v_created, v_meta in versions_rows:
                versions_by_cid.setdefault(cid, []).append(merge_meta({
                    "id": vid,
                    "chapter_id": cid,
                    "revision": int(v_num),
                    "version_number": int(v_num),
                    "content": v_content,
                    "actor_id": v_actor,
                    "created_by": v_actor,
                    "created_at": iso_time(as_timestamp(v_created)) if isinstance(v_created, datetime) else str(v_created),
                }, v_meta))
            if loaded_chapter_ids is not None:
                loaded_chapter_ids.clear()
                loaded_chapter_ids.update(r[0] for r in chapters_rows)
            for cid, pid, volume, title, content, rev, assignee_id, updated_at in chapters_rows:
                if cid in state.chapters:
                    ch = state.chapters[cid]
                    ch.project_id = pid
                    ch.volume = volume
                    ch.title = title
                    ch.content = content
                    ch.revision = int(rev)
                    ch.assignee_id = assignee_id
                    if cid in versions_by_cid:
                        ch.versions = versions_by_cid[cid]
                else:
                    state.chapters[cid] = Chapter(
                        id=cid,
                        project_id=pid,
                        title=title,
                        volume=volume,
                        content=content,
                        revision=int(rev),
                        assignee_id=assignee_id,
                        versions=versions_by_cid.get(cid, []),
                    )
            # 加载历史 checks 记录
            try:
                with self.engine.begin() as connection:
                    check_rows = connection.execute(text(
                        "SELECT id, project_id, volume_id, status, blocking_count, warning_count, issues_json FROM demo_check"
                    )).all()
                if loaded_check_ids is not None:
                    loaded_check_ids.clear()
                    loaded_check_ids.update(r[0] for r in check_rows)
                from icg.domain.domain import Check
                for chk_id, p_id, v_id, status_val, blk_cnt, wrn_cnt, issues_raw in check_rows:
                    if chk_id not in state.checks:
                        issues_list = json_value(issues_raw) if issues_raw else []
                        state.checks[chk_id] = Check(
                            id=chk_id,
                            chapter_id=p_id or "",
                            passed=(status_val == "passed"),
                            revision=1,
                            content_hash="",
                            issues=issues_list if isinstance(issues_list, list) else [],
                        )
            except Exception:
                pass
        except Exception:
            pass
        self._load_entries(state, getattr(self._entry_context, "keys", None))

    def _load_entries(self, state: DemoState, entry_keys: list | None) -> None:
        """读取 demo_state_entry；entry_keys 为 None 表示只读快照，不更新缓存。"""
        with self.engine.begin() as connection:
            keys = self._entries.load(connection, state, remember=entry_keys is not None)
        if entry_keys is not None:
            entry_keys.extend(keys)

    def _save_shared(self, before_sessions: dict, after_sessions: dict,
                     before_receipts: dict, after_receipts: dict,
                     before_leases: dict, after_leases: dict,
                     before_projects: dict, after_projects: dict,
                     before_teams: dict, after_teams: dict,
                     loaded_project_ids: set[str],
                     before_configs: dict | None = None, after_configs: dict | None = None,
                     before_bindings: dict | None = None, after_bindings: dict | None = None,
                     before_chapters: dict | None = None, after_chapters: dict | None = None,
                     state_chapters: dict | None = None, loaded_chapter_ids: set[str] | None = None,
                     before_checks: dict | None = None, after_checks: dict | None = None,
                     state_checks: dict | None = None, loaded_check_ids: set[str] | None = None,
                     before_entries: dict | None = None,
                     after_entries: dict | None = None,
                     entry_updates: dict | None = None) -> None:
        with self.engine.begin() as connection:
            connection.execute(text("DELETE FROM idempotency_receipt WHERE expires_at <= NOW(6)"))
            for token in before_sessions:
                if token not in after_sessions:
                    connection.execute(text("DELETE FROM user_session WHERE token = :token"), {"token": token})
            for token, user_id in after_sessions.items():
                if before_sessions.get(token) == user_id:
                    continue
                if token in before_sessions:
                    connection.execute(
                        text("UPDATE user_session SET user_id = :user_id WHERE token = :token"),
                        {"token": token, "user_id": user_id},
                    )
                else:
                    connection.execute(
                        text(
                            "INSERT INTO user_session (token, user_id, created_at) "
                            "VALUES (:token, :user_id, UTC_TIMESTAMP(6))"
                        ),
                        {"token": token, "user_id": user_id},
                    )
            for key in before_receipts:
                if key not in after_receipts:
                    scope_id, user_id, idempotency_key = key
                    previous = before_receipts[key]
                    connection.execute(
                        text(
                            "DELETE FROM idempotency_receipt WHERE scope_id = :scope_id "
                            "AND user_id = :user_id AND idempotency_key = :idempotency_key"
                            " AND created_at = :created_at AND fingerprint = :fingerprint"
                        ),
                        {"scope_id": scope_id, "user_id": user_id, "idempotency_key": idempotency_key,
                         "created_at": utc_naive(previous["created_at"]), "fingerprint": previous["fingerprint"]},
                    )
            for key, receipt in after_receipts.items():
                previous = before_receipts.get(key)
                if previous is not None and same_receipt(previous, receipt):
                    continue
                scope_id, user_id, idempotency_key = key
                created_at = utc_naive(receipt["created_at"])
                payload = {
                    "scope_id": scope_id,
                    "user_id": user_id,
                    "idempotency_key": idempotency_key,
                    "fingerprint": receipt["fingerprint"],
                    "result_json": json.dumps(receipt["result"], ensure_ascii=False, sort_keys=True),
                    "created_at": created_at,
                    "expires_at": created_at + RECEIPT_TTL,
                }
                if previous is None:
                    connection.execute(
                        text(
                            "INSERT INTO idempotency_receipt "
                            "(scope_id, user_id, idempotency_key, fingerprint, result_json, created_at, expires_at) "
                            "VALUES (:scope_id, :user_id, :idempotency_key, :fingerprint, "
                            "CAST(:result_json AS JSON), :created_at, :expires_at)"
                        ),
                        payload,
                    )
                else:
                    connection.execute(
                        text(
                            "UPDATE idempotency_receipt SET fingerprint = :fingerprint, "
                            "result_json = CAST(:result_json AS JSON), created_at = :created_at, "
                            "expires_at = :expires_at WHERE scope_id = :scope_id AND user_id = :user_id "
                            "AND idempotency_key = :idempotency_key"
                        ),
                        payload,
                    )
            for chapter_id in set(before_leases) | set(after_leases):
                previous = before_leases.get(chapter_id)
                current = after_leases.get(chapter_id)
                if previous == current:
                    continue
                condition = ("chapter_id = :chapter_id AND token = :previous_token "
                             "AND owner_id = :previous_owner_id AND session_token = :previous_session_token "
                             "AND expires_at = :previous_expires_at")
                comparison = {} if previous is None else {
                    "chapter_id": chapter_id,
                    "previous_token": previous[0],
                    "previous_owner_id": previous[1],
                    "previous_session_token": previous[2],
                    "previous_expires_at": utc_naive(previous[3]),
                }
                if current is None:
                    deleted = connection.execute(
                        text("DELETE FROM chapter_lease WHERE " + condition), comparison,
                    )
                    if deleted.rowcount != 1:
                        raise DomainError(423, "LOCK_LOST", "编辑权已失效，请重新取得编辑权后再操作。")
                    continue
                token, owner_id, session_token, expires_at = current[:4]
                payload = {
                    "chapter_id": chapter_id,
                    "token": token,
                    "owner_id": owner_id,
                    "session_token": session_token,
                    "expires_at": utc_naive(expires_at),
                    "acquired_at": utc_naive(current[4]) if len(current) > 4 and current[4] else None,
                    "heartbeat_at": utc_naive(current[5]) if len(current) > 5 and current[5] else None,
                    "lock_reason": current[6] if len(current) > 6 else None,
                    "taken_over_from_user_id": current[7] if len(current) > 7 else None,
                    "takeover_reason": current[8] if len(current) > 8 else None,
                    "released_at": utc_naive(current[9]) if len(current) > 9 and current[9] else None,
                    "release_reason": current[10] if len(current) > 10 else None,
                    "company_id": current[11] if len(current) > 11 else None,
                    "record_version": current[12] if len(current) > 12 and current[12] is not None else 1,
                }
                if previous is None:
                    try:
                        connection.execute(
                            text(
                                "INSERT INTO chapter_lease "
                                "(chapter_id, token, owner_id, session_token, expires_at, "
                                "acquired_at, heartbeat_at, lock_reason, taken_over_from_user_id, "
                                "takeover_reason, released_at, release_reason, company_id, record_version) "
                                "VALUES (:chapter_id, :token, :owner_id, :session_token, :expires_at, "
                                ":acquired_at, :heartbeat_at, :lock_reason, :taken_over_from_user_id, "
                                ":takeover_reason, :released_at, :release_reason, :company_id, :record_version)"
                            ),
                            payload,
                        )
                    except Exception:
                        try:
                            connection.execute(
                                text(
                                    "INSERT INTO chapter_lease "
                                    "(chapter_id, token, owner_id, session_token, expires_at) "
                                    "VALUES (:chapter_id, :token, :owner_id, :session_token, :expires_at)"
                                ),
                                payload,
                            )
                        except IntegrityError as error:
                            raise DomainError(423, "LOCK_HELD", "其他会话正在编辑，请重新核对编辑权。") from error
                else:
                    try:
                        updated = connection.execute(
                            text(
                                "UPDATE chapter_lease SET token = :token, owner_id = :owner_id, "
                                "session_token = :session_token, expires_at = :expires_at, "
                                "heartbeat_at = :heartbeat_at, lock_reason = :lock_reason, "
                                "record_version = :record_version "
                                "WHERE " + condition
                            ),
                            {**payload, **comparison},
                        )
                    except Exception:
                        updated = connection.execute(
                            text(
                                "UPDATE chapter_lease SET token = :token, owner_id = :owner_id, "
                                "session_token = :session_token, expires_at = :expires_at "
                                "WHERE " + condition
                            ),
                            {**payload, **comparison},
                        )
                    if updated.rowcount != 1:
                        raise DomainError(423, "LOCK_LOST", "编辑权已失效，请重新取得编辑权后再操作。")
            save_projects(
                connection, before_projects, after_projects, before_teams, after_teams, loaded_project_ids,
            )
            if before_configs is not None and after_configs is not None:
                save_model_configs(
                    connection, before_configs, after_configs,
                    before_bindings or {}, after_bindings or {},
                )
            if before_chapters is not None and after_chapters is not None and state_chapters is not None:
                save_chapters_diff(
                    connection, before_chapters, after_chapters,
                    state_chapters, loaded_chapter_ids or set(),
                )
            if before_checks is not None and after_checks is not None and state_checks is not None:
                save_checks_diff(
                    connection, before_checks, after_checks,
                    state_checks, loaded_check_ids or set(),
                )
            if before_entries is not None and after_entries is not None:
                updates = self._entries.save(connection, before_entries, after_entries)
                if entry_updates is not None:
                    entry_updates.update(updates)
