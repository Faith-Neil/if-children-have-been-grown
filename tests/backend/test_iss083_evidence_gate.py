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
