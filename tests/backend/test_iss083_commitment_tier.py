# ISSUE-083 PR-2 §5.3：承诺分级 T0~T3、拍板转 T1 与版本 +1、拍板权限（合成数据）。
import pytest

from icg.domain.commitment_ledger import (
    COMMITMENT_TIERS, _entry_tier, apply_decision, ledger_entries, t2_pending_workflow,
)
from icg.domain.domain import DomainError


def _wf(entries):
    return {"technical_facts": {"commitment_ledger": {"entries": entries, "version": 3}}}


class _User:
    class user:
        id = "u-lead"
        name = "负责人"


def test_tier_classification():
    assert _entry_tier("redline", "comply", "", "基线") == "T0"
    assert _entry_tier("sla", "missing_evidence", "", "基线") == "T0"
    assert _entry_tier("sla", "comply", "人工值", "基线") == "T1"
    assert _entry_tier("sla", "exceed", "", "基线") == "T2"
    # T3 永不自动产生。
    for category, stance in (("sla", "comply"), ("redline", "comply"), ("sla", "exceed")):
        assert _entry_tier(category, stance, "", "基线") != "T3"


def test_missing_tier_reads_as_t1():
    wf = _wf([{"commitment_key": "sla.response", "frozen_value": "15 分钟"}])
    entries = ledger_entries(wf)
    assert entries[0]["tier"] == "T1"


def test_approve_t2_turns_t1_and_bumps_version():
    wf = _wf([{"commitment_key": "sla.extra", "tier": "T2", "frozen_value": "延保 3 个月"}])
    entry = apply_decision(wf, "sla.extra", "approve", "同意", _User(), now=0)
    assert entry["tier"] == "T1"
    assert entry["approved_by"] == "u-lead"
    assert wf["technical_facts"]["commitment_ledger"]["version"] == 4


def test_reject_t2_keeps_tier():
    wf = _wf([{"commitment_key": "sla.extra", "tier": "T2", "frozen_value": "延保 3 个月"}])
    entry = apply_decision(wf, "sla.extra", "reject", "不做", _User(), now=0)
    assert entry["tier"] == "T2"
    assert entry["decision"] == "reject"


def test_t3_cannot_be_decided_online():
    wf = _wf([{"commitment_key": "legal.1", "tier": "T3", "frozen_value": "不可撤销"}])
    with pytest.raises(DomainError) as err:
        apply_decision(wf, "legal.1", "approve", "", _User(), now=0)
    assert err.value.code == "COMMITMENT_DECISION_REQUIRED"


def test_t2_pending_listed():
    wf = _wf([
        {"commitment_key": "sla.extra", "tier": "T2", "frozen_value": "延保 3 个月"},
        {"commitment_key": "sla.approved", "tier": "T2", "frozen_value": "x", "approved_by": "u"},
    ])
    pending = t2_pending_workflow(wf)
    assert [hit["entry_id"] for hit in pending] == ["sla.extra"]
