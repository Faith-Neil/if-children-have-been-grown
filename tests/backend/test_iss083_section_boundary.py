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
from icg.domain.technical_volume import normalize_heading_line, outline_heading_markers, section_body, section_body_for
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


def test_bolded_heading_is_boundary_and_start_line():
    """ISSUE-083 封板（Devin Review P0）：编辑器行内修饰不得破坏切节——
    `1.2 **应急**`（局部加粗）与 `**1.2 应急**`（整行加粗）都必须同时被识别为
    本节的起始行与上一节的边界行；否则上一节正文泄漏吞并下节承诺（R252 串节）。"""
    outline = {"headings": [
        {"number": "1.1", "title": "巡检服务", "task_id": "t1"},
        {"number": "1.2", "title": "应急", "task_id": "t2"},
    ]}
    for decorated in ("1.2 **应急**", "**1.2 应急**", "1.2 __应急__", "**1.2** **应急**"):
        content = "\n".join([
            "1.1 巡检服务",
            "待补",
            decorated,
            "1.2.1 响应时限",
            "接到故障通知后30分钟内响应。",
        ])
        markers = outline_heading_markers(outline)
        body_prev = section_body(content, "1.1", "巡检服务", markers)
        assert "应急响应" not in body_prev and "30分钟" not in body_prev, decorated
        body_next = section_body(content, "1.2", "应急", markers)
        assert "接到故障通知后30分钟内响应" in body_next, decorated


def test_bolded_next_heading_does_not_leak_commitment_into_placeholder_section():
    """ISSUE-083 封板（Devin Review P0）复现：1.1 正文仅「待补」，其后紧跟加粗标题
    `1.2 **应急**`（含 30 分钟响应承诺）。加粗标题若不被识别为边界，1.1 的正文会
    泄漏吞并 1.2 的承诺，把本应保持 None 的投影误判为 comply。"""
    outline = {"headings": [
        {"number": "1.1", "title": "巡检服务", "task_id": "t1"},
        {"number": "1.2", "title": "应急", "task_id": "t2"},
    ]}
    content = "\n".join([
        "1.1 巡检服务",
        "待补",
        "1.2 **应急**",
        "接到故障通知后30分钟内响应，2小时内恢复。",
    ])
    workflow = {
        "technical_outline": outline,
        "requirements": {
            "r1": {"id": "r1", "text": "接到故障通知后30分钟内响应"},
            "r2": {"id": "r2", "text": "接到故障通知后30分钟内响应"},
        },
        "response_tasks": {
            "t1": {"task_id": "t1", "requirement_ids": ["r1"]},
            "t2": {"task_id": "t2", "requirement_ids": ["r2"]},
        },
    }
    row1 = workflow["requirements"]["r1"]
    row2 = workflow["requirements"]["r2"]
    task1 = workflow["response_tasks"]["t1"]
    task2 = workflow["response_tasks"]["t2"]
    # 1.1 正文仅为「待补」：绝不借用 1.2 的承诺误判 comply，必须保持 None（无正文不投影）。
    assert coverage_response_type(row1, task1, content, outline, workflow) is None
    # 1.2 自身正常投影。
    assert coverage_response_type(row2, task2, content, outline, workflow) in ("comply", "exceed")


def test_replace_outline_twice_no_collision_overwrite_across_chapters():
    """ISSUE-083 封板（Devin Review P0）：重排后新目录叶标题编号（原 1.1.1 执行步骤
    变为 2.1.1 执行步骤）与另一章遗留正文里的同文子标题行精确碰撞；若写回时不消歧，
    下一次保存按 markers 切节会在碰撞行处截断（丢正文）且起始行匹配到串章位置
    （串章覆写）。连续保存两次，两章原始正文必须各自完整归属原 task_id。"""
    from icg.domain.technical_outline import replace_outline

    previous_outline = {
        "chapter_id": "c1",
        "headings": [
            {"number": "1", "title": "巡检保障", "level": 1},
            {"number": "1.1", "title": "巡检服务", "level": 2},
            {"number": "1.1.1", "title": "执行步骤", "level": 3, "task_id": "tA"},
            {"number": "2", "title": "应急响应", "level": 1},
            {"number": "2.1", "title": "应急保障", "level": 2, "task_id": "tB"},
        ],
    }
    content = "\n".join([
        "1 巡检保障",
        "1.1 巡检服务",
        "1.1.1 执行步骤",
        "任务A正文：按登记、派单、现场、复核四步开展巡检。",
        "2 应急响应",
        "2.1 应急保障",
        "2.1.1 执行步骤",
        "任务B正文：应急按接报、研判、处置、复盘四步执行。",
    ])
    workflow = {
        "technical_outline": previous_outline,
        "requirements": {},
        # 任务须先于目录编辑存在（否则 _sync_response_tasks 按契约清空未挂载任务的 task_id）。
        "response_tasks": {
            "tA": {"task_id": "tA", "requirement_ids": []},
            "tB": {"task_id": "tB", "requirement_ids": []},
        },
    }
    chapter = SimpleNamespace(id="c1", project_id="p1", content=content, assignee_id=None, title="技术分册")
    state = SimpleNamespace(chapters={"c1": chapter})
    # 第 2 章调序到第 1 章之前：原叶标题 1.1.1 执行步骤 新编号变为 2.1.1 执行步骤，
    # 与应急章遗留正文里的同文子标题行精确碰撞。
    reordered = [
        {"title": "应急响应", "level": 1},
        {"title": "应急保障", "level": 2, "task_id": "tB"},
        {"title": "巡检保障", "level": 1},
        {"title": "巡检服务", "level": 2},
        {"title": "执行步骤", "level": 3, "task_id": "tA"},
    ]
    replace_outline(state, "p1", workflow, reordered)
    # 连续保存第二次（同一编辑载荷），碰撞行若未消歧将在本轮截断/串章。
    replace_outline(state, "p1", workflow, reordered)

    outline_now = workflow["technical_outline"]
    headings_now = {str(item.get("task_id") or ""): item for item in outline_now.get("headings") or []}
    body_a = section_body_for(chapter.content, outline_now, headings_now["tA"])
    body_b = section_body_for(chapter.content, outline_now, headings_now["tB"])
    assert "任务A正文：按登记、派单、现场、复核四步开展巡检。" in body_a
    assert "任务B正文" not in body_a
    assert "任务B正文：应急按接报、研判、处置、复盘四步执行。" in body_b
    assert "任务A正文" not in body_b


def test_normalize_heading_preserves_literal_footnote_star():
    # PR-0 尾项：只剥离成对行内格式符；正文里单星脚注不得被误当作目录标题。
    assert normalize_heading_line("2 **应急响应**") == "2 应急响应"
    assert normalize_heading_line("2 *应急响应*") == "2 应急响应"
    assert normalize_heading_line("2 `应急响应`") == "2 应急响应"
    assert normalize_heading_line("2 <u>应急响应</u>") == "2 应急响应"
    assert normalize_heading_line("2 **<u>应急响应</u>**") == "2 应急响应"
    assert normalize_heading_line("2 <u>**应急响应**</u>") == "2 应急响应"
    assert normalize_heading_line("2 应急响应*") == "2 应急响应*"
    assert normalize_heading_line("2 应急响应*") != normalize_heading_line("2 应急响应")
