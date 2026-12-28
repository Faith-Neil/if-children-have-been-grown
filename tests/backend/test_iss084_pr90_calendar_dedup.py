"""Equal normalized minutes do not erase distinct elapsed/workday evidence."""
import pytest

from icg.domain.metric_slots import prefer_specific_severity, sla_slots


@pytest.mark.parametrize("order", [
    ("一级故障1个工作日内恢复。", "一级故障24小时内恢复。"),
    ("一级故障24小时内恢复。", "一级故障1个工作日内恢复。"),
])
def test_calendar_domains_survive_sla_dedup_in_either_order(order):
    slots = sla_slots("".join(order))
    assert {(s.value.high, s.value.raw) for s in slots} == {
        (1440, "1个工作日"), (1440, "24小时")
    }
    assert {s.value.raw for s in prefer_specific_severity(slots)} == {"1个工作日", "24小时"}


def test_same_elapsed_calendar_still_dedupes_equivalent_units():
    # 1自然日 and 24小时 are equivalent on the legacy elapsed-minute axis.
    slots = sla_slots("一级故障1自然日内恢复。一级故障24小时内恢复。")
    assert len(slots) == 1
    assert slots[0].value.high == 1440


def test_specific_grade_suppresses_only_same_calendar_shadow():
    slots = (
        sla_slots("一级故障1个工作日内恢复。")
        + sla_slots("24小时内恢复。")
        + sla_slots("1个工作日内恢复。")
    )
    result = prefer_specific_severity(slots)
    assert {(s.severity, s.value.raw) for s in result} == {
        ("critical", "1个工作日"), ("unknown", "24小时"),
    }
