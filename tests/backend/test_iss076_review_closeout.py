# 为什么有这个文件：锁定 PR #69 Devin Review 指出的 8 个封板缺陷，防止回归。
import sys
sys.path.insert(0, __file__.replace("tests\backend\test_iss076_review_closeout.py", "backend\bid-core").replace("tests/backend/test_iss076_review_closeout.py", "backend/bid-core"))

import pathlib

import pytest

from icg.domain.export_sanitizer import strip_internal_markers
from icg.domain.knowledge_anonymize import anonymize_selected, relink_handles, scrub_names
from icg.domain.metric_slots import sla_slots
from icg.domain.scoring_table import parse_scoring_tables, verify_llm_scoring_items
from icg.domain.technical_response_distill import effective_response_type
from icg.domain.technical_verifier import verify_sections

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from iss076_fixtures import C_PAGES


TABLE_SUFFIX = "\n\n| 任务 | 时限 |\n| --- | --- |\n| 巡检 | 每日 |\n\n- 项目一"


def assert_table_preserved(out: str):
    assert "\n\n| 任务 | 时限 |\n" in out
    lines = out.splitlines()
    assert "| 任务 | 时限 |" in lines
    assert lines[lines.index("| 任务 | 时限 |") + 1] == "| --- | --- |"
    assert "\n\n- 项目一" in out


def test_citation_and_name_cleanup_never_eat_table_or_list_newlines():
    assert_table_preserved("普通段落。" + TABLE_SUFFIX)
    relinked = relink_handles(
        "借鉴【同类服务参考 1】中的方法。" + TABLE_SUFFIX,
        {"【同类服务参考 1】": {"source_id": "chunk-a", "kind": "materials"}},
    )
    assert "[片:chunk-a]" in relinked
    assert_table_preserved(relinked)
    assert_table_preserved(scrub_names("参照外项目名称实施。" + TABLE_SUFFIX, ["外项目名称"]))
    assert_table_preserved(strip_internal_markers("借鉴[片:chunk-a]中的方法。" + TABLE_SUFFIX))


def test_unbounded_sla_intervals_sort_and_format_without_typeerror():
    result = verify_sections({}, [
        {"key": "a", "body": "一级故障至少30分钟响应。一级故障30分钟响应。"},
        {"key": "b", "body": "一级故障60分钟响应。"},
    ])
    warnings = [item for values in result["sections"].values() for item in values]
    assert warnings
    assert any("不少于30minute" in item and "60minute" in item for item in warnings)


def test_dual_action_sla_binds_each_duration_to_nearest_action():
    slots = {(slot.dimension, slot.value.low, slot.value.unit) for slot in sla_slots("一级故障30分钟内响应并于2小时内到场。")}
    assert ("response", 30.0, "minute") in slots
    assert ("arrival", 120.0, "minute") in slots
    result = verify_sections({}, [
        {"key": "a", "body": "一级故障30分钟内响应并于2小时内到场。"},
        {"key": "b", "body": "一级故障2小时内到场。"},
    ])
    assert not any("故障到场" in item for values in result["sections"].values() for item in values)


def test_distill_marks_weaker_or_mixed_sla_pending_and_only_consistent_stricter_exceed():
    row = {"text": "一级故障30分钟内响应。"}
    assert effective_response_type(row, {}, "一级故障60分钟内响应。") == "pending_review"
    assert effective_response_type(row, {}, "一级故障60分钟内响应。一级故障15分钟内响应。") == "pending_review"
    assert effective_response_type(row, {}, "一级故障15分钟内响应。") == "exceed"
    assert effective_response_type(row, {}, "一级故障30分钟内响应。") == "comply"


def test_scoring_missing_aggregates_across_files_and_confirm_still_blocks():
    from icg.domain.domain import Chapter, DomainError
    from icg.domain.technical_clause_extract import apply_technical_extract
    from icg.domain.technical_outline import confirm_directory

    workflow = {"parse_confirmed": True, "requirements": {}, "files": {"main": {}, "spec": {}}}
    apply_technical_extract(workflow, "main", C_PAGES, set(), model=None)
    assert workflow["scoring_extract_missing"] is True
    apply_technical_extract(workflow, "spec", ["第四章 技术规范\n4.1 提供系统巡检服务。"], set(), model=None)
    assert workflow["scoring_extract_missing"] is True
    assert workflow["scoring_extract_audit"]["signal_pages"] == [4]
    workflow["technical_outline"] = {"chapter_id": "c1", "headings": [], "title": "技术"}
    chapter = Chapter("c1", "p1", "技术分册", "technical", "1 运维方案\n")
    state = type("S", (), {"chapters": {"c1": chapter}, "projects": {}, "fact_sheets": {}})()
    principal = type("P", (), {"user": type("U", (), {"id": "u1", "name": "测试"})()})()
    with pytest.raises(DomainError) as excinfo:
        confirm_directory(state, principal, "p1", workflow, now=0.0)
    assert excinfo.value.code == "SCORING_EXTRACT_MISSING"


def test_llm_scoring_verification_rejects_number_substring_and_fabricated_item():
    pages = ["""第六章 评标办法
| 序号 | 评审因素 | 评分标准 | 分值 |
| 20 | 运维方案 | 方案内容详尽合理，能够覆盖巡检、故障处理、性能优化和应急保障要求 | 20 |
"""]
    quote = "| 20 | 运维方案 | 方案内容详尽合理，能够覆盖巡检、故障处理、性能优化和应急保障要求 | 20 |"
    good = {"item": "运维方案", "score": 20, "criteria": "方案内容详尽合理，能够覆盖巡检", "quote": quote}
    substring_score = dict(good, score=2)
    fabricated = dict(good, item="幽灵方案")
    accepted, rejected = verify_llm_scoring_items([substring_score, fabricated, good], pages)
    assert [row.item for row in accepted] == ["运维方案"]
    reasons = {item["item"]: item["reason"] for item in rejected}
    assert reasons["运维方案"] in {"score_not_in_source", "score_conflicts_source"}
    assert reasons["幽灵方案"] == "item_not_in_source"


def test_part_context_resets_before_independent_technical_scoring_table():
    pages = ["""第五章 商务评审
| 评审因素 | 评分标准 | 分值 |
| 企业业绩 | 每提供一个类似合同得2分，最多6分 | 6 |
第六章 技术评审
| 评审因素 | 评分标准 | 分值 |
| 运维方案 | 方案内容详尽合理，能够覆盖应用系统巡检、故障处理、性能优化和应急保障要求 | 20 |
"""]
    rows, audit = parse_scoring_tables(pages)
    assert [(row.item, row.score) for row in rows] == [("企业业绩", 6.0), ("运维方案", 20.0)]
    volumes = {row.item: row.volume for row in rows}
    assert volumes["企业业绩"] == "business"
    assert volumes["运维方案"] == "technical"
    assert audit["skipped_business"] == 1


def test_each_chunk_gets_unique_handle_and_relink_points_to_actual_chunk():
    selected = {"materials": [
        {"document_id": "doc", "chunk_id": "slice-a", "name": "服务资料汇编", "dataset_kind": "materials", "content": "巡检流程内容"},
        {"document_id": "doc", "chunk_id": "slice-b", "name": "服务资料汇编", "dataset_kind": "materials", "content": "回滚处置内容"},
    ]}
    grouped, handle_map = anonymize_selected(selected)
    handles = [chunk["anon_handle"] for chunk in grouped["materials"]]
    assert len(set(handles)) == 2
    second = handles[1]
    linked = relink_handles(f"借鉴{second}中的回滚步骤。", handle_map)
    assert "[片:slice-b]" in linked
    assert "[片:slice-a]" not in linked


def test_llm_scoring_score_comparison_is_numeric_not_string_boundary():
    pages = ["""第六章 评标办法
| 评审因素 | 评分标准 | 分值 |
| 运维方案 | 覆盖巡检、故障处理和应急保障 | 2.50 |
| 其他方案 | 编号 20 只是序号 | 20 |
"""]
    quote = "| 运维方案 | 覆盖巡检、故障处理和应急保障 | 2.50 |"
    accepted, rejected = verify_llm_scoring_items([
        {"item": "运维方案", "score": "2.5", "criteria": "覆盖巡检", "quote": quote},
        {"item": "其他方案", "score": "2", "criteria": "编号 20", "quote": "| 其他方案 | 编号 20 只是序号 | 20 |"},
    ], pages)
    assert [row.item for row in accepted] == ["运维方案"]
    assert rejected and rejected[0]["reason"] in {"score_not_in_source", "score_conflicts_source", "item_not_in_source", "criteria_not_in_source"}


def test_llm_scoring_fallback_validates_windows_before_choosing_shortest():
    pages = ["""第六章 评标办法
| 评审因素 | 评分标准 | 分值 |
| 运维方案 | 覆盖巡检、故障处理、性能优化和应急保障要求，方案内容详尽合理 | 20 |
"""]
    quote = "运维方案"
    accepted, rejected = verify_llm_scoring_items([
        {"item": "运维方案", "score": 20, "criteria": "方案内容详尽合理", "quote": quote},
    ], pages)
    assert not rejected
    assert len(accepted) == 1 and accepted[0].score == 20.0


def test_free_text_mention_of_business_part_does_not_switch_scoring_partition():
    pages = ["""第六章 技术评审
| 评审因素 | 评分标准 | 分值 |
| 运维方案 | 方案内容详尽合理，能够覆盖应用系统巡检、故障处理、性能优化和应急保障要求，并说明与商务部分接口 | 20 |
| 质量方案 | 质量控制措施完整，评审维度清晰，能够支撑项目交付验收 | 10 |
"""]
    rows, audit = parse_scoring_tables(pages)
    assert [(row.item, row.score) for row in rows] == [("运维方案", 20.0), ("质量方案", 10.0)]
    assert audit["skipped_business"] == 0


def test_structural_pending_part_is_inherited_by_new_independent_table_header():
    pages = ["""第五章 商务评审
| 评审因素 | 评分标准 | 分值 |
| 企业业绩 | 每提供一个类似合同得2分，最多6分 | 6 |
第六章 详细商务评审
| 评审因素 | 评分标准 | 分值 |
| 人员配置 | 项目经理具备高级资格得4分 | 4 |
第七章 技术评审
| 评审因素 | 评分标准 | 分值 |
| 运维方案 | 方案内容详尽合理，能够覆盖巡检、故障处理和应急保障要求 | 20 |
"""]
    rows, audit = parse_scoring_tables(pages)
    # ISSUE-084 §3.2：商务评分行不再解析即丢，携带 volume 完整保留（卷首评标索引表可见全量评分），
    # 分区继承的正确性改由 volume 分流断言——商务评审/详细商务评审分区行 100% 锁定 business。
    assert [(row.item, row.score) for row in rows] == [("企业业绩", 6.0), ("人员配置", 4.0), ("运维方案", 20.0)]
    volumes = {row.item: row.volume for row in rows}
    assert volumes["企业业绩"] == "business"
    assert volumes["人员配置"] == "business"
    assert volumes["运维方案"] == "technical"
    assert audit["skipped_business"] == 2


def test_superseded_file_scoring_rows_do_not_relax_current_missing_gate():
    from icg.domain.technical_clause_extract import apply_technical_extract, refresh_scoring_extract_gate
    from iss076_fixtures import A_PAGES

    workflow = {"requirements": {}, "files": {"old": {}, "new": {}}}
    apply_technical_extract(workflow, "old", A_PAGES, set(), model=None)
    apply_technical_extract(workflow, "new", C_PAGES, set(), model=None)
    assert workflow["scoring_extract_missing"] is False
    workflow["files"]["old"]["superseded_by"] = "new"
    refresh_scoring_extract_gate(workflow)
    assert workflow["scoring_extract_missing"] is True
    assert workflow["scoring_extract_audit"]["scoring_rows"] == 0


def test_llm_scoring_fallback_never_crosses_into_next_item_for_conflicting_score():
    pages = ["""第六章 评标办法
运维方案：说明巡检和应急保障，满分5分
实施方案：满分10分
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "运维方案", "score": 10, "criteria": "说明巡检和应急保障", "quote": "运维方案：说明巡检和应急保障，满分5分"},
    ], pages)
    assert not accepted
    assert rejected[0]["reason"] == "score_conflicts_source"


def test_mixed_technical_business_price_heading_stays_neutral_and_keeps_technical_rows():
    pages = ["""第六章 技术、商务及价格评分
| 评审因素 | 评分标准 | 分值 |
| 运维方案 | 覆盖巡检、故障处理和应急保障 | 20 |
"""]
    rows, audit = parse_scoring_tables(pages)
    assert [(row.item, row.score) for row in rows] == [("运维方案", 20.0)]
    assert audit["skipped_business"] == 0


def test_standalone_part_label_switches_active_table_and_repeated_header_does_not_inherit_across_parts():
    pages = ["""第六章 技术评审
| 评审因素 | 评分标准 | 分值 |
| 运维方案 | 覆盖巡检、故障处理和应急保障 | 20 |
商务部分（10分）
| 评审因素 | 评分标准 | 分值 |
| 交付计划 | 交付计划完整可执行 | 10 |
"""]
    rows, audit = parse_scoring_tables(pages)
    # ISSUE-084 §3.2：独立分区标签切换的正确性由 volume 断言——标签后重复表头的评分行
    # 继承商务分区锁定 business 且不跨分区串扰；两行均保留不互吞。
    assert [(row.item, row.score) for row in rows] == [("运维方案", 20.0), ("交付计划", 10.0)]
    volumes = {row.item: row.volume for row in rows}
    assert volumes["运维方案"] == "technical"
    assert volumes["交付计划"] == "business"
    assert audit["skipped_business"] == 1


def _scoring_verify_warnings(body: str) -> list[str]:
    out = verify_sections({}, [{
        "key": "s1", "title": "运维方案", "body": body, "task": {},
        "rows": [{"section_kind": "scoring", "extracted_summary": "验证数据库恢复"}],
    }])
    return out["sections"]["s1"]


def test_scoring_gap_does_not_join_two_character_fragments_across_unrelated_sentences():
    warnings = _scoring_verify_warnings(
        "值班人员验证访客身份。出入记录写入数据库。门禁故障后恢复通行。"
    )
    assert any("评分点疑似未实质响应" in warning for warning in warnings)


def test_scoring_gap_accepts_same_sentence_or_same_table_row_response():
    same_sentence = _scoring_verify_warnings("每月验证数据库恢复流程并留存验证记录，记录恢复步骤、执行人、完成时间和异常处理结果，运维负责人按月复核归档，并在月度服务报告中说明验证结论、问题整改和下一轮验证安排。")
    assert not any("评分点疑似未实质响应" in warning for warning in same_sentence)
    table_row = _scoring_verify_warnings(
        """| 验证事项 | 执行要求 | 记录要求 |
| --- | --- | --- |
| 数据库恢复 | 每月验证并留存记录 | 记录恢复步骤、执行人、完成时间和异常处理结果，按月复核归档 |"""
    )
    assert not any("评分点疑似未实质响应" in warning for warning in table_row)


def test_business_title_parenthetical_technical_modifier_stays_business():
    pages = ["""第六章 商务评分（技术人员配置）
| 评审因素 | 评分标准 | 分值 |
| 项目团队配置 | 人员配置完整、职责清晰 | 10 |
"""]
    rows, audit = parse_scoring_tables(pages)
    # ISSUE-084 §3.2：括号内「技术」只是标题修饰语，商务评分标题分区锁定不变——
    # 行保留且 volume 100% 锁定 business，绝不漂入技术卷（下游挂载由 volume 拦截）。
    assert [(row.item, row.score) for row in rows] == [("项目团队配置", 10.0)]
    assert rows[0].volume == "business"
    assert audit["skipped_business"] == 1


def test_part_label_inherited_by_different_layout_header_and_cleared_after_leaving_part():
    pages = ["""第六章 技术评审
| 评审因素 | 评分标准 | 分值 |
| 运维方案 | 覆盖巡检、故障处理和应急保障 | 20 |
商务部分（10分）
| 序号 | 评审因素 | 评分标准 | 分值 |
| 1 | 交付计划 | 交付计划完整可执行 | 10 |
"""]
    rows, audit = parse_scoring_tables(pages)
    # ISSUE-084 §3.2：列结构不同的新表头仍继承独立分区标签——交付计划锁定 business，
    # 技术行保持 technical；行不再按分区丢弃而是携带 volume 全量保留。
    assert [(row.item, row.score) for row in rows] == [("运维方案", 20.0), ("交付计划", 10.0)]
    volumes = {row.item: row.volume for row in rows}
    assert volumes["运维方案"] == "technical"
    assert volumes["交付计划"] == "business"
    assert audit["skipped_business"] == 1

    left_part = ["""第六章 技术评审
| 评审因素 | 评分标准 | 分值 |
| 运维方案 | 覆盖巡检、故障处理和应急保障 | 20 |
商务部分（10分）
这里是一段足够长的说明文字，用来结束上一张评分表而不是表格续行。
继续用一段足够长的说明文字明确离开上一评分分区，并结束当前表格状态。
| 评审因素 | 评分标准 | 分值 |
| 质量保障方案 | 质量检查和应急保障完整可执行 | 10 |
"""]
    rows, audit = parse_scoring_tables(left_part)
    assert ("质量保障方案", 10.0) in [(row.item, row.score) for row in rows]
    # 离开分区后继承缓存清空：后续评分行恢复按内容推断，不再误锁商务卷。
    assert {row.item: row.volume for row in rows}["质量保障方案"] == "technical"


def test_llm_fallback_accepts_wrapped_decimal_score_and_generic_criteria_continuation():
    decimal_page = """第六章 技术评分
运维方案：覆盖巡检及故障处置，满分
2.5分
"""
    accepted, rejected = verify_llm_scoring_items([
        {"item": "运维方案", "score": "2.5", "criteria": "覆盖巡检及故障处置", "quote": "运维方案：覆盖巡检及故障处置，满分\n2.5分"},
    ], [decimal_page])
    assert [(row.item, row.score) for row in accepted] == [("运维方案", 2.5)]
    assert not rejected

    generic_page = """第六章 技术评分
运维方案
评分标准：覆盖巡检及故障处置，满分5分
"""
    accepted, rejected = verify_llm_scoring_items([
        {"item": "运维方案", "score": 5, "criteria": "覆盖巡检及故障处置", "quote": "运维方案\n评分标准：覆盖巡检及故障处置，满分5分"},
    ], [generic_page])
    assert [(row.item, row.score) for row in accepted] == [("运维方案", 5.0)]
    assert not rejected


def test_llm_fallback_skips_partition_total_conflict_candidate_and_uses_exact_item_window():
    pages = ["""第六章 技术评分
技术部分（30分）
运维方案
覆盖日常巡检与应急保障，满分5分
"""
    ]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "运维方案", "score": 5, "criteria": "覆盖日常巡检与应急保障", "quote": "运维方案\n覆盖日常巡检与应急保障，满分5分"},
    ], pages)
    assert [(row.item, row.score) for row in accepted] == [("运维方案", 5.0)]
    assert not rejected


def test_llm_fallback_does_not_treat_table_sequence_number_as_conflicting_score():
    pages = ["""第六章 技术评分
| 1 | 运维方案 | 覆盖巡检及故障处置 |
|  |  | 5 |
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "运维方案", "score": 5, "criteria": "覆盖巡检及故障处置", "quote": "| 1 | 运维方案 | 覆盖巡检及故障处置 |\n|  |  | 5 |"},
    ], pages)
    assert [(row.item, row.score) for row in accepted] == [("运维方案", 5.0)]
    assert not rejected


def test_cross_header_partition_switches_with_in_table_partition_cell():
    pages = ["""第六章 技术评审
| 评审因素 | 评分标准 | 分值 |
| 运维方案 | 覆盖巡检、故障处理和应急保障 | 20 |
商务部分（10分）
| 交付计划 | 交付计划完整可执行 | 10 |
| 技术部分（20分） | 系统集成方案 | 集成步骤与质量控制完整 | 20 |
| 序号 | 评审因素 | 评分标准 | 分值 |
| 1 | 数据库巡检方案 | 覆盖数据库巡检和应急保障 | 5 |
"""]
    rows, audit = parse_scoring_tables(pages)
    items = [(row.item, row.score) for row in rows]
    assert ("数据库巡检方案", 5.0) in items
    assert audit["skipped_business"] >= 1


def test_first_column_score_with_unit_is_not_treated_as_sequence_number():
    pages = ["""第六章 技术评分
| 5分 | 运维方案 | 涵盖3类故障 |
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "运维方案", "score": 3, "criteria": "涵盖3类故障", "quote": "| 5分 | 运维方案 | 涵盖3类故障 |"},
    ], pages)
    assert not accepted
    assert rejected[0]["reason"] in {"score_conflicts_source", "score_not_in_source"}


def test_repeated_part_empty_factor_row_is_continuation_in_llm_fallback_window():
    pages = ["""第六章 技术评分
| 技术部分 | 运维方案（5分） |  |
| 技术部分 |  | 覆盖日常巡检与应急保障 |
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "运维方案", "score": 5, "criteria": "覆盖日常巡检与应急保障",
         "quote": "| 技术部分 | 运维方案（5分） |  |"},
    ], pages)
    assert [(row.item, row.score) for row in accepted] == [("运维方案", 5.0)]
    assert not rejected


def test_independent_title_followed_by_generic_criteria_starts_new_item_boundary():
    pages = ["""第六章 技术评分
巡检方案
2分
数据库恢复方案
评分标准：覆盖恢复演练，满分5分
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "巡检方案", "score": 5, "criteria": "覆盖恢复演练", "quote": "巡检方案"},
    ], pages)
    assert not accepted
    assert rejected[0]["reason"] in {"score_not_in_source", "criteria_not_in_source"}


def test_criteria_only_quote_may_expand_upward_to_same_item_name_and_score():
    pages = ["""第六章 技术评分
运维方案：满分5分
须覆盖日常巡检与应急保障
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "运维方案", "score": 5, "criteria": "须覆盖日常巡检与应急保障", "quote": "须覆盖日常巡检与应急保障"},
    ], pages)
    assert [(row.item, row.score) for row in accepted] == [("运维方案", 5.0)]
    assert not rejected


def test_llm_scoring_rejects_quote_with_fabricated_suffix_even_when_prefix_exists():
    pages = ["""第六章 技术评分
运维方案：满分5分
覆盖巡检与应急保障
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "运维方案", "score": 5, "criteria": "覆盖巡检与应急保障",
         "quote": "覆盖巡检与应急保障，须配备驻场人员"},
    ], pages)
    assert not accepted
    assert rejected[0]["reason"] == "quote_not_found"


def test_same_partition_is_inherited_across_new_header_until_explicitly_changed():
    pages = ["""商务部分（20分）
| 评审因素 | 评分标准 | 分值 |
| 交付计划 | 交付计划完整可执行 | 10 |
| 序号 | 评审因素 | 评分标准 | 分值 |
| 1 | 项目团队配置 | 团队配置完整 | 10 |
"""]
    rows, audit = parse_scoring_tables(pages)
    # ISSUE-084 §3.2：同一分区跨新表头继承语义不变，但行保留——两条均锁定 business，
    # 评标索引表可见商务全量评分，技术挂载仍由下游 volume 门禁拦截。
    assert [(row.item, row.score) for row in rows] == [("交付计划", 10.0), ("项目团队配置", 10.0)]
    assert all(row.volume == "business" for row in rows)
    assert audit["skipped_business"] == 2


def test_in_table_partition_switch_updates_cross_header_inheritance():
    pages = ["""商务部分（10分）
| 评审因素 | 评分标准 | 分值 |
| 交付计划 | 交付计划完整可执行 | 10 |
| 技术部分（20分） | 系统集成方案 | 集成步骤完整 | 20 |
| 序号 | 评审因素 | 评分标准 | 分值 |
| 1 | 运维方案 | 覆盖数据库巡检 | 10 |
"""]
    rows, audit = parse_scoring_tables(pages)
    items = [(row.item, row.score) for row in rows]
    assert ("运维方案", 10.0) in items
    assert audit["skipped_business"] >= 1


def test_repeated_part_row_with_new_named_score_is_not_continuation():
    pages = ["""第六章 技术评分
| 技术部分 | 5 | 运维方案 | 提供日常巡检计划 |
| 技术部分 |  | 容灾方案（3分） | 覆盖异地恢复演练 |
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "运维方案", "score": 5, "criteria": "覆盖异地恢复演练",
         "quote": "| 技术部分 | 5 | 运维方案 | 提供日常巡检计划 |"},
    ], pages)
    assert not accepted
    assert rejected[0]["reason"] in {"criteria_not_in_source", "quote_not_found"}


def test_independent_title_boundary_rejects_neighbor_but_accepts_real_item():
    pages = ["""第六章 技术评分
巡检方案
2分
数据库恢复方案
评分标准：覆盖恢复演练，满分5分
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "巡检方案", "score": 5, "criteria": "覆盖恢复演练", "quote": "巡检方案"},
        {"item": "数据库恢复方案", "score": 5, "criteria": "覆盖恢复演练",
         "quote": "数据库恢复方案\n评分标准：覆盖恢复演练，满分5分"},
    ], pages)
    assert [(row.item, row.score) for row in accepted] == [("数据库恢复方案", 5.0)]
    assert len(rejected) == 1 and rejected[0]["item"] == "巡检方案"


def test_named_score_title_is_item_boundary_and_quote_start_candidate_survives_neighbor_score():
    pages = ["""第六章 技术评分
运维方案：满分5分
覆盖日常巡检与故障排查
容灾演练 满分3分
需覆盖异地恢复演练
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "容灾演练", "score": 3, "criteria": "需覆盖异地恢复演练", "quote": "容灾演练 满分3分"},
    ], pages)
    assert [(row.item, row.score) for row in accepted] == [("容灾演练", 3.0)]


def test_named_score_title_line_rejects_neighbor_item_borrowing_its_score():
    pages = ["""第六章 技术评分
运维方案：满分5分
覆盖日常巡检与故障排查
容灾演练 满分3分
需覆盖异地恢复演练
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "运维方案", "score": 3, "criteria": "需覆盖异地恢复演练", "quote": "覆盖日常巡检与故障排查"},
    ], pages)
    assert not accepted
    assert rejected[0]["reason"] in {"score_conflicts_source", "score_not_in_source", "criteria_not_in_source"}


def test_score_column_before_factor_column_empty_is_not_continuation():
    pages = ["""第六章 技术评分
| 技术部分 | 5 | 运维方案 | 提供日常巡检计划 |
| 技术部分 |  | 容灾方案 | 覆盖异地恢复演练 |
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "运维方案", "score": 5, "criteria": "覆盖异地恢复演练",
         "quote": "| 技术部分 | 5 | 运维方案 | 提供日常巡检计划 |"},
    ], pages)
    assert not accepted
    assert rejected[0]["reason"] in {"criteria_not_in_source", "quote_not_found"}


def test_mid_quote_keeps_downward_lines_after_upward_title_completion():
    pages = ["""第六章 技术评分
运维方案：满分5分
覆盖故障排查
提交每月巡检报告
开展季度培训
配备应急联系人员
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "运维方案", "score": 5, "criteria": "配备应急联系人员", "quote": "提交每月巡检报告"},
    ], pages)
    assert [(row.item, row.score) for row in accepted] == [("运维方案", 5.0)]


def test_downward_budget_still_truncates_at_next_item():
    pages = ["""第六章 技术评分
运维方案：满分5分
覆盖故障排查
提交每月巡检报告
数据库恢复方案
评分标准：覆盖恢复演练
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "运维方案", "score": 5, "criteria": "覆盖恢复演练", "quote": "提交每月巡检报告"},
    ], pages)
    assert not accepted
    assert rejected[0]["reason"] == "criteria_not_in_source"


def test_conditional_full_score_sentence_is_criteria_not_new_title():
    pages = ["""第六章 技术评分
应急响应能力
评分标准：具备应急指挥机制
满足上述要求满分5分
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "应急响应能力", "score": 5, "criteria": "具备应急指挥机制", "quote": "应急响应能力"},
    ], pages)
    assert [(row.item, row.score) for row in accepted] == [("应急响应能力", 5.0)]


def test_named_score_title_boundary_still_holds_after_conditional_exclusion():
    pages = ["""第六章 技术评分
运维方案：满分5分
覆盖日常巡检与故障排查
容灾演练 满分3分
需覆盖异地恢复演练
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "容灾演练", "score": 3, "criteria": "需覆盖异地恢复演练", "quote": "容灾演练 满分3分"},
    ], pages)
    assert [(row.item, row.score) for row in accepted] == [("容灾演练", 3.0)]


def test_downward_scan_stops_at_standalone_business_part_label():
    pages = ["""第六章 技术评分
应急响应能力：满分5分
安排专人值守
及时组织调度
商务部分
提供企业营业执照复印件
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "应急响应能力", "score": 5, "criteria": "提供企业营业执照复印件", "quote": "及时组织调度"},
    ], pages)
    assert not accepted
    assert rejected[0]["reason"] in {"criteria_not_in_source", "score_conflicts_source", "score_not_in_source"}


def test_pure_criteria_quote_cannot_validate_score_from_time_limit_digits():
    pages = ["""第六章 技术评分
应急响应能力：满分5分
应急响应能力须在2小时内启动
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "应急响应能力", "score": 2, "criteria": "在2小时内启动", "quote": "应急响应能力须在2小时内启动"},
    ], pages)
    assert not accepted
    assert rejected[0]["reason"] in {"score_conflicts_source", "score_not_in_source"}


def test_three_column_score_first_table_keeps_legitimate_criteria_continuation():
    pages = ["""第六章 技术评分
| 技术部分 | 5 | 应急响应能力：提供应急预案 |
| 技术部分 |  | 安排全天候专人值守 |
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "应急响应能力", "score": 5, "criteria": "安排全天候专人值守",
         "quote": "| 技术部分 | 5 | 应急响应能力：提供应急预案 |"},
    ], pages)
    assert [(row.item, row.score) for row in accepted] == [("应急响应能力", 5.0)]


def test_four_column_score_first_table_new_factor_without_repeated_score_is_boundary():
    pages = ["""第六章 技术评分
| 技术部分 | 5 | 应急响应能力 | 提供应急预案 |
| 技术部分 |  | 异地恢复演练 | 提供数据库切换记录 |
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "应急响应能力", "score": 5, "criteria": "提供数据库切换记录",
         "quote": "| 技术部分 | 5 | 应急响应能力 | 提供应急预案 |"},
    ], pages)
    assert not accepted
    assert rejected[0]["reason"] in {"criteria_not_in_source", "quote_not_found"}


def test_standalone_score_line_after_unnumbered_title_is_attributable():
    pages = ["""第六章 技术评分
运维方案：满分5分
异地恢复演练
3分
需覆盖数据库切换
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "异地恢复演练", "score": 3, "criteria": "需覆盖数据库切换", "quote": "异地恢复演练\n3分"},
    ], pages)
    assert [(row.item, row.score) for row in accepted] == [("异地恢复演练", 3.0)]


def test_time_limit_digits_still_not_score_after_whole_line_recognition():
    pages = ["""第六章 技术评分
应急响应能力：满分5分
应急响应能力须在2小时内启动
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "应急响应能力", "score": 2, "criteria": "在2小时内启动", "quote": "应急响应能力须在2小时内启动"},
    ], pages)
    assert not accepted


def test_title_containing_compliance_noun_is_still_item_boundary():
    pages = ["""第六章 技术评分
运维方案：满分5分
覆盖日常巡检
需求符合度（3分）
提交接口兼容性报告
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "运维方案", "score": 5, "criteria": "提交接口兼容性报告", "quote": "运维方案：满分5分"},
        {"item": "需求符合度", "score": 3, "criteria": "提交接口兼容性报告", "quote": "需求符合度（3分）"},
    ], pages)
    assert [(row.item, row.score) for row in accepted] == [("需求符合度", 3.0)]
    assert len(rejected) == 1 and rejected[0]["item"] == "运维方案"


def test_three_column_combined_name_full_score_criteria_cell_starts_new_item():
    pages = ["""第六章 技术评分
| 技术部分 | 5 | 运维方案：覆盖日常巡检 |
| 技术部分 |  | 异地恢复演练 满分3分；提交数据库切换记录 |
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "运维方案", "score": 5, "criteria": "提交数据库切换记录",
         "quote": "| 技术部分 | 5 | 运维方案：覆盖日常巡检 |"},
    ], pages)
    assert not accepted
    assert rejected[0]["reason"] in {"criteria_not_in_source", "quote_not_found"}


def test_three_column_plain_criteria_continuation_still_extends_window():
    pages = ["""第六章 技术评分
| 技术部分 | 5 | 应急响应能力：提供应急预案 |
| 技术部分 |  | 安排全天候专人值守 |
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "应急响应能力", "score": 5, "criteria": "安排全天候专人值守",
         "quote": "| 技术部分 | 5 | 应急响应能力：提供应急预案 |"},
    ], pages)
    assert [(row.item, row.score) for row in accepted] == [("应急响应能力", 5.0)]


def test_trailing_score_only_table_row_is_continuation_not_partition_total():
    pages = ["""第六章 技术评分
| 技术部分 | 运维方案 | 提供日常巡检计划 |  |
| 技术部分 |  |  | 5 |
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "运维方案", "score": 5, "criteria": "提供日常巡检计划",
         "quote": "| 技术部分 | 运维方案 | 提供日常巡检计划 |  |"},
    ], pages)
    assert [(row.item, row.score) for row in accepted] == [("运维方案", 5.0)]


def test_real_partition_label_still_hard_boundary_after_cell_position_fix():
    pages = ["""第六章 技术评分
应急响应能力：满分5分
安排专人值守
及时组织调度
商务部分
提供企业营业执照复印件
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "应急响应能力", "score": 5, "criteria": "提供企业营业执照复印件", "quote": "及时组织调度"},
    ], pages)
    assert not accepted


def test_titleless_candidate_requires_explicit_score_equal_to_model_score():
    pages = ["""第六章 技术评分
应急响应能力（5分）
应急响应能力须在2小时内启动
3分
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "应急响应能力", "score": 2, "criteria": "在2小时内启动", "quote": "应急响应能力须在2小时内启动"},
    ], pages)
    assert not accepted
    assert rejected[0]["reason"] in {"score_conflicts_source", "score_not_in_source"}


def test_unnumbered_title_with_standalone_score_line_still_verifies():
    pages = ["""第六章 技术评分
运维方案：满分5分
异地恢复演练
3分
需覆盖数据库切换
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "异地恢复演练", "score": 3, "criteria": "需覆盖数据库切换", "quote": "异地恢复演练\n3分"},
    ], pages)
    assert [(row.item, row.score) for row in accepted] == [("异地恢复演练", 3.0)]


def test_partition_total_cell_in_non_first_column_is_hard_boundary():
    pages = ["""第六章 技术评分
运维响应能力
评分标准：安排专人值守
|  | 商务部分（20分） |  |
|  | 企业资质 | 提供营业执照 |
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "运维响应能力", "score": 20, "criteria": "安排专人值守", "quote": "运维响应能力"},
    ], pages)
    assert not accepted


def test_subject_predicate_scoring_condition_is_not_new_title():
    pages = ["""第六章 技术评分
应急响应能力
评分标准：具备应急指挥机制
响应时间符合要求满分5分
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "应急响应能力", "score": 5, "criteria": "具备应急指挥机制", "quote": "应急响应能力"},
    ], pages)
    assert [(row.item, row.score) for row in accepted] == [("应急响应能力", 5.0)]


def test_action_scoring_condition_cell_in_three_column_table_is_continuation():
    pages = ["""第六章 技术评分
| 技术部分 | 5 | 应急响应能力：提供应急预案 |
| 技术部分 |  | 提供有效演练记录满分5分；未提供不得分 |
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "应急响应能力", "score": 5, "criteria": "提供有效演练记录",
         "quote": "| 技术部分 | 5 | 应急响应能力：提供应急预案 |"},
    ], pages)
    assert [(row.item, row.score) for row in accepted] == [("应急响应能力", 5.0)]


def test_section_reference_in_criteria_is_not_partition_total():
    pages = ["""第六章 技术评分
| 技术部分 | 5 | 应急响应能力 | 提供应急预案，见招标文件技术部分2.1节 |
| 技术部分 |  | 安排全天候专人值守 |
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "应急响应能力", "score": 5, "criteria": "安排全天候专人值守",
         "quote": "| 技术部分 | 5 | 应急响应能力 | 提供应急预案，见招标文件技术部分2.1节 |"},
    ], pages)
    assert [(row.item, row.score) for row in accepted] == [("应急响应能力", 5.0)]


def test_inline_name_score_plain_text_is_attributable():
    pages = ["""第六章 技术评分
运维方案：满分5分
异地恢复演练 3分
需提交数据库切换记录，其中记录完整性最高1分
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "异地恢复演练", "score": 3, "criteria": "需提交数据库切换记录", "quote": "异地恢复演练 3分"},
    ], pages)
    assert [(row.item, row.score) for row in accepted] == [("异地恢复演练", 3.0)]


def test_multiline_window_keeps_per_line_score_cells():
    pages = ["""第六章 技术评分
| 技术部分 |  | 异地恢复演练 | 3 |
| 技术部分 |  |  | 需提交数据库切换记录，低档2分 |
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "异地恢复演练", "score": 3, "criteria": "需提交数据库切换记录",
         "quote": "| 技术部分 |  | 异地恢复演练 | 3 |"},
    ], pages)
    assert [(row.item, row.score) for row in accepted] == [("异地恢复演练", 3.0)]


def test_time_limit_and_sequence_negatives_hold_after_inline_recognition():
    pages = ["""第六章 技术评分
应急响应能力：满分5分
应急响应能力须在2小时内启动
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "应急响应能力", "score": 2, "criteria": "在2小时内启动", "quote": "应急响应能力须在2小时内启动"},
    ], pages)
    assert not accepted


def test_annotated_partition_title_cell_is_hard_boundary():
    pages = ["""第六章 技术评分
| 1 | 应急响应能力（5分） | 提供应急预案 |
|  | 商务部分（20分，分项见下） |  |
|  |  | 提供近三年审计报告 |
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "应急响应能力", "score": 5, "criteria": "提供近三年审计报告",
         "quote": "| 1 | 应急响应能力（5分） | 提供应急预案 |"},
    ], pages)
    assert not accepted
    assert rejected[0]["reason"] in {"criteria_not_in_source", "quote_not_found"}


def test_section_reference_still_not_partition_total_after_annotation_fix():
    test_section_reference_in_criteria_is_not_partition_total()


def test_scoring_condition_with_inline_score_is_not_score_evidence():
    pages = ["""第六章 技术评分
应急响应能力：满分5分
应急响应能力符合要求3分
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "应急响应能力", "score": 3, "criteria": "符合要求", "quote": "应急响应能力符合要求3分"},
    ], pages)
    assert not accepted


def test_neighbor_bare_named_score_title_is_item_boundary():
    pages = ["""第六章 技术评分
运维方案：满分5分
异地恢复演练 3分
需提交数据库切换记录
应急响应能力 2分
须安排全天候专人值守
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "异地恢复演练", "score": 3, "criteria": "须安排全天候专人值守", "quote": "异地恢复演练 3分"},
        {"item": "异地恢复演练", "score": 3, "criteria": "需提交数据库切换记录", "quote": "异地恢复演练 3分"},
    ], pages)
    assert [(row.item, row.score) for row in accepted] == [("异地恢复演练", 3.0)]
    assert len(rejected) == 1 and rejected[0]["reason"] == "criteria_not_in_source"


def test_split_parenthesized_score_across_lines_is_attributable():
    pages = ["""第六章 技术评分
运维方案：满分5分
异地恢复演练（
3分）
需提交数据库切换记录
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "异地恢复演练", "score": 3, "criteria": "需提交数据库切换记录", "quote": "异地恢复演练（\n3分）"},
    ], pages)
    assert [(row.item, row.score) for row in accepted] == [("异地恢复演练", 3.0)]


def test_quality_grade_lines_continue_parent_scoring_item():
    pages = ["""第六章 技术评分
应急预案 5分
内容详实5分
内容基本完整3分
其余情况0分
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "应急预案", "score": 5, "criteria": "内容基本完整3分", "quote": "应急预案 5分"},
    ], pages)
    assert [(row.item, row.score) for row in accepted] == [("应急预案", 5.0)]


def test_adjacent_independent_bare_score_items_still_boundary_after_grade_fix():
    pages = ["""第六章 技术评分
应急预案 5分
内容详实
响应时效 3分
须在2小时内启动
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "应急预案", "score": 5, "criteria": "须在2小时内启动", "quote": "应急预案 5分"},
    ], pages)
    assert not accepted


def test_response_timeliness_title_score_is_not_condition():
    pages = ["""第六章 技术评分
响应时效 5分
须在2小时内启动
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "响应时效", "score": 5, "criteria": "须在2小时内启动", "quote": "响应时效 5分"},
    ], pages)
    assert [(row.item, row.score) for row in accepted] == [("响应时效", 5.0)]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "响应时效", "score": 2, "criteria": "须在2小时内启动", "quote": "响应时效 5分"},
    ], pages)
    assert not accepted


def test_split_max_quantity_is_not_score():
    pages = ["""第六章 技术评分
备份恢复能力：满分5分
备份恢复能力须支持副本数最高
3份
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "备份恢复能力", "score": 3, "criteria": "支持副本数最高3份", "quote": "备份恢复能力须支持副本数最高\n3份"},
    ], pages)
    assert not accepted


def test_split_parenthesized_score_remains_valid_after_strict_max():
    test_split_parenthesized_score_across_lines_is_attributable()


def test_minutes_after_partition_name_are_not_partition_total():
    pages = ["""第六章 技术评分
| 1 | 现场演示 | 5 | 提供演示环境 |
|  |  | 技术部分20分钟内完成演示 |  |
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "现场演示", "score": 5, "criteria": "技术部分20分钟内完成演示",
         "quote": "| 1 | 现场演示 | 5 | 提供演示环境 |"},
    ], pages)
    assert [(row.item, row.score) for row in accepted] == [("现场演示", 5.0)]


def test_quality_noun_title_is_item_boundary_not_grade():
    pages = ["""第六章 技术评分
应急预案 5分
数据完整性 3分
须校验全部备份记录
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "数据完整性", "score": 3, "criteria": "须校验全部备份记录", "quote": "数据完整性 3分"},
        {"item": "应急预案", "score": 5, "criteria": "须校验全部备份记录", "quote": "应急预案 5分"},
    ], pages)
    assert [(row.item, row.score) for row in accepted] == [("数据完整性", 3.0)]
    assert len(rejected) == 1 and rejected[0]["item"] == "应急预案"


def test_quality_grade_continuations_still_hold_after_narrowing():
    test_quality_grade_lines_continue_parent_scoring_item()


def test_partition_total_with_parenthesized_annotation_after_score_is_boundary():
    pages = ["""第六章 技术评分
| 1 | 现场演示 | 5 | 提供演示环境 |
|  | 商务部分20分（分项见下） |  |
|  |  | 投标人须提交审计报告 |
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "现场演示", "score": 5, "criteria": "投标人须提交审计报告",
         "quote": "| 1 | 现场演示 | 5 | 提供演示环境 |"},
    ], pages)
    assert not accepted
    assert rejected[0]["reason"] in {"criteria_not_in_source", "quote_not_found"}


def test_minutes_exclusion_still_holds_after_paren_annotation_fix():
    test_minutes_after_partition_name_are_not_partition_total()


def test_quality_grade_with_evaluative_suffix_stays_continuation():
    pages = ["""第六章 技术评分
应急预案 5分
方案完整性高5分
内容基本完整3分
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "应急预案", "score": 5, "criteria": "内容基本完整3分", "quote": "应急预案 5分"},
    ], pages)
    assert [(row.item, row.score) for row in accepted] == [("应急预案", 5.0)]


def test_other_situation_noun_title_is_boundary():
    pages = ["""第六章 技术评分
应急预案 5分
其他情况说明 3分
须说明未覆盖的实施风险
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "其他情况说明", "score": 3, "criteria": "须说明未覆盖的实施风险", "quote": "其他情况说明 3分"},
    ], pages)
    assert [(row.item, row.score) for row in accepted] == [("其他情况说明", 3.0)]


def test_partition_comparison_condition_is_not_boundary():
    pages = ["""第六章 技术评分
| 1 | 现场演示 | 5 | 提供演示环境 |
|  |  | 技术部分20分（含20分）以上方可获得演示资格 |  |
"""]
    accepted, rejected = verify_llm_scoring_items([
        {"item": "现场演示", "score": 5, "criteria": "技术部分20分（含20分）以上方可获得演示资格",
         "quote": "| 1 | 现场演示 | 5 | 提供演示环境 |"},
    ], pages)
    assert [(row.item, row.score) for row in accepted] == [("现场演示", 5.0)]


def test_annotated_partition_suffix_remains_boundary():
    test_partition_total_with_parenthesized_annotation_after_score_is_boundary()
