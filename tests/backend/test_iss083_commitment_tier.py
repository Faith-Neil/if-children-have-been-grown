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

# ---------------------------------------------------------- 终修轮回归（拍板绑定）

def _refreeze_wf(history_quote="历史项目一级故障 1 小时内恢复"):
    return {
        "requirements": {"r1": {
            "id": "r1", "technical_clause": True,
            "text": "一级故障 4 小时内恢复", "extracted_summary": "一级故障 4 小时内恢复",
            "requirement_scope": "technical", "history_quote": history_quote,
        }},
        "technical_facts": {},
    }


def _live_entries(wf):
    return wf["technical_facts"]["commitment_ledger"]["entries"]


def test_reject_preserved_across_refreeze_and_no_repend():
    # 终修 #3①：拒绝 T2 缩短恢复时限后重生成（重冻）→ 决定仍为 reject、审计字段留痕、
    # 不再退回待拍板，evidence_gate 待拍板拦截不再触发。
    from icg.domain.commitment_ledger import freeze_commitment_ledger
    from icg.domain.evidence_gate import t2_pending_hits
    wf = _refreeze_wf()
    freeze_commitment_ledger(wf)
    entry = [x for x in _live_entries(wf) if str(x.get("tier")) == "T2"][0]
    key = entry["commitment_key"]
    apply_decision(wf, key, "reject", "不承诺缩短恢复时限", _User(), now=0)
    freeze_commitment_ledger(wf)
    after = [x for x in _live_entries(wf) if x.get("commitment_key") == key][0]
    assert after["decision"] == "reject"
    assert after["approved_by"] == "u-lead"
    assert after["decision_note"] == "不承诺缩短恢复时限"
    assert after["tier"] == "T2", "拒绝不改变分级，但绝不退回待拍板"
    assert t2_pending_hits(wf) == [], "已拒绝条目不得再触发待拍板拦截"


def test_approve_preserved_across_refreeze():
    # 终修 #3 补充：approve 同样跨重冻结保留并转 T1。
    from icg.domain.commitment_ledger import freeze_commitment_ledger
    wf = _refreeze_wf()
    freeze_commitment_ledger(wf)
    entry = [x for x in _live_entries(wf) if str(x.get("tier")) == "T2"][0]
    key = entry["commitment_key"]
    apply_decision(wf, key, "approve", "同意增值承诺", _User(), now=0)
    freeze_commitment_ledger(wf)
    after = [x for x in _live_entries(wf) if x.get("commitment_key") == key][0]
    assert after["decision"] == "approve" and after["tier"] == "T1"
    assert after["approved_by"] == "u-lead" and after["approved_at"]


def test_value_or_basis_change_requires_redecision():
    # 终修 #3②：批准 2h 后重匹配变为 1h 再重生成 → 1h 不继承旧批准，回到待拍板。
    from icg.domain.commitment_ledger import freeze_commitment_ledger
    from icg.domain.evidence_gate import t2_pending_hits
    wf = _refreeze_wf(history_quote="历史项目一级故障 2 小时内恢复")
    freeze_commitment_ledger(wf)
    entry = [x for x in _live_entries(wf) if str(x.get("tier")) == "T2"][0]
    key = entry["commitment_key"]
    assert "2" in str(entry["frozen_value"])
    apply_decision(wf, key, "approve", "同意 2 小时增值", _User(), now=0)
    # 重匹配：历史依据变为 1 小时 → 承诺值变化。
    wf["requirements"]["r1"]["history_quote"] = "历史项目一级故障 1 小时内恢复"
    freeze_commitment_ledger(wf)
    after = [x for x in _live_entries(wf) if x.get("commitment_key") == key][0]
    assert "1" in str(after["frozen_value"])
    assert not after.get("decision"), "承诺值变化后绝不沿用旧批准"
    assert not after.get("approved_by")
    assert str(after.get("tier")) == "T2"
    assert t2_pending_hits(wf), "值变后重新进入待拍板"


def test_same_value_decision_not_inherited_after_first_revoked():
    # PR-2 尾项：两条同类同值承诺，第一条废止后重冻导致第二条 key 前移；
    # 决定复用必须绑定稳定 source_requirement_id，第二条绝不继承第一条的 reject/approve。
    from icg.domain.commitment_ledger import freeze_commitment_ledger
    row1 = {
        "id": "r1", "technical_clause": True,
        "text": "一级故障 4 小时内恢复", "extracted_summary": "一级故障 4 小时内恢复",
        "requirement_scope": "technical", "history_quote": "历史项目一级故障 1 小时内恢复",
    }
    row2 = dict(row1, id="r2")
    wf = {"requirements": {"r1": row1, "r2": row2}, "technical_facts": {}}
    freeze_commitment_ledger(wf)
    entries = _live_entries(wf)
    first = next(item for item in entries if item.get("source_requirement_ids") == ["r1"])
    apply_decision(wf, first["commitment_key"], "reject", "不承诺缩短恢复时限", _User(), now=0)
    wf["requirements"]["r1"]["superseded_by"] = "r3"
    freeze_commitment_ledger(wf)
    remaining = [item for item in _live_entries(wf) if item.get("source_requirement_ids") == ["r2"]]
    assert len(remaining) == 1
    assert not remaining[0].get("decision")
    assert not remaining[0].get("approved_by")
