import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'backend' / 'bid-core'))

from icg.domain.technical_response_distill import (
    coverage_response_type,
    distill_response_types,
    refresh_distilled_types,
    section_body_hash,
)
from icg.domain.technical_volume import outline_heading_markers, section_body, section_body_for
from icg.domain.response_trace import build_trace_rows

# ISSUE-083：节正文以编号小标题开头时，不带目录标题标记切节会把整节截成空串，
# 导致响应类型投影全部为空。这里用合成数据复现，不含任何真实项目内容。

OUTLINE = {"headings": [
    {"number": "1.1", "title": "巡检服务", "task_id": "t1"},
    {"number": "1.2", "title": "应急响应", "task_id": "t2"},
]}

CONTENT = "\n".join([
    "1.1 巡检服务",
    "1.1.1 巡检内容",
    "每月对数据库与中间件开展一次例行巡检，输出巡检报告。",
    "1.1.2 巡检交付",
    "巡检报告在巡检完成后五个工作日内提交。",
    "1.2 应急响应",
    "1.2.1 响应时限",
    "接到故障通知后30分钟内响应。",
])


def _workflow():
    return {
        "technical_outline": OUTLINE,
        "requirements": {
            "r1": {"id": "r1", "text": "每月开展一次例行巡检并提交巡检报告"},
            "r2": {"id": "r2", "text": "接到故障通知后30分钟内响应"},
        },
        "response_tasks": {
            "t1": {"task_id": "t1", "requirement_ids": ["r1"]},
            "t2": {"task_id": "t2", "requirement_ids": ["r2"]},
        },
    }


def test_section_body_with_markers_keeps_numbered_subheadings():
    markers = outline_heading_markers(OUTLINE)
    body = section_body(CONTENT, "1.1", "巡检服务", markers)
    assert "1.1.1 巡检内容" in body
    assert "巡检报告在巡检完成后五个工作日内提交" in body
    assert "应急响应" not in body
    # 不带标记时第一行编号小标题就会被当成边界——这正是被修复的现象。
    assert section_body(CONTENT, "1.1", "巡检服务") == ""


def test_section_body_for_wrapper_always_applies_markers():
    heading = OUTLINE["headings"][0]
    body = section_body_for(CONTENT, OUTLINE, heading)
    assert "1.1.1 巡检内容" in body
    assert "巡检报告在巡检完成后五个工作日内提交" in body
    assert "应急响应" not in body
    # 与显式传入 markers 的底层调用结果一致，封装不得改变切节语义。
    assert body == section_body(CONTENT, "1.1", "巡检服务", outline_heading_markers(OUTLINE))


def test_distill_projects_sections_that_start_with_subheadings():
    workflow = _workflow()
    projection = distill_response_types(workflow, CONTENT, OUTLINE)
    assert set(projection) == {"t1", "t2"}
    assert projection["t1"]["r1"] in ("comply", "pending_review")
    assert projection["t2"]["r2"] in ("comply", "pending_review")


def test_refresh_hash_matches_real_section_body():
    workflow = _workflow()
    refresh_distilled_types(workflow, CONTENT)
    task = workflow["response_tasks"]["t1"]
    expected = section_body(CONTENT, "1.1", "巡检服务", outline_heading_markers(OUTLINE))
    assert expected
    assert task["distilled_body_hash"] == section_body_hash(expected)
    assert task["distilled_response_types"]["r1"] in ("comply", "pending_review")


def test_coverage_reads_stored_projection_after_refresh():
    workflow = _workflow()
    refresh_distilled_types(workflow, CONTENT)
    row = workflow["requirements"]["r1"]
    task = workflow["response_tasks"]["t1"]
    value = coverage_response_type(row, task, CONTENT, OUTLINE, workflow)
    assert value == task["distilled_response_types"]["r1"]


def test_manual_response_type_still_wins():
    workflow = _workflow()
    row = dict(workflow["requirements"]["r1"], response_type="deviate")
    task = workflow["response_tasks"]["t1"]
    assert coverage_response_type(row, task, CONTENT, OUTLINE, workflow) == "deviate"


def test_missing_body_still_projects_nothing():
    workflow = _workflow()
    content = "1.1 巡检服务\n1.2 应急响应\n接到故障通知后30分钟内响应。"
    projection = distill_response_types(workflow, content, OUTLINE)
    assert "t1" not in projection


def test_replace_outline_preserves_bodies_starting_with_subheadings():
    """technical_outline.replace_outline 回归：目录重排按 task_id 迁移既有正文，
    旧节以编号子标题开头时切节不得取空——否则迁移后正文被静默丢弃（AGENTS.md 红线：
    目录调整严禁以空标题骨架覆盖已有 chapter.content）。"""
    from icg.domain.technical_outline import replace_outline

    previous_outline = {
        "chapter_id": "c1",
        "headings": [
            {"number": "1.1", "title": "巡检服务", "task_id": "t1"},
            {"number": "1.2", "title": "应急响应", "task_id": "t2"},
        ],
    }
    workflow = {
        "technical_outline": previous_outline,
        "requirements": {},
        "response_tasks": {},
    }
    chapter = SimpleNamespace(id="c1", project_id="p1", content=CONTENT, assignee_id=None, title="技术分册")
    state = SimpleNamespace(chapters={"c1": chapter})
    # 交换两节顺序触发重排；task_id 不变，正文必须随节迁移。
    replace_outline(state, "p1", workflow, [
        {"title": "应急响应", "level": 2, "task_id": "t2"},
        {"title": "巡检服务", "level": 2, "task_id": "t1"},
    ])
    assert "每月对数据库与中间件开展一次例行巡检，输出巡检报告。" in chapter.content
    assert "巡检报告在巡检完成后五个工作日内提交。" in chapter.content
    assert "接到故障通知后30分钟内响应。" in chapter.content


def test_trace_locates_paragraph_in_section_starting_with_subheadings():
    """response_trace 回归：追溯表按大纲标记切节（Devin Review 终板修复2），
    节正文以编号子标题开头时段落定位不得落空——落空时节正文被误切为空串，
    best_paragraph 无命中，追溯表「段落」列会出现大片空白。"""
    outline = {"headings": [
        {"number": "1.1", "title": "巡检服务", "task_id": "t1", "requirement_ids": ["r1"]},
        {"number": "1.2", "title": "应急响应", "task_id": "t2", "requirement_ids": ["r2"]},
    ]}
    workflow = {
        "technical_outline": outline,
        "files": {},
        "chapter_order": ["c1"],
        "requirements": {
            "r1": {
                "id": "r1",
                "text": "每月开展一次例行巡检并提交巡检报告",
                "volume": "technical",
                "status": "confirmed",
                "category": "technical",
                "chapter_id": "c1",
                "source": {"file_id": "f1", "page": 12},
            },
        },
    }
    chapter = SimpleNamespace(id="c1", project_id="p1", content=CONTENT, assignee_id=None, title="技术分册")
    state = SimpleNamespace(
        chapters={"c1": chapter},
        library={},
        project_teams={},
        accounts={},
    )
    project = SimpleNamespace(id="p1")
    rows = build_trace_rows(state, project, workflow, {"technical"})
    assert len(rows) == 1
    row = rows[0]
    # 段落列（第 9 列）必须定位到节内真实行号，而不是空串——
    # 若切节未带 markers，scoped_content 被截空，本断言必然失败。
    assert isinstance(row[8], int) and row[8] >= 1
    assert row[5] != "待生成后回填"
    assert "巡检" in str(row[5])
