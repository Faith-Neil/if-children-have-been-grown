# 为什么有这个文件：锁定 ISSUE-077 抽取 token 预算、截断挽救、逐块审计与评分防编造门禁。
# 它解决什么问题：防止模型输出被静默截断、合同块编造评分进入矩阵、降质解析被误当已确认。
from __future__ import annotations

from icg.domain.scoring_table import extract_scoring_with_model
from icg.domain.technical_clause_extract import _prune_sidecars_to_effective_files
from icg.domain.technical_model_extract import _parse_payload_with_meta, extract_with_model
from icg.infra.openai_model import EXTRACT_CALL


class _Model:
    is_real_model = True
    is_local = True
    base_url = "http://local-model"

    def __init__(self, reply: str, finish_reason: str = "stop"):
        self.reply = reply
        self.last_finish_reason = finish_reason
        self.last_completion_tokens = 3200

    def suggest(self, system, user):
        return self.reply


def test_extract_call_token_budget_is_3200_without_thinking():
    assert EXTRACT_CALL.max_tokens == 3200
    assert EXTRACT_CALL.enable_thinking is False
    assert EXTRACT_CALL.json_mode is True


def test_truncated_json_salvages_only_closed_array_objects():
    raw = (
        '{"requirements":[{"text":"巡检服务","quote":"提供数据库巡检服务","page":1},'
        '{"text":"半截对象","quote":"半截",'
    )
    payload, meta = _parse_payload_with_meta(raw)
    assert meta["truncated"] is True
    assert meta["parse_error"] == "json_truncated"
    assert meta["salvaged"] == {"requirements": 1}
    assert payload["requirements"] == [{"text": "巡检服务", "quote": "提供数据库巡检服务", "page": 1}]


def test_extract_records_truncated_chunk_observability_and_degrades():
    raw = '{"requirements":[{"text":"巡检服务","quote":"提供数据库巡检服务","page":1},{"text":"半截"'
    model = _Model(raw, finish_reason="length")
    payload = extract_with_model(["提供数据库巡检服务。" + "正文" * 1200], model)
    assert payload["pages_read"] == 1
    assert payload["truncated_chunks"] == 1
    assert payload["parse_failed_chunks"] == 0
    assert payload["extract_degraded"] is True
    failure = payload["chunk_failures"][0]
    assert failure["chunk"] == 1
    assert failure["reason"] == "json_truncated_recovered"
    assert failure["finish_reason"] == "length"
    assert failure["completion_tokens"] == 3200
    assert failure["raw_chars"] == len(raw)


def test_main_scoring_requires_source_quote_and_real_score():
    pages = ["评标办法\n1. 系统运维方案（10分）\n评分标准：方案详尽合理，得10分。"]
    reply = (
        '{"scoring":['
        '{"item":"系统运维方案","score":10,"criteria":"方案详尽合理，得10分","quote":"系统运维方案（10分）","page":1},'
        '{"item":"幽灵方案","score":99,"criteria":"不存在","quote":"完全不存在的原文","page":1},'
        '{"item":"无分值方案","score":null,"criteria":"不存在","quote":"系统运维方案（10分）","page":1}'
        ']}'
    )
    payload = extract_with_model(pages, _Model(reply))
    assert payload["scoring_count"] == 1
    assert [item["score_item"] for item in payload["items"]] == ["系统运维方案"]
    reasons = {item["item"]: item["reason"] for item in payload["scoring_rejected"]}
    assert reasons["幽灵方案"] == "quote_not_found"
    assert reasons["无分值方案"] == "missing_score"


def test_scoring_fallback_reports_empty_output_instead_of_black_box():
    result = extract_scoring_with_model(["评标办法\n评分表"], [1], _Model(""))
    assert result["attempted"] is True
    assert result["items"] == []
    assert result["error"] == "empty_model_output"
    assert "finish_reason" in result
    assert "completion_tokens" in result


def test_rejection_sidecars_drop_superseded_file_entries():
    workflow = {
        "files": {
            "new": {"id": "new", "superseded_by": None},
            "old": {"id": "old", "superseded_by": "new"},
        },
        "technical_sidecars": {
            "rejection_lines": ["旧版未盖章否决", "新版未盖章否决"],
            "rejection_items": [
                {"file_id": "old", "quote": "旧版未盖章否决", "text": "旧版未盖章否决"},
                {"file_id": "new", "quote": "新版未盖章否决", "text": "新版未盖章否决"},
            ],
        },
    }
    _prune_sidecars_to_effective_files(workflow)
    assert [item["file_id"] for item in workflow["technical_sidecars"]["rejection_items"]] == ["new"]
    assert workflow["technical_sidecars"]["rejection_lines"] == ["新版未盖章否决"]


def test_standard_four_column_scoring_table_still_supported():
    from icg.domain.technical_clause_extract import extract_scoring_rows

    page = """评标办法
| 序号 | 评分因素及权重 | 分值 | 评分标准 |
| --- | --- | --- | --- |
| 1 | 运维服务方案 | 10 | 方案详尽合理得10分 |
| 2 | 应急响应方案 | 8 | 针对性强的得8分 |
"""
    rows = extract_scoring_rows([page])
    items = {row.text: row.extra.get("score") for row in rows}
    assert items.get("运维服务方案") == 10.0
    assert items.get("应急响应方案") == 8.0


def test_single_source_percentage_summary_is_not_detailed_scoring_signal():
    from icg.domain.scoring_table import scoring_signal

    signal = scoring_signal(["评标办法\n单一来源（√）\n价格35%、服务方案20%、技术方案45%"])
    assert signal["non_detailed"] is True
    assert signal["pages"] == []


def test_deepdoc_mixed_long_line_splits_embedded_scores_and_ocr_noise():
    from icg.domain.technical_clause_extract import extract_scoring_rows

    line = "评分因素 分值 运维服务方案（1OO分）方案详尽合理 应急响应方案（3 0 分）方案针对性强 " + "细则" * 180
    rows = extract_scoring_rows([line])
    items = {row.text: row.extra.get("score") for row in rows}
    assert items.get("运维服务方案") == 100.0
    assert items.get("应急响应方案") == 30.0


def test_service_window_is_not_sla_but_real_deadlines_survive():
    from icg.domain.metric_slots import parse_interval, sla_slots

    assert parse_interval("7×24小时") is None
    slots = sla_slots("提供7×24小时故障响应服务，30分钟内响应，2小时内到场，24小时内解决。")
    by_dimension = {slot.dimension: slot.value.value for slot in slots}
    assert by_dimension["response"] == 30.0
    assert by_dimension["arrival"] == 120.0
    assert by_dimension["recovery"] == 1440.0
    assert 1440.0 not in [slot.value.value for slot in slots if slot.dimension == "response"]


def test_auto_mount_remaining_converges_in_second_pass():
    from icg.domain.outline_auto_mount import auto_mount_remaining

    workflow = {"requirements": {
        "r79": {"id": "r79", "text": "备份恢复演练", "technical_clause": True, "status": "pending", "source": {"page": 7, "quote": "备份恢复演练"}},
        "r80": {"id": "r80", "text": "数据库巡检方案应完整", "technical_clause": True, "status": "pending", "source": {"page": 7, "quote": "数据库巡检方案应完整"}},
    }}
    headings = [{"title": "数据库巡检方案", "level": 2, "task_id": "t1", "number": "1.1", "requirement_ids": []}]
    tasks = [{"task_id": "t1"}]
    result = auto_mount_remaining(workflow, headings, tasks)
    mounted = {item["rid"] for item in result["mounted"]}
    assert {"r79", "r80"} <= mounted
    assert result["passes"] >= 2
    assert not result["unplaced"]


def test_three_dot_toc_and_weak_short_enum_fragments_are_filtered():
    from icg.domain.technical_clause_cleaning import clean_requirement_row, fragment_signals

    assert "toc_line" in fragment_signals("运维服务范围... 39")
    assert "continuation_orphan" in fragment_signals("或巡检")
    for text in ("中间件", "采用数据库", "现场支持"):
        row = {"id": "r", "text": text, "technical_clause": True, "list_point": True, "status": "pending", "source": {"quote": text, "page": 1}}
        patch = clean_requirement_row(row, "")
        assert patch["clause_fragment"] is True
        assert patch["fragment_reason"] == "short_no_action"
    row = {"id": "r", "text": "备份恢复演练", "technical_clause": True, "list_point": True, "status": "pending", "source": {"quote": "备份恢复演练", "page": 1}}
    assert clean_requirement_row(row, "")["clause_fragment"] is False


def test_clean_requirement_keeps_complete_technical_line_separate_from_adjacent_business_line():
    from icg.domain.technical_clause_cleaning import clean_requirement_row, source_truncation_signals

    clause = "★技术要求：每月完成巡检并提交报告。"
    page = f"服务期限：12个月\n{clause}\n商务要求：提供有效企业资质证明。"
    row = {"text": clause, "source": {"quote": clause, "page": 1}, "status": "pending"}
    assert not source_truncation_signals(clause, page)
    patch = clean_requirement_row(row, page)
    assert patch.get("text", clause) == clause
    assert patch["clause_fragment"] is False
    assert not patch.get("fragment_completed")


def test_conditional_exemption_respects_remote_signal_and_hard_on_site_requirement():
    from icg.domain.technical_fact_prefill import exempted_conditional_segments

    clause = "6.2 提供现场值守服务。（未要求驻场的标段不含本条）"
    remote = {"files": {"f": {"file_role": "tender", "pages": ["本项目以远程支持为主。" + clause]}}}
    hard = {"files": {"f": {"file_role": "tender", "pages": ["投标人须安排2名工程师驻场。" + clause]}}}
    assert exempted_conditional_segments(remote)
    assert exempted_conditional_segments(hard) == []


def test_source_truncation_joins_pdf_line_wrap_not_explicit_next_clause():
    from icg.domain.technical_clause_cleaning import clean_requirement_row, source_truncation_signals

    clause = "每月完成巡检并提交"
    page = f"{clause}\n巡检记录。"
    assert source_truncation_signals(clause, page) == ["truncated_tail"]
    patch = clean_requirement_row({"text": clause, "source": {"quote": clause, "page": 1}, "status": "pending"}, page)
    assert patch.get("text") == "每月完成巡检并提交巡检记录。"
    assert patch["fragment_completed"] is True
    assert patch["clause_fragment"] is False

    # A physical line is not always a soft wrap.
    assert not source_truncation_signals(clause, f"{clause}\n商务要求：提供资质证明。")


def test_source_truncation_keeps_numeric_tail_for_completion():
    from icg.domain.technical_clause_cleaning import clean_requirement_row, source_truncation_signals

    clause = "每月完成巡检不少于2"
    page = f"{clause}次。"
    assert source_truncation_signals(clause, page) == ["truncated_tail"]
    patch = clean_requirement_row({"text": clause, "source": {"quote": clause, "page": 1}, "status": "pending"}, page)
    assert patch.get("text") == "每月完成巡检不少于2次。"
    assert patch["fragment_completed"] is True
    assert patch["clause_fragment"] is False


def test_independent_unpunctuated_pdf_requirements_keep_physical_lines():
    from icg.domain.technical_clause_cleaning import clean_requirement_row, source_truncation_signals

    clauses = ("提供数据库巡检服务", "提供服务器告警监控服务")
    page = "\n".join(clauses)
    for clause in clauses:
        assert source_truncation_signals(clause, page) == []
        row = {"text": clause, "source": {"quote": clause, "page": 1}, "status": "pending"}
        patch = clean_requirement_row(row, page)
        assert patch.get("text", clause) == clause
        assert patch["clause_fragment"] is False
        assert not patch.get("fragment_completed")


def test_source_truncation_accepts_quantity_across_physical_line():
    from icg.domain.technical_clause_cleaning import clean_requirement_row, source_truncation_signals

    clause = "每月完成巡检不少于2"
    page = f"{clause}\n次。"
    assert source_truncation_signals(clause, page) == ["truncated_tail"]
    patch = clean_requirement_row({"text": clause, "source": {"quote": clause, "page": 1}, "status": "pending"}, page)
    assert patch.get("text") == "每月完成巡检不少于2次。"
    assert patch["fragment_completed"] is True
    assert patch["clause_fragment"] is False


def test_source_truncation_dangling_connective_can_join_following_action():
    from icg.domain.technical_clause_cleaning import clean_requirement_row, source_truncation_signals

    clause = "每月完成巡检并"
    page = f"{clause}\n提交巡检记录。"
    assert source_truncation_signals(clause, page) == ["truncated_tail"]
    row = {"text": clause, "source": {"quote": clause, "page": 1}, "status": "pending"}
    patch = clean_requirement_row(row, page)
    assert patch.get("text") == "每月完成巡检并提交巡检记录。"
    assert patch["fragment_completed"] is True


def test_source_truncation_joins_wrapped_deadline_and_required_action():
    from icg.domain.technical_clause_cleaning import clean_requirement_row, source_truncation_signals

    clause = "服务方应在收到报障后30分钟内"
    page = f"{clause}\n响应并登记工单。"
    assert source_truncation_signals(clause, page) == ["truncated_tail"]
    row = {"text": clause, "source": {"quote": clause, "page": 1}, "status": "pending"}
    patch = clean_requirement_row(row, page)
    assert patch.get("text") == clause + "响应并登记工单。"
    assert patch["fragment_completed"] is True
    assert patch["clause_fragment"] is False


def test_wrapped_deadline_completion_does_not_absorb_independent_prior_requirement():
    from icg.domain.technical_clause_cleaning import clean_requirement_row, source_truncation_signals

    previous = "提供数据库巡检服务"
    clause = "故障报告送达后应在30分钟内"
    page = f"{previous}\n{clause}\n响应并登记工单。"
    assert source_truncation_signals(previous, page) == []
    assert source_truncation_signals(clause, page) == ["truncated_tail"]
    row = {"text": clause, "source": {"quote": clause, "page": 1}, "status": "pending"}
    patch = clean_requirement_row(row, page)
    assert patch.get("text") == clause + "响应并登记工单。"
    assert patch["fragment_completed"] is True


def test_short_deadline_fragment_preserves_number_and_requires_unique_source_anchor():
    from icg.domain.technical_clause_cleaning import clean_requirement_row, source_truncation_signals

    clause = "30分钟内"
    page = f"{clause}\n必须提交巡检记录。"
    assert source_truncation_signals(clause, page) == ["truncated_tail"]
    row = {"text": clause, "source": {"quote": clause, "page": 1}, "status": "pending"}
    patch = clean_requirement_row(row, page)
    assert patch.get("text") == clause + "必须提交巡检记录。"
    assert patch["fragment_completed"] is True
    assert not source_truncation_signals(clause, page + "\n30分钟内恢复服务。")


def test_wrapped_deadline_accepts_chinese_numeric_duration_variants():
    from icg.domain.technical_clause_cleaning import clean_requirement_row, source_truncation_signals

    for clause in ("三十分钟内", "一个工作日内"):
        page = f"{clause}\n提交故障报告。"
        assert source_truncation_signals(clause, page) == ["truncated_tail"]
        row = {"text": clause, "source": {"quote": clause, "page": 1}, "status": "pending"}
        patch = clean_requirement_row(row, page)
        assert patch.get("text") == clause + "提交故障报告。"
        assert patch["fragment_completed"] is True


def test_complete_time_predicate_does_not_merge_following_requirement():
    from icg.domain.technical_clause_cleaning import clean_requirement_row, source_truncation_signals

    for clause in ("故障响应时间控制在三十分钟内", "故障处理时限应在一个工作日内", "事件响应时限不超过30分钟内"):
        next_clause = "提供数据库巡检服务"
        page = f"{clause}\n{next_clause}"
        for text in (clause, next_clause):
            assert not source_truncation_signals(text, page)
            row = {"text": text, "source": {"quote": text, "page": 1}, "status": "pending"}
            patch = clean_requirement_row(row, page)
            assert patch.get("text", text) == text
            assert patch["clause_fragment"] is False
            assert not patch.get("fragment_completed")
