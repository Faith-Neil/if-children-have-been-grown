# 为什么有这个文件：ISSUE-065 正文写作质量与 DOCX 导出净化回归。
# 它解决什么问题：用真实破损形态锁住表格防炸裂、编号纠偏、内部痕迹清理、跨章账本与新质量检出规则。

from __future__ import annotations

from io import BytesIO

from docx import Document

from icg.domain.domain import Export
from icg.domain.export_sanitizer import normalize_section_subheadings, normalize_written_markdown, sanitize_markdown
from icg.domain.technical_clause_cleaning import clean_requirement_row
from icg.domain.technical_quality import evaluate_quality
from icg.domain.technical_volume import SECTION_SYSTEM, _section_user, build_volume_writing_ledger, update_volume_writing_ledger
from icg.domain.text_normalization import collapse_cjk_spaces
from icg.infra.docx_style import DocxMeta, build_docx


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
    assert table.cell(1, 2).text == "1. 制定计划；组织培训；输出记录"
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
    assert "3.4 优化业务流程，持续提升系统使用价值" in out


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
    assert "全书统一基准口径卡" in prompt
    assert "服务期：3年" in prompt and "响应/到达时限：15分钟" in prompt
    assert "故障应急表" in prompt and "严禁重复造同类表格" in prompt
    assert "严禁编造张伟、李娜、王强" in prompt
    for token in ("精炼总分正文", "【机制/要点名】", "有序编号SOP流程", "高信息密度Markdown表格"):
        assert token in SECTION_SYSTEM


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
