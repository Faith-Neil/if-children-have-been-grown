# 为什么有这个文件：平台与公司安全审计日志查询 API（ISSUE-056）。
# 它解决什么问题：后台审计页原先只能使用前端样例数据；现在从 security_audit 真事实源读取，
# 平台管理员可看全局，公司管理员只能看本公司，跨租户请求由后端强制拦截。

from __future__ import annotations

from datetime import date, datetime, time
from typing import Annotated, Any
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from icg.domain.domain import DemoService, DomainError, Principal
from icg.domain import security_audit
from icg.domain.company_settings import company_display_name
from icg.domain.platform_security import is_platform_admin
from icg.domain.workflow_schemas import v1_error_responses


class AuditLogItem(BaseModel):
    id: str
    action: str
    operator: str
    user_id: str | None = None
    target_user_id: str | None = None
    company_id: str | None = None
    timestamp: float
    at: str
    details: dict[str, Any] = Field(default_factory=dict)


class AuditFacetItem(BaseModel):
    id: str
    name: str


class AuditLogListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[AuditLogItem]
    operators: list[AuditFacetItem] = Field(default_factory=list)
    companies: list[AuditFacetItem] = Field(default_factory=list)


def _event_company(event: dict, accounts: dict[str, Any]) -> str | None:
    if event.get("company_id"):
        return event.get("company_id")
    for key in ("user_id", "target_user_id", "operator"):
        account = accounts.get(event.get(key) or "")
        if account is not None and getattr(account, "company_id", None) != "system":
            return getattr(account, "company_id", None)
    return None


def _account_name(account: Any, fallback: str) -> str:
    if account is None:
        return fallback
    return getattr(account, "display_name", "") or getattr(account, "name", "") or fallback


def _local_date_boundary(value: str, *, end: bool) -> float:
    """把 YYYY-MM-DD 查询条件转成服务器本地时区边界；结束日包含 23:59:59.999999。"""
    try:
        day = date.fromisoformat(value)
    except ValueError as exc:
        raise DomainError(422, "VALIDATION_ERROR", "审计日期必须使用 YYYY-MM-DD 格式。", {"value": value}) from exc
    tz = datetime.now().astimezone().tzinfo
    boundary = time.max if end else time.min
    return datetime.combine(day, boundary, tzinfo=tz).timestamp()


def include_audit_routes(application, service: DemoService, current_user) -> None:
    router = APIRouter(prefix="/api/v1", responses=v1_error_responses(401, 403, 422, 500))

    @router.get("/audit-logs", response_model=AuditLogListResponse, operation_id="listAuditLogs")
    def list_audit_logs(
        company_id: Annotated[str | None, Query(description="公司租户ID；平台管理员可指定，公司管理员只能为本公司")] = None,
        action: Annotated[str | None, Query(description="审计动作过滤")] = None,
        operator: Annotated[str | None, Query(description="操作人账号过滤")] = None,
        keyword: Annotated[str, Query(max_length=200, description="综合关键词检索")] = "",
        result: Annotated[str, Query(pattern="^(|success|failed)$", description="操作结果过滤")] = "",
        date_start: Annotated[str, Query(max_length=10, description="起始日期 YYYY-MM-DD，按服务器本地时区 00:00:00 起算")] = "",
        date_end: Annotated[str, Query(max_length=10, description="结束日期 YYYY-MM-DD，按服务器本地时区 23:59:59.999999 截止")] = "",
        page: Annotated[int, Query(ge=1)] = 1,
        page_size: Annotated[int, Query(ge=1, le=100)] = 20,
        limit: Annotated[int | None, Query(ge=1, le=200, description="兼容旧客户端的返回上限")] = None,
        user: Principal = Depends(current_user),
    ):
        from icg.domain.project_access import ROLE_COMPANY_ADMIN, normalize_role
        platform = is_platform_admin(user)
        if not platform:
            # CWE-862 越权修复（ISSUE-059）：审计日志含登录失败原因、锁定与敏感操作痕迹，
            # 普通成员一律无权调阅；公司管理员仅限本公司，跨公司查询参数拒绝。
            if normalize_role(user.user.role) != ROLE_COMPANY_ADMIN:
                raise DomainError(403, "FORBIDDEN", "只有平台管理员或公司管理员可以调阅审计日志。")
            if company_id and company_id != user.user.company_id:
                raise DomainError(403, "FORBIDDEN", "公司管理员只能查看本公司审计日志。")
            company_id = user.user.company_id

        start_ts = _local_date_boundary(date_start, end=False) if date_start else None
        end_ts = _local_date_boundary(date_end, end=True) if date_end else None
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise DomainError(422, "VALIDATION_ERROR", "审计起始日期不能晚于结束日期。")

        state = service.repository.read()
        accounts = state.accounts
        rows: list[AuditLogItem] = []
        needle = (keyword or "").strip().lower()
        for event in reversed(security_audit.events(state, action=action)):
            tenant = _event_company(event, accounts)
            if company_id and tenant != company_id:
                continue
            occurred = float(event.get("timestamp") or 0)
            if start_ts is not None and occurred < start_ts:
                continue
            if end_ts is not None and occurred > end_ts:
                continue
            operator_id = event.get("operator") or "system"
            if operator and operator not in {operator_id, event.get("user_id"), event.get("target_user_id")}:
                continue
            failed = "failed" in str(event.get("action") or "") or bool(event.get("error"))
            if result == "failed" and not failed:
                continue
            if result == "success" and failed:
                continue
            details = {k: v for k, v in event.items()
                       if k not in {"id", "action", "operator", "user_id", "target_user_id", "company_id", "timestamp", "at"}}
            if needle:
                haystack = " ".join(str(value or "") for value in (
                    event.get("id"), event.get("action"), operator_id, event.get("user_id"),
                    event.get("target_user_id"), tenant, details,
                )).lower()
                if needle not in haystack:
                    continue
            rows.append(AuditLogItem(id=event["id"], action=event["action"], operator=operator_id,
                                     user_id=event.get("user_id"), target_user_id=event.get("target_user_id"),
                                     company_id=tenant, timestamp=float(event.get("timestamp") or 0),
                                     at=event.get("at") or "", details=details))

        total = len(rows)
        size = limit or page_size
        start = (page - 1) * size
        page_rows = rows[start:start + size]

        visible_accounts = [account for account in accounts.values()
                            if platform or account.company_id == user.user.company_id]
        operator_ids = {account.id for account in visible_accounts}
        all_events = security_audit.events(state)
        tenant_scoped_events = []
        for event in all_events:
            tenant = _event_company(event, accounts)
            if platform or tenant == user.user.company_id:
                tenant_scoped_events.append(event)
        # CWE-203：company_admin 的 system 选项只能由本公司可见审计记录推出；
        # 其他租户的系统自动锁定/解锁事件不得把 system 选项泄露到本公司筛选器。
        if any((event.get("operator") or "system") == "system" for event in tenant_scoped_events):
            operator_ids.add("system")
        operators = [
            AuditFacetItem(id=oid, name=_account_name(accounts.get(oid), oid))
            for oid in sorted(operator_ids)
            if oid
        ]
        company_ids = {account.company_id for account in visible_accounts if account.company_id != "system"}
        for event in all_events:
            tenant = _event_company(event, accounts)
            if tenant and (platform or tenant == user.user.company_id):
                company_ids.add(tenant)
        companies = [
            AuditFacetItem(id=cid, name=company_display_name(state, cid))
            for cid in sorted(company_ids)
            if cid
        ]
        return {"total": total, "page": page, "page_size": size, "items": page_rows,
                "operators": operators, "companies": companies}

    application.include_router(router)
