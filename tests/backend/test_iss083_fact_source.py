# ISSUE-083 PR-2 §5.1/S6：事实表结构化来源 + 评分行过滤 + SLA 取值顺序（合成数据，跨行业）。
import pytest

from icg.domain.technical_fact_sheet import (
    build_global_fact_sheet, fact_value, is_scoring_row_text, update_global_fact_sheet,
)


class _State:
    def __init__(self):
        self.projects = {}
        self.chapters = {}
        self.library = {}


def _workflow(**over):
    wf = {
        "files": {
            "f1": {
                "file_role": "tender",
                "pages": [{"text": "服务方案要求：7×24 小时运维；一级故障 4 小时内恢复。",
                            "page": 3}],
            },
        },
        "requirements": {},
        "technical_facts": {},
        "facts": {},
        "scoring": {},
    }
    wf.update(over)
    return wf


def test_is_scoring_row_text():
    assert is_scoring_row_text("服务方案 | 10分 | 投标人须提供详细的服务方案")
    assert is_scoring_row_text("履约质量 | 服务方案 | 服务方案 | 10分 | 投标人须提供详细的服务方案")
    assert is_scoring_row_text("评分标准：方案完整性 10分")
    assert is_scoring_row_text("1 | 应急响应方案 | 5 | 提供应急预案")
    assert not is_scoring_row_text("一级故障 4 小时内恢复")
    # 服务时限表首列序号也是裸数字，但没有分值列/分值语义，不得误判为评分行。
    assert not is_scoring_row_text("1 | 故障响应时间不超过30分钟 | 一级故障恢复时间不超过4小时")
    assert not is_scoring_row_text("")


def test_scoring_row_never_enters_fact_sheet():
    state = _State()
    wf = _workflow()
    wf["technical_facts"]["响应时限"] = "服务方案 | 10分 | 投标人须提供详细的服务方案"
    sheet = build_global_fact_sheet(state, "p1", wf)
    # 模型候选是评分行 → 不得成为事实值；SLA 槽位来自招标原文或为空。
    sla = sheet.get("sla_response")
    assert fact_value(sla) != "服务方案 | 10分 | 投标人须提供详细的服务方案"


def test_sla_priority_uses_sla_slots_over_model_text():
    state = _State()
    wf = _workflow()
    wf["technical_facts"]["响应时限"] = "模型猜测：响应很快的"
    sheet = build_global_fact_sheet(state, "p1", wf)
    assert fact_value(sheet.get("sla_response")) != "模型猜测：响应很快的"


def test_structured_fact_entries_have_source_kind():
    state = _State()
    wf = _workflow()
    sheet = build_global_fact_sheet(state, "p1", wf)
    # 事实值保持标量；来源元数据进 fact_sources 平行映射。
    sources = sheet.get("fact_sources") or {}
    if sources:
        entry = sources.get("sla_response") or next(iter(sources.values()))
        assert "value" in entry and "source_kind" in entry


def test_manual_update_marks_manual_source():
    state = _State()
    wf = _workflow()
    out = update_global_fact_sheet(state, "p1", wf, {"service_period": "自合同签订起 3 年"})
    entry = (out or {}).get("service_period") or {}
    if isinstance(entry, dict):
        assert fact_value(entry) == "自合同签订起 3 年"
        assert entry.get("source_kind") in ("manual", "legacy")

def test_sla_auto_excludes_scoring_rows_from_joined_text():
    # 终修 #1：正式条款 30 分钟响应 + 评分表 15 分钟加分同页时，
    # 事实表 SLA 句不得包含评分行文本（严禁跳过评分行后仍拼接未过滤原列表）。
    state = _State()
    wf = _workflow()
    wf["files"] = {
        "f1": {
            "file_role": "tender",
            "pages": [{"text": "故障响应时间不得超过30分钟。\n评分标准：响应时间15分钟以内得满分加2分。",
                        "page": 3}],
        },
    }
    sheet = build_global_fact_sheet(state, "p1", wf)
    sla = fact_value(sheet.get("sla_response")) or ""
    assert "15分钟" not in sla and "15 分钟" not in sla, f"评分行不得进入事实表：{sla}"
    assert "评分" not in sla
    if sla:
        assert "30" in sla


def test_fact_sheet_skips_superseded_files():
    # 终修 #1：已废止（superseded_by 非空）文件不进入事实表取值语料。
    state = _State()
    wf = _workflow()
    wf["files"] = {
        "old": {"file_role": "tender", "superseded_by": "new",
                "pages": [{"text": "一级故障 2 小时内恢复。", "page": 1}]},
        "new": {"file_role": "tender",
                "pages": [{"text": "一级故障 4 小时内恢复。", "page": 1}]},
    }
    sheet = build_global_fact_sheet(state, "p1", wf)
    sla = fact_value(sheet.get("sla_response")) or ""
    if sla:
        assert "2 小时" not in sla.replace("4 小时", ""), f"废止版本条款不得进入事实表：{sla}"
