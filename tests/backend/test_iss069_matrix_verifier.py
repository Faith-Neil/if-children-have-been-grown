# 为什么有这个文件：ISSUE-069 T04 定向回归——矩阵红线与跨章一致性收口。
# 实证（重庆中烟）：矩阵 response 编造「历史做法中…正偏离/负偏离」对比（违反 AGENTS.md 红线）；
# 严重故障响应第 3 节 30 分钟 vs 第 10 节表格 15 分钟跨章冲突未拦截；
# 「招标文件2.7条」虚构引用、「6.4/6.6/6.7/7.2」真条号张冠李戴未检出。
from __future__ import annotations

from icg.domain.technical_matrix import fill_technical_responses
from icg.domain.technical_verifier import verify_sections


def _search(_clause: str) -> list[dict]:
    return [
        {"score": 1, "filename": "历史标书.docx", "quote": "历史做法中我们曾经每月巡检。", "source": "history"},
        {"score": 1, "filename": "巡检作业指导.pdf", "quote": "巡检流程与频次规范。", "source": "materials"},
    ]


def _judge(_clause: str, _quote: str) -> dict:
    return {"deviation": "正偏离", "reason": "历史做法中频次更低，本次提高为正偏离。"}


def test_fill_no_longer_writes_history_fabrication():
    """裁决A：停自动填充——历史命中只沉淀材料候选，response 留空待生成后单向提炼。"""
    workflow = {
        "requirements": {
            "r1": {"id": "r1", "text": "每月完成巡检并提交报告。", "technical_clause": True, "status": "pending"},
        },
        "response_tasks": {},
    }
    fill_technical_responses(None, workflow, model=None, search=_search)
    row = workflow["requirements"]["r1"]
    assert not (row.get("response") or "").strip(), row.get("response")
    assert "历史做法" not in str(row.get("response") or "")
    assert row.get("response_origin") == "awaiting_generation", row.get("response_origin")
    # 错贴相关性下限校验保留：检索材料候选仍沉淀供人工/提炼路径使用
    assert row.get("material_sources"), "检索材料候选必须保留"
    assert workflow["technical_retrieval"] == "done"


def test_fill_preserves_existing_responses():
    """已有响应（人工或生成提炼回填）不被清空。"""
    workflow = {
        "requirements": {
            "r1": {"id": "r1", "text": "每月巡检。", "technical_clause": True,
                   "response": "无偏离。按本标第3节口径执行。", "response_type": "comply"},
        },
        "response_tasks": {},
    }
    fill_technical_responses(None, workflow, model=None, search=_search)
    assert workflow["requirements"]["r1"]["response"] == "无偏离。按本标第3节口径执行。"


def test_cross_chapter_severe_fault_response_conflict_detected():
    """严重故障响应 30 分钟 vs 15 分钟跨章冲突必须检出（重庆中烟实证漏检）。"""
    sections = [
        {"key": "s3", "title": "故障应急", "body": "严重故障30分钟内响应处置，一般故障2小时内解决。", "rows": []},
        {"key": "s10", "title": "服务承诺", "body": "严重故障15分钟内响应。", "rows": []},
    ]
    result = verify_sections({}, sections)
    blob = str(result["sections"])
    assert "跨节口径冲突" in blob, blob


def test_cross_chapter_personnel_reporting_conflict_detected():
    """人员变更报备 5 工作日 vs 7 工作日跨章冲突必须检出。"""
    sections = [
        {"key": "s2", "title": "人员管理", "body": "人员更换须提前5个工作日报甲方备案。", "rows": []},
        {"key": "s9", "title": "服务保障", "body": "人员变更提前7个工作日书面报备。", "rows": []},
    ]
    result = verify_sections({}, sections)
    assert "跨节口径冲突" in str(result["sections"]), str(result["sections"])


def test_clause_reference_fabricated_number_detected():
    """虚构条款号（招标文件2.7条在全书中不存在）必须警示。"""
    workflow = {
        "requirements": {
            "r1": {"id": "r1", "technical_clause": True, "text": "乙方应按6.5条要求开展健康巡检。",
                   "source": {"quote": "6.5 乙方应每年开展一次健康巡检。"}},
        },
    }
    sections = [{"key": "s1", "title": "巡检", "body": "按招标文件2.7条的要求，我司每年开展健康巡检。", "rows": []}]
    result = verify_sections(workflow, sections)
    warnings = result["sections"]["s1"]
    assert any("虚构" in w or "不存在" in w for w in warnings if "2.7" in w), warnings


def test_clause_reference_misattribution_detected():
    """真条号张冠李戴：6.5 是健康巡检条款，引用它谈保密义务属疑似错配。"""
    workflow = {
        "requirements": {
            "r1": {"id": "r1", "technical_clause": True, "text": "6.5 乙方应每年开展一次健康巡检。",
                   "source": {"quote": "6.5 乙方应每年开展一次健康巡检，覆盖系统运行状态。"}},
        },
    }
    sections = [{"key": "s1", "title": "保密", "body": "按招标文件6.5条要求，我司对商业秘密严格保密，绝不外泄。", "rows": []}]
    result = verify_sections(workflow, sections)
    warnings = result["sections"]["s1"]
    assert any("错配" in w and "6.5" in w for w in warnings), warnings


def test_clause_reference_correct_usage_not_flagged():
    """正向不误报：6.5 对应健康巡检语境（重庆中烟真实条号），正确引用不警示。"""
    workflow = {
        "requirements": {
            "r1": {"id": "r1", "technical_clause": True, "text": "6.5 乙方应每年开展一次健康巡检。",
                   "source": {"quote": "6.5 乙方应每年开展一次健康巡检，覆盖系统运行状态。"}},
        },
    }
    sections = [{"key": "s1", "title": "巡检", "body": "按招标文件6.5条要求，我司每年开展一次健康巡检，覆盖全部在途系统。", "rows": []}]
    result = verify_sections(workflow, sections)
    warnings = result["sections"]["s1"]
    assert not any("6.5" in w and ("错配" in w or "虚构" in w or "不存在" in w) for w in warnings), warnings
