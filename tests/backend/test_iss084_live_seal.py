# 为什么有这个文件：ISSUE-084 真机终验 hotfix 封板轮（PR #87 Devin Review 6 项回归）的脱敏回归。
# 它解决什么问题：账本回读加分型评分 SLA 升格、商务表状态机复制技术评分项、带冒号独立评分项
# 截断合并、版本号清单被重编破坏、空分值列退化为条件分、键值双列 SLA 表格漏提取——全部用
# 合成中文夹具固定行为，不含任何真实客户/项目专名。

from __future__ import annotations

import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "backend" / "bid-core"))

from icg.domain.evidence_gate import sla_baseline_slots, sla_deviation_hits
from icg.domain.metric_slots import sla_slots
from icg.domain.scoring_table import split_scoring_item_text


# ---------------------------------------------------------------- 1. 账本回读评分/加分排除
class TestLedgerRereadScoringExclusion:
    def test_bonus_scoring_row_never_becomes_mandatory_baseline(self):
        """招标硬性 30 分钟响应 + 评分加分项 15 分钟：账本引用评分行不得把 15 分钟塞进强制底线。"""
        scoring_line = "应急响应速度评分：15分钟内响应的，加5分。"
        workflow = {
            "files": {"f": {"file_role": "tender", "pages": [
                {"text": "接到通知后30分钟内电话响应。\n" + scoring_line},
            ]}},
            "requirements": {"req-bonus": {
                "id": "req-bonus", "technical_clause": True, "text": scoring_line,
                "source": {"quote": scoring_line},
            }},
            "technical_facts": {"commitment_ledger": {"entries": [{
                "commitment_key": "sla.response", "tier": "T0",
                "frozen_value": "15分钟内响应",
                "tender_baseline": {"value": "15分钟内响应", "quote": scoring_line},
                "source_requirement_ids": ["req-bonus"],
            }], "version": 1}},
        }
        baseline = sla_baseline_slots(workflow)
        assert not any(slot.dimension == "response" and slot.value.low == 15 for slot in baseline), \
            "加分型评分行不得升格为强制底线"
        assert any(slot.dimension == "response" and slot.value.low == 30 for slot in baseline)
        assert sla_deviation_hits("接到通知后30分钟内电话响应。", workflow=workflow) == []
        assert sla_deviation_hits("接到通知后45分钟内电话响应。", workflow=workflow), \
            "弱于硬性 30 分钟底线的 45 分钟承诺仍必须阻断"

    def test_hard_sla_ledger_reread_still_intercepts(self):
        """独立硬性 SLA 承诺（非评分行）的账本回读拦截能力保持有效。"""
        hard_line = "接到通知后15分钟内电话响应。"
        workflow = {
            "files": {"f": {"file_role": "tender", "pages": [{"text": hard_line}]}},
            "requirements": {"req-hard": {
                "id": "req-hard", "technical_clause": True, "text": hard_line,
                "source": {"quote": hard_line},
            }},
            "technical_facts": {"commitment_ledger": {"entries": [{
                "commitment_key": "sla.response", "tier": "T0",
                "frozen_value": "15分钟内电话响应",
                "tender_baseline": {"value": "15分钟内电话响应", "quote": hard_line},
                "source_requirement_ids": ["req-hard"],
            }], "version": 1}},
        }
        assert sla_deviation_hits("接到通知后30分钟内电话响应。", workflow=workflow), \
            "弱于硬性 15 分钟底线的承诺必须阻断"
        assert sla_deviation_hits("接到通知后15分钟内电话响应。", workflow=workflow) == []


# ---------------------------------------------------------------- 2. 商务表状态机分卷上下文
class TestBusinessTableStateMachineVolume:
    def test_business_scoring_table_yields_single_business_row(self):
        from icg.domain.technical_clause_extract import extract_scoring_rows
        pages = ["""一、商务评分表
| 序号 | 评分因素 | 分值 | 评分标准 |
| 1 | 服务保障方案（5分） | 5 | 方案合理可行的，得5分 |
"""]
        rows = extract_scoring_rows(pages)
        matched = [row for row in rows if "服务保障方案" in str(row.extra.get("score_item") or row.text)]
        volumes = sorted({str(row.extra.get("volume") or "") for row in matched})
        assert len(matched) == 1, [(row.extra.get("score_item"), row.extra.get("volume"), row.extract_source) for row in rows]
        assert volumes == ["business"], f"商务评分表行不得复制出 technical 行：{volumes}"
        assert matched[0].extra.get("score") == 5.0

    def test_cross_volume_same_name_rows_stay_independent(self):
        from icg.domain.technical_clause_extract import extract_scoring_rows
        pages = ["""一、商务评分表
| 序号 | 评分因素 | 分值 | 评分标准 |
| 1 | 团队配置（5分） | 5 | 人员齐备的，得5分 |
二、技术评分表
| 序号 | 评分因素 | 分值 | 评分标准 |
| 1 | 团队配置（4分） | 4 | 配置合理的，得4分 |
"""]
        rows = extract_scoring_rows(pages)
        matched = [row for row in rows if "团队配置" in str(row.extra.get("score_item") or row.text)]
        volumes = sorted({str(row.extra.get("volume") or "") for row in matched})
        assert volumes == ["business", "technical"], [(row.extra.get("score_item"), row.extra.get("volume")) for row in matched]
        assert len(matched) == 2, "真正跨卷同名行必须各自独立"


# ---------------------------------------------------------------- 3. 冒号独立评分项不得截断合并
class TestColonSubtitleItems:
    def test_short_subtitle_tail_is_not_stripped(self):
        item1, _detail1 = split_scoring_item_text("技术能力：接口规范")
        item2, _detail2 = split_scoring_item_text("技术能力：兼容要求")
        assert item1 != item2, "带冒号区分的独立评分项不得截成同一键"
        assert "接口规范" in item1 and "兼容要求" in item2

    def test_scoring_detail_tail_still_strips(self):
        """冒号后段具备明确评分细则证据时保持既有拆分行为。"""
        item, detail = split_scoring_item_text("合同案例：近五年每提供一个合同案例得3分，满分15分")
        assert item == "合同案例"
        assert "得3分" in detail or "合同案例" not in detail

    def test_digest_keeps_colon_items_independent_with_scores(self):
        from icg.domain.technical_digest import build_digest
        pages = ["""第三章 评标办法
2技术评分表
| 序号 | 评审因素 | 分值 | 评分标准 |
| 1 | 技术能力：接口规范 | 2 | 接口规范满足要求的得分 |
| 2 | 技术能力：兼容要求 | 3 | 兼容要求满足要求的得分 |
"""]
        workflow = {"files": {"f": {"file_role": "tender", "pages": [{"text": pages[0], "page": 1}]}}, "requirements": {}}
        digest = build_digest(workflow)
        colon_items = [group for group in digest["scoring"] if "接口规范" in group["item"] or "兼容要求" in group["item"]]
        assert len(colon_items) == 2, [group["item"] for group in digest["scoring"]]
        scores = sorted(float(group.get("score") or 0) for group in colon_items)
        assert scores == [2.0, 3.0], f"各自总分必须保留：{scores}"


# ---------------------------------------------------------------- 4. 版本号清单严禁被重编破坏
class TestRenumberVersionListSafety:
    def test_version_list_lines_survive_renumbering(self):
        from icg.domain.export_sanitizer import renumber_embedded_subheadings
        body = (
            "2.1.1 巡检安排\n\n正文内容。\n\n工具版本清单：\n"
            "2.3.4 数据库客户端\n5.6.1 备份工具\n\n1.1.2 故障处理\n\n更多内容。"
        )
        out = renumber_embedded_subheadings(body, "1.1")
        assert "2.3.4 数据库客户端" in out, "版本号清单行严禁改写"
        assert "5.6.1 备份工具" in out, "版本号清单行严禁改写"
        assert "1.1.1 巡检安排" in out, "错号小节标题仍须归一重编"
        assert "1.1.2 故障处理" in out
        assert "1.1.3" not in out

    def test_migration_preserves_versions_and_renumbers_headings(self):
        from icg.domain.technical_outline import migrate_outline_content
        old_headings = [
            {"level": 2, "number": "2.1", "title": "巡检方案", "task_id": "task-x"},
        ]
        old_content = (
            "2.1 巡检方案\n\n"
            "2.1.1 巡检安排\n\n正文内容。\n\n工具版本清单：\n"
            "2.3.4 数据库客户端\n5.6.1 备份工具\n\n2.1.2 故障处理\n\n更多内容。\n"
        )
        cleaned = [
            {"level": 2, "number": "1.1", "title": "巡检方案", "task_id": "task-x",
             "requirement_ids": ["r1"], "score_refs": [], "mount_ids": [], "constraint_ids": []},
        ]
        skeleton = "1 综合方案\n\n1.1 巡检方案\n"
        result = migrate_outline_content(old_content, {"headings": old_headings}, cleaned, skeleton)
        migrated = str(result.get("text") or "")
        assert "2.3.4 数据库客户端" in migrated, migrated
        assert "5.6.1 备份工具" in migrated
        assert "1.1.1 巡检安排" in migrated
        assert "1.1.2 故障处理" in migrated


# ---------------------------------------------------------------- 5. 空分值列优先标题边界总分
class TestBoundaryTotalScorePriority:
    def test_empty_score_column_prefers_title_total_over_additive_condition(self):
        from icg.domain.scoring_table import _row_from_cells
        col_map = {"number": 0, "factor": 1, "score": 2, "criteria": 3}
        cells = ["1", "培训服务方案（10分）每增加一项培训得2分", "", "培训方案合理的得分"]
        row, _values = _row_from_cells(cells, col_map, {}, 1, "1 | 培训服务方案（10分）每增加一项培训得2分 |  | 培训方案合理的得分")
        assert row is not None
        assert row.score == 10.0, f"标题边界总分必须优先于单条加分条件分，实际 {row.score}"

    def test_explicit_score_column_still_wins(self):
        from icg.domain.scoring_table import _row_from_cells
        col_map = {"number": 0, "factor": 1, "score": 2, "criteria": 3}
        cells = ["1", "培训服务方案（10分）每增加一项培训得2分", "8", "培训方案合理的得分"]
        row, _values = _row_from_cells(cells, col_map, {}, 1, "1 | 培训服务方案（10分）| 8 | 培训方案合理的得分")
        assert row is not None and row.score == 8.0


# ---------------------------------------------------------------- 6. 键值双列 SLA 表格结构化提取
class TestTwoColumnSlaTables:
    def test_two_column_label_value_binds(self):
        slots = sla_slots("| 响应时限 | 30分钟 |")
        assert any(slot.dimension == "response" and slot.value.low == 30 for slot in slots), \
            [(slot.dimension, slot.severity, slot.value.low) for slot in slots]

    def test_bid_two_column_weaker_than_body_baseline_blocked(self):
        workflow = {
            "files": {"f": {"file_role": "tender", "pages": [{"text": "15分钟内电话响应。"}]}},
            "technical_facts": {"commitment_ledger": {"entries": [], "version": 1}},
        }
        hits = sla_deviation_hits("| 响应时限 | 30分钟 |", workflow=workflow)
        assert hits, "投标双列表 30 分钟弱于招标正文 15 分钟必须阻断"

    def test_tender_two_column_baseline_blocks_weak_body(self):
        workflow = {
            "files": {"f": {"file_role": "tender", "pages": [{"text": "| 响应时限 | 15分钟 |"}]}},
            "technical_facts": {"commitment_ledger": {"entries": [], "version": 1}},
        }
        hits = sla_deviation_hits("30分钟内电话响应。", workflow=workflow)
        assert hits, "招标双列表 15 分钟底线必须拦截正文 30 分钟弱承诺"
        assert sla_deviation_hits("15分钟内电话响应。", workflow=workflow) == []

    def test_multicolumn_rows_never_cross_bind(self):
        two = sla_slots("| 电话响应15分钟 | 40分钟内到达现场 |")
        assert not any(slot.dimension == "response" and slot.value.low == 40 for slot in two)
        multi = sla_slots("| P1级 | 15分钟 | 40分钟 | 24小时 | 电话响应 |")
        assert not any(slot.dimension == "response" and slot.value.low in (40, 24 * 60) for slot in multi)
        assert not any(slot.dimension == "response" for slot in multi), \
            "多列矩阵纯时长单元格严禁跨列绑定动作词"
