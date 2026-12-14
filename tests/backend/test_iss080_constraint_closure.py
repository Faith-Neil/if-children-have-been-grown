import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'backend' / 'bid-core'))
from icg.domain.technical_constraint_check import evaluate_volume, _violates


def workflow(lines):
    return {"technical_sidecars": {"rejection_lines": lines}}


def test_unwritten_l0_redline_is_reported_unaddressed():
    result = evaluate_volume(workflow(["核心系统故障恢复时间不得超过2小时，不满足则作废标处理"]), [
        {"key": "s1", "title": "服务方案", "body": "投标人提供日常巡检与培训服务。", "rows": []}
    ])
    assert result["status"] == "failed"
    assert any(item.get("reason") == "unaddressed" for item in result["missing"])


def test_numeric_weakening_and_semantic_refusal_are_detected():
    constraint = "核心系统故障恢复时间不得超过2小时，不满足则作废标处理"
    assert _violates(constraint, "核心系统故障恢复时间不超过4小时。")
    assert _violates(constraint, "核心系统故障恢复服务暂不支持。")
    assert _violates(constraint, "核心系统故障恢复需另行收费。")
    assert _violates(constraint, "核心系统故障恢复仅部分响应。")


def test_normal_commitments_and_double_negatives_do_not_false_positive():
    constraint = "核心系统故障恢复时间不得超过2小时，不满足则作废标处理"
    safe = [
        "核心系统故障恢复时间不超过2小时。",
        "核心系统故障恢复过程中不得发生数据丢失。",
        "核心系统故障恢复不会侵犯第三方权利，且无偏离。",
        "核心系统故障恢复完全响应招标要求。",
    ]
    for sentence in safe:
        assert not _violates(constraint, sentence), sentence
    result = evaluate_volume(workflow([constraint]), [{"key": "s1", "title": "应急", "body": "核心系统故障恢复时间不超过2小时。", "rows": []}])
    assert result["status"] == "passed"


def test_non_technical_rejection_lines_are_not_checked_as_tech_redlines():
    result = evaluate_volume(workflow(["投标人未缴纳投标保证金将被否决投标"]), [
        {"key": "s1", "title": "服务方案", "body": "技术服务方案正文。", "rows": []}
    ])
    assert result["status"] == "passed"
    assert result["missing"] == []
