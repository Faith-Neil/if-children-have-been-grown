import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'backend' / 'bid-core'))
from icg.domain.commitment_ledger import entries_from_workflow, freeze_commitment_ledger, ledger_entries, partition_for_section
from icg.domain.technical_fact_sheet import prompt_fact_sheet_json
from icg.domain.technical_volume import build_volume_blueprints


def row(rid, text, **kw):
    data={"id":rid,"technical_clause":True,"text":text,"extracted_summary":text,"status":"confirmed","source":{"page":3,"quote":text}}
    data.update(kw); return data


def test_it_ops_sla_freezes_comply_and_projects_to_fact_sheet():
    wf={"requirements":{"r1":row("r1","核心系统故障响应时间不得超过30分钟")},"response_tasks":{"t1":{"task_id":"t1","requirement_ids":["r1"],"chapter_id":"c1"}},"technical_facts":{}}
    ledger=freeze_commitment_ledger(wf, now=1)
    item=ledger["entries"][0]
    assert item["commitment_key"]=="sla.response"
    assert item["category"]=="sla" and item["stance"]=="comply" and item["evidence_status"]=="tender_only"
    assert item["owner_chapter_id"]=="t1"  # ISSUE-082：归属落到实际生成节（叶子任务），不再堆父级章 ID
    wf["global_fact_sheet_snapshot"]={"commitment_ledger":ledger}
    assert prompt_fact_sheet_json(wf)["commitment_ledger"]["entries"][0]["commitment_key"]=="sla.response"


def test_history_backed_strictly_better_sla_may_freeze_exceed():
    wf={"requirements":{"r1":row("r1","故障响应时间不得超过30分钟",history_quote="我方承诺故障响应时间15分钟内",response_type="exceed")},"response_tasks":{},"technical_facts":{}}
    item=entries_from_workflow(wf)[0]
    assert item["stance"]=="exceed" and item["evidence_status"]=="history_backed"
    assert item["frozen_value"]!=item["tender_baseline"]["value"]


def test_private_personnel_case_facts_become_missing_evidence_not_deviate():
    wf={"requirements":{"r1":row("r1","提供拟派项目经理姓名、履历及类似项目业绩合同证明")},"response_tasks":{},"technical_facts":{}}
    item=entries_from_workflow(wf)[0]
    assert item["category"]=="qualification_or_case"
    assert item["stance"]=="missing_evidence" and item["evidence_status"]=="missing_evidence"
    assert item["stance"]!="deviate"


def test_manual_fact_sheet_values_win_on_refreeze():
    wf={"requirements":{"r1":row("r1","故障响应时间不得超过30分钟")},"response_tasks":{},"technical_facts":{},"global_fact_sheet_snapshot":{"sla_response":"15分钟"}}
    item=freeze_commitment_ledger(wf, now=2)["entries"][0]
    assert item["frozen_value"]=="15分钟" and item["evidence_status"]=="company_profile"


def test_blueprint_owned_and_referenced_commitments_are_bound():
    entries=[
      {"commitment_key":"sla.response","owner_chapter_id":"t1","source_requirement_ids":["r1"]},
      {"commitment_key":"warranty.period","owner_chapter_id":"t2","source_requirement_ids":["r2"]},
    ]
    leaves=[{"task_id":"t1","number":"1.1","title":"应急服务"}]
    cards=build_volume_blueprints(leaves,{}, {"t1":{"task_id":"t1","requirement_ids":[],"response_points":[]}}, entries)
    card=cards["t1"]
    assert [x["commitment_key"] for x in card["owned_commitments"]]==["sla.response"]
    assert [x["commitment_key"] for x in card["referenced_commitments"]]==["warranty.period"]


def test_prompt_fact_sheet_reads_live_ledger_after_manual_refreeze():
    """目录确认后人工改 30→15 分钟：Prompt 标量与账本都必须是最新 15 分钟。"""
    from types import SimpleNamespace
    from icg.domain.technical_fact_sheet import freeze_global_fact_sheet, update_global_fact_sheet

    wf = {
        "requirements": {"r1": row("r1", "故障响应时间不得超过30分钟")},
        "response_tasks": {},
        "technical_facts": {},
        "global_fact_sheet": {},
    }
    state = SimpleNamespace(projects={}, library={})
    freeze_commitment_ledger(wf, now=1)
    freeze_global_fact_sheet(state, "p1", wf, now=1)
    assert prompt_fact_sheet_json(wf, state=state, project_id="p1")["commitment_ledger"]["entries"][0]["frozen_value"].find("30分钟") >= 0

    update_global_fact_sheet(state, "p1", wf, {"sla_response": "15分钟"})
    freeze_commitment_ledger(wf)
    prompt = prompt_fact_sheet_json(wf, state=state, project_id="p1")
    entry = prompt["commitment_ledger"]["entries"][0]
    assert prompt["sla_response"] == "15分钟"
    assert entry["frozen_value"] == "15分钟"
    assert "30分钟" not in str(entry["frozen_value"])
    # 30 分钟仍可作为 tender_baseline 招标原文证据保留，但不得再是冻结承诺值。
    assert entry["tender_baseline"]["value"].find("30分钟") >= 0


def _distill_workflow(requirement_text="故障响应时间不得超过30分钟", **row_kw):
    wf = {
        "requirements": {"r1": row("r1", requirement_text, **row_kw)},
        "response_tasks": {"t1": {"task_id": "t1", "requirement_ids": ["r1"], "chapter_id": "c1"}},
        "technical_outline": {"headings": [{"number": "1", "title": "应急服务", "task_id": "t1", "requirement_ids": ["r1"]}]},
        "technical_facts": {},
    }
    return wf


def _refresh_value(wf, body):
    from icg.domain.technical_response_distill import refresh_distilled_types
    content = "1 应急服务\n" + body + "\n"
    refresh_distilled_types(wf, content)
    return (wf["response_tasks"]["t1"].get("distilled_response_types") or {}).get("r1")


def test_distill_weaker_than_frozen_ledger_stays_pending_not_comply():
    wf = _distill_workflow()
    freeze_commitment_ledger(wf, now=1)
    assert _refresh_value(wf, "发生故障后60分钟内响应并处理。") == "pending_review"


def test_distill_matching_frozen_ledger_value_becomes_comply():
    wf = _distill_workflow()
    freeze_commitment_ledger(wf, now=1)
    assert _refresh_value(wf, "发生故障后30分钟内响应并处理。") == "comply"


def test_distill_missing_evidence_ledger_stays_pending():
    wf = _distill_workflow("提供拟派项目经理姓名、履历及类似项目业绩合同证明")
    freeze_commitment_ledger(wf, now=1)
    assert _refresh_value(wf, "拟派项目经理具备类似项目经验。") == "pending_review"


def test_distill_exceed_stance_requires_frozen_value_not_looser_body():
    wf = _distill_workflow(history_quote="我方承诺故障响应时间15分钟内")
    freeze_commitment_ledger(wf, now=1)
    assert ledger_entries(wf)[0]["stance"] == "exceed"
    assert _refresh_value(wf, "发生故障后30分钟内响应并处理。") == "pending_review"
    assert _refresh_value(wf, "发生故障后15分钟内响应并处理。") == "exceed"


def test_coverage_projection_invalidates_when_ledger_version_changes():
    from icg.domain.technical_response_distill import coverage_response_type, refresh_distilled_types
    wf = _distill_workflow()
    freeze_commitment_ledger(wf, now=1)
    content = "1 应急服务\n发生故障后30分钟内响应并处理。\n"
    refresh_distilled_types(wf, content)
    task = wf["response_tasks"]["t1"]
    assert task["distilled_response_types"]["r1"] == "comply"
    ledger = wf["technical_facts"]["commitment_ledger"]
    ledger["entries"][0]["frozen_value"] = "15分钟"
    ledger["version"] += 1
    value = coverage_response_type(wf["requirements"]["r1"], task, content, wf["technical_outline"], wf)
    assert value == "pending_review"


def test_distill_non_sla_quantified_commitments_use_frozen_thresholds():
    cases = [
        ("每月至少开展1次备份", "每月开展1次备份并留存记录。", "每季度开展1次备份。"),
        ("质保期不少于1年", "提供1年质保服务，服务期3年。", "提供6个月质保服务。"),
    ]
    for requirement, compliant, weaker in cases:
        wf = _distill_workflow(requirement)
        freeze_commitment_ledger(wf, now=1)
        assert _refresh_value(wf, compliant) == "comply", requirement
        wf = _distill_workflow(requirement)
        freeze_commitment_ledger(wf, now=1)
        assert _refresh_value(wf, weaker) in {"pending_review", None}, requirement


def test_distill_rejects_reverse_direction_interval_commitment():
    wf = _distill_workflow("系统恢复时间不得超过2小时")
    freeze_commitment_ledger(wf, now=1)
    assert _refresh_value(wf, "系统的恢复服务需至少2小时。") == "pending_review"
    assert _refresh_value(wf, "系统恢复时间不超过1.5小时。") == "comply"


def test_distill_does_not_borrow_time_from_adjacent_triage_action():
    wf = _distill_workflow("系统恢复时限不得超过2小时")
    freeze_commitment_ledger(wf, now=1)
    assert _refresh_value(wf, "系统的恢复预计耗时4小时。1小时内开始排查。") == "pending_review"