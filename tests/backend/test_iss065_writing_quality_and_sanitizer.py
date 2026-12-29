# 为什么有这个文件：ISSUE-065 正文写作质量与 DOCX 导出净化回归。
# 它解决什么问题：用真实破损形态锁住表格防炸裂、编号纠偏、内部痕迹清理、跨章账本与新质量检出规则。

from __future__ import annotations

import json
from io import BytesIO
from types import SimpleNamespace
from uuid import uuid4

import pytest
from docx import Document
from fastapi.testclient import TestClient

from icg.domain.domain import Export
from icg.domain.export_sanitizer import normalize_section_subheadings, normalize_written_markdown, sanitize_markdown
from icg.domain.technical_clause_cleaning import clean_requirement_row
from icg.domain.technical_quality import evaluate_quality
from icg.domain.technical_volume import SECTION_SYSTEM, _section_user, build_volume_writing_ledger, update_volume_writing_ledger, write_volume
from icg.domain.text_normalization import collapse_cjk_spaces
from icg.infra.docx_style import DocxMeta, build_docx
from icg_demo.main import create_app
from test_reference_flow import login
from test_technical_sources import _confirm_plan, _parse_clause


@pytest.fixture()
def client():
    with TestClient(create_app()) as actual:
        yield actual


def _docx(markdown: str) -> Document:
    data = build_docx(
        Export("e", "", 1, "", "", "f.docx", "t", markdown),
        project_name="合成项目",
        meta=DocxMeta(kind="internal", volume_name="技术分册"),
    )
    return Document(BytesIO(data))


def test_broken_unicode_pipe_table_repaired_and_exported_as_real_docx_table():
    broken = """# 3 运维服务

| 序号 | 服务内容 | 执行要点 |
⎮ --- ⎮ --- ⎮ --- ⎮
| 1 | 培训服务 | 1. 制定计划
2. 组织培训
3. 输出记录 |
| 2 | 巡检 | 每月执行 |
"""
    cleaned = sanitize_markdown(broken)
    assert "⎮" not in cleaned and "｜" not in cleaned
    assert "| --- | --- | --- |" in cleaned
    assert "制定计划；组织培训；输出记录" in cleaned

    doc = _docx(cleaned)
    assert len(doc.tables) == 1
    table = doc.tables[0]
    assert len(table.rows) == 3
    assert table.cell(1, 2).text == "制定计划；组织培训；输出记录"
    assert not any("⎮" in paragraph.text or "| " in paragraph.text for paragraph in doc.paragraphs)


def test_subheading_numbering_repairs_restart_duplicate_and_unnumbered_titles():
    body = """3.7 巡检组织

正文。

3.6 巡检执行

正文。

1. 巡检复盘

正文。

优化业务流程，持续提升系统使用价值

这里是正文段落，说明执行方式。
"""
    out = normalize_section_subheadings(body, 3)
    assert "3.1 巡检组织" in out
    assert "3.2 巡检执行" in out
    assert "3.3 巡检复盘" in out
    assert "3.4 优化业务流程，持续提升系统使用价值" not in out
    assert "优化业务流程，持续提升系统使用价值" in out


def test_internal_scars_duplicate_quotes_ai_tail_and_typo_are_removed():
    dirty = """[标:ae4c0ec0] 每年至少开展一次培训。
[标:ae4c0ec0] 每年至少开展一次培训。
(按标：SLA响应) 服务到场要求如下。
明确规定：中标人应提交记录。
要求：保留巡检证据。
复制、复制、定期执行。
本节所述各项服务方案无任何虚构与夸大，不引用历史项目、不虚构数据、不编造人员数量或能力参数。
"""
    out = normalize_written_markdown(dirty)
    assert out.count("每年至少开展一次培训") == 1
    assert "按标：" not in out
    assert "招标文件明确规定：" in out
    assert "招标文件要求：" in out
    assert "复制、复制、" not in out and "复制、定期执行" in out
    assert "无任何虚构" not in out and "不编造人员数量" not in out


def test_cjk_space_folding_preserves_english_and_number_spacing():
    assert collapse_cjk_spaces("高 效 严 重 服 务 认 为 检 测") == "高效严重服务认为检测"
    assert collapse_cjk_spaces("Oracle Database 7 x 24 高 效服务") == "Oracle Database 7 x 24 高效服务"
    from icg.domain.technical_rag import extract_search_keywords
    assert any("高效" in term and "高 效" not in term for term in extract_search_keywords("高 效 服 务 Oracle Database 7 x 24"))


def test_financial_and_personnel_format_fragments_are_intercepted():
    financial = clean_requirement_row({"id": "r1", "text": "财务状况要求", "technical_clause": True})
    assert financial["requirement_scope"] == "non_technical"
    assert financial["non_tech_category"] == "qualification"

    proof = clean_requirement_row({"id": "r2", "text": "按要求提供财务状况证明", "technical_clause": True})
    assert proof["requirement_scope"] == "non_technical"

    table_fragment = clean_requirement_row({
        "id": "r3",
        "text": "拟派往本项目的人员配备情况表 序号|姓名|年龄|身份证号码",
        "technical_clause": True,
    })
    assert table_fragment["requirement_scope"] in {"fragment_filtered", "non_technical"}
    assert "format_table_fragment" in (table_fragment.get("fragment_reason") or "") or table_fragment.get("non_tech_category") == "format"


def test_quality_rules_1_and_7_ignore_intercepted_non_technical_and_fragments():
    headings = [{"level": 1, "number": "1", "title": "运维保障", "requirement_id": "keep"}]
    requirements = {"keep": {"id": "keep", "text": "每月巡检", "technical_clause": True, "section_kind": "spec"}}
    for index in range(41):
        requirements[f"x{index}"] = {
            "id": f"x{index}", "text": f"财务或格式碎片{index}", "technical_clause": True,
            "section_kind": "spec", "requirement_scope": "non_technical" if index % 2 else "fragment_filtered",
        }
    result = evaluate_quality({"technical_outline": {"headings": headings}, "requirements": requirements}, "1 运维保障\n正文。")
    by_id = {rule["id"]: rule for rule in result["rules"]}
    assert by_id[1]["passed"] is True
    assert "未挂目录条款 41 条" not in by_id[1]["detail"]
    assert by_id[7]["passed"] is True


def test_volume_ledger_prompt_carries_baseline_tables_and_anti_fabrication_rules():
    workflow = {"global_fact_sheet_snapshot": {"service_period": "3年", "sla_response": "15分钟"}}
    ledger = build_volume_writing_ledger(workflow)
    update_volume_writing_ledger(ledger, "应急处置", "故障应急机制。每年2次培训。日志留存3年。\n| 故障 | 动作 |\n| --- | --- |\n| 宕机 | 切换 |")
    workflow["volume_writing_ledger"] = ledger
    prompt = _section_user("巡检服务", [{"id": "r1", "text": "每月巡检"}], None, workflow, "")
    assert "招标硬承诺（全书统一基准口径，严禁跨章冲突）" in prompt
    assert "服务期：3年" in prompt and "响应/到达时限：15分钟" in prompt
    assert "故障应急表" in prompt and "用1句话承接" in prompt and "严禁重复造同类表格" not in prompt
    assert "严禁编造未登记的软硬件技术栈" in SECTION_SYSTEM
    for token in ("完整自然段论述为主", "一张表格或一组简短列表", "全局项目事实表是全书最高事实基准"):
        assert token in SECTION_SYSTEM
    assert "- **【机制/要点名】**：" not in SECTION_SYSTEM


def _quality_workflow():
    return {
        "technical_outline": {"headings": [
            {"level": 2, "number": "3.1", "title": "巡检", "requirement_id": "r1"},
            {"level": 2, "number": "7.1", "title": "人员", "requirement_id": "r2"},
        ]},
        "requirements": {
            "r1": {"id": "r1", "text": "每月巡检", "technical_clause": True, "section_kind": "scoring"},
            "r2": {"id": "r2", "text": "人员配置", "technical_clause": True, "section_kind": "scoring"},
        },
    }


def test_quality_detects_broken_table_fake_names_ai_tail_and_numeric_conflict():
    content = """3.1 巡检
本项目按招标要求每月巡检，培训每年2次。
⎮ 巡检项 ⎮ 频次 ⎮
| 未闭合表格
收束说明。
7.1 人员
本项目按招标要求配置人员，培训每年4次。
| 岗位 | 姓名 | 姓名 | 姓名 |
| --- | --- | --- | --- |
| 运维 | 张伟 | 李娜 | 王强 |
本节所述方案无任何虚构与夸大。
收束说明。
"""
    result = evaluate_quality(_quality_workflow(), content)
    assert result["passed"] is False
    hits = [hit for rule in result["rules"] for hit in rule.get("affected_sections") or []]
    reasons = "\n".join(hit.get("reason") or "" for hit in hits)
    assert "表格语法破损" in reasons
    assert "疑似虚拟人名集群" in reasons
    assert "AI自证" in reasons
    assert "跨章核心数值冲突" in reasons
    assert "巡检" in result["review_titles"] and "人员" in result["review_titles"]


def test_quality_detects_duplicate_and_restarted_subheading_numbers_without_flagging_sop_steps():
    content = """3.1 巡检
本项目按招标要求每月巡检并保留记录。

3.7 巡检组织

正文说明。

3.6 巡检执行

正文说明。

7.1 人员
本项目按招标要求配置人员并保留记录。

1. 应急响应

正文说明。

1. 触发与研判
2. 执行与干预
3. 验证与恢复

收束说明。
"""
    result = evaluate_quality(_quality_workflow(), content)
    hits = [hit for rule in result["rules"] for hit in rule.get("affected_sections") or []]
    reasons = "\n".join(hit.get("reason") or "" for hit in hits)
    assert "重复或乱序：3.6" in reasons
    assert "第7章子标题重启为1" in reasons
    assert reasons.count("第7章子标题重启") == 1


def test_broken_table_preserves_later_column_boundaries_in_docx():
    broken = """# 3 应急服务

| 故障 | 动作 | 恢复目标 |
| --- | --- | --- |
| 数据库宕机 | 定位根因
并恢复服务 | 2小时 |
"""
    cleaned = sanitize_markdown(broken)
    assert "| 数据库宕机 | 定位根因；并恢复服务 | 2小时 |" in cleaned
    doc = _docx(cleaned)
    assert len(doc.tables) == 1
    row = doc.tables[0].rows[1]
    assert len(row.cells) == 3
    assert row.cells[1].text == "定位根因；并恢复服务"
    assert row.cells[2].text == "2小时"


def test_ai_self_certification_is_removed_clause_by_clause_without_losing_commitment():
    out = normalize_written_markdown("每月交付巡检报告。本方案无任何虚构与夸大。")
    assert out == "每月交付巡检报告。"


def test_quote_dedupe_preserves_numeric_signs_and_distinct_sources():
    text = """设备工作温度：-5℃ [标:a]
设备工作温度：5℃ [标:b]
设备工作温度：-5℃ [标:a]
"""
    out = normalize_written_markdown(text)
    assert "设备工作温度：-5℃ [标:a]" in out
    assert "设备工作温度：5℃ [标:b]" in out
    assert out.count("设备工作温度：-5℃") == 1
    assert out.count("设备工作温度：5℃") == 1


def test_personnel_table_fragment_filter_does_not_drop_full_scoring_obligation():
    fragment = clean_requirement_row({
        "id": "frag", "text": "拟派往本项目的人员配备情况表 序号|姓名|年龄|身份证号码",
        "technical_clause": True,
    })
    assert fragment["requirement_scope"] == "fragment_filtered"

    obligation = clean_requirement_row({
        "id": "duty", "text": "投标人须在拟派往本项目的人员配备情况表中列明至少2名驻场工程师。",
        "technical_clause": True,
    })
    assert obligation["requirement_scope"] == "technical"

    scoring = clean_requirement_row({
        "id": "score", "text": "投标人须在拟派往本项目的人员配备情况表中列明至少2名驻场工程师。",
        "technical_clause": True,
        "section_kind": "scoring", "score_item": "人员配置", "score": 4,
        "source": {"quote": "评分表原文", "page": 8},
    })
    assert scoring["requirement_scope"] == "technical"

    for variant in ("序号｜姓名｜年龄｜身份证号码", "序号⎮姓名⎮年龄⎮身份证号码", "序号 | 姓名 | 年龄 | 身份证号码"):
        pure_header = clean_requirement_row({
            "id": "header", "text": variant, "technical_clause": True,
            "section_kind": "scoring", "score_item": "人员配置", "score": 4,
            "source": {"quote": "评分表原文", "page": 8},
        })
        assert pure_header["requirement_scope"] == "fragment_filtered"


def test_section_system_has_no_contradictory_every_section_table_instruction():
    assert "以清晰为准" in SECTION_SYSTEM
    assert "标为“他节详述”的内容只用一句承接" in SECTION_SYSTEM
    assert "并按本节业务给出专属结构化 markdown 表格，列名必须贴合本节业务" not in SECTION_SYSTEM
    assert "不输出核心主表" not in SECTION_SYSTEM


def _ledger_volume_fixture():
    workflow = {
        "parse_confirmed": True,
        "plan_confirmed": True,
        "technical_outline": {"chapter_id": "c1", "headings": [
            {"level": 1, "number": "1", "title": "培训", "task_id": "t1", "requirement_id": "r1", "requirement_ids": ["r1"]},
            {"level": 1, "number": "2", "title": "验收", "task_id": "t2", "requirement_id": "r2", "requirement_ids": ["r2"]},
        ]},
        "requirements": {
            "r1": {"id": "r1", "technical_clause": True, "status": "confirmed", "section_kind": "scoring", "text": "开展培训"},
            "r2": {"id": "r2", "technical_clause": True, "status": "confirmed", "section_kind": "scoring", "text": "验收服务"},
        },
        "response_tasks": {
            "t1": {"task_id": "t1", "requirement_ids": ["r1"], "response_points": ["培训"]},
            "t2": {"task_id": "t2", "requirement_ids": ["r2"], "response_points": ["验收"]},
        },
        "files": {"f1": {"pages": ["培训 验收"]}},
    }
    chapter = SimpleNamespace(id="c1", content="1 培训\n\n2 验收\n", revision=1)
    state = SimpleNamespace(chapters={"c1": chapter}, projects={"p": SimpleNamespace(id="p", company_id="alpha")})
    return workflow, state, chapter


class _LedgerModel:
    is_real_model = True
    is_local = True
    base_url = "http://127.0.0.1:9"

    def __init__(self):
        self.users = []

    def suggest(self, _system, user):
        self.users.append(user)
        return (
            "本项目按招标要求开展培训，每年2次培训并保存签到记录。\n\n"
            "| 培训对象 | 频次 | 交付物 |\n| --- | --- | --- |\n| 运维人员 | 每年2次 | 培训记录 |\n\n"
            "闭环验收：培训记录归档。"
        )


def test_independent_section_generations_carry_tables_but_not_unverified_commitments():
    workflow, state, chapter = _ledger_volume_fixture()
    model = _LedgerModel()
    assert write_volume(state, "p", workflow, None, model, sections=["t1"])["failed"] == []
    assert "volume_writing_ledger" in workflow
    assert write_volume(state, "p", workflow, None, model, sections=["t2"])["failed"] == []
    second_prompt = model.users[-1]
    assert "内部响应目标（前序章节首次锁定" not in second_prompt
    assert "培训基准频次=培训，每年2次" not in second_prompt
    assert not workflow["volume_writing_ledger"]["established"]
    assert "培训计划表" in second_prompt
    assert "一句承接" in second_prompt and "严禁重复造同类表格" not in second_prompt


def test_manual_rewrite_of_prior_section_invalidates_stale_ledger_commitments():
    workflow, state, chapter = _ledger_volume_fixture()
    model = _LedgerModel()
    assert write_volume(state, "p", workflow, None, model, sections=["t1"])["failed"] == []
    chapter.content = chapter.content.replace("每年2次培训", "每年4次培训").replace("每年2次 | 培训记录", "每年4次 | 培训记录")
    workflow["volume_writing_ledger"]["established"]["training_frequency"] = "培训，每年2次"
    assert write_volume(state, "p", workflow, None, model, sections=["t2"])["failed"] == []
    prompt = model.users[-1]
    assert "培训，每年2次" not in prompt
    assert "培训，每年4次" not in prompt
    assert not workflow["volume_writing_ledger"]["established"]


def test_short_complete_table_rows_stay_independent_in_markdown_and_docx():
    broken = """# 3 应急服务

| 故障 | 动作 | 恢复目标 |
| --- | --- | --- |
| 数据库宕机 | 定位根因 |
| 网络中断 | 切换链路 |
"""
    cleaned = sanitize_markdown(broken)
    assert "| 数据库宕机 | 定位根因 |" in cleaned
    assert "| 网络中断 | 切换链路 |" in cleaned
    assert "切换链路；" not in cleaned
    doc = _docx(cleaned)
    table = doc.tables[0]
    assert len(table.rows) == 3
    assert table.rows[1].cells[0].text == "数据库宕机"
    assert table.rows[1].cells[1].text == "定位根因"
    assert len(table.rows[1].cells) == 3 and table.rows[1].cells[2].text == ""
    assert table.rows[2].cells[0].text == "网络中断"
    assert table.rows[2].cells[1].text == "切换链路"
    assert len(table.rows[2].cells) == 3 and table.rows[2].cells[2].text == ""


def test_blueprint_does_not_assign_mandatory_table_to_non_primary_leaf():
    from icg.domain.technical_volume import build_section_blueprint, build_volume_blueprints
    normal = build_section_blueprint(
        {"title": "验收", "task_id": "t"}, [{"text": "验收"}], {"response_points": ["验收"]}, "normal", primary_table=False,
    )
    assert "自然段论述为主" in normal["assigned_tables"]
    assert "简短列表" in normal["assigned_tables"]
    assert "输出1张核心主表" not in normal["assigned_tables"]
    assert "必写表格" not in normal["assigned_tables"]

    leaves = [
        {"number": "1.1", "title": "SLA响应矩阵", "task_id": "sla", "requirement_id": "r1", "requirement_ids": ["r1"]},
        {"number": "1.2", "title": "故障应急处置", "task_id": "emergency", "requirement_id": "r2", "requirement_ids": ["r2"]},
        {"number": "1.3", "title": "验收闭环", "task_id": "accept", "requirement_id": "r3", "requirement_ids": ["r3"]},
        {"number": "1.4", "title": "培训计划", "task_id": "training", "requirement_id": "r4", "requirement_ids": ["r4"]},
    ]
    rows = {
        "r1": {"id": "r1", "text": "SLA响应", "section_kind": "scoring", "score": 8, "score_item": "SLA"},
        "r2": {"id": "r2", "text": "故障应急", "section_kind": "scoring", "score": 7, "score_item": "应急"},
        "r3": {"id": "r3", "text": "验收"},
        "r4": {"id": "r4", "text": "培训"},
    }
    tasks = {
        "sla": {"task_id": "sla", "requirement_ids": ["r1"], "response_points": ["SLA响应矩阵"]},
        "emergency": {"task_id": "emergency", "requirement_ids": ["r2"], "response_points": ["故障应急"]},
        "accept": {"task_id": "accept", "requirement_ids": ["r3"], "response_points": ["验收"]},
        "training": {"task_id": "training", "requirement_ids": ["r4"], "response_points": ["培训"]},
    }
    blueprints = build_volume_blueprints(leaves, rows, tasks)
    primary = [key for key, blueprint in blueprints.items() if blueprint.get("primary_table")]
    assert primary and all("自然段论述" in blueprints[key]["assigned_tables"] or "一张表呈现" in blueprints[key]["assigned_tables"] for key in primary)
    assert "sla" in primary
    workflow = {"writing_blueprints": blueprints}
    prompt = _section_user(
        "验收闭环", [rows["r3"]], tasks["accept"], workflow, "",
    )
    assert "非主责叶子节不输出核心主表" not in prompt
    assert "输出1张核心主表" not in prompt
    assert "必写表格" not in prompt
    assert "优先结构化表格" not in prompt
    assert "不得重复写作账本中前章已建专题表" not in prompt
    assert "自然段论述" in prompt or "一张表呈现" in prompt


def test_fact_sheet_update_replaces_stale_service_period_baseline_before_next_section():
    from icg.domain.technical_fact_sheet import update_global_fact_sheet
    workflow, state, chapter = _ledger_volume_fixture()
    update_global_fact_sheet(state, "p", workflow, {"service_period": "12个月"})
    model = _LedgerModel()
    assert write_volume(state, "p", workflow, None, model, sections=["t1"])["failed"] == []
    assert "12个月" in model.users[-1]
    update_global_fact_sheet(state, "p", workflow, {"service_period": "24个月"})
    workflow["volume_writing_ledger"]["baseline"]["service_period"] = "12个月"
    assert write_volume(state, "p", workflow, None, model, sections=["t2"])["failed"] == []
    assert "服务期：24个月" in model.users[-1]
    assert "服务期：12个月" not in model.users[-1]
    assert workflow["volume_writing_ledger"]["baseline"]["service_period"] == "24个月"


class _CommitPathModel:
    is_real_model = True
    is_local = True
    stream_enabled = True
    base_url = "http://127.0.0.1:9"

    def __init__(self):
        self.prompts: list[str] = []

    def stream_suggest(self, _instruction, content, *, on_delta, cancel=None):
        del cancel
        self.prompts.append(content)
        text = "本项目按招标要求开展服务，明确责任角色、执行步骤、交付记录和闭环验收口径，过程可追溯。"
        on_delta(text)
        return text


def test_fact_sheet_update_uses_fresh_baseline_through_real_stream_commit_and_repository_reread(client):
    headers = login(client)
    project_id, _initial = _parse_clause(client, headers, "服务方案中应包含数据库的健康检查、故障处理、标准服务等。")
    workspace = _confirm_plan(client, headers, project_id)
    model = _CommitPathModel()
    client.app.state.workflow.demo.resolve_model_provider = lambda *_args, **_kwargs: model

    def save_period(period: str) -> dict:
        current = client.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
        response = client.put(
            f"/api/v1/projects/{project_id}/global-fact-sheet",
            headers={**headers, "If-Match": str(current["revision"]), "Idempotency-Key": str(uuid4())},
            json={"service_period": period},
        )
        assert response.status_code == 200, response.text
        return response.json()

    def stream_task(task_id: str) -> None:
        current = client.get(f"/api/v1/projects/{project_id}/workspace", headers=headers).json()
        response = client.post(
            f"/api/v1/projects/{project_id}/technical-volume/stream",
            headers={**headers, "If-Match": str(current["revision"]), "Idempotency-Key": str(uuid4())},
            json={"sections": [task_id]},
        )
        assert response.status_code == 200, response.text
        events = [json.loads(block.split("data: ", 1)[1]) for block in response.text.split("\n\n") if "data: " in block]
        assert events, "stream produced no events"
        terminal = next((event for event in reversed(events) if event["event"] != "session.live"), None)
        assert terminal and terminal["event"] == "volume.done", events[-3:]

    task_ids = list(dict.fromkeys(row["task_id"] for row in workspace["coverage_rows"] if row.get("task_id")))
    assert len(task_ids) >= 2

    save_period("12个月")
    stream_task(task_ids[0])
    state = client.app.state.service.repository.read()
    stored = state.workflows[project_id]
    first_ledger = stored.get("volume_writing_ledger") or {}
    assert first_ledger.get("baseline", {}).get("service_period") == "12个月"
    assert "服务期：12个月" in model.prompts[0]

    save_period("24个月")
    stream_task(task_ids[1])
    state = client.app.state.service.repository.read()
    stored = state.workflows[project_id]
    ledger = stored.get("volume_writing_ledger") or {}
    assert ledger.get("baseline", {}).get("service_period") == "24个月"
    second_prompt = model.prompts[-1]
    assert "服务期：24个月" in second_prompt
    assert "服务期：12个月" not in second_prompt
    assert "12个月" not in second_prompt
