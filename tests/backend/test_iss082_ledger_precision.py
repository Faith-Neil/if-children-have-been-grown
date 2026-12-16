import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'backend' / 'bid-core'))

from icg.domain.commitment_ledger import entries_from_workflow, freeze_commitment_ledger, partition_for_section
from icg.domain.industry_writing_guide import render_guide_block
from icg.domain.technical_section_prompt import _commitment_label, build_section_prompt
from icg.domain.text_humanizer import humanize_text
from icg.domain.export_sanitizer import strip_internal_markers


def row(rid, text, **kw):
    data = {"id": rid, "technical_clause": True, "text": text, "extracted_summary": text,
            "status": "confirmed", "source": {"page": 1, "quote": text}}
    data.update(kw)
    return data


def wf(rows, tasks=None):
    return {"requirements": {r["id"]: r for r in rows},
            "response_tasks": tasks or {}, "technical_facts": {}}


# ---- 分类精准度：普通功能/培训/伴随服务不误归 sla/headcount/frequency ----

def test_plain_function_clause_not_misclassified_as_sla():
    items = entries_from_workflow(wf([row("r1", "提供数据库备份与恢复检测服务")]))
    assert items[0]["category"] != "sla"

def test_training_clause_not_misclassified_as_headcount_or_sla():
    items = entries_from_workflow(wf([row("r1", "为招标人运维人员提供运维技术培训")]))
    assert items[0]["category"] not in ("sla", "headcount", "frequency")

def test_periodic_report_is_deliverable_not_sla():
    items = entries_from_workflow(wf([row("r1", "每满3个月提交一次运行服务报告")]))
    assert items[0]["category"] == "deliverable"

def test_quantified_sla_still_classified():
    items = entries_from_workflow(wf([row("r1", "故障响应时间不超过5分钟")]))
    assert items[0]["category"] == "sla"
    items = entries_from_workflow(wf([row("r2", "每季度至少完成1次系统巡检")]))
    assert items[0]["category"] == "frequency"


# ---- owner_chapter_id 落叶子节 ----

def test_owner_maps_to_leaf_task_not_parent_chapter():
    rows = [row("r1", "故障响应不超过5分钟"), row("r2", "每季度巡检1次")]
    tasks = {
        "t-fault": {"task_id": "t-fault", "chapter_id": "c1", "requirement_ids": ["r1"]},
        "t-inspect": {"task_id": "t-inspect", "chapter_id": "c1", "requirement_ids": ["r2"]},
    }
    ledger = freeze_commitment_ledger(wf(rows, tasks), now=1)
    by_id = {e["source_requirement_ids"][0]: e for e in ledger["entries"]}
    assert by_id["r1"]["owner_chapter_id"] == "t-fault"
    assert by_id["r2"]["owner_chapter_id"] == "t-inspect"
    owned, _ = partition_for_section(ledger["entries"], {"t-inspect", "3.2", "c1"})
    assert all(e["source_requirement_ids"] == ["r2"] for e in owned)


# ---- 空值量化指标 missing_evidence ----

def test_blank_staff_count_marked_missing_evidence():
    items = entries_from_workflow(wf([row("r1", "驻场运维人数不少于（　）人")]))
    assert items[0]["stance"] == "missing_evidence"
    assert items[0]["evidence_status"] == "missing_evidence"


# ---- 承诺块人类标签：零机器键进 Prompt ----

def test_commitment_label_strips_hash_keys():
    assert _commitment_label("sla.response") == "SLA-响应"
    assert _commitment_label("technical_spec.b9fd67b2") == "技术要求"
    assert _commitment_label("redline.908e5b68") == "硬红线"
    assert _commitment_label("headcount.onsite.2") == "人数-驻场#2"


def test_section_prompt_contains_no_machine_keys():
    workflow = {
        "technical_outline": {"headings": [{"number": "2", "title": "巡检服务", "task_id": "t1"}]},
        "files": {},
    }
    entry = {"number": "2", "target_words": 200, "owned_commitments": [
        {"commitment_key": "sla.response", "frozen_value": "5分钟", "stance": "comply", "evidence_status": "tender_only"},
        {"commitment_key": "technical_spec.b9fd67b2", "frozen_value": "支持国产化数据库", "stance": "comply", "evidence_status": "tender_only"},
        {"commitment_key": "redline.908e5b68", "frozen_value": "须满足等保要求", "stance": "comply", "evidence_status": "tender_only"},
    ]}
    prompt, _ = build_section_prompt("巡检服务", [], {"task_id": "t1", "response_points": []},
                                   workflow, "", entry=entry, path="2 巡检服务")
    assert "SLA-响应" in prompt and "技术要求" in prompt and "硬红线" in prompt
    for bad in ("sla.response", "technical_spec.b9fd67b2", "redline.908e5b68", "b9fd67b2", "908e5b68"):
        assert bad not in prompt


# ---- 行业指南按节主题切片 ----

def test_guide_sliced_by_section_topic():
    fault = render_guide_block("it_ops", section_title="故障响应与应急处置")
    assert "故障" in fault
    assert "巡检章节必须" not in fault
    inspect = render_guide_block("it_ops", section_title="季度巡检服务")
    assert "巡检" in inspect and "故障级别" not in inspect
    staff = render_guide_block("it_ops", section_title="人员配置与岗位职责")
    assert "巡检章节必须" not in staff and "故障章节必须" not in staff


# ---- humanizer/sanitizer 安全网 ----

def test_humanizer_strips_machine_keys_and_normalizes_placeholder():
    out = humanize_text("响应承诺见（sla.response）。资质见【待人工补充：人员证书】。值 technical_spec.b9fd67b2 已核。")
    assert "sla.response" not in out and "b9fd67b2" not in out and "technical_spec" not in out
    assert "[待人工补充：人员证书]" in out and "【待人工补充" not in out


def test_sanitizer_strips_machine_keys_and_normalizes_placeholder():
    out = strip_internal_markers("按 redline.908e5b68 执行；【待人工补充: 业绩合同】")
    assert "redline.908e5b68" not in out and "[待人工补充：业绩合同]" in out
