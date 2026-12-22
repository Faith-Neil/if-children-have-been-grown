# 为什么有这个文件：锁定 ISSUE-084 PR-2 蓝图体裁调度、15% 余量篇幅预算、评委目视锚点与承诺函专用 Prompt 契约。
import sys

sys.path.insert(0, __file__.replace("tests\backend\test_iss084_genre_prompt_and_budget.py", "backend\bid-core").replace("tests/backend/test_iss084_genre_prompt_and_budget.py", "backend/bid-core"))

from icg.domain.technical_blueprint import build_document_blueprint
from icg.domain.technical_section_prompt import (
    BLOCK_PRIORITY,
    COMMITMENT_LETTER_SYSTEM,
    assemble_section_prompt,
    build_section_prompt,
    section_system_for_genre,
    section_system_v2,
)
from icg.domain.technical_volume import _draft_one, _section_profile, produce_section


def _blueprint_fixture():
    leaves = [
        {
            "task_id": "task-high", "title": "核心服务方案", "number": "1.1",
            "requirement_ids": ["r1", "r2"], "score_weight": 60, "rendering_genre": "narrative",
            "scoring_item_id": "S-01", "required_phrases": ["巡检频次", "响应时限"],
            "grading_rubric": {"excellent": "机制、频次、时限与验收证据完整"},
        },
        {
            "task_id": "task-low", "title": "辅助服务安排", "number": "1.2",
            "requirement_ids": ["r3"], "score_weight": 20, "rendering_genre": "narrative",
            "scoring_item_id": "S-02",
        },
        {"task_id": "task-commit", "title": "《服务承诺函》", "number": "1.3", "rendering_genre": "commitment_letter", "form_template_id": "form-commit"},
        {"task_id": "task-deviation", "title": "《技术偏离表》", "number": "2", "rendering_genre": "deviation_table", "form_template_id": "form-deviation"},
    ]
    rows = {
        "r1": {"id": "r1", "score": 12, "score_item": "核心服务", "criteria": "机制完整"},
        "r2": {"id": "r2"},
        "r3": {"id": "r3", "score": 4, "score_item": "辅助服务", "criteria": "安排合理"},
    }
    tasks = {
        "task-high": {"requirement_ids": ["r1", "r2"], "response_points": ["巡检机制", "响应机制"]},
        "task-low": {"requirement_ids": ["r3"], "response_points": ["辅助安排"]},
        "task-commit": {"requirement_ids": [], "rendering_genre": "commitment_letter", "form_template_id": "form-commit"},
        "task-deviation": {"requirement_ids": [], "rendering_genre": "deviation_table", "form_template_id": "form-deviation"},
    }
    workflow = {
        "form_requirements": [
            {
                "template_id": "form-commit", "genre": "commitment_letter", "title": "服务承诺函",
                "salutation": "致：采购人", "body_mandates": ["服务期内持续响应", "按要求留存服务记录"],
                "closing_phrase": "特此承诺。", "signature_block": ["投标人盖章", "授权代表签字", "日期"],
                "seal_rule": {"every_page_seal": True},
            },
            {"template_id": "form-deviation", "genre": "deviation_table", "title": "技术偏离表", "columns": []},
        ]
    }
    return leaves, rows, tasks, workflow


def test_document_blueprint_genre_fields_and_reserved_score_density_budget():
    leaves, rows, tasks, workflow = _blueprint_fixture()
    document = build_document_blueprint(leaves, rows, tasks, total_words=6000, workflow=workflow)
    budget = document["budget"]
    assert budget["reserve_ratio"] == 0.15
    assert budget["total_words"] == 6000
    assert budget["usable_words"] == 5100
    assert budget["commitment_words"] == 650
    assert budget["narrative_words"] == 4450

    high = document["sections"]["task-high"]
    low = document["sections"]["task-low"]
    commitment = document["sections"]["task-commit"]
    deviation = document["sections"]["task-deviation"]
    assert high["rendering_genre"] == "narrative"
    assert high["scoring_item_id"] == "S-01"
    assert high["required_phrases"] == ["巡检频次", "响应时限"]
    assert high["grading_rubric"]["excellent"]
    assert high["word_budget"] == {"min_words": 2480, "target_words": 3100, "max_words": 3565}
    assert low["word_budget"] == {"min_words": 1080, "target_words": 1350, "max_words": 1552}
    assert high["target_words"] > low["target_words"]
    assert high["word_budget"]["target_words"] + low["word_budget"]["target_words"] == 4450
    assert commitment["rendering_genre"] == "commitment_letter"
    assert commitment["form_template_id"] == "form-commit"
    assert commitment["word_budget"] == {"min_words": 400, "target_words": 650, "max_words": 900}
    assert deviation["word_budget"] == {"min_words": 0, "target_words": 0, "max_words": 0}
    assert deviation["target_words"] == 0


def test_section_profile_follows_target_word_thresholds_and_commitment_brief():
    assert _section_profile("normal", target_words=2300, rendering_genre="narrative").max_tokens == 4096
    assert _section_profile("normal", target_words=1600, rendering_genre="narrative").max_tokens == 2048
    assert _section_profile("core", target_words=1000, rendering_genre="narrative").max_tokens == 1200
    assert _section_profile("core", target_words=3100, rendering_genre="commitment_letter").max_tokens == 1200


def test_visual_anchor_is_p1_and_forces_scanable_required_phrases():
    leaves, rows, tasks, workflow = _blueprint_fixture()
    document = build_document_blueprint(leaves, rows, tasks, total_words=6000, workflow=workflow)
    entry = document["sections"]["task-high"]
    prompt, audit = build_section_prompt("核心服务方案", rows=list(rows.values()), task=tasks["task-high"], fact_sheet={}, entry=entry)
    assert BLOCK_PRIORITY["评分目视锚点"] == 1
    assert "【评分目视锚点】" in prompt
    assert "巡检频次、响应时限" in prompt
    assert "编号子标题" in prompt and "前 120 字" in prompt and "**加粗**" in prompt and "顶置摘要表首列" in prompt
    assert "机制、频次、时限与验收证据完整" in prompt
    assert audit["blocks"].get("评分目视锚点", 0) > 0

    assembled, assemble_audit = assemble_section_prompt(
        {"评分目视锚点": "必备露出要素：巡检频次", "写作提醒": "写完即止"},
        total_cap=500,
    )
    assert "必备露出要素：巡检频次" in assembled
    assert "评分目视锚点" not in assemble_audit["dropped_blocks"]


def test_commitment_system_template_block_and_produce_section_genre_switch(monkeypatch):
    system = section_system_for_genre("我公司", "commitment_letter")
    assert system != section_system_v2("我公司")
    assert "致：采购人名称" in system
    assert "特此承诺。" in system
    assert "T2" in system and "T3" in system
    assert "不可撤销" in system and "投标人盖章" in system
    assert COMMITMENT_LETTER_SYSTEM

    leaves, rows, tasks, workflow = _blueprint_fixture()
    document = build_document_blueprint(leaves, rows, tasks, total_words=6000, workflow=workflow)
    entry = document["sections"]["task-commit"]
    prompt, _audit = build_section_prompt("《服务承诺函》", rows=[], task=tasks["task-commit"], fact_sheet={}, entry=entry)
    assert "【承诺函模板约束】" in prompt
    assert "服务期内持续响应" in prompt and "按要求留存服务记录" in prompt
    assert "致：采购人" in prompt and "特此承诺。" in prompt and "投标人盖章" in prompt
    assert "不写技术 SOP、架构表或章节子标题" in prompt
    assert "编号规则：当前节编号" not in prompt

    captured = {}

    def fake_complete(model, user, *, on_delta=None, cancel=None, profile=None, system=None):
        captured["system"] = system
        captured["profile"] = profile
        captured["user"] = user
        return "致：[待人工补充：采购人名称]\n\n我公司郑重承诺服务期内持续响应并按要求留存服务记录。\n\n特此承诺。\n\n投标人盖章：\n授权代表签字：\n日期："

    import icg.domain.technical_volume as volume
    monkeypatch.setattr(volume, "_complete_section", fake_complete)

    class Model:
        is_real_model = True
        is_local = True
        base_url = ""
        last_finish_reason = "stop"

    task = {"task_id": "task-commit", "title": "《服务承诺函》", "rendering_genre": "commitment_letter", "form_template_id": "form-commit"}
    workflow_for_write = {"document_blueprint": {"sections": {"task-commit": entry}}, "writing_blueprints": {"task-commit": entry}}
    text = produce_section(
        "《服务承诺函》",
        {"id": "form:form-commit", "text": "服务期内持续响应", "extracted_summary": "服务期内持续响应", "response_type": "comply"},
        Model(),
        task=task,
        requirements=[],
        workflow=workflow_for_write,
    )
    assert "特此承诺" in text
    assert "正式投标承诺函" in captured["system"]
    assert captured["profile"].max_tokens == 1200
    assert "【承诺函模板约束】" in captured["user"]


def test_deviation_table_leaf_is_deferred_without_retrieval_or_free_writing(monkeypatch):
    import icg.domain.technical_volume as volume

    def forbidden_retrieve(*args, **kwargs):
        raise AssertionError("deviation_table 不得进入普通检索/自由写作链路")

    monkeypatch.setattr(volume, "_retrieve_one", forbidden_retrieve)
    heading = {
        "task_id": "task-deviation", "title": "《技术偏离表》", "number": "2",
        "rendering_genre": "deviation_table", "form_template_id": "form-deviation", "requirement_ids": [],
    }
    result = _draft_one(heading, {}, {"task-deviation": {"task_id": "task-deviation", "rendering_genre": "deviation_table"}}, None, {}, None, "company", None, None)
    assert result["skipped"] is True
    assert result["audit"]["skipped"] == "deviation_deferred"
    assert result["body"] == ""


def test_deviation_renderer_import_error_falls_back_to_legacy_markdown_table(monkeypatch):
    import builtins
    import icg.domain.technical_volume as volume

    real_import = builtins.__import__

    def guarded_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "icg.domain.deviation_renderer":
            raise ImportError("simulated PR-3 not merged yet")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    outline = {"headings": [
        {"level": 2, "number": "1.1", "title": "核心服务方案", "task_id": "task-high", "requirement_id": "r1", "requirement_ids": ["r1"]},
        {"level": 1, "number": "2", "title": "《技术偏离表》", "task_id": "task-deviation", "rendering_genre": "deviation_table", "form_template_id": "form-deviation", "requirement_ids": []},
    ]}
    workflow = {
        "technical_outline": outline,
        "requirements": {"r1": {"id": "r1", "technical_clause": True, "status": "confirmed", "text": "每月巡检", "extracted_summary": "每月巡检", "response": "每月巡检", "response_type": "comply"}},
        "response_tasks": {"task-high": {"task_id": "task-high", "requirement_ids": ["r1"]}},
        "files": {},
        "form_requirements": [{
            "template_id": "form-deviation", "genre": "deviation_table", "title": "技术偏离表",
            "target_volume": "technical", "placement": "inline_section",
            "columns": [{"raw_header": "序号"}, {"raw_header": "招标要求"}, {"raw_header": "投标响应"}, {"raw_header": "偏离"}],
        }],
    }
    content = "1.1 核心服务方案\n每月巡检并保留记录，按招标要求执行。\n\n2 《技术偏离表》\n"
    rendered, audits = volume.render_deferred_deviation_sections(workflow, content, outline)
    body = rendered["task-deviation"]
    assert "| 序号 | 招标要求 | 投标响应 | 偏离 |" in body
    assert "每月巡检" in body
    assert any(item.get("deviation_renderer") == "legacy_markdown_table" for item in audits)


def test_unrelated_table_with_shared_generic_columns_does_not_suppress_mandatory_deviation_table():
    from icg.domain.technical_volume import _inline_table_already_rendered, export_parts

    workflow = {
        "files": {},
        "requirements": {},
        "response_tasks": {},
        "form_requirements": [{
            "template_id": "form-dev", "genre": "deviation_table", "title": "技术偏离表",
            "target_volume": "technical", "placement": "inline_section",
            "columns": [
                {"raw_header": "序号"}, {"raw_header": "招标要求"},
                {"raw_header": "投标响应"}, {"raw_header": "偏离情况"},
            ],
        }],
    }
    # 正文某响应节含「序号 | 招标要求 | 落实措施」无关表格：共享前两列通用名，
    # 但既不是偏离表标题节、也没有完整偏离表头，必交偏离表必须照常导出。
    content = (
        "1.1 核心服务方案\n"
        "本节以表格说明落实措施。\n"
        "| 序号 | 招标要求 | 落实措施 |\n"
        "| --- | --- | --- |\n"
        "| 1 | 每月巡检 | 安排专人按月到岗 |\n"
    )
    sample = {
        "title": "技术偏离表",
        "headers": ["序号", "招标要求", "投标响应", "偏离情况"],
    }
    assert _inline_table_already_rendered(sample, content) is False
    result = export_parts(workflow, "技术服务方案", content)
    assert "投标响应" in result["markdown"]
    assert "偏离情况" in result["markdown"]

    # 正 control：偏离表标题节内已渲染完整同构表格时，文末不重复追加。
    rendered = (
        "1.1 核心服务方案\n每月巡检并保留记录。\n\n"
        "2 《技术偏离表》\n"
        "| 序号 | 招标要求 | 投标响应 | 偏离情况 |\n"
        "| --- | --- | --- | --- |\n"
        "| 1 | 每月巡检 | 每月巡检 | 无偏离 |\n"
    )
    assert _inline_table_already_rendered(sample, rendered) is True
    controlled = export_parts(workflow, "技术服务方案", rendered)
    assert controlled["markdown"].count("投标响应") == 1

    # 标题节存在但表头缺列（缺「偏离情况」）：不算已渲染，仍须追加完整偏离表。
    partial = (
        "2 《技术偏离表》\n"
        "| 序号 | 招标要求 | 投标响应 |\n"
        "| --- | --- | --- |\n"
        "| 1 | 每月巡检 | 每月巡检 |\n"
    )
    assert _inline_table_already_rendered(sample, partial) is False


def test_budget_compression_stays_within_tight_page_cap():
    leaves = [
        {
            "task_id": f"task-{index}", "title": f"叙述节{index}", "number": f"1.{index}",
            "requirement_ids": [f"r{index}"], "rendering_genre": "narrative",
        }
        for index in range(1, 11)
    ]
    rows = {f"r{index}": {"id": f"r{index}", "score": 5} for index in range(1, 11)}
    tasks = {f"task-{index}": {"requirement_ids": [f"r{index}"]} for index in range(1, 11)}
    # 10 页硬上限：cap = 7000，usable = 5950；10 个叙述节 800 字保底（合计 8000）装不下，
    # 必须按比例压缩进总容量并显式标记，绝不静默超发。
    document = build_document_blueprint(leaves, rows, tasks, page_cap=10, workflow={})
    budget = document["budget"]
    assert budget["usable_words"] == 5950
    targets = [
        section["word_budget"]["target_words"]
        for section in document["sections"].values()
        if section["rendering_genre"] == "narrative"
    ]
    assert len(targets) == 10
    assert sum(targets) <= 5950
    assert all(target > 0 for target in targets)
    assert budget["budget_constrained"] is True
    assert budget["compression"]["before_words"] == 8000
    assert budget["compression"]["after_words"] <= 5950
    assert "budget_conflict" not in budget
