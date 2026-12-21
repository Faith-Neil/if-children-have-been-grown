# 为什么有这个文件：锁定 ISSUE-068 全书蓝图、章节记忆、Prompt V2 与质检提示契约。
import sys
from types import SimpleNamespace
sys.path.insert(0, __file__.replace("tests\backend\test_iss068_volume_blueprint_prompt.py", "backend\bid-core").replace("tests/backend/test_iss068_volume_blueprint_prompt.py", "backend/bid-core"))

from icg.domain.technical_blueprint import (
    assign_owned_themes, build_document_blueprint, extract_section_memory,
    outline_theme_warnings, render_memory_block,
)
from icg.domain.technical_section_prompt import SECTION_SYSTEM_V2, assemble_prompt_blocks, build_section_prompt


def _volume_fixture(titles):
    headings, requirements, tasks = [], {}, {}
    for index, title in enumerate(titles, start=1):
        rid, tid = f"r{index}", f"t{index}"
        headings.append({"level": 1, "number": str(index), "title": title, "task_id": tid, "requirement_id": rid, "requirement_ids": [rid]})
        requirements[rid] = {"id": rid, "technical_clause": True, "text": f"{title}的招标要求", "extracted_summary": f"{title}的招标要求", "status": "confirmed", "response": "按招标执行", "response_type": "comply"}
        tasks[tid] = {"task_id": tid, "requirement_ids": [rid], "response_points": [f"{title}的招标要求"]}
    workflow = {"parse_confirmed": True, "plan_confirmed": True, "technical_outline": {"chapter_id": "c1", "headings": headings}, "requirements": requirements, "response_tasks": tasks, "files": {}}
    chapter = SimpleNamespace(id="c1", content="", revision=1)
    state = SimpleNamespace(chapters={"c1": chapter}, projects={"p": SimpleNamespace(id="p", company_id="alpha")})
    return state, workflow, chapter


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
    assert warnings and "巡检" in warnings[0] and "非阻断" not in warnings[0]
    memory = extract_section_memory({"number": "1.1", "title": "巡检服务方案"}, "服务期3年。一级故障2小时内到达现场。巡检记录按月归档。")
    assert "inspection" in memory["themes_written"]
    rendered = render_memory_block({"t1": memory}, "t2", {})
    assert "上一节衔接" in rendered and "2小时" in rendered and "巡检" in rendered
    assert len(rendered) <= 700


def test_document_blueprint_owner_imports_cross_points_and_table_scope():
    leaves = [
        {"task_id": "t1", "title": "巡检服务方案", "number": "1.1"},
        {"task_id": "t2", "title": "SLA响应保障", "number": "1.2"},
    ]
    tasks = {
        "t1": {"response_points": ["每月巡检", "2小时内到达现场"]},
        "t2": {"response_points": ["2小时内到达现场"]},
    }
    document = build_document_blueprint(leaves, {}, tasks)
    assert document["themes"]["inspection"]["owner"] == "t1"
    assert document["themes"]["sla"]["owner"] == "t2"
    assert "2小时内到达现场" in document["sections"]["t2"]["own_points"]
    assert document["sections"]["t2"]["own_points"].count("2小时内到达现场") == 1
    assert document["sections"]["t1"]["cross_points"][0]["owner_key"] == "t2"
    assert document["sections"]["t1"]["table"]["allowed"] is True


def test_prompt_v2_system_budget_and_structure():
    assert "只输出正文" in SECTION_SYSTEM_V2
    assert "不输出核心主表" not in SECTION_SYSTEM_V2
    assert "[medium]" not in SECTION_SYSTEM_V2
    blocks, audit = assemble_prompt_blocks({"本节必答要点": "任务", "本节硬约束": "原文", "写法范式": "史" * 1000, "滚动记忆": "记" * 900}, total_cap=1200)
    assert audit["total_chars"] <= 1200
    assert "公司过往同类服务响应参考:floor" in audit["dropped_blocks"]
    assert "写法范式" not in blocks
    prompt, paudit = build_section_prompt(
        title="数据库巡检", rows=[{"text": "每月巡检"}], task={"response_points": ["每月巡检"]},
        fact_sheet={"service_period": "3年"}, knowledge_blocks={"materials": "资料"},
        entry={"role": "core_solution", "own_points": ["每月巡检"], "target_words": 700, "table": {"allowed": True, "theme": "inspection"}},
        memory_block="上一节衔接：服务期3年。",
    )
    assert prompt.startswith("标题：数据库巡检")
    assert "【全局项目事实】" in prompt and "3年" in prompt
    assert "【滚动记忆】" in prompt and "【写作提醒】" in prompt
    assert prompt.rindex("【写作提醒】") > prompt.rindex("【企业资料】")
    assert "非主责" not in prompt and "规划卡" not in prompt and "[medium]" not in prompt
    assert paudit["total_chars"] == len(prompt)


def test_write_volume_sequential_memory_blueprint_usage_and_budget(monkeypatch):
    monkeypatch.delenv("ICG_VOLUME_WRITE_MODE", raising=False)
    from icg.domain.technical_volume import write_volume
    state, workflow, chapter = _volume_fixture(["巡检服务方案", "SLA响应保障"])
    prompts = []

    class Model:
        is_real_model = True
        is_local = True

        def suggest(self, _system, user):
            prompts.append(user)
            title = user.split("标题：", 1)[1].split("\n", 1)[0]
            return f"{title}按招标要求执行。服务期3年，一级故障2小时内到达现场。巡检记录按月归档，过程可追溯。本节完成。"

    result = write_volume(state, "p", workflow, None, Model())
    assert result["failed"] == []
    assert set((workflow.get("chapter_memory") or {}).keys()) == {"t1", "t2"}
    assert "上一节衔接" in prompts[1] and "巡检服务方案" in prompts[1]
    assert workflow.get("document_blueprint", {}).get("sections", {}).get("t1")
    assert workflow.get("rag_usage_ledger", {}).get("version") == 1
    audit = workflow.get("technical_rag_audit", [])[-1]
    assert audit.get("prompt_budget", {}).get("total_chars", 0) <= 6500


def test_single_section_rebuilds_memory_before_and_after_and_usage_is_scoped():
    from icg.domain.technical_volume import write_volume
    state, workflow, chapter = _volume_fixture(["巡检服务方案", "SLA响应保障", "培训服务方案"])
    chapter.content = (
        "1 巡检服务方案\n\n服务期3年，巡检记录按月归档并保留验收证据。\n\n"
        "2 SLA响应保障\n\n旧正文。\n\n"
        "3 培训服务方案\n\n每年2次培训，签到记录归档并供验收核对。\n"
    )
    workflow["rag_usage_ledger"] = {"version": 1, "chunks": {"a": {"sections": ["t2"], "last_used_section": "t2"}, "b": {"sections": ["t1"], "last_used_section": "t1"}}}

    class Model:
        is_real_model = True
        is_local = True

        def suggest(self, _system, _user):
            return "SLA按招标执行，一级故障2小时内到达现场，响应记录可追溯，处置结果按月归档并供验收核对。本节完成。"

    result = write_volume(state, "p", workflow, "t2", Model())
    assert result["failed"] == []
    assert set((workflow.get("chapter_memory") or {}).keys()) == {"t1", "t2", "t3"}
    assert "b" in workflow["rag_usage_ledger"]["chunks"] and "a" not in workflow["rag_usage_ledger"]["chunks"]


def test_quality_hard_defects_fail_rule5_and_hints_do_not_fail_rule6():
    from icg.domain.technical_quality import evaluate_quality
    outline = {"headings": [{"number": "1", "title": "巡检服务", "task_id": "t1", "requirement_ids": ["r1"]}]}
    workflow = {"technical_outline": outline, "requirements": {}, "response_tasks": {}}
    bad = "1 巡检服务\n\n巡检指标以〔指标〕为准，输出内容不少于500字。运维团队按月巡检并保留记录。\n\n| 项目 | 频次 |\n| --- | --- |\n| 巡检 | 每月 |\n"
    result = evaluate_quality(workflow, bad)
    rule5 = next(rule for rule in result["rules"] if rule["id"] == 5)
    assert rule5["passed"] is False
    assert result["review_titles"]
    clean_body = "巡检服务按招标要求执行。" + "运维团队按月巡检并记录结果，发现风险后当天处置。" * 30
    clean = "1 巡检服务\n\n" + clean_body + "\n\n| 项目 | 频次 |\n| --- | --- |\n| 巡检 | 每月 |\n"
    clean_result = evaluate_quality(workflow, clean)
    assert next(rule for rule in clean_result["rules"] if rule["id"] == 5)["passed"] is True


def test_sequential_prefetch_retrieves_next_without_rewriting_workflow(monkeypatch):
    import threading
    monkeypatch.delenv("ICG_VOLUME_WRITE_MODE", raising=False)
    import icg.domain.technical_volume as volume
    state, workflow, chapter = _volume_fixture(["巡检服务方案", "SLA响应保障"])
    original = volume._retrieve_one
    second_retrieval_started = threading.Event()
    retrieval_keys = []

    def wrapped(*args, **kwargs):
        result = original(*args, **kwargs)
        retrieval_keys.append(result["key"])
        if result["key"] == "t2":
            second_retrieval_started.set()
        return result

    monkeypatch.setattr(volume, "_retrieve_one", wrapped)

    class Model:
        is_real_model = True
        is_local = True

        def suggest(self, _system, user):
            title = user.split("标题：", 1)[1].split("\n", 1)[0]
            if "巡检" in title:
                assert second_retrieval_started.wait(1.0), "下一节纯检索应在当前节写作期间后台预取"
            return f"{title}按招标要求执行。服务期3年，一级故障2小时内到达现场。巡检记录按月归档，过程可追溯。本节完成。"

    before_keys = set(workflow)
    probe = original(state_chapter_headings(workflow)[0], {row["id"]: row for row in workflow["requirements"].values()}, workflow["response_tasks"], Model(), workflow, None, "alpha", {})
    assert probe["key"] == "t1"
    assert set(workflow) == before_keys
    result = volume.write_volume(state, "p", workflow, None, Model())
    assert result["failed"] == []
    assert retrieval_keys.count("t1") >= 1 and retrieval_keys.count("t2") == 1


def state_chapter_headings(workflow):
    return list((workflow.get("technical_outline") or {}).get("headings") or [])


def test_history_floor_before_other_drops_and_priority_one_is_never_trimmed():
    from icg.domain.technical_section_prompt import assemble_section_prompt
    prompt, audit = assemble_section_prompt({
        "全局项目事实": "service_period：3年",
        "本节必答要点": "必须回答的服务机制",
        "本节硬约束": "不得违反的技术废标",
        "本标切片": "t" * 900,
        "滚动记忆": "m" * 700,
        "公司过往同类服务响应参考": "h" * 1200,
        "写作提醒": "约 1600 字，写完即止",
    }, total_cap=1800)
    assert "公司过往同类服务响应参考:floor" in audit["dropped_blocks"]
    assert any(name in audit["dropped_blocks"] for name in ("招标原文要点", "滚动记忆", "企业资料"))
    assert "service_period：3年" in prompt
    assert "必须回答的服务机制" in prompt
    assert "不得违反的技术废标" in prompt
    history_block = prompt.split("【公司过往同类服务响应参考】\n", 1)[1].split("\n\n", 1)[0]
    assert len(history_block) <= 500


def test_constraints_keep_section_rejection_complete_before_project_rules():
    section_rule = "未提供恢复演练记录则否决投标"
    project_rules = ["项目级约束" + "x" * 90, "项目级约束" + "y" * 90, "项目级约束" + "z" * 90]
    prompt, _audit = build_section_prompt(
        title="灾备恢复", rows=[], task={"response_points": ["恢复演练"]}, fact_sheet={},
        entry={"own_points": ["恢复演练"], "target_words": 700},
        constraint_groups={"section": [section_rule], "project": project_rules},
    )
    assert section_rule in prompt
    constraint_block = prompt.split("【本节硬约束】\n", 1)[1].split("\n\n", 1)[0]
    assert not any(line.endswith(("x", "y", "z")) and "项目级约束" not in line for line in constraint_block.splitlines())
    for line in constraint_block.splitlines():
        if line.startswith("- 项目级约束"):
            assert len(line) > 90  # 项目级条款只能整条取舍，不能截成半句


def test_mounted_scoring_score_and_criteria_are_in_prompt():
    leaves = [{"task_id": "t1", "title": "应急预案", "number": "1", "requirement_ids": ["r1"]}]
    rows = {"r1": {"id": "r1", "score_item": "应急预案", "score": 10, "criteria": "方案完整得10分", "section_kind": "scoring"}}
    document = build_document_blueprint(leaves, rows, {})
    entry = document["sections"]["t1"]
    assert any("应急预案（10分）：方案完整得10分" in line for line in entry["scoring_lines"])
    prompt, _audit = build_section_prompt(
        title="应急预案", rows=list(rows.values()), task={}, fact_sheet={}, entry=entry,
    )
    assert "评分细则：应急预案（10分）：方案完整得10分" in prompt


def test_cross_point_returns_to_source_when_owner_is_full():
    leaves = [
        {"task_id": "t1", "title": "巡检服务方案", "number": "1"},
        {"task_id": "t2", "title": "交付验收方案", "number": "2"},
    ]
    owner_points = [f"巡检执行要求{i}" for i in range(1, 7)]
    handoff = "巡检前须书面报备"
    tasks = {"t1": {"response_points": owner_points}, "t2": {"response_points": [handoff]}}
    document = build_document_blueprint(leaves, {}, tasks)
    assert len(document["sections"]["t1"]["own_points"]) == 6
    assert handoff not in document["sections"]["t1"]["own_points"]
    assert handoff in document["sections"]["t2"]["own_points"]
    assert not document["sections"]["t2"]["cross_points"]
    all_points = [point for entry in document["sections"].values() for point in entry["own_points"]]
    assert handoff in all_points and all(point in all_points for point in owner_points)


def test_mounted_mid_length_requirement_is_not_filtered_as_fragment():
    point = "每天至少巡检数据库两次"
    prompt, _audit = build_section_prompt(
        title="数据库巡检", rows=[], task={"response_points": [point]}, fact_sheet={},
        entry={"own_points": [point], "target_words": 700},
    )
    assert point in prompt


def test_history_alias_floor_runs_before_tender_drop_through_build_prompt(monkeypatch):
    monkeypatch.setenv("ICG_SECTION_PROMPT_BUDGET_CHARS", "1800")
    points = [f"必须完整响应的服务要求{i}" + "x" * 80 for i in range(4)]
    prompt, audit = build_section_prompt(
        title="巡检服务", rows=[], task={"response_points": points}, fact_sheet={"service_period": "3年"},
        knowledge_blocks={"history": "h" * 900, "tender": "t" * 400},
        entry={"own_points": points, "target_words": 700},
    )
    assert len(prompt) <= 1800
    assert "公司过往同类服务响应参考:floor" in audit["dropped_blocks"]
    assert "【招标原文要点】" in prompt
    assert "写法范式" not in prompt


def test_minimum_budget_never_returns_overlong_prompt(monkeypatch):
    monkeypatch.setenv("ICG_SECTION_PROMPT_BUDGET_CHARS", "1800")
    points = [f"服务要求{i}" + "x" * 180 for i in range(6)]
    facts = {f"fact{i}": "f" * 90 for i in range(5)}
    prompt, audit = build_section_prompt(
        title="巡检服务", rows=[], task={"response_points": points}, fact_sheet=facts,
        entry={"own_points": points, "target_words": 1600},
        constraint_groups={"section": ["未提供恢复演练记录则否决投标"], "project": []},
    )
    assert len(prompt) <= 1800
    assert audit["total_chars"] == len(prompt)
    assert "未提供恢复演练记录则否决投标" in prompt
    assert points[0] in prompt  # 紧缩预算也不能把核心必答要点整体裁空


def test_production_section_prompt_prioritizes_section_rejection_over_project_rules():
    from icg.domain.technical_volume import produce_section
    section_rule = "未提供恢复演练记录则否决投标"
    project_rules = ["项目级硬约束" + "x" * 90, "项目级硬约束" + "y" * 90, "项目级硬约束" + "z" * 90]
    rows = [{
        "id": "r-hard", "extracted_summary": section_rule, "text": section_rule,
        "is_rejection_criterion": True, "requirement_type": "technical", "technical_clause": True,
    }]
    workflow = {"technical_sidecars": {"rejection_lines": project_rules}}

    class Model:
        is_real_model = True
        is_local = True
        user = ""

        def suggest(self, _system, user):
            self.user = user
            return "灾备恢复按招标要求执行，恢复演练记录按月归档并供验收核对。" + "运维团队按预案执行恢复、复核和归档，每一步保留记录。" * 8 + "本节完成。"

    model = Model()
    produce_section(
        "灾备恢复", rows[0], model, knowledge="", task={"task_id": "t-hard", "response_points": ["恢复演练"]},
        requirements=rows, workflow=workflow,
    )
    assert section_rule in model.user
    constraint_block = model.user.split("【本节硬约束】\n", 1)[1].split("\n\n", 1)[0]
    assert constraint_block.index(section_rule) < constraint_block.find("项目级硬约束") if "项目级硬约束" in constraint_block else True
    assert all(not line.startswith("- 项目级硬约束") or line.endswith(("x" * 10, "y" * 10, "z" * 10)) for line in constraint_block.splitlines())


def test_long_scoring_lines_do_not_crowd_out_required_or_cross_points_at_default_budget():
    handoff = "每月提交数据库配置核查记录"
    leaves = [
        {"task_id": "t1", "title": "变更升级方案", "number": "1"},
        {"task_id": "t2", "title": "交付验收方案", "number": "2"},
    ]
    rows = {}
    for index in range(1, 4):
        rows[f"r{index}"] = {
            "id": f"r{index}", "score_item": f"变更服务能力{index}", "score": 10,
            "criteria": ("方案完整、流程闭环、职责明确、风险可控并具备可验证记录" * 12) + f"，第{index}项满足得10分",
        }
    tasks = {
        "t1": {"requirement_ids": ["r1", "r2", "r3"], "response_points": ["变更审批后执行配置复核"]},
        "t2": {"response_points": [handoff]},
    }
    document = build_document_blueprint(leaves, rows, tasks)
    owner_entry = document["sections"]["t1"]
    assert handoff in owner_entry["own_points"]
    assert len(owner_entry["scoring_lines"]) == 3
    prompt, audit = build_section_prompt(
        title="变更升级方案", rows=list(rows.values()), task=tasks["t1"], fact_sheet={}, entry=owner_entry,
    )
    assert audit["total_chars"] <= 6500
    for line in owner_entry["scoring_lines"]:
        assert "评分细则：" + line in prompt
    assert handoff in prompt
    assert "变更审批后执行配置复核" in prompt


def test_structured_compression_keeps_scoring_and_required_lines_as_whole_entries():
    from icg.domain.technical_section_prompt import assemble_section_prompt
    scoring = "".join(f"- 评分细则：评分项{i}（10分）：" + "细" * 330 + "\n" for i in range(3))
    points = [f"- 必答要点{i}" + "要" * 260 for i in range(6)]
    prompt, audit = assemble_section_prompt({
        "标题与定位": "章节路径：巡检服务",
        "全局项目事实": "service_period：3年",
        "本节必答要点": scoring + "\n".join(points),
        "本节硬约束": "- 未提供恢复演练记录则否决投标",
        "写作提醒": "约 1600 字，写完即止",
    }, total_cap=1800)
    assert len(prompt) <= 1800
    assert "本节必答要点:structured-compressed" in audit["dropped_blocks"]
    assert "未提供恢复演练记录则否决投标" in prompt
    assert "评分细则：" in prompt
    assert "必答要点0" in prompt
    must_block = prompt.split("【本节必答要点】\n", 1)[1].split("\n\n", 1)[0]
    source_lines = (scoring + "\n".join(points)).splitlines()
    assert all(line in source_lines for line in must_block.splitlines())  # 只整条取舍，无半条截断


def test_compress_service_points_prefers_feasible_required_scoring_pair():
    from icg.domain.technical_section_prompt import _compress_service_points
    long_required = "- 长必答点" + "长" * 120
    short_required = "- 每月提交数据库配置核查记录"
    scoring = "- 评分细则：方案完整得10分"
    body = "\n".join([long_required, short_required, scoring])
    budget = len(short_required) + 1 + len(scoring)
    compressed = _compress_service_points(body, budget)
    assert short_required in compressed
    assert scoring in compressed
    assert long_required not in compressed


def test_service_compression_releases_budget_to_restore_complete_fact_lines():
    from icg.domain.technical_section_prompt import assemble_section_prompt
    facts = "service_period：" + ("3年" * 180) + "\nowner：业主单位\ntech_route：Oracle 19c、Linux"
    scoring = "".join(f"- 评分细则：评分项{i}（10分）：" + "细" * 330 + "\n" for i in range(4))
    points = "".join(f"- 必答要点{i}" + "要" * 250 + "\n" for i in range(4))
    prompt, audit = assemble_section_prompt({
        "标题与定位": "章节路径：巡检",
        "全局项目事实": facts,
        "本节必答要点": scoring + points,
        "本节硬约束": "- 未提供恢复演练记录则否决投标",
        "写作提醒": "约 1600 字，写完即止",
    }, total_cap=1800)
    assert len(prompt) <= 1800
    assert "本节必答要点:structured-compressed" in audit["dropped_blocks"]
    assert "全局项目事实:restored" in audit["dropped_blocks"]
    assert "tech_route：Oracle 19c、Linux" in prompt
    assert "未提供恢复演练记录则否决投标" in prompt
