# Why: reproduce dense, model-concentrated outline planning with synthetic
# requirements; verify the actual primary prompts and truthful failure path.
import json
import re
from collections import Counter
from copy import deepcopy

from icg.domain.technical_digest_outline import plan_technical_outline
from icg.domain.technical_blueprint import build_document_blueprint
from icg.domain.technical_section_prompt import build_section_prompt
from icg.domain.technical_scope import mount_candidates
from icg.domain.technical_outline import migrate_outline_content, render


class ConcentratingLocalModel:
    is_real_model = True
    is_local = True
    base_url = ""

    def __init__(self, topic=False, fail=False):
        self.calls = 0
        self.topic = topic
        self.fail = fail

    def suggest(self, system, user, profile=None):
        self.calls += 1
        if self.fail:
            return "{}"
        if "只规划章节骨架" in system or "目录骨架" in system and "nodes" in system:
            return json.dumps({"nodes": [{"level": 1, "title": "检查与实施方案"}]})
        # Deliberately pick one legal thematic destination for every batch;
        # planner, not another identical LLM retry, makes feasible children.
        refs = re.findall(r"(?m)^(T-[0-9]+|S-[0-9]+-[0-9]+) ", user)
        return json.dumps({"mounts": [{"node": "1" if self.topic else "1.1", "refs": refs}]})


def _workflow(count=141, mirror=True):
    workflow = {"requirements": {}, "files": {}, "outline_mode_preference": "scoring_mirror" if mirror else "topic"}
    if mirror:
        for group, title in enumerate(("设备检查方案", "维护操作方案", "技术监测方案", "服务交付方案"), 1):
            for p in range(2):
                rid = f"s{group}_{p}"
                text = title + f"细则第{p + 1}项逐项响应"
                workflow["requirements"][rid] = {
                    "id": rid, "technical_clause": True, "status": "pending",
                    "section_kind": "scoring", "score_item": title, "score": 10 if not p else None,
                    "score_point": bool(p), "criteria": title + "包含现场记录与复核", "text": text,
                    "source": {"page": group, "quote": text},
                }
    for i in range(count):
        rid = f"t{i}"
        text = f"设备检查期间执行校准步骤编号{i + 1}，完成后需将读数、状态与偏差填写入记录表并复核。"
        workflow["requirements"][rid] = {
            "id": rid, "technical_clause": True, "status": "pending", "section_kind": "spec",
            "text": text, "source": {"page": i // 20 + 10, "quote": text},
        }
    return workflow


def _validate_primary_and_prompt(workflow, plan):
    cap = plan["validation"]["capacity"]
    assert cap["passed"] and plan["validation"]["passed"], plan["validation"]
    leaves = [h for h in plan["headings"] if h.get("task_id")]
    assert max(h["level"] for h in plan["headings"]) <= 3
    attached = Counter(rid for h in leaves for rid in h["requirement_ids"])
    assert attached == Counter({row["id"]: 1 for row in mount_candidates(workflow)})
    tasks = {t["task_id"]: t for t in plan["tasks"]}
    rows = workflow["requirements"]
    blueprint = build_document_blueprint(leaves, rows, tasks, workflow=workflow)
    for heading in leaves:
        tid = heading["task_id"]
        task = tasks[tid]
        assert set(task["requirement_ids"]) == set(heading["requirement_ids"])
        entry = blueprint["sections"][tid]
        # Theme ownership must never hand another primary requirement off to a
        # sibling; even identical topic labels need their distinct obligations.
        assert set(task["response_points"]) <= set(entry["own_points"])
        prompt, audit = build_section_prompt(heading["title"], [rows[rid] for rid in task["requirement_ids"]],
                                             task, workflow, entry=entry, fact_sheet={})
        assert "本节必答要点:structured-compressed" not in audit["trimmed"]
        for rid in task["requirement_ids"]:
            if rid.startswith("t"):
                assert f"校准步骤编号{int(rid[1:]) + 1}，" in prompt
    return leaves


def test_dense_mirror_expands_model_leaf_without_changing_score_anchors():
    workflow = _workflow()
    model = ConcentratingLocalModel()
    plan = plan_technical_outline(workflow, model)
    assert not workflow["tree_model_failed"]
    leaves = _validate_primary_and_prompt(workflow, plan)
    assert model.calls == 7  # one real semantic mount call per batch, no rebalancing spin
    assert [h["title"] for h in plan["headings"] if h["level"] == 1] == [
        "设备检查方案", "维护操作方案", "技术监测方案", "服务交付方案",
    ]
    score = workflow["tender_digest"]["scoring"]
    assert [item["score"] for item in score] == [10, 10, 10, 10]
    assert all(h["scoring_item_id"] == score[0]["id"] for h in leaves if h["number"].startswith("1."))
    assert plan["validation"]["capacity"]["additional_leaves"] >= 4
    assert max(len(h["requirement_ids"]) for h in leaves) <= len(mount_candidates(workflow)) // 4


def test_topic_single_obligation_no_zero_capacity():
    workflow = _workflow(count=1, mirror=False)
    plan = plan_technical_outline(workflow, ConcentratingLocalModel(topic=True))
    assert len(_validate_primary_and_prompt(workflow, plan)) == 1
    assert plan["validation"]["capacity"]["leaf_limit"] == 1


def test_capacity_failure_retains_old_actual_mode_and_draft():
    workflow = _workflow(count=40)
    workflow["technical_word_cap"] = 300  # even minimal truthful responses cannot fit
    workflow["outline_mode"] = "topic"
    workflow["outline_mode_reason"] = "旧主题目录"
    workflow["plan_confirmed"] = True
    previous = {"headings": [{"level": 1, "number": "1", "title": "旧目录", "task_id": "task-old"}]}
    workflow["technical_outline"] = previous
    plan = plan_technical_outline(workflow, ConcentratingLocalModel())
    assert not plan["headings"] and workflow["tree_model_failed"]
    assert workflow["plan_confirmed"] is False
    assert workflow["technical_outline"] is previous and workflow["outline_mode"] == "topic"
    failure = workflow["outline_model_error"]
    assert failure["stage"] == "capacity" and failure["selected_mode"] == "scoring_mirror"
    assert failure["capacity"]["explicit_output_budget_conflict"]


def test_rebuild_split_preserves_old_task_body_once_and_stable_new_ids():
    workflow = _workflow(count=1)
    first = plan_technical_outline(workflow, ConcentratingLocalModel())
    old_outline = {"headings": deepcopy(first["headings"])}
    prior = next(h for h in old_outline["headings"] if h.get("task_id") and h["number"] == "1.1")
    old_body = "原稿中的唯一内容需要保留，不得重复或丢失。"
    old_text = render(old_outline["headings"]).replace(f'{prior["number"]} {prior["title"]}', f'{prior["number"]} {prior["title"]}\n{old_body}')
    workflow["technical_outline"] = old_outline
    extra = _workflow()["requirements"]
    workflow["requirements"].update(extra)
    next_plan = plan_technical_outline(workflow, ConcentratingLocalModel())
    assert any(h.get("task_id") == prior["task_id"] and h["level"] == 3 for h in next_plan["headings"])
    migration = migrate_outline_content(old_text, old_outline, next_plan["headings"], render(next_plan["headings"]))
    assert migration["text"].count(old_body) == 1
    assert not any(old_body in orphan["body"] for orphan in migration["orphaned_content"])
    workflow["technical_outline"] = {"headings": deepcopy(next_plan["headings"])}
    repeated = plan_technical_outline(workflow, ConcentratingLocalModel())
    assert {h["title"]: h.get("task_id") for h in repeated["headings"]} == {
        h["title"]: h.get("task_id") for h in next_plan["headings"]
    }


def test_topic_many_empty_model_leaves_one_real_obligation_is_discretely_feasible():
    class ManyLeaves(ConcentratingLocalModel):
        def suggest(self, system, user, profile=None):
            if "nodes" in system and "骨架" in system:
                self.calls += 1
                return json.dumps({"nodes": [{"level": 1, "title": f"技术主题{i}"} for i in range(1, 9)]})
            return super().suggest(system, user, profile)

    workflow = _workflow(count=1, mirror=False)
    model = ManyLeaves(topic=True)
    plan = plan_technical_outline(workflow, model)
    assert model.calls == 2
    assert plan["validation"]["capacity"]["passed"]
    assert len([h for h in plan["headings"] if h.get("task_id")]) == 1


def test_non_narrative_score_ids_do_not_become_primary_mounts():
    workflow = _workflow(count=1)
    workflow["requirements"]["proof"] = {
        "id": "proof", "technical_clause": True, "status": "pending", "section_kind": "scoring",
        "score_item": "证照证明", "score": 8, "scoring_volume": "technical", "response_mode": "evidentiary",
        "criteria": "提供证明材料", "text": "提供证明材料", "source": {"page": 1, "quote": "证照证明"},
    }
    workflow["requirements"]["price"] = {
        "id": "price", "technical_clause": True, "status": "pending", "section_kind": "scoring",
        "score_item": "投标总报价", "score": 40, "scoring_volume": "price", "response_mode": "evidentiary",
        "criteria": "价格公式", "text": "投标总报价", "source": {"page": 1, "quote": "价格公式"},
    }
    plan = plan_technical_outline(workflow, ConcentratingLocalModel())
    actual = {rid for task in plan["tasks"] for rid in task["requirement_ids"]}
    assert "proof" not in actual and "price" not in actual
    assert {"proof", "price"}.isdisjoint({row["id"] for row in mount_candidates(workflow)})


def test_auto_mount_never_bypasses_capacity_on_confirm_even_if_requested():
    from icg.domain.outline_auto_mount import auto_mount_remaining
    rows = {
        "a": {"id": "a", "text": "每日巡检温度记录", "source": {"page": 1}},
        "b": {"id": "b", "text": "库存登记", "source": {"page": 7}},
        "c": {"id": "c", "text": "巡检温度记录复核", "source": {"page": 1}},
    }
    for row in rows.values():
        row.update(technical_clause=True, status="confirmed", section_kind="spec")
    headings = [
        {"level": 1, "number": "1", "title": "巡检温度记录", "task_id": "t1", "requirement_ids": ["a"]},
        {"level": 1, "number": "2", "title": "库存登记", "task_id": "t2", "requirement_ids": ["b"]},
        {"level": 1, "number": "3", "title": "发票整理", "task_id": "t3", "requirement_ids": []},
    ]
    tasks = [dict(task_id=h["task_id"], requirement_ids=h["requirement_ids"][:]) for h in headings]
    result = auto_mount_remaining({"requirements": rows}, headings, tasks, cap_share=1.0)
    assert not result["mounted"]
    assert result["unplaced"] == [{"rid": "c", "reason": "capacity_exhausted"}]


def test_one_indivisible_oversized_source_fails_capacity_instead_of_truncating(monkeypatch):
    monkeypatch.setenv("ICG_SECTION_PROMPT_BUDGET_CHARS", "2000")
    workflow = _workflow(count=1, mirror=False)
    text = "设备检查需要" + "分别核查各项状态和变化趋势并依据记录确认。" * 100
    workflow["requirements"]["t0"].update(text=text, source={"quote": text, "page": 1})
    plan = plan_technical_outline(workflow, ConcentratingLocalModel(topic=True))
    assert not plan["headings"]
    assert workflow["outline_model_error"]["stage"] == "capacity"
    assert workflow["outline_model_error"]["capacity"]["overloaded_leaves"]
