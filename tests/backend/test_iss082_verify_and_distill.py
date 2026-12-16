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

def test_mounted_technical_row_without_body_distills_pending_not_empty():
    row = {"id": "r1", "technical_clause": True, "text": "提供数据库巡检服务"}
    task = {"task_id": "t1", "requirement_ids": ["r1"]}
    assert effective_response_type(row, task, "", None) == "pending_review"
    assert effective_response_type(row, task, "待补", None) == "pending_review"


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


# ---- 跨分块拒收记忆 ----

def test_cross_chunk_objective_rejection_wins_over_later_allow():
    from icg.domain.technical_clause_extract import _filter_model_rejected_objective, TechnicalClause
    payload = {"scoring_rejected": [
        {"item": "项目经理具备高级工程师职称加分", "reason": "objective_or_price_item", "page": 3},
    ]}
    kept_clause = TechnicalClause(
        kind="scoring", text="项目经理具备高级工程师职称加分", quote="项目经理具备高级工程师职称加分",
        page=9, extra={"score_item": "项目经理具备高级工程师职称加分", "criteria": ""},
    )
    kept = _filter_model_rejected_objective([kept_clause], payload)
    assert kept == []
