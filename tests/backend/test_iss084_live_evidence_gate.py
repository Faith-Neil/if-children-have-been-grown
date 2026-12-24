# 为什么有这个文件：回归三行业真机终验暴露的 Evidence Gate SLA 误判。
# 它解决什么问题：合规的分级 SLA 与响应阶段承诺必须放行，真实弱承诺与 T3 越权措辞仍硬阻断。

from icg.domain.commitment_ledger import entries_from_workflow
from icg.domain.evidence_gate import legal_t3_hits, sla_baseline_slots, sla_deviation_hits
from icg.domain.metric_slots import sla_slots


def _frozen_sla_workflow(text, row_text=None):
    row = {
        "id": "req-sla", "technical_clause": True, "text": row_text or text, "extracted_summary": row_text or text,
        "status": "confirmed", "source": {"file_id": "f", "page": 1, "quote": text},
    }
    workflow = {
        "requirements": {"req-sla": row}, "files": {}, "facts": {}, "response_tasks": {},
        "technical_outline": {}, "global_fact_sheet": {},
    }
    entries = entries_from_workflow(workflow)
    workflow["technical_facts"] = {"commitment_ledger": {"entries": entries, "version": 1}}
    return workflow, entries


def test_frozen_sla_keeps_severity_context_and_allows_compliant_major_arrival():
    source = "一级故障：电话支持，接到通知后40分钟内到达现场。二级故障：2小时内到达现场。"
    workflow, entries = _frozen_sla_workflow(source, row_text="接到通知后40分钟内到达现场。2小时内到达现场。")

    slots = entries[0].get("metric_slots") or []
    assert {(item["dimension"], item["severity"], item["value"]["low"]) for item in slots} == {
        ("arrival", "critical", 40.0), ("arrival", "major", 120.0),
    }
    assert sla_deviation_hits("二级故障2小时内到达现场。", workflow=workflow) == []
    # 同一基线下真正弱于一级故障 40 分钟到场的承诺仍必须拦截。
    assert sla_deviation_hits("一级故障2小时内到达现场。", workflow=workflow)


def test_legacy_frozen_entry_rereads_source_quote_severity():
    full = "一级故障：电话支持，接到通知后40分钟内到达现场。二级故障：2小时内到达现场。"
    workflow = {
        "files": {},
        "technical_facts": {"commitment_ledger": {"entries": [{
            "commitment_key": "sla.arrival", "tier": "T0",
            "frozen_value": "接到通知后40分钟内到达现场",
            "tender_baseline": {"value": "接到通知后40分钟内到达现场", "quote": full},
        }], "version": 1}},
    }
    assert sla_deviation_hits("二级故障2小时内到达现场。", workflow=workflow) == []
    assert sla_deviation_hits("一级故障2小时内到达现场。", workflow=workflow)


def test_legacy_entry_rehydrates_severity_from_live_requirement_row():
    full = "一级故障：电话支持，接到通知后40分钟内到达现场。二级故障：2小时内到达现场。"
    workflow = {
        "files": {},
        "requirements": {"req-legacy": {
            "id": "req-legacy", "technical_clause": True, "text": full,
            "source": {"quote": "接到通知后40分钟内到达现场"},
        }},
        "technical_facts": {"commitment_ledger": {"entries": [{
            "commitment_key": "technical_spec.synthetic", "tier": "T0",
            "frozen_value": "接到通知后40分钟内到达现场",
            "tender_baseline": {"value": "接到通知后40分钟内到达现场", "quote": "接到通知后40分钟内到达现场"},
            "source_requirement_ids": ["req-legacy"],
        }], "version": 1}},
    }
    assert sla_deviation_hits("二级故障2小时内到达现场。", workflow=workflow) == []
    assert sla_deviation_hits("一级故障2小时内到达现场。", workflow=workflow)


def test_solution_response_phase_is_not_recovery_and_compliant_recovery_passes():
    workflow = {
        "files": {"f": {"file_role": "tender", "pages": [{"text": "30分钟内提供解决方案。"}]}},
        "technical_facts": {"commitment_ledger": {"entries": [], "version": 1}},
    }
    baseline = sla_baseline_slots(workflow)
    assert not any(slot.dimension == "recovery" and slot.value.low == 30 for slot in baseline)
    explicit = sla_slots("30分钟内响应并提供解决方案。")
    assert any(slot.dimension == "response" and slot.value.low == 30 for slot in explicit)
    assert not any(slot.dimension == "recovery" for slot in explicit)
    body = "1小时内临时恢复，4小时内完成根因分析，24小时内修复。"
    assert sla_deviation_hits(body, workflow=workflow) == []


def test_table_pipe_is_hard_cell_boundary_but_severity_still_inherits_in_row():
    slots = sla_slots("| 一级故障 | 电话响应 | 15分钟 | 40分钟内到达现场 |")
    assert not any(slot.dimension == "response" for slot in slots)
    assert any(slot.dimension == "arrival" and slot.severity == "critical" and slot.value.low == 40 for slot in slots)

    workflow = {
        "files": {"f": {"file_role": "tender", "pages": [
            {"text": "| 一级故障 | 电话响应 | 15分钟 | 40分钟内到达现场 |"},
        ]}},
        "technical_facts": {"commitment_ledger": {"entries": [], "version": 1}},
    }
    assert sla_deviation_hits("一级故障40分钟内到达现场。", workflow=workflow) == []


def test_real_weak_response_and_t3_rewrite_still_blocked():
    workflow = {
        "files": {"f": {"file_role": "tender", "pages": [{"text": "15分钟内电话响应。"}]}},
        "technical_facts": {"commitment_ledger": {"entries": [], "version": 1}},
    }
    weak = sla_deviation_hits("40分钟内电话响应。", workflow=workflow)
    assert weak and weak[0]["category"] == "sla_deviation"
    assert legal_t3_hits("本承诺不可撤销。")
