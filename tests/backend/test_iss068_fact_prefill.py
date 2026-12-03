# 为什么有这个文件：锁定 ISSUE-068 事实表技术栈/SLA/服务模式预填与越界技术栈核验。
import sys
sys.path.insert(0, __file__.replace("tests\backend\test_iss068_fact_prefill.py", "backend\bid-core").replace("tests/backend/test_iss068_fact_prefill.py", "backend/bid-core"))

from icg.domain.technical_fact_prefill import extract_service_profile, extract_tech_stack, find_stack_terms
from icg.domain.technical_fact_sheet import build_global_fact_sheet, prompt_fact_sheet_json
from icg.domain.technical_model_extract import absorb_model_facts
from icg.domain.technical_verifier import verify_sections

TEXT = "部署64位的AIX7.1操作系统+WebSphere8.5+DB210.1+Redis2.8.17 / CentOS7.6+Oracle11G。乙方须派驻2名工程师驻场（未要求驻场的标段不含本条）。提供7×24小时远程技术支持。一级故障2小时内到达现场。"

def workflow():
    return {"files": {"f": {"file_role": "tender", "pages": [TEXT]}}, "technical_facts": {}, "technical_promises": {}}


def test_stack_prefill_normalizes_glued_product_versions():
    assert extract_tech_stack(workflow()) == ["AIX 7.1", "WebSphere 8.5", "DB2 10.1", "Redis 2.8.17", "CentOS 7.6", "Oracle 11g"]


def test_placeholder_does_not_lock_out_real_sla_and_manual_value_wins():
    wf = workflow()
    absorb_model_facts(wf, {"sla": "无明确故障响应或到场时限原文"})
    absorb_model_facts(wf, {"sla": "一级故障2小时内到达现场"})
    assert wf["technical_facts"]["响应时限"] == "一级故障2小时内到达现场"
    absorb_model_facts(wf, {"period": "未明确服务期"})
    absorb_model_facts(wf, {"period": "服务期3年"})
    assert wf["technical_facts"]["服务期"] == "服务期3年"
    wf["global_fact_sheet"] = {"sla_response": "人工确认30分钟响应"}
    sheet = build_global_fact_sheet(None, "p", wf)
    assert sheet["sla_response"] == "人工确认30分钟响应"


def test_conditional_on_site_template_is_skipped_and_audited():
    wf = workflow()
    profile = extract_service_profile(wf)
    assert profile["sla_response"] == "一级故障2小时内到达现场。"
    assert "7×24小时远程技术支持" in profile["service_mode_snippets"]
    assert "未要求驻场" not in profile["service_mode_snippets"]
    assert any("未要求驻场" in item for item in wf["fact_prefill_audit"]["skipped_conditional"])
    sheet = build_global_fact_sheet(None, "p", wf)
    assert "AIX 7.1" in sheet["tech_route"] and "Oracle 11g" in sheet["tech_route"]
    assert sheet["sla_response"] == "一级故障2小时内到达现场。"
    assert "7×24小时远程技术支持" in sheet["on_site_staff"]
    assert "未要求驻场" not in sheet["on_site_staff"]
    wf["global_fact_sheet_snapshot"] = {"sla_response": "无明确故障响应或到场时限原文", "tech_route": "", "on_site_staff": ""}
    prompt = prompt_fact_sheet_json(wf)
    assert prompt["sla_response"] == "一级故障2小时内到达现场。"
    assert "AIX 7.1" in prompt["tech_route"]


def test_verifier_warns_only_out_of_scope_stack():
    wf = workflow()
    result = verify_sections(wf, [{"key": "s1", "title": "运维", "body": "本标AIX 7.1平台由我司运维，另行使用MySQL 5.7同步。", "rows": []}])
    warnings = result["sections"]["s1"]
    assert any("MySQL 5.7" in item and "未登记技术栈" in item for item in warnings)
    assert not any("AIX" in item and "未登记技术栈" in item for item in warnings)


def test_dmz_is_not_detected_as_dameng_but_glued_versions_still_work():
    assert not any(token.startswith("达梦") for token in find_stack_terms("运维访问通过 DMZ 隔离区"))
    assert "达梦 8" in find_stack_terms("数据库采用DM8")
    assert "DB2 10.1" in find_stack_terms("DB210.1")
    assert "Oracle 11g" in find_stack_terms("Oracle11G")


def test_legacy_placeholder_auto_sla_does_not_block_real_prefill_or_snapshot_fallback():
    wf = {"files": {"f": {"file_role": "tender", "pages": ["发生故障后30分钟内响应。"]}}, "technical_facts": {"响应时限": "无明确故障响应原文"}, "technical_promises": {}}
    sheet = build_global_fact_sheet(None, "p", wf)
    assert sheet["sla_response"] == "发生故障后30分钟内响应。"
    wf["global_fact_sheet_snapshot"] = {"sla_response": "无明确故障响应原文"}
    prompt = prompt_fact_sheet_json(wf)
    assert prompt["sla_response"] == "发生故障后30分钟内响应。"


def test_oracle_glued_version_suffixes_prefill_and_verify_without_oraclelinux_false_positive():
    positive = "数据库采用Oracle19c、Oracle 12c与Oracle11G，不使用OracleLinux作为数据库产品。"
    tokens = find_stack_terms(positive)
    assert "Oracle 19c" in tokens
    assert "Oracle 12c" in tokens
    assert "Oracle 11g" in tokens
    assert "Oracle" not in tokens
    wf = {"files": {"f": {"file_role": "tender", "pages": ["数据库采用Oracle19c。"]}}, "technical_facts": {}, "technical_promises": {}}
    sheet = build_global_fact_sheet(None, "p", wf)
    assert "Oracle 19c" in sheet["tech_route"]
    result = verify_sections(wf, [{"key": "s1", "title": "数据库运维", "body": "Oracle19c数据库按招标要求巡检。", "rows": []}])
    assert not any("Oracle 19c" in item and "未登记技术栈" in item for item in result["sections"]["s1"])
    unregistered = verify_sections({"files": {}}, [{"key": "s2", "title": "数据库运维", "body": "Oracle19c数据库按招标要求巡检。", "rows": []}])
    assert any("Oracle 19c" in item and "未登记技术栈" in item for item in unregistered["sections"]["s2"])
    spaced = find_stack_terms("Oracle 19c Oracle12c OracleLinux")
    assert "Oracle 19c" in spaced and "Oracle 12c" in spaced
    assert not any(token == "Oracle" for token in spaced)


def test_letter_version_suffix_is_product_specific_and_must_touch_digits():
    assert find_stack_terms("PostgreSQL 16 I/O") == ["PostgreSQL 16"]
    assert find_stack_terms("MySQL 8 C++ Connector") == ["MySQL 8"]
    assert find_stack_terms("Oracle 19 I/O") == ["Oracle 19"]
    assert "Oracle 19c" in find_stack_terms("Oracle19c Oracle 19c")
    assert "Oracle 11g" in find_stack_terms("Oracle11G")
    assert not find_stack_terms("DMZ")
    assert not find_stack_terms("OracleLinux")
