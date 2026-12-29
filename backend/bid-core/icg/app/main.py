# 为什么有这个文件：把可测试的业务服务接到真实 HTTP 接口和本地操作页面。
# 它解决什么问题：标准应用工厂、统一中间件、错误处理与领域路由挂载装配。

import logging
import os
import sys
from pathlib import Path
from typing import Annotated, Any, Callable
from datetime import datetime
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.utils import get_openapi
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.gzip import GZipMiddleware
from starlette.exceptions import HTTPException

from icg.infra.adapters import DemoModelProvider, build_docx
from icg.infra.database import repository_from_environment
from icg.domain.domain import DemoService, DomainError, Principal
from icg.domain.errors import RETRY_GUIDANCE, enrich_openapi
from icg.domain.idempotency import IDEMPOTENCY_HEADER_DESCRIPTION, bind_request, replayed_for, reset_request
from icg.infra.openai_model import openai_provider_from_environment
from icg.infra.safe_diagnostics import install_safe_server_logging, redact_error, safe_exception
from icg.domain.ports import ModelProvider, Repository, ParserProvider
from icg.domain.parsing import LocalTextParser
from icg.domain.workflow_schemas import V1Error, v1_error_responses
from icg.domain.schemas import HealthResponse

from icg.api import (
    include_session_routes,
    include_project_routes,
    include_chapter_routes,
    include_workflow_routes,
    include_volume_routes,
    include_compliance_routes,
    include_snippet_routes,
    include_model_config_routes,
    include_ragflow_routes,
    include_field_metadata_routes,
    include_company_routes,
    include_platform_routes,
    include_audit_routes,
    include_user_routes,
    include_chapter_loop_routes,
    include_evidence_candidate_routes,
    include_knowledge_base_routes,
    include_kb_admin_routes,
    include_selection_rewrite_routes,
    include_notification_routes,
    include_export_asset_routes,
    include_task_model_route_routes,
    include_paragraph_lock_routes,
    include_chapter_version_routes,
)


DOCX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def error_responses(*statuses: int) -> dict:
    descriptions = {
        401: "未登录或登录已失效",
        403: "当前账号无操作权限",
        404: "资源不存在或当前公司无权访问",
        409: "版本、草稿或检查结果冲突",
        422: "请求字段验证失败",
        423: "编辑权被占用或已失效",
        428: "缺少重复请求标记或标记无效",
        500: "后端演示服务异常",
        502: "建议服务调用失败",
    }
    return {status: {"model": V1Error, "description": descriptions[status]} for status in statuses}


def create_app(repository: Repository | None = None, model_provider: ModelProvider | None = None,
               clock: Callable[[], float | datetime] | None = None,
               parser_provider: ParserProvider | None = None, *,
               use_configured_model: bool = False,
               model_transport: Any | None = None,
               evidence_service: Any | None = None) -> FastAPI:
    install_safe_server_logging()
    if model_provider is None and use_configured_model:
        model_provider = openai_provider_from_environment()
    # evidence_service 未注入时，DemoService 自带公司知识库检索（icg.domain.knowledge_base）：
    # 按公司 RAGFlow 配置（或 ICG_RAGFLOW_BASE_URL + ICG_RAGFLOW_API_KEY）检索已同步资料，未配置时安全跳过。
    service = DemoService(repository if repository is not None else repository_from_environment(),
                          model_provider if model_provider is not None else DemoModelProvider(),
                          clock, model_transport=model_transport,
                          evidence_service=evidence_service)
    application = FastAPI(title="ICG 投标产品本地实现", version="reference-1",
                          description="本地演示接口。使用统一错误体；" + RETRY_GUIDANCE,
                          docs_url=None, redoc_url=None,
                          responses=error_responses(422, 500))
    application.state.service = service
    application.add_middleware(GZipMiddleware, minimum_size=4096)


    product_directory = Path(__file__).resolve().parents[4] / "frontend" / "web" / "dist"
    application.mount("/assets", StaticFiles(directory=product_directory / "assets", check_dir=False), name="product-assets")

    @application.middleware("http")
    async def request_identity(request: Request, call_next):
        request.state.request_id = uuid4().hex
        token = bind_request(request)
        try:
            response = await call_next(request)
        finally:
            reset_request(token)
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["Cache-Control"] = "no-store"
        if replayed_for(request):
            response.headers["Idempotent-Replayed"] = "true"
        # The ASGI access record cannot identify the resolved route without
        # exposing its raw query/path. Correlate by trace and the trusted
        # route template here instead, never by client-supplied URL.
        route = request.scope.get("route")
        logging.getLogger("uvicorn.error").info(
            "request %s: %s %s -> %s", request.state.request_id, request.method,
            getattr(route, "path", "<unmatched-route>"), response.status_code,
        )
        return response

    def error_response(request: Request, status: int, code: str, message: str,
                       headers: dict | None = None, details: dict | None = None):
        request_id = getattr(request.state, "request_id", uuid4().hex)
        # Echo only application errors, never the login secret if an upstream
        # client reflected its Authorization header in the failure detail.
        scheme, _, bearer = request.headers.get("Authorization", "").partition(" ")
        secrets = (bearer.strip(),) if scheme.lower() == "bearer" else ()
        content = redact_error({"code": code, "message": message, "details": details or {}, "traceId": request_id}, secrets)
        if request.url.path.startswith("/api/chapters/") and "/suggestions" in request.url.path:
            content["error"] = {"code": content["code"], "message": content["message"]}
            content["request_id"] = request_id
        resp_headers = {"X-Request-ID": request_id, "Cache-Control": "no-store", **(headers or {})}
        return JSONResponse(status_code=status,
                            content=content,
                            headers=resp_headers)

    @application.exception_handler(DomainError)
    async def business_error(request: Request, error: DomainError):
        return error_response(request, error.status, error.code, error.message,
                              {"WWW-Authenticate": "Bearer"} if error.status == 401 else None,
                              error.details)

    @application.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, error: RequestValidationError):
        fields = sorted({".".join(str(part) for part in item["loc"]) for item in error.errors()})
        message = "请求字段不符合接口要求：" + "、".join(fields)
        return error_response(request, 422, "VALIDATION_ERROR", message, details={"fields": fields})

    @application.exception_handler(HTTPException)
    async def http_error(request: Request, error: HTTPException):
        return error_response(request, error.status_code, "NOT_FOUND" if error.status_code == 404 else "HTTP_ERROR",
                              "未找到此页面或接口。" if error.status_code == 404 else "请求不能执行。", error.headers)

    @application.exception_handler(Exception)
    async def unexpected_error(request: Request, error: Exception):
        # Starlette's outer server middleware may re-raise a handled
        # exception. Uvicorn's filter covers that second logging boundary.
        route = request.scope.get("route")
        logging.getLogger("icg").error(
            "request %s failed: %s %s: %s",
            getattr(request.state, "request_id", ""),
            request.method,
            getattr(route, "path", "<unmatched-route>"),
            safe_exception(error),
        )
        return error_response(request, 500, "INTERNAL_ERROR", "服务暂时失败，请凭请求编号核对日志。")

    def current_user(request: Request, authorization: Annotated[str | None, Header()] = None) -> Principal:
        scheme, _, token = (authorization or "").partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            raise DomainError(401, "UNAUTHENTICATED", "请先登录。")
        # 无人值守保活防护（CWE-613）：通知铃铛每分钟轮询的被动读取绝不续期会话；
        # 只按通知轮询路由跳过，不误伤 SSE 生成流、编辑保存与其他真实操作的续期。
        touch = not (request.method == "GET" and request.url.path.startswith("/api/v1/notifications"))
        principal = service.authenticate(token.strip(), touch=touch)
        # 须改密的会话只能改密、读密码规则和注销（APP-M2-T260），所有使用登录身份的接口都经过这里。
        from icg.domain.password_login import require_password_changed
        require_password_changed(principal, request.method, request.url.path)
        return principal

    def _probe_mysql(repository: Any) -> bool:
        """对 MySQL 执行 SELECT 1 轻量探活。引擎创建时 connect_timeout=3s，探活走现有连接池，
        不可达/认证失败/实例宕机都归一为 False，绝不让健康端点把异常抛成 500 冒充进程故障。"""
        try:
            engine = getattr(repository, "engine", None)
        except Exception:
            return False
        if engine is None:
            return False
        try:
            with engine.connect() as connection:
                connection.exec_driver_sql("SELECT 1")
            return True
        except Exception:
            return False

    @application.get("/health", response_model=HealthResponse, operation_id="getHealth",
                     responses={503: {"model": HealthResponse, "description": "持久化模式但 MySQL 当下不可达（healthy=false）"}})
    def health(response: Response):
        from icg.domain.domain import _production_mode
        repository_mode = getattr(service.repository, "mode", "injected")
        process_model = "real" if getattr(service.model_provider, "is_real_model", False) else "mock"
        # model=进程内置提供方；effective_model=含公司/项目已保存的真实模型配置，避免运维误判。
        effective_model = process_model
        if effective_model == "mock":
            try:
                configs = getattr(service.repository.read(), "model_configs", {}) or {}
                if any(getattr(cfg, "provider", "demo") != "demo" for cfg in configs.values()):
                    effective_model = "company_real"
            except Exception:
                pass
        persistent = repository_mode == "mysql"
        # persistent 只代表配置目标，不代表数据库当下可达：持久化模式必须真探活，
        # 编排/compose 健康检查依赖本字段与非 200 状态码剔除故障实例。
        healthy = _probe_mysql(service.repository) if persistent else True
        if not healthy:
            response.status_code = 503
        return {"status": "ok", "mode": "production" if _production_mode() else "development",
                "repository": repository_mode,
                "model": process_model,
                "effective_model": effective_model,
                "persistent": persistent,
                # 后台作业执行与知识库同步锁仍在进程内，部署时只能起一个应用进程。
                "single_process": True,
                "healthy": healthy}

    @application.get("/", response_class=FileResponse, operation_id="getIndex",
                     responses={**error_responses(404), 200: {"description": "本地操作页面",
                                "content": {"text/html": {"schema": {"type": "string"}}}}})
    def index():
        path = product_directory / "index.html"
        if not path.is_file():
            raise DomainError(503, "UI_NOT_READY", "产品页面尚未构建，请按前端运行说明先构建页面。")
        return FileResponse(path)

    # 按域收口注册 API 端点
    include_session_routes(application, service, current_user)
    include_project_routes(application, service, current_user)
    include_chapter_routes(application, service, current_user)
    include_workflow_routes(application, service, current_user,
                            parser_provider if parser_provider is not None else LocalTextParser())
    include_volume_routes(application, service, current_user)
    include_compliance_routes(application, service, current_user)
    include_snippet_routes(application, service, current_user)
    include_model_config_routes(application, service, current_user)
    include_ragflow_routes(application, service, current_user)
    include_field_metadata_routes(application, service, current_user)
    include_company_routes(application, service, current_user)
    include_platform_routes(application, service, current_user)
    include_audit_routes(application, service, current_user)
    include_user_routes(application, service, current_user)
    include_chapter_loop_routes(application, service, current_user)
    include_evidence_candidate_routes(application, service, current_user)
    include_knowledge_base_routes(application, service, current_user)
    include_kb_admin_routes(application, service, current_user)
    include_selection_rewrite_routes(application, service, current_user)
    include_notification_routes(application, service, current_user)
    include_export_asset_routes(application, service, current_user)
    include_task_model_route_routes(application, service, current_user)
    include_paragraph_lock_routes(application, service, current_user)
    include_chapter_version_routes(application, service, current_user)

    @application.get("/{full_path:path}", include_in_schema=False)
    def product_page(full_path: str):
        normalized = full_path.lower()
        if (".." in full_path.split("/")
                or normalized == "api"
                or normalized.startswith("api/")
                or full_path.startswith(("static/", "assets/"))):
            raise HTTPException(status_code=404)
        index = (product_directory / "index.html").resolve()
        if index.parent != product_directory.resolve():
            raise HTTPException(status_code=404)
        if not index.is_file():
            raise DomainError(503, "UI_NOT_READY", "产品页面尚未构建，请按前端运行说明先构建页面。")
        return FileResponse(index)

    def custom_openapi():
        if application.openapi_schema:
            return application.openapi_schema
        schema = get_openapi(title=application.title, version=application.version,
                             description=application.description, routes=application.routes)
        application.openapi_schema = enrich_openapi(schema)
        return application.openapi_schema

    application.openapi = custom_openapi
    return application


app = create_app(use_configured_model=True) if "pytest" not in sys.modules else None
