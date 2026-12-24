# 为什么有这个文件：ISSUE-084 三行业真机终验 P0-2/P0-3/P1-3 评分链路修复的脱敏回归。
# 它解决什么问题：拼接格（项名＋合计分值＋细则一格装下）拆分、商务资质评分表三分流、
# OCR 分值噪声（1OO分）与合并行延续、双源评分行去重、加分制流水句子项——全部用
# 合成中文夹具固定行为，不含任何真实客户/项目专名。

from __future__ import annotations

import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "backend" / "bid-core"))

from icg.domain.scoring_table import (
    canonical_scoring_item,
    normalize_score_ocr,
    parse_criteria_hierarchy,
    parse_score,
    parse_scoring_tables,
    scoring_item_key,
    scoring_volume,
    split_scoring_item_text,
)


# ---------------------------------------------------------------- 拼接格拆分
class TestSplitScoringItemText:
    def test_total_marker_concatenated_cell_splits_clean_item_and_detail(self):
        item, detail = split_scoring_item_text(
            "运维服务需求，合计30分 数据库每月巡检，加10分；服务增加1个月，加10分；服务增加2个月及以上，加20分。"
        )
        assert item == "运维服务需求"
        assert "加10分" in detail and "合计" not in detail

    def test_colon_subject_form_splits_leading_noun(self):
        item, detail = split_scoring_item_text(
            "合同案例：近五年，50万以上类似项目合同案例综合评分，合计35分： 1）50万-100万，每个3分。"
        )
        assert item == "合同案例"
        assert "近五年" in detail

    def test_digit_amount_boundary_recovers_subject(self):
        item, _detail = split_scoring_item_text(
            "注册资本500万-1000万（含1000万）得分5分。注册资本1000万-1500万（含1500万），得分10分。"
        )
        assert item == "注册资本"

    def test_embedded_paren_score_marks_item_boundary(self):
        assert canonical_scoring_item("服务方案的完整性、合理性、针对性（14分）") == "服务方案的完整性、合理性、针对性"
        assert canonical_scoring_item("服务承诺（5分）") == "服务承诺"

    def test_clean_item_names_pass_through_untouched(self):
        for clean in ("服务方案", "重保驻场服务", "拟派技术人员经验", "服务质量保证措施-服务规范措施", "3年运维服务方案"):
            assert canonical_scoring_item(clean) == clean, clean

    def test_ascii_comma_variant_of_total_marker(self):
        item, _detail = split_scoring_item_text("拟派技术人员经验,合计20分 提供拟派团队人员证明材料，每项0.5分。")
        assert item == "拟派技术人员经验"

    def test_scoring_item_key_unifies_concatenated_and_clean_variants(self):
        messy = "运维服务需求，合计30分 数据库每月巡检，加10分；服务增加1个月，加10分"
        assert scoring_item_key(messy) == scoring_item_key("运维服务需求")


# ---------------------------------------------------------------- OCR 分值归一
class TestScoreOcrNormalization:
    def test_letter_o_inside_score_token_becomes_zero(self):
        assert normalize_score_ocr("（总分1OO分）") == "（总分100分）"
        assert parse_score("1OO分") == 100.0
        assert parse_score("（1OO分）") == 100.0

    def test_letter_o_outside_score_context_untouched(self):
        assert normalize_score_ocr("偏差率=1OO×(投标报价)") == "偏差率=1OO×(投标报价)"
        assert normalize_score_ocr("ISO20000认证") == "ISO20000认证"

    def test_pure_letter_token_not_normalized(self):
        assert normalize_score_ocr("OO分") == "OO分"


# ---------------------------------------------------------------- 商务资质表三分流
BUSINESS_TABLE_PAGES = ["""第三章 评标办法
2方案服务评分表
| 序号 | 评审因素 | 分值 | 满分 |
| 1 | 运维服务需求，合计30分 每月巡检，加10分；服务增加1个月，加10分；服务增加2个月及以上，加20分。 | 30分 | 100分 |
| 2 | 服务方案，合计30分 供应商提供的运维服务方案全面、准确、可行，得20-30分；较为全面，得10-20分。 | 30分 | 100分 |
3.商务资质评分表
| 序号 | 评审因素 | 分值 | 总分 |
| 1 | 注册资本500万-1000万（含1000万）得分5分。注册资本1000万-1500万（含1500万），得分10分。注册资本1500万以上，得分20分。 | 20分 | 100分 |
| 2 | 合同案例：近五年类似项目合同案例综合评分，合计35分： 1）50万-100万，每个3分。2）100万以上，每个5分。 | 35分 | 100分 |
| 3 | 人员资质：本项目实施人员需提供相应的专业证书，合计20分： 中级证书2分、高级证书4分。 | 20分 | 100分 |
| 4 | 体系资质，供应商提供相应的服务和技术资质，合计25分： 初级资质每个2分、高级资质每个5分。 | 25分 | 100分 |
"""]


class TestBusinessQualificationVolume:
    def test_business_table_title_locks_all_rows_business(self):
        rows, _audit = parse_scoring_tables(BUSINESS_TABLE_PAGES)
        by_item = {row.item: row for row in rows}
        for expected_business in ("注册资本", "合同案例", "人员资质", "体系资质"):
            assert expected_business in by_item, f"漏行：{expected_business}"
            assert by_item[expected_business].volume == "business", (
                expected_business, by_item[expected_business].volume,
            )

    def test_technical_table_rows_stay_technical(self):
        rows, _audit = parse_scoring_tables(BUSINESS_TABLE_PAGES)
        by_item = {row.item: row for row in rows}
        assert by_item["运维服务需求"].volume == "technical"
        assert by_item["服务方案"].volume == "technical"

    def test_concatenated_rows_split_clean_items_at_parse_time(self):
        rows, _audit = parse_scoring_tables(BUSINESS_TABLE_PAGES)
        items = {row.item for row in rows}
        assert "运维服务需求" in items
        assert not any("合计" in item for item in items), "拼接分值汇总不得残留在项名里"

    def test_business_subject_not_reversed_by_service_words(self):
        assert scoring_volume("体系资质，供应商提供相应的服务和技术资质") == "business"
        assert scoring_volume("人员资质") == "business"
        assert scoring_volume("合同案例") == "business"
        assert scoring_volume("注册资本") == "business"

    def test_explicit_technical_part_guard_keeps_technical_rows(self):
        assert scoring_volume("人员配置", "团队人员配置合理性评审", "", "", "技术部分") == "technical"

    def test_additive_subitems_extracted_from_concatenated_detail(self):
        rows, _audit = parse_scoring_tables(BUSINESS_TABLE_PAGES)
        demand = [row for row in rows if row.item == "运维服务需求"]
        assert len(demand) == 1
        subs = demand[0].sub_items
        assert len(subs) == 3
        assert [sub["score"] for sub in subs] == [10.0, 10.0, 20.0]
        assert any("巡检" in sub["title"] for sub in subs)


# ---------------------------------------------------------------- 加分制流水句与编号列举共存
class TestAdditiveFlowingHierarchy:
    def test_additive_family_e_segments(self):
        hierarchy = parse_criteria_hierarchy(
            "数据库每月巡检，加10分；服务增加1个月，加10分；服务增加2个月及以上，加20分"
        )
        assert hierarchy["family"] == "E"
        assert [sub["score"] for sub in hierarchy["sub_items"]] == [10.0, 10.0, 20.0]

    def test_additive_with_leading_intro_parent(self):
        hierarchy = parse_criteria_hierarchy(
            "按以下内容累计加分：月度巡检，加10分；季度巡检，加20分"
        )
        assert hierarchy["family"] == "E"
        assert "累计加分" in hierarchy["parent_summary"]

    def test_tiered_gain_scores_never_split(self):
        hierarchy = parse_criteria_hierarchy(
            "方案全面准确，得20-30分；方案较为全面，得10-20分；方案一般，得0-10分"
        )
        assert hierarchy["sub_items"] == []

    def test_deduction_rules_never_split(self):
        hierarchy = parse_criteria_hierarchy(
            "每缺少一项内容扣2分；每有一处错误扣1分，扣完为止"
        )
        assert hierarchy["sub_items"] == []

    def test_numbered_family_still_wins_over_additive(self):
        hierarchy = parse_criteria_hierarchy(
            "按以下内容评审：1、日常巡检方案（0-2分）；2、系统调优方案（0-2分）；3、数据备份方案（0-2分）。"
        )
        assert hierarchy["family"] == "D"
        assert len(hierarchy["sub_items"]) == 3


# ---------------------------------------------------------------- 合并行延续（状态机）
class TestMergedCellContinuation:
    def test_split_score_line_merges_with_bare_title_above(self):
        from icg.domain.technical_clause_extract import extract_scoring_rows
        pages = ["""第三章 评标办法
条款号 | 评分因素 | 评分标准
技术部分
（30分）
服务承诺
（5分）
投标人承诺在服务过程中具备故障解决能力的得5分。
"""
        ]
        rows = extract_scoring_rows(pages)
        promise = [row for row in rows if row.text == "服务承诺"]
        assert len(promise) == 1, [row.text for row in rows]
        assert promise[0].extra.get("score") == 5.0

    def test_part_total_label_never_becomes_scoring_item(self):
        from icg.domain.technical_clause_extract import extract_scoring_rows
        pages = ["""第三章 评标办法
条款号 | 评分因素 | 评分标准
技术部分
（30分）
服务方案对信息系统的理解（4分）
评标委员会对理解详尽程度在0-4分独立评审。
"""
        ]
        rows = extract_scoring_rows(pages)
        assert not any(row.text in ("技术部分", "商务部分", "价格部分") for row in rows)

    def test_ocr_noise_score_row_not_lost(self):
        from icg.domain.technical_clause_extract import extract_scoring_rows
        pages = ["""评标办法前附表
条款号 | 评分因素 | 评分标准
技术部分（1OO分）
运维服务方案（3O分）
评标委员会按方案完整性独立评审。
"""
        ]
        rows = extract_scoring_rows(pages)
        plan = [row for row in rows if "运维服务方案" in row.text]
        assert len(plan) == 1
        assert plan[0].extra.get("score") == 30.0


# ---------------------------------------------------------------- 双源评分行去重（digest）
def _digest_workflow(requirements_rows: list[dict], pages: list[str]) -> dict:
    reqs = {}
    for index, row in enumerate(requirements_rows, start=1):
        row = dict(row)
        row.setdefault("id", f"req-{index:03d}")
        row.setdefault("technical_clause", True)
        reqs[row["id"]] = row
    return {
        "requirements": reqs,
        "files": {"main": {"pages": [{"text": page} for page in pages]}},
    }


class TestDualSourceDigestMerge:
    def test_concatenated_and_clean_rows_merge_into_single_group(self):
        """同一评分项的拼接格变体与干净回补行并为一个规范项，杜绝 S-03,S-03 重复挂载。"""
        from icg.domain.technical_digest import build_digest
        pages = ["""第三章 评标办法
2方案服务评分表
| 序号 | 评审因素 | 分值 | 满分 |
| 1 | 运维服务需求，合计30分 每月巡检，加10分；服务增加1个月，加10分；服务增加2个月及以上，加20分。 | 30分 | 100分 |
| 2 | 服务方案，合计30分 服务方案全面、准确、可行，得20-30分；较为全面，得10-20分。 | 30分 | 100分 |
"""
        ]
        workflow = _digest_workflow([], pages)
        digest = build_digest(workflow)
        items = [group["item"] for group in digest["scoring"]]
        assert items.count("运维服务需求") == 1, items
        assert items.count("服务方案") == 1, items
        assert len(items) == len(set(items)), f"评分项重复挂载：{items}"

    def test_legacy_concatenated_requirement_row_merges_with_recovered_clean_row(self):
        """存量拼接行（模型/旧解析产物）与回补干净行同键合并，criteria/points 互补不丢。"""
        from icg.domain.technical_digest import build_digest
        pages = ["""第三章 评标办法
2方案服务评分表
| 序号 | 评审因素 | 分值 | 满分 |
| 1 | 运维服务需求，合计30分 每月巡检，加10分；服务增加1个月，加10分；服务增加2个月及以上，加20分。 | 30分 | 100分 |
"""
        ]
        legacy_row = {
            "text": "运维服务需求，合计30分 每月巡检，加10分",
            "section_kind": "scoring",
            "score_item": "运维服务需求，合计30分 每月巡检，加10分",
            "score": 30.0,
            "criteria": "",
            "source": {"quote": "1 | 运维服务需求，合计30分 每月巡检，加10分 | 30分 | 100分", "page": 3},
        }
        workflow = _digest_workflow([legacy_row], pages)
        digest = build_digest(workflow)
        demand = [group for group in digest["scoring"] if group["item"] == "运维服务需求"]
        assert len(demand) == 1, [group["item"] for group in digest["scoring"]]
        assert "加10分" in str(demand[0].get("criteria") or "")

    def test_same_name_different_volumes_stay_separate(self):
        from icg.domain.technical_digest import build_digest
        rows = [
            {
                "text": "团队配置", "section_kind": "scoring", "score_item": "团队配置",
                "score": 4.0, "scoring_volume": "technical",
                "source": {"quote": "1 | 团队配置（4分） | 4 |", "page": 5},
            },
            {
                "text": "团队配置", "section_kind": "scoring", "score_item": "团队配置",
                "score": 4.0, "scoring_volume": "business",
                "source": {"quote": "3 | 团队配置（4分） | 4 |", "page": 6},
            },
        ]
        workflow = _digest_workflow(rows, [])
        digest = build_digest(workflow)
        # 商务行本就不进技术 digest；关键是技术行不被吞、键隔离逻辑不串卷。
        technical = [group for group in digest["scoring"] if group["item"] == "团队配置"]
        assert len(technical) == 1
        assert technical[0]["volume"] == "technical"

    def test_points_from_both_sources_accumulate_in_one_group(self):
        from icg.domain.technical_digest import build_digest
        pages = ["""第三章 评标办法
2方案服务评分表
| 序号 | 评审因素 | 分值 | 满分 |
| 1 | 运维服务需求，合计30分 每月巡检，加10分；服务增加1个月，加10分。 | 30分 | 100分 |
"""
        ]
        rows = [
            {
                "text": "每月巡检", "section_kind": "scoring", "score_item": "运维服务需求",
                "score_point": True, "score": None,
                "source": {"quote": "每月巡检，加10分", "page": 3},
            },
        ]
        workflow = _digest_workflow(rows, pages)
        digest = build_digest(workflow)
        demand = [group for group in digest["scoring"] if group["item"] == "运维服务需求"]
        assert len(demand) == 1
        assert len(demand[0]["points"]) >= 1
