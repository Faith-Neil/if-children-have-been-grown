# 为什么有这个文件：登记 ISSUE-059(b) 审计日志越权（CWE-862）修复的复现与回归。
# 它解决什么问题：审计日志含登录失败原因、锁定与敏感操作痕迹；
# 普通成员一律 403，公司管理员仅本公司且跨公司查询参数拒绝，平台管理员可全局/指定公司。

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from icg_demo.main import create_app
from test_demo import login


@pytest.fixture
def client():
    with TestClient(create_app()) as test_client:
        yield test_client


def test_member_forbidden_from_audit_logs(client):
    """普通成员（member）一律 403：修复前仅被强制限定本公司，仍能读本公司审计日志。"""
    for account in ("alpha-editor", "alpha-manager", "alpha-viewer", "beta-editor"):
        headers = login(client, account)
        res = client.get("/api/v1/audit-logs", headers=headers)
        assert res.status_code == 403, f"{account} 应被拒绝: {res.status_code}"
        assert res.json()["code"] == "FORBIDDEN"


def test_company_admin_reads_own_company_audit_logs(client):
    headers = login(client, "alpha-company-admin")
    res = client.get("/api/v1/audit-logs", headers=headers)
    assert res.status_code == 200, res.text
    assert all(row.get("company_id") in (None, "alpha") for row in res.json()["items"])

    # 显式指定本公司也允许
    own = client.get("/api/v1/audit-logs?company_id=alpha", headers=headers)
    assert own.status_code == 200, own.text


def test_company_admin_cross_company_param_rejected(client):
    headers = login(client, "alpha-company-admin")
    cross = client.get("/api/v1/audit-logs?company_id=beta", headers=headers)
    assert cross.status_code == 403
    assert cross.json()["code"] == "FORBIDDEN"


def test_platform_admin_reads_global_and_specific_company(client):
    platform = login(client, "admin")
    global_rows = client.get("/api/v1/audit-logs", headers=platform)
    assert global_rows.status_code == 200, global_rows.text
    assert global_rows.json()["total"] >= 1

    scoped = client.get("/api/v1/audit-logs?company_id=alpha", headers=platform)
    assert scoped.status_code == 200, scoped.text
    assert all(row.get("company_id") in (None, "alpha") for row in scoped.json()["items"])


def test_platform_admin_role_account_global_access(client):
    """platform_admin 角色账号（非 admin 超级账号）也可全局调阅。"""
    headers = login(client, "platform-admin")
    res = client.get("/api/v1/audit-logs", headers=headers)
    assert res.status_code == 200, res.text


def test_audit_logs_support_pagination_keyword_result_and_facets(client):
    """ISSUE-061：审计检索不再只截取最新 100 条，分页元数据与真实筛选项由服务端返回。"""
    headers = login(client, "admin")
    first = client.get("/api/v1/audit-logs?page=1&page_size=1", headers=headers)
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["total"] >= 1 and body["page"] == 1 and body["page_size"] == 1
    assert len(body["items"]) == 1
    assert isinstance(body["operators"], list) and isinstance(body["companies"], list)

    second = client.get("/api/v1/audit-logs?page=2&page_size=1", headers=headers)
    assert second.status_code == 200, second.text
    if body["total"] > 1:
        assert second.json()["items"][0]["id"] != body["items"][0]["id"]

    keyword = client.get("/api/v1/audit-logs?keyword=alpha&result=success", headers=headers)
    assert keyword.status_code == 200, keyword.text
    assert all("failed" not in row["action"] for row in keyword.json()["items"])


def _seed_security_event(client, ident, action, operator, user_id, moment, target_user_id=None):
    def seed(state):
        event = {
            "id": ident, "action": action, "operator": operator, "user_id": user_id,
            "timestamp": moment.timestamp(), "at": moment.isoformat(),
        }
        if target_user_id is not None:
            event["target_user_id"] = target_user_id
        state.security_audit[ident] = event
    client.app.state.service.repository.transaction(seed)


def test_system_operator_option_never_leaks_across_tenants(client):
    """CWE-203 回归：beta 租户的系统自动事件不得让 alpha 管理员看到 system 筛选项。"""
    from datetime import datetime, timezone

    headers = login(client, "alpha-company-admin")
    now = datetime.now(timezone.utc)
    _seed_security_event(client, "sec-beta-system-only", "user.locked", "system", "beta-editor", now)
    before = client.get("/api/v1/audit-logs", headers=headers)
    assert before.status_code == 200, before.text
    assert "system" not in {item["id"] for item in before.json()["operators"]}

    _seed_security_event(client, "sec-alpha-system", "user.locked", "system", "alpha-editor", now)
    after = client.get("/api/v1/audit-logs", headers=headers)
    assert after.status_code == 200, after.text
    assert "system" in {item["id"] for item in after.json()["operators"]}


def test_audit_date_filter_is_applied_before_total_and_pagination(client):
    """跨页回归：起止日期先过滤再算 total；结束日按服务器本地时区包含当天 23:59:59。"""
    from datetime import date, datetime, time, timedelta

    headers = login(client, "alpha-company-admin")
    local_tz = datetime.now().astimezone().tzinfo
    target = date(2026, 1, 2)

    def at(clock):
        return datetime.combine(target, clock, tzinfo=local_tz)

    for index in range(20):
        _seed_security_event(client, f"date-in-{index}", "audit.date_probe", "alpha-editor", "alpha-editor",
                             at(time.min) + timedelta(minutes=index + 1))
    _seed_security_event(client, "date-end-boundary", "audit.date_probe", "alpha-editor", "alpha-editor", at(time(23, 59, 59)))
    _seed_security_event(client, "date-start-boundary", "audit.date_probe", "alpha-editor", "alpha-editor", at(time.min))
    _seed_security_event(client, "date-before", "audit.date_probe", "alpha-editor", "alpha-editor",
                         datetime.combine(target - timedelta(days=1), time(23, 59, 59), tzinfo=local_tz))
    _seed_security_event(client, "date-after", "audit.date_probe", "alpha-editor", "alpha-editor",
                         datetime.combine(target + timedelta(days=1), time.min, tzinfo=local_tz))

    base = "/api/v1/audit-logs?action=audit.date_probe&date_start=2026-01-02&date_end=2026-01-02&page_size=10"
    page2 = client.get(f"{base}&page=2", headers=headers)
    assert page2.status_code == 200, page2.text
    assert page2.json()["total"] == 22
    assert len(page2.json()["items"]) == 10
    page3 = client.get(f"{base}&page=3", headers=headers)
    assert page3.status_code == 200, page3.text
    assert page3.json()["total"] == 22
    assert len(page3.json()["items"]) == 2

    page1 = client.get(f"{base}&page=1", headers=headers).json()
    ids = {row["id"] for row in page1["items"] + page2.json()["items"] + page3.json()["items"]}
    assert "date-start-boundary" in ids and "date-end-boundary" in ids
    assert "date-before" not in ids and "date-after" not in ids


def test_audit_iso_boundaries_use_browser_timezone_as_half_open_utc_range(client):
    """服务器按 UTC 比较；浏览器 UTC+8 查询 11 月 28 日时不漏跨 UTC 日期边界的记录。"""
    from datetime import datetime, timezone

    headers = login(client, "alpha-company-admin")
    inside_start = datetime(2026, 11, 27, 16, 30, tzinfo=timezone.utc)   # UTC+8 11-28 00:30
    inside_end = datetime(2026, 11, 28, 15, 59, 59, tzinfo=timezone.utc) # UTC+8 11-28 23:59:59
    outside_end = datetime(2026, 11, 28, 16, 0, 0, tzinfo=timezone.utc)  # UTC+8 11-29 00:00，右开排除
    _seed_security_event(client, "tz-inside-start", "audit.tz_probe", "alpha-editor", "alpha-editor", inside_start)
    _seed_security_event(client, "tz-inside-end", "audit.tz_probe", "alpha-editor", "alpha-editor", inside_end)
    _seed_security_event(client, "tz-outside-end", "audit.tz_probe", "alpha-editor", "alpha-editor", outside_end)

    res = client.get("/api/v1/audit-logs", headers=headers, params={
        "action": "audit.tz_probe",
        "date_start": "2026-11-28T00:00:00+08:00",
        "date_end": "2026-11-29T00:00:00+08:00",
        "page_size": 20,
    })
    assert res.status_code == 200, res.text
    ids = {row["id"] for row in res.json()["items"]}
    assert ids == {"tz-inside-start", "tz-inside-end"}
    assert res.json()["total"] == 2


def test_audit_category_filter_excludes_ordinary_login_from_sensitive_results(client):
    """category 在 total 与分页前服务端过滤；敏感数据调阅不混入普通登录记录。"""
    from datetime import datetime, timezone

    headers = login(client, "alpha-company-admin")
    now = datetime.now(timezone.utc)
    _seed_security_event(client, "category-sensitive", "sensitive.reveal", "alpha-editor", "alpha-editor", now)
    _seed_security_event(client, "category-login", "user.login", "alpha-editor", "alpha-editor", now)

    res = client.get("/api/v1/audit-logs?category=sensitive&page_size=50", headers=headers)
    assert res.status_code == 200, res.text
    ids = {row["id"] for row in res.json()["items"]}
    assert "category-sensitive" in ids
    assert "category-login" not in ids
    assert all(not row["action"].startswith("user.login") for row in res.json()["items"])


def test_audit_sensitive_category_includes_real_password_change_events(client):
    """改密事务实际写入 user.change_password，敏感分类筛选必须包含它。"""
    from datetime import datetime, timezone

    headers = login(client, "alpha-company-admin")
    now = datetime.now(timezone.utc)
    _seed_security_event(client, "category-change-password", "user.change_password", "alpha-editor", "alpha-editor", now)

    sensitive = client.get("/api/v1/audit-logs?category=sensitive&page_size=50", headers=headers)
    project = client.get("/api/v1/audit-logs?category=project&page_size=50", headers=headers)
    assert sensitive.status_code == 200 and project.status_code == 200
    assert "category-change-password" in {row["id"] for row in sensitive.json()["items"]}
    assert "category-change-password" not in {row["id"] for row in project.json()["items"]}


def test_audit_operator_filter_matches_only_actual_actor_not_affected_user(client):
    """Alice 为 Bob 解锁时，operator=Bob 不返回该事件；keyword 仍可检索受影响账号。"""
    from datetime import datetime, timezone

    headers = login(client, "alpha-company-admin")
    now = datetime.now(timezone.utc)
    _seed_security_event(client, "operator-unlock", "user.unlock", "alpha-company-admin", None, now,
                         target_user_id="alpha-editor")

    wrong = client.get("/api/v1/audit-logs?action=user.unlock&operator=alpha-editor", headers=headers)
    assert wrong.status_code == 200, wrong.text
    assert "operator-unlock" not in {row["id"] for row in wrong.json()["items"]}

    right = client.get("/api/v1/audit-logs?action=user.unlock&operator=alpha-company-admin", headers=headers)
    assert right.status_code == 200, right.text
    assert "operator-unlock" in {row["id"] for row in right.json()["items"]}

    keyword = client.get("/api/v1/audit-logs?action=user.unlock&keyword=alpha-editor", headers=headers)
    assert keyword.status_code == 200, keyword.text
    assert "operator-unlock" in {row["id"] for row in keyword.json()["items"]}
