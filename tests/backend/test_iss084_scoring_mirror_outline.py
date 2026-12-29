# 为什么有这个文件：锁定 ISSUE-084 PR-2 评分镜像大纲、优雅回退、形式体裁挂载与旧前端元数据继承契约。
import sys
from types import SimpleNamespace

sys.path.insert(0, __file__.replace("tests\backend\test_iss084_scoring_mirror_outline.py", "backend\bid-core").replace("tests/backend/test_iss084_scoring_mirror_outline.py", "backend/bid-core"))

from icg.domain.scoring_mirror_outline import (
    MANUAL_TOPIC_REASON,
    TOPIC_FALLBACK_REASON,
    build_scoring_mirror_tree,
    select_outline_mode,
)
from icg.domain.technical_outline import replace_outline
from icg.domain.technical_volume import find_samples


def _requirements() -> dict:
    return {
        "r1": {"id": "r1", "technical_clause": True, "section_kind": "scoring", "status": "pending", "score_item": "运维服务方案", "score": 5, "text": "每月巡检并出具记录", "extracted_summary": "每月巡检并出具记录"},
        "r2": {"id": "r2", "technical_clause": True, "section_kind": "scoring", "status": "pending", "score_item": "运维服务方案", "score": 5, "text": "故障应急响应与恢复", "extracted_summary": "故障应急响应与恢复"},
        "r3": {"id": "r3", "technical_clause": True, "section_kind": "scoring", "status": "pending", "score_item": "培训转移方案", "score": 8, "text": "提供操作培训与知识转移", "extracted_summary": "提供操作培训与知识转移"},
        "rT": {"id": "rT", "technical_clause": True, "section_kind": "tech", "status": "pending", "text": "巡检记录按月归档备查", "extracted_summary": "巡检记录按月归档备查"},
    }


def _digest() -> dict:
    return {
        "scoring": [
            {
                "id": "S-01", "item": "1、运维服务方案（10分）", "score": 10,
                "volume": "technical", "response_mode": "narrative",
                "required_phrases": ["巡检频次", "响应时限"],
                "grading_rubric": {"excellent": "频次、时限与验收证据完整"},
                "sub_items": [
                    {"id": "S-01-1", "title": "巡检安排", "score": 5},
                    {"id": "S-01-2", "title": "应急保障", "score": 5},
                ],
                "points": [
                    {"id": "S-01-1", "text": "每月巡检并出具记录", "requirement_id": "r1"},
                    {"id": "S-01-2", "text": "故障应急响应与恢复", "requirement_id": "r2"},
                ],
            },
            {
                "id": "S-02", "item": "培训转移方案（8分）", "score": 8,
                "volume": "technical", "response_mode": "hybrid",
                "required_phrases": ["培训频次"],
                "grading_rubric": {"excellent": "培训对象、频次与材料完整"},
                "points": [{"id": "S-02-1", "text": "提供操作培训与知识转移", "requirement_id": "r3"}],
            },
            {
                "id": "S-90", "item": "价格分", "score": 30,
                "volume": "price", "response_mode": "narrative", "points": [],
            },
        ],
        "tech": [{"id": "T-01", "text": "巡检记录按月归档备查", "requirement_id": "rT"}],
        "rejection": [],
    }


def _forms() -> list[dict]:
    return [
        {
            "template_id": "form-commit", "genre": "commitment_letter", "title": "服务承诺函",
            "target_volume": "technical", "placement": "inline_section", "_linked_scoring_keys": ["运维服务方案"],
            "body_mandates": ["服务期内持续响应"], "closing_phrase": "特此承诺。",
        },
        {
            "template_id": "form-deviation", "genre": "deviation_table", "title": "技术偏离表",
            "target_volume": "technical", "placement": "inline_section",
            "columns": [{"raw_header": "招标要求"}, {"raw_header": "投标响应"}, {"raw_header": "偏离"}],
        },
        {
            "template_id": "form-business", "genre": "commitment_letter", "title": "商务承诺函",
            "target_volume": "business", "placement": "business_volume",
        },
    ]


def test_select_outline_mode_mirror_and_graceful_topic_fallback():
    workflow = {"requirements": _requirements(), "files": {}, "tender_digest": _digest()}
    selected = select_outline_mode(workflow)
    assert selected["outline_mode"] == "scoring_mirror"
    assert selected["outline_mode_reason"] == ""
    assert [item["id"] for item in selected["tech_scoring"]] == ["S-01", "S-02"]

    manual = select_outline_mode(workflow, "topic")
    assert manual["outline_mode"] == "topic" and manual["outline_mode_reason"] == MANUAL_TOPIC_REASON

    single = dict(_digest())
    single["scoring"] = [dict(_digest()["scoring"][1], sub_items=[])]
    legacy = {"requirements": _requirements(), "files": {}, "tender_digest": single}
    fallback = select_outline_mode(legacy)
    assert fallback["outline_mode"] == "topic"
    assert fallback["outline_mode_reason"] == TOPIC_FALLBACK_REASON


def test_scoring_mirror_tree_preserves_scoring_order_genre_mounts_and_leaf_invariant():
    workflow = {"requirements": _requirements(), "files": {}, "form_requirements": _forms()}
    plan = build_scoring_mirror_tree(workflow, _digest(), model=None)
    headings = plan["headings"]
    titles = [(item["number"], item["title"]) for item in headings]

    assert titles[0] == ("1", "运维服务方案")
    assert titles[1] == ("1.1", "巡检安排")
    assert titles[2] == ("1.2", "应急保障")
    assert titles[3][1] == "《服务承诺函》"
    assert titles[4] == ("2", "培训转移方案")
    assert titles[5] == ("2.1", "培训转移方案实施安排")
    assert titles[-1][1] == "《技术偏离表》"
    assert "商务承诺函" not in [item["title"] for item in headings]

    by_title = {item["title"]: item for item in headings}
    assert by_title["巡检安排"]["scoring_item_id"] == "S-01-1"
    assert by_title["巡检安排"]["rendering_genre"] == "narrative"
    assert by_title["巡检安排"]["required_phrases"] == ["巡检安排"]
    assert by_title["应急保障"]["required_phrases"] == ["应急保障"]
    assert by_title["《服务承诺函》"]["rendering_genre"] == "commitment_letter"
    assert by_title["《服务承诺函》"]["form_template_id"] == "form-commit"
    assert by_title["《服务承诺函》"]["scoring_item_id"] == "S-01"
    assert by_title["《技术偏离表》"]["rendering_genre"] == "deviation_table"
    assert by_title["《技术偏离表》"]["form_template_id"] == "form-deviation"

    for index, item in enumerate(headings):
        is_leaf = index + 1 >= len(headings) or headings[index + 1]["level"] <= item["level"]
        if not is_leaf:
            assert not item.get("task_id") and not item.get("requirement_ids")
        elif item.get("rendering_genre") in ("commitment_letter", "deviation_table"):
            assert item.get("task_id")

    mounted = {rid for item in headings for rid in (item.get("requirement_ids") or [])}
    assert {"r1", "r2", "r3", "rT"} <= mounted
    assert any(item.get("rid") == "rT" for item in plan["validation"].get("auto_mounted") or [])
    checklist = workflow.get("form_compliance_checklist") or []
    assert any(item.get("template_id") == "form-business" for item in checklist)


def test_replace_outline_inherits_genre_metadata_by_task_or_title_and_preserves_body():
    previous_heading = {
        "level": 2, "number": "1.1", "title": "巡检安排", "task_id": "task-old",
        "requirement_id": "r1", "requirement_ids": ["r1"],
        "rendering_genre": "narrative", "scoring_item_id": "S-01-1", "score_weight": 25.0,
        "required_phrases": ["巡检频次"], "grading_rubric": {"excellent": "频次明确"},
        "word_budget": {"min_words": 800, "target_words": 1000, "max_words": 1150},
    }
    chapter = SimpleNamespace(
        id="chapter-1",
        title="服务方案",
        content="1 运维服务方案\n\n1.1 巡检安排\n巡检频次按每月执行，旧正文必须保留。\n",
    )
    state = SimpleNamespace(chapters={"chapter-1": chapter})
    workflow = {
        "requirements": {"r1": {"id": "r1", "technical_clause": True, "status": "pending", "text": "每月巡检"}},
        "technical_outline": {"chapter_id": "chapter-1", "headings": [dict(previous_heading)], "text": "1.1 巡检安排\n"},
        "response_tasks": {"task-old": {"task_id": "task-old", "requirement_ids": ["r1"], "response_points": ["每月巡检"]}},
    }

    # 旧前端连 task_id 都可能缺失时，后端按标题兜底继承，不能把体裁与评分元数据洗空。
    chapter = replace_outline(state, "p", workflow, [{"level": 1, "title": "巡检安排", "requirement_ids": ["r1"]}])
    saved = workflow["technical_outline"]["headings"][0]
    assert saved["rendering_genre"] == "narrative"
    assert saved["scoring_item_id"] == "S-01-1"
    assert saved["required_phrases"] == ["巡检频次"]
    assert saved["word_budget"]["target_words"] == 1000
    task = next(iter(workflow["response_tasks"].values()))
    assert task["scoring_item_id"] == "S-01-1"
    assert "旧正文必须保留" in chapter.content

    replace_outline(state, "p", workflow, [
        {"level": 1, "title": "巡检安排", "requirement_ids": ["r1"]},
        {"level": 1, "title": "服务承诺函", "rendering_genre": "commitment_letter"},
    ])
    assert not any("空任务" in issue for issue in workflow["plan_validation"]["issues"])

    replace_outline(state, "p", workflow, [{"level": 1, "title": "巡检安排", "requirement_ids": ["r1"], "scoring_item_id": None}])
    cleared = workflow["technical_outline"]["headings"][0]
    assert "scoring_item_id" not in cleared
    assert cleared["rendering_genre"] == "narrative"


def test_workspace_outline_payload_exposes_mode_and_reason(monkeypatch):
    from icg.domain.technical_outline import workspace_fields

    state = SimpleNamespace(
        projects={"p1": SimpleNamespace(company_id="alpha")},
        chapters={},
        service_stores={"kb_index": {}},
    )
    workflow = {
        "technical_outline": {
            "chapter_id": "c1", "title": "服务方案", "headings": [],
            "outline_mode": "scoring_mirror", "outline_mode_reason": "",
        },
        "outline_mode": "scoring_mirror",
        "outline_mode_reason": "",
        "plan_confirmed": True,
        "parse_confirmed": True,
        "requirements": {},
    }
    monkeypatch.setattr("icg.domain.technical_sources.technical_only", lambda *args, **kwargs: True)
    state.workflows = {"p1": workflow}
    fields = workspace_fields(state, "p1", workflow)
    assert fields["technical_outline"]["outline_mode"] == "scoring_mirror"
    assert fields["technical_outline"]["outline_mode_reason"] == ""


def test_find_samples_prefers_structured_form_requirements_as_compat_wrapper():
    workflow = {
        "files": {},
        "form_requirements": [{
            "template_id": "form-deviation", "genre": "deviation_table", "title": "技术偏离表",
            "target_volume": "technical", "placement": "standalone_attachment",
            "fill_rules": {"scope_mode": "deviations_only"},
            "columns": [{"raw_header": "序号"}, {"raw_header": "招标要求"}, {"raw_header": "投标响应"}],
        }],
    }
    samples = find_samples(workflow)
    assert len(samples) == 1
    assert samples[0]["template_id"] == "form-deviation"
    assert samples[0]["headers"] == ["序号", "招标要求", "投标响应"]
    assert samples[0]["mode"] == "deviations"
    assert samples[0]["attachment"] is True


def test_raw_scoring_sub_ids_are_namespaced_to_parent_scoring_item():
    digest = _digest()
    digest["scoring"][0]["sub_items"] = [
        {"sub_id": "1", "title": "巡检安排", "score": 5},
        {"sub_id": "2", "title": "应急保障", "score": 5},
    ]
    plan = build_scoring_mirror_tree({"requirements": _requirements(), "files": {}}, digest, model=None)
    ids = [item.get("scoring_item_id") for item in plan["headings"] if item.get("level") == 2]
    assert "S-01.1" in ids and "S-01.2" in ids
    assert "1" not in ids and "2" not in ids


def test_groups_without_explicit_sub_items_get_structured_execution_leaf_not_point_split():
    digest = _digest()
    for group in digest["scoring"][:2]:
        group.pop("sub_items", None)
    plan = build_scoring_mirror_tree({"requirements": _requirements(), "files": {}}, digest, model=None)
    level_two_titles = [item["title"] for item in plan["headings"] if item.get("level") == 2]
    assert "运维服务方案实施安排" in level_two_titles
    assert "培训转移方案实施安排" in level_two_titles
    assert "每月巡检并出具记录" not in level_two_titles
    assert "故障应急响应与恢复" not in level_two_titles


def test_single_scoring_row_split_into_subitems_remains_valid_and_generatable(monkeypatch):
    requirements = {
        "r1": {"id": "r1", "technical_clause": True, "section_kind": "scoring", "status": "pending", "text": "方案含日常巡检、故障处理、应急保障", "extracted_summary": "方案含日常巡检、故障处理、应急保障"},
        "r2": {"id": "r2", "technical_clause": True, "section_kind": "scoring", "status": "pending", "text": "提供培训", "extracted_summary": "提供培训"},
    }
    digest = {
        "scoring": [
            {
                "id": "S-01", "item": "运维服务方案", "score": 20,
                "volume": "technical", "response_mode": "narrative",
                "sub_items": [
                    {"sub_id": "1", "title": "日常巡检", "score": 6, "criteria": "日常巡检"},
                    {"sub_id": "2", "title": "故障处理", "score": 7, "criteria": "故障处理"},
                    {"sub_id": "3", "title": "应急保障", "score": 7, "criteria": "应急保障"},
                ],
                "points": [{"id": "S-01-1", "text": "方案含日常巡检、故障处理、应急保障", "requirement_id": "r1"}],
            },
            {
                "id": "S-02", "item": "培训方案", "score": 10,
                "volume": "technical", "response_mode": "narrative",
                "points": [{"id": "S-02-1", "text": "提供培训", "requirement_id": "r2"}],
            },
        ],
        "tech": [], "rejection": [],
    }
    plan = build_scoring_mirror_tree({"requirements": requirements, "files": {}}, digest, model=None)
    assert plan["validation"]["passed"] is True
    assert plan["validation"]["unmounted_digest_refs"] == []
    assert not plan["validation"].get("warnings")

    leaf = next(item for item in plan["headings"] if item["title"] == "故障处理")
    assert leaf["requirement_ids"] == []
    task = next(item for item in plan["tasks"] if item["task_id"] == leaf["task_id"])
    assert task["response_points"] == ["故障处理"]

    from icg.domain.technical_volume import _retrieve_one
    monkeypatch.setattr("icg.domain.technical_fact_sheet.prompt_fact_sheet_json", lambda workflow: {})
    monkeypatch.setattr("icg.domain.technical_rag.retrieve_raw_for_section", lambda *args, **kwargs: ([], {}))
    retrieved = _retrieve_one(
        leaf, requirements, {task["task_id"]: task}, None,
        {"requirements": requirements, "files": {}}, None, "alpha",
    )
    assert retrieved["primary"]["synthetic_scoring_row"] is True
    assert retrieved["primary"]["id"] == "scoring:S-01.2"


def test_zero_signal_technical_clauses_form_front_understanding_and_trailing_guarantee_chapters():
    requirements = _requirements()
    requirements.update({
        "rb1": {"id": "rb1", "technical_clause": True, "section_kind": "tech", "status": "pending", "text": "项目背景与现有资产范围说明", "extracted_summary": "项目背景与现有资产范围说明"},
        "rb2": {"id": "rb2", "technical_clause": True, "section_kind": "tech", "status": "pending", "text": "采购范围边界与现状盘点", "extracted_summary": "采购范围边界与现状盘点"},
        "rg": {"id": "rg", "technical_clause": True, "section_kind": "tech", "status": "pending", "text": "保密资料移交与验收要求", "extracted_summary": "保密资料移交与验收要求"},
    })
    digest = _digest()
    digest["tech"] = [
        {"id": "T-B1", "text": "项目背景与现有资产范围说明", "requirement_id": "rb1"},
        {"id": "T-B2", "text": "采购范围边界与现状盘点", "requirement_id": "rb2"},
        {"id": "T-G1", "text": "保密资料移交与验收要求", "requirement_id": "rg"},
    ]
    plan = build_scoring_mirror_tree({"requirements": requirements, "files": {}}, digest, model=None)
    titles = [item["title"] for item in plan["headings"]]
    assert titles[0] == "项目理解与总体实施方案"
    assert titles[1] == "项目背景与范围理解"
    assert "技术保障与合规响应" in titles
    assert "独立技术保障要求" in titles
    assert titles.index("技术保障与合规响应") > titles.index("培训转移方案实施安排")
    by_title = {item["title"]: item for item in plan["headings"]}
    assert by_title["项目背景与范围理解"]["requirement_ids"] == ["rb1", "rb2"]
    assert by_title["独立技术保障要求"]["requirement_ids"] == ["rg"]
    assert plan["validation"]["unmounted_digest_refs"] == []


def test_normalize_scoring_title_strips_only_delimited_enumeration_prefixes():
    from icg.domain.scoring_mirror_outline import normalize_scoring_title

    # 带明确分隔符的枚举/序数前缀：剥离。
    assert normalize_scoring_title("三、三级故障响应方案") == "三级故障响应方案"
    assert normalize_scoring_title("1、运维服务方案（10分）") == "运维服务方案"
    assert normalize_scoring_title("(3) 服务方案") == "服务方案"
    assert normalize_scoring_title("（三）服务方案") == "服务方案"
    assert normalize_scoring_title("第三章 项目实施") == "项目实施"
    assert normalize_scoring_title("第1部分 服务内容") == "服务内容"
    assert normalize_scoring_title("3.实施方案") == "实施方案"
    # 无分隔符的业务数字词：原样保留，绝不误伤标题语义。
    assert normalize_scoring_title("三级故障响应方案") == "三级故障响应方案"
    assert normalize_scoring_title("7×24小时响应服务") == "7×24小时响应服务"
    assert normalize_scoring_title("3.5倍性能保障") == "3.5倍性能保障"


def test_percentage_summary_does_not_veto_detailed_scoring_rows():
    # 「技术部分：70% / 价格部分：30%」百分比总述 + 裸数字分值表：
    # 非细分启发式命中，但已解析出多条技术评分明细行时不得回退 topic。
    workflow = {
        "requirements": _requirements(),
        "files": {"f1": {"pages": [{"text": "评标办法摘要：\n技术部分：70%\n价格部分：30%\n评分表：\n运维服务方案 10\n培训转移方案 8"}]}},
        "tender_digest": _digest(),
    }
    selected = select_outline_mode(workflow)
    assert selected["non_detailed_scoring_method"] is True  # 启发式确实命中（裸数字无（N分）形态）
    assert selected["explicit_non_comprehensive_method"] is False
    assert selected["outline_mode"] == "scoring_mirror"

    # 明确勾选标注的最低价评审法：否决权保留，即使存在明细行也回退 topic。
    veto = {
        "requirements": _requirements(),
        "files": {"f1": {"pages": [{"text": "评标方法：最低评标价法（√）　综合评分法（　）"}]}},
        "tender_digest": _digest(),
    }
    vetoed = select_outline_mode(veto)
    assert vetoed["explicit_non_comprehensive_method"] is True
    assert vetoed["outline_mode"] == "topic"
    assert vetoed["outline_mode_reason"] == TOPIC_FALLBACK_REASON


def test_single_remaining_clause_model_mount_accepted_without_fallback():
    import json as _json

    requirements = {
        "r1": {"id": "r1", "technical_clause": True, "section_kind": "scoring", "status": "pending", "text": "每月巡检并出具记录", "extracted_summary": "每月巡检并出具记录"},
        "r2": {"id": "r2", "technical_clause": True, "section_kind": "scoring", "status": "pending", "text": "故障应急响应与恢复", "extracted_summary": "故障应急响应与恢复"},
        "r3": {"id": "r3", "technical_clause": True, "section_kind": "scoring", "status": "pending", "text": "提供操作培训与知识转移", "extracted_summary": "提供操作培训与知识转移"},
        "rT": {"id": "rT", "technical_clause": True, "section_kind": "tech", "status": "pending", "text": "每月例行巡检后留存巡检记录备查", "extracted_summary": "每月例行巡检后留存巡检记录备查"},
    }
    digest = {
        "scoring": [
            {
                "id": "S-01", "item": "运维服务方案", "score": 10,
                "volume": "technical", "response_mode": "narrative",
                "points": [{"id": "S-01-1", "text": "每月巡检并出具记录", "requirement_id": "r1"}],
            },
            {
                "id": "S-02", "item": "应急保障方案", "score": 8,
                "volume": "technical", "response_mode": "narrative",
                "points": [{"id": "S-02-1", "text": "故障应急响应与恢复", "requirement_id": "r2"}],
            },
            {
                "id": "S-03", "item": "培训转移方案", "score": 6,
                "volume": "technical", "response_mode": "narrative",
                "points": [{"id": "S-03-1", "text": "提供操作培训与知识转移", "requirement_id": "r3"}],
            },
        ],
        "tech": [{"id": "T-01", "text": "每月例行巡检后留存巡检记录备查", "requirement_id": "rT"}],
        "rejection": [],
    }

    class MountModel:
        def __init__(self):
            self.calls = 0

        def suggest(self, instruction, content):
            self.calls += 1
            return _json.dumps({"mounts": [{"node": "2.1", "refs": ["T-01"]}]}, ensure_ascii=False)

    model = MountModel()
    workflow = {"requirements": requirements, "files": {}}
    plan = build_scoring_mirror_tree(workflow, digest, model=model)
    # 仅剩 1 条技术条款分配到 3+ 叶子之一：离散可行上限下首次合法分配即通过，
    # 不因 100% > 50% 比例上限连拒 3 次而无谓回退。
    assert model.calls == 1
    assert "scoring_mirror_mount_fallback" not in workflow
    leaf = next(item for item in plan["headings"] if item.get("number") == "2.1")
    assert "rT" in (leaf.get("requirement_ids") or [])


def test_replace_outline_restores_newest_orphan_for_same_title():
    chapter = SimpleNamespace(id="chapter-orphan", title="服务方案", content="")
    state = SimpleNamespace(chapters={"chapter-orphan": chapter})
    workflow = {
        "requirements": {},
        "response_tasks": {},
        "technical_outline": {
            "chapter_id": "chapter-orphan",
            "headings": [],
            "orphaned_content": [
                {"number": "1", "title": "巡检安排", "task_id": "", "body": "旧版巡检正文", "reason": "heading_not_in_new_outline"},
                {"number": "2", "title": "巡检安排", "task_id": "", "body": "最新巡检正文", "reason": "heading_not_in_new_outline"},
            ],
        },
    }

    replace_outline(state, "p", workflow, [{"level": 1, "title": "巡检安排"}])

    assert "最新巡检正文" in chapter.content
    assert "旧版巡检正文" not in chapter.content
    remaining = workflow["technical_outline"].get("orphaned_content") or []
    assert [item.get("body") for item in remaining] == ["旧版巡检正文"]
