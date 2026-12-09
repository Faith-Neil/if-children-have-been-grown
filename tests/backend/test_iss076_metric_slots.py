from icg.domain.metric_slots import Slot, cadence_slots, compare, headcount_slots, parse_interval, sla_slots


def slot(dimension, text, direction, unit_class="duration", severity="general"):
    return Slot("sla", dimension, severity, parse_interval(text, unit_class), text, direction=direction)


def test_metric_slots_three_directions_and_units():
    fact = slot("response", "30分钟", "upper")
    assert compare(fact, slot("response", "15分钟", "upper")) == "stricter"
    assert compare(fact, slot("response", "30分钟", "upper")) == "ok"
    assert compare(fact, slot("response", "1小时", "upper")) == "weaker"

    fact = slot("total_team_size", "12人", "lower", "person")
    assert compare(fact, slot("total_team_size", "15人", "lower", "person")) == "stricter"
    assert compare(fact, slot("total_team_size", "10人", "lower", "person")) == "weaker"


def test_metric_slots_interval_frequency_and_chinese_number():
    fact = slot("inspection", "每年1-2次", "interval", "frequency")
    assert fact.value.low == 1 and fact.value.high == 2 and fact.value.unit == "per_year"
    assert compare(fact, slot("inspection", "每年2次", "interval", "frequency")) == "ok"
    assert compare(fact, slot("inspection", "每月1次", "interval", "frequency")) == "disjoint"
    assert parse_interval("不少于三人", "person").low == 3


def test_headcount_slots_split_total_and_onsite():
    slots = headcount_slots("项目组共12人，其中驻场2人。岗位 | 人数\n| 运维工程师 | 3 |")
    pairs = {(item.dimension, int(item.value.low or 0)) for item in slots}
    assert ("total_team_size", 12) in pairs
    assert ("onsite_staff_count", 2) in pairs


def test_sla_and_cadence_extraction():
    sla = sla_slots("一级故障30分钟内响应，二级故障2小时内到场。")
    assert any(item.dimension == "response" and item.severity == "critical" and item.value.low == 30 for item in sla)
    assert any(item.dimension == "arrival" and item.severity == "major" and item.value.low == 120 for item in sla)
    cadence = cadence_slots("每月开展一次备份，每季度组织一次演练")
    assert any(item.dimension == "backup" and item.value.low == 12 for item in cadence)
    assert any(item.dimension == "drill" and item.value.low == 4 for item in cadence)
