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
    wf = _wf()
    wf["files"]["f"]["pages"].append({"text": "投标人所作承诺不可撤销，自开标起生效"})
    hits = legal_t3_hits(body, workflow=wf)
    assert len(hits) == 1 and hits[0]["excerpt"] == "不可撤销"
    assert len(legal_t3_hits(body, workflow=_wf())) == 2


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

# ---------------------------------------------------------- 终修轮回归（7 项修复）

def test_sla_superseded_file_version_not_baseline():
    # 终修 #1：旧版招标 2 小时恢复被新版 4 小时替代（superseded_by 非空），
    # 正文写 4 小时 → 内部评审稿与递交稿均不被误拦。
    wf = {
        "files": {
            "old": {"file_role": "tender", "superseded_by": "new",
                    "pages": [{"text": "一级故障 2 小时内恢复。"}]},
            "new": {"file_role": "tender", "pages": [{"text": "一级故障 4 小时内恢复。"}]},
        },
        "technical_facts": {"commitment_ledger": {"entries": [], "version": 1}},
    }
    body = "我公司承诺一级故障 4 小时内恢复。"
    assert sla_deviation_hits(body, workflow=wf) == []
    issues = gate_issues_for_body(body, workflow=wf)
    assert internal_hard_blockers(issues) == []
    assert not any((i["details"] or {}).get("gate_category") == "sla_deviation" for i in issues)


def test_sla_scoring_bonus_row_not_baseline():
    # 终修 #1：正式条款 30 分钟响应、评分表 15 分钟加分；正文写 30 分钟 → 不误判负偏离。
    wf = {
        "files": {"t": {"file_role": "tender", "pages": [
            {"text": "故障响应时间不得超过30分钟。\n评分标准：响应时间15分钟以内得满分加2分。"},
        ]}},
        "technical_facts": {"commitment_ledger": {"entries": [], "version": 1}},
    }
    assert sla_deviation_hits("我公司承诺故障响应时间30分钟。", workflow=wf) == []
    issues = gate_issues_for_body("我公司承诺故障响应时间30分钟。", workflow=wf)
    assert not any((i["details"] or {}).get("gate_category") == "sla_deviation" for i in issues)


def test_cert_replacement_preserves_delivery_action():
    # 终修 #2：替换区间严格限于「声称动词 + 证书标识 + 后缀」本体——
    # 并列连接词后的交付动作逐字完整保留。
    body = "我公司持有ISO27001认证并每月提交巡检报告。"
    healed, _report = run_heal(body, workflow=_wf())
    assert "ISO27001" not in healed
    assert "并每月提交巡检报告。" in healed


def test_matrix_bound_cert_evidence_passes_gate():
    # 终修 #4：项目在矩阵中绑定本公司有效 ISO 27001 资料（招标页与事实表均无证书文本），
    # 正文持证声明判定有据放行，不误替换为资质占位符。
    from types import SimpleNamespace
    from icg.domain.evidence_gate import certification_hits, enterprise_materials_view
    state = SimpleNamespace(
        projects={"p1": SimpleNamespace(company_id="alpha", deadline="2027-01-01")},
        library={
            "ev1": {"company_id": "alpha", "type": "certificate", "status": "confirmed",
                    "name": "ISO 27001 信息安全管理体系认证证书",
                    "content": "本公司持有 ISO 27001 认证证书，编号 IA-2026-001。",
                    "valid_until": "2028-01-01"},
        },
    )
    wf = {
        "requirements": {"r1": {"evidence_ids": ["ev1"]}},
        "files": {"t": {"file_role": "tender", "pages": [{"text": "投标人须具备信息安全管理能力。"}]}},
        "technical_facts": {"commitment_ledger": {"entries": [], "version": 1}},
    }
    materials = enterprise_materials_view(state, "p1", wf)
    assert "ISO 27001" in materials
    body = "我公司已通过ISO27001认证，建立信息安全管理体系。"
    assert certification_hits(body, workflow=wf, materials=materials) == []
    healed, report = run_heal(body, workflow=wf, materials=materials)
    assert healed == body and not report["healed"]


def test_enterprise_materials_view_excludes_unusable():
    # 终修 #4 反例：他公司/已拒绝/历史类/已过期资料一律不进视图。
    from types import SimpleNamespace
    from icg.domain.evidence_gate import enterprise_materials_view
    state = SimpleNamespace(
        projects={"p1": SimpleNamespace(company_id="alpha", deadline="2027-01-01")},
        library={
            "other": {"company_id": "beta", "type": "certificate", "status": "confirmed",
                      "name": "x", "content": "ISO9001 他公司证书"},
            "rejected": {"company_id": "alpha", "type": "certificate", "status": "rejected",
                         "name": "x", "content": "ISO20000 已拒绝"},
            "history": {"company_id": "alpha", "type": "history", "status": "confirmed",
                        "name": "x", "content": "ISO14001 历史"},
            "expired": {"company_id": "alpha", "type": "certificate", "status": "confirmed",
                        "name": "x", "content": "ISO45001 过期", "valid_until": "2020-01-01"},
        },
    )
    view = enterprise_materials_view(state, "p1", {"requirements": {}, "files": {}})
    for banned in ("ISO9001", "ISO20000", "ISO14001", "ISO45001"):
        assert banned not in view, banned


def test_hit_identity_distinct_and_finalize_partial_release():
    # 终修 #5①：同章两节各有 [待人工补充：真实案例]——命中 id 与 release_key 互不冲突；
    # 仅放行第一节后，定稿扫描仍拦截第二节。
    import pytest
    from types import SimpleNamespace
    from icg.domain.check_orchestrator import release_key
    from icg.domain.evidence_gate import gate_issues
    from icg.domain.volume_finalize import check_volume_blockers
    content = (
        "1 服务机制\n\n本节内容甲，围绕服务机制展开论述。[待人工补充：真实案例] 其余正文。\n\n"
        "2 保障措施\n\n本节内容乙，围绕保障措施展开论述。[待人工补充：真实案例] 其余正文。\n"
    )
    chapter = SimpleNamespace(id="c1", project_id="p1", volume="technical", content=content)
    from icg.domain.domain import Chapter, DemoState, Project
    chapter = Chapter("c1", "p1", "技术", "technical", content)
    state = DemoState(chapters={"c1": chapter}, projects={"p1": Project("p1", "合成项目", "alpha")})
    wf = {
        "technical_outline": {"chapter_id": "c1"}, "requirements": {}, "checks": {},
        "files": {}, "technical_facts": {"commitment_ledger": {"entries": [], "version": 1}},
    }
    state.workflows["p1"] = wf
    from icg.domain.input_snapshot import project_input_fingerprint
    fingerprint = project_input_fingerprint(state, "p1")
    issues = gate_issues(wf, chapters=[chapter])
    placeholders = [i for i in issues if (i["details"] or {}).get("gate_category") == "placeholder_gap"]
    assert len(placeholders) == 2, placeholders
    keys = [release_key(i) for i in placeholders]
    ids = [str(i["id"]) for i in placeholders]
    assert len(set(keys)) == 2, "相同摘录不同命中的 release_key 必须不同"
    assert len(set(ids)) == 2, "相同摘录不同命中的 id 必须不同"
    # 放行第一节命中 → 定稿扫描仍拦截第二节（不连带放行）。
    wf["check_releases"] = {keys[0]: {"reason": "人工确认第一节占位由商务补齐", "fingerprint": fingerprint}}
    with pytest.raises(Exception) as err:
        check_volume_blockers(state, "p1", "technical", wf)
    assert "EVIDENCE_GATE_BLOCKED" in str(getattr(err.value, "code", "") or err.value)
    assert "共 1 项" in str(getattr(err.value, "detail", "") or err.value), "放行一节后仅剩第二节一项拦截"
    # 两节均放行 → 不再拦截。
    wf["check_releases"] = {key: {"reason": "人工确认", "fingerprint": fingerprint} for key in keys}
    check_volume_blockers(state, "p1", "technical", wf)


def test_t2_pending_identical_excerpts_distinct_identity():
    # 终修 #5②：两条摘录完全相同的待拍板承诺生成不同 id 与不同 release_key。
    from icg.domain.check_orchestrator import release_key
    from icg.domain.evidence_gate import gate_issues
    wf = {
        "files": {},
        "technical_facts": {"commitment_ledger": {"entries": [
            {"commitment_key": "sla.boost.a", "tier": "T2", "frozen_value": "一级故障 1 小时内恢复"},
            {"commitment_key": "sla.boost.b", "tier": "T2", "frozen_value": "一级故障 1 小时内恢复"},
        ], "version": 1}},
    }
    issues = gate_issues(wf, chapters=[])
    pendings = [i for i in issues if (i["details"] or {}).get("gate_category") == "commitment_t2_pending"]
    assert len(pendings) == 2
    assert pendings[0]["id"] != pendings[1]["id"]
    assert release_key(pendings[0]) != release_key(pendings[1])
    # 同一命中重复扫描幂等：id 与 key 稳定不变。
    again = gate_issues(wf, chapters=[])
    same = [i for i in again if (i["details"] or {}).get("gate_category") == "commitment_t2_pending"]
    assert [i["id"] for i in same] == [i["id"] for i in pendings]


def test_service_time_limit_table_not_scoring_baseline():
    # PR-2 尾项：服务时限规范表的「1 | … | …」首列只是序号，不得被评分行过滤误丢；
    # 否则正文弱于正式服务时限时 SLA 负偏离会漏拦。
    from icg.domain.evidence_gate import sla_baseline_corpus, sla_deviation_hits
    wf = {"files": {"t": {"file_role": "tender", "pages": [{"text":
        "1 | 故障响应时间不超过30分钟 | 一级故障恢复时间不超过4小时"}]}}}
    corpus = sla_baseline_corpus(wf)
    assert "故障响应时间不超过30分钟" in corpus
    hits = sla_deviation_hits("我公司承诺故障响应时间60分钟，一级故障8小时内恢复。", workflow=wf)
    assert hits and any(hit["category"] == "sla_deviation" for hit in hits)


def test_release_key_without_hit_key_keeps_legacy_format():
    # PR-2 尾项：无 hit_key 的普通排版/规则警告沿用 PR-2 前键格式；
    # 这样历史人工放行记录在重查后不会失效。
    import hashlib
    from icg.domain.check_orchestrator import release_key
    issue = {
        "rule_id": "R30", "code": "EXTRA_NUMERIC_COMMITMENT", "chapter_id": "c1",
        "requirement_id": "", "message": "额外数值承诺",
        "details": {"paragraph_index": 2, "quote": "免费延长质保 24 个月"},
    }
    legacy_basis = "|".join(str(x) for x in (
        "R30", "EXTRA_NUMERIC_COMMITMENT", "c1", "", 2, "免费延长质保 24 个月",
    ))
    assert release_key(issue) == hashlib.sha1(legacy_basis.encode("utf-8")).hexdigest()[:16]
    with_hit = {**issue, "details": {**issue["details"], "hit_key": "placeholder_gap:c1:abc"}}
    assert release_key(with_hit) != release_key(issue)


def test_reference_only_partner_certificate_not_own_company_evidence():
    # PR-2 尾项：仅供参考/缺协议合作方证书不进入企业资料视图；即使内容含 ITSS 一级，
    # 也不得佐证「我公司持有 ITSS 一级」。
    from types import SimpleNamespace
    from icg.domain.evidence_gate import certification_hits, enterprise_materials_view
    state = SimpleNamespace(
        projects={"p1": SimpleNamespace(id="p1", company_id="alpha", deadline="2027-01-01")},
        project_partners={},
        library={
            "ref1": {"company_id": "alpha", "type": "certificate", "status": "confirmed",
                     "name": "合作方 ITSS 一级证书", "content": "合作方持有 ITSS 一级资质证书。",
                     "valid_until": "2028-01-01", "source_tier": "reference", "partner_entity_id": "beta"},
            "partner1": {"company_id": "alpha", "type": "certificate", "status": "confirmed",
                         "name": "合作方 ISO 证书", "content": "合作方持有 ISO27001 认证证书。",
                         "valid_until": "2028-01-01", "source_tier": "partner", "partner_entity_id": "beta"},
        },
    )
    wf = {"requirements": {"r1": {"evidence_ids": ["ref1", "partner1"]}}, "files": {}}
    materials = enterprise_materials_view(state, "p1", wf)
    assert "ITSS" not in materials and "ISO27001" not in materials
    assert certification_hits("我公司持有ITSS一级资质。", workflow=wf, materials=materials)


def test_graded_certificate_level_mismatch_not_evidence():
    # PR-2 尾项：分级资质保留等级——ITSS 三级不得佐证 ITSS 一级，无等级证书也不得佐证具体等级。
    from types import SimpleNamespace
    from icg.domain.evidence_gate import certification_hits, enterprise_materials_view

    def state_with(content):
        return SimpleNamespace(
            projects={"p1": SimpleNamespace(id="p1", company_id="alpha", deadline="2027-01-01")},
            project_partners={},
            library={"ev1": {"company_id": "alpha", "type": "certificate", "status": "confirmed",
                             "name": "ITSS 证书", "content": content, "valid_until": "2028-01-01",
                             "source_tier": "own"}},
        )

    wf = {"requirements": {"r1": {"evidence_ids": ["ev1"]}}, "files": {}}
    level3 = enterprise_materials_view(state_with("本公司持有 ITSS 三级资质证书。"), "p1", wf)
    assert certification_hits("我公司持有ITSS一级资质。", workflow=wf, materials=level3)
    assert not certification_hits("我公司持有ITSS三级资质。", workflow=wf, materials=level3)
    ungraded = enterprise_materials_view(state_with("本公司持有 ITSS 资质证书。"), "p1", wf)
    assert certification_hits("我公司持有ITSS一级资质。", workflow=wf, materials=ungraded)
    assert not certification_hits("我公司持有ITSS资质。", workflow=wf, materials=ungraded)


def test_partner_certificate_does_not_support_own_company_claim():
    # 持有人区分：合作方材料即使有本项目协议，也只能佐证合作方持证语境，不能佐证本公司持证。
    from types import SimpleNamespace
    from icg.domain.evidence_gate import certification_hits, enterprise_materials_view
    state = SimpleNamespace(
        projects={"p1": SimpleNamespace(id="p1", company_id="alpha", deadline="2027-01-01")},
        project_partners={"p1": [{"partner_entity_id": "beta", "agreement_attachment_id": "att1"}]},
        library={"partner1": {"company_id": "alpha", "type": "certificate", "status": "confirmed",
                              "name": "合作方 ISO 证书", "content": "贝塔公司持有 ISO27001 认证证书。",
                              "valid_until": "2028-01-01", "source_tier": "partner",
                              "partner_entity_id": "beta", "certificate_holder": "贝塔公司"}},
    )
    wf = {"requirements": {"r1": {"evidence_ids": ["partner1"]}}, "files": {}}
    materials = enterprise_materials_view(state, "p1", wf)
    assert "ISO27001" in materials
    assert certification_hits("我公司持有ISO27001认证。", workflow=wf, materials=materials)
    assert not certification_hits("合作方持有ISO27001认证。", workflow=wf, materials=materials)


def test_cert_scan_does_not_swallow_parallel_certificates():
    # R26-R28 复核：并列证书不得被当成一个命中区间整体吞噬；每张证书独立判定证据。
    from icg.domain.evidence_gate import _CERT_STRONG
    matches = [m.group(0) for m in _CERT_STRONG.finditer("我公司持有ISO27001和ISO9001认证。")]
    assert matches == ["持有ISO27001", "ISO9001认证"]


def test_repeated_identical_achievement_gate_hits_own_occurrences():
    from icg.domain.evidence_gate import gate_issues_for_body
    statement = "我公司2023年为某市医院提供运维服务并通过验收。"
    body = statement + "\n" + statement
    hits = [issue for issue in gate_issues_for_body(body, chapter_id="tech")
            if issue["details"]["gate_category"] == "achievement"]
    assert len(hits) == 2
    assert [i["details"]["span"][0] for i in hits] == [0, len(statement) + 1]
    assert len({i["details"]["hit_key"] for i in hits}) == 2


def test_person_and_stack_gate_occurrences_preserve_exact_repeated_spans():
    from icg.domain.evidence_gate import gate_issues_for_body
    text = "项目经理：合成甲。\n项目经理：合成甲。\n| 姓名 | 岗位 |\n| --- | --- |\n| 合成甲 | 负责人 |\n采用Oracle 19c。\n采用Oracle 19c。"
    issues = gate_issues_for_body(text, chapter_id="tech")
    names = [i for i in issues if i["details"]["gate_category"] == "person_name"]
    stack = [i for i in issues if i["details"]["gate_category"] == "foreign_stack"]
    assert len(names) == 3 and len(stack) == 2
    for group, expected in ((names, "合成甲"), (stack, "Oracle 19c")):
        assert len({i["details"]["hit_key"] for i in group}) == len(group)
        for issue in group:
            start, end = issue["details"]["span"]
            assert text[start:end].strip() == expected
            assert expected in issue["details"]["sentence"]
