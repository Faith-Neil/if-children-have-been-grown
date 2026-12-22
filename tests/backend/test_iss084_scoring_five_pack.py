# 为什么有这个文件：ISSUE-084 PR-1（BE-ISS084-T01）评分五件套层级树与评分 2 尾项的定向验收。
# 它解决什么问题：锁定四族序号层级解析与防误拆守卫、五件套抽取、双分部同名不互吞、
# 细分类别商务行分卷锁定、评分备注形式约束桥接 form_requirements 的跨行业通用行为。
# 全部样本合成虚构，断言只针对结构与行为，不写死单一行业业务词。

from __future__ import annotations

import sys
import pathlib

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "backend" / "bid-core"))

from icg.domain.scoring_table import (
    build_scoring_five_pack,
    parse_criteria_hierarchy,
    parse_scoring_tables,
    ScoringRow,
)


# ---------------------------------------------------------------- 层级树：四族序号
class TestParseCriteriaHierarchy:
    def test_family_a_chinese_paren_numerals(self):
        criteria = "评分内容：（一）架构设计合理（二）演练方案可行（三）监控体系覆盖全面"
        hierarchy = parse_criteria_hierarchy(criteria, 6.0)
        assert hierarchy["family"] == "A"
        titles = [sub["title"] for sub in hierarchy["sub_items"]]
        assert titles == ["架构设计合理", "演练方案可行", "监控体系覆盖全面"]

    def test_family_b_paren_digits(self):
        criteria = "方案包含（1）日常巡检（2）故障处理（3）应急保障，内容完整得满分"
        hierarchy = parse_criteria_hierarchy(criteria, 20.0)
        assert hierarchy["family"] == "B"
        titles = [sub["title"] for sub in hierarchy["sub_items"]]
        assert titles == ["日常巡检", "故障处理", "应急保障"]

    def test_family_c_circled_digits(self):
        criteria = "评审内容：①巡检计划合理②故障响应及时③应急保障有效"
        hierarchy = parse_criteria_hierarchy(criteria, 9.0)
        assert hierarchy["family"] == "C"
        assert len(hierarchy["sub_items"]) == 3

    def test_family_d_dunhao_and_dot_variants(self):
        for criteria in (
            "评分内容：1、架构设计合理；2、演练方案可行；3、监控体系全面",
            "要求如下：1. 架构设计合理。2. 演练方案可行。3. 监控体系覆盖。",
        ):
            hierarchy = parse_criteria_hierarchy(criteria, 6.0)
            assert hierarchy["family"] == "D", criteria
            assert len(hierarchy["sub_items"]) == 3, criteria

    def test_numeric_false_positives_rejected_by_guard(self):
        # 连续递增守卫：1.5倍/2.2.4条/7×24 等数值与条号绝不误拆为层级子项。
        for noise in (
            "依据2.2.4条执行；1.5倍加分不考虑；7×24小时响应",
            "按3.1.2节要求，版本号2.0以上",
        ):
            hierarchy = parse_criteria_hierarchy(noise, 4.0)
            assert hierarchy["sub_items"] == [], noise

    def test_non_consecutive_markers_rejected(self):
        # 序号必须从 1 或 2 起连续递增；（1）（3）（5）跳号不构成同级序列。
        hierarchy = parse_criteria_hierarchy("要点（1）巡检（3）应急（5）值守", 6.0)
        assert hierarchy["sub_items"] == []

    def test_embedded_sub_scores_extracted(self):
        criteria = "（1）日常巡检方案合理得2分（2）故障处理流程完整得2分（3）应急保障措施有效得2分"
        hierarchy = parse_criteria_hierarchy(criteria, 6.0)
        assert hierarchy["family"] == "B"
        scores = [sub.get("score") for sub in hierarchy["sub_items"]]
        assert scores == [2.0, 2.0, 2.0]

    def test_parent_summary_extracted_before_first_marker(self):
        criteria = "运维服务方案完整性评审：（一）巡检（二）故障（三）应急"
        hierarchy = parse_criteria_hierarchy(criteria, 6.0)
        assert hierarchy["parent_summary"]
        assert "运维服务方案" in hierarchy["parent_summary"] or "评审" in hierarchy["parent_summary"]

    def test_flat_criteria_yields_no_sub_items(self):
        hierarchy = parse_criteria_hierarchy("方案内容详尽合理，能够覆盖巡检要求", 20.0)
        assert hierarchy["sub_items"] == []
        assert hierarchy["family"] == ""


# ---------------------------------------------------------------- 五件套抽取
def _row(item: str, score: float, criteria: str, volume: str = "technical") -> ScoringRow:
    row = ScoringRow(item=item, score=score, criteria=criteria, category="", page=1, quote=criteria, volume=volume)
    return build_scoring_five_pack(row)


class TestBuildScoringFivePack:
    def test_required_phrases_from_sub_items(self):
        row = _row("运维方案", 12.0, "方案含（1）监控体系（2）告警体系（3）巡检体系，体系列表完整得满分")
        assert row.sub_items
        phrases = row.required_phrases
        assert "监控体系" in phrases
        assert "告警体系" in phrases

    def test_remarks_commitment_letter_zero_score(self):
        row = _row("运维方案", 20.0, "方案完整，须提供运维服务承诺函，否则不得分")
        kinds = [c["kind"] for c in row.remarks_constraints]
        assert "commitment_letter" in kinds
        letter = next(c for c in row.remarks_constraints if c["kind"] == "commitment_letter")
        assert letter.get("zero_score_if_missing") is True

    def test_remarks_seal_constraint(self):
        row = _row("实施方案", 10.0, "方案合理，复印件须加盖公章后扫描上传")
        kinds = [c["kind"] for c in row.remarks_constraints]
        assert "seal" in kinds

    def test_remarks_formal_deliverable(self):
        row = _row("产品指标", 8.0, "指标满足要求，须提供第三方检测机构出具的检测报告")
        kinds = [c["kind"] for c in row.remarks_constraints]
        assert "formal_deliverable" in kinds

    def test_cross_references_extracted(self):
        row = _row("技术方案", 15.0, "方案合理，详见第三章第二节的相关要求")
        assert row.cross_references
        assert any("第三章" in str(ref.get("target") or ref.get("text") or "") for ref in row.cross_references)

    def test_grading_rubric_zero_redlines(self):
        row = _row("运维方案", 20.0, "方案完整，缺项不得分")
        assert row.grading_rubric.get("type") == "zero_redlines" or row.grading_rubric.get("zero_redlines")

    def test_evidence_format_defaults_scheme_narrative_for_technical(self):
        row = _row("运维方案", 20.0, "方案内容详尽合理")
        assert "scheme_narrative" in row.evidence_format

    def test_five_pack_idempotent_preserves_explicit_values(self):
        row = _row("运维方案", 20.0, "（1）巡检（2）应急")
        original_phrases = list(row.required_phrases)
        again = build_scoring_five_pack(row)
        assert again.required_phrases == original_phrases
        assert again.sub_items == row.sub_items


# ---------------------------------------------------------------- §3.2 尾项：双分部去重与分卷锁定
TWO_PART_PAGES = ["""第六章 技术、商务及价格评分
技术部分（60分）
| 评审因素 | 评分标准 | 分值 |
| 团队配置 | 技术团队配置合理 | 4 |
| 运维服务方案 | 方案完整 | 20 |
商务部分（20分）
| 评审因素 | 评分标准 | 分值 |
| 团队配置 | 商务团队配置合理 | 4 |
| 交付计划 | 交付计划完整可执行 | 10 |
"""]


class TestPr80LeftoverFixes:
    def test_same_name_same_score_kept_per_volume(self):
        rows, _audit = parse_scoring_tables(TWO_PART_PAGES)
        team = [row for row in rows if row.item == "团队配置"]
        assert len(team) == 2
        assert {row.volume for row in team} == {"technical", "business"}

    def test_non_technical_rows_retained_with_volume(self):
        rows, audit = parse_scoring_tables(TWO_PART_PAGES)
        plan = [row for row in rows if row.item == "交付计划"]
        assert len(plan) == 1
        assert plan[0].volume == "business"
        assert audit["non_technical_rows"] >= 1
        # 兼容别名：旧审计消费者读取口径不变。
        assert audit["skipped_business"] == audit["non_technical_rows"]

    def test_part_name_locks_business_despite_neutral_category(self):
        pages = ["""第六章 技术、商务及价格评分
商务部分（20分）
| 评审因素 | 评分标准 | 分值 |
| 服务保障 | 服务保障措施完善 | 10 |
"""]
        rows, _audit = parse_scoring_tables(pages)
        service = [row for row in rows if row.item == "服务保障"]
        assert len(service) == 1
        assert service[0].volume == "business", "商务分区标签必须压过中性细分类别词"
        assert service[0].part_name == "商务部分"

    def test_technical_part_rows_stay_technical(self):
        rows, _audit = parse_scoring_tables(TWO_PART_PAGES)
        ops = [row for row in rows if row.item == "运维服务方案"]
        assert len(ops) == 1
        assert ops[0].volume == "technical"


# ---------------------------------------------------------------- 端到端：extract → requirements → digest 闭环
class TestApplyExtractIntegration:
    def _workflow(self, pages):
        from icg.domain.technical_clause_extract import apply_technical_extract
        workflow = {"requirements": {}, "files": {"main": {}}}
        apply_technical_extract(workflow, "main", pages, set(), model=None)
        return workflow

    def test_scoring_rows_carry_five_pack_into_requirements(self):
        pages = ["""第六章 技术评审
| 评审因素 | 评分标准 | 分值 |
| 运维服务方案 | 方案含（1）日常巡检（2）故障处理（3）应急保障，须提供承诺函，否则不得分 | 20 |
"""]
        workflow = self._workflow(pages)
        rows = [row for row in workflow["requirements"].values() if row.get("score_item") == "运维服务方案"]
        assert len(rows) == 1
        row = rows[0]
        assert len(row.get("sub_items") or []) == 3
        assert row.get("remarks_constraints")
        assert row.get("grading_rubric")

    def test_same_name_rows_not_merged_across_volumes(self):
        workflow = self._workflow(TWO_PART_PAGES)
        team = [row for row in workflow["requirements"].values() if row.get("score_item") == "团队配置"]
        assert len(team) == 2
        assert {row.get("scoring_volume") for row in team} == {"technical", "business"}

    def test_scoring_remark_commitment_bridged_into_form_requirements(self):
        pages = ["""第六章 技术评审
| 评审因素 | 评分标准 | 分值 |
| 运维服务方案 | 方案完整，须提供运维服务承诺函，否则不得分 | 20 |
"""]
        workflow = self._workflow(pages)
        forms = workflow.get("form_requirements") or []
        letters = [item for item in forms if item.get("genre") == "commitment_letter" and item.get("origin") == "scoring_remark"]
        assert letters, "评分备注承诺函必须注册进 form_requirements"
        assert any("运维服务方案" in (item.get("_linked_scoring_keys") or []) for item in letters)

    def test_digest_groups_carry_five_pack_and_backfill_scoring_ids(self):
        from icg.domain.technical_digest import build_digest
        pages = ["""第六章 技术评审
| 评审因素 | 评分标准 | 分值 |
| 运维服务方案 | 方案含（1）日常巡检（2）故障处理，须提供承诺函，否则不得分 | 20 |
"""]
        workflow = self._workflow(pages)
        digest = build_digest(workflow)
        group = next((item for item in digest["scoring"] if item["item"] == "运维服务方案"), None)
        assert group is not None
        assert len(group.get("sub_items") or []) == 2
        assert group.get("remarks_constraints")
        letters = [item for item in (workflow.get("form_requirements") or []) if item.get("genre") == "commitment_letter"]
        assert any(group["id"] in (item.get("linked_scoring_ids") or []) for item in letters), \
            "digest S 编号必须回填进形式要求 linked_scoring_ids"

    def test_mount_interception_blocks_business_rows(self):
        from icg.domain.technical_scope import is_mount_candidate
        workflow = self._workflow(TWO_PART_PAGES)
        business_rows = [row for row in workflow["requirements"].values() if row.get("scoring_volume") == "business"]
        assert business_rows
        assert all(not is_mount_candidate(row) for row in business_rows)
        retained = [row for row in workflow["requirements"].values() if row.get("score_item") == "交付计划"]
        assert retained, "商务评分行必须保留在行内（卷首评标索引表可见全量评分），仅拦截技术挂载"


# ---------------------------------------------------------------- 跨行业形态对照（医疗/工程/制造通用结构）
class TestCrossIndustryShapes:
    def test_engineering_shape_letters_and_grading(self):
        # 工程施工类：汉字序号族 + 扣分制赋分结构。
        criteria = "（一）施工组织设计合理（二）进度计划可行（三）安全保障措施完善，每缺一项扣2分"
        hierarchy = parse_criteria_hierarchy(criteria, 6.0)
        assert hierarchy["family"] == "A"
        assert len(hierarchy["sub_items"]) == 3

    def test_manufacturing_shape_paren_digits_with_scores(self):
        # 制造设备类：（1）（2）族 + 逐项赋分。
        criteria = "（1）设备选型合理得3分（2）备品备件方案完整得3分（3）维保响应及时得4分"
        hierarchy = parse_criteria_hierarchy(criteria, 10.0)
        assert hierarchy["family"] == "B"
        assert [sub.get("score") for sub in hierarchy["sub_items"]] == [3.0, 3.0, 4.0]


# ---------------------------------------------------------------- PR-1 封板回归（Devin Review 7 缺陷 + CI 断言升级）
class TestBoardingRegressions:
    def _workflow(self, pages):
        from icg.domain.technical_clause_extract import apply_technical_extract
        workflow = {"requirements": {}, "files": {"main": {}}, "facts": {}, "conflicts": {}}
        apply_technical_extract(workflow, "main", pages, set(), model=None)
        return workflow

    # ---- 封板 5：备注列显式映射，独立传给备注/证据提取器并注册进 form_requirements
    def test_remarks_column_extracted_and_bridged_to_form_requirements(self):
        pages = ["""第六章 技术评审
| 评审因素 | 评分标准 | 备注 | 分值 |
| 运维服务方案 | 覆盖巡检与应急保障 | 须提供承诺函，否则不得分 | 20 |
| 实施方案 | 实施步骤完整可执行 |  | 10 |
"""]
        rows, _audit = parse_scoring_tables(pages)
        by_item = {row.item: row for row in rows}
        assert "运维服务方案" in by_item and "实施方案" in by_item
        letter_row = by_item["运维服务方案"]
        assert letter_row.remarks == "须提供承诺函，否则不得分"
        assert any(c["kind"] == "commitment_letter" and c["zero_score_if_missing"] for c in letter_row.remarks_constraints), \
            "备注列硬约束必须进五件套 remarks_constraints"
        # 空白备注不继承上一行：实施方案行备注为空、无约束
        assert by_item["实施方案"].remarks == ""
        assert not by_item["实施方案"].remarks_constraints
        # 备注绝不混入分值解析：两行分值仍各为 20/10，不被「不得分」等文本干扰
        assert letter_row.score == 20.0
        assert by_item["实施方案"].score == 10.0
        # 集成闭环：提取后备注约束自动注册进 form_requirements
        workflow = self._workflow(pages)
        letters = [item for item in (workflow.get("form_requirements") or []) if item.get("genre") == "commitment_letter"]
        assert letters, "评分备注承诺函约束必须注册进 form_requirements"
        assert any("承诺函" in str(item.get("title") or "") or any("承诺函" in m for m in item.get("body_mandates") or []) for item in letters)

    def test_remarks_column_after_score_column_never_pollutes_score(self):
        # 备注列在分值列之后的变体：备注不进 extra_cells、不并入 criteria、不触发误析分值。
        pages = ["""第六章 技术评审
| 评审因素 | 评分标准 | 分值 | 备注 |
| 运维服务方案 | 覆盖巡检与应急保障 | 20 | 须提供检测报告，否则不得分 |
"""]
        rows, _audit = parse_scoring_tables(pages)
        assert len(rows) == 1
        row = rows[0]
        assert row.score == 20.0
        assert row.remarks == "须提供检测报告，否则不得分"
        assert "检测报告" not in row.criteria
        assert any(c["kind"] == "formal_deliverable" for c in row.remarks_constraints)

    # ---- 封板 8：part_context 先于首次 annotate 绑定
    def test_business_part_price_formula_item_stays_business(self):
        pages = ["""第六章 评分办法
商务部分（30分）
| 评审因素 | 评分标准 | 分值 |
| 价格评估 | 按评标基准价偏差率计算得分 | 30 |
"""]
        rows, _audit = parse_scoring_tables(pages)
        assert len(rows) == 1
        assert rows[0].volume == "business", \
            "商务部分分区标签必须先于首次 annotate 绑定，公式语义不得抢先把行粘成 price"
        assert rows[0].part_name == "商务部分"

    # ---- 封板 2：plan_merges 分组纳入 scoring_volume
    def test_after_extraction_never_rejects_cross_volume_same_name_rows(self):
        pages = ["""第六章 评分办法
| 评审因素 | 评分标准 | 分值 |
| 团队配置 | 团队结构完整、职责分工明确，综合评审 | 4 |
商务部分（20分）
| 评审因素 | 评分标准 | 分值 |
| 团队配置 | 团队结构完整、职责分工明确，综合评审 | 4 |
"""]
        workflow = self._workflow(pages)
        scoring = [row for row in workflow["requirements"].values()
                   if str(row.get("score_item") or "") == "团队配置"]
        assert len(scoring) == 2, "提取侧同名同分双卷行应各自独立成行"
        assert {str(row.get("scoring_volume")) for row in scoring} == {"technical", "business"}
        from icg.domain.parse_decisions import after_extraction
        after_extraction(workflow, set(workflow["requirements"]), set(), "2026-12-22T00:00:00+08:00")
        alive = [row for row in scoring
                 if row.get("status") != "rejected" and not row.get("merged_into")]
        assert len(alive) == 2, "不同 scoring_volume 的同名评分行绝不合并拒收"

    def test_after_extraction_still_merges_same_volume_duplicates(self):
        # 同卷重复抽取仍正常合并（分卷分组不破坏既有去重语义）。
        pages = ["""第六章 技术评审
| 评审因素 | 评分标准 | 分值 |
| 团队配置 | 团队结构完整、职责分工明确，综合评审 | 4 |
第七章 技术评分细则
| 评审因素 | 评分标准 | 分值 |
| 团队配置 | 团队结构完整、职责分工明确，综合评审 | 4 |
"""]
        workflow = self._workflow(pages)
        scoring = [row for row in workflow["requirements"].values()
                   if str(row.get("score_item") or "") == "团队配置"]
        from icg.domain.parse_decisions import after_extraction
        after_extraction(workflow, set(workflow["requirements"]), set(), "2026-12-22T00:00:00+08:00")
        alive = [row for row in scoring
                 if row.get("status") != "rejected" and not row.get("merged_into")]
        assert len(alive) <= max(1, len(scoring) - 1) or len(scoring) == 1, \
            "同卷重复评分行仍应合并去重"

    # ---- 封板 3：缺失门禁只统计技术评分行
    def test_business_scoring_table_does_not_mask_technical_missing_gate(self):
        pages = ["""第六章 商务评审
| 评审因素 | 评分标准 | 分值 |
| 交付计划 | 交付计划完整可执行 | 10 |
"""]
        workflow = self._workflow(pages)
        assert workflow.get("scoring_extract_missing") is True, \
            "只有商务评分行、零技术评分行时缺失门禁必须仍然触发"
        audit = workflow.get("scoring_extract_audit") or {}
        assert audit.get("technical_scoring_rows") == 0
        assert audit.get("scoring_rows") >= 1, "全量计数仍可见商务行（审计口径不丢行）"
        # 商务行本身仍保留在库
        assert any(row.get("scoring_volume") == "business" for row in workflow["requirements"].values())

    def test_technical_scoring_rows_relax_missing_gate(self):
        pages = ["""第六章 技术评审
| 评审因素 | 评分标准 | 分值 |
| 运维服务方案 | 覆盖巡检与应急保障 | 20 |
商务部分（10分）
| 评审因素 | 评分标准 | 分值 |
| 交付计划 | 交付计划完整可执行 | 10 |
"""]
        workflow = self._workflow(pages)
        assert workflow.get("scoring_extract_missing") is False
        audit = workflow.get("scoring_extract_audit") or {}
        assert audit.get("technical_scoring_rows") >= 1
