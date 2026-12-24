import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'backend' / 'bid-core'))

from icg.domain.industry_writing_guide import detect_industry
from icg.domain.technical_clause_cleaning import clean_requirement_row, non_tech_category
from icg.domain.technical_clause_extract import (
    TechnicalClause,
    _embedded_rows_from_entries,
    _embedded_score_hits,
    _filter_model_rejected_objective,
    _restore_superseded_user_removed,
)


def test_integrity_split_uses_text_and_original_quote_with_generic_patterns():
    row = {
        "text": "投标人应遵守合作方工作人员相关要求。",
        "extracted_summary": "投标人应遵守合作方工作人员相关要求。",
        "source": {"quote": "投标人不得向评审专家亲属或利害关系人提供礼品、现金回扣或者私人便利。"},
    }
    patch = clean_requirement_row(row, row["source"]["quote"])
    assert patch["requirement_scope"] == "non_technical"
    assert patch["non_tech_category"] == "integrity"
    assert non_tech_category("严禁向采购人员亲属或利害关系人输送利益。") == "integrity"


def test_confidentiality_security_and_ip_are_not_integrity_split():
    samples = [
        "投标人须对履约过程中知悉的业务数据履行保密义务，未经书面许可不得向第三方披露。",
        "投标人应采取访问控制、日志审计等信息安全防护措施。",
        "项目形成的定制开发成果知识产权归属按合同约定执行。",
    ]
    for text in samples:
        assert non_tech_category(text) in ("", "commitment")


def test_industry_detection_uses_weighted_confidence_not_first_generic_hit():
    medical = "医院门诊与住院病区医疗设备维保服务，要求临床科室配合巡检；设备数据库仅作为资产台帐登记。"
    construction = "建筑工程施工组织、土建混凝土浇筑、隐蔽工程验收与竣工验收；项目数据库用于资料归档。"
    manufacturing = "生产线设备点检、车间工艺优化、装配质检与批次追溯；数据库记录点检结果。"
    assert detect_industry(medical) == "medical"
    assert detect_industry(construction) == "construction"
    assert detect_industry(manufacturing) == "manufacturing"


def test_embedded_rows_keep_criteria_for_same_line_items():
    line = "评分标准 服务方案（10分）按照完整性、针对性、可操作性评审 人员配置（4分）每提供一名具备证书的人员得1分，最高4分"
    hits = _embedded_score_hits(line)
    rows = _embedded_rows_from_entries([(1, line, line, hits, "")])
    assert len(rows) == 2
    assert all(row.extra.get("criteria") for row in rows)
    assert "完整性" in rows[0].extra["criteria"]


def test_model_rejected_objective_item_is_not_restored_by_rule_side():
    clauses = [
        TechnicalClause(text="人员配置实力", page=1, quote="人员配置实力（4分）", kind="scoring", extract_source="scoring_rule", extra={"score_item": "人员配置实力", "score": 4, "criteria": "人员4人以上且经验1年以上得4分"}),
        TechnicalClause(text="服务方案", page=1, quote="服务方案（10分）", kind="scoring", extract_source="scoring_rule", extra={"score_item": "服务方案", "score": 10, "criteria": "按完整性、针对性评审"}),
    ]
    payload = {"scoring_rejected": [{"item": "人员配置实力", "page": 1, "reason": "objective_or_price_item"}]}
    kept = _filter_model_rejected_objective(clauses, payload)
    assert [row.text for row in kept] == ["服务方案"]


def test_model_objective_rejection_does_not_delete_business_or_price_index_rows():
    clauses = [
        TechnicalClause(text="企业业绩", page=1, quote="企业业绩（6分）", kind="scoring", extract_source="scoring_table", extra={"score_item": "企业业绩", "score": 6, "criteria": "每提供一个类似合同得2分", "volume": "business"}),
        TechnicalClause(text="投标报价", page=1, quote="投标报价（30分）", kind="scoring", extract_source="scoring_table", extra={"score_item": "投标报价", "score": 30, "criteria": "价格评审按公式计算", "volume": "price"}),
    ]
    payload = {"scoring_rejected": [
        {"item": "企业业绩", "page": 1, "reason": "objective_or_price_item"},
        {"item": "投标报价", "page": 1, "reason": "objective_or_price_item"},
    ]}
    kept = _filter_model_rejected_objective(clauses, payload)
    assert [row.text for row in kept] == ["企业业绩", "投标报价"]


def test_superseded_user_removed_restored_only_for_old_file_context():
    workflow = {"files": {"new": {"id": "new", "supersedes_id": "old"}, "old": {"id": "old"}}, "supersede_mount_audit": []}
    row = {"id": "r1", "pool_origin": "user_removed", "source": {"file_id": "old"}}
    assert _restore_superseded_user_removed(workflow, row, "new") is True
    assert "pool_origin" not in row and row["pool_restore_reason"] == "superseded_file_reparse"
    row2 = {"id": "r2", "pool_origin": "user_removed", "source": {"file_id": "new"}}
    assert _restore_superseded_user_removed(workflow, row2, "new") is False
    assert row2["pool_origin"] == "user_removed"


def test_superseded_rejected_row_is_not_reused_for_same_matter_key():
    """旧版 user_removed 行被真实 supersede 置 rejected/superseded 后，新版同事项必须新建活跃行。"""
    from icg.domain.parse_decisions import supersede
    from icg.domain.technical_clause_extract import apply_technical_extract
    from icg.domain.technical_outline import unassigned_pool

    text = "每月开展系统巡检并出具巡检报告"
    page = "第一章 技术需求\n" + text
    payload = {"requirements": [{"text": text, "quote": text, "page": 1}]}
    workflow = {
        "requirements": {},
        "files": {
            "old": {"id": "old", "filename": "tender-v1.txt", "file_role": "tender", "version_no": 1},
            "new": {"id": "new", "filename": "tender-v2.txt", "file_role": "tender", "version_no": 2},
        },
    }
    old_ids = set()
    apply_technical_extract(workflow, "old", [page], old_ids, model=None, model_payload=payload)
    old_id = next(iter(old_ids))
    old_row = workflow["requirements"][old_id]
    old_row["pool_origin"] = "user_removed"

    # 与 supersede_file 相同的版本链与条目状态迁移：旧文件标替代、旧行真实进入 rejected/superseded。
    workflow["files"]["old"].update(superseded_by="new", superseded_reason="版本替换")
    workflow["files"]["new"].update(supersedes_id="old")
    supersede(old_row, by_item=None, by_file="new", reason="所在文件已被新版替代", now="2026-12-14T00:00:00+00:00")
    assert old_row["status"] == "rejected" and old_row["effective_status"] == "superseded"

    new_ids = set()
    apply_technical_extract(workflow, "new", [page], new_ids, model=None, model_payload=payload)
    assert new_ids, "新版同 matter_key 条款没有生成新的活跃行"
    new_id_value = next(iter(new_ids))
    assert new_id_value != old_id
    new_row = workflow["requirements"][new_id_value]
    assert new_row["status"] != "rejected"
    assert new_row.get("effective_status") != "superseded"
    assert new_row["source"]["file_id"] == "new"
    assert "pool_origin" not in new_row
    assert workflow["requirements"][old_id]["status"] == "rejected"
    assert any(item.get("action") == "user_removed_reset" for item in workflow.get("supersede_mount_audit") or [])
    pool = unassigned_pool(workflow, [])
    assert any(item["requirement_id"] == new_id_value for item in pool)
    assert not any(item["requirement_id"] == old_id for item in pool)
