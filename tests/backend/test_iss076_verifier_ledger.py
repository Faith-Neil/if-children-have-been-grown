from icg.domain.technical_response_distill import effective_response_type
from icg.domain.technical_verifier import _tender_clause_texts, effective_verify_warnings, refresh_verification, verify_sections
from icg.domain.technical_volume import build_volume_writing_ledger, volume_ledger_prompt


def test_tender_clause_index_scans_pages_and_nested_refs():
    workflow = {"files": {"f": {"file_role": "tender", "pages": [{"text": "6.7 保密要求\n6.7.1 不得泄露\n6.8 巡检要求"}]}}}
    clauses = _tender_clause_texts(workflow)
    assert "6.7" in clauses and "6.7.1" in clauses and "6.8" in clauses
    result = verify_sections(workflow, [{"key": "s", "body": "按招标文件第6.7条执行保密管理。"}])
    assert not result["sections"]["s"]


def test_refresh_and_effective_verify_warnings_shape():
    workflow = {"requirements": {}, "response_tasks": {"t1": {"task_id": "t1"}}}
    outline = {"headings": [{"number": "1.1", "title": "服务响应", "task_id": "t1"}]}
    content = "1.1 服务响应\n一级故障15分钟内响应。"
    refreshed = refresh_verification(workflow, content, outline)
    assert set(refreshed) >= {"summary", "sections"}
    assert workflow["response_tasks"]["t1"]["verify_body_hash"]
    assert effective_verify_warnings(workflow, content, outline)["t1"] == []


def test_ledger_new_keys_and_groups():
    workflow = {"global_fact_sheet": {"sla_response": "一级故障30分钟内响应", "on_site_staff": "驻场2人", "scoring_decisions": {"巡检": "每月1次巡检", "备份": "每周1次备份", "演练": "每季度1次演练"}}}
    ledger = build_volume_writing_ledger(workflow)
    baseline = ledger["baseline"]
    for key in ("total_team_size", "onsite_staff_count", "inspection_cadence", "backup_policy", "drill_cadence"):
        assert key in baseline
    prompt = volume_ledger_prompt({"volume_writing_ledger": ledger})
    assert "招标硬承诺" in prompt


def test_response_type_exceed_only_when_strictly_better():
    row = {"text": "一级故障30分钟内响应"}
    task = {"task_id": "t1"}
    assert effective_response_type(dict(row), task, "一级故障15分钟内响应，安排专人受理。") == "exceed"
    assert effective_response_type(dict(row), task, "一级故障30分钟内响应，安排专人受理。") == "comply"
