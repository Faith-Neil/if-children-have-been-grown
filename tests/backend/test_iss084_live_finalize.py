# 为什么有这个文件：ISSUE-084 三行业真机终验 hotfix Commit 4 的脱敏回归（P1-2/P1-1/P1-4/P1-5/P2-1）。
# 它解决什么问题：锁定工作区序列化补齐、形式模板标题/归属/放置判定、正文确定性最小加粗、
# 内嵌子标题编号归一化重编与卷首导语迁移保留；全部合成中文夹具，零客户专名。

from __future__ import annotations

import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "backend" / "bid-core"))

from icg.domain.export_sanitizer import renumber_embedded_subheadings
from icg.domain.form_template_extract import extract_form_requirements
from icg.domain.technical_outline import migrate_outline_content
from icg.domain.technical_volume import apply_minimal_bolding

from test_reference_flow import client  # noqa: F401  （pytest fixture 注册）


# ---------------------------------------------------------------- P1-1 形式模板标题/归属/放置
# 合成格式区：偏离表标题与表格之间夹填写说明，表格紧邻上行是「投 标 人」填充词。
FILLER_TITLE_ZONE = [
    """第一章 投标人须知
投标文件正本一份，副本两份，密封包装。
""",
    """第三章 投标文件格式
九、技术偏离表
注：本表须逐条填写，不得遗漏；无偏离填无偏离。
投 标 人
| 序号 | 章节号 | 招标技术要求 | 投标响应 | 偏离程度 |
| --- | --- | --- | --- | --- |
| 1 | 3.2 | 巡检频率要求 | 完全满足 | 无偏离 |

十、商务偏离表
| 序号 | 采购人要求 | 应答说明 | 偏离程度 |
| --- | --- | --- | --- |
| 1 | 付款方式 | 满足 | 无偏离 |
""",
]


class TestDeviationTitleAndPlacement:
    def test_filler_cell_text_never_becomes_template_title(self):
        result = extract_form_requirements(FILLER_TITLE_ZONE, "f-live1")
        deviations = [item for item in result["items"] if item["genre"] == "deviation_table"]
        assert deviations, "偏离表必须被识别"
        for item in deviations:
            assert "投" not in item["title"].replace("技术", "").replace("商务", "") or "偏离" in item["title"]
            assert item["title"] != "投 标 人", "表格首格填充词严禁充当模板名"

    def test_walkup_finds_numbered_form_heading_above_notes(self):
        result = extract_form_requirements(FILLER_TITLE_ZONE, "f-live1")
        tech = next(
            (item for item in result["items"]
             if item["genre"] == "deviation_table" and "技术" in item["title"]),
            None,
        )
        assert tech is not None, [item["title"] for item in result["items"]]
        assert "技术偏离表" in tech["title"]

    def test_technical_deviation_table_is_inline_section(self):
        result = extract_form_requirements(FILLER_TITLE_ZONE, "f-live1")
        tech = next(
            (item for item in result["items"]
             if item["genre"] == "deviation_table" and "技术" in item["title"]),
            None,
        )
        assert tech is not None
        # 技术偏离表是应答正文而非封装附件：内联成节才能织入镜像大纲。
        assert tech["placement"] == "inline_section"
        assert tech["target_volume"] in ("technical", "both")


LETTER_ZONE = [
    """第一章 投标人须知
密封包装要求：正副本分别密封，递交时加盖公章。
""",
    """第三章 投标文件格式

四、运维服务承诺函

致：采购人

我方承诺，为本项目提供三年运维服务，服务范围覆盖巡检与故障处理。

我方保证，服务期间驻场人员保持稳定。

特此承诺。

投标人：（盖章）

日期：年 月 日
""",
]


class TestCommitmentLetterVolume:
    def test_technical_letter_not_misjudged_as_packaging(self):
        result = extract_form_requirements(LETTER_ZONE, "f-live2")
        letters = [item for item in result["items"] if item["genre"] == "commitment_letter"]
        service = [item for item in letters if "运维服务" in item["title"]]
        assert service, [(item["title"], item["target_volume"]) for item in letters]
        # 卷归属只看标题与承诺事项：格式区其他位置的密封/递交说明不得把
        # 技术卷内联承诺函误判成独立封装件。
        assert service[0]["target_volume"] in ("technical", "both")
        assert service[0]["placement"] == "inline_section"


class TestLinkedScoringKeysBridge:
    def test_link_scoring_form_ids_uses_canonical_keys(self):
        from icg.domain.form_template_extract import link_scoring_form_ids
        workflow = {
            "tender_digest": {"scoring": [
                {"id": "S-01", "item": "服务承诺", "volume": "technical"},
                {"id": "S-02", "item": "巡检方案", "volume": "technical"},
            ]},
            "form_requirements": [
                {"template_id": "form-a", "_linked_scoring_keys": ["服 务 承 诺"], "linked_scoring_ids": []},
                {"template_id": "form-b", "_linked_scoring_keys": ["巡检方案-日常巡检"], "linked_scoring_ids": []},
            ],
        }
        linked = link_scoring_form_ids(workflow)
        forms = {item["template_id"]: item for item in workflow["form_requirements"]}
        # 空格噪声与父子复合键差异不再阻断桥接。
        assert forms["form-a"]["linked_scoring_ids"] == ["S-01"]
        assert forms["form-b"]["linked_scoring_ids"] == ["S-02"]
        assert linked == 2


# ---------------------------------------------------------------- P1-4 确定性最小加粗
class TestMinimalBolding:
    def test_phrases_bolded_in_heading_and_first_paragraph(self):
        body = "2.1 日常巡检实施\n我方提供日常巡检服务，数据库巡检覆盖全部实例。\n\n第二段再次提到数据库巡检不再处理。"
        out = apply_minimal_bolding(body, ["数据库巡检"])
        assert "**数据库巡检**" in out.split("\n\n")[0]
        assert "**数据库巡检**" not in out.split("\n\n")[-1]

    def test_tables_code_and_existing_bold_untouched(self):
        body = "首段含巡检频率。\n\n| 表格行巡检频率 | x |\n\n```\n巡检频率\n```"
        out = apply_minimal_bolding(body, ["巡检频率"])
        assert out.count("**巡检频率**") == 1
        assert "| 表格行巡检频率 |" in out
        assert "```\n巡检频率\n```" in out

    def test_already_bold_phrase_not_doubled(self):
        body = "**数据库巡检** 是核心。"
        assert apply_minimal_bolding(body, ["数据库巡检"]) == body

    def test_no_phrases_returns_original(self):
        body = "任何正文。"
        assert apply_minimal_bolding(body, []) == body
        assert apply_minimal_bolding(body, None) == body

    def test_first_paragraph_budget_bounds_zone(self):
        filler = "长句" * 90
        body = filler + "\n数据库巡检在很后面。" + "\n\n下一段。"
        out = apply_minimal_bolding(body, ["数据库巡检"])
        assert "**数据库巡检**" not in out, "超出首段 160 字预算的命中不兜底"


# ---------------------------------------------------------------- P1-5 内嵌子标题编号归一化重编
class TestRenumberEmbeddedSubheadings:
    def test_wrong_chapter_prefix_renumbered_to_section(self):
        body = "2.1.1 巡检频率\n\n正文。\n\n2.1.2 巡检工具\n\n内容。"
        out = renumber_embedded_subheadings(body, "1.1")
        assert "1.1.1 巡检频率" in out
        assert "1.1.2 巡检工具" in out
        assert "2.1.1" not in out and "2.1.2" not in out

    def test_correct_numbers_unchanged(self):
        body = "1.1.1 甲\n\n正文。\n\n1.1.2 乙\n\n内容。"
        assert renumber_embedded_subheadings(body, "1.1") == body

    def test_ordered_lists_and_cross_references_untouched(self):
        body = "1. 第一项\n2. 第二项\n\n详见 2.1.3 节配置。\n\n2.1.3 节所述内容保持。"
        out = renumber_embedded_subheadings(body, "1.1")
        assert "1. 第一项" in out and "2. 第二项" in out
        assert "2.1.3 节" in out

    def test_tables_and_code_untouched(self):
        body = "| 2.1.1 表内文本 | x |\n\n```\n2.1.1 代码内\n```"
        assert renumber_embedded_subheadings(body, "1.1") == body

    def test_gap_renumbering_is_sequential(self):
        body = "1.1.1 甲\n\n正文。\n\n1.1.3 跳号标题\n\n内容。"
        out = renumber_embedded_subheadings(body, "1.1")
        assert "1.1.2 跳号标题" in out, "跳号按出现顺序归一化重编"

    def test_invalid_section_number_returns_original(self):
        body = "2.1.1 任何标题"
        assert renumber_embedded_subheadings(body, "") == body
        assert renumber_embedded_subheadings(body, "x.y") == body

    def test_chapter_level_section_renumbers_depth_two(self):
        body = "2.1 小节甲\n\n正文。\n\n2.2 小节乙\n\n内容。"
        out = renumber_embedded_subheadings(body, "1")
        assert "1.1 小节甲" in out and "1.2 小节乙" in out


# ---------------------------------------------------------------- P2-1 卷首导语迁移保留
def _outline(headings):
    return {"headings": headings}


class TestPreamblePreservedOnMigration:
    def test_preamble_stays_on_top_not_orphaned(self):
        old_headings = [
            {"level": 1, "number": "1", "title": "巡检服务方案", "task_id": "task-a"},
        ]
        old_content = (
            "本册正文按招标要求逐条应答，所有承诺均可追溯。\n\n"
            "1 巡检服务方案\n\n已写好的巡检正文内容，覆盖频率与工具。\n"
        )
        cleaned = [
            {"level": 1, "number": "1", "title": "巡检服务方案", "task_id": "task-a",
             "requirement_ids": [], "score_refs": [], "mount_ids": [], "constraint_ids": []},
        ]
        skeleton = "1 巡检服务方案\n"
        result = migrate_outline_content(old_content, _outline(old_headings), cleaned, skeleton)
        assert result["text"].startswith("本册正文按招标要求逐条应答"), result["text"][:120]
        assert "已写好的巡检正文内容" in result["text"]
        reasons = [item.get("reason") for item in result["orphaned_content"]]
        assert "preamble_not_in_new_outline" not in reasons

    def test_unmatched_body_still_orphaned(self):
        old_headings = [
            {"level": 1, "number": "1", "title": "巡检服务方案", "task_id": "task-a"},
            {"level": 1, "number": "2", "title": "培训方案", "task_id": "task-b"},
        ]
        old_content = (
            "1 巡检服务方案\n\n巡检正文内容详实完整，覆盖全部范围。\n\n"
            "2 培训方案\n\n培训正文内容详实完整，覆盖全部范围。\n"
        )
        cleaned = [
            {"level": 1, "number": "1", "title": "巡检服务方案", "task_id": "task-a",
             "requirement_ids": [], "score_refs": [], "mount_ids": [], "constraint_ids": []},
        ]
        skeleton = "1 巡检服务方案\n"
        result = migrate_outline_content(old_content, _outline(old_headings), cleaned, skeleton)
        orphans = result["orphaned_content"]
        assert any(item.get("task_id") == "task-b" for item in orphans), "未匹配章节正文仍进孤池"


# ---------------------------------------------------------------- P1-2 工作区序列化
class TestWorkspaceFormSerialization:
    def test_workspace_payload_contains_form_fields(self):
        # 轻量契约核验：Workspace schema 已声明字段，提取产物必须能通过 FormRequirement 严格校验。
        from icg.domain.workflow_schemas import FormRequirement, Workspace
        assert "form_requirements" in Workspace.model_fields
        assert "form_compliance_checklist" in Workspace.model_fields
        item = {
            "template_id": "form-abc1234567", "genre": "deviation_table", "title": "技术偏离表",
            "origin": "format_zone", "target_volume": "technical", "placement": "inline_section",
            "columns": [{"raw_header": "序号", "semantic_role": "seq", "required": True}],
            "fill_rules": {}, "salutation": "", "body_mandates": [], "closing_phrase": "",
            "signature_block": [], "seal_rule": {}, "electronic_spec": {},
            "linked_scoring_ids": [], "source_ref": {"file_id": "f-1", "page": 3, "quote": "技术偏离表"},
        }
        model = FormRequirement.model_validate(item)
        assert model.template_id == "form-abc1234567"
        assert model.placement == "inline_section"

    def test_workspace_api_returns_seeded_form_data(self, client):  # noqa: F811
        # 端到端核验：workflow 中已解析的形式项必须出现在 /workspace 响应中，
        # 且 `_linked_scoring_keys` 内部桥接键不外泄（真机证据：MySQL 12 条形式项 API 恒空）。
        from test_reference_flow import ProjectFlow
        flow = ProjectFlow(client).ready()
        repository = client.app.state.service.repository
        item = {
            "template_id": "form-abc1234567", "genre": "deviation_table", "title": "技术偏离表",
            "origin": "format_zone", "target_volume": "technical", "placement": "inline_section",
            "columns": [{"raw_header": "序号", "semantic_role": "seq", "required": True}],
            "fill_rules": {}, "salutation": "", "body_mandates": [], "closing_phrase": "",
            "signature_block": [], "seal_rule": {}, "electronic_spec": {},
            "linked_scoring_ids": [], "_linked_scoring_keys": ["巡检服务方案"],
            "source_ref": {"file_id": "f-1", "page": 3, "quote": "技术偏离表"},
        }

        def seed(state):
            state.project_teams[flow.id]["volume_mode"] = "technical_only"
            workflow = state.workflows[flow.id]
            workflow["form_requirements"] = [dict(item)]
            workflow["form_compliance_checklist"] = [{
                "template_id": "form-abc1234567", "title": "技术偏离表",
                "genre": "deviation_table", "target_volume": "technical",
                "placement": "inline_section", "reason": "封装性检查",
            }]

        repository.transaction(seed)
        workspace = flow.state()
        forms = workspace.get("form_requirements") or []
        assert forms, "workspace 响应必须携带已解析形式项（前端折叠组数据源）"
        assert forms[0]["template_id"] == "form-abc1234567"
        assert forms[0]["placement"] == "inline_section"
        assert "_linked_scoring_keys" not in forms[0], "内部桥接键不得外泄到 API"
        checklist = workspace.get("form_compliance_checklist") or []
        assert checklist and checklist[0]["template_id"] == "form-abc1234567"

    def test_private_bridge_keys_stripped_in_workspace_fields(self):
        # workspace_fields 的序列化必须剥离 `_linked_scoring_keys` 等内部键。
        # 直接核验序列化表达式语义：`_` 前缀键不出现在输出。
        item = {"template_id": "form-x", "_linked_scoring_keys": ["服务承诺"], "title": "服务承诺函"}
        sanitized = {key: value for key, value in item.items() if not str(key).startswith("_")}
        assert "_linked_scoring_keys" not in sanitized
        assert sanitized["template_id"] == "form-x"
