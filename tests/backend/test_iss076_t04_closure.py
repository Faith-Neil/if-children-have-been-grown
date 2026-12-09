from pathlib import Path

from icg.domain.technical_fact_prefill import extract_service_profile
from icg.domain.technical_fact_sheet import build_global_fact_sheet
from icg.domain.technical_verifier import effective_verify_warnings, refresh_verification, verify_sections


class _State:
    projects = {}


def _workflow_with_pages(text: str) -> dict:
    return {"files": {"f": {"file_role": "tender", "pages": [{"text": text}]}}}


def test_extract_service_profile_collects_all_sla_sentences_and_slots():
    workflow = _workflow_with_pages(
        "严重故障2小时内到场。一般故障4小时内恢复。接到报修30分钟内响应。"
    )
    profile = extract_service_profile(workflow)
    assert len(profile["sla_sentences"]) == 3
    sheet = build_global_fact_sheet(_State(), "p", workflow)
    slots = {(item["dimension"], item["severity"]) for item in sheet["sla_slots"]}
    assert ("arrival", "critical") in slots
    assert ("recovery", "minor") in slots
    assert ("response", "general") in slots


def test_service_period_and_warranty_exact_vs_lower_bound_semantics():
    workflow = {"global_fact_sheet_snapshot": {"service_period": "服务期限12个月", "warranty_period": "质保期1年"}}
    clean = verify_sections(workflow, [{"key": "s", "body": "服务期限不少于12个月，质保期不少于1年。"}])
    assert clean["sections"]["s"] == []
    exact = verify_sections(workflow, [{"key": "s", "body": "服务期限12个月，质保期1年。"}])
    assert exact["sections"]["s"] == []
    changed = verify_sections(workflow, [{"key": "s", "body": "服务期限24个月。"}])
    assert any("服务期限" in item and "24" in item for item in changed["sections"]["s"])


def test_consistent_stricter_sla_does_not_spam_internal_target():
    workflow = {"global_fact_sheet_snapshot": {"sla_response": "二级故障2小时到场，三级故障15分钟电话响应"}}
    result = verify_sections(workflow, [
        {"key": "a", "body": "二级故障1小时内到场，三级故障15分钟内电话响应。"},
        {"key": "b", "body": "二级故障1小时内到场，三级故障15分钟内电话响应。"},
    ])
    assert not any("内部响应目标" in item for values in result["sections"].values() for item in values)
    mixed = verify_sections(workflow, [{"key": "a", "body": "二级故障1小时内到场，三级故障60分钟内电话响应。"}])
    assert any("内部响应目标" in item and "二级故障到场" in item for item in mixed["sections"]["a"])


def test_effective_verify_warnings_lazy_refresh_and_dismissed_filter():
    workflow = {
        "files": {"f": {"file_role": "tender", "pages": [{"text": "6.7 保密要求"}]}},
        "requirements": {},
        "response_tasks": {"t1": {"task_id": "t1"}},
    }
    outline = {"headings": [{"number": "1.1", "title": "保密管理", "task_id": "t1"}]}
    stale_content = "1.1 保密管理\n按招标文件第9.9条执行。"
    refresh_verification(workflow, stale_content, outline)
    warning = "疑似虚构条款引用：招标文件9.9条在招标原文中不存在"
    assert warning in effective_verify_warnings(workflow, stale_content, outline)["t1"]
    edited_content = "1.1 保密管理\n按招标文件第6.7条执行保密管理。"
    assert warning not in effective_verify_warnings(workflow, edited_content, outline)["t1"]
    workflow["response_tasks"]["t1"]["dismissed_warnings"] = [warning]
    assert effective_verify_warnings(workflow, stale_content, outline)["t1"] == []
    source = Path("backend/bid-core/icg/domain/generation_orchestrator.py").read_text(encoding="utf-8")
    assert "effective_verify_warnings" in source


def test_cadence_cross_section_conflict():
    result = verify_sections({}, [
        {"key": "a", "body": "每季度组织一次应急演练。"},
        {"key": "b", "body": "每月组织一次应急演练。"},
    ])
    assert any("演练频次" in item for item in result["sections"]["a"])
