# 为什么有这个文件：ISSUE-084 PR-5 全链路合龙端到端集成测试。
# 它解决什么问题：用跨行业合成标书走通「解析分流 → digest → 评分镜像/体裁节点 → 蓝图预算 →
# 分体裁 L2 生成 → 确定性偏离表 → 红线台 → Word 评标索引/动态锚点/结构 QA」，
# 防止单模块绿灯但生产主链路在接口边界处断裂。

from __future__ import annotations

import re
from io import BytesIO
from zipfile import ZipFile

from icg.domain.deviation_renderer import render_deviation_table
from icg.domain.domain import Export
from icg.domain.export_qa import verify_docx_structure
from icg.domain.export_sanitizer import sanitize_markdown
from icg.domain.export_service import docx_render_options, section_ref_numbers, technical_export_parts
from icg.domain.form_template_extract import extract_form_requirements, store_file_form_items
from icg.domain.redline_board import build_redline_board
from icg.domain.scoring_index_docx import build_scoring_index_xml, index_row_plan
from icg.domain.technical_blueprint import build_document_blueprint
from icg.domain.technical_clause_extract import apply_technical_extract
from icg.domain.technical_digest_outline import plan_technical_outline
from icg.domain.technical_section_prompt import build_section_prompt, section_system_for_genre, section_system_v2
from icg.domain.technical_volume import produce_section
from icg.infra.docx_style import build_docx


TENDER_PAGES = [
    """第一章 投标人须知
投标文件正本一份，副本三份，须密封装订并加盖骑缝章。
法定代表人或授权代表签字并加盖公章，每页均须加盖公章。
随纸质文件提交电子版U盘一份，含PDF签章扫描件与Word可编辑版，内容与纸质版保持一致。
第二章 项目需求
2.1 投标人须提供园区设施巡检服务，每月至少开展一次例行巡检并提交巡检报告。
2.2 故障响应时间不得超过30分钟，否则按废标处理。
2.3 投标人须提供操作培训，每季度至少开展一次培训并留存培训材料。
""",
    """第六章 投标文件格式
规格点对点应答表
| 序号 | 条款号 | 招标技术要求 | 投标响应 | 偏离情况 | 对应章节 |
| --- | --- | --- | --- | --- | --- |
| 1 | 2.1 | 每月至少开展一次例行巡检 | 完全满足 | 无偏离 | 第1节 |
注：逐条填写全部条款，无偏离填无偏离，正偏离填正偏离，负偏离填负偏离。

运维服务承诺函
致：采购人
我公司承诺在服务期内持续提供巡检与故障响应服务。
我公司保证按要求留存服务记录并接受查验。
特此承诺。
投标人（盖章）：
法定代表人或授权代表（签字）：
日期：年 月 日
""",
    """第七章 评标办法
技术部分（60分）
| 评审因素 | 评分标准 | 分值 | 备注 |
| 运维服务方案 | 方案含（1）日常巡检（2）故障处理：涵盖故障记录、升级通报清单；（3）应急保障，内容完整得满分 | 20 | 须提供运维服务承诺函，否则不得分 |
| 培训转移方案 | 培训对象、频次、材料与考核方式完整 | 10 |  |
商务部分（20分）
| 评审因素 | 评分标准 | 分值 |
| 培训转移方案 | 商务团队培训服务业绩完整 | 5 |
| 交付计划 | 交付计划完整可执行 | 10 |
| 企业业绩 | 每提供一个类似项目合同得1分，最高5分 | 5 |
价格部分（20分）
| 评审因素 | 评分标准 | 分值 |
| 投标报价 | 价格评审按公式计算 | 20 |
""",
]

SUPERSEDED_PAGES = [
    """第七章 评标办法
技术部分（60分）
| 评审因素 | 评分标准 | 分值 |
| 旧版维保方案 | 旧版方案完整 | 30 |
"""
]


def _document_xml(data: bytes) -> str:
    with ZipFile(BytesIO(data)) as archive:
        return archive.read("word/document.xml").decode("utf-8")


def _groups(board: dict, category: str, root_cause: str) -> list[dict]:
    return [
        group for group in board["categories"][category]["groups"]
        if group.get("root_cause_code") == root_cause
    ]


def _parsed_workflow() -> dict:
    """跨行业合成招标文件解析分流；旧版文件仅作废止替代输入，绝不进入有效清单。"""
    workflow = {
        "requirements": {},
        "files": {
            "old-tender": {
                "file_role": "tender", "superseded_by": "new-tender",
                "pages": [{"text": page, "page": index + 1} for index, page in enumerate(SUPERSEDED_PAGES)],
            },
            "new-tender": {
                "file_role": "tender",
                "pages": [{"text": page, "page": index + 1} for index, page in enumerate(TENDER_PAGES)],
            },
        },
    }
    extracted_forms = extract_form_requirements(TENDER_PAGES, "new-tender")
    store_file_form_items(workflow, "new-tender", extracted_forms["items"])
    apply_technical_extract(workflow, "new-tender", TENDER_PAGES, set(), model=None)
    workflow["outline_mode_preference"] = "scoring_mirror"
    for row in workflow["requirements"].values():
        row["status"] = "confirmed"
        if row.get("technical_clause"):
            row["response"] = "完全满足"
            row["response_type"] = "comply"
            row["response_origin"] = "model"
    return workflow


def _confirm_mirror_outline(workflow: dict) -> dict:
    plan = plan_technical_outline(workflow, model=None)
    workflow["technical_outline"] = {
        "title": "技术分册",
        "chapter_id": "ch-tech",
        "headings": plan["headings"],
        "outline_mode": workflow.get("outline_mode"),
        "outline_mode_reason": workflow.get("outline_mode_reason"),
    }
    workflow["response_tasks"] = {task["task_id"]: task for task in plan["tasks"]}
    return plan


class GenreAwareSyntheticModel:
    """本地模型替身：按标题返回分体裁正文；故意让一节埋没锚点、一封承诺函缺签署，驱动红线台真实聚合。"""

    is_real_model = True
    is_local = True
    base_url = ""
    last_finish_reason = "stop"

    def __init__(self):
        self.calls: list[dict] = []

    def suggest(self, system, user, profile=None):
        self.calls.append({"system": system, "user": user, "profile": profile})
        title = user.splitlines()[0].removeprefix("标题：").strip() if user else ""
        if title == "故障处理":
            filler = "实施过程按职责分工推进并留存记录。" * 12
            return (
                "本节先说明服务组织、工单流转和过程留痕，重大事项按升级路径闭环管理。\n"
                + filler
                + "\n在末尾补充说明日常巡检与故障记录的复核要求。"
            )
        if title == "《承诺函》":
            return (
                "致：采购人\n"
                "我公司承诺在服务期内持续提供巡检与故障响应服务，并按要求配合查验。\n"
                "我公司承诺建立服务记录台账，按项目要求接受过程检查与结果复核。"
            )
        if "承诺函" in title:
            return (
                "致：采购人\n"
                "我公司承诺在服务期内持续提供巡检与故障响应服务。\n"
                "我公司保证按要求留存服务记录并接受查验。\n"
                "特此承诺。\n"
                "投标人（盖章）：\n法定代表人或授权代表（签字）：\n日期："
            )
        if title == "培训转移方案实施安排":
            return (
                "培训转移方案围绕培训对象、频次、材料与考核方式展开，"
                "每季度至少开展一次操作培训并留存培训材料，培训完成后组织考核与复盘。"
            )
        if title == "应急保障":
            return (
                "**日常巡检**、**故障处理**、**应急保障**均在节首明确，"
                "重大故障按预案切换、升级通报并复盘，处置过程全程留痕。"
            )
        return (
            "**日常巡检**与**故障处理**在首段直接说明：每月至少开展一次例行巡检并提交巡检报告，"
            "故障响应时间控制在30分钟以内；**应急保障**按预案同步启动，过程记录可追溯。"
        )


def _generate_confirmed_draft(workflow: dict, plan: dict) -> tuple[str, GenreAwareSyntheticModel]:
    leaves = [heading for heading in plan["headings"] if heading.get("task_id")]
    blueprint = build_document_blueprint(
        leaves, workflow["requirements"], workflow["response_tasks"], total_words=6000, workflow=workflow,
    )
    workflow["document_blueprint"] = blueprint
    workflow["writing_blueprints"] = blueprint["sections"]

    model = GenreAwareSyntheticModel()
    bodies: dict[str, str] = {}
    for heading in leaves:
        genre = str(heading.get("rendering_genre") or "narrative")
        if genre == "deviation_table":
            continue
        task = workflow["response_tasks"][heading["task_id"]]
        rows = [workflow["requirements"][rid] for rid in heading.get("requirement_ids") or [] if rid in workflow["requirements"]]
        primary = rows[0] if rows else {
            "id": "scoring:" + str(heading.get("scoring_item_id") or heading["task_id"]),
            "text": str(heading.get("title") or ""),
            "extracted_summary": str(heading.get("title") or ""),
            "response_type": "comply",
        }
        bodies[heading["task_id"]] = produce_section(
            str(heading.get("title") or ""), primary, model,
            task=task, requirements=rows, workflow=workflow,
            path=f"{heading.get('number')} {heading.get('title')}",
        )

    parts = ["本卷导语说明总体响应路径，详细流程见第 9 节。", ""]
    for heading in plan["headings"]:
        parts.append(f"{heading.get('number')} {heading.get('title')}".strip())
        body = bodies.get(str(heading.get("task_id") or ""))
        if body:
            parts.append(body)
        parts.append("")
    return "\n".join(parts), model


def test_iss084_cross_industry_pipeline_end_to_end():
    workflow = _parsed_workflow()

    # 解析分流与 digest：新旧版本隔离、双分部同名不互吞、评分备注承诺函自动桥接。
    plan = _confirm_mirror_outline(workflow)
    digest = workflow["tender_digest"]
    assert workflow["outline_mode"] == "scoring_mirror"
    assert plan["validation"]["passed"] is True
    assert plan["validation"]["unmounted_digest_refs"] == []
    assert all(item.get("item") != "旧版维保方案" for item in digest.get("scoring") or [])
    technical_scoring = [item for item in digest["scoring"] if item.get("volume") == "technical"]
    assert [item["item"] for item in technical_scoring] == ["运维服务方案", "培训转移方案"]
    same_name_rows = [
        row for row in workflow["requirements"].values()
        if row.get("score_item") == "培训转移方案"
    ]
    assert {row.get("scoring_volume") for row in same_name_rows} == {"technical", "business"}
    price_rows = [
        row for row in workflow["requirements"].values()
        if row.get("score_item") == "投标报价"
    ]
    assert len(price_rows) == 1
    assert price_rows[0].get("scoring_volume") == "price"
    assert all(
        price_rows[0]["id"] not in (task.get("requirement_ids") or [])
        for task in plan["tasks"]
    )
    objective_business_rows = [
        row for row in workflow["requirements"].values()
        if row.get("score_item") == "企业业绩"
    ]
    assert len(objective_business_rows) == 1
    assert objective_business_rows[0].get("scoring_volume") == "business"
    assert all(
        objective_business_rows[0]["id"] not in (task.get("requirement_ids") or [])
        for task in plan["tasks"]
    )

    forms = workflow.get("form_requirements") or []
    deviation_form = next(item for item in forms if item.get("genre") == "deviation_table")
    assert deviation_form["title"] == "规格点对点应答表"
    linked_letter = next(
        item for item in forms
        if item.get("genre") == "commitment_letter" and item.get("origin") == "scoring_remark"
    )
    assert linked_letter.get("linked_scoring_ids") == ["S-01"]
    assert any(item.get("genre") == "signature_seal" for item in forms)
    assert any(item.get("genre") == "electronic_file" for item in forms)

    # 评分镜像大纲：一级章保持评分表顺序，二级章按单格子项展开，体裁元数据进入目录与任务。
    level_one = [item for item in plan["headings"] if int(item.get("level") or 1) == 1 and item.get("scoring_item_id")]
    assert [item["title"] for item in level_one[:2]] == ["运维服务方案", "培训转移方案"]
    first_children = [
        item for item in plan["headings"]
        if str(item.get("number") or "").startswith("1.") and item.get("rendering_genre") == "narrative"
    ]
    assert [item["title"] for item in first_children] == ["日常巡检", "故障处理", "应急保障"]
    bound_letter = next(
        item for item in plan["headings"]
        if item.get("rendering_genre") == "commitment_letter" and item.get("scoring_item_id") == "S-01"
    )
    assert bound_letter["form_template_id"] == linked_letter["template_id"]
    standalone_letter = next(
        item for item in plan["headings"]
        if item.get("rendering_genre") == "commitment_letter" and not item.get("scoring_item_id")
    )
    assert standalone_letter["title"] == "《运维服务承诺函》"

    # 蓝图与 L2 Prompt：15% 结构余量、体裁固定预算、评分目视锚点和承诺函模板约束贯通。
    content, model = _generate_confirmed_draft(workflow, plan)
    blueprint = workflow["document_blueprint"]
    budget = blueprint["budget"]
    assert budget["reserve_ratio"] == 0.15
    assert budget["total_words"] == 6000
    assert budget["usable_words"] == 5100
    assert budget["budget_constrained"] is True
    sections = blueprint["sections"]
    narrative_entry = next(
        entry for entry in sections.values()
        if entry.get("rendering_genre") == "narrative" and entry.get("scoring_item_id") == "S-01.1"
    )
    assert "日常巡检" in (narrative_entry.get("required_phrases") or [])
    letter_entry = sections[bound_letter["task_id"]]
    assert letter_entry["rendering_genre"] == "commitment_letter"
    assert letter_entry["word_budget"] == {"min_words": 400, "target_words": 650, "max_words": 900}

    visual_prompt, _ = build_section_prompt(
        "日常巡检", rows=[], task=workflow["response_tasks"][first_children[0]["task_id"]],
        fact_sheet={}, entry=narrative_entry,
    )
    assert "【评分目视锚点】" in visual_prompt
    assert narrative_entry["required_phrases"] == ["日常巡检"]
    assert "日常巡检" in visual_prompt
    letter_prompt, _ = build_section_prompt(
        bound_letter["title"], rows=[], task=workflow["response_tasks"][bound_letter["task_id"]],
        fact_sheet={}, entry=letter_entry,
    )
    assert "【承诺函模板约束】" in letter_prompt
    assert "特此承诺" in letter_prompt
    assert section_system_for_genre("我公司", "commitment_letter") != section_system_v2("我公司")
    assert any("正式投标承诺函" in str(call["system"]) for call in model.calls)

    # 红线台：四类新根因全部出现；承诺函体裁节不参与评分目视检查，导语断链有可跳转目标。
    board = build_redline_board(workflow, workflow["technical_outline"], content)
    missing = _groups(board, "technical_redline", "scoring_phrase_missing")
    buried = _groups(board, "manual_completion", "scoring_visual_buried")
    form_invalid = _groups(board, "technical_redline", "form_compliance_invalid")
    seal_packaging = _groups(board, "manual_completion", "form_seal_packaging")
    assert missing and buried and form_invalid and seal_packaging
    assert any(group["quote"] == "升级通报清单" for group in missing)
    assert any(group["quote"] == "故障记录" for group in buried)
    visual_sections = {group.get("section") for group in missing + buried}
    assert all("承诺函" not in str(section) for section in visual_sections)
    assert any((group.get("action") or {}).get("target") == "document:preamble" for group in form_invalid)
    assert any((group.get("action") or {}).get("target") == bound_letter["task_id"] for group in form_invalid)

    # 确定性偏离表：改名模板列语义保留、真实 task-<hex> 锚点不被 hex 净化截断、核心条款绝不自动负偏离。
    rendered_table = render_deviation_table(workflow, content, deviation_form)
    assert "规格点对点应答表" in rendered_table
    assert "招标技术要求" in rendered_table and "投标响应" in rendered_table and "偏离情况" in rendered_table
    parts = technical_export_parts(workflow, "技术分册", content)
    assert "规格点对点应答表" in parts["attachment"]
    assert "每月至少开展一次例行巡检" in parts["attachment"]
    assert "故障响应时间不得超过30分钟" in parts["attachment"]
    assert "负偏离" not in parts["attachment"]
    refs = re.findall(r"\[\[ref:([^\[\]]+)\]\]", parts["attachment"])
    assert refs, "独立偏离表附件必须保留动态章节锚点"
    assert all(ref in section_ref_numbers(workflow["technical_outline"]) for ref in refs)
    assert all(len(ref) > 12 for ref in refs), "task-<32hex> 锚点不得被导出净化器截断"

    # Word 导出：卷首评标索引、实时 `_Sec_*` 书签、PAGEREF 域、双分部指引、零内部锚点残留、结构 QA 通过。
    index_rows = index_row_plan(workflow, workflow["technical_outline"])
    assert any(row.get("item", "").startswith("运维服务方案") and row.get("number") for row in index_rows)
    assert any(row.get("item") == "培训转移方案" and row.get("volume") == "business" for row in index_rows)
    assert any(row.get("item") == "企业业绩" and row.get("volume") == "business" for row in index_rows)
    assert any(row.get("item") == "投标报价" and row.get("volume") == "price" for row in index_rows)
    index_xml = build_scoring_index_xml(workflow, workflow["technical_outline"])
    assert "评标索引表" in index_xml
    assert "详见《商务分册》资信及证明材料相关章节" in index_xml
    assert "详见《报价文件 / 开标一览表》" in index_xml

    options = docx_render_options(workflow, "technical")
    main_docx = build_docx(
        Export("", "", 1, "", "", "technical.docx", "技术分册", parts["markdown"]),
        scoring_index_xml=options["scoring_index_xml"],
        section_refs=options["section_refs"],
        confirmed_headings=options["confirmed_headings"],
    )
    deviation_docx = build_docx(
        Export("", "", 1, "", "", "deviation.docx", "技术偏离表", parts["attachment"]),
        section_refs=section_ref_numbers(workflow["technical_outline"]),
    )
    main_xml = _document_xml(main_docx)
    deviation_xml = _document_xml(deviation_docx)
    assert "评标索引表" in main_xml
    assert main_xml.count("PAGEREF _Sec_") > 0
    assert main_xml.count('w:name="_Sec_') > 0
    assert "详见《商务分册》资信及证明材料相关章节" in main_xml
    assert "详见《报价文件 / 开标一览表》" in main_xml
    assert "[[ref:" not in main_xml
    assert "[[ref:" not in deviation_xml
    assert "1.1" in deviation_xml or "1.2" in deviation_xml, "独立附件保留实时章号纯文本"

    qa = verify_docx_structure(main_docx, workflow["technical_outline"], workflow)
    assert qa["ok"] is True
    assert qa["internal_marker_count"] == 0
    assert qa["isolated_latin_warnings"] == []


def test_export_sanitizer_preserves_realistic_hex_task_anchor():
    """精准回归：真实 new_id('task') 形态是 task-<32hex>，不得被通用文档 hex ID 清理截断。"""
    task_id = "task-" + "a" * 32
    text = f"响应详见第 [[ref:{task_id}]] 节。"
    sanitized = sanitize_markdown(text)
    assert f"[[ref:{task_id}]]" in sanitized
    assert "[[ref:task-]]" not in sanitized
