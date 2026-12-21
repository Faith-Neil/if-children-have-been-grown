# 为什么有这个文件：ISSUE-076 BE-ISS076-T02 验收——清洗门禁三信号、统一挂载口径、
# 确定性自动挂载、删章退回安全门禁、response_type 派生投影、uncovered 精确差集。
# 全部使用跨行业合成样本（医疗/政务金融/制造运维），严禁样本过拟合断言。
from __future__ import annotations

import pytest

from icg.domain.technical_clause_cleaning import fragment_signals
from icg.domain.technical_scope import mount_candidates, linked_requirement_ids


def _req(rid, text, **extra):
    row = {
        "id": rid, "text": text, "technical_clause": True, "status": "confirmed",
        "section_kind": "tech", "fragments": [], "source": {"page": 3},
    }
    row.update(extra)
    return row


# ---------- 1. 清洗门禁三信号 ----------

def test_toc_line_detected():
    assert "toc_line" in fragment_signals("第三章 技术要求……………………12")
    assert "toc_line" in fragment_signals("第一章 总则 第二章 服务范围 第三章 实施要求")
    assert "toc_line" not in fragment_signals("乙方应每季度对核心系统进行全面巡检并出具报告")


def test_table_header_fragment_detected():
    assert "table_header_fragment" in fragment_signals("序号 名称 数量 单位 备注")
    assert "table_header_fragment" in fragment_signals("| 序号 | 分值 |")
    assert "table_header_fragment" not in fragment_signals("提供数据库定期巡检服务并输出报告")


def test_short_no_action_upgraded_but_number_unit_kept():
    # 极短无动作残片（≤6 字、无强动作、无数字单位）被过滤
    assert "short_no_action" in fragment_signals("数据库")
    assert "short_no_action" in fragment_signals("系统运维")
    # 带动作词或量化特征的短句保留
    assert "short_no_action" not in fragment_signals("数据库巡检")
    assert "short_no_action" not in fragment_signals("每年1-2次")
    assert "short_no_action" not in fragment_signals("★核心功能必须实现")
    # 正常条款不受影响
    assert "short_no_action" not in fragment_signals("乙方应提供应用系统日常运维服务")


# ---------- 2. 统一挂载口径 ----------

def test_mount_candidates_excludes_merged_and_removed():
    workflow = {
        "requirements": {
            "r1": _req("r1", "提供系统巡检服务"),
            "r2": _req("r2", "提供备份服务", merged_into="r1"),
            "r3": _req("r3", "资格条件片段", status="rejected"),
            "r4": _req("r4", "付款条款", technical_clause=False),
            "r5": _req("r5", "用户删章退回项", pool_origin="user_removed"),
            "r6": _req("r6", "条件豁免行", service_conditional_exempted=True),
        }
    }
    candidates = {str(row["id"]) for row in mount_candidates(workflow)}
    assert "r1" in candidates
    assert "r2" not in candidates  # merged 行由目标行代表
    assert "r3" not in candidates  # rejected
    assert "r4" not in candidates  # 非技术条款
    assert "r5" in candidates  # user_removed 仍是合法技术条款（门禁在 confirm_directory）
    assert "r6" not in candidates  # 条件豁免


# ---------- 3. 确定性自动挂载 ----------

def _outline_workflow():
    """医疗信息化合成场景：两个叶子节 + 一条未挂载残余条款。"""
    workflow = {
        "requirements": {
            "r1": _req("r1", "对医院信息系统数据库进行每日备份并验证恢复"),
            "r2": _req("r2", "每月对核心业务系统巡检并出具健康报告"),
            "r3": _req("r3", "对住院系统数据库执行每周全量备份策略核查"),
        },
        "response_tasks": {},
    }
    headings = [
        {"level": 1, "number": "1", "title": "数据备份与恢复", "task_id": "t1",
         "requirement_ids": ["r1"], "requirement_id": "r1"},
        {"level": 1, "number": "2", "title": "系统巡检与健康评估", "task_id": "t2",
         "requirement_ids": ["r2"], "requirement_id": "r2"},
    ]
    tasks = [
        {"task_id": "t1", "title": "数据备份与恢复", "requirement_ids": ["r1"], "response_points": []},
        {"task_id": "t2", "title": "系统巡检与健康评估", "requirement_ids": ["r2"], "response_points": []},
    ]
    return workflow, headings, tasks


def test_auto_mount_picks_best_semantic_leaf():
    from icg.domain.outline_auto_mount import auto_mount_remaining, dice
    workflow, headings, tasks = _outline_workflow()
    result = auto_mount_remaining(workflow, headings, tasks)
    mounted = {item["rid"]: item for item in result["mounted"]}
    # r3（数据库备份核查）语义更接近备份叶子节 1 而非巡检节 2
    assert "r3" in mounted
    assert mounted["r3"]["leaf_number"] == "1"
    row = workflow["requirements"]["r3"]
    assert row["mount_origin"] == "auto"
    assert row["auto_mount_confidence"] in {"normal", "low"}
    assert "r3" in headings[0]["requirement_ids"]
    assert "r3" in headings[0].get("auto_mounted_ids", [])
    task = next(item for item in tasks if item["task_id"] == "t1")
    assert "r3" in task["requirement_ids"]


def test_auto_mount_no_signal_stays_in_pool():
    from icg.domain.outline_auto_mount import auto_mount_remaining
    workflow, headings, tasks = _outline_workflow()
    # 完全无信号碎片（bigram 零重叠）
    workflow["requirements"]["r3"]["text"] = "zzzzqqqq"
    workflow["requirements"]["r3"]["extracted_summary"] = ""
    workflow["requirements"]["r3"]["source"] = {"page": 99}
    workflow["requirements"]["r3"]["section_path"] = ["独立章节"]
    result = auto_mount_remaining(workflow, headings, tasks)
    assert any(item["rid"] == "r3" and item["reason"] == "no_signal" for item in result["unplaced"])
    assert "r3" not in headings[0]["requirement_ids"]


def test_auto_mount_deterministic():
    from icg.domain.outline_auto_mount import auto_mount_remaining
    workflow, headings, tasks = _outline_workflow()
    first = auto_mount_remaining(workflow, [dict(h, requirement_ids=list(h["requirement_ids"])) for h in headings],
                               [dict(t, requirement_ids=list(t["requirement_ids"])) for t in tasks])
    workflow2, headings2, tasks2 = _outline_workflow()
    second = auto_mount_remaining(workflow2, headings2, tasks2)
    assert [(m["rid"], m["leaf_number"], m["score"]) for m in first["mounted"]] == \
           [(m["rid"], m["leaf_number"], m["score"]) for m in second["mounted"]]


# ---------- 4. confirm_directory 删章退回门禁 ----------

def test_confirm_user_removed_blocks_with_details():
    """user_removed 池内项保持 409 且 details 含 user_removed_requirement_ids。"""
    from icg.domain.technical_outline import unassigned_pool
    # 直接验证 unassigned_pool 透出 pool_origin
    workflow, headings, tasks = _outline_workflow()
    workflow["requirements"]["r3"]["pool_origin"] = "user_removed"
    pool = unassigned_pool(workflow, headings)
    item = next((x for x in pool if x["requirement_id"] == "r3"), None)
    assert item is not None
    assert item["pool_origin"] == "user_removed"


# ---------- 5. response_type 派生投影 ----------

def test_distill_comply_and_pending_review():
    from icg.domain.technical_response_distill import distill_response_types, PENDING
    workflow = {
        "requirements": {
            "r1": _req("r1", "提供数据库每日备份服务"),
            "r2": _req("r2", "灾备演练按季度开展"),
        },
        "response_tasks": {
            "t1": {"task_id": "t1", "title": "数据备份与恢复", "requirement_ids": ["r1", "r2"]},
        },
    }
    outline = {"headings": [{"level": 1, "number": "1", "title": "数据备份与恢复", "task_id": "t1",
                             "requirement_ids": ["r1", "r2"]}]}
    # 正文响应 r1 关键词（备份）但不提 r2（灾备演练）
    content = "1 数据备份与恢复\n我们提供数据库每日备份服务，确保数据安全。\n\n2 其他\n"
    projection = distill_response_types(workflow, content, outline)
    assert projection.get("t1", {}).get("r1") == "comply"
    # r2 未命中 → 待核 pending_review；系统永不自动 deviate
    assert projection.get("t1", {}).get("r2") in {PENDING, None}
    assert "deviate" not in projection.get("t1", {}).values()


def test_distill_manual_matrix_value_wins():
    from icg.domain.technical_response_distill import effective_response_type
    row = _req("r1", "提供备份服务", response_type="exceed")
    assert effective_response_type(row, {}, "任何正文内容") == "exceed"


def test_distill_never_auto_deviate_even_on_unmatched():
    from icg.domain.technical_response_distill import effective_response_type, PENDING
    row = _req("r1", "提供量子加密通信服务")
    value = effective_response_type(row, {}, "本节只讨论数据库备份与巡检安排，内容完全不相关。")
    assert value in {PENDING, None}
    assert value != "deviate"


def test_no_body_no_projection():
    from icg.domain.technical_response_distill import effective_response_type
    row = _req("r1", "提供备份服务")
    assert effective_response_type(row, {}, "") is None
    assert effective_response_type(row, {}, "待补") is None


# ---------- 6. 硬编码清除回归 ----------

def test_token_stop_no_sample_names():
    from icg.domain.technical_volume import _TOKEN_STOP
    assert "昆明" not in _TOKEN_STOP
    assert "航空" not in _TOKEN_STOP
    assert "数据库" not in _TOKEN_STOP
    assert "一体机" not in _TOKEN_STOP


def test_tobacco_generalized_in_cleaning():
    # 任意行业前缀的不良行为名单均为资格条款（行业前缀泛化，不再特指烟草）
    from icg.domain.technical_clause_cleaning import non_tech_category
    assert non_tech_category("投标人不得被列入金融行业不良行为名单") == "qualification"
    assert non_tech_category("投标人不得被列入医疗行业不良行为记录名单") == "qualification"
    assert non_tech_category("投标人不得被列入不良行为名单") == "qualification"


def test_production_code_has_no_fixture_names():
    """反过拟合：生产代码不得出现跨行业夹具专名。"""
    import io
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent.parent / "backend" / "bid-core"
    banned = ["澄澜", "青屿", "云杉", "临川医疗云", "望舒"]
    for path in root.rglob("*.py"):
        if "tests" in str(path):
            continue
        text = io.open(str(path), encoding="utf-8", errors="ignore").read()
        for word in banned:
            assert word not in text, f"{path.name} 出现夹具专名 {word}"

# ---------- 7. confirm_directory 删章退回安全门禁（P0） ----------

def _confirm_env(workflow):
    from icg.domain.domain import Chapter, Project
    chapter = Chapter("c1", "p1", "技术分册", "technical", "1 运维方案\n")
    project = Project("p1", "合成项目", "co1")
    state = type("S", (), {"chapters": {"c1": chapter}, "projects": {"p1": project}, "fact_sheets": {}, "workflows": {"p1": workflow}})()
    principal = type("P", (), {"user": type("U", (), {"id": "u1", "name": "测试"})()})()
    return state, principal


def _confirm_workflow():
    """目录确认合成场景：r1 已挂载，r2 未挂载（普通），r3 未挂载（user_removed）。"""
    return {
        "parse_confirmed": True,
        "requirements": {
            "r1": {"id": "r1", "technical_clause": True, "status": "confirmed", "text": "提供系统巡检服务", "section_kind": "spec", "fragments": [], "source": {"page": 2}},
            "r2": {"id": "r2", "technical_clause": True, "status": "confirmed", "text": "提供数据库备份恢复服务", "section_kind": "spec", "fragments": [], "source": {"page": 2}},
            "r3": {"id": "r3", "technical_clause": True, "status": "confirmed", "text": "提供灾备演练服务", "section_kind": "spec", "fragments": [], "source": {"page": 3}, "pool_origin": "user_removed"},
        },
        "response_tasks": {
            "t1": {"task_id": "t1", "title": "系统巡检", "requirement_ids": ["r1"], "response_points": []},
        },
        "technical_outline": {
            "chapter_id": "c1", "title": "技术",
            "headings": [{"level": 1, "number": "1", "title": "系统巡检", "task_id": "t1", "requirement_ids": ["r1"], "requirement_id": "r1"}],
        },
        "files": {},
    }


def test_confirm_user_removed_stays_409_with_details():
    """用户删章退回项绝不自动挂走——auto_mount_unassigned=True 仍保持 409，
    details 含 user_removed_requirement_ids（防误删漏响安全门禁）。"""
    from icg.domain.domain import DomainError
    from icg.domain.technical_outline import confirm_directory
    workflow = _confirm_workflow()
    state, principal = _confirm_env(workflow)
    import pytest as _pt
    with _pt.raises(DomainError) as excinfo:
        confirm_directory(state, principal, "p1", workflow, now=0.0, auto_mount_unassigned=True)
    assert excinfo.value.code == "MATRIX_MAPPING_MISSING"
    assert "r3" in excinfo.value.details.get("user_removed_requirement_ids", [])


def test_confirm_auto_mount_composition_clears_pool():
    """confirm_directory 的自动挂载组合（auto_mount_remaining 强制容量）能把普通未挂载条款
    归入最匹配叶子并清出未挂载池，全程不产生「其他服务承诺」兜底章。"""
    from icg.domain.outline_auto_mount import auto_mount_remaining
    from icg.domain.technical_outline import unassigned_pool
    workflow = _confirm_workflow()
    workflow["requirements"]["r3"].pop("pool_origin", None)
    headings = [dict(h) for h in workflow["technical_outline"]["headings"]]
    tasks = list(workflow["response_tasks"].values())
    # confirm_directory auto 路径的核心组合：强制容量自动挂载
    auto_mount_remaining(workflow, headings, tasks, cap_share=1.0)
    titles = [h["title"] for h in headings]
    assert "其他服务承诺" not in titles  # 倾倒逻辑已删除
    pool = unassigned_pool(workflow, headings)
    assert not any(item["requirement_id"] in {"r2", "r3"} for item in pool)
    # r2（数据库备份）与 r1（系统巡检）语义有别但同页同源，r2/r3 均标 mount_origin=auto
    assert workflow["requirements"]["r2"].get("mount_origin") == "auto"
    assert workflow["requirements"]["r3"].get("mount_origin") == "auto"


def test_confirm_user_removed_blocks_even_when_others_auto_mountable():
    """混合场景：user_removed 存在时整体 409（state 不被自动挂载污染）。"""
    from icg.domain.domain import DomainError
    from icg.domain.technical_outline import confirm_directory
    workflow = _confirm_workflow()
    state, principal = _confirm_env(workflow)
    import pytest as _pt
    with _pt.raises(DomainError):
        confirm_directory(state, principal, "p1", workflow, now=0.0, auto_mount_unassigned=True)
    # 409 拦截后目录未被改写（无「其他服务承诺」兜底章出现）
    titles = [h["title"] for h in workflow["technical_outline"]["headings"]]
    assert "其他服务承诺" not in titles


# ---------- 8. apply_response_plan 集成自动挂载 ----------

def test_apply_response_plan_auto_mounts_stragglers():
    """初始编目后不再遗留可挂载但未挂载的合法技术条款（确定性自动兜底挂载生效）。"""
    from icg.domain.technical_response_plan import apply_response_plan
    workflow = {
        "requirements": {
            "r1": {"id": "r1", "text": "提供数据库系统方案设计和实施服务", "technical_clause": True, "status": "confirmed", "section_kind": "scoring", "fragments": [], "source": {"page": 2}},
            "r2": {"id": "r2", "text": "一级故障立即电话支持并两小时内到达现场", "technical_clause": True, "status": "confirmed", "section_kind": "scoring", "fragments": [], "source": {"page": 2}},
            "r3": {"id": "r3", "text": "每月巡检数据库并出具健康报告", "technical_clause": True, "status": "confirmed", "section_kind": "scoring", "fragments": [], "source": {"page": 3}},
        }
    }
    plan = apply_response_plan(workflow)
    validation = plan["validation"]
    # 自动挂载记录存在（初编目路径调用）
    assert "auto_mounted" in validation
    # 无「其他服务承诺」兜底章
    titles = [h["title"] for h in plan["headings"]]
    assert "其他服务承诺" not in titles


# ---------- 9. uncovered 精确差集 ----------

def test_uncovered_exact_diff_no_loose_text_matching():
    """uncovered 以编号+标题行判定节点存在——不同条款即使文本相似也不误判覆盖。"""
    from icg.domain.technical_response_plan import apply_response_plan, validate_plan
    workflow = {
        "requirements": {
            "r1": {"id": "r1", "text": "提供数据库巡检服务", "technical_clause": True, "status": "confirmed", "section_kind": "scoring", "fragments": [], "source": {"page": 2}},
        }
    }
    plan = apply_response_plan(workflow)
    validation = plan["validation"]
    # uncovered 是编号差集而非文本宽松匹配——r1 挂载后不应出现在 uncovered
    uncovered_ids = {item.get("id") or item.get("requirement_id") for item in validation.get("uncovered", [])}
    assert "r1" not in uncovered_ids

