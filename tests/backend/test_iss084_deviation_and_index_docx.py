# 为什么有这个文件：锁定 ISSUE-084 PR-3 偏离表确定性装配、动态锚点、卷首评标索引表与粗体保留契约。
# 它解决什么问题：防止表头关键字猜测回潮、核心条款自动负偏离、目录重排后章节引用失效，
# 以及卷首索引/书签/PAGEREF/原生粗体在导出重构中退化。

from io import BytesIO
from zipfile import ZipFile

from icg.domain.deviation_renderer import (
    deviation_table_rows,
    infer_column_semantic_role,
    render_deviation_section_markdown,
    render_deviation_table,
)
from icg.domain.domain import Export
from icg.domain.export_sanitizer import inject_scoring_scorecard, sanitize_markdown, strip_literal_stars
from icg.domain.scoring_index_docx import build_scoring_index_xml, index_row_plan
from icg.domain.export_service import technical_export_parts
from icg.infra.docx_style import build_docx


def _document_xml(data: bytes) -> str:
    with ZipFile(BytesIO(data)) as archive:
        return archive.read("word/document.xml").decode("utf-8")


def _deviation_workflow() -> dict:
    return {
        "technical_outline": {"headings": [
            {"level": 1, "number": "1", "title": "巡检服务", "task_id": "task_parent"},
            {"level": 2, "number": "1.1", "title": "巡检服务", "task_id": "task_1", "requirement_ids": ["r1"]},
        ]},
        "requirements": {
            "r1": {
                "id": "r1",
                "text": "★每月开展一次例行巡检并提交巡检报告",
                "technical_clause": True,
                "status": "confirmed",
                "response_origin": "model",
                "response": "每月巡检",
                "response_type": "deviate",
                "deviation_reason": "资料缺口",
            },
        },
        "response_tasks": {"task_1": {"task_id": "task_1", "requirement_ids": ["r1"]}},
        "technical_facts": {"commitment_ledger": {"entries": [
            {
                "commitment_key": "frequency.monthly",
                "frozen_value": "每月一次",
                "stance": "comply",
                "tier": "T1",
                "evidence_status": "ready",
                "source_requirement_ids": ["r1"],
            },
        ]}},
        "files": {},
    }


def _form() -> dict:
    return {
        "template_id": "form-deviation",
        "genre": "deviation_table",
        "title": "技术偏离表",
        "target_volume": "technical",
        "placement": "standalone_attachment",
        "columns": [
            {"raw_header": "序号", "semantic_role": "seq"},
            {"raw_header": "招标文件项目详细需求偏离说明表条款的序号及内容", "semantic_role": "tender_req"},
            {"raw_header": "投标响应详述", "semantic_role": "bid_response"},
            {"raw_header": "偏离说明", "semantic_role": "deviation_status"},
            {"raw_header": "投标文件对应章节号", "semantic_role": "section_page_ref"},
            {"raw_header": "备注", "semantic_role": "remark"},
        ],
        "fill_rules": {"comply_label": "无偏离", "exceed_label": "正偏离", "deviate_label": "负偏离"},
    }


def test_deviation_renderer_routes_columns_by_semantic_role_and_never_auto_negative_deviation():
    assert infer_column_semantic_role("招标文件项目详细需求偏离说明表条款的序号及内容") == "tender_req"
    assert infer_column_semantic_role("投标响应偏离情况") == "deviation_status"
    workflow = _deviation_workflow()
    content = "1.1 巡检服务\n每月对数据库开展一次例行巡检，输出巡检报告。"
    rows = deviation_table_rows(workflow, content, _form())

    assert len(rows) == 1
    seq, tender_req, response, status, section_ref, remark = rows[0]
    assert seq == "1"
    assert "每月开展一次例行巡检" in tender_req
    assert "偏离说明" not in tender_req  # 显式 tender_req 不被长表头里的“偏离说明”误导
    assert "巡检报告" in response
    assert "每月" in response and "一次" in response  # 正文已体现冻结频次，无须机械拼接承诺
    assert "承诺按" not in response
    assert status == "无偏离（资料缺口，须人工确认）"  # 核心条款绝不自动/直接填负偏离
    assert section_ref == "详见第 [[ref:task_1]] 节"
    assert "人工确认" in remark


def test_deviation_renderer_uses_fill_rule_labels_for_noncritical_manual_types():
    workflow = _deviation_workflow()
    workflow["requirements"]["r1"]["text"] = "每月开展一次例行巡检并提交巡检报告"
    workflow["requirements"]["r1"]["response_type"] = "exceed"
    form = _form()
    form["fill_rules"]["exceed_label"] = "优于"
    rows = deviation_table_rows(workflow, "1.1 巡检服务\n每月对数据库开展一次例行巡检，输出巡检报告。", form)
    assert rows[0][3] == "优于"
    markdown = render_deviation_table(workflow, "1.1 巡检服务\n每月对数据库开展一次例行巡检，输出巡检报告。", form)
    assert "[[ref:task_1]]" in markdown
    assert "招标文件项目详细需求偏离说明表条款的序号及内容" in markdown.splitlines()[1]
    section_body = render_deviation_section_markdown(workflow, "1.1 巡检服务\n每月对数据库开展一次例行巡检，输出巡检报告。", form)
    assert section_body.startswith("| ") and not section_body.startswith("##")


def test_technical_export_parts_replaces_mounted_deviation_section_and_keeps_single_attachment_track():
    workflow = _deviation_workflow()
    form = _form()
    form["placement"] = "inline_section"
    workflow["form_requirements"] = [form]
    workflow["technical_outline"]["headings"].append({
        "level": 1, "number": "2", "title": "技术偏离表", "task_id": "task_deviation",
        "rendering_genre": "deviation_table", "form_template_id": "form-deviation",
    })
    content = "\n".join([
        "1.1 巡检服务",
        "每月对数据库开展一次例行巡检，输出巡检报告。",
        "",
        "2 技术偏离表",
        "旧的自由正文绝不能保留。",
    ])
    parts = technical_export_parts(workflow, "服务方案", content)

    assert "旧的自由正文绝不能保留" not in parts["markdown"]
    assert "[[ref:task_1]]" in parts["markdown"]
    assert parts["markdown"].count("招标文件项目详细需求偏离说明表条款的序号及内容") == 1
    assert "[[ref:task_1]]" in parts["attachment"]
    assert "无偏离（资料缺口，须人工确认）" in parts["attachment"]


def _scoring_workflow() -> dict:
    return {"tender_digest": {"scoring": [
        {
            "id": "S-01", "item": "运维服务方案", "score": 20,
            "volume": "technical", "response_mode": "narrative",
            "sub_items": [
                {"id": "S-01.1", "sub_id": "1", "title": "巡检安排", "score": 10},
                {"id": "S-01.2", "sub_id": "2", "title": "应急响应", "score": 10},
            ],
        },
        {"id": "S-02", "item": "服务团队与业绩", "score": 15, "volume": "technical", "response_mode": "hybrid"},
        {"id": "S-03", "item": "企业资质", "score": 10, "volume": "business", "response_mode": "evidentiary"},
        {"id": "S-04", "item": "投标报价", "score": 30, "volume": "price", "response_mode": "evidentiary"},
    ]}}


def _scoring_outline() -> dict:
    return {"headings": [
        {"level": 1, "number": "1", "title": "运维服务方案", "scoring_item_id": "S-01"},
        {"level": 2, "number": "1.1", "title": "巡检安排", "scoring_item_id": "S-01.1", "task_id": "task_1"},
        {"level": 2, "number": "1.2", "title": "应急响应", "scoring_item_id": "S-01.2", "task_id": "task_2"},
        {"level": 1, "number": "2", "title": "服务团队与业绩", "scoring_item_id": "S-02", "task_id": "task_3"},
    ]}


def test_scoring_index_plan_maps_subitems_to_leaf_sections_and_routes_other_volumes():
    plan = index_row_plan(_scoring_workflow(), _scoring_outline())
    technical_rows = [row for row in plan if row["item"].startswith("运维服务方案")]
    assert [row["number"] for row in technical_rows] == ["1.1", "1.2"]
    assert [row["score"] for row in technical_rows] == ["10分", "10分"]
    assert all(row["title"] for row in technical_rows)
    hybrid = next(row for row in plan if row["item"] == "服务团队与业绩")
    assert hybrid["number"] == "2" and hybrid["response_mode"] == "hybrid"
    business = next(row for row in plan if row["item"] == "企业资质")
    price = next(row for row in plan if row["item"] == "投标报价")
    assert business["volume"] == "business" and not business["number"]
    assert price["volume"] == "price" and not price["number"]


def test_scoring_index_prefers_leaf_subitem_over_group_container():
    outline = {
        "headings": [
            {"level": 1, "number": "3", "title": "技术方案", "scoring_item_id": "S-01"},
            {"level": 2, "number": "3.1", "title": "性能保障", "scoring_item_id": "S-01.1", "task_id": "task_leaf"},
        ]
    }
    plan = index_row_plan(_scoring_workflow(), outline)
    assert plan[0]["number"] == "3.1"
    assert plan[0]["title"] == "性能保障"


def test_scoring_index_xml_contains_realtime_chapter_links_pageref_and_volume_guidance():
    xml = build_scoring_index_xml(_scoring_workflow(), _scoring_outline())
    assert "评标索引表" in xml
    assert 'w:hyperlink w:anchor="_Sec_1_1"' in xml
    assert 'w:hyperlink w:anchor="_Sec_1_2"' in xml
    assert 'w:hyperlink w:anchor="_Sec_2"' in xml
    assert xml.count("PAGEREF _Sec_") == 3
    assert "客观业绩/证书原件详见《商务分册》" in xml
    assert "详见《商务分册》资信及证明材料相关章节" in xml
    assert "详见《报价文件 / 开标一览表》" in xml


def test_build_docx_writes_section_bookmarks_anchor_hyperlinks_pageref_index_and_native_bold():
    content = "\n".join([
        "# 1 运维服务方案",
        "正文详见第 [[ref:task_1]] 节，**关键承诺**必须加粗。",
        "",
        "## 1.1 巡检安排",
        "| 事项 | 索引 |",
        "| --- | --- |",
        "| **巡检** | 详见第 [[ref:task_1]] 节 |",
    ])
    index_xml = build_scoring_index_xml(_scoring_workflow(), _scoring_outline())
    data = build_docx(
        Export("", "", 1, "", "", "technical.docx", "服务方案", content),
        scoring_index_xml=index_xml,
        section_refs={"task_1": "1.1", "task_2": "1.2", "task_3": "2"},
    )
    xml = _document_xml(data)

    assert 'w:name="_Sec_1"' in xml
    assert 'w:name="_Sec_1_1"' in xml
    assert "评标索引表" in xml
    assert xml.index("评标索引表") < xml.index('w:name="_Sec_1"')
    assert xml.count("PAGEREF _Sec_1_1") == 2  # 卷首索引页码列 + 偏离/索引式表格单元格动态页码
    assert 'w:hyperlink w:anchor="_Sec_1_1"' in xml
    assert "<w:b/>" in xml
    assert "[[ref:" not in xml
    assert "**" not in xml and "*" not in xml


def test_standalone_attachment_keeps_realtime_chapter_text_without_dangling_link_or_pageref():
    content = "\n".join([
        "## 技术偏离表",
        "| 事项 | 索引 |",
        "| --- | --- |",
        "| 巡检 | 详见第 [[ref:task_1]] 节 |",
    ])
    data = build_docx(
        Export("", "", 1, "", "", "deviation.docx", "技术偏离表", content),
        section_refs={"task_1": "1.1"},
    )
    xml = _document_xml(data)
    assert "详见第" in xml and "1.1" in xml
    assert 'w:hyperlink w:anchor="_Sec_1_1"' not in xml
    assert "PAGEREF _Sec_1_1" not in xml


def test_scoring_index_bypasses_legacy_scorecard_patch_and_star_strip_preserves_legal_bold():
    markdown = "# 8 评分对照\n\n原有正文"
    rules = [{"item": "巡检", "score": "10分", "rule": "每月一次加2分", "decision": "响应"}]
    assert inject_scoring_scorecard(markdown, rules, scoring_index_enabled=True) == markdown
    assert inject_scoring_scorecard(markdown, rules) != markdown

    assert strip_literal_stars("正文**核心短语**结束") == "正文**核心短语**结束"
    assert strip_literal_stars("**巡检执行：**\n内容。") == "**巡检执行：**\n内容。"
    assert strip_literal_stars("孤立 **核心短语 结束") == "孤立 核心短语 结束"
    assert strip_literal_stars("*伪标题*：正文") == "伪标题：正文"
    assert strip_literal_stars("孤立 * 星号") == "孤立  星号"
    assert strip_literal_stars("7*24小时与5*8小时") == "7*24小时与5*8小时"
    assert strip_literal_stars("查询：SELECT * FROM inspection_results") == "查询：SELECT * FROM inspection_results"
    assert strip_literal_stars("统计 select count(*) from inspection_results") == "统计 select count(*) from inspection_results"
    assert strip_literal_stars("清理 cat *.log 与 /var/log/*") == "清理 cat *.log 与 /var/log/*"
    assert strip_literal_stars("执行 ls * 查看文件") == "执行 ls * 查看文件"
    assert strip_literal_stars("清理 cat *.log 与孤立 * 星号") == "清理 cat *.log 与孤立  星号"


def test_scoring_index_aggregates_unscored_multi_leaf_parent_score_once():
    workflow = {"tender_digest": {"scoring": [
        {"id": "S-20", "item": "服务方案", "score": 20, "volume": "technical", "response_mode": "narrative"},
    ]}}
    outline = {"headings": [
        {"level": 2, "number": "1.1", "title": "巡检安排", "scoring_item_id": "S-20", "task_id": "task_1"},
        {"level": 2, "number": "1.2", "title": "应急响应", "scoring_item_id": "S-20", "task_id": "task_2"},
    ]}
    rows = [row for row in index_row_plan(workflow, outline) if row["item"] == "服务方案"]
    assert len(rows) == 1
    assert rows[0]["score"] == "20分"
    assert [heading["number"] for heading in rows[0]["headings"]] == ["1.1", "1.2"]

    xml = build_scoring_index_xml(workflow, outline)
    assert xml.count("20分") == 1
    assert 'w:hyperlink w:anchor="_Sec_1_1"' in xml
    assert 'w:hyperlink w:anchor="_Sec_1_2"' in xml
    assert xml.count("PAGEREF _Sec_1_1") == 1
    assert xml.count("PAGEREF _Sec_1_2") == 1


def test_confirmed_level4_heading_writes_section_bookmark_and_scoring_index_pageref_closes_loop():
    workflow = {"tender_digest": {"scoring": [
        {"id": "S-10", "item": "巡检细则", "score": 8, "volume": "technical", "response_mode": "narrative"},
    ]}}
    outline = {"headings": [
        {"level": 1, "number": "1", "title": "总体方案"},
        {"level": 2, "number": "1.1", "title": "巡检服务"},
        {"level": 3, "number": "1.1.1", "title": "巡检安排"},
        {"level": 4, "number": "1.1.1.1", "title": "巡检细则", "scoring_item_id": "S-10", "task_id": "task_deep"},
    ]}
    confirmed = ["1 总体方案", "1.1 巡检服务", "1.1.1 巡检安排", "1.1.1.1 巡检细则"]
    index_xml = build_scoring_index_xml(workflow, outline)
    assert 'w:hyperlink w:anchor="_Sec_1_1_1_1"' in index_xml
    assert "PAGEREF _Sec_1_1_1_1" in index_xml
    unavailable_xml = build_scoring_index_xml(workflow, outline, available_anchors=set())
    assert "_Sec_1_1_1_1" not in unavailable_xml

    content = "\n".join([
        "# 1 总体方案",
        "正文。",
        "## 1.1 巡检服务",
        "正文。",
        "### 1.1.1 巡检安排",
        "正文。",
        "#### 1.1.1.1 巡检细则",
        "正文。",
    ])
    data = build_docx(
        Export("", "", 1, "", "", "technical.docx", "服务方案", content),
        scoring_index_xml=index_xml,
        confirmed_headings=confirmed,
    )
    xml = _document_xml(data)
    assert xml.count('w:name="_Sec_1_1_1_1"') == 1
    assert 'w:hyperlink w:anchor="_Sec_1_1_1_1"' in xml
    assert "PAGEREF _Sec_1_1_1_1" in xml
    assert r' TOC \o "1-3" ' in xml
    assert 'w:pStyle w:val="TOC4"' not in xml


def _five_column_form(status_header="偏离说明", *, scope_mode="all") -> dict:
    return {
        "template_id": "legacy-five-column",
        "genre": "deviation_table",
        "title": "技术偏离表",
        "target_volume": "technical",
        "columns": [
            {"raw_header": "序号"},
            {"raw_header": "招标条款"},
            {"raw_header": "投标响应简述"},
            {"raw_header": status_header},
            {"raw_header": "投标文件对应章节号"},
        ],
        "fill_rules": {"scope_mode": scope_mode},
    }


def test_five_column_deviation_explanation_merges_status_and_reason_without_remark_column():
    workflow = _deviation_workflow()
    row = workflow["requirements"]["r1"]
    row["text"] = "故障响应时间不超过30分钟"
    row["response_type"] = "exceed"
    row["deviation_reason"] = "15分钟响应优于30分钟"
    content = "1.1 巡检服务\n我方承诺故障响应时间不超过15分钟。"

    rows = deviation_table_rows(workflow, content, _five_column_form())
    assert rows[0][3] == "正偏离：[待商务确认：偏离说明依据]"
    assert row["deviation_reason"] == "15分钟响应优于30分钟"  # Original review evidence retained.
    row["deviation_reason"] = "响应过程中增加人工复核节点"
    rows = deviation_table_rows(workflow, content, _five_column_form())
    assert rows[0][3] == "正偏离：响应过程中增加人工复核节点"

    rows = deviation_table_rows(workflow, content, _five_column_form("偏离情况"))
    assert rows[0][3] == "正偏离"


def test_deviations_only_filters_after_effective_response_type_projection():
    workflow = {
        "technical_outline": {"headings": [
            {"level": 2, "number": "1.1", "title": "应急响应", "task_id": "task_1", "requirement_ids": ["r1", "r2"]},
        ]},
        "requirements": {
            "r1": {"id": "r1", "text": "故障响应时间不超过30分钟", "technical_clause": True, "status": "confirmed"},
            "r2": {"id": "r2", "text": "每月提交巡检报告", "technical_clause": True, "status": "confirmed"},
        },
        "response_tasks": {"task_1": {"task_id": "task_1", "requirement_ids": ["r1", "r2"]}},
        "technical_facts": {},
        "files": {},
    }
    content = "1.1 应急响应\n我方承诺故障响应时间不超过15分钟，并每月提交巡检报告。"
    rows = deviation_table_rows(workflow, content, _five_column_form(scope_mode="deviations_only"))

    assert len(rows) == 1
    assert rows[0][1] == "故障响应时间不超过30分钟"
    assert rows[0][3] == "正偏离"
    assert rows[0][0] == "1"


def test_sanitized_sql_wildcard_survives_into_exported_word_xml():
    content = sanitize_markdown("# 1 总体方案\n查询巡检结果：SELECT * FROM inspection_results。")
    data = build_docx(Export("", "", 1, "", "", "technical.docx", "服务方案", content))
    xml = _document_xml(data)
    assert "SELECT * FROM inspection_results" in xml
    assert xml.count("*") == 1
