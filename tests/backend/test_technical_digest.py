# 为什么有这个文件：核对三张清单抽取、清单拟目录挂要点与正文提示里的废标约束。
from __future__ import annotations

import json

from icg.domain.technical_digest import build_digest, rejection_lines, scoring_criteria
from icg.domain.technical_digest_outline import plan_technical_outline
from icg.domain.technical_model_extract import extract_with_model


class FakeModel:
    is_real_model = True
    is_local = True
    base_url = ""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def suggest(self, system, user, profile=None):
        self.calls.append((system, user))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def _workflow():
    return {
        "requirements": {
            "r1": {"id": "r1", "text": "每月巡检数据库并出具报告", "technical_clause": True,
                   "status": "pending", "section_kind": "spec", "source": {"page": 3, "quote": "每月巡检"}},
            "r2": {"id": "r2", "text": "应急预案完整", "technical_clause": True, "status": "pending",
                   "section_kind": "scoring", "score_item": "运维方案", "score": 10.0,
                   "criteria": "方案完整得10分"},
            "r3": {"id": "r3", "text": "备份恢复演练", "technical_clause": True, "status": "pending",
                   "section_kind": "scoring", "score_item": "运维方案", "score": 10.0},
        },
        "technical_sidecars": {"rejection_lines": ["未按要求提供服务方案的投标无效"], "format_lines": []},
    }


def test_extract_reads_three_lists_and_keeps_scoring_meta():
    reply = json.dumps({
        "who": "某银行", "requirements": [{"text": "7×24小时值守", "quote": "提供7×24小时值守", "star": True}],
        "scoring": [{"item": "服务方案", "score": "15分", "criteria": "方案完整", "points": ["巡检计划", "应急预案"],
                     "quote": "服务方案15分"}],
        "rejections": [{"text": "未盖章无效", "quote": "投标文件未盖章的作无效投标", "category": "格式"}],
    }, ensure_ascii=False)
    pages = ["\n".join([
        "评标办法",
        "服务方案15分",
        "方案完整。",
        "巡检计划、应急预案。",
        "招标要求：提供7×24小时值守。",
        "投标文件未盖章的作无效投标。",
    ])]
    payload = extract_with_model(pages, FakeModel([reply]))
    by_text = {item["text"]: item for item in payload["items"]}
    # ISSUE-078：一个评分项只保留一条承载总分的代表行，子要点保留在 criteria/原文，不重复计分。
    assert by_text["服务方案"]["score_item"] == "服务方案" and by_text["服务方案"]["score"] == 15.0
    assert by_text["7×24小时值守"]["kind"] == "spec" and by_text["7×24小时值守"]["star"] is True
    assert by_text["未盖章无效"]["role"] == "rejection_constraint" and by_text["未盖章无效"]["category"] == "格式"
    assert (payload["requirement_count"], payload["scoring_count"], payload["rejection_count"]) == (1, 1, 1)


def test_digest_numbers_three_lists():
    workflow = _workflow()
    digest = build_digest(workflow)
    assert [item["id"] for item in digest["tech"]] == ["T-01"]
    assert digest["scoring"][0]["id"] == "S-01" and [p["id"] for p in digest["scoring"][0]["points"]] == ["S-01-1", "S-01-2"]
    assert digest["rejection"][0]["id"] == "R-01"
    assert workflow["requirements"]["r3"]["digest_id"] == "S-01-2"
    assert len(digest["scoring"]) == 1
    assert len(workflow["scoring_catalog"]) == 1
    assert workflow["scoring_catalog"][0]["legacy_unlocated"] is True
    assert workflow["scoring_catalog"][0]["score"] == 10
    assert rejection_lines(workflow) == ["R-01 未按要求提供服务方案的投标无效"]


def test_model_outline_mounts_points_and_patches_missing():
    skeleton = json.dumps({"nodes": [
        {"level": 1, "title": "运维服务方案"},
        {"level": 2, "title": "日常巡检"},
        {"level": 2, "title": "应急保障"},
    ]}, ensure_ascii=False)
    # 阶段二漏挂 S-01-2（备份恢复演练）——有同评分组的确定性信号可补挂，
    # 最终校验以真实挂载为准，不得继续把已响应要求报告为未挂载。
    mounts = json.dumps({"mounts": [
        {"node": "1.1", "refs": ["T-01"]},
        {"node": "1.2", "refs": ["S-01-1"]},
    ]}, ensure_ascii=False)
    workflow = _workflow()
    model = FakeModel([skeleton, mounts])
    plan = plan_technical_outline(workflow, model)
    assert workflow["outline_source"] == "model"
    assert "S-01-2" in model.calls[1][1]  # 阶段二输入包含全部清单编号
    titles = [(item["number"], item["title"]) for item in plan["headings"]]
    assert titles == [("1", "运维服务方案"), ("1.1", "日常巡检"), ("1.2", "应急保障")]
    assert "其他服务承诺" not in [item["title"] for item in plan["headings"]]
    leaf = plan["headings"][1]
    assert leaf["requirement_ids"] == ["r1"]
    # 要点文本确定性取自清单原文（不编造）
    assert leaf["points"][0]["text"].startswith("每月巡检数据库")
    assert plan["validation"]["unmounted_digest_refs"] == []
    assert any(item["rid"] == "r3" for item in plan["validation"]["auto_mounted"])
    assert any("r3" in item["requirement_ids"] and "S-01-2" in item["digest_refs"] for item in plan["tasks"])
    task = workflow["response_tasks"][leaf["task_id"]]
    assert task["outline_number"] == "1.1"


def test_model_outline_failure_does_not_silently_fall_back():
    workflow = _workflow()
    plan = plan_technical_outline(workflow, FakeModel([TimeoutError(), TimeoutError(), TimeoutError()]))
    assert workflow["tree_model_failed"] is True
    assert plan["headings"] == []  # 绝不静默塞通用规则目录冒充成功
    assert "超时" in workflow["outline_reason"] or "timeout" in workflow["outline_reason"].lower()


def test_section_prompt_carries_scoring_and_rejection_list():
    from icg.domain.technical_volume import _section_user

    workflow = _workflow()
    build_digest(workflow)
    rows = [workflow["requirements"]["r2"]]
    user = _section_user("应急保障", rows, {"response_points": ["应急预案"]}, workflow, "")
    assert "应急保障" in user and "应急预案" in user
    # 技术废标按 L0 全局约束注入「项目级约束」，不再以 R-编号全量清单灌入每节
    assert "未按要求提供服务方案的投标无效" in user
    assert "废标清单（全文不得违反）" not in user


def test_extract_merges_scoring_meta_into_duplicate_requirement():
    reply = json.dumps({
        "requirements": [{"text": "季度健康检查并出具报告", "quote": "季度健康检查"}],
        "scoring": [{"item": "健康检查", "score": 8, "criteria": "季度检查得8分", "points": ["季度健康检查并出具报告"],
                     "quote": "健康检查8分"}],
    }, ensure_ascii=False)
    pages = ["\n".join([
        "评标办法",
        "健康检查8分",
        "季度检查得8分。",
        "招标要求：季度健康检查并出具报告。",
    ])]
    payload = extract_with_model(pages, FakeModel([reply]))
    assert len(payload["items"]) == 1
    item = payload["items"][0]
    assert item["kind"] == "scoring" and item["score_item"] == "健康检查" and item["score"] == 8.0
    assert item["criteria"] == "季度检查得8分"
    assert item["score_point"] is False
    assert item["quote"] == "健康检查8分"
    assert {source["quote"] for source in item["sources"]} == {"健康检查8分", "季度健康检查"}
    assert (payload["requirement_count"], payload["scoring_count"]) == (0, 1)

    from icg.domain.technical_clause_extract import apply_technical_extract
    workflow = {"requirements": {}, "files": {}}
    apply_technical_extract(workflow, "f1", pages, set(), model=None, model_payload=payload)
    rows = [row for row in workflow["requirements"].values() if row.get("text") == "季度健康检查并出具报告"]
    assert len(rows) == 1
    row = rows[0]
    assert row["score"] == 8.0 and row["score_point"] is False
    digest = build_digest(workflow)
    assert row["score"] == 8.0 and row["score_point"] is False
    assert len(digest["scoring"]) == 1 and digest["scoring"][0]["score"] == 8.0
    assert len(workflow["scoring_catalog"]) == 1
    assert {"健康检查8分", "季度健康检查"} <= {source["quote"] for source in row["sources"]}
    criteria = scoring_criteria(list(workflow["requirements"].values()))
    assert any(line.startswith("健康检查（8 分）") for line in criteria)


def test_malformed_outline_reply_fails_explicitly_without_raising():
    workflow = _workflow()
    model = FakeModel(['{"nodes": 1}', 'garbage', 'still garbage'])
    plan = plan_technical_outline(workflow, model)
    assert workflow["tree_model_failed"] is True and plan["headings"] == []
    assert "无法解析" in workflow["outline_reason"] or "不完整" in workflow["outline_reason"]


def test_failed_model_retries_then_stops_calling():
    workflow = _workflow()
    model = FakeModel([RuntimeError("boom")] * 3)
    workflow["tree_model"] = model
    plan_technical_outline(workflow)
    assert len(model.calls) == 3  # 骨架阶段 1 首调 + 2 重试
    assert workflow["tree_model_failed"] is True
    assert workflow["outline_model_error"]["stage"] == "skeleton"


def test_rejection_lines_keep_every_condition():
    workflow = _workflow()
    workflow["technical_sidecars"]["rejection_lines"] = [f"第{index}条废标条件" for index in range(1, 61)]
    build_digest(workflow)
    # 技术大纲只消费 tech_redline；完整审计读取仍可保留全部废标条件。
    assert rejection_lines(workflow) == []
    lines = rejection_lines(workflow, technical_only=False)
    assert len(lines) == 60 and lines[-1] == "R-60 第60条废标条件"
