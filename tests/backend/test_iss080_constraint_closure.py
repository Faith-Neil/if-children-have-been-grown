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


def test_chinese_metric_threshold_is_verifiable():
    constraint = "设备质保期不少于3年，不满足则作废标处理"
    compliant = evaluate_volume(workflow([constraint]), [{"key": "s1", "title": "质保", "body": "设备质保期为3年。", "rows": []}])
    assert compliant["status"] == "passed"
    weaker = evaluate_volume(workflow([constraint]), [{"key": "s1", "title": "质保", "body": "设备质保期为1年。", "rows": []}])
    assert weaker["status"] == "failed"


def test_quantity_interval_direction_and_containment():
    constraint = "系统恢复须不超过2小时，不满足则作废标处理"
    reverse = evaluate_volume(workflow([constraint]), [{"key": "s1", "title": "恢复", "body": "系统的恢复服务需至少2小时。", "rows": []}])
    assert reverse["status"] == "failed"
    for body in ("系统恢复时间不超过1.5小时。", "2小时内恢复。"):
        result = evaluate_volume(workflow([constraint]), [{"key": "s1", "title": "恢复", "body": body, "rows": []}])
        assert result["status"] == "passed", body


def test_frequency_period_is_preserved():
    constraint = "每月至少巡检1次，不满足则作废标处理"
    yearly = evaluate_volume(workflow([constraint]), [{"key": "s1", "title": "巡检", "body": "每年巡检1次。", "rows": []}])
    assert yearly["status"] == "failed"
    for body in ("每月巡检2次。", "每周巡检1次。"):
        result = evaluate_volume(workflow([constraint]), [{"key": "s1", "title": "巡检", "body": body, "rows": []}])
        assert result["status"] == "passed", body


def test_response_deadline_is_not_service_window():
    constraint = "须保证7×24小时远程响应，不满足则作废标处理"
    deadline = evaluate_volume(workflow([constraint]), [{"key": "s1", "title": "响应", "body": "故障发生后24小时内提供远程应答。", "rows": []}])
    assert deadline["status"] == "failed"
    window = evaluate_volume(workflow([constraint]), [{"key": "s1", "title": "响应", "body": "提供7×24小时全天候远程响应。", "rows": []}])
    assert window["status"] == "passed"


def test_quantity_binds_to_the_same_action_not_adjacent_triage():
    constraint = "系统恢复时限不得超过2小时，不满足则作废标处理"
    result = evaluate_volume(workflow([constraint]), [{"key": "s1", "title": "恢复", "body": "系统的恢复预计耗时4小时。1小时内开始排查。", "rows": []}])
    assert result["status"] == "failed"


def test_model_and_standard_version_match_complete_identifier():
    model_constraint = "系统须支持A100型号设备，不满足则作废标处理"
    wrong_model = evaluate_volume(workflow([model_constraint]), [{"key": "s1", "title": "兼容", "body": "系统支持A1000型号设备。", "rows": []}])
    assert wrong_model["status"] == "failed"
    right_model = evaluate_volume(workflow([model_constraint]), [{"key": "s1", "title": "兼容", "body": "系统支持A100型号设备。", "rows": []}])
    assert right_model["status"] == "passed"

    standard_constraint = "平台须兼容ISO/IEC 27001:2022，不满足则作废标处理"
    wrong_version = evaluate_volume(workflow([standard_constraint]), [{"key": "s1", "title": "兼容", "body": "平台兼容ISO/IEC 27001:2013。", "rows": []}])
    assert wrong_version["status"] == "failed"
    right_version = evaluate_volume(workflow([standard_constraint]), [{"key": "s1", "title": "兼容", "body": "平台兼容ISO/IEC 27001:2022。", "rows": []}])
    assert right_version["status"] == "passed"


def test_quantities_do_not_cross_bind_between_multiple_response_actions():
    constraint = "系统响应不得超过30分钟，系统恢复不得超过2小时，不满足则作废标处理"
    crossed = evaluate_volume(workflow([constraint]), [{"key": "s1", "title": "服务", "body": "系统2小时内响应，系统30分钟内恢复。", "rows": []}])
    assert crossed["status"] == "failed"
    correct = evaluate_volume(workflow([constraint]), [{"key": "s1", "title": "服务", "body": "系统30分钟内响应，系统2小时内恢复。", "rows": []}])
    assert correct["status"] == "passed"


def test_quantity_does_not_transfer_to_a_different_named_subject():
    constraint = "核心系统恢复时限不得超过2小时，不满足则作废标处理"
    wrong_subject = evaluate_volume(workflow([constraint]), [{"key": "s1", "title": "恢复", "body": "边缘节点2小时内恢复。", "rows": []}])
    assert wrong_subject["status"] == "failed"
    implicit_subject = evaluate_volume(workflow([constraint]), [{"key": "s1", "title": "恢复", "body": "2小时内恢复。", "rows": []}])
    assert implicit_subject["status"] == "passed"


def test_quantity_subjects_are_tracked_independently_for_multiple_actions():
    constraint = "服务器响应不得超过30分钟，数据库恢复不得超过2小时，不满足则作废标处理"
    correct = evaluate_volume(workflow([constraint]), [{"key": "s1", "title": "服务", "body": "服务器30分钟内响应，数据库2小时内恢复。", "rows": []}])
    assert correct["status"] == "passed"


def test_range_quantity_requires_body_inside_allowed_interval():
    constraint = "系统可用率须在99.5%-99.9%之间，不满足则作废标处理"
    inside = evaluate_volume(workflow([constraint]), [{"key": "s1", "title": "质量", "body": "系统可用率为99.8%。", "rows": []}])
    assert inside["status"] == "passed"
    outside = evaluate_volume(workflow([constraint]), [{"key": "s1", "title": "质量", "body": "系统可用率为99.4%。", "rows": []}])
    assert outside["status"] == "failed"


def test_frequency_does_not_transfer_to_a_different_named_subject():
    constraint = "核心系统每月至少巡检1次，不满足则作废标处理"
    wrong_subject = evaluate_volume(workflow([constraint]), [{"key": "s1", "title": "巡检", "body": "边缘节点每月巡检1次。", "rows": []}])
    assert wrong_subject["status"] == "failed"
    implicit_subject = evaluate_volume(workflow([constraint]), [{"key": "s1", "title": "巡检", "body": "每月巡检1次。", "rows": []}])
    assert implicit_subject["status"] == "passed"


def test_limited_continuous_duration_is_not_a_service_window():
    constraint = "须保证7×24小时远程响应，不满足则作废标处理"
    result = evaluate_volume(workflow([constraint]), [{"key": "s1", "title": "响应", "body": "提供8小时连续远程响应服务。", "rows": []}])
    assert result["status"] == "failed"
