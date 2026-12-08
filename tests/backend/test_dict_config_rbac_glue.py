# 为什么有这个文件：记录 INT-DICT-CONFIG-RBAC-GLUE 的终结契约。
# 它解决什么问题：ISSUE-056 已下线只写不读的数据字典管理孤岛；这里防止 /api/v1/metadata/dict/*
# 管理接口被重新暴露，同时保留表单/表格所需的只读字段元数据入口与未授权边界。

from fastapi.testclient import TestClient

from icg_demo.main import create_app
from test_reference_flow import client, login


def test_dict_management_routes_stay_removed(client: TestClient):
    """旧字典管理孤岛不得复活；未登录与已登录调用都不得进入业务写路径。"""
    admin = login(client, "admin")
    company_admin = login(client, "alpha-company-admin")
    for headers in ({}, admin, company_admin):
        assert client.get("/api/v1/metadata/dict/types", headers=headers).status_code == 404
        response = client.post("/api/v1/metadata/dict/items", headers=headers, json={
            "type_code": "requirement_category", "item_code": "revived孤岛", "label": "不得复活",
        })
        assert response.status_code in (404, 405)


def test_dict_management_routes_are_absent_from_openapi():
    """契约层同步下线，避免前端 SDK 重新生成已废弃管理端点。"""
    paths = create_app().openapi()["paths"]
    assert not any(path.startswith("/api/v1/metadata/dict") for path in paths)


def test_readonly_field_metadata_remains_available_and_scoped(client: TestClient):
    """只读字段元数据不是被下线的管理孤岛，仍应服务正式表单渲染。"""
    headers = login(client, "alpha-company-admin")
    response = client.get("/api/v1/metadata/fields/library", headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["category"] == "kb_record"
    assert response.json()["fields"]
    assert client.get("/api/v1/metadata/fields/library").status_code == 401
