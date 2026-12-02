# 为什么有这个文件：锁定 ISSUE-068 全书蓝图、章节记忆与 Prompt V2 预算装配契约。
import sys
sys.path.insert(0, __file__.replace("tests\backend\test_iss068_volume_blueprint_prompt.py", "backend\bid-core").replace("tests/backend/test_iss068_volume_blueprint_prompt.py", "backend/bid-core"))

from icg.domain.technical_blueprint import assign_owned_themes, outline_theme_warnings, render_memory, update_chapter_memory
from icg.domain.technical_section_prompt import SECTION_SYSTEM_V2, assemble_prompt_blocks, build_section_prompt


def test_theme_ownership_memory_and_collision_warning():
    leaves = [
        {"task_id": "t1", "title": "巡检服务方案", "number": "1.1"},
        {"task_id": "t2", "title": "应急响应预案", "number": "1.2"},
        {"task_id": "t3", "title": "巡检质量控制", "number": "1.3"},
    ]
    owned = assign_owned_themes(leaves, {})
    assert owned["t1"] == ["inspection"]
    assert "incident" in owned["t2"]
    assert "inspection" not in owned["t3"]
    warnings = outline_theme_warnings(leaves)
    assert warnings and "巡检" in warnings[0]
    memory = update_chapter_memory({}, "巡检服务方案", "服务期3年。一级故障2小时内到达现场。", {"owned_themes": ["inspection"]})
    rendered = render_memory(memory)
    assert "服务期" in rendered and "2小时" in rendered and "巡检" in rendered


def test_prompt_v2_system_budget_and_structure():
    assert "只输出本节正文" not in SECTION_SYSTEM_V2
    blocks, audit = assemble_prompt_blocks({"任务与评分点": "任务", "招标原文约束": "原文", "history": "史" * 1000, "章节记忆": "记" * 900}, total_cap=1200)
    assert audit["total_chars"] <= 1200
    assert "章节记忆" in audit["dropped_blocks"] or "history" in audit["dropped_blocks"] or any(":truncated" in x for x in audit["dropped_blocks"])
    prompt, paudit = build_section_prompt(
        title="数据库巡检", rows=[{"text": "每月巡检"}], task={"response_points": ["每月巡检"]},
        fact_sheet={"service_period": "3年"}, knowledge_blocks={"materials": "资料"}, blueprint={"role": "core_solution", "owned_themes": ["inspection"], "word_target": 700},
    )
    assert prompt.startswith("标题：数据库巡检")
    assert "【全局项目事实】" in prompt and "3年" in prompt
    assert "【章节记忆】" in prompt and "输出要求" in prompt
    assert paudit["total_chars"] == len(prompt)
