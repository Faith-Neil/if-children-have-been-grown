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


def test_negative_or_unfinished_recovery_is_not_positive_coverage():
    constraint = "核心系统故障后2小时内完成恢复，不满足则作废标处理"
    negative = evaluate_volume(workflow([constraint]), [{"key": "s1", "title": "应急", "body": "核心系统发生故障后1小时内未完成恢复。", "rows": []}])
    positive = evaluate_volume(workflow([constraint]), [{"key": "s1", "title": "应急", "body": "核心系统发生故障后1小时内完成恢复。", "rows": []}])
    assert negative["status"] == "failed"
    assert positive["status"] == "passed"


def test_inverted_mixed_unit_range_never_covers_redline():
    constraint = "核心系统故障恢复不得超过2小时，不满足则作废标处理"
    inverted = evaluate_volume(workflow([constraint]), [{"key": "s1", "title": "应急", "body": "核心系统发生故障后3小时至30分钟完成恢复。", "rows": []}])
    normal = evaluate_volume(workflow([constraint]), [{"key": "s1", "title": "应急", "body": "核心系统发生故障后30分钟至1.5小时完成恢复。", "rows": []}])
    assert inverted["status"] == "failed"
    assert normal["status"] == "passed"


def test_comma_prefixed_staffing_and_frequency_commitments_survive_humanizer():
    text = "\u6211\u65b9\u5145\u5206\u54cd\u5e94\u62db\u6807\u8981\u6c42\uff0c\u73b0\u573a\u914d\u59073\u540d\u4e13\u804c\u5de5\u7a0b\u5e08\u3002\n\u6309\u6708\u63d0\u4ea4\u670d\u52a1\u62a5\u544a\u3002"
    cleaned = humanize_text(text)
    assert "\u73b0\u573a\u914d\u59073\u540d\u4e13\u804c\u5de5\u7a0b\u5e08" in cleaned
    assert "\u6309\u6708\u63d0\u4ea4\u670d\u52a1\u62a5\u544a" in cleaned


def test_tender_negated_deadline_is_kept_but_body_negation_is_excluded():
    constraint = "\u6838\u5fc3\u7cfb\u7edf\u6545\u969c\u540e2\u5c0f\u65f6\u5185\u672a\u5b8c\u6210\u6062\u590d\u89c6\u4e3a\u65e0\u6548\u6295\u6807"
    missing = evaluate_volume(workflow([constraint]), [{"key": "s1", "title": "\u5e94\u6025", "body": "\u6838\u5fc3\u7cfb\u7edf\u6545\u969c\u540e\u5b8c\u6210\u6062\u590d\u3002", "rows": []}])
    covered = evaluate_volume(workflow([constraint]), [{"key": "s1", "title": "\u5e94\u6025", "body": "\u6838\u5fc3\u7cfb\u7edf\u6545\u969c\u540e1\u5c0f\u65f6\u5185\u5b8c\u6210\u6062\u590d\u3002", "rows": []}])
    assert missing["status"] == "failed"
    assert covered["status"] == "passed"


def test_timeout_alarm_and_prevention_phrases_are_positive():
    constraint = "\u6838\u5fc3\u7cfb\u7edf\u6545\u969c\u540e2\u5c0f\u65f6\u5185\u5b8c\u6210\u6062\u590d\uff0c\u4e0d\u6ee1\u8db3\u5219\u4f5c\u5e9f\u6807\u5904\u7406"
    for body in ("\u6838\u5fc3\u7cfb\u7edf\u53d1\u751f\u6545\u969c\u540e1\u5c0f\u65f6\u5185\u5b8c\u6210\u6062\u590d\u5e76\u8bb0\u5f55\u8d85\u65f6\u544a\u8b66\u3002", "1\u5c0f\u65f6\u5185\u5b8c\u6210\u6062\u590d\uff0c\u786e\u4fdd\u4e0d\u8d85\u65f6\u3002"):
        assert evaluate_volume(workflow([constraint]), [{"key": "s1", "title": "\u5e94\u6025", "body": body, "rows": []}])["status"] == "passed"


def test_humanizer_does_not_split_comma_inside_book_title_parentheses():
    text = "\u672c\u9879\u76ee\u4e25\u683c\u9075\u5faa\u300a\u503c\u73ed\u7ba1\u7406\u529e\u6cd5\uff08V1.0\uff0c\u8bd5\u884c\uff09\u300b\u3002"
    assert text in humanize_text(text)
