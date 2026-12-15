import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'backend' / 'bid-core'))

from icg.domain.metric_slots import Slot, compare, parse_interval
from icg.domain.personnel_name_guard import unregistered_person_names
from icg.domain.technical_constraint_check import evaluate_volume
from icg.domain.technical_constraint_coverage import quantities
from icg.domain.technical_quality import _fake_name_hits
from icg.domain.technical_verifier import _fake_person_name_warnings
from icg.domain.text_humanizer import humanize_text


def workflow(lines):
    return {"technical_sidecars": {"rejection_lines": lines}}


def test_trailing_inner_is_upper_bound_and_shorter_commitment_passes():
    constraint = "核心系统故障恢复时间不得超过2小时，不满足则作废标处理"
    result = evaluate_volume(workflow([constraint]), [
        {"key": "s1", "title": "应急", "body": "核心系统发生故障后1小时内完成恢复。", "rows": []}
    ])
    assert result["status"] == "passed"
    item = quantities("1小时内完成恢复")[0]
    assert item["direction"] == "upper" and item["low"] == 0 and item["high"] == 60


def test_independently_unitized_range_endpoints_are_normalized():
    item = quantities("备件送达时间为30分钟至2小时")[0]
    assert item["direction"] == "range"
    assert item["low"] == 30 and item["high"] == 120


def test_person_name_detection_is_structural_shared_and_not_a_fixed_blacklist():
    body = "| 姓名 | 岗位 | 职责 |\n|---|---|---|\n| 赵强 | 项目经理 | 统筹 |\n项目经理：周敏负责现场协调。\n驻场工程师：孙涛负责巡检。\n"
    expected = {"赵强", "周敏", "孙涛"}
    assert expected.issubset(set(unregistered_person_names(body)))
    assert _fake_person_name_warnings(body)
    assert _fake_name_hits(body)
    assert not unregistered_person_names("[表格占位符：类型=人员配置表]\n项目经理由一名驻场工程师担任。")
    assert not unregistered_person_names(body, evidence_text="赵强 周敏 孙涛")


def test_hollow_openers_are_removed_but_substantive_commitments_survive():
    hollow = "本项目严格遵循先进性、实用性、可靠性原则。\n本方案充分响应招标文件各项要求。\n我公司始终秉承客户至上服务理念。\n按月巡检并留存记录。"
    cleaned = humanize_text(hollow)
    assert "先进性、实用性、可靠性" not in cleaned
    assert "充分响应招标文件" not in cleaned
    assert "客户至上" not in cleaned
    assert "按月巡检并留存记录" in cleaned
    substantive = "本项目严格遵循GB/T 22239-2019要求，备份恢复时间为2小时。"
    assert substantive in humanize_text(substantive)


def test_interval_containing_point_is_compatible_in_metric_slots():
    interval = Slot("sla", "response", "general", parse_interval("0-120分钟"), "0-120分钟", direction="exact")
    point = Slot("sla", "response", "general", parse_interval("120分钟"), "120分钟", direction="exact")
    assert compare(interval, point) == "ok"
    assert compare(point, interval) == "ok"


def test_ticket_and_dispatch_are_generic_it_terms():
    data = json.loads((Path(__file__).resolve().parents[2] / 'backend' / 'bid-core' / 'icg' / 'taxonomy' / 'industry_lexicon.json').read_text(encoding='utf-8'))
    assert "工单" in data["generic_it"]
    assert "调度" in data["generic_it"]
