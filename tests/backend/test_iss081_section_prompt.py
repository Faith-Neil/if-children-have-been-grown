import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'backend' / 'bid-core'))

from icg.domain.technical_section_prompt import SECTION_SYSTEM_V2, build_section_prompt


def workflow():
    return {
        "technical_outline": {"headings": [
            {"number": "2", "title": "巡检服务", "task_id": "t1", "role": "core_solution"},
            {"number": "3", "title": "应急恢复", "task_id": "t2", "role": "core_solution"},
        ]},
        "files": {},
    }


def commitments():
    return [
        {"commitment_key": "sla.recovery", "frozen_value": "2小时内恢复", "stance": "comply", "evidence_status": "tender_only", "owner_chapter_id": "t2", "source_requirement_ids": ["r1"]},
        {"commitment_key": "frequency.inspection", "frozen_value": "每月至少巡检1次", "stance": "comply", "evidence_status": "tender_only", "owner_chapter_id": "t1", "source_requirement_ids": ["r2"]},
    ]


def test_other_outline_headings_and_ownership_are_injected():
    prompt, _ = build_section_prompt(
        "巡检服务", [], {"task_id": "t1", "response_points": []}, workflow(), "",
        entry={"number": "2", "target_words": 200}, path="2 巡检服务",
    )
    assert "全书其他章节归属与禁止重复区" in prompt
    assert "3 应急恢复" in prompt
    assert "完整技术栈清单、团队配置总表、通用 SLA 分级总表" in prompt


def test_commitment_ledger_is_injected_with_no_invented_sla_constraint():
    owned, referenced = commitments()[1:], commitments()[:1]
    prompt, _ = build_section_prompt(
        "巡检服务", [], {"task_id": "t1", "response_points": []}, workflow(), "",
        entry={"number": "2", "target_words": 200, "owned_commitments": owned, "referenced_commitments": referenced}, path="2 巡检服务",
    )
    assert "冻结承诺账本" in prompt
    assert "frequency.inspection: 每月至少巡检1次" in prompt
    assert "sla.recovery: 2小时内恢复" in prompt
    assert "严禁自编任何未在招标原文或上述冻结承诺账本中登记" in prompt


def test_dynamic_section_number_replaces_fixed_example():
    assert "2.1.1" not in SECTION_SYSTEM_V2
    prompt, _ = build_section_prompt(
        "应急恢复", [], {"task_id": "t2", "response_points": []}, workflow(), "",
        entry={"number": "7.2", "target_words": 200}, path="7.2 应急恢复",
    )
    assert "当前节编号为 7.2" in prompt
    assert "7.2.1、7.2.2" in prompt


def test_structural_tables_and_private_evidence_placeholders_are_distinct():
    assert "结构性方案表" in SECTION_SYSTEM_V2
    assert "必须直接输出规范 Markdown 表格" in SECTION_SYSTEM_V2
    assert "事实性私有证据" in SECTION_SYSTEM_V2
    assert "严禁用占位符替代" in SECTION_SYSTEM_V2


def test_dual_blueprint_commitments_reach_real_section_user_prompt():
    from icg.domain.technical_volume import build_volume_blueprints, _section_user
    from icg.domain.technical_blueprint import build_document_blueprint
    leaf = {"number": "2", "title": "应急恢复", "task_id": "t2", "requirement_ids": ["r1"]}
    rows = {"r1": {"id": "r1", "text": "故障2小时内恢复", "status": "confirmed"}}
    tasks = {"t2": {"task_id": "t2", "title": "应急恢复", "response_points": ["故障恢复"]}}
    commitments = [{"commitment_key": "sla.recovery", "frozen_value": "2小时内恢复", "stance": "comply", "evidence_status": "tender_only", "owner_chapter_id": "t2", "source_requirement_ids": ["r1"]}]
    cards = build_volume_blueprints([leaf], rows, tasks, commitments)
    document = build_document_blueprint([leaf], rows, tasks)
    for key, card in cards.items():
        document["sections"][key]["owned_commitments"] = list(card.get("owned_commitments") or [])
        document["sections"][key]["referenced_commitments"] = list(card.get("referenced_commitments") or [])
    wf = workflow(); wf["document_blueprint"] = document; wf["writing_blueprints"] = cards
    prompt = _section_user("应急恢复", [rows["r1"]], tasks["t2"], wf, "", path="2 应急恢复")
    assert "冻结承诺账本" in prompt
    assert "sla.recovery: 2小时内恢复" in prompt
