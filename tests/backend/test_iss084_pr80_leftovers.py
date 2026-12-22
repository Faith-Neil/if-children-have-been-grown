# 为什么有这个文件：锁定 ISSUE-084 PR-4 对 PR #80 剩余 5 处边界尾项的收口。
# 它解决什么问题：整卷约束缺口不得被重检洗白；企业全称/合作实体证据归属准确；事实表保存立即失效核验缓存；跨节 SLA 与频次只做真冲突判定。

from types import SimpleNamespace
from uuid import uuid4

from icg.domain import technical_verifier
from icg.domain.evidence_gate import EvidenceMaterials, certification_hits, enterprise_materials_view
from icg.domain.technical_fact_sheet import update_global_fact_sheet
from icg.domain.technical_verifier import _verify_cache_hash, effective_verify_warnings, refresh_verification, verify_sections
from test_reference_flow import ProjectFlow, client, login  # noqa: F401


def _headers(flow, account="alpha-manager"):
    return {**login(flow.client, account), "If-Match": str(flow.state()["revision"]), "Idempotency-Key": str(uuid4())}


def test_recheck_chapter_preserves_unresolved_volume_constraint_findings(client):  # noqa: F811
    flow = ProjectFlow(client).ready()
    chapter = next(item for item in flow.state()["chapters"] if item["volume"] == "technical")
    chapter_id = chapter["id"]
    redline = "故障响应时间不超过30分钟，否则废标。"
    repository = client.app.state.service.repository

    def seed_constraint(state):
        workflow = state.workflows[flow.id]
        workflow["technical_outline"] = {
            "title": "技术分册", "chapter_id": chapter_id,
            "headings": [{"level": 1, "number": "1", "title": "运维服务", "task_id": "task-redline"}],
        }
        workflow.setdefault("response_tasks", {})["task-redline"] = {
            "task_id": "task-redline", "requirement_ids": ["req-redline"],
        }
        template = next(row for row in workflow.get("requirements", {}).values() if row.get("volume") == "technical")
        seeded = dict(template)
        seeded.update({
            "id": "req-redline", "text": redline, "extracted_summary": redline,
            "is_rejection_criterion": True, "requirement_type": "technical",
        })
        workflow.setdefault("requirements", {})["req-redline"] = seeded
        workflow.setdefault("technical_sidecars", {})["rejection_lines"] = []

    repository.transaction(seed_constraint)
    flow.commit(chapter_id, "1 运维服务\n本节描述项目组织与实施步骤。\n")

    first = client.post(f"{flow.path}/chapters/{chapter_id}/loop/recheck", json={}, headers=_headers(flow))
    assert first.status_code == 200, first.text
    assert first.json()["stop_reason"] == "NEED_HUMAN"

    queue = client.get(f"{flow.path}/human-queue", headers=flow.headers).json()
    constraint_issues = [
        issue for group in queue["chapters"] for issue in group["issues"]
        if str(issue.get("code") or "").startswith("TECH_CONSTRAINT_")
    ]
    assert len(constraint_issues) == 1
    assert constraint_issues[0]["status"] == "pending_human"
    assert constraint_issues[0]["paragraph_index"] is None
    assert constraint_issues[0]["permissions"]["edit"] is False
    first_number = constraint_issues[0]["number"]
    workflow = repository.read().workflows[flow.id]
    assert workflow["constraint_check"]["status"] == "failed"
    assert workflow["response_tasks"]["task-redline"]["constraint_check"]["status"] == "passed"
    stored_issue = next(
        issue for issue in workflow["human_queue"]["issues"].values()
        if str(issue.get("code") or "").startswith("TECH_CONSTRAINT_")
    )
    assert stored_issue["paragraph_index"] is None

    def seed_second_volume_issue(state):
        issues = state.workflows[flow.id]["human_queue"]["issues"]
        second_volume = dict(issues[stored_issue["id"]])
        second_volume.update({"id": "issue-volume-second", "number": "1-002", "code": "VOLUME_SCOPE_TEST", "fingerprint": "volume-scope-test", "paragraph_index": None, "status": "pending_human"})
        issues[second_volume["id"]] = second_volume

    repository.transaction(seed_second_volume_issue)
    merge_volume = client.post(
        f"{flow.path}/human-queue/issues/{stored_issue['id']}/resolve",
        json={"method": "edited", "note": "", "also_issue_ids": ["issue-volume-second"]},
        headers=_headers(flow),
    )
    assert merge_volume.status_code == 422, merge_volume.text

    second = client.post(f"{flow.path}/chapters/{chapter_id}/loop/recheck", json={}, headers=_headers(flow))
    assert second.status_code == 200, second.text
    assert second.json()["stop_reason"] == "NEED_HUMAN"
    queue_again = client.get(f"{flow.path}/human-queue", headers=flow.headers).json()
    constraint_again = [
        issue for group in queue_again["chapters"] for issue in group["issues"]
        if str(issue.get("code") or "").startswith("TECH_CONSTRAINT_")
    ]
    assert len(constraint_again) == 1
    assert constraint_again[0]["number"] == first_number
    assert constraint_again[0]["status"] == "pending_human"

    flow.commit(chapter_id, "1 运维服务\n故障响应时间控制在30分钟以内，并纳入值守闭环。\n")
    fixed = client.post(f"{flow.path}/chapters/{chapter_id}/loop/recheck", json={}, headers=_headers(flow))
    assert fixed.status_code == 200, fixed.text
    workflow_fixed = repository.read().workflows[flow.id]
    assert workflow_fixed["constraint_check"]["status"] == "passed"
    stored_fixed = next(
        issue for issue in workflow_fixed["human_queue"]["issues"].values()
        if str(issue.get("code") or "").startswith("TECH_CONSTRAINT_")
    )
    assert stored_fixed["status"] == "resolved"


def test_enterprise_materials_view_injects_company_alias_and_full_name_certificate_passes():
    state = SimpleNamespace(
        projects={"proj-1": SimpleNamespace(id="proj-1", company_id="alpha", deadline="")},
        service_stores={"company_settings": {"alpha": {"company_name": "甲辰科技有限公司"}}},
        project_partners={},
        library={
            "cert-own": {
                "id": "cert-own", "company_id": "alpha", "status": "confirmed", "type": "qualification",
                "name": "体系认证证书", "content": "ISO27001认证证书", "source_tier": "own",
            },
        },
    )

    materials = enterprise_materials_view(state, "proj-1", {})

    assert materials.company_aliases == ["甲辰科技有限公司"]
    assert certification_hits("甲辰科技有限公司持有ISO27001认证。", materials=materials) == []


def test_external_holder_in_own_tier_is_not_used_as_own_certificate_evidence():
    materials = EvidenceMaterials(
        "乙外单位有限公司 ISO27001认证证书",
        [{
            "id": "cert-external", "source_tier": "own", "holder": "乙外单位有限公司",
            "text": "乙外单位有限公司 ISO27001认证证书",
        }],
        company_aliases=["甲辰科技有限公司"],
    )

    hits = certification_hits("甲辰科技有限公司持有ISO27001认证。", materials=materials)

    assert len(hits) == 1
    assert hits[0]["category"] == "certification"


def test_holder_containing_company_alias_as_infix_is_still_external():
    materials = EvidenceMaterials(
        "北京甲辰科技有限公司 ISO27001认证证书",
        [{
            "id": "cert-external", "source_tier": "own", "holder": "北京甲辰科技有限公司",
            "text": "北京甲辰科技有限公司 ISO27001认证证书",
        }],
        company_aliases=["甲辰科技"],
    )

    assert len(certification_hits("甲辰科技有限公司持有ISO27001认证。", materials=materials)) == 1


def test_single_partner_entity_with_multiple_certificates_supports_generic_partner_claim():
    materials = EvidenceMaterials(
        "",
        [
            {
                "id": "partner-cert-1", "source_tier": "partner", "partner_entity_id": "联合伙伴有限公司",
                "holder": "联合伙伴有限公司", "text": "联合伙伴有限公司 ISO27001认证证书",
            },
            {
                "id": "partner-cert-2", "source_tier": "partner", "partner_entity_id": "联合伙伴有限公司",
                "holder": "联合伙伴有限公司", "text": "联合伙伴有限公司 ISO9001认证证书",
            },
        ],
        company_aliases=["甲辰科技有限公司"],
    )

    assert certification_hits("合作方持有ISO9001认证。", materials=materials) == []
    assert certification_hits("联合伙伴有限公司持有ISO9001认证。", materials=materials) == []


def test_own_holder_alias_is_compatible_when_company_aliases_are_not_supplied():
    materials = EvidenceMaterials(
        "甲辰科技有限公司 ISO27001认证证书",
        [{
            "id": "own-named", "source_tier": "own", "holder": "甲辰科技有限公司",
            "text": "甲辰科技有限公司 ISO27001认证证书",
        }],
    )

    assert certification_hits("甲辰科技有限公司持有ISO27001认证。", materials=materials) == []


def test_possessive_company_name_does_not_override_explicit_partner_holder():
    materials = EvidenceMaterials(
        "",
        [
            {
                "id": "own-cert", "source_tier": "own", "holder": "甲辰科技有限公司",
                "text": "甲辰科技有限公司 ISO27001认证证书",
            },
            {
                "id": "partner-cert", "source_tier": "partner", "partner_entity_id": "乙方有限公司",
                "holder": "乙方有限公司", "text": "乙方有限公司 ISO9001认证证书",
            },
        ],
        company_aliases=["甲辰科技有限公司"],
    )

    assert certification_hits("甲辰科技有限公司的合作方乙方有限公司持有ISO27001认证。", materials=materials)
    assert certification_hits("甲辰科技有限公司持有ISO27001认证。", materials=materials) == []


def test_partner_entity_id_exact_values_keep_punctuation_variants_isolated():
    materials = EvidenceMaterials(
        "",
        [
            {
                "id": "partner-ab-dash", "source_tier": "partner", "partner_entity_id": "AB-1",
                "holder": "北辰有限公司", "text": "北辰有限公司 ISO27001认证证书",
            },
            {
                "id": "partner-ab-plain", "source_tier": "partner", "partner_entity_id": "AB1",
                "holder": "明远有限公司", "text": "明远有限公司 ISO9001认证证书",
            },
        ],
        company_aliases=["甲辰科技有限公司"],
    )

    assert certification_hits("北辰有限公司持有ISO27001认证。", materials=materials) == []
    assert certification_hits("北辰有限公司持有ISO9001认证。", materials=materials)


def test_update_global_fact_sheet_invalidates_verify_and_deviation_caches():
    state = SimpleNamespace(projects={})
    workflow = {
        "technical_verify": {"sections": {"task-1": ["旧告警"]}},
        "technical_deviation_llm_cache": {"old-key": {"responses": {}}},
        "response_tasks": {"task-1": {"verify_body_hash": "old-hash", "verify_warnings": ["旧告警"]}},
    }

    update_global_fact_sheet(state, "proj-1", workflow, {"service_period": "12个月"})

    assert "technical_verify" not in workflow
    assert "technical_deviation_llm_cache" not in workflow
    assert "verify_body_hash" not in workflow["response_tasks"]["task-1"]


def test_verify_cache_hash_includes_fact_sheet_and_read_side_refreshes_on_sheet_change(monkeypatch):
    workflow = {
        "response_tasks": {"task-1": {}},
        "global_fact_sheet_snapshot": {"service_period": "12个月"},
    }
    outline = {"headings": [{"level": 1, "number": "1", "title": "实施方案", "task_id": "task-1"}]}
    content = "1 实施方案\n服务期为12个月。\n"
    refresh_verification(workflow, content, outline)
    saved_hash = workflow["response_tasks"]["task-1"]["verify_body_hash"]
    assert len(saved_hash) == 64
    assert _verify_cache_hash("正文", {"a": "1", "b": "2"}) == _verify_cache_hash("正文", {"b": "2", "a": "1"})
    assert _verify_cache_hash("正文", {"service_period": "12个月"}) != _verify_cache_hash("正文", {"service_period": "24个月"})

    calls = []
    original = technical_verifier.verify_sections

    def spy(wf, sections):
        calls.append(len(sections))
        return original(wf, sections)

    monkeypatch.setattr(technical_verifier, "verify_sections", spy)
    effective_verify_warnings(workflow, content, outline)
    assert calls == []

    workflow["global_fact_sheet_snapshot"]["service_period"] = "24个月"
    effective_verify_warnings(workflow, content, outline)
    assert len(calls) == 1


def test_cross_section_sla_and_cadence_use_metric_slot_compatibility():
    compatible = verify_sections({}, [
        {"key": "sec-a", "title": "服务响应", "body": "一级故障响应时间不超过30分钟。每月1次巡检。", "rows": []},
        {"key": "sec-b", "title": "应急机制", "body": "一级故障响应时间30分钟内响应。每年12次巡检。", "rows": []},
    ])["sections"]
    assert not any("跨节口径冲突" in warning for warnings in compatible.values() for warning in warnings)

    equivalent = verify_sections({}, [
        {"key": "sec-a", "title": "服务响应", "body": "一级故障响应时间1小时内响应。", "rows": []},
        {"key": "sec-b", "title": "应急机制", "body": "一级故障响应时间60分钟内响应。", "rows": []},
    ])["sections"]
    assert not any("跨节口径冲突" in warning for warnings in equivalent.values() for warning in warnings)

    plain_upper = verify_sections({}, [
        {"key": "sec-a", "title": "服务响应", "body": "一级故障响应时间不超过30分钟。", "rows": []},
        {"key": "sec-b", "title": "应急机制", "body": "一级故障响应时间30分钟响应。", "rows": []},
    ])["sections"]
    assert not any("跨节口径冲突" in warning for warnings in plain_upper.values() for warning in warnings)

    conflict = verify_sections({}, [
        {"key": "sec-a", "title": "服务响应", "body": "一级故障响应时间30分钟内响应。", "rows": []},
        {"key": "sec-b", "title": "应急机制", "body": "一级故障响应时间不超过60分钟。", "rows": []},
    ])["sections"]
    assert any("跨节口径冲突" in warning for warning in conflict["sec-a"])
    assert any("跨节口径冲突" in warning for warning in conflict["sec-b"])

    unbounded = verify_sections({}, [
        {"key": "sec-a", "body": "一级故障至少30分钟响应。一级故障30分钟响应。"},
        {"key": "sec-b", "body": "一级故障60分钟响应。"},
    ])
    warnings = [item for values in unbounded["sections"].values() for item in values]
    assert any("不少于30minute" in item and "60minute" in item for item in warnings)
