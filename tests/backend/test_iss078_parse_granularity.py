# 为什么有这个文件：ISSUE-078 合成跨行业回归，覆盖目录残片、身份标签、评分归并、截断拆分与分贝单位。
import json

from icg.domain.technical_clause_cleaning import clean_requirement_row, fragment_signals
from icg.domain.tender_identity import extract_identity
from icg.domain.scoring_table import parse_score, parse_scoring_tables
from icg.domain.technical_model_extract import extract_with_model


def test_toc_three_dot_fragments_are_filtered_without_killing_prose():
    for text in ("运维服务范围... 39", "运维服务期...", "服务内容 . . . 12", "实施范围… 8"):
        assert "toc_line" in fragment_signals(text)
        patch = clean_requirement_row({"text": text, "sources": [{"page": 2}, {"page": 43}]})
        assert patch["requirement_scope"] == "fragment_filtered"
    assert "toc_line" not in fragment_signals("供应商应提供完整的系统运维服务，服务范围覆盖生产系统。")


def test_identity_never_uses_neighbor_form_label_as_project_value():
    pages = ["| 项目名称 | 项目编号 |\n| 采购人 | 某合成采购单位 |\n关于 合成数据中心运维服务项目 的招标公告\n招标代理机构：合成招标咨询有限公司"]
    result = extract_identity(pages)
    assert result["project_name"] != "项目编号"
    assert "合成数据中心运维服务项目" in result["project_name"]
    assert result["agency_name"] == "合成招标咨询有限公司"


def test_scoring_rules_do_not_inflate_parent_score_and_decibel_is_not_score():
    pages = ["| 评分因素 | 分值 | 评分标准 |\n| 服务方案 | 15 | 方案完整得满分；每缺少一项扣3.75分，扣完为止 |\n| 业绩 | 10 | 每提供一个合同得2分，最高10分，需提供合同复印件盖章 |"]
    rows, _audit = parse_scoring_tables(pages)
    assert len(rows) == 1
    assert rows[0].item == "服务方案"
    assert rows[0].score == 15
    assert sum(row.score or 0 for row in rows) == 15
    assert parse_score("最高65分贝") is None


class SplitModel:
    is_real_model = True
    is_local = True
    base_url = "http://127.0.0.1:11434/v1"
    last_finish_reason = "stop"
    last_completion_tokens = 10

    def __init__(self):
        self.calls = 0

    def suggest(self, system, user):
        self.calls += 1
        if self.calls == 1:
            return '{"requirements":[{"text":"第一条要求","quote":"第一条要求"}'
        return json.dumps({"requirements": [{"text": f"要求{self.calls}", "quote": f"要求{self.calls}"}]}, ensure_ascii=False)


def test_truncated_dense_chunk_splits_once_and_recovers():
    page = "\n".join(f"第{i}条技术要求应提供运维保障。" for i in range(80))
    model = SplitModel()
    result = extract_with_model([page], model)
    assert model.calls == 3
    assert result["truncated_chunks"] == 0
    assert result["extract_degraded"] is False
    assert result["requirement_count"] == 2


def test_rule_outline_collapses_dense_theme_instead_of_fragmenting_200plus_rows():
    from icg.domain.technical_chapter_tree import stand_in_chapter_tree
    reqs = {f"r{i}": {"id": f"r{i}", "text": f"提供系统运维保障要求{i}", "extracted_summary": f"运维保障要求{i}"} for i in range(220)}
    task = {"task_id": "t1", "title": "运维保障与巡检", "theme": "运维保障与巡检", "requirement_ids": list(reqs), "response_points": [], "constraint_ids": [], "rejection_requirement_ids": []}
    nodes = stand_in_chapter_tree([task], reqs)
    leaves = [node for node in nodes if node.get("task_id")]
    assert len(leaves) == 1
    assert len(leaves[0]["requirement_ids"]) == 220


class AlwaysTruncatedModel:
    is_real_model = True
    is_local = True
    base_url = "http://127.0.0.1:11434/v1"
    last_finish_reason = "length"
    last_completion_tokens = 3200

    def suggest(self, system, user):
        return '{"requirements":[{"text":"未完成","quote":"未完成"}'


def test_split_halves_still_truncated_reports_metadata_and_degrades():
    page = "\n".join(f"第{i}条技术要求应提供高密度运维保障。" for i in range(100))
    result = extract_with_model([page], AlwaysTruncatedModel())
    assert result["truncated_chunks"] == 1
    assert result["extract_degraded"] is True
    failure = result["chunk_failures"][0]
    assert failure["finish_reason"] == "length"
    assert failure["completion_tokens"] == 3200


def test_broken_scoring_name_is_normalized_to_verified_score_item():
    class BrokenNameModel(SplitModel):
        def suggest(self, system, user):
            return json.dumps({"scoring": [{"item": "整体服务方案的理解", "score": 4, "criteria": "整体服务方案的理解（4分）", "points": ["的理解"], "quote": "整体服务方案的理解（4分）"}]}, ensure_ascii=False)

    pages = ["评分标准\n整体服务方案的理解（4分）\n根据理解深度独立评审。"]
    result = extract_with_model(pages, BrokenNameModel())
    scoring = [item for item in result["items"] if item["kind"] == "scoring"]
    assert len(scoring) == 1
    assert scoring[0]["text"] == "整体服务方案的理解"
    assert scoring[0]["score"] == 4.0


def test_standard_four_column_scoring_rows_are_not_inflated_after_state_machine_merge():
    from icg.domain.technical_clause_extract import extract_scoring_rows
    page = """评标办法
| 评分因素 | 分值 | 评分标准 |
| 技术参数响应 | 45 | 完全符合要求得满分；每条不满足扣3.75分，扣完为止 |
| 服务方案 | 15 | 根据供应商提供的综合服务方案的要求，按照完整性扣分 |
| 业绩 | 10 | 每提供一个合同得2分，最高10分，需提供合同复印件盖章 |"""
    rows = extract_scoring_rows([page])
    assert [row.extra.get("score_item") for row in rows] == ["技术参数响应", "服务方案"]
    assert sum(float(row.extra.get("score") or 0) for row in rows) == 60.0


def test_identity_reads_transposed_form_values_without_label_confusion():
    pages = ["""| 项目名称 | 项目编号 | 招标代理机构 |
| --- | --- | --- |
| 合成数据库运维服务项目 | SYN-2026-001 | 合成代理咨询有限公司 |
| 采购人 | 某合成采购单位 |"""]
    result = extract_identity(pages)
    assert result["project_name"] == "合成数据库运维服务项目"
    assert result["agency_name"] == "合成代理咨询有限公司"
    assert result["project_name"] != "项目编号"


def test_broken_physical_scoring_title_is_completed_from_previous_line():
    from icg.domain.technical_clause_extract import extract_scoring_rows
    page = """评分标准
服务方案对所投标运维信息系统
的理解（4分） 评标委员会根据理解深度独立评审"""
    rows = extract_scoring_rows([page])
    assert rows
    assert rows[0].extra.get("score_item") == "服务方案对所投标运维信息系统的理解"
    assert rows[0].extra.get("score") == 4.0
    assert not any(row.text == "的理解" for row in rows)


def test_procedural_criteria_sentence_does_not_duplicate_canonical_scoring_item(monkeypatch):
    import icg.domain.scoring_table as scoring_table_module
    import icg.domain.technical_clause_extract as extract_module
    from icg.domain.scoring_table import ScoringRow
    from icg.domain.technical_clause_extract import TechnicalClause

    long_item = "根据供应商提供的综合服务方案的要求，按照综合管理制度"
    monkeypatch.setattr(
        scoring_table_module,
        "parse_scoring_tables",
        lambda pages: ([ScoringRow("服务方案", 15.0, "根据方案完整性评审", "technical", 1, "")], {}),
    )
    monkeypatch.setattr(
        extract_module,
        "_extract_scoring_rows_state_machine",
        lambda pages: [TechnicalClause(
            text=long_item, page=1, quote=long_item, kind="scoring", extract_source="scoring_rule",
            extra={"score_item": long_item, "score": 15.0},
        )],
    )
    rows = extract_module.extract_scoring_rows([""])
    assert len(rows) == 1
    assert rows[0].extra.get("score_item") == "服务方案"
    assert rows[0].extra.get("score") == 15.0
