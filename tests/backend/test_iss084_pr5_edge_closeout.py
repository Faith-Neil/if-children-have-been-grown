# 为什么有这个文件：锁定 ISSUE-084 PR-5 封板的 16 项跨卡后端边界回归。
# 它解决什么问题：防止废止文件回灌、评分镜像被权重汇总表误启、备注列污染子项、
# 形式模板合并串扰、偏离表重复导出，以及导出净化误删用户正文等封板缺陷回潮。

from __future__ import annotations

import copy
import json
from io import BytesIO
from xml.etree import ElementTree
from zipfile import ZipFile

from docx import Document

from icg.domain.domain import Export
from icg.domain.evidence_gate import EvidenceMaterials, certification_hits
from icg.domain.export_sanitizer import sanitize_markdown
from icg.domain.form_template_extract import (
    detect_letter_structure,
    extract_form_requirements,
    store_file_form_items,
)
from icg.domain.parsing import LocalTextParser
from icg.domain.scoring_mirror_outline import build_scoring_mirror_tree, select_outline_mode
from icg.domain.scoring_table import ScoringRow, build_scoring_five_pack, parse_scoring_tables
from icg.domain.technical_blueprint import build_document_blueprint
from icg.domain.technical_clause_extract import apply_technical_extract
from icg.domain.technical_digest import build_digest, recover_scoring_table_rows
from icg.domain.technical_section_prompt import build_section_prompt
from icg.domain.technical_volume import _inline_table_already_rendered
from icg.infra.docx_style import build_docx
from test_reference_flow import client, login  # noqa: F401


class _NullLocalModel:
    is_real_model = True
    is_local = True
    base_url = ""

    def suggest(self, _system, _user, profile=None):
        raise AssertionError("评分镜像确定性路径不应调用模型")


def _requirement(rid: str, text: str, **extra) -> dict:
    row = {
        "id": rid,
        "text": text,
        "technical_clause": True,
        "status": "pending",
        "section_kind": "spec",
        "source": {"page": 1, "quote": text, "file_id": "f1"},
        "category": "技术要求",
        "volume": "technical",
        "response": "",
        "reason": "",
        "evidence_ids": [],
        "references": [],
        "reference_status": "none",
    }
    row.update(extra)
    return row


def _scoring_requirement(rid: str, item: str, score: float, criteria: str, **extra) -> dict:
    return _requirement(
        rid,
        item,
        section_kind="scoring",
        score_item=item,
        score=score,
        criteria=criteria,
        volume="technical",
        scoring_volume="technical",
        response_mode="narrative",
        **extra,
    )


def test_outline_refresh_carries_form_requirements_mode_preference_and_writes_mode(client):  # noqa: F811
    """封板 1：生产主路径锁外刷新必须携带形式库与目录模式偏好，写回模式字段。"""
    headers = login(client, "alpha-manager")
    created = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "合成评分镜像刷新验证", "volume_mode": "technical_only"},
    )
    assert created.status_code == 200, created.text
    project_id = created.json()["id"]
    service = client.app.state.service

    def change(state):
        workflow = state.workflows.setdefault(project_id, {
            "requirements": {}, "facts": {}, "conflicts": {}, "files": {}, "chapter_order": [], "candidates": {},
            "exports": {}, "jobs": {}, "checks": {}, "parse_confirmed": True, "plan_confirmed": False,
        })
        workflow["requirements"] = {
            "r1": _scoring_requirement("r1", "巡检服务方案", 10, "巡检频次、响应时限与验收记录完整。"),
            "r2": _scoring_requirement("r2", "应急保障方案", 8, "应急流程、到场时限与升级机制完整。"),
        }
        workflow["files"] = {
            "f1": {"id": "f1", "filename": "合成招标文件.pdf", "sha256": "seed", "file_role": "tender", "pages": [],
                   "size": 1, "media_type": "application/pdf", "status": "parsed", "page_count": 0,
                   "pagination": "none", "warnings": [], "download_url": "/api/v1/files/f1"},
        }
        workflow["technical_sidecars"] = {"rejection_lines": [], "format_lines": []}
        workflow["outline_mode_preference"] = "scoring_mirror"
        workflow["form_requirements"] = [{
            "template_id": "form-commit", "genre": "commitment_letter", "title": "服务承诺函",
            "target_volume": "technical", "placement": "inline_section",
            "_linked_scoring_keys": ["巡检服务方案"],
            "body_mandates": ["服务期内持续响应"], "closing_phrase": "特此承诺。",
        }]

    service.repository.transaction(change)
    token = headers["Authorization"].split(" ", 1)[1]
    from icg.domain.workflow_orchestrator import WorkflowService

    orchestrator = WorkflowService(service, LocalTextParser())
    orchestrator._refresh_technical_outline_unlocked(service.authenticate(token), project_id, _NullLocalModel())

    workflow = service.repository.read().workflows[project_id]
    outline = workflow.get("technical_outline") or {}
    assert outline.get("outline_mode") == "scoring_mirror"
    assert workflow.get("outline_mode") == "scoring_mirror"
    assert "outline_mode_reason" in outline
    genres = {item.get("rendering_genre") for item in outline.get("headings") or []}
    assert "commitment_letter" in genres, "形式库未随锁外草稿透传时，承诺函体裁节会被刷新冲掉"


def test_superseded_file_rows_and_pages_never_reenter_digest_or_mode():
    """封板 2：废止招标文件里的评分行与原文页不得重新进入 digest 或左右模式选择。"""
    old_table = """评标办法
| 评审因素 | 评分标准 | 分值 |
| --- | --- | --- |
| 旧版巡检方案 | 方案完整、职责清晰 | 10 |
| 旧版应急方案 | 响应流程完整 | 8 |
"""
    workflow = {
        "requirements": {
            "r-old": _scoring_requirement(
                "r-old", "旧版巡检方案", 10, "方案完整、职责清晰。",
                source={"page": 1, "quote": "旧版巡检方案", "file_id": "old"},
            ),
        },
        "files": {
            "old": {"file_role": "tender", "superseded_by": "new", "pages": [{"text": old_table, "page": 1}]},
            "new": {"file_role": "tender", "pages": [{"text": "评标办法\n本次招标不设置细分评分表。", "page": 1}]},
        },
    }
    assert recover_scoring_table_rows(workflow) == []
    digest = build_digest(workflow)
    assert not digest.get("scoring")
    selected = select_outline_mode(workflow)
    assert selected["outline_mode"] == "topic"

    active = copy.deepcopy(workflow)
    active["files"]["old"].pop("superseded_by")
    active_digest = build_digest(active)
    assert {item.get("item") for item in active_digest.get("scoring") or []} >= {"旧版巡检方案", "旧版应急方案"}


def test_digest_mirror_blueprint_and_l2_prompt_carry_five_pack():
    """封板 3：T01 五件套必须经 digest → 镜像大纲 → 蓝图 → L2 Prompt 全链路贯通。"""
    workflow = {
        "requirements": {
            "r1": _scoring_requirement(
                "r1", "巡检服务方案", 10, "巡检频次、响应时限与验收记录完整。",
                required_phrases=["巡检频次", "响应时限"],
                grading_rubric={"excellent": "频次、时限与验收证据完整"},
                sub_items=[
                    {"id": "S-01-1", "title": "巡检安排", "score": 5},
                    {"id": "S-01-2", "title": "应急响应", "score": 5},
                ],
            ),
            "r2": _scoring_requirement("r2", "培训转移方案", 8, "培训对象、频次与材料完整。"),
        },
        "files": {},
    }
    digest = build_digest(workflow)
    first = next(item for item in digest["scoring"] if item["item"] == "巡检服务方案")
    assert first["sub_items"] and first["required_phrases"] == ["巡检频次", "响应时限"]
    assert first["grading_rubric"]["excellent"]

    plan = build_scoring_mirror_tree(workflow, digest, model=None)
    leaves = [item for item in plan["headings"] if item.get("task_id")]
    tasks = {task["task_id"]: task for task in plan["tasks"]}
    document = build_document_blueprint(leaves, workflow["requirements"], tasks, total_words=6000, workflow=workflow)
    leaf = next(item for item in leaves if item.get("scoring_item_id") == "S-01-1")
    entry = document["sections"][leaf["task_id"]]
    assert entry["required_phrases"] == ["巡检安排"]
    assert entry["grading_rubric"]["excellent"] == "频次、时限与验收证据完整"

    prompt, _audit = build_section_prompt(
        leaf["title"], rows=list(workflow["requirements"].values()), task=tasks[leaf["task_id"]],
        fact_sheet={}, entry=entry,
    )
    assert "【评分目视锚点】" in prompt
    assert "巡检安排" in prompt
    assert "频次、时限与验收证据完整" in prompt


def test_weight_only_summary_table_does_not_trigger_scoring_mirror():
    """封板 4：`评分因素 | 权重` 纯汇总表没有评审细则，不生成评分行、不误启镜像。"""
    page = """评标办法
| 评分因素 | 权重 |
| --- | --- |
| 技术部分 | 60 |
| 商务部分 | 10 |
| 价格部分 | 30 |
"""
    rows, _audit = parse_scoring_tables([page])
    assert rows == []
    workflow = {"requirements": {}, "files": {"f1": {"file_role": "tender", "pages": [{"text": page, "page": 1}]}}}
    digest = build_digest(workflow)
    assert not digest.get("scoring")
    selected = select_outline_mode(workflow)
    assert selected["outline_mode"] == "topic"
    assert selected["detailed_scoring"] is False


def test_nested_deviation_table_uses_confirmed_outline_boundaries():
    """封板 5：节内模型写出的未入目录 `## 技术偏离表` 不得截断扫描造成重复导出。"""
    outline = {"headings": [
        {"number": "1.1", "title": "核心服务方案"},
        {"number": "1.2", "title": "《技术偏离表》"},
        {"number": "1.3", "title": "后续安排"},
    ]}
    content = """1.1 核心服务方案
每月巡检并留存记录。

1.2 《技术偏离表》
## 技术偏离表
| 序号 | 招标要求 | 投标响应 | 偏离情况 |
| --- | --- | --- | --- |
| 1 | 每月巡检 | 每月巡检 | 无偏离 |

1.3 后续安排
"""
    sample = {"title": "技术偏离表", "headers": ["序号", "招标要求", "投标响应", "偏离情况"]}
    assert _inline_table_already_rendered(sample, content, outline) is True
    assert _inline_table_already_rendered(sample, content, {}) is False


def test_docx_scoring_table_trailing_blank_remark_keeps_score_row():
    """封板 6：Word 表格尾部空备注保留列位，裸数字分值不再左移丢失。"""
    document = Document()
    document.add_paragraph("评标办法")
    table = document.add_table(rows=2, cols=4)
    for cell, value in zip(table.rows[0].cells, ["评审因素", "评分标准", "分值", "备注"]):
        cell.text = value
    for cell, value in zip(table.rows[1].cells, ["巡检服务方案", "方案完整、职责清晰", "10", ""]):
        cell.text = value
    buffer = BytesIO()
    document.save(buffer)

    parsed = LocalTextParser().parse("合成评分表.docx", buffer.getvalue())
    assert "巡检服务方案 | 方案完整、职责清晰 | 10 | " in parsed.pages[0]
    rows, _audit = parse_scoring_tables(parsed.pages)
    assert len(rows) == 1
    assert rows[0].item == "巡检服务方案"
    assert rows[0].score == 10


def test_remarks_numbered_instructions_do_not_create_fake_subitems():
    """封板 7：备注列编号清单只供形式约束提取，不污染评分子项层级。"""
    row = ScoringRow(
        item="服务承诺", score=5.0, criteria="服务方案完整，响应及时。", category="技术部分",
        page=1, quote="", remarks="（一）提交签字版承诺函；（二）附公章",
    )
    build_scoring_five_pack(row)
    assert row.sub_items == []
    assert not any("承诺函" in str(sub) or "公章" in str(sub) for sub in row.sub_items)
    assert any(item.get("kind") == "commitment_letter" for item in row.remarks_constraints)
    assert any(item.get("kind") == "seal" for item in row.remarks_constraints)
    assert "commitment_letter" in row.evidence_format


def test_commitment_letter_mentioning_authorization_document_survives():
    """封板 8：承诺函正文提及原厂授权书只是佐证材料，不得误判为行政授权书。"""
    letter = """交付承诺函
致：采购人
我方承诺中标后三十日内完成交付，并提供原厂授权书作为供货来源证明。
特此承诺。
投标人（盖章）：法定代表人签字：日期
"""
    structure = detect_letter_structure(letter)
    assert structure["is_letter"] is True
    assert structure["delegation_letter"] is False


def _form_item(template_id: str, scope_mode: str, linked: list[str]) -> dict:
    return {
        "template_id": template_id,
        "genre": "deviation_table",
        "title": "规格点对点应答表",
        "target_volume": "technical",
        "placement": "inline_section",
        "fill_rules": {"scope_mode": scope_mode},
        "columns": [],
        "_linked_scoring_keys": list(linked),
        "source_ref": {"file_id": "", "page": 1, "quote": ""},
    }


def test_form_library_merge_deep_copies_file_buckets():
    """封板 9：活跃形式库合并不得回写逐文件桶，旧版 deviations_only 不污染新版。"""
    workflow = {"files": {"old": {"file_role": "tender"}, "new": {"file_role": "tender"}}}
    old_item = _form_item("form-shared", "deviations_only", [])
    new_item = _form_item("form-shared", "all", [])
    store_file_form_items(workflow, "old", [old_item])
    store_file_form_items(workflow, "new", [new_item])

    active = next(item for item in workflow["form_requirements"] if item["template_id"] == "form-shared")
    assert active is not workflow["form_requirement_files"]["new"][0]
    active["fill_rules"]["scope_mode"] = "mutated-active-view"
    assert workflow["form_requirement_files"]["new"][0]["fill_rules"]["scope_mode"] == "all"
    assert workflow["form_requirement_files"]["old"][0]["fill_rules"]["scope_mode"] == "deviations_only"


def test_scoring_fallback_skip_requires_verified_technical_scoring():
    """封板 10：商务/价格评分项即使再像评分，也不得顶替技术评分定向兜底。"""
    from icg.domain.scoring_table import has_verified_technical_scoring
    from icg.domain.technical_model_extract import extract_with_model

    class FakeModel:
        is_real_model = True
        is_local = True
        base_url = ""

        def suggest(self, _system, _user, profile=None):
            return json.dumps({"scoring": [{
                "item": "付款进度安排", "score": 10, "criteria": "安排合理、流程完整", "category": "商务部分",
                "points": [], "quote": "付款进度安排（10分） 安排合理、流程完整", "page": 1,
            }]}, ensure_ascii=False)

    page = "评标办法\n付款进度安排（10分） 安排合理、流程完整\n"
    payload = extract_with_model([page], FakeModel())
    assert payload["scoring_count"] >= 1
    assert payload.get("technical_scoring_count", 0) == 0
    assert has_verified_technical_scoring([], payload) is False
    assert has_verified_technical_scoring([], {"technical_scoring_count": 1}) is True


def test_fallback_merge_dedupes_by_volume_and_name():
    """封板 11：同名评分按 `(volume, name)` 去重，商务行不得吞掉技术兜底行。"""
    page = """评标办法
| 评审因素 | 评分标准 | 分值 |
| --- | --- | --- |
| 企业资质 | 提供有效证明 | 10 |
技术部分（5分）
企业资质（5分）
技术服务能力佐证完整
"""
    workflow = {"requirements": {}, "files": {"f1": {"file_role": "tender", "pages": [{"text": page, "page": 1}]}}}
    apply_technical_extract(
        workflow, "f1", [page], set(), model=None,
        scoring_fallback={"items": [{
            "item": "企业资质", "score": 5, "criteria": "技术服务能力佐证完整",
            "quote": "企业资质（5分）", "page": 1, "volume": "technical",
        }]},
    )
    rows = [row for row in workflow["requirements"].values() if row.get("score_item") == "企业资质"]
    assert len(rows) == 2
    assert {row.get("scoring_volume") for row in rows} == {"business", "technical"}
    assert {row.get("score") for row in rows} == {5, 10}
    assert any(source.get("extract_source") == "scoring_llm_fallback"
               for row in rows for source in row.get("sources") or [])


def test_shared_template_merge_unions_scoring_links():
    """封板 12：跨有效文件共享同模板时 `_linked_scoring_keys` 取并集并统一派生 S 编号。"""
    workflow = {
        "files": {"f1": {"file_role": "tender"}, "f2": {"file_role": "tender"}},
        "tender_digest": {"scoring": [
            {"id": "S-01", "item": "巡检服务方案"},
            {"id": "S-02", "item": "应急保障方案"},
        ]},
    }
    store_file_form_items(workflow, "f1", [_form_item("form-shared", "all", ["巡检服务方案"])])
    store_file_form_items(workflow, "f2", [_form_item("form-shared", "all", ["应急保障方案"])])

    active = next(item for item in workflow["form_requirements"] if item["template_id"] == "form-shared")
    assert set(active.get("_linked_scoring_keys") or []) == {"巡检服务方案", "应急保障方案"}
    assert set(active.get("linked_scoring_ids") or []) == {"S-01", "S-02"}
    assert workflow["form_requirement_files"]["f1"][0]["_linked_scoring_keys"] == ["巡检服务方案"]
    assert workflow["form_requirement_files"]["f2"][0]["_linked_scoring_keys"] == ["应急保障方案"]


def test_adjacent_letters_do_not_create_ghost_third_template():
    """封板 13：相邻两封真实信函不得被整块回退拼出幽灵第三模板。"""
    page = """投标文件格式

交付承诺函
致：采购人
我方承诺中标后三十日内完成交付并验收合格。
特此承诺。
投标人（盖章）：法定代表人签字：日期

服务承诺函
致：采购人
我方承诺服务期内持续响应并及时处理故障。
特此承诺。
投标人（盖章）：法定代表人签字：日期
"""
    result = extract_form_requirements([page], "f-letters")
    letters = [item for item in result["items"] if item["genre"] == "commitment_letter"]
    titles = [str(item.get("title") or "") for item in letters]
    assert len(letters) == 2
    assert any("交付承诺函" in title for title in titles)
    assert any("服务承诺函" in title for title in titles)


def test_export_sanitizer_preserves_need_check_as_user_verb():
    """封板 14：用户正文中的动词「需要核对」保留，独立/括注内部标记仍清除。"""
    body = "验收人员需要核对授权书原件。"
    assert sanitize_markdown(body) == body
    assert sanitize_markdown("需要核对") == ""
    assert sanitize_markdown("（需要核对）") == ""


def _docx_paragraph_styles(data: bytes) -> dict[str, str]:
    namespace = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    with ZipFile(BytesIO(data)) as archive:
        root = ElementTree.fromstring(archive.read("word/document.xml"))
    styles: dict[str, str] = {}
    for paragraph in root.findall(".//w:p", namespace):
        text = "".join(node.text or "" for node in paragraph.findall(".//w:t", namespace)).strip()
        style = paragraph.find("./w:pPr/w:pStyle", namespace)
        if text and style is not None:
            styles[text] = style.attrib.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}val", "")
    return styles


def test_business_unnumbered_headings_survive_as_native_word_headings():
    """封板 15：商务章用户显式无编号 `##`/`###` 标题进入 Word 目录，内部引用仍清除。"""
    body = "## 企业资质\n[证:abc123] 已附有效证明。\n### 授权文件\n授权材料已装订。"
    sanitized = sanitize_markdown(body, preserve_unnumbered_headings=True)
    assert "## 企业资质" in sanitized
    assert "### 授权文件" in sanitized
    assert "[证:" not in sanitized

    content = "# 商务响应\n" + sanitized
    data = build_docx(Export("", "", 1, "", "", "business.docx", "商务响应", content))
    styles = _docx_paragraph_styles(data)
    assert styles.get("企业资质") == "Heading2"
    assert styles.get("授权文件") == "Heading3"


def test_certification_prepositional_holder_and_partner_attribution():
    """封板 16：介词开头的租户全称持证放行，合作方持证仍严格拦截。"""
    item = {
        "id": "own-cert", "source_tier": "own", "holder": "甲辰科技有限公司",
        "text": "甲辰科技有限公司持有ISO27001认证。",
    }
    materials = EvidenceMaterials(item["text"], [item])
    assert certification_hits("由甲辰科技有限公司持有ISO27001认证。", materials=materials) == []
    assert certification_hits("甲辰科技有限公司持有ISO27001认证。", materials=materials) == []
    assert certification_hits("甲辰科技有限公司的合作方乙方有限公司持有ISO27001认证。", materials=materials)
