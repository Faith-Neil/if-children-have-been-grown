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
    assert [(row.item, row.score) for row in rows] == [("服务方案", 15.0), ("业绩", 10.0)]
    assert rows[1].volume == "business"
    assert sum(row.score or 0 for row in rows) == 25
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
    assert result["requirement_count"] == 3
    texts = [item["text"] for item in result["items"]]
    assert texts.count("第一条要求") == 1
    assert texts.count("要求2") == 1
    assert texts.count("要求3") == 1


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
    assert [row.extra.get("score_item") for row in rows] == ["技术参数响应", "服务方案", "业绩"]
    assert rows[-1].extra.get("volume") == "business"
    assert sum(float(row.extra.get("score") or 0) for row in rows) == 70.0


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
        lambda pages, **kwargs: ([ScoringRow("服务方案", 15.0, "根据方案完整性评审", "technical", 1, long_item)], {}),
    )
    monkeypatch.setattr(
        extract_module,
        "_extract_scoring_rows_state_machine",
        lambda pages, **kwargs: [TechnicalClause(
            text=long_item, page=1, quote=long_item, kind="scoring", extract_source="scoring_rule",
            extra={"score_item": long_item, "score": 15.0},
        )],
    )
    rows = extract_module.extract_scoring_rows([""])
    assert len(rows) == 1
    assert rows[0].extra.get("score_item") == "服务方案"
    assert rows[0].extra.get("score") == 15.0



def test_state_machine_recovers_adjacent_name_cell_and_keeps_two_character_items():
    from icg.domain.technical_clause_extract import extract_scoring_rows
    rows = extract_scoring_rows(["""| 评分因素 | 评分标准 |
| 培训方案 | （5分） |
| 培训（2分） | 按内容评审 |"""])
    pairs = {(row.extra.get("score_item"), row.extra.get("score")) for row in rows}
    assert ("培训方案", 5.0) in pairs
    assert any(str(row.extra.get("score_item") or "").startswith("培训") and row.extra.get("score") == 2.0 for row in rows)


def test_same_source_prefixed_scoring_items_do_not_merge():
    from icg.domain.technical_clause_extract import extract_scoring_rows
    rows = extract_scoring_rows(["""评分标准
巡检方案（2分） 按内容评审
巡检方案及报告（1分） 按报告质量评审"""])
    scores = sorted(float(row.extra.get("score") or 0) for row in rows)
    assert scores == [1.0, 2.0]


def test_scoring_points_are_mountable_without_duplicating_parent_score():
    class PointModel(SplitModel):
        def suggest(self, system, user):
            return json.dumps({"scoring":[{"item":"服务方案","score":15,"criteria":"方案完整","points":["巡检计划","应急预案","扣完为止"],"quote":"服务方案（15分）"}]},ensure_ascii=False)
    result = extract_with_model(["服务方案（15分） 方案完整 巡检计划 应急预案"], PointModel())
    scoring = [item for item in result["items"] if item["kind"] == "scoring"]
    assert {item["text"] for item in scoring} >= {"服务方案", "巡检计划", "应急预案"}
    assert result["scoring_count"] == 1
    assert sum(float(item.get("score") or 0) for item in scoring) == 15.0


def test_verify_accepts_ordered_ocr_interleaving_but_not_partition_total():
    from icg.domain.scoring_table import verify_llm_scoring_items
    page = "技术部分（3 0 分） 评标委员会对服务方案的完整 3、数据备份方案 性、合理性、针对性按以下内容评审 性（14分）"
    quote = "评标委员会对服务方案的完整性、合理性、针对性按以下内容评审"
    accepted, rejected = verify_llm_scoring_items([
        {"item": "服务方案的完整性、合理性、针对性", "score": 14, "criteria": quote, "quote": quote, "page": 1},
    ], [page])
    assert len(accepted) == 1 and accepted[0].score == 14.0 and not rejected
    accepted, rejected = verify_llm_scoring_items([
        {"item": "服务方案的完整性、合理性、针对性", "score": 30, "criteria": quote, "quote": quote, "page": 1},
    ], [page])
    assert not accepted and rejected and rejected[0]["reason"] in {"score_not_in_source", "score_conflicts_source"}


def test_objective_personnel_performance_and_price_items_are_rejected_before_technical_matrix():
    from icg.domain.technical_model_extract import _verify_main_scoring_payload
    page = "人员配置实力（4分） 远程运维人员4人以上且经验1年以上得4分 投标人业绩（6分） 每提供一个合同得1分 投标总报价（60分） 价格最低得满分"
    payload = {"scoring": [
        {"item": "人员配置实力", "score": 4, "criteria": "远程运维人员4人以上且经验1年以上得4分", "points": ["远程运维人员4人以上"], "quote": "人员配置实力（4分）", "page": 1},
        {"item": "投标人业绩", "score": 6, "criteria": "每提供一个合同得1分", "quote": "投标人业绩（6分）", "page": 1},
        {"item": "投标总报价", "score": 60, "criteria": "价格最低得满分", "quote": "投标总报价（60分）", "page": 1},
    ]}
    filtered, rejected = _verify_main_scoring_payload(payload, [page])
    assert filtered["scoring"] == []
    assert len(rejected) == 3
    assert all(row["reason"] == "objective_or_price_item" for row in rejected)



def test_scoreless_scoring_point_merged_into_requirement_does_not_inflate_score_count():
    class PointMergeModel(SplitModel):
        def suggest(self, system, user):
            return json.dumps({
                "requirements": [{"text": "巡检计划", "quote": "巡检计划"}],
                "scoring": [{"item": "服务方案", "score": 15, "criteria": "服务方案（15分）", "points": ["巡检计划"], "quote": "服务方案（15分）"}],
            }, ensure_ascii=False)
    result = extract_with_model(["服务方案（15分） 巡检计划"], PointMergeModel())
    assert result["scoring_count"] == 1
    assert sum(float(item.get("score") or 0) for item in result["items"] if item["kind"] == "scoring") == 15.0


def test_split_extract_blob_carries_overlap_page_anchor_and_active_table_header():
    from icg.domain.technical_model_extract import _split_extract_blob
    lines = ["[第 9 页]", "| 评分因素 | 评分标准 |", "| --- | --- |"] + [f"第{i}条技术要求。" for i in range(12)]
    first, second = _split_extract_blob("\n".join(lines))
    second_lines = second.splitlines()
    assert second_lines[0] == "[第 9 页]"
    assert "| 评分因素 | 评分标准 |" in second_lines[:3]
    assert "| --- | --- |" in second_lines[:3]
    overlap = set(first.splitlines()[-3:]) & set(second_lines[-len(second_lines):])
    assert len(overlap) >= 2


def test_unrecoverable_leading_debris_scoring_name_is_still_rejected():
    from icg.domain.technical_clause_extract import extract_scoring_rows
    rows = extract_scoring_rows(["""评分标准
的理解（4分） 按理解深度独立评审"""])
    assert not any(row.text == "的理解" or str(row.extra.get("score_item") or "") == "的理解" for row in rows)


def test_scoreless_scoring_points_enter_digest_under_parent_without_score_inflation():
    from icg.domain.technical_digest import build_digest
    workflow = {"requirements": {
        "point-first": {
            "id": "point-first", "technical_clause": True, "status": "confirmed", "section_kind": "scoring",
            "text": "巡检计划", "score_item": "服务方案", "score_point": True,
            "criteria": "方案完整", "source": {"quote": "服务方案（15分）", "page": 1},
        },
        "parent": {
            "id": "parent", "technical_clause": True, "status": "confirmed", "section_kind": "scoring",
            "text": "服务方案", "score_item": "服务方案", "score": 15.0,
            "criteria": "方案完整", "source": {"quote": "服务方案（15分）", "page": 1},
        },
    }}
    digest = build_digest(workflow)
    assert len(digest["scoring"]) == 1
    group = digest["scoring"][0]
    assert group["item"] == "服务方案" and group["score"] == 15.0
    assert {point["text"] for point in group["points"]} == {"巡检计划", "服务方案"}
    assert sum(float(group["score"] or 0) for group in digest["scoring"]) == 15.0
    from icg.domain.technical_digest import scoring_criteria
    assert len(scoring_criteria(list(workflow["requirements"].values()))) == 1


def test_score_point_rows_never_backfill_parent_score_from_numbered_table_quote():
    from icg.domain.technical_digest import build_digest, scoring_criteria
    table_quote = "2 | 服务方案（15分），巡检计划、应急预案 | 15分 | 100分"

    class TablePointModel(SplitModel):
        def suggest(self, system, user):
            return json.dumps({"scoring": [{
                "item": "服务方案", "score": 15,
                "criteria": "服务方案（15分），巡检计划、应急预案",
                "points": ["巡检计划", "应急预案"],
                "quote": table_quote, "page": 1,
            }]}, ensure_ascii=False)

    extracted = extract_with_model([table_quote], TablePointModel())
    requirements = {}
    for index, item in enumerate(extracted["items"], start=1):
        rid = f"req-{index}"
        requirements[rid] = {
            "id": rid, "technical_clause": True, "status": "confirmed",
            "section_kind": item["kind"], "text": item["text"],
            "score_item": item.get("score_item"), "score": item.get("score"),
            "score_point": item.get("score_point"), "criteria": item.get("criteria"),
            "source": {"quote": item.get("quote"), "page": item.get("page")},
        }
    workflow = {"requirements": requirements}
    digest = build_digest(workflow)
    point_rows = [row for row in requirements.values() if row.get("score_point") is True]
    assert len(point_rows) == 2
    assert all(row.get("score") is None for row in point_rows)
    assert len(digest["scoring"]) == 1
    group = digest["scoring"][0]
    assert group["score"] == 15.0
    assert {point["text"] for point in group["points"]} == {"服务方案", "巡检计划", "应急预案"}
    assert sum(float(group["score"] or 0) for group in digest["scoring"]) == 15.0
    assert len(scoring_criteria(list(requirements.values()))) == 1


def test_digest_keeps_pure_score_point_rows_scoreless():
    from icg.domain.technical_digest import build_digest, scoring_criteria
    workflow = {"requirements": {
        "point": {
            "id": "point", "technical_clause": True, "status": "confirmed", "section_kind": "scoring",
            "text": "巡检计划", "score_item": "服务方案", "score": None, "score_point": True,
            "criteria": "方案完整", "source": {"quote": "2 | 服务方案（15分），巡检计划 | 15分 | 100分", "page": 1},
        },
        "parent": {
            "id": "parent", "technical_clause": True, "status": "confirmed", "section_kind": "scoring",
            "text": "服务方案", "score_item": "服务方案", "score": 15.0,
            "criteria": "方案完整", "source": {"quote": "2 | 服务方案（15分），巡检计划 | 15分 | 100分", "page": 1},
        },
    }}
    digest = build_digest(workflow)
    assert workflow["requirements"]["point"]["score"] is None
    assert len(digest["scoring"]) == 1 and digest["scoring"][0]["score"] == 15.0
    assert len(scoring_criteria(list(workflow["requirements"].values()))) == 1


def test_transposed_header_scan_never_overrides_inline_project_value():
    pages = ["""| 项目名称：数据中心升级 | 项目编号 |
| 采购服务器及存储设备 | SYN-001 |"""]
    result = extract_identity(pages)
    assert result["project_name"] == "数据中心升级"


def test_transposed_value_rows_still_reject_overwide_or_label_shifted_shapes():
    overwide = "| 项目名称 | 项目编号 |" + chr(10) + "| 数据中心升级项目 | SYN-001 | 100万元 |"
    shifted_label = "| 项目名称 | 项目编号 | 预算金额 |" + chr(10) + "| 数据中心升级项目 | 项目编号 |"
    assert extract_identity([overwide])["project_name"] == ""
    assert extract_identity([shifted_label])["project_name"] == ""


def test_unverified_scoring_point_is_not_mounted_or_written_into_criteria():
    class HallucinatedPointModel(SplitModel):
        def suggest(self, system, user):
            return json.dumps({"scoring": [{
                "item": "服务方案", "score": 15,
                "criteria": "服务方案（15分），覆盖巡检要求",
                "points": ["巡检要求", "每漏一次扣2分", "灾难恢复演练"],
                "quote": "服务方案（15分），覆盖巡检要求", "page": 1,
            }]}, ensure_ascii=False)
    result = extract_with_model(["服务方案（15分），覆盖巡检要求。"], HallucinatedPointModel())
    scoring = [item for item in result["items"] if item["kind"] == "scoring"]
    assert {item["text"] for item in scoring} == {"服务方案", "巡检要求"}
    assert all("每漏一次扣2分" not in str(item.get("criteria") or "") for item in scoring)
    assert all("灾难恢复演练" not in str(item.get("criteria") or "") for item in scoring)
    from icg.domain.technical_digest import scoring_criteria
    criteria_rows = [{**item, "section_kind": item["kind"]} for item in scoring]
    criteria_lines = scoring_criteria(criteria_rows)
    assert len(criteria_lines) == 1
    assert "每漏一次扣2分" not in criteria_lines[0] and "灾难恢复演练" not in criteria_lines[0]


def test_closed_json_with_length_finish_does_not_become_complete_when_one_half_length():
    page = "\n".join(f"第{i}条技术要求应提供高密度运维保障。" for i in range(100))

    class ClosedLengthModel:
        is_real_model = True
        is_local = True
        base_url = "http://127.0.0.1:11434/v1"
        last_completion_tokens = 100

        def __init__(self):
            self.calls = 0

        def suggest(self, system, user):
            self.calls += 1
            self.last_finish_reason = "length" if self.calls <= 2 else "stop"
            return json.dumps({"requirements": [{"text": f"要求{self.calls}", "quote": f"要求{self.calls}"}]}, ensure_ascii=False)

    result = extract_with_model([page], ClosedLengthModel())
    assert result["truncated_chunks"] == 1
    assert result["extract_degraded"] is True
    failure = result["chunk_failures"][0]
    assert failure["finish_reason"] == "length"
    assert failure.get("split_finish_reasons") == ["length", "stop"]


def test_closed_json_with_length_finish_stays_degraded_when_split_recovery_fails():
    page = "\n".join(f"第{i}条技术要求应提供高密度运维保障。" for i in range(100))

    class ClosedLengthFailureModel:
        is_real_model = True
        is_local = True
        base_url = "http://127.0.0.1:11434/v1"
        last_finish_reason = "length"
        last_completion_tokens = 100

        def __init__(self):
            self.calls = 0

        def suggest(self, system, user):
            self.calls += 1
            if self.calls == 1:
                return json.dumps({"requirements": [{"text": "首轮要求", "quote": "首轮要求"}]}, ensure_ascii=False)
            return '{"requirements":[{"text":"未完成","quote":"未完成"}'

    result = extract_with_model([page], ClosedLengthFailureModel())
    assert result["truncated_chunks"] == 1
    assert result["extract_degraded"] is True
    failure = result["chunk_failures"][0]
    assert failure["finish_reason"] == "length"
    assert failure["completion_tokens"] == 100


def test_prefixed_score_point_is_not_swallowed_by_scoring_representative():
    class PrefixPointModel(SplitModel):
        def suggest(self, system, user):
            return json.dumps({"scoring": [{
                "item": "应急响应方案", "score": 10,
                "criteria": "应急响应方案（10分）",
                "points": ["应急响应方案需覆盖故障升级流程"],
                "quote": "应急响应方案（10分）", "page": 1,
            }]}, ensure_ascii=False)
    page = "应急响应方案（10分） 应急响应方案需覆盖故障升级流程。"
    result = extract_with_model([page], PrefixPointModel())
    scoring = [item for item in result["items"] if item["kind"] == "scoring"]
    assert {item["text"] for item in scoring} == {"应急响应方案", "应急响应方案需覆盖故障升级流程"}

    from icg.domain.technical_clause_extract import apply_technical_extract
    from icg.domain.technical_scope import is_mount_candidate
    workflow = {"requirements": {}, "files": {}}
    apply_technical_extract(workflow, "f1", [page], set(), model=None, model_payload=result)
    point_rows = [row for row in workflow["requirements"].values() if row.get("text") == "应急响应方案需覆盖故障升级流程"]
    assert len(point_rows) == 1
    assert point_rows[0].get("score_point") is True
    assert is_mount_candidate(point_rows[0])


def test_same_text_score_point_and_other_item_representative_stay_independent():
    from icg.domain.technical_clause_extract import apply_technical_extract
    from icg.domain.technical_digest import build_digest, scoring_criteria
    quote_parent = "2 | 运维方案（10分），应急响应方案 | 10分 | 100分"
    quote_child = "3 | 应急响应方案（5分） | 5分 | 100分"

    class CrossItemModel(SplitModel):
        def suggest(self, system, user):
            return json.dumps({"scoring": [
                {"item": "运维方案", "score": 10, "criteria": "运维细则", "points": ["应急响应方案"], "quote": quote_parent, "page": 1},
                {"item": "应急响应方案", "score": 5, "criteria": "应急细则", "points": [], "quote": quote_child, "page": 1},
            ]}, ensure_ascii=False)

    page = quote_parent + chr(10) + "运维细则" + chr(10) + quote_child + chr(10) + "应急细则"
    payload = extract_with_model([page], CrossItemModel())
    assert len([item for item in payload["items"] if item.get("kind") == "scoring"]) == 3
    workflow = {"requirements": {}, "files": {}}
    apply_technical_extract(workflow, "f1", [page], set(), model=None, model_payload=payload)
    rows = [row for row in workflow["requirements"].values() if row.get("text") == "应急响应方案"]
    assert len(rows) == 2
    point = next(row for row in rows if row.get("score_point") is True)
    representative = next(row for row in rows if row.get("score_point") is False)
    assert point["score_item"] == "运维方案" and point["score"] is None and point["criteria"] == "运维细则"
    assert representative["score_item"] == "应急响应方案" and representative["score"] == 5.0 and representative["criteria"] == "应急细则"
    digest = build_digest(workflow)
    assert [(group["item"], group["score"]) for group in digest["scoring"]] == [("运维方案", 10.0), ("应急响应方案", 5.0)]
    criteria = scoring_criteria(list(workflow["requirements"].values()))
    assert len(criteria) == 2
    assert sum(line.startswith("运维方案") for line in criteria) == 1
    assert any(line.startswith("应急响应方案（5 分）") for line in criteria)


def test_transposed_row_with_inline_nonidentity_label_value_still_reads_project():
    page = "项目名称 | 项目编号 | 联系电话" + chr(10) + "数据中心升级项目 | SYN-001 | 联系电话：028-12345678"
    assert extract_identity([page])["project_name"] == "数据中心升级项目"
