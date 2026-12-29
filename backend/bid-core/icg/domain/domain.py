# 为什么有这个文件：把公司权限、编辑锁、草稿、版本和导出条件放在同一业务边界内。
# 它解决什么问题：确保每次写入都重新核对权限与版本，失败时不留下部分正文或审计。

from __future__ import annotations

import re

import hashlib
import os
import json
import secrets
import time
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
from typing import Callable
from uuid import uuid4

from .ports import ModelProvider, Repository
from .input_snapshot import project_input_fingerprint


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid4().hex}"


def content_hash(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def iso_time(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat()


class DomainError(Exception):
    def __init__(self, status: int, code: str, message: str, details: dict | None = None):
        from .errors import status_for
        try:
            expected = status_for(code)
        except KeyError as error:
            raise ValueError(str(error)) from error
        if status != expected:
            raise ValueError(f"{code} 已冻结为 HTTP {expected}，不能返回 {status}")
        self.status = status
        self.code = code
        self.message = message
        self.details = details or {}
        super().__init__(message)


def _production_mode() -> bool:
    # 只认显式的 ICG_ENV=production。ICG_REQUIRE_MYSQL 只表示“必须连 MySQL”，CI 的 MySQL 用例仍用合成种子数据。
    return os.environ.get("ICG_ENV") == "production"


@dataclass(frozen=True)
class Account:
    id: str
    name: str
    company_id: str
    role: str
    _DEMO_ONLY: bool = False
    password_hash: str = ""
    salt: str = ""
    display_name: str = ""
    status: str = "active"
    is_locked: bool = False
    failed_login_attempts: int = 0
    created_at: float | None = None
    updated_at: float | None = None
    # 首次登录或被管理员重置后须先改密（APP-M2-T260；字典 v1.9 sys_user.must_change_password）
    must_change_password: bool = False
    password_changed_at: float | None = None
    # 连续失败锁定的时间，满 login_lock_minutes 自动解锁（PRD v1.8 §5.12.1 验收①）
    locked_at: float | None = None


@dataclass(frozen=True)
class Principal:
    user: Account
    session_token: str
    # 后台任务执行身份：HTTP 入口已完成完整鉴权后，解析/目录/正文生成等长任务的
    # 后台写回使用 task_execution=True 的身份，不再要求登录会话仍在 state.sessions 存活
    # （会话按 session_timeout_minutes 过期清理后，长任务写回不得因此丢产出）。
    # 项目归属/成员关系/账号停用锁定等校验一律保留，见 DemoService._project。
    task_execution: bool = False


def task_principal(principal: Principal) -> Principal:
    """把已鉴权的用户身份转换为后台任务执行身份；保留 operator/company 审计归属。"""
    if principal.task_execution:
        return principal
    return replace(principal, task_execution=True)


@dataclass
class Project:
    id: str
    name: str
    company_id: str
    revision: int = 1
    tender_number: str = ""
    deadline: str = ""
    sensitive: bool = False
    tender_type: str = "comprehensive"
    budget_amount_cents: int | None = None
    deadline_at: float | None = None
    security_level: str = "internal"
    industry: str = "it"
    is_archived: bool = False
    created_by: str | None = None
    created_at: float | None = None
    updated_by: str | None = None
    updated_at: float | None = None
    record_version: int = 1
    is_deleted: bool = False
    last_accessed_at: float | None = None
    status: str = "preparing"

    @property
    def is_sensitive(self) -> bool:
        return self.sensitive

    @is_sensitive.setter
    def is_sensitive(self, val: bool) -> None:
        self.sensitive = val


@dataclass
class Lease:
    token: str
    owner_id: str = ""
    session_token: str = ""
    expires_at: float = 0.0
    acquired_at: float | None = None
    heartbeat_at: float | None = None
    lock_reason: str | None = None
    taken_over_from_user_id: str | None = None
    takeover_reason: str | None = None
    released_at: float | None = None
    release_reason: str | None = None
    company_id: str | None = None
    record_version: int = 1
    user_id: str | None = None

    def __post_init__(self):
        if self.user_id is not None and not self.owner_id:
            self.owner_id = self.user_id
        elif self.owner_id and self.user_id is None:
            self.user_id = self.owner_id


@dataclass
class Draft:
    sequence: int
    content: str
    base_revision: int
    input_fingerprint: str | None = None


@dataclass
class Chapter:
    id: str
    project_id: str
    title: str
    volume: str
    content: str
    revision: int = 1
    lock: Lease | None = None
    drafts: dict[str, Draft] = field(default_factory=dict)
    versions: list[dict] = field(default_factory=list)
    # 旧章节提交的回执已并入 DemoState.workflow_receipts。字段保留，避免已有内存对象缺属性。
    committed_requests: dict[tuple[str, str], dict] = field(default_factory=dict)
    assignee_id: str | None = None


@dataclass
class Check:
    id: str
    chapter_id: str
    passed: bool
    revision: int
    content_hash: str
    issues: list[dict]
    input_fingerprint: str = ""


@dataclass
class Export:
    id: str
    chapter_id: str
    revision: int
    content_hash: str
    check_id: str
    filename: str
    title: str
    content: str
    input_fingerprint: str = ""


@dataclass
class DemoState:
    accounts: dict[str, Account] = field(default_factory=dict)
    sessions: dict[str, str] = field(default_factory=dict)
    projects: dict[str, Project] = field(default_factory=dict)
    chapters: dict[str, Chapter] = field(default_factory=dict)
    checks: dict[str, Check] = field(default_factory=dict)
    exports: dict[str, Export] = field(default_factory=dict)
    audit: list[dict] = field(default_factory=list)
    # 工作流数据与旧章节共用一个事务边界，不使用独立的全局字典。
    workflows: dict[str, dict] = field(default_factory=dict)
    library: dict[str, dict] = field(default_factory=dict)
    sla_templates: dict[str, dict] = field(default_factory=dict)
    library_revisions: dict[str, int] = field(default_factory=dict)
    jobs: dict[str, dict] = field(default_factory=dict)
    # 可恢复生成任务只在本进程内存。重启后消失。不写入同步任务列表。
    recoverable_jobs: dict[str, dict] = field(default_factory=dict)
    workflow_receipts: dict[tuple[str, str, str], dict] = field(default_factory=dict)
    project_teams: dict[str, dict] = field(default_factory=dict)
    # 合作方协议和资料授权先留在内存。正式表对齐不在本次挂接规则里做。
    project_partners: dict[str, list] = field(default_factory=dict)
    resource_acl: list[dict] = field(default_factory=list)
    model_configs: dict[str, Any] = field(default_factory=dict)
    project_model_configs: dict[str, str] = field(default_factory=dict)
    # RAGFlow 租户配置与各服务（公司设置、字典、方案片段）的存储；与其他状态同一事务、同一持久化。
    ragflow_configs: dict[str, Any] = field(default_factory=dict)
    service_stores: dict[str, dict] = field(default_factory=dict)
    # 账号与公司安全事件（登录、登录失败、锁定、解锁、改密、注销、公司停用启用，PRD v1.8 §5.12.1 规则 4、§7.3）。
    # 与章节审计分开：章节审计按 chapter_id 列出，并被原子性测试整体比较；安全事件按事件编号逐条持久化。
    security_audit: dict[str, dict] = field(default_factory=dict)
    # 内存仓库仍按 2048 条裁剪回执。MySQL 路径在事务里把它设为 False，避免未过期回执被提前删掉。
    cap_receipts: bool = True



def lock_view(state, lease) -> dict:
    """章节编辑锁的公开视图：其他成员看到持锁人姓名与到期时刻（APP-M2-T173）。"""
    owner = state.accounts.get(lease.owner_id)
    return {"owner_id": lease.owner_id, "owner_name": owner.name if owner else None,
            "expires_at": iso_time(lease.expires_at)}

class DemoService:
    LEASE_SECONDS = 30 * 60  # 无操作 30 分钟释放（PRD §5.11.9，公司设置 edit_lock_timeout_minutes 可调）

    def __init__(self, repository: Repository, model_provider: ModelProvider,
                 clock: Callable[[], float | datetime] | None = None,
                 model_transport: Any | None = None,
                 evidence_service: Any | None = None):
        self.repository = repository
        self.model_provider = model_provider
        self.clock = clock or time.time
        self.model_transport = model_transport
        from .knowledge_base import KnowledgeBaseService, KnowledgeEvidenceService
        self.knowledge_base = KnowledgeBaseService(self)
        # 未显式注入时，证据候选走公司知识库（未配置 RAGFlow 时只有路径 A，B/C 记为跳过）。
        self.evidence_service = evidence_service if evidence_service is not None else KnowledgeEvidenceService(self.knowledge_base)
        from .chapter_generation import ChapterGenerationService
        self.chapter_generation = ChapterGenerationService(self)
        from .editor_ai_context import EditorAIContextService
        self.editor_context = EditorAIContextService(self)
        from icg.infra.tender_retrieval import TenderRetrievalService
        self.tender_retrieval = TenderRetrievalService(self)
        from .compliance_cross_check import ComplianceCrossCheckService
        self.compliance_cross_check_service = ComplianceCrossCheckService(self)
        from .snippet_retrieval import SnippetRetrievalService
        self.snippet_retrieval_service = SnippetRetrievalService(self)

    def start_chapter_generation(
        self,
        project_id: str,
        chapter_id: str,
        principal: Principal,
        sync_execute: bool = False,
        max_context_tokens: int | None = None,
        snippet_matches: list[dict] | None = None,
        auto_remediate: bool = False,
    ) -> dict:
        return self.chapter_generation.start_chapter_generation(
            project_id,
            chapter_id,
            principal,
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
        return self.chapter_generation.batch_generate_chapters(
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
        return self.chapter_generation.schedule_batch_pipeline(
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
        return self.chapter_generation.validate_chapter_content(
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
        return self.chapter_generation.remediate_chapter_candidate(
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
    ) -> dict:
        return self.chapter_generation.assemble_writing_prompt_plan(
            project_id,
            chapter_id,
            principal=principal,
            max_context_tokens=max_context_tokens,
            snippet_matches=snippet_matches,
        )

    def chat_editor_context(self, principal: Principal, project_id: str, query: str,
                            chapter_id: str, chapter_title: str | None = None,
                            selected_text: str | None = None, scene: str | None = None,
                            lease_token: str | None = None, knowledge_base_enabled: bool = True,
                            history: list[dict[str, str]] | None = None,
                            injected_tender_clauses: list[dict[str, Any]] | None = None) -> dict:
        return self.editor_context.chat_editor_context(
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
        return self.editor_context.accept_ai_suggestion(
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
        return self.compliance_cross_check_service.cross_check_chapter(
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
        return self.snippet_retrieval_service.match_snippets(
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

    @staticmethod
    def _effective_model_config(state: DemoState, project: Project | None, project_id: str,
                                task: str | None) -> tuple[Any, Any]:
        """选出实际生效的模型配置（不做合规校验）：（首选配置，任务表备用或 None）。

        统一 3 层继承链（ISSUE-063 终审热修）：项目显式单独覆盖恒优先 → 该任务路由单独覆盖
        → 公司默认项目模型 → 平台兜底（公司已存/系统池）。都没有时由调用方回落进程级提供方。"""
        bound_id = state.project_model_configs.get(project_id)
        binding = state.model_configs.get(bound_id) if bound_id else None
        # 项目显式绑定仅在满足当前任务硬约束时生效（终审复核）：
        # 目录/条款抽取/偏离等「只能本地」任务，非涉密项目若绑定了非本地写作模型，
        # 该绑定对本任务不生效，继续向下解析任务路由/公司默认等合规本地配置；
        # 涉密项目绑定保持生效并由 sensitive fail-closed 门禁拒绝，公网端点门禁不受影响。
        if binding is not None and task and not getattr(binding, "is_local", False):
            from .task_model_routes import TASKS
            local_only = bool(TASKS.get(task, ("", False))[1])
            if local_only and not (project and project.sensitive):
                binding = None
        routed = None
        if project is not None and task:
            from .task_model_routes import resolve as resolve_route
            routed = resolve_route(state, project.company_id, task)
        cfg, route_backup = None, None
        if binding is not None:
            cfg = binding
        elif routed is not None:
            cfg, route_backup = routed
        if cfg is None and project is not None:
            # 公司默认项目模型（ISSUE-061）：未显式绑定的项目统一继承，展示与运行同一链路。
            from .task_model_routes import company_default_model_id
            default_id = company_default_model_id(state, project.company_id)
            default_cfg = state.model_configs.get(default_id) if default_id else None
            if default_cfg is not None and default_cfg.company_id in (project.company_id, "system"):
                cfg = default_cfg
        if cfg is None and project is not None:
            from icg.infra.model_config_storage import saved_company_model
            cfg = saved_company_model(state, project.company_id)
        return cfg, route_backup

    def resolve_model_provider(self, state: DemoState, project_id: str, task: str | None = None) -> ModelProvider:
        """章节长文：项目绑定优先，再看任务表。目录抽取与偏离：任务表 technical_structure 优先于项目绑定。

        涉密项目红线（ISSUE-059）：无论配置从哪个分支生效（绑定/任务表/公司兜底/进程兜底），
        命中非本地、未允许敏感或端点指向公网的配置一律拒绝；不能只在任务表分支校验。"""
        project = state.projects.get(project_id)
        sensitive = bool(project and project.sensitive)
        cfg, route_backup = self._effective_model_config(state, project, project_id, task)
        if cfg is not None:
            from icg.infra.model_config_storage import (
                config_compliant_for_sensitive, provider_from_model_config, usable_fallback,
            )
            if sensitive and not config_compliant_for_sensitive(cfg):
                raise DomainError(403, "SENSITIVE_PROJECT_REQUIRES_LOCAL_MODEL",
                                  "敏感项目只能使用本地模型：实际生效的模型配置不是允许处理敏感数据的本地内网模型，或端点指向公网。")
            # CWE-200：与平台默认兜底同一套过滤——无论项目是否涉密，公网端点一律不得用于生成
            from icg.infra.model_config_storage import is_public_endpoint_config
            if is_public_endpoint_config(cfg):
                raise DomainError(403, "PUBLIC_MODEL_ENDPOINT_FORBIDDEN",
                                  "实际生效的模型端点位于公网：标书正文严禁发往公网，请联系平台管理员改用内网模型。")
            provider = provider_from_model_config(cfg, transport=self.model_transport, default_provider=self.model_provider)
            backup = usable_fallback(state, cfg, sensitive)
            if route_backup is not None and (not sensitive or config_compliant_for_sensitive(route_backup)):
                backup = route_backup  # 任务表里填的备用优先于模型配置自带的
            if backup is not None and is_public_endpoint_config(backup):
                backup = None
            if backup is not None and getattr(provider, "is_real_model", False) and provider is not self.model_provider:
                # 备用模型（PRD §6.5 规则 2、3）：所有任务的 suggest() 在主模型健康类失败时改用备用（APP-M2-T040）
                from icg.infra.model_fallback import WithFallback
                return WithFallback(provider, provider_from_model_config(backup, transport=self.model_transport))
            return provider
        # 进程兜底也是生效路径之一：涉密项目进程兜底是非本地真实模型时绝不能把正文发出去。
        if (sensitive and getattr(self.model_provider, "is_real_model", None) is not False
                and not getattr(self.model_provider, "is_local", False)):
            raise DomainError(409, "LOCAL_MODEL_REQUIRED", "敏感项目只能使用本地模型适配器。")
        return self.model_provider

    def resolve_provider_from_snapshot(self, snapshot: dict) -> ModelProvider:
        from icg.infra.model_config_storage import provider_from_model_snapshot
        return provider_from_model_snapshot(snapshot, transport=self.model_transport, default_provider=self.model_provider)

    def _now(self) -> float:
        value = self.clock()
        if isinstance(value, datetime):
            if value.tzinfo is None:
                raise ValueError("测试时钟的 datetime 必须包含时区")
            return value.timestamp()
        return float(value)

    def auth_login(self, username: str, password: str) -> dict:
        if not username or not password:
            raise DomainError(401, "INVALID_CREDENTIALS", "账号或密码错误，请核实后重试。")

        state = self.repository.read()
        user = state.accounts.get(username)
        production = _production_mode()
        if production and user is not None and getattr(user, "_DEMO_ONLY", False) and username == "admin":
            user = None  # 生产环境忽略种子管理员，按部署设定的初始密码重新初始化
        if user is None and username == "admin":
            # 超级管理员首次登录时初始化。生产环境必须由部署方经 ICG_ADMIN_INITIAL_PASSWORD 设定初始密码，
            # 不存在内置默认口令；开发与自动化测试环境才回落到固定初始密码。
            initial = os.environ.get("ICG_ADMIN_INITIAL_PASSWORD", "")
            if not initial and production:
                raise DomainError(401, "INVALID_CREDENTIALS", "账号或密码错误，请核实后重试。")
            initial = initial or "X_2026"
            if password != initial:
                raise DomainError(401, "INVALID_CREDENTIALS", "账号或密码错误，请核实后重试。")
            from icg.domain.auth_service import hash_password
            def init_admin(s: DemoState):
                existing = s.accounts.get("admin")
                if existing is None or getattr(existing, "_DEMO_ONLY", False):
                    p_hash, p_salt = hash_password(initial)
                    s.accounts["admin"] = Account(
                        id="admin",
                        name="系统超级管理员",
                        company_id="system",
                        role="platform_admin",
                        _DEMO_ONLY=False,
                        password_hash=p_hash,
                        salt=p_salt,
                        display_name="系统超级管理员",
                        # 生产环境的初始密码由部署方设定，首次登录必须先改密（PRD §5.12.1 验收④）。
                        must_change_password=production,
                    )
            self.repository.transaction(init_admin)
            state = self.repository.read()
            user = state.accounts.get(username)

        from icg.domain import password_login as rules
        from icg.domain import security_audit
        from icg.domain.auth_service import verify_password

        def refuse(reason: str) -> DomainError:
            # 账号不存在、密码错误、账号停用对外提示相同（PRD §5.12.1 规则 2；APP-M2-T260），原因只记审计。
            self.repository.transaction(lambda s: security_audit.record(
                s, "user.login_failed", operator=username, user_id=username, reason=reason))
            return DomainError(401, "INVALID_CREDENTIALS", rules.LOGIN_FAILED_MESSAGE)

        if user is None:
            raise refuse("unknown_account")
        if production and getattr(user, "_DEMO_ONLY", False):
            # 内存仓储预置的合成账号只用于开发与自动化测试，生产环境一律拒绝。
            raise refuse("synthetic_account")
        if getattr(user, "status", "active") == "disabled":
            raise refuse("account_disabled")

        now = time.time()
        if getattr(user, "is_locked", False) or getattr(user, "status", "active") == "locked":
            if not rules.lock_expired(user, now):
                raise DomainError(423, "ACCOUNT_LOCKED", rules.locked_message(user, now))

            def auto_unlock(s: DemoState):
                u = s.accounts.get(username)
                if u is not None and rules.lock_expired(u, now):
                    s.accounts[username] = replace(u, is_locked=False, status="active", failed_login_attempts=0,
                                                   locked_at=None, updated_at=now)
                    security_audit.record(s, "user.unlock", operator="system", user_id=username, reason="lock_expired")

            self.repository.transaction(auto_unlock)
            user = self.repository.read().accounts.get(username) or user

        # 没有密码摘要的账号不能登录（不再接受固定明文口令）。
        valid = bool(user.password_hash) and verify_password(password, user.password_hash, user.salt)

        if not valid:
            attempts = getattr(user, "failed_login_attempts", 0) + 1
            max_attempts = rules.max_login_failures(self.repository.read(), user)
            is_now_locked = (attempts >= max_attempts)

            def record_failure(s: DemoState):
                u = s.accounts.get(username)
                if u:
                    if is_now_locked:
                        s.accounts[username] = replace(u, failed_login_attempts=attempts, is_locked=True, status="locked",
                                                       locked_at=now, updated_at=now)
                        security_audit.record(s, "user.locked", operator="system", user_id=username, attempts=attempts)
                    else:
                        s.accounts[username] = replace(u, failed_login_attempts=attempts, updated_at=now)
                    security_audit.record(s, "user.login_failed", operator=username, user_id=username,
                                          reason="wrong_password")

            self.repository.transaction(record_failure)

            if is_now_locked:
                locked = self.repository.read().accounts.get(username) or user
                raise DomainError(423, "ACCOUNT_LOCKED", rules.locked_message(locked, now))
            raise DomainError(401, "INVALID_CREDENTIALS", rules.LOGIN_FAILED_MESSAGE)

        # 凭据正确后才说明公司已停用，避免借此探测账号是否存在（PRD §5.12.1 异常与边界）。
        if rules.company_disabled(self.repository.read(), user.company_id):
            self.repository.transaction(lambda s: security_audit.record(
                s, "user.login_failed", operator=username, user_id=username, reason="company_disabled"))
            raise DomainError(403, "COMPANY_DISABLED", rules.COMPANY_DISABLED_MESSAGE)

        def record_success(s: DemoState):
            u = s.accounts.get(username)
            if u and getattr(u, "failed_login_attempts", 0) > 0:
                s.accounts[username] = replace(u, failed_login_attempts=0, updated_at=now)
                u = s.accounts[username]
            token = secrets.token_urlsafe(32)
            s.sessions[token] = u.id
            from icg.domain.platform_security import remember_session
            remember_session(s, token, now)
            security_audit.record(s, "user.login", operator=u.id, user_id=u.id)
            user_data = asdict(u)
            for secret in ("password_hash", "salt", "_DEMO_ONLY"):
                user_data.pop(secret, None)
            user_data["username"] = u.id
            user_data["display_name"] = u.display_name or u.name
            return {"access_token": token, "token_type": "bearer", "user": user_data,
                    "must_change_password": bool(u.must_change_password),
                    "password_policy": rules.policy_for(s, u)}

        return self.repository.transaction(record_success)

    def authenticate(self, token: str, *, touch: bool = True) -> Principal:
        """touch=False 用于后台被动轮询（通知铃铛定时拉取）：鉴权照常、绝不续期，
        无人值守终端到达空闲超时后会话必然过期（CWE-613）；真实操作与 SSE 生成流走默认 True 续期。"""
        if hasattr(self.repository, "read_auth_state"):
            state = self.repository.read_auth_state(token)
        else:
            state = self.repository.read()
        user = state.accounts.get(state.sessions.get(token, ""))
        if user is None:
            raise DomainError(401, "UNAUTHENTICATED", "登录已失效，请重新登录。")
        if getattr(user, "status", "active") == "disabled":
            raise DomainError(401, "UNAUTHENTICATED", "当前账号已被停用。")
        if getattr(user, "is_locked", False):
            raise DomainError(401, "UNAUTHENTICATED", "当前账号已被锁定。")
        from icg.domain.platform_security import session_expired
        if session_expired(state, token):
            def expire_session(s: DemoState):
                s.sessions.pop(token, None)
                from icg.domain.platform_security import forget_session
                forget_session(s, token)
            self.repository.transaction(expire_session)
            raise DomainError(401, "UNAUTHENTICATED", "登录已过期，请重新登录。")
        # PRD v1.8 §5.12.1：超时按「无操作」计。认证通过即一次操作，滑动续期（按最小间隔节流写库），
        # 长时间生成正文、编辑 autosave 与正常点击都会续期，活跃使用不再被硬墙踢下线。
        from icg.domain.platform_security import session_touch_due, touch_session
        if touch and session_touch_due(state, token):
            if hasattr(self.repository, "touch_session"):
                # 定向单行更新（MySQL）或内存单点修改：绝不触发全库加载与全量 diff 事务。
                import time as _time
                self.repository.touch_session(token, _time.time())
            else:
                def slide_session(s: DemoState):
                    touch_session(s, token)
                self.repository.transaction(slide_session)
        from icg.domain.password_login import company_disabled
        if company_disabled(state, user.company_id):
            raise DomainError(401, "UNAUTHENTICATED", "所属公司已停用。")
        return Principal(user, token)

    @staticmethod
    def _writer(principal: Principal) -> None:
        from .project_access import is_platform_super, normalize_role, READONLY_SYSTEM_ROLES
        if is_platform_super(principal):
            return
        role = normalize_role(principal.user.role)
        if role in READONLY_SYSTEM_ROLES or role not in ("member", "company_admin", "platform_admin"):
            raise DomainError(403, "FORBIDDEN", "当前账号只能查看，不能执行此操作。")


    @staticmethod
    def _project(state: DemoState, principal: Principal, project_id: str) -> Project:
        from .project_access import is_platform_super, member
        project = state.projects.get(project_id)
        account = state.accounts.get(principal.user.id)
        if project is None or project.is_deleted or account is None:
            raise DomainError(404, "NOT_FOUND", "未找到有权访问的项目。")
        if principal.task_execution:
            # 后台任务执行身份：登录会话可能已按超时策略过期清理，不再复查会话存活性；
            # 但项目被删/跨公司/被移出成员/账号停用锁定等归属与权限事实仍逐次实时校验，
            # 账号一旦不可用，进行中的写回立即失败，不借任务身份越权。
            if getattr(account, "status", "active") in ("disabled", "locked") or getattr(account, "is_locked", False):
                raise DomainError(404, "NOT_FOUND", "任务发起人账号已停用或锁定，写回被拒绝。")
            # 公司停用与账号停用同一安全口径（CWE-863）：会话路径在 authenticate 时逐请求核对，
            # 任务身份跳过会话检查，必须在这里显式补齐；公司一停用，解析、目录写回、
            # 逐节保存与整卷提交等已启动的后台任务一律拒绝写回。
            from icg.domain.password_login import company_disabled
            if company_disabled(state, account.company_id):
                raise DomainError(404, "NOT_FOUND", "任务发起人所属公司已停用，写回被拒绝。")
        session_alive = principal.task_execution or state.sessions.get(principal.session_token) == account.id
        from icg.domain.project_access import normalize_role
        if is_platform_super(account):
            if not session_alive:
                raise DomainError(404, "NOT_FOUND", "未找到有权访问的项目。")
            return project
        same_company = project.company_id == account.company_id
        company_admin = same_company and normalize_role(account.role) == "company_admin"
        if (not same_company
                or not session_alive
                or (member(state, project_id, account.id) is None and not company_admin)):
            raise DomainError(404, "NOT_FOUND", "未找到有权访问的项目。")
        return project

    @staticmethod
    def _legacy_flow_guard(state: DemoState, chapter: Chapter) -> None:
        workflow = state.workflows.get(chapter.project_id, {})
        # 接入原文/矩阵的项目一律走主流程；没有选模板也不能绕过尚未绑定的承诺。
        if (workflow.get("requirements") or workflow.get("sla")
                or any(re.search(r"\{\{\s*(?:sla|fact)\s*:", c.content)
                       for c in state.chapters.values() if c.project_id == chapter.project_id)):
            raise DomainError(409, "SLA_PROJECT_EXPORT_REQUIRED", "本项目已有招标要求或服务变量，请从主流程检查并导出两册。旧单章入口仅验证独立演示。")

    def _chapter(self, state: DemoState, principal: Principal, chapter_id: str) -> Chapter:
        chapter = state.chapters.get(chapter_id)
        if chapter is None:
            raise DomainError(404, "NOT_FOUND", "未找到有权访问的章节。")
        self._project(state, principal, chapter.project_id)
        return chapter

    def require_allowed_model(self, project: Project, state: DemoState | None = None) -> None:
        """生成前门禁：校验「实际将生效的模型配置」，而不是进程级默认提供方（ISSUE-059）。

        与 resolve_model_provider 同一优先级：项目绑定在调用方任务（章节生成/对话助手）里总是先生效；
        无绑定时任务与模型对应表可能已提供合规本地模型，不得因进程兜底非本地而误挡；
        最终兜底仍由 resolve_model_provider 逐分支强制，门禁只提前暴露，不放松安全。"""
        if state is None:
            if (project.sensitive and getattr(self.model_provider, "is_real_model", None) is not False
                    and not getattr(self.model_provider, "is_local", False)):
                raise DomainError(409, "LOCAL_MODEL_REQUIRED", "敏感项目只能使用本地模型适配器。")
            return

        from icg.infra.model_config_storage import config_compliant_for_sensitive, saved_company_model, get_master_key

        def preflight_key(cfg) -> None:
            if cfg is not None and cfg.encrypted_api_key:
                try:
                    get_master_key()
                except DomainError:
                    raise DomainError(503, "SECRET_KEY_UNAVAILABLE", "主密钥不可用。")

        # 1. 项目绑定在本门禁的调用方任务里优先生效，严格镜像解析结果。
        bound_id = state.project_model_configs.get(project.id)
        bound = state.model_configs.get(bound_id) if bound_id else None
        if bound is not None:
            if project.sensitive and not config_compliant_for_sensitive(bound):
                raise DomainError(403, "SENSITIVE_PROJECT_REQUIRES_LOCAL_MODEL", "敏感项目只能使用本地模型配置。")
            preflight_key(bound)
            return

        # 2. 无绑定：任务与模型对应表可能给调用方任务提供合规本地模型；有一条合规即不误挡。
        if project.sensitive:
            from .task_model_routes import TASKS, resolve as resolve_route
            for route_task in TASKS:
                routed = resolve_route(state, project.company_id, route_task)
                if routed is not None and config_compliant_for_sensitive(routed[0]):
                    preflight_key(routed[0])
                    return

        # 3. 公司默认（含平台 system 兜底，兜底已排除公网端点）。
        cfg = saved_company_model(state, project.company_id)
        if cfg is not None:
            if project.sensitive and not config_compliant_for_sensitive(cfg):
                raise DomainError(403, "SENSITIVE_PROJECT_REQUIRES_LOCAL_MODEL", "敏感项目只能使用本地模型配置。")
            preflight_key(cfg)
            return

        # 4. 没有任何配置：进程兜底。涉密项目进程兜底是非本地真实模型时拒绝。
        if (project.sensitive and getattr(self.model_provider, "is_real_model", None) is not False
                and not getattr(self.model_provider, "is_local", False)):
            raise DomainError(409, "LOCAL_MODEL_REQUIRED", "敏感项目只能使用本地模型适配器。")

    def _audit(self, state: DemoState, principal: Principal, chapter: Chapter,
               action: str, details: dict | None = None) -> None:
        state.audit.append({"id": new_id("event"), "action": action,
                            "actor_id": principal.user.id, "chapter_id": chapter.id,
                            "revision": chapter.revision, "at": iso_time(self._now()),
                            "details": details or {}})

    @staticmethod
    def _summary(chapter: Chapter) -> dict:
        return {"id": chapter.id, "title": chapter.title,
                "volume": chapter.volume, "revision": chapter.revision}

    @staticmethod
    def _project_response(project: Project) -> dict:
        data = asdict(project)
        if isinstance(data.get("deadline_at"), (int, float)):
            data["deadline_at"] = iso_time(data["deadline_at"])
        if isinstance(data.get("created_at"), (int, float)):
            data["created_at"] = iso_time(data["created_at"])
        if isinstance(data.get("updated_at"), (int, float)):
            data["updated_at"] = iso_time(data["updated_at"])
        if isinstance(data.get("last_accessed_at"), (int, float)):
            data["last_accessed_at"] = iso_time(data["last_accessed_at"])
        return data

    def projects(self, principal: Principal, *, page: int | None = None, page_size: int = 20,
                 sort: str = "last_accessed_at", keyword: str = "", status: str = "", sensitive: str = "") -> dict:
        from .project_access import is_platform_super, member
        if hasattr(self.repository, "list_project_summaries"):
            return self.repository.list_project_summaries(
                principal.user, page=page, page_size=page_size, sort=sort,
                keyword=keyword, status=status, sensitive=sensitive, response=self._project_response,
            )
        state = self.repository.read()
        superuser = is_platform_super(principal.user)
        rows = [project for project in state.projects.values()
                if not project.is_deleted and (
                    superuser
                    or (project.company_id == principal.user.company_id
                        and member(state, project.id, principal.user.id)))]
        needle = (keyword or "").strip().lower()
        if needle:
            rows = [project for project in rows if needle in (project.name or "").lower()
                    or needle in (project.tender_number or "").lower()]
        if status:
            rows = [project for project in rows if getattr(project, "status", "preparing") == status]
        if sensitive == "sensitive":
            rows = [project for project in rows if bool(getattr(project, "sensitive", False))]
        elif sensitive == "normal":
            rows = [project for project in rows if not bool(getattr(project, "sensitive", False))]
        key = sort if sort in ("last_accessed_at", "updated_at", "created_at") else "last_accessed_at"
        rows.sort(key=lambda project: getattr(project, key, None) or 0, reverse=True)
        total = len(rows)
        if page is not None:
            size = max(1, min(int(page_size or 20), 100))
            start = (max(1, int(page)) - 1) * size
            rows = rows[start:start + size]
        else:
            size = page_size
        return {"projects": [self._project_response(project) for project in rows],
                "total": total, "page": page, "page_size": size, "sort": key,
                "keyword": keyword or "", "status": status or "", "sensitive": sensitive or ""}

    def touch_project_access(self, project: Project, status: str | None = None) -> None:
        now = self._now()
        project.last_accessed_at = now
        if status:
            project.status = status
        if hasattr(self.repository, "touch_project_access"):
            self.repository.touch_project_access(project.id, now, status=status)

    def project(self, principal: Principal, project_id: str) -> dict:
        if hasattr(self.repository, "read_project_brief_state"):
            state = self.repository.read_project_brief_state(project_id, principal)
        else:
            state = self.repository.read()
        project = self._project(state, principal, project_id)
        self.touch_project_access(project)
        return self._project_response(project)

    def create_project(self, principal: Principal, name: str, *,
                       idempotency_key: str | None = None, volume_mode: str = "both") -> dict:
        from .idempotency import fingerprint, lookup, remember, validate_key
        from .project_access import volumes_for_mode
        key = validate_key(idempotency_key) if idempotency_key is not None else None
        scope_id = f"company:{principal.user.company_id}"
        # 原有两册项目的指纹保持不变（只有技术标模式才把模式写进指纹）
        req_fp = fingerprint("project.create", {"name": name} if volume_mode == "both" else {"name": name, "volume_mode": volume_mode}, None) if key else ""

        def operation(state: DemoState):
            if key:
                cached = lookup(state, scope_id, principal.user.id, key, req_fp, self._now())
                if cached is not None:
                    return cached
            from .project_access import initial_team, normalize_role, LEAD_COMPANY_ROLES
            actual = state.accounts.get(principal.user.id)
            if (actual is None
                    or normalize_role(actual.role) not in LEAD_COMPANY_ROLES
                    or state.sessions.get(principal.session_token) != actual.id):
                raise DomainError(403, "PROJECT_CREATE_FORBIDDEN", "当前账号不能新建投标项目。")
            now_ts = self._now()
            project = Project(
                id=new_id("project"),
                name=name,
                company_id=actual.company_id,
                created_by=principal.user.id,
                created_at=now_ts,
                updated_by=principal.user.id,
                updated_at=now_ts,
                record_version=1,
            )
            state.projects[project.id] = project
            state.project_teams[project.id] = initial_team(principal.user.id, volume_mode)
            active = volumes_for_mode(volume_mode)
            for volume, title in (("technical", "技术方案"), ("business", "商务响应")):
                if volume not in active:
                    continue
                chapter = Chapter(new_id("chapter"), project.id, title, volume, "")
                chapter.versions.append({"revision": 1, "content": "",
                                         "actor_id": principal.user.id,
                                         "created_at": iso_time(now_ts)})
                state.chapters[chapter.id] = chapter
                self._audit(state, principal, chapter, "project.create")
            res = {**self._project_response(project), "volume_mode": volume_mode}
            if key:
                remember(state, scope_id, principal.user.id, key, req_fp, res, self._now())
            return res
        return self.repository.transaction(operation)

    def delete_project(self, principal: Principal, project_id: str) -> dict:
        from .project_access import lead, project_volume_mode

        def operation(state: DemoState):
            project = self._project(state, principal, project_id)
            if not lead(state, project_id, principal.user.id):
                raise DomainError(403, "FORBIDDEN", "只有项目负责人可以删除项目。")
            project.is_deleted = True
            project.revision += 1
            project.updated_by = principal.user.id
            project.updated_at = self._now()
            return {**self._project_response(project), "volume_mode": project_volume_mode(state, project_id)}

        return self.repository.transaction(operation)

    def chapters(self, principal: Principal, project_id: str) -> dict:
        state = self.repository.read()
        self._project(state, principal, project_id)
        return {"chapters": [self._summary(chapter) for chapter in state.chapters.values()
                             if chapter.project_id == project_id]}

    def chapter(self, principal: Principal, chapter_id: str) -> dict:
        state = self.repository.read()
        chapter = self._chapter(state, principal, chapter_id)
        active_lock = chapter.lock and chapter.lock.expires_at > self._now()
        lock = lock_view(state, chapter.lock) if active_lock else None
        draft = chapter.drafts.get(principal.user.id)
        from .project_access import chapter_permissions
        from .paragraph_keys import current as current_paragraphs, public as public_paragraphs
        from .paragraph_locks import mark_locked
        from .input_snapshot import project_input_fingerprint
        return {**self._summary(chapter), "project_id": chapter.project_id,
                "input_fingerprint": project_input_fingerprint(state, chapter.project_id),
                "content": chapter.content, "lock": lock,
                "paragraphs": mark_locked(public_paragraphs(current_paragraphs(chapter)),
                                          state.workflows.get(chapter.project_id) or {}, chapter.id),
                "draft": asdict(draft) if draft else None, "assignee_id": chapter.assignee_id,
                "permissions": chapter_permissions(state, chapter, principal.user.id)}

    @staticmethod
    def _chapter_writer(state, principal, chapter):
        from .project_access import require_chapter
        require_chapter(state, principal, chapter)
        # 已定稿分册的正文只读（PRD v1.8 §5.7.5 规则 5）；不能只靠页面禁用按钮。
        volumes = state.workflows.get(chapter.project_id, {}).get("volumes", {})
        if volumes.get(chapter.volume, {}).get("is_finalized"):
            raise DomainError(409, "VOLUME_FINALIZED", "所在分册已定稿，须先解锁分册再修改。")

    def _lease(self, chapter: Chapter, principal: Principal, token: str) -> Lease:
        lease = chapter.lock
        if (lease is None or lease.expires_at <= self._now()
                or lease.token != token or lease.owner_id != principal.user.id
                or lease.session_token != principal.session_token):
            raise DomainError(423, "LOCK_LOST", "编辑权已失效，请重新取得编辑权后再操作。")
        return lease

    @staticmethod
    def _revision(chapter: Chapter, base_revision: int) -> None:
        if chapter.revision != base_revision:
            raise DomainError(409, "REVISION_CONFLICT", "章节已更新，请刷新并核对最新版本。")

    @staticmethod
    def _lease_response(lease: Lease) -> dict:
        data = {"lease_token": lease.token, "expires_at": iso_time(lease.expires_at),
                "owner_id": lease.owner_id}
        if lease.acquired_at is not None:
            data["acquired_at"] = iso_time(lease.acquired_at)
        if lease.heartbeat_at is not None:
            data["heartbeat_at"] = iso_time(lease.heartbeat_at)
        return data

    def _lease_seconds(self, state: DemoState, company_id: str) -> float:
        stored = (state.service_stores.get("company_settings") or {}).get(company_id) or {}
        minutes = stored.get("edit_lock_timeout_minutes")
        try:
            return max(60.0, float(minutes) * 60) if minutes else float(self.LEASE_SECONDS)
        except (TypeError, ValueError):
            return float(self.LEASE_SECONDS)

    def _auto_commit_draft(self, state: DemoState, chapter: Chapter, user_id: str, why: str) -> int | None:
        """锁释放（主动离开、超时、被接管）时，把持锁人未提交的草稿自动提交为“手改”版本（PRD §5.11.9 第 1 点）。

        草稿基于旧版本、来源已变化或含对话残留时不提交，草稿原样保留（之后标“已过期”，由本人对比合并）。返回新版本号。"""
        draft = chapter.drafts.get(user_id)
        if draft is None or draft.content == chapter.content or draft.base_revision != chapter.revision:
            return None
        from .system_chapters import is_system_chapter
        workflow = state.workflows.get(chapter.project_id, {})
        if is_system_chapter(workflow, chapter):
            return None
        has_sources = bool(workflow.get("requirements") or workflow.get("facts") or workflow.get("sla"))
        if has_sources and draft.input_fingerprint != project_input_fingerprint(state, chapter.project_id):
            return None
        from .chapter_generation import AI_CONVERSATION_RESIDUALS
        if any(residual in draft.content for residual in AI_CONVERSATION_RESIDUALS):
            return None
        from .paragraph_locks import violations
        if violations(workflow, chapter.id, draft.content):
            return None  # 草稿改动了锁定段落：不自动提交，草稿保留由本人处理
        chapter.content = draft.content
        chapter.revision += 1
        state.projects[chapter.project_id].revision += 1
        chapter.versions.append({"revision": chapter.revision, "content": chapter.content, "actor_id": user_id,
                                 "created_at": iso_time(self._now()), "version_origin": "manual", "edit_mode": "manual",
                                 "note": f"自动提交（{why}）"})
        chapter.drafts.pop(user_id, None)
        state.audit.append({"id": new_id("event"), "action": "version.autocommit", "actor_id": user_id,
                            "chapter_id": chapter.id, "created_at": iso_time(self._now()),
                            "details": {"revision": chapter.revision, "reason": why}})
        return chapter.revision

    def acquire_lock(self, principal: Principal, chapter_id: str,
                     takeover_reason: str | None, *,
                     same_account_only: bool = False,
                     idempotency_key: str | None = None) -> dict:
        from .idempotency import fingerprint, lookup, remember, validate_key
        key = validate_key(idempotency_key) if idempotency_key is not None else None
        req_fp = fingerprint("chapter.lock.acquire:" + chapter_id,
                             {"takeover_reason": takeover_reason, "same_account_only": same_account_only}, None) if key else ""

        def operation(state: DemoState):
            chapter = self._chapter(state, principal, chapter_id)
            if key:
                cached = lookup(state, chapter.project_id, principal.user.id, key, req_fp, self._now())
                if cached is not None:
                    return cached
            self._chapter_writer(state, principal, chapter)
            old_lease = chapter.lock
            active = old_lease is not None and old_lease.expires_at > self._now()
            if active and old_lease.owner_id == principal.user.id \
                    and old_lease.session_token == principal.session_token:
                res = self._lease_response(old_lease)
                if key:
                    remember(state, chapter.project_id, principal.user.id, key, req_fp, res, self._now())
                return res
            if active:
                from .project_access import chapter_structure
                same_account = old_lease.owner_id == principal.user.id
                if same_account_only:
                    # 自动重取只能在服务端事务内核验“当前实际持锁人仍是本人”。
                    # 前端快照可能过期：若锁刚被他人接管，必须在这里拒绝，绝不能借
                    # 跨账号接管通道提交他人草稿或抢占他人编辑权。
                    if not same_account:
                        raise DomainError(409, "TAKEOVER_REASON_REQUIRED", "编辑权已由其他账号持有；如需接管，请显式确认并填写理由。")
                else:
                    # 同一用户账号的另一登录会话（换了浏览器/重新登录）持锁：携带接管理由时，
                    # 任何有本章写权限的角色都可接管自己的旧会话锁——锁的归属本来就是这个人，不存在越权。
                    # 无理由时维持原有契约（普通编写人 423、负责人 409）；跨账号接管的角色限制严格不变。
                    same_account_allowed = same_account and bool(takeover_reason and takeover_reason.strip())
                    if not same_account_allowed and not chapter_structure(state, chapter, principal.user.id):
                        if takeover_reason is not None:
                            raise DomainError(403, "FORBIDDEN", "普通编写人没有接管其他会话的权限。")
                        raise DomainError(423, "LOCK_HELD", "其他会话正在编辑；项目负责人或本册负责人可以填写理由接管。")
                    if not takeover_reason or not takeover_reason.strip():
                        raise DomainError(409, "TAKEOVER_REASON_REQUIRED", "接管前必须填写理由。")
            committed = None
            if old_lease is not None and old_lease.owner_id != principal.user.id and not same_account_only:
                committed = self._auto_commit_draft(state, chapter, old_lease.owner_id,
                                                    "编辑权被接管" if active else "编辑锁超时释放")
            now = self._now()
            lease = Lease(token=secrets.token_urlsafe(32),
                          owner_id=principal.user.id,
                          session_token=principal.session_token,
                          expires_at=now + self._lease_seconds(state, principal.user.company_id),
                          acquired_at=now,
                          heartbeat_at=now,
                          lock_reason=None,
                          taken_over_from_user_id=old_lease.owner_id if active and old_lease else None,
                          takeover_reason=takeover_reason.strip() if active and takeover_reason else None,
                          company_id=principal.user.company_id,
                          record_version=1)
            chapter.lock = lease
            details = ({"reason": takeover_reason.strip(), "previous_owner_id": old_lease.owner_id}
                       if active and old_lease and takeover_reason else {})
            self._audit(state, principal, chapter, "lock.takeover" if active else "lock.acquire", details)
            if active and old_lease and old_lease.owner_id != principal.user.id:
                from .notifications import notify
                notify(state, [old_lease.owner_id], "lock_taken_over", f"「{chapter.title}」的编辑权已被接管",
                       f"{principal.user.name} 接管了编辑权，理由：{takeover_reason.strip()}。"
                       + (f"你的草稿已自动提交为 v{committed}。" if committed else "你已保存的草稿仍保留，未提交的修改不会覆盖新版本。"),
                       now=iso_time(now), project_id=chapter.project_id, target_id=chapter.id)
            # 接管或超时：旧持锁人已保存的草稿先自动提交；断网设备尚未上传的文字无法替其保存。
            res = self._lease_response(lease)
            if key:
                remember(state, chapter.project_id, principal.user.id, key, req_fp, res, self._now())
            return res
        return self.repository.transaction(operation)

    def renew_lock(self, principal: Principal, chapter_id: str, lease_token: str, *,
                   idempotency_key: str | None = None) -> dict:
        from .idempotency import fingerprint, lookup, remember, validate_key
        key = validate_key(idempotency_key) if idempotency_key is not None else None
        req_fp = fingerprint("chapter.lock.renew:" + chapter_id, {"lease_token": lease_token}, None) if key else ""

        def operation(state: DemoState):
            chapter = self._chapter(state, principal, chapter_id)
            if key:
                cached = lookup(state, chapter.project_id, principal.user.id, key, req_fp, self._now())
                if cached is not None:
                    return cached
            self._chapter_writer(state, principal, chapter)
            lease = self._lease(chapter, principal, lease_token)
            now = self._now()
            lease.expires_at = now + self._lease_seconds(state, chapter.lock.company_id or principal.user.company_id)
            lease.heartbeat_at = now
            lease.record_version += 1
            self._audit(state, principal, chapter, "lock.renew")
            res = self._lease_response(lease)
            if key:
                remember(state, chapter.project_id, principal.user.id, key, req_fp, res, self._now())
            return res
        return self.repository.transaction(operation)

    def release_lock(self, principal: Principal, chapter_id: str, lease_token: str, *,
                     idempotency_key: str | None = None) -> dict:
        from .idempotency import fingerprint, lookup, remember, validate_key
        key = validate_key(idempotency_key) if idempotency_key is not None else None
        req_fp = fingerprint("chapter.lock.release:" + chapter_id, {"lease_token": lease_token}, None) if key else ""

        def operation(state: DemoState):
            chapter = self._chapter(state, principal, chapter_id)
            if key:
                cached = lookup(state, chapter.project_id, principal.user.id, key, req_fp, self._now())
                if cached is not None:
                    return cached
            self._chapter_writer(state, principal, chapter)
            lease = self._lease(chapter, principal, lease_token)
            self._auto_commit_draft(state, chapter, principal.user.id, "主动释放编辑权")
            now = self._now()
            lease.released_at = now
            lease.release_reason = "manual"
            chapter.lock = None
            self._audit(state, principal, chapter, "lock.release")
            res = {"released": True}
            if key:
                remember(state, chapter.project_id, principal.user.id, key, req_fp, res, self._now())
            return res
        return self.repository.transaction(operation)

    def save_draft(self, principal: Principal, chapter_id: str, lease_token: str,
                   base_revision: int, sequence: int, content: str,
                   input_fingerprint: str | None = None, *,
                   idempotency_key: str | None = None) -> dict:
        from .idempotency import fingerprint, lookup, remember, validate_key
        key = validate_key(idempotency_key) if idempotency_key is not None else None
        req_fp = fingerprint(
            "chapter.draft.save:" + chapter_id,
            {"lease_token": lease_token, "base_revision": base_revision, "sequence": sequence,
             "content": content, "input_fingerprint": input_fingerprint},
            None,
        ) if key else ""

        def operation(state: DemoState):
            chapter = self._chapter(state, principal, chapter_id)
            if key:
                cached = lookup(state, chapter.project_id, principal.user.id, key, req_fp, self._now())
                if cached is not None:
                    return cached
            self._chapter_writer(state, principal, chapter)
            self._lease(chapter, principal, lease_token)
            self._revision(chapter, base_revision)
            self._writing_input(state, chapter, input_fingerprint)
            old = chapter.drafts.get(principal.user.id)
            if old and old.base_revision == base_revision and sequence <= old.sequence:
                raise DomainError(409, "DRAFT_SEQUENCE_CONFLICT", "较旧的草稿请求不能覆盖较新的草稿。")
            draft = Draft(sequence, content, base_revision, input_fingerprint)
            chapter.drafts[principal.user.id] = draft
            self._audit(state, principal, chapter, "draft.save", {"sequence": sequence})
            res = asdict(draft)
            if key:
                remember(state, chapter.project_id, principal.user.id, key, req_fp, res, self._now())
            return res
        return self.repository.transaction(operation)

    def commit_version(self, principal: Principal, chapter_id: str, lease_token: str,
                       base_revision: int, content: str, idempotency_key: str,
                       input_fingerprint: str | None = None, *, header_key: str | None = None) -> dict:
        # 旧接口保留正文 idempotency_key。存储规则与 /api/v1 相同：项目+用户+标记、24 小时、失败不登记。
        from .idempotency import fingerprint, lookup, remember, resolve_legacy_key
        key = resolve_legacy_key(idempotency_key, header_key)
        payload = {"lease_token": lease_token, "base_revision": base_revision, "content": content,
                   "input_fingerprint": input_fingerprint}
        action = "chapter.version.commit:" + chapter_id
        request_fingerprint = fingerprint(action, payload, None)

        def operation(state: DemoState):
            chapter = self._chapter(state, principal, chapter_id)
            self._chapter_writer(state, principal, chapter)
            self._lease(chapter, principal, lease_token)
            previous = lookup(state, chapter.project_id, principal.user.id, key, request_fingerprint, self._now())
            if previous is not None:
                return previous
            self._revision(chapter, base_revision)
            from .system_chapters import refuse_manual_edit
            refuse_manual_edit(state, chapter)
            from .paragraph_locks import refuse_locked_change
            refuse_locked_change(state, chapter, content)
            from .variable_nodes import refuse_new_invalid
            refuse_new_invalid(state, chapter, content)
            self._writing_input(state, chapter, input_fingerprint)
            # 粘贴识别（APP-M2-T188）：与本章近期对话助手输出高度重合的新段落，来源记为“对话助手撰写（粘贴）”并复查
            from .paste_detection import review as paste_review
            pasted = paste_review(state, chapter, state.workflows.get(chapter.project_id) or {}, chapter.content, content, self._now())
            chapter.content = content
            chapter.revision += 1
            state.projects[chapter.project_id].revision += 1
            result = {"revision": chapter.revision, "content": chapter.content}
            if pasted:
                result["paste_detected"] = pasted
                # 粘贴识别的复查结果留存，编辑台“问题”页签标“编辑后复查”（APP-M2-T166 / PRD §5.11.6 第 5 项）
                flow = state.workflows.setdefault(chapter.project_id, {})
                for item in pasted:
                    if item.get("issues"):
                        flow.setdefault("edit_rechecks", []).append({
                            "id": new_id("recheck"), "chapter_id": chapter.id, "revision": chapter.revision,
                            "label": item.get("source_label") or "粘贴自对话助手", "paragraph_index": item.get("paragraph_index"),
                            "text": item.get("text") or "", "issues": item["issues"], "at": iso_time(self._now()),
                            "actor_id": principal.user.id})
            workflow = state.workflows.get(chapter.project_id) or {}
            if (workflow.get("technical_outline") or {}).get("chapter_id") == chapter.id:
                from .technical_response_distill import refresh_distilled_types
                refresh_distilled_types(workflow, chapter.content or "")
            chapter.versions.append({**{k: v for k, v in result.items() if k != "paste_detected"}, "actor_id": principal.user.id,
                                     "created_at": iso_time(self._now()),
                                     **({"paragraph_sources": [{k: v for k, v in p.items() if k != "issues"} for p in pasted]} if pasted else {})})
            chapter.drafts.pop(principal.user.id, None)
            stale = [uid for uid, draft in chapter.drafts.items() if draft.base_revision < chapter.revision]
            if stale:
                from .notifications import notify
                notify(state, stale, "draft_expired", f"「{chapter.title}」有新版本，你的草稿已过期",
                       f"{principal.user.name} 提交了 v{chapter.revision}；你的草稿基于旧版本，不会覆盖新正文，请核对后再改。",
                       now=iso_time(self._now()), project_id=chapter.project_id, target_id=chapter.id)
            self._audit(state, principal, chapter, "version.commit",
                        {"pasted_paragraphs": [p["paragraph_index"] for p in pasted]} if pasted else None)
            remember(state, chapter.project_id, principal.user.id, key, request_fingerprint, result, self._now())
            return result
        return self.repository.transaction(operation)

    @staticmethod
    def _writing_input(state: DemoState, chapter: Chapter, input_fingerprint: str | None):
        # 检查和正文写入共用事务快照，不能用浏览器先前的一次读取替代原子校验。
        workflow = state.workflows.get(chapter.project_id, {})
        has_sources = bool(workflow.get("requirements") or workflow.get("facts") or workflow.get("sla"))
        if has_sources and input_fingerprint is None:
            raise DomainError(409, "INPUT_FINGERPRINT_REQUIRED", "请先核对项目来源，再保存草稿或提交正文；本次内容缺少来源基准。")
        if input_fingerprint is not None and input_fingerprint != project_input_fingerprint(state, chapter.project_id):
            raise DomainError(409, "INPUT_FINGERPRINT_STALE", "项目条款、事实、证据或正文已变化，不能保存或提交旧来源内容；请重新核对来源。")

    def versions(self, principal: Principal, chapter_id: str) -> dict:
        state = self.repository.read()
        chapter = self._chapter(state, principal, chapter_id)
        from .paragraph_keys import ensure as ensure_paragraphs, public as public_paragraphs
        ensure_paragraphs(chapter)
        return {"versions": [{**{k: val for k, val in v.items() if k != "rollback_paragraphs"},
                              "paragraphs": public_paragraphs(v.get("paragraphs") or [])} for v in chapter.versions]}

    def discard_draft(self, principal, chapter_id, sequence, *,
                      idempotency_key: str | None = None):
        from .idempotency import fingerprint, lookup, remember, validate_key
        key = validate_key(idempotency_key) if idempotency_key is not None else None
        req_fp = fingerprint("chapter.draft.discard:" + chapter_id, {"sequence": sequence}, None) if key else ""

        def operation(state):
            chapter = self._chapter(state, principal, chapter_id)
            if key:
                cached = lookup(state, chapter.project_id, principal.user.id, key, req_fp, self._now())
                if cached is not None:
                    return cached
            draft = chapter.drafts.get(principal.user.id)
            if draft is None:
                res = {"discarded": False}
                if key:
                    remember(state, chapter.project_id, principal.user.id, key, req_fp, res, self._now())
                return res
            if draft.sequence != sequence:
                raise DomainError(409, "DRAFT_SEQUENCE_CONFLICT", "草稿已更新，请先查看最新草稿再明确丢弃。")
            del chapter.drafts[principal.user.id]
            self._audit(state, principal, chapter, "draft.discard", {"sequence": sequence})
            res = {"discarded": True}
            if key:
                remember(state, chapter.project_id, principal.user.id, key, req_fp, res, self._now())
            return res
        return self.repository.transaction(operation)

    def audit(self, principal: Principal, chapter_id: str) -> dict:
        state = self.repository.read()
        self._chapter(state, principal, chapter_id)
        return {"events": [event for event in state.audit if event.get("chapter_id") == chapter_id]}

    def suggest(self, principal: Principal, chapter_id: str, instruction: str) -> dict:
        state = self.repository.read()
        chapter = self._chapter(state, principal, chapter_id)
        self._chapter_writer(state, principal, chapter)
        self.require_allowed_model(self._project(state, principal, chapter.project_id), state=state)
        fingerprint = project_input_fingerprint(state, chapter.project_id)
        # 独立旧demo保持正文建议；接入项目资料后必须与主流程使用同一输入和门禁。
        workflow = state.workflows.get(chapter.project_id, {})
        input_snapshot = None
        model_input = chapter.content
        if workflow.get("requirements") or workflow.get("facts") or workflow.get("sla"):
            from .generation_context import (build_generation_context, refuse_source_change,
                                             render_model_input, require_ready)
            context = build_generation_context(state, chapter.project_id, chapter, self._now(),
                                                evidence_service=self.evidence_service)
            require_ready(context)
            input_snapshot = context["input_snapshot"]
            refuse_source_change(instruction, input_snapshot)
            refuse_source_change(input_snapshot["plan"]["writing_points"], input_snapshot)
            model_input = render_model_input(input_snapshot)
        # 模型调用在事务外执行，只取得当前有权章节的正文，不持有全局写锁。
        current = self.repository.read()
        actual = self._chapter(current, principal, chapter_id)
        self._chapter_writer(current, principal, actual)
        self.require_allowed_model(self._project(current, principal, actual.project_id), state=current)
        if project_input_fingerprint(current, chapter.project_id) != fingerprint:
            raise DomainError(409, "VERSION_CONFLICT", "项目资料在准备建议期间更新，请核对来源后重新请求。")
        provider = self.resolve_model_provider(current, actual.project_id, "chapter_generation")
        try:
            suggestion = provider.suggest(instruction, model_input)
            if not isinstance(suggestion, str):
                raise TypeError("模型接口必须返回字符串")
        except DomainError:
            raise
        except Exception as error:
            raise DomainError(502, "MODEL_UNAVAILABLE", "演示建议服务失败，正文没有修改。") from error
        if input_snapshot is not None:
            from .generation_context import validate_model_output
            validate_model_output(state, chapter.project_id, suggestion, input_snapshot)
            input_snapshot.update(model_input=model_input, model_instruction=instruction)

        def operation(current: DemoState):
            actual = self._chapter(current, principal, chapter_id)
            self._chapter_writer(current, principal, actual)
            self.require_allowed_model(self._project(current, principal, actual.project_id), state=current)
            if project_input_fingerprint(current, chapter.project_id) != fingerprint:
                raise DomainError(409, "VERSION_CONFLICT", "正文或项目资料在建议生成期间更新，请重新请求建议。")
            self._audit(current, principal, actual, "suggestion.generate",
                        {"base_revision": chapter.revision})
            return {"content": suggestion, "base_revision": chapter.revision,
                    "provider": getattr(provider, "name", "demo"),
                    "is_real_model": bool(getattr(provider, "is_real_model", False)),
                    "input_fingerprint": fingerprint, "source_scope": "whole_chapter" if input_snapshot else None,
                    "input_snapshot": input_snapshot}
        return self.repository.transaction(operation)

    def check(self, principal: Principal, chapter_id: str, *,
              idempotency_key: str | None = None) -> dict:
        from .idempotency import fingerprint, lookup, remember, validate_key
        key = validate_key(idempotency_key) if idempotency_key is not None else None
        req_fp = fingerprint("chapter.check:" + chapter_id, {}, None) if key else ""

        def operation(state: DemoState):
            chapter = self._chapter(state, principal, chapter_id)
            if key:
                cached = lookup(state, chapter.project_id, principal.user.id, key, req_fp, self._now())
                if cached is not None:
                    return cached
            self._legacy_flow_guard(state, chapter)
            from .project_access import chapter_structure
            if not chapter_structure(state, chapter, principal.user.id):
                raise DomainError(403, "VOLUME_OWNER_REQUIRED", "章节检查须由本项目负责人或本册负责人办理。")
            issues = []
            if not chapter.content.strip():
                issues.append({"code": "EMPTY_CONTENT", "message": "已提交正文为空。"})
            if "待补" in chapter.content:
                issues.append({"code": "PENDING_CONTENT", "message": "已提交正文仍含待补内容。"})
            check = Check(new_id("check"), chapter.id, not issues, chapter.revision,
                          content_hash(chapter.content), issues,
                          input_fingerprint=project_input_fingerprint(state, chapter.project_id))
            state.checks[check.id] = check
            self._audit(state, principal, chapter, "check.run", {"check_id": check.id, "passed": check.passed})
            res = {"id": check.id, "passed": check.passed, "revision": check.revision, "issues": check.issues}
            if key:
                remember(state, chapter.project_id, principal.user.id, key, req_fp, res, self._now())
            return res
        return self.repository.transaction(operation)

    def export(self, principal: Principal, chapter_id: str, check_id: str, *,
               idempotency_key: str | None = None) -> dict:
        from .idempotency import fingerprint, lookup, remember, validate_key
        key = validate_key(idempotency_key) if idempotency_key is not None else None
        req_fp = fingerprint("chapter.export:" + chapter_id, {"check_id": check_id}, None) if key else ""

        def operation(state: DemoState):
            chapter = self._chapter(state, principal, chapter_id)
            if key:
                cached = lookup(state, chapter.project_id, principal.user.id, key, req_fp, self._now())
                if cached is not None:
                    return cached
            from .project_access import chapter_structure
            if not chapter_structure(state, chapter, principal.user.id):
                raise DomainError(403, "VOLUME_OWNER_REQUIRED", "内部稿导出须由本项目负责人或本册负责人办理。")
            self._legacy_flow_guard(state, chapter)
            check = state.checks.get(check_id)
            if check is None or check.chapter_id != chapter.id:
                raise DomainError(404, "NOT_FOUND", "未找到本章节的检查记录。")
            if not check.passed:
                raise DomainError(409, "CHECK_FAILED", "基础检查未通过，不能生成演示 Word。")
            if check.revision != chapter.revision or check.content_hash != content_hash(chapter.content):
                raise DomainError(409, "CHECK_STALE", "正文已修改，请重新检查后再导出。")
            fingerprint = project_input_fingerprint(state, chapter.project_id)
            if check.input_fingerprint != fingerprint:
                raise DomainError(409, "CHECK_STALE", "项目输入已更新，请重新检查后再导出。")
            record = Export(new_id("export"), chapter.id, chapter.revision, check.content_hash,
                            check.id, f"icg-demo-{chapter.id}-r{chapter.revision}.docx",
                            chapter.title, chapter.content, input_fingerprint=fingerprint)
            state.exports[record.id] = record
            self._audit(state, principal, chapter, "export.create", {"export_id": record.id, "check_id": check.id})
            res = {"id": record.id, "filename": record.filename,
                   "download_url": f"/api/exports/{record.id}/file", "excludes_drafts": True,
                   "check_id": record.check_id, "revision": record.revision,
                   "content_hash": record.content_hash, "input_fingerprint": record.input_fingerprint}
            if key:
                remember(state, chapter.project_id, principal.user.id, key, req_fp, res, self._now())
            return res
        return self.repository.transaction(operation)

    def download(self, principal: Principal, export_id: str) -> Export:
        def operation(state: DemoState):
            record = state.exports.get(export_id)
            if record is None:
                raise DomainError(404, "NOT_FOUND", "未找到有权访问的导出文件。")
            chapter = self._chapter(state, principal, record.chapter_id)
            self._legacy_flow_guard(state, chapter)
            if record.revision != chapter.revision or record.content_hash != content_hash(chapter.content):
                raise DomainError(409, "EXPORT_STALE", "正文已修改，旧导出文件已过期。")
            if record.input_fingerprint != project_input_fingerprint(state, chapter.project_id):
                raise DomainError(409, "EXPORT_STALE", "项目输入已更新，旧导出文件已过期。")
            self._audit(state, principal, chapter, "export.download", {"export_id": record.id})
            return record
        return self.repository.transaction(operation)
