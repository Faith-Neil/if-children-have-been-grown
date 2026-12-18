import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'backend' / 'bid-core'))

from icg.domain.industry_profile import foreign_domain_terms
from icg.domain.parse_decisions import reconcile_merge_metadata
from icg.domain.technical_constraint_check import _l0_lines, evaluate_volume
from icg.domain.technical_response_distill import effective_response_type


# ---- constraint_check 只审技术红线 ----

def test_non_tech_l0_lines_excluded_from_catalog():
    workflow = {"technical_sidecars": {"rejection_lines": [
        "投标人少于3家的，应当重新招标",
        "投标人被列入经营异常名录或重大税收违法案件当事人名单的，否决其投标",
        "评标委员会应当对投标文件进行初步评审",
        "3.1.2 投标人有以下情形之一的，应当否决其投标：",
        "未实质响应招标文件技术要求中标注★的条款，否决其投标",
    ]}}
    lines = _l0_lines(workflow)
    assert any("★" in line or "技术要求" in line for line in lines)
    assert not any("经营异常" in line or "初步评审" in line or "少于3家" in line for line in lines)
    assert not any(line.endswith("：") for line in lines)


def test_evaluate_ignores_fragment_leadins():
    workflow = {"technical_sidecars": {"rejection_lines": [
        "投标人有以下情形之一的，应当否决其投标：",
    ]}}
    result = evaluate_volume(workflow, [{"key": "s1", "title": "巡检", "body": "每季度巡检一次。"}])
    assert result["status"] == "passed"


def test_mixed_business_tech_redline_stays_in_l0():
    line = "投标人须在接到故障通知后30分钟内恢复服务，合同总金额不变，否则否决投标"
    workflow = {"technical_sidecars": {"rejection_lines": [line]}}
    lines = _l0_lines(workflow)
    assert line in lines
    # 正文漏写恢复时限 → 必须报 missing/unaddressed
    result = evaluate_volume(workflow, [{"key": "s1", "title": "服务方案", "body": "每季度巡检一次。"}])
    assert result["status"] == "failed"
    assert any("恢复" in str(item.get("text") or "") for item in result["missing"])


# ---- 工单/调度 跨行业误报清零 ----

def test_generic_it_terms_never_foreign_for_it_projects():
    profile = {"industry": "it_ops", "corpus": "数据库 运维 巡检 工单 调度"}
    body = "建立工单闭环管理机制，统一调度告警与变更窗口。"
    assert foreign_domain_terms(body, profile) == []


def test_generic_it_terms_not_foreign_even_when_other_industry_own():
    # 本标判为制造行业时，「工单」「调度」是通用 IT 词，仍不得算外来词
    profile = {"industry": "manufacturing_ops", "corpus": "产线 车间 质检"}
    body = "通过工单系统统一调度运维任务。"
    assert "工单" not in foreign_domain_terms(body, profile)
    assert "调度" not in foreign_domain_terms(body, profile)


def test_genuinely_foreign_term_still_flagged():
    profile = {"industry": "it_ops", "corpus": "数据库 运维"}
    body = "为患者提供门诊叫号与住院护理服务。"
    terms = foreign_domain_terms(body, profile)
    assert "门诊" in terms or "住院" in terms


# ---- 覆盖视图不再大面积空 response_type ----

def test_no_body_no_projection_contract():
    row = {"id": "r1", "technical_clause": True, "text": "提供数据库巡检服务"}
    task = {"task_id": "t1", "requirement_ids": ["r1"]}
    assert effective_response_type(row, task, "", None) is None
    assert effective_response_type(row, task, "待补", None) is None
    assert effective_response_type(row, task, "   ", None) is None


def test_body_matched_distills_comply_not_empty():
    row = {"id": "r1", "technical_clause": True,
           "text": "提供每季度一次的系统巡检服务", "extracted_summary": "提供每季度一次的系统巡检服务"}
    task = {"task_id": "t1", "requirement_ids": ["r1"]}
    body = "按季度制定巡检计划，每季度完成一次覆盖全部系统的深度巡检并出具巡检报告。"
    value = effective_response_type(row, task, body, None)
    assert value in ("comply", "exceed")
    assert value not in (None, "")


def test_body_not_covering_distills_pending_review():
    row = {"id": "r1", "technical_clause": True,
           "text": "提供每周一次的安全漏洞扫描服务", "extracted_summary": "提供每周一次的安全漏洞扫描服务"}
    task = {"task_id": "t1", "requirement_ids": ["r1"]}
    assert effective_response_type(row, task, "本节阐述数据库巡检对象与执行标准。", None) == "pending_review"


def test_manual_response_type_still_wins():
    row = {"id": "r1", "technical_clause": True, "text": "x", "response_type": "comply"}
    assert effective_response_type(row, {"task_id": "t"}, "", None) == "comply"


# ---- 合并元数据修复 ----

def test_reconcile_repairs_primary_missing_merged_ids():
    wf = {"requirements": {
        "p": {"id": "p", "merge_status": "independent", "status": "confirmed"},
        "m": {"id": "m", "merged_into": "p", "merge_status": "merged", "status": "pending"},
    }}
    out = reconcile_merge_metadata(wf, "now")
    assert "m" in out["repaired"]
    assert "m" in wf["requirements"]["p"]["merged_ids"]
    assert wf["requirements"]["m"]["status"] == "rejected"


def test_reconcile_releases_orphan_when_primary_gone():
    wf = {"requirements": {
        "m": {"id": "m", "merged_into": "ghost", "merge_status": "merged",
              "status": "rejected", "pre_merge": {"status": "confirmed", "reason": "x"}},
    }}
    out = reconcile_merge_metadata(wf, "now")
    assert out["orphans_released"] == ["m"]
    row = wf["requirements"]["m"]
    assert "merged_into" not in row and row["status"] == "confirmed"


def test_reconciled_merge_survives_formal_split_without_keyerror():
    # 近重复清洗产出的孤儿合并态：成员指向主条目、主条目无 merged_ids 与 sources
    wf = {"requirements": {
        "p": {"id": "p", "status": "confirmed", "text": "提供每季度一次巡检服务",
              "source": {"page": 3, "quote": "提供每季度一次巡检服务"}},
        "m": {"id": "m", "merged_into": "p", "status": "pending", "text": "提供每季度一次巡检服务",
              "source": {"page": 3, "quote": "每季度巡检不少于1次"}},
    }}
    reconcile_merge_metadata(wf, "now")
    primary = wf["requirements"]["p"]
    # 正式 split 依赖的契约字段必须全部就位（KeyError 防线）
    assert primary["merge_status"] == "primary" and primary["merged_ids"] == ["m"]
    assert {s.get("requirement_id") for s in primary["sources"]} == {"p", "m"}
    # 模拟 split 的核心写路径：成员还原 pre_merge 状态并解除合并
    member = wf["requirements"]["m"]
    previous = member.pop("pre_merge", None) or {"status": "pending", "reason": ""}
    for field in ("merge_status", "merged_into", "merged_at"):
        member.pop(field, None)
    member["status"] = previous["status"] if previous["status"] != "rejected" else "pending"
    primary["merged_ids"] = [i for i in primary["merged_ids"] if i != "m"]
    primary["sources"] = [s for s in primary["sources"] if s.get("requirement_id") != "m"]
    assert member["status"] in ("pending", "confirmed") and "merged_into" not in member
    assert primary["sources"] and all(s.get("requirement_id") == "p" for s in primary["sources"])


# ---- 跨分块拒收记忆 ----

def test_cross_chunk_objective_rejection_wins_over_later_allow():
    from icg.domain.technical_clause_extract import _filter_model_rejected_objective, TechnicalClause
    payload = {"scoring_rejected": [
        {"item": "项目经理具备高级工程师职称加分", "reason": "objective_or_price_item", "page": 3},
    ]}
    clause = TechnicalClause(
        kind="scoring", text="项目经理具备高级工程师职称加分", quote="项目经理具备高级工程师职称加分",
        page=4, extra={"score_item": "项目经理具备高级工程师职称加分", "criteria": ""},
    )
    assert _filter_model_rejected_objective([clause], payload) == []


def test_shared_review_boilerplate_does_not_reject_distinct_subjective_row():
    from icg.domain.technical_clause_extract import _filter_model_rejected_objective, TechnicalClause
    boiler = "评标委员会依据投标文件中提供的相关材料进行评审，未提供材料的不得分"
    rejected_line = f"人员证书（2分）{boiler}"
    payload = {"scoring_rejected": [
        {"item": "人员证书", "reason": "objective_or_price_item", "page": 5, "quote": rejected_line},
    ]}
    personnel = TechnicalClause(
        kind="scoring", text="人员证书", quote=rejected_line, page=5,
        extra={"score_item": "人员证书", "criteria": "每提供一份人员证书加1分", "score": 2},
    )
    emergency = TechnicalClause(
        kind="scoring", text="应急响应方案", quote=f"应急响应方案（5分）{boiler}", page=5,
        extra={"score_item": "应急响应方案", "criteria": "按响应流程完整性和处置措施合理性评审", "score": 5},
    )
    kept = _filter_model_rejected_objective([personnel, emergency], payload)
    assert [row.extra["score_item"] for row in kept] == ["应急响应方案"]
    assert kept[0].extra["score"] == 5


def test_same_page_same_source_quote_objective_rejection_is_not_bypassed():
    from icg.domain.technical_clause_extract import _filter_model_rejected_objective, TechnicalClause
    source_line = "人员配置｜5｜每提供一份人员证书加1分"
    payload = {"scoring_rejected": [
        {"item": "人员配置", "reason": "objective_or_price_item", "page": 5, "quote": source_line},
    ]}
    clause = TechnicalClause(
        kind="scoring", text="人员配置", quote="人员配置 | 5 | 每提供一份人员证书加1分",
        page=5, extra={"score_item": "人员配置", "criteria": "每提供一份人员证书加1分", "score": 5},
    )
    assert _filter_model_rejected_objective([clause], payload) == []


def test_similar_named_subjective_scoring_row_survives():
    from icg.domain.technical_clause_extract import _filter_model_rejected_objective, TechnicalClause
    payload = {"scoring_rejected": [
        {"item": "人员配置", "reason": "objective_or_price_item", "page": 3,
         "quote": "人员配置（2分）每提供一份人员证书加1分"},
    ]}
    clause = TechnicalClause(
        kind="scoring", text="人员配置方案", quote="人员配置方案（5分）按岗位分工和调配方案合理性评审",
        page=4, extra={"score_item": "人员配置方案", "criteria": "按岗位分工和调配方案合理性评审", "score": 5},
    )
    kept = _filter_model_rejected_objective([clause], payload)
    assert len(kept) == 1 and kept[0].extra["score"] == 5


def test_objective_quantified_rejection_still_propagates_cross_page():
    from icg.domain.technical_clause_extract import _filter_model_rejected_objective, TechnicalClause
    payload = {"scoring_rejected": [
        {"item": "人员配置", "reason": "objective_or_price_item", "page": 3},
    ]}
    clause = TechnicalClause(
        kind="scoring", text="人员配置", quote="人员配置",
        page=9, extra={"score_item": "人员配置", "criteria": "每具备1名高级工程师证书得2分"},
    )
    assert _filter_model_rejected_objective([clause], payload) == []
