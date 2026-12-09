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
