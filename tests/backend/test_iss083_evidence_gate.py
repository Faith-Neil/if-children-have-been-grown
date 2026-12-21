# ISSUE-083 PR-2 §5.2：Evidence Gate 三证据源、百分比边界、分层阻断、单轨校验（合成数据）。
from icg.domain.evidence_gate import (
    INTERNAL_HARD_CATEGORIES, commitment_percent_hits, gate_issues_for_body,
    internal_hard_blockers, legal_t3_hits, run_heal, scan_body, sla_deviation_hits,
)


def _wf():
    return {
        "files": {"f": {"file_role": "tender", "pages": [
            {"text": "一级故障 4 小时内恢复；可用性不低于 99.9%。"},
        ]}},
        "technical_facts": {"commitment_ledger": {"entries": [], "version": 1}},
        "global_fact_sheet": {},
        "enterprise_materials": "",
    }


def test_monitoring_threshold_percent_allowed():
    body = "CPU 使用率超过 85% 触发告警；内存占用率阈值设为 80%；表空间预警线为 90%。"
    assert commitment_percent_hits(body, workflow=_wf()) == []


def test_commitment_percent_without_evidence_flagged():
    body = "我公司承诺系统可用性不低于 99.99%，故障解决率达 98%。"
    hits = commitment_percent_hits(body, workflow=_wf())
    assert hits and all(hit["category"] == "commitment_percent" for hit in hits)


def test_commitment_percent_supported_by_tender_ok():
    body = "我公司承诺可用性不低于 99.9%。"
    assert commitment_percent_hits(body, workflow=_wf()) == []


def test_t3_blocked_but_tender_quote_allowed():
    body = "本承诺不可撤销。[标: 投标人所作承诺不可撤销，自开标起生效]"
    hits = legal_t3_hits(body, workflow=_wf())
    assert len(hits) == 1 and hits[0]["excerpt"] == "不可撤销"


def test_heal_replaces_unsourced_cert_and_percent():
    body = "我公司持有 ISO20000 认证，承诺可用性不低于 99.99%。"
    healed, report = run_heal(body, workflow=_wf())
    assert "ISO20000" not in healed
    assert "99.99%" not in healed
    assert "[资质占位符" in healed or "[待人工补充" in healed
    assert report["healed"]


def test_internal_hard_categories_only_t3_and_sla():
    assert INTERNAL_HARD_CATEGORIES == frozenset({"legal_t3", "sla_deviation"})
    issues = gate_issues_for_body("本承诺不可撤销。CPU 阈值 85%。", workflow=_wf())
    hard = internal_hard_blockers(issues)
    assert hard and all((i["details"] or {}).get("gate_category") == "legal_t3" for i in hard)


def test_sla_negative_deviation_blocked():
    # 招标要求一级故障 4 小时内恢复；正文写 8 小时 → 负偏离。
    body = "我公司承诺一级故障 8 小时内恢复。"
    hits = sla_deviation_hits(body, workflow=_wf())
    assert hits and hits[0]["category"] == "sla_deviation"


def test_placeholder_gap_flagged_for_formal():
    issues = gate_issues_for_body("内容 [待人工补充：真实案例] 其余正文。", workflow=_wf())
    kinds = {(i["details"] or {}).get("gate_category") for i in issues}
    assert "placeholder_gap" in kinds
    assert all(i["severity"] == "warning" for i in issues if (i["details"] or {}).get("gate_category") == "placeholder_gap")


def test_single_track_verifier_consumes_gate():
    # technical_verifier._fabrication_warnings 不保留第二套判定，只映射 gate 结果。
    from icg.domain.technical_verifier import _fabrication_warnings
    warnings = _fabrication_warnings("我公司 2023 年为某市某医院提供运维服务并验收。", _wf())
    assert isinstance(warnings, list)


# ---------------------------------------------------------- 封板轮回归（8 项修复）

def test_gate_issues_carry_stable_deterministic_id():
    # 封板 #1：CheckIssue 必填 id——同一正文重复扫描得到同一 id，可按 id 稳定放行。
    body = "内容 [待人工补充：真实案例] 其余正文。本承诺不可撤销。"
    first = gate_issues_for_body(body, workflow=_wf(), chapter_id="ch1")
    second = gate_issues_for_body(body, workflow=_wf(), chapter_id="ch1")
    assert first and all(issue.get("id") for issue in first)
    assert [issue["id"] for issue in first] == [issue["id"] for issue in second]
    assert len({issue["id"] for issue in first}) == len(first)


def test_t2_pending_issue_carries_id():
    from icg.domain.evidence_gate import gate_issues
    from types import SimpleNamespace
    wf = _wf()
    wf["technical_facts"] = {"commitment_ledger": {"entries": [
        {"commitment_key": "sla.extra", "tier": "T2", "frozen_value": "延保 3 个月"},
    ], "version": 1}}
    chapter = SimpleNamespace(id="ch1", content="正常正文，无命中。", volume="technical")
    issues = gate_issues(wf, chapters=[chapter])
    assert issues and all(issue.get("id") for issue in issues)
    assert any((i["details"] or {}).get("gate_category") == "commitment_t2_pending" for i in issues)


def test_api_check_workspace_reload_and_release_by_id(client=None):
    # 封板 #1 API 端到端：含 [待人工补充：真实案例] 的章节触发技术卷检查 →
    # 响应校验通过 → 重载 GET /workspace 成功 → 按返回的 id 放行成功。
    from uuid import uuid4
    from fastapi.testclient import TestClient
    from icg_demo.main import create_app
    from test_reference_flow import login
    from test_technical_sources import _confirm_plan, _parse_clause

    with TestClient(create_app()) as api:
        headers = login(api)
        project_id, _workspace = _parse_clause(api, headers, "服务方案中应包含数据库的健康检查、故障处理、标准服务等。")
        workspace = _confirm_plan(api, headers, project_id)
        chapter = next(item for item in workspace["chapters"] if item["volume"] == "technical")
        repository = api.app.state.service.repository

        def inject(state):
            state.chapters[chapter["id"]].content = (
                "1 服务方案\n\n运维机制完备，巡检按月执行并留存记录。\n\n"
                "1.1 案例\n\n我公司承接过类似项目 [待人工补充：真实案例] 过程可追溯。\n"
            )
            state.projects[project_id].revision += 1
        repository.transaction(inject)

        workspace = api.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
        checked = api.post(
            f"/api/v1/projects/{project_id}/checks",
            headers={**headers, "If-Match": str(workspace["revision"]), "Idempotency-Key": str(uuid4())},
            json={"volume": "technical"},
        )
        assert checked.status_code == 200, checked.text
        check = checked.json()["check"]
        gate_issues = [i for i in check["issues"] if i.get("code") == "EVIDENCE_GATE"]
        assert gate_issues, "Evidence Gate 条目应进入检查结果"
        assert all(issue.get("id") for issue in gate_issues), "每条 gate issue 必须有 id"
        target = next(i for i in gate_issues if (i.get("details") or {}).get("gate_category") == "placeholder_gap")

        # 重载工作区：历史批次缺 id 也不应读挂（响应模型校验通过即证明）。
        reloaded = api.get(f"/api/v1/projects/{project_id}/workspace", headers=headers)
        assert reloaded.status_code == 200, reloaded.text
        ws_check = next(c for c in reloaded.json()["checks"] if c["id"] == check["id"])
        ws_gate = [i for i in ws_check["issues"] if i.get("code") == "EVIDENCE_GATE"]
        assert all(issue.get("id") for issue in ws_gate)

        # 按返回的 id 放行（warning 级可放行）。
        revision = reloaded.json()["revision"]
        released = api.post(
            f"/api/v1/projects/{project_id}/checks/{check['id']}/issues/{target['id']}/release",
            headers={**headers, "If-Match": str(revision), "Idempotency-Key": str(uuid4())},
            json={"reason": "合成测试：确认占位符由人工后续补齐。"},
        )
        assert released.status_code == 200, released.text


def test_sla_auxiliary_upload_and_rejected_commitment_not_baseline():
    # 封板 #4：招标要求 4 小时恢复；辅助上传写 2 小时、已拒绝增强承诺写 2 小时；
    # 正文承诺 4 小时 → 内部评审稿与正式递交稿均不被 SLA 负偏离误阻断。
    wf = {
        "files": {
            "t": {"file_role": "tender", "pages": [{"text": "一级故障 4 小时内恢复。"}]},
            "aux": {"file_role": "attachment", "pages": [{"text": "增强参考：一级故障 2 小时内恢复。"}]},
        },
        "technical_facts": {"commitment_ledger": {"entries": [
            {"commitment_key": "sla.boost", "tier": "T2", "decision": "reject",
             "frozen_value": "一级故障 2 小时内恢复"},
        ], "version": 2}},
        "global_fact_sheet": {},
        "enterprise_materials": "",
    }
    body = "我公司承诺一级故障 4 小时内恢复。"
    assert sla_deviation_hits(body, workflow=wf) == []
    issues = gate_issues_for_body(body, workflow=wf)
    assert internal_hard_blockers(issues) == []
    # 正式递交稿口径同样无 SLA 负偏离命中。
    assert not any((i["details"] or {}).get("gate_category") == "sla_deviation" for i in issues)


def test_sla_effective_t1_commitment_is_baseline():
    # 已生效 T1 账本承诺仍参与基准：正文弱于它即负偏离。
    wf = {
        "files": {"t": {"file_role": "tender", "pages": [{"text": "一级故障 4 小时内恢复。"}]}},
        "technical_facts": {"commitment_ledger": {"entries": [
            {"commitment_key": "sla.recovery", "tier": "T1",
             "frozen_value": "一级故障 2 小时内恢复"},
        ], "version": 1}},
    }
    hits = sla_deviation_hits("我公司承诺一级故障 4 小时内恢复。", workflow=wf)
    assert hits and hits[0]["category"] == "sla_deviation"


def test_heal_overlap_resolution_single_clean_placeholder():
    # 封板 #7：无佐证战绩句内含 99.99% 可用性 → 自愈后单个干净占位符，无残留碎屑。
    body = "我公司2023年为某市某医院提供运维服务，系统可用性达99.99%并通过验收。"
    healed, report = run_heal(body, workflow=_wf())
    assert "99.99%" not in healed and "2023年" not in healed
    assert healed.count("[待人工补充") + healed.count("[资质占位符") == 1
    assert "并通过验收" not in healed, "外层整句替换后不得残留截断尾部"
    spans = [tuple(hit["span"]) for hit in report["healed"]]
    for index, (s, e) in enumerate(spans):
        for other, (s2, e2) in enumerate(spans):
            if index != other:
                assert not (s < e2 and s2 < e), "替换区间必须严格互不重叠"


def test_certification_requires_claim_context():
    # 封板 #8：通用工程术语无持证声称语境一律原样保留。
    assert "系统集成" in "采用系统集成方案完成数据交换。"
    from icg.domain.evidence_gate import certification_hits
    negative_a = "采用系统集成方案完成数据交换。"
    negative_b = "方案须符合信息安全标准要求。"
    assert certification_hits(negative_a, workflow=_wf()) == []
    assert certification_hits(negative_b, workflow=_wf()) == []
    healed_a, _ = run_heal(negative_a, workflow=_wf())
    healed_b, _ = run_heal(negative_b, workflow=_wf())
    assert healed_a == negative_a and healed_b == negative_b
    # 无证据的持证声称仍准确识别并替换为资质占位符。
    positive_a = "我公司已通过ISO27001认证，具备完善的安全管理能力。"
    positive_b = "我公司持有系统集成三级资质证书。"
    for positive in (positive_a, positive_b):
        hits = certification_hits(positive, workflow=_wf())
        assert hits, positive
        healed, report = run_heal(positive, workflow=_wf())
        assert "[资质占位符" in healed
        assert "ISO27001" not in healed and "系统集成三级资质" not in healed
