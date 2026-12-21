# ISSUE-083 PR-2 §5.1/S12：period_type 语义角色分离 + 跨行业短语级误判修正（合成数据）。
from icg.domain.industry_profile import foreign_domain_terms
from icg.domain.technical_fact_prefill import extract_service_profile
from icg.domain.technical_fact_sheet import classify_period_role
from icg.domain.technical_verifier import _period_fact_conflicts


def test_classify_period_role_separates_roles():
    assert classify_period_role("提供 3 个月延保服务") == "warranty_extension"
    assert classify_period_role("两个月内制定应急预案") == "plan_deadline"
    assert classify_period_role("服务期限 3 年") == "service_period"
    assert classify_period_role("质保期 1 年") == "warranty_period"
    assert classify_period_role("5 天内完成交付") in ("delivery_deadline", "plan_deadline")


def test_extract_service_profile_tags_period_facts():
    wf = {"files": {"f": {"file_role": "tender", "pages": [{"text":
        "服务期限 3 年。质保期 1 年。项目验收后提供 3 个月延保。两个月内制定应急预案。"}]}}}
    profile = extract_service_profile(wf)
    roles = {item["period_type"] for item in profile.get("period_facts") or []}
    assert "warranty_extension" in roles
    assert "plan_deadline" in roles


def test_extension_and_plan_deadline_not_service_period_conflict():
    sheet = {"service_period": {"value": "服务期限 3 年"}}
    body = "我公司提供 3 个月延保服务，并在两个月内制定应急预案。服务期限按招标要求执行 3 年。"
    conflicts = _period_fact_conflicts(body, sheet)
    assert not conflicts


def test_generic_it_spare_parts_not_foreign_domain():
    # IT 运维「备件库存」覆盖零售词「库存」——跨行业不误报（E5 修正）。
    profile = {"industry": "it_ops", "corpus": ""}
    terms = foreign_domain_terms("建立备件库存与耗材台账，按工单调度巡检备件。", profile)
    assert "库存" not in terms
    assert "备件库存" not in terms
