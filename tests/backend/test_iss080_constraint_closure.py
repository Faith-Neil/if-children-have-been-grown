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


def test_subject_alone_does_not_count_as_redline_response():
    constraint = "核心系统故障恢复时间不得超过2小时，不满足则作废标处理"
    result = evaluate_volume(workflow([constraint]), [
        {"key": "s1", "title": "巡检", "body": "核心系统每日巡检并留档。", "rows": []}
    ])
    assert result["status"] == "failed"
    assert any(item.get("reason") == "unaddressed" for item in result["missing"])


def test_english_metric_redline_without_response_is_unaddressed():
    constraint = "核心数据RPO不得超过15分钟，不满足则作废标处理"
    result = evaluate_volume(workflow([constraint]), [
        {"key": "s1", "title": "运维", "body": "核心系统每日巡检并留档。", "rows": []}
    ])
    assert result["status"] == "failed"
    assert any(item.get("reason") == "unaddressed" for item in result["missing"])


def test_action_and_quantified_threshold_together_count_as_covered():
    constraint = "核心系统故障恢复时间不得超过2小时，不满足则作废标处理"
    result = evaluate_volume(workflow([constraint]), [
        {"key": "s1", "title": "应急", "body": "核心系统发生故障后2小时内完成恢复，并留存处置记录。", "rows": []}
    ])
    assert result["status"] == "passed"
    assert result["missing"] == []


def test_english_metric_requires_quantified_commitment():
    constraint = "核心数据RPO不得超过15分钟，不满足则作废标处理"
    missing_quantity = evaluate_volume(workflow([constraint]), [
        {"key": "s1", "title": "备份", "body": "核心数据RPO按策略保护。", "rows": []}
    ])
    assert missing_quantity["status"] == "failed"
    covered = evaluate_volume(workflow([constraint]), [
        {"key": "s1", "title": "备份", "body": "核心数据RPO控制在15分钟以内。", "rows": []}
    ])
    assert covered["status"] == "passed"
    assert covered["missing"] == []


def test_service_window_can_be_response_without_fake_duration_threshold():
    constraint = "须保证7×24小时远程响应，不满足则作废标处理"
    result = evaluate_volume(workflow([constraint]), [
        {"key": "s1", "title": "响应", "body": "提供全天候远程响应，并留存服务记录。", "rows": []}
    ])
    assert result["status"] == "passed"
    assert result["missing"] == []


def test_standard_and_model_tokens_must_be_explicitly_carried():
    cases = [
        ("平台须兼容ISO 27001信息安全体系，不满足则作废标处理", "平台兼容ISO 27001信息安全体系。", "passed"),
        ("平台须兼容ISO 27001信息安全体系，不满足则作废标处理", "平台兼容信息安全体系。", "failed"),
        ("系统须支持A100型号设备，不满足则作废标处理", "系统支持A100型号设备。", "passed"),
        ("系统须支持A100型号设备，不满足则作废标处理", "系统支持其他型号设备。", "failed"),
    ]
    for constraint, body, expected in cases:
        result = evaluate_volume(workflow([constraint]), [{"key": "s1", "title": "兼容", "body": body, "rows": []}])
        assert result["status"] == expected, (constraint, body, result)
