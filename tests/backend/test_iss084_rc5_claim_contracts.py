"""RC5 fact admission and current-body R30 entry point regressions.

Synthetic clauses only; no real customer tender or production endpoint.
"""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from icg.domain.claim_contracts import payment_events
from icg.domain.evidence_gate import EvidenceMaterials
from icg.domain.scope_rules import check_r30
from icg.domain.technical_volume import evaluate_generated_claims, _admit_generated_facts
from test_reference_flow import ProjectFlow, client  # noqa: F401


def _state(body, *, title="系统架构与技术实施"):
    chapter = SimpleNamespace(id="c", project_id="p", title=title, volume="technical", content=body)
    project = SimpleNamespace(id="p", company_id="synthetic")
    return SimpleNamespace(chapters={"c": chapter}, projects={"p": project}, workflows={}), project


def test_r30_scans_technical_body_not_inferred_system_type_and_preserves_full_sentence():
    body = "本方案介绍设备维护流程。\n承诺系统时延≤200ms，RTO≤30分钟，3日内闭环，日志留存≥180天。\n故障15分钟内响应，故障2小时内恢复，重大故障8小时内恢复。"
    state, project = _state(body)
    wf = {"requirements": {"r": {"id": "r", "chapter_id": "c", "text": "须提供设备维护。"}}, "outline_plans": {"c": {"chapter_type": "system"}}}
    before = deepcopy(wf)
    result = check_r30(state, project, wf)
    assert wf == before and state.chapters["c"].content == body
    assert result.passed is False
    assert result.details["checked_chapters"] == 1 and result.details["analyzed_chars"] == len(body)
    assert result.details["scan_status"] == "complete"
    scan = result.details["chapter_scans"][0]
    assert scan["numeric_candidates"] == 7 and scan["unsupported_numeric"] == 7
    assert len(scan["body_hash"]) == 64 and len(scan["source_basis_hash"]) == 64
    findings = [f for i in result.issues if i["code"] == "EXTRA_NUMERIC_COMMITMENT" for f in i["details"]["claims"]]
    assert {f["semantic"] for f in findings} == {"latency", "rto", "closure", "retention", "sla"}
    for f in findings:
        left, right = f["span"]
        assert body[left:right] in f["sentence"]


def test_r30_no_body_is_not_a_pass_or_false_warning():
    state, project = _state("")
    result = check_r30(state, project, {})
    assert result.details["checked_chapters"] == 0
    assert result.details["scan_status"] == "not_applicable" and not result.passed
    assert result.details["chapter_scans"] == [{"chapter_id": "c", "status": "skipped", "reason": "empty_body"}]
    assert not result.issues


def test_only_unchanged_reference_structural_chapter_is_exempt():
    state, project = _state("评审索引", title="评审索引表")
    wf = {"system_chapters": {"c": {"kind": "review_index", "fingerprint": "known", "content": "评审索引"}}}
    assert check_r30(state, project, wf).details["chapter_scans"][0]["reason"] == "verified_system_generated"
    state.chapters["c"].content = "故障15分钟内响应"
    assert check_r30(state, project, wf).details["checked_chapters"] == 1
    wf["system_chapters"]["c"].update(kind="point_to_point", content=state.chapters["c"].content)
    assert any(i["code"] == "EXTRA_NUMERIC_COMMITMENT" for i in check_r30(state, project, wf).issues)


def test_reference_thresholds_and_real_hard_targets_are_distinguished():
    ref = "查询延迟参考值≤200ms，RTO示例≤30分钟，日志留存配置参考≥180天。CPU告警阈值参考80%。"
    assert evaluate_generated_claims(ref, [], {}) == []
    hard = "我们保证查询延迟≤200ms。RTO≤30分钟。承诺故障3日内闭环。日志留存≥180天。"
    with_findings, findings = _admit_generated_facts(hard, [], {}, "")
    assert with_findings == hard  # original occurrence remains inspectable in current-body R30
    assert {f["semantic"] for f in findings} == {"latency", "rto", "closure", "retention"}
    assert evaluate_generated_claims(hard, [{"text": hard}], {}) == []


@pytest.mark.parametrize("source,target", [
    ("服务方每季度一次现场服务。", "每季度1次驻场。"),
    ("每季度不少于一次现场服务。", "每季度1次驻场。"),
    ("提供每年一次、每次2天培训。", "培训每年1次；每次2天培训。"),
    ("质保期不少于一年。", "质保期为12个月。"),
])
def test_confirmed_counts_cadence_and_periods_are_not_mutilated(source, target):
    assert _admit_generated_facts(target, [{"id": "r", "text": source}], {}, "") == (target, [])


def test_unsupported_frequency_whole_phrase_marks_gap_and_warranty_minimum_is_not_service_period():
    wrong = "每季度2次驻场。"
    changed, findings = _admit_generated_facts(wrong, [{"text": "每季度一次驻场"}], {}, "")
    assert findings[0]["excerpt"] == "2次" and changed == "[待商务确认：服务频次]驻场。"
    rows = [{"id": "w", "text": "质保期不少于1年，服务期限为2年。"}]
    text = "服务期限为2年。"
    findings = evaluate_generated_claims(text, rows, {})
    gap = next(f for f in findings if f["semantic"] == "warranty_minimum_gap")
    assert gap["requirement_id"] == "w" and gap["replacement"] is None and gap["expected"] == "1年"
    assert evaluate_generated_claims("质保期为1年，服务期限为2年。", rows, {}) == []
    assert evaluate_generated_claims("质保期不超过1年，服务期限为2年。", rows, {})


def test_complete_quarterly_payment_vector_and_malformed_three_event_schedule():
    good = "付款方式：第一季度支付15%，第二季度支付25%，第三季度支付25%，第四季度支付35%。"
    source = {"id": "r", "text": good}
    assert [e.number for e in payment_events(good)] == [1, 2, 3, 4]
    assert evaluate_generated_claims(good, [source], {}) == []
    assert evaluate_generated_claims("第一季度支付15%。", [source], {}) == []
    assert evaluate_generated_claims("第一期支付15%。", [source], {})[0]["status"] == "conflict"
    assert evaluate_generated_claims("第一季度支付25%。", [source], {})[0]["semantic"] == "payment_schedule"
    bad = "付款方式：第一期支付15%，第二期支付25%，第三期支付35%。"
    output, findings = _admit_generated_facts(bad, [source], {}, "")
    assert output == bad and len(findings) == 1
    failure = findings[0]
    assert failure["status"] == "conflict" and failure["replacement"] is None
    assert [e["percentage"] for e in failure["expected_events"]] == ["15", "25", "25", "35"]
    assert [e["percentage"] for e in failure["observed_events"]] == ["15", "25", "35"]
    state, project = _state(bad)
    checked = check_r30(state, project, {"requirements": {"r": {**source, "chapter_id": "c"}}})
    assert any(i["code"] == "PAYMENT_SCHEDULE_CONFLICT" and i["severity"] == "blocker" for i in checked.issues)


def test_payment_does_not_bind_other_quarter_metrics_or_accept_rejected_source():
    assert payment_events("第一季度可用率99%，第二季度可用率98%。") == []
    source = {"id":"r", "status":"rejected", "text":"付款方式：第一季度支付15%，第二季度支付25%，第三季度支付25%，第四季度支付35%。"}
    unresolved = evaluate_generated_claims("付款方式：第一期支付15%，第二期支付25%，第三期支付35%。", [source], {})
    assert unresolved[0]["status"] == "missing_evidence" and unresolved[0]["expected_events"] == []


def test_unauthorized_default_acceptance_and_bidder_hotline_not_granted_by_history():
    text = "培训逾期未验收视为默认通过。技术支持热线：400-123-4567。"
    findings = evaluate_generated_claims(text, [], {})
    assert {f["semantic"] for f in findings} == {"commercial_claim", "private_contact"}
    materials = EvidenceMaterials("确认条目", [{"source_tier": "own", "type": "history", "text": "技术支持热线：400-123-4567。"}])
    assert any(f["semantic"] == "private_contact" for f in evaluate_generated_claims(text, [], {}, materials))
    materials = EvidenceMaterials("确认条目", [{"source_tier": "own", "type": "company_profile", "text": "技术支持热线：400-123-4567。"}])
    assert not any(f["semantic"] == "private_contact" for f in evaluate_generated_claims(text, [], {}, materials))
    assert evaluate_generated_claims("我司采用自研运维支撑工具。", [], {})[0]["semantic"] == "private_capability"


def test_actual_http_check_blocks_wrong_payment_plan(client):
    flow = ProjectFlow(client).ready()
    chapter = next(c for c in flow.state()["chapters"] if c["volume"] == "technical")
    row = next(r for r in flow.state()["requirements"] if r["volume"] == "technical")
    source = "付款方式：第一季度支付15%，第二季度支付25%，第三季度支付25%，第四季度支付35%。"
    flow.write("/requirements/" + row["id"], {"text": source, "chapter_id": chapter["id"], "response": "满足。"}, "PATCH")
    flow.commit(chapter["id"], "付款方式：第一期支付15%，第二期支付25%，第三期支付35%。")
    check = flow.write("/checks", {"volume": "technical"})["check"]
    item = next(i for i in check["issues"] if i["code"] == "PAYMENT_SCHEDULE_CONFLICT")
    assert check["passed"] is False and item["severity"] == "blocker"
    flow.write(f"/checks/{check['id']}/issues/{item['id']}/release", {"reason": "不应放行"}, expected=409)


def test_r30_checks_bounded_numbers_in_table_value_cell_with_explicit_label():
    body = "| 指标 | 承诺值 |\n| --- | --- |\n| 系统时延 | ≤200ms |\n| 日志留存 | ≥180天 |"
    findings = evaluate_generated_claims(body, [], {})
    assert {f["semantic"] for f in findings} == {"latency", "retention"}
    assert all(f["sentence"].startswith("|") for f in findings)
    reference = "| 指标 | 工程参考值 |\n| --- | --- |\n| 查询超时参数 | 5秒 |"
    assert evaluate_generated_claims(reference, [], {}) == []


def test_repeated_correct_plans_are_not_combined_and_wrong_second_plan_is_occurrence_bound():
    good = "付款方式：第一季度支付15%，第二季度支付25%，第三季度支付25%，第四季度支付35%。"
    rows = [{"id": "r", "text": good}]
    repeated = good + "\n\n## 付款计划\n" + good
    assert evaluate_generated_claims(repeated, rows, {}) == []
    wrong = "付款方式：第一季度支付15%，第二季度支付25%，第三季度支付35%。"
    combined = repeated + "\n\n## 付款计划\n" + wrong
    issues = evaluate_generated_claims(combined, rows, {})
    assert len(issues) == 1 and issues[0]["semantic"] == "payment_schedule"
    assert issues[0]["span"][0] > len(repeated)


def test_payment_source_quote_in_deviation_column_does_not_become_draft_schedule():
    source = "付款方式：第一季度支付15%，第二季度支付25%，第三季度支付25%，第四季度支付35%。"
    response = "付款方式：第一季度支付15%，第二季度支付25%，第三季度支付35%。"
    body = "| 招标要求 | 投标响应 | 偏离说明 |\n| --- | --- | --- |\n| " + source + " | " + response + " | 无偏离 |"
    rows = [{"id": "r", "text": source}]
    findings = evaluate_generated_claims(body, rows, {"files": {"f": {"file_role": "tender", "pages": [source]}}})
    conflicts = [f for f in findings if f["semantic"] == "payment_schedule"]
    assert len(conflicts) == 1
    assert conflicts[0]["span"][0] >= body.index(response)

def test_verified_installment_source_does_not_force_quarterly_schedule_and_ambiguous_source_is_not_green():
    a = "付款方式：第一期支付20%，第二期支付30%，第三期支付50%。"
    b = "付款方式：第一期支付30%，第二期支付20%，第三期支付50%。"
    assert evaluate_generated_claims(a, [{"text": a}], {}) == []
    result = evaluate_generated_claims(a, [{"id": "r1", "text": a}, {"id": "r2", "text": b}], {})
    assert result[0]["status"] == "missing_evidence" and not result[0]["expected_events"]


def test_admission_placeholder_is_unresolved_not_r30_pass():
    state, project = _state("承诺的服务响应期限：[待商务确认：服务时限]。")
    result = check_r30(state, project, {"requirements": {"r": {"chapter_id":"c", "text": "提供故障响应服务"}}})
    assert not result.passed
    assert result.details["chapter_scans"][0]["pending_claims"] == 1
    assert any(issue["code"] == "CLAIM_CONFIRMATION_PENDING" and issue["severity"] == "blocker" for issue in result.issues)


@pytest.mark.parametrize("source", [
    "付款方式：第三季度支付100%。",
    "付款方式：第一季度支付40%，第二季度支付60%。",
    "付款方式：第一季度支付0%，第二季度支付100%。",
    "付款方式：第二季度支付40%，第四季度支付60%。",
    "付款方式：第一季度支付20%，第二季度支付30%，第三季度支付50%。",
    "付款方式：第一季度支付20%，第二季度支付30%，第三季度支付20%，第四季度支付30%。",
    "付款方式：第一期支付40%，第二期支付60%。",
])
def test_source_count_governs_complete_payment_schedule_r30_and_formal_artifact(source):
    from icg.domain.export_service import require_safe_artifact

    workflow = {"requirements": {"r": {"id": "r", "status": "confirmed", "chapter_id": "c", "text": source}}}
    assert evaluate_generated_claims(source, [], workflow) == []
    assert not require_safe_artifact(source, workflow, "", "c", formal=True)
    # Repeating one complete, source-verified plan in a new section does not
    # turn it into a duplicate or double-sized payment schedule.
    repeated = source + "\n## 付款计划复核\n" + source
    assert not require_safe_artifact(repeated, workflow, "", "c", formal=True)
    state, project = _state(source)
    checked = check_r30(state, project, workflow)
    assert checked.passed and checked.details["checked_chapters"] == 1
    assert not any(issue["code"] == "PAYMENT_SCHEDULE_CONFLICT" for issue in checked.issues)


@pytest.mark.parametrize("draft", [
    # A declared complete plan must include both source events.
    "付款方式：第一季度支付40%。",
    "付款条件：第一季度支付40%。",
    "结算方式：第一季度结算40%。",
    "付款方式：第一季度支付30%，第二季度支付70%。",
    # The same amounts are not authorization for other period labels or kinds.
    "付款方式：第二季度支付40%，第三季度支付60%。",
    "付款方式：第一期支付40%，第二期支付60%。",
    # A repeated/reversed event within a single plan cannot be split into two
    # independently supported partial claims to evade the formal artifact gate.
    "付款方式：第一季度支付40%，第一季度支付40%，第二季度支付60%。",
    "付款方式：第二季度支付60%，第一季度支付40%。",
    "第二季度支付60%，第一季度支付40%。",
    "付款方式：第一季度支付40%，第一季度支付40%。",
    "第一期支付40%。",
])
def test_short_source_payment_schedule_invalid_draft_remains_formally_blocked(draft):
    from icg.domain.domain import DomainError
    from icg.domain.export_service import require_safe_artifact

    source = "付款方式：第一季度支付40%，第二季度支付60%。"
    workflow = {"requirements": {"r": {"id": "r", "status": "confirmed", "chapter_id": "c", "text": source}}}
    findings = evaluate_generated_claims(draft, [], workflow)
    assert findings and findings[0]["semantic"] == "payment_schedule" and findings[0]["status"] == "conflict"
    with pytest.raises(DomainError) as err:
        require_safe_artifact(draft, workflow, "", "c", formal=True)
    assert err.value.details["reason"] == "PAYMENT_SCHEDULE_CONFLICT"
    assert len(err.value.details["items"][0]["expected_events"]) == 2


def test_short_payment_schedule_allows_supported_partial_but_blocks_conflicting_source():
    from icg.domain.domain import DomainError
    from icg.domain.export_service import require_safe_artifact

    source = "付款方式：第一季度支付40%，第二季度支付60%。"
    wf = {"requirements": {"r": {"id": "r", "status": "confirmed", "text": source}}}
    # Partial context must not be invented to require a full vector.
    assert not require_safe_artifact("第二季度支付60%。", wf, "", "c", formal=True)
    wf["requirements"]["other"] = {"id": "other", "status": "confirmed", "text": "第一季度支付30%。"}
    with pytest.raises(DomainError) as err:
        require_safe_artifact(source, wf, "", "c", formal=True)
    assert err.value.details["reason"] == "PAYMENT_SCHEDULE_CONFLICT"
    assert err.value.details["items"][0]["status"] == "missing_evidence"
    assert not err.value.details["items"][0]["expected_events"]

@pytest.mark.parametrize("extra", ["第三季度支付20%。", "第一期支付40%。"])
def test_complete_short_source_does_not_hide_an_extra_conflicting_authoritative_event(extra):
    from icg.domain.domain import DomainError
    from icg.domain.export_service import require_safe_artifact

    source = "付款方式：第一季度支付40%，第二季度支付60%。"
    wf = {"requirements": {
        "r": {"id": "r", "status": "confirmed", "text": source},
        "other": {"id": "other", "status": "confirmed", "text": extra},
    }}
    with pytest.raises(DomainError) as err:
        require_safe_artifact(source, wf, "", "c", formal=True)
    assert err.value.details["reason"] == "PAYMENT_SCHEDULE_CONFLICT"
    assert err.value.details["items"][0]["status"] == "missing_evidence"


@pytest.mark.parametrize("sign", ["-", "−", "－"])
def test_negative_payment_ratio_preserves_sign_and_cannot_authorize_source_or_draft(sign):
    from icg.domain.domain import DomainError
    from icg.domain.export_service import require_safe_artifact

    source = "付款方式：第二季度付款40%；第四季度付款60%。"
    negative = f"付款方式：第二季度付款{sign}40%；第四季度付款60%。"
    assert payment_events(negative)[0].percentage == -40
    wf = {"requirements": {"r": {"id": "r", "status": "confirmed", "text": source}}}
    with pytest.raises(DomainError) as err:
        require_safe_artifact(negative, wf, "", "c", formal=True)
    assert err.value.details["reason"] == "PAYMENT_SCHEDULE_CONFLICT"
    wf["requirements"]["r"]["text"] = negative
    with pytest.raises(DomainError) as err:
        require_safe_artifact(source, wf, "", "c", formal=True)
    assert err.value.details["items"][0]["status"] == "missing_evidence"
    partial = f"第二季度付款{sign}40%。"
    wf["requirements"]["r"]["text"] = partial
    with pytest.raises(DomainError):
        require_safe_artifact(partial, wf, "", "c", formal=True)


def test_duplicate_payment_rows_in_one_table_are_not_independent_complete_plans():
    from icg.domain.domain import DomainError
    from icg.domain.export_service import require_safe_artifact

    source = "付款方式：第三季度支付100%。"
    wf = {"requirements": {"r": {"id": "r", "status": "confirmed", "text": source}}}
    single = "| 付款节点 | 付款比例 |\n| --- | --- |\n| 第三季度 | 100% |"
    duplicate = single + "\n| 第三季度 | 100% |"
    assert len(payment_events(duplicate)) == 2
    assert not require_safe_artifact(single, wf, "", "c", formal=True)
    with pytest.raises(DomainError) as err:
        require_safe_artifact(duplicate, wf, "", "c", formal=True)
    assert err.value.details["reason"] == "PAYMENT_SCHEDULE_CONFLICT"
    assert len(err.value.details["items"][0]["observed_events"]) == 2
    # A genuinely separate section/table is not a double-sized single vector.
    assert not require_safe_artifact(single + "\n\n## 付款计划复核\n" + single, wf, "", "c", formal=True)
    duplicate_list = "付款计划：\n- 第三季度支付100%。\n- 第三季度支付100%。"
    duplicate_plain = "第三季度支付100%。\n第三季度支付100%。"
    duplicate_bare_table = "付款节点 | 付款比例\n--- | ---\n第三季度 | 100%\n第三季度 | 100%"
    for invalid in (duplicate_list, duplicate_plain, duplicate_bare_table):
        assert len(payment_events(invalid)) == 2
        with pytest.raises(DomainError):
            require_safe_artifact(invalid, wf, "", "c", formal=True)


def test_inline_payment_reference_is_not_a_complete_plan_boundary():
    from icg.domain.domain import DomainError
    from icg.domain.export_service import require_safe_artifact

    source = "付款方式：第一季度支付25%，第二季度支付75%。"
    wf = {"requirements": {"r": {"id": "r", "status": "confirmed", "text": source}}}
    inline = "付款方式：第一季度支付25%，按合同付款条件在第二季度支付75%。"
    assert not require_safe_artifact(inline, wf, "", "c", formal=True)
    assert not require_safe_artifact("根据合同付款方式，第二季度支付75%。", wf, "", "c", formal=True)
    assert not require_safe_artifact("### 3.2 根据合同付款条件处理\n第二季度支付75%。", wf, "", "c", formal=True)
    # Inline mention does not exempt an actually unsupported amount.
    with pytest.raises(DomainError):
        require_safe_artifact("根据合同付款方式，第二季度支付60%。", wf, "", "c", formal=True)
    for declared in ("付款条件：第二季度支付75%。", "## 付款条件\n第二季度支付75%。",
                     "付款计划\n第二季度支付75%。", "## 2.1 合同付款方式\n第二季度支付75%。",
                     "2.1 付款计划\n第二季度支付75%。"):
        with pytest.raises(DomainError) as err:
            require_safe_artifact(declared, wf, "", "c", formal=True)
        assert err.value.details["reason"] == "PAYMENT_SCHEDULE_CONFLICT"


def test_ascii_spaced_payment_separator_does_not_change_explicit_negative_ratio():
    from icg.domain.domain import DomainError
    from icg.domain.export_service import require_safe_artifact

    source = "付款方式：第一季度支付25%，第二季度支付75%。"
    separated = "付款方式：第一季度 - 25%；第二季度 - 75%。"
    wf = {"requirements": {"r": {"id": "r", "status": "confirmed", "text": source}}}
    assert [event.percentage for event in payment_events(separated)] == [25, 75]
    assert not require_safe_artifact(separated, wf, "", "c", formal=True)
    wf["requirements"]["r"]["text"] = separated
    assert not require_safe_artifact(source, wf, "", "c", formal=True)
    for negative in ("第一季度 -25%", "第一季度- 25%", "第一季度 − 25%",
                     "第一季度 －25%", "第一季度付款 - 25%"):
        draft = "付款方式：" + negative + "；第二季度75%。"
        assert payment_events(draft)[0].percentage == -25
        with pytest.raises(DomainError) as err:
            require_safe_artifact(draft, wf, "", "c", formal=True)
        assert err.value.details["reason"] == "PAYMENT_SCHEDULE_CONFLICT"


def test_quarterly_settlement_quality_measure_is_not_monetary_payment():
    from icg.domain.export_service import require_safe_artifact

    metric = "第一季度结算准确率达到99.9%。"
    assert not payment_events(metric)
    for nonmonetary in ("第一季度结算率达到99.9%。", "第一季度结算准确度99.9%。",
                       "第一季度结算及时率99.9%。", "第一季度结算差错率0.1%。"):
        assert not payment_events(nonmonetary)
    wf = {"requirements": {"r": {"id": "r", "status": "confirmed", "text": metric}}}
    assert not any(f["semantic"] == "payment_schedule" for f in evaluate_generated_claims(metric, [], wf))
    assert not require_safe_artifact(metric, wf, "", "c", formal=True)
    money = "结算方式：第一季度结算合同价款25%，第二季度结算合同价款75%。"
    wf["requirements"]["r"]["text"] = money
    assert [event.percentage for event in payment_events(money)] == [25, 75]
    assert not require_safe_artifact(money, wf, "", "c", formal=True)
    assert not require_safe_artifact("第一季度合同款结算率25%。", wf, "", "c", formal=True)
    assert not require_safe_artifact("第二季度结算金额为75%。", wf, "", "c", formal=True)
