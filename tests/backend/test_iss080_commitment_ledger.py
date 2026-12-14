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
    assert item["owner_chapter_id"]=="c1"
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
