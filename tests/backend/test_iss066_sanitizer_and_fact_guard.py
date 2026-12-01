# 为什么有这个文件：ISSUE-066 导出清洗回归、断表修复、单节覆盖与事实防伪造规则回归。
# 它解决什么问题：锁定 PR #61 真机样本暴露的编号污染、表格串行、双份正文和事实红线，防止再次复发。

from __future__ import annotations

from io import BytesIO
from types import SimpleNamespace

from docx import Document

from icg.domain.domain import Export
from icg.domain.export_sanitizer import normalize_written_markdown, sanitize_markdown
from icg.domain.technical_quality import evaluate_quality
from icg.domain.technical_rag import is_generic_product_intro_chunk, retrieve_for_section, suppress_generic_product_intro
from icg.domain.technical_volume import SECTION_SYSTEM, _merge_continuation, replace_section_body, write_volume
from icg.infra.docx_style import DocxMeta, build_docx


def _docx(markdown: str) -> Document:
    data = build_docx(
        Export("e", "", 1, "", "", "f.docx", "t", markdown),
        project_name="合成项目",
        meta=DocxMeta(kind="internal", volume_name="技术分册"),
    )
    return Document(BytesIO(data))


def test_template_meta_horizontal_rules_and_inner_headings_never_become_polluted_numbers():
    dirty = """1.1 ---
1.2 ### 一、巡检范围
【机制/要点名】：建立闭环（主责叶子节输出）
1.6 1. 用户反映问题
#### 1. 巡检步骤
核心主表：（核心主表）
***
"""
    out = sanitize_markdown(dirty)
    assert "1.1 ---" not in out
    assert "1.2 ###" not in out
    assert "---" not in out
    assert "###" not in out and "####" not in out
    for token in ("【机制/要点名】", "【机制名】", "主责叶子节", "核心主表：", "（核心主表）"):
        assert token not in out
    assert "1. 用户反映问题" in out

    normalized = normalize_written_markdown("### 一、巡检范围\n#### 1. 巡检步骤", chapter_number="1")
    assert "**一、巡检范围**" in normalized
    assert "**1. 巡检步骤**" in normalized
    assert "1.1 一、巡检范围" not in normalized


def test_real_broken_six_row_emergency_table_restores_rows_columns_and_docx_cells():
    broken = """# 1 应急处置

| 故障场景 | 等级 | 处置动作 |
| --- | --- | --- |
| 数据库服务崩溃 | 严重 | 1. 隔离实例
2. 切换备库
3. 验证恢复 |
中间件服务崩溃（WebLogic/Nginx） | 严重 | 1. 重启服务
2. 检查线程
3. 验证恢复 |
| 网络链路中断 | 重大 | 1. 切换链路
2. 验证恢复 |
| 存储异常 | 严重 | 1. 隔离卷
2. 修复存储 |
| 应用假死 | 一般 | 1. 重启应用
2. 观察日志 |
| 备份失败 | 一般 | 1. 重跑备份
2. 核验结果 |
"""
    cleaned = sanitize_markdown(broken)
    rows = [line for line in cleaned.splitlines() if line.startswith("|") and "---" not in line]
    assert len(rows) == 7  # 表头 + 6 条数据行
    assert all(line.count("|") == 4 for line in rows)
    assert "中间件服务崩溃（WebLogic/Nginx） |" in cleaned

    doc = _docx(cleaned)
    table = doc.tables[0]
    assert len(table.rows) == 7
    assert table.cell(1, 0).text == "数据库服务崩溃"
    assert table.cell(1, 2).text == "1. 隔离实例；切换备库；验证恢复"
    assert table.cell(2, 0).text == "中间件服务崩溃（WebLogic/Nginx）"
    assert table.cell(2, 2).text == "1. 重启服务；检查线程；验证恢复"
    assert all("；" not in table.cell(row, 0).text for row in range(1, 7))


def test_real_broken_two_row_fault_classification_table_does_not_merge_rows():
    broken = """# 1 故障分级

| 级别 | 判定标准 | 响应动作 |
| --- | --- | --- |
| 一级故障 | 核心业务中断 | 1. 立即响应
2. 启动应急预案
二级故障 | 局部功能受损 | 1. 限时响应
2. 升级处理 |
"""
    cleaned = sanitize_markdown(broken)
    assert "| 一级故障 | 核心业务中断 | 1. 立即响应；启动应急预案 |" in cleaned
    assert "| 二级故障 | 局部功能受损 | 1. 限时响应；升级处理 |" in cleaned
    doc = _docx(cleaned)
    table = doc.tables[0]
    assert len(table.rows) == 3
    assert table.cell(1, 2).text == "1. 立即响应；启动应急预案"
    assert table.cell(2, 0).text == "二级故障"
    assert table.cell(2, 2).text == "1. 限时响应；升级处理"


def test_section_rewrite_replaces_in_place_and_continuation_never_concatenates_full_copies():
    content = "1 总述\n\n1.1 巡检\n旧正文第一段。\n旧交付闭环收束：输出报告并归档。\n\n1.2 应急\n其他节正文。\n"
    markers = frozenset({"1 总述", "1.1 巡检", "1.2 应急"})
    new_body = "新正文第一段。\n新交付闭环收束：输出复核报告并归档。"
    replaced = replace_section_body(content, "1.1", "巡检", new_body, markers)
    assert replaced.count("旧交付闭环收束") == 0
    assert replaced.count("新交付闭环收束") == 1
    assert "1.2 应急\n其他节正文" in replaced

    first = "本项目按招标要求建立巡检机制。\n\n巡检步骤如下。\n交付闭环收束：输出报告并归档。"
    rewritten = "本项目按招标要求建立巡检机制。\n\n重新编写的巡检步骤。\n交付闭环收束：输出报告并归档。"
    merged = _merge_continuation(first, rewritten)
    assert merged == rewritten
    assert merged.count("交付闭环收束") == 1


def _quality_workflow(project_manager: str = ""):
    return {
        "global_fact_sheet_snapshot": {"project_manager": project_manager} if project_manager else {},
        "technical_outline": {"headings": [
            {"level": 2, "number": "1.1", "title": "巡检", "requirement_id": "r1"},
            {"level": 2, "number": "2.1", "title": "应急", "requirement_id": "r2"},
            {"level": 2, "number": "3.1", "title": "日志", "requirement_id": "r3"},
        ]},
        "requirements": {
            "r1": {"id": "r1", "text": "每月巡检", "technical_clause": True, "section_kind": "scoring"},
            "r2": {"id": "r2", "text": "故障应急", "technical_clause": True, "section_kind": "scoring"},
            "r3": {"id": "r3", "text": "日志留存", "technical_clause": True, "section_kind": "scoring"},
        },
    }


def test_log_retention_conflict_fake_name_registration_boundary_and_contract_warning():
    workflow = _quality_workflow(project_manager="沈明")
    content = """1.1 巡检
本项目按招标要求每月巡检。项目经理沈明负责复核。日志留存180天。2023年曾完成CQZY-2023-YW-05项目验收。
2.1 应急
本项目按招标要求应急处置。项目经理沈明负责升级。日志保存3年。
3.1 日志
本项目按招标要求归档日志。项目经理沈明负责抽查。日志留存7年。
"""
    result = evaluate_quality(workflow, content)
    reasons = "\n".join(hit.get("reason") or "" for rule in result["rules"] for hit in rule.get("affected_sections") or [])
    assert "跨章核心数值冲突：日志留存期" in reasons
    assert "180天/1095天/2555天" in reasons
    assert "高频未登记人名：沈明" not in reasons
    assert "疑似伪造历史合同编号/未证实历史案例日期" in reasons

    workflow = _quality_workflow()
    result = evaluate_quality(workflow, content)
    reasons = "\n".join(hit.get("reason") or "" for rule in result["rules"] for hit in rule.get("affected_sections") or [])
    assert "高频未登记人名：沈明" in reasons


def test_product_intro_is_suppressed_for_irrelevant_sections_and_prompt_has_redlines():
    assert suppress_generic_product_intro("知识产权与保密")
    assert suppress_generic_product_intro("履约能力与信用")
    assert suppress_generic_product_intro("类似项目业绩")
    assert not suppress_generic_product_intro("故障应急处置")
    chunk = {"dataset_kind": "products", "name": "运维管理平台产品简介", "content": "平台能力说明"}
    assert is_generic_product_intro_chunk(chunk)

    class _Hit:
        source_id = "s1"
        name = "运维管理平台产品简介"
        content = "我司运维管理平台产品简介与后台工具能力。"
        score = 0.9
        dataset_kind = "products"
        reference_only = False
        document_id = "d1"
        chunk_ids = ["c1"]
        cite_tag = "[片:运维平台]"
        meta_fields = {}

    class _Kb:
        def search(self, _company, _query, *, limit, kinds):
            del limit
            return ([_Hit()] if "materials" in kinds or "material" in kinds else []), ""

    chunks, audit = retrieve_for_section(_Kb(), "alpha", "知识产权与保密", {"files": {}}, limit=6)
    assert not any(item.get("dataset_kind") == "products" for item in chunks)
    assert audit.get("product_intro_suppressed") == 1

    assert "- **【机制/要点名】**：" not in SECTION_SYSTEM
    for token in ("严禁输出 `---`", "全局项目事实表是全书最高事实基准", "严禁编造历史合同名称", "严禁编造未登记的软硬件技术栈"):
        assert token in SECTION_SYSTEM


class _RewriteModel:
    is_real_model = True
    is_local = True
    base_url = "http://127.0.0.1:9"

    def __init__(self):
        self.calls = 0

    def suggest(self, _system, _user):
        self.calls += 1
        return (
            f"本项目按招标要求开展巡检，第{self.calls}版执行安排明确责任、步骤、记录和验收口径。\n\n"
            f"交付闭环收束：第{self.calls}版巡检报告复核后归档。"
        )


def test_write_volume_regenerating_same_leaf_replaces_old_body_without_duplicate_closure():
    workflow = {
        "plan_confirmed": True,
        "technical_outline": {"chapter_id": "c1", "headings": [
            {"level": 1, "number": "1", "title": "巡检", "task_id": "t1", "requirement_id": "r1", "requirement_ids": ["r1"]},
            {"level": 1, "number": "2", "title": "验收", "task_id": "t2", "requirement_id": "r2", "requirement_ids": ["r2"]},
        ]},
        "requirements": {
            "r1": {"id": "r1", "technical_clause": True, "status": "confirmed", "section_kind": "scoring", "text": "开展巡检"},
            "r2": {"id": "r2", "technical_clause": True, "status": "confirmed", "section_kind": "scoring", "text": "验收服务"},
        },
        "response_tasks": {
            "t1": {"task_id": "t1", "requirement_ids": ["r1"], "response_points": ["巡检"]},
            "t2": {"task_id": "t2", "requirement_ids": ["r2"], "response_points": ["验收"]},
        },
        "files": {"f1": {"pages": ["巡检 验收"]}},
    }
    chapter = SimpleNamespace(id="c1", content="1 巡检\n\n2 验收\n", revision=1)
    state = SimpleNamespace(chapters={"c1": chapter}, projects={"p": SimpleNamespace(id="p", company_id="alpha")})
    model = _RewriteModel()
    first_result = write_volume(state, "p", workflow, None, model, sections=["t1"])
    assert first_result["failed"] == []
    assert first_result["quality"] is workflow["technical_quality"]
    assert first_result["quality"]["rules"]
    assert first_result["constraint_check"] is workflow["constraint_check"]
    assert workflow["technical_verify"]["checked"] >= 1
    assert "第1版巡检报告" in chapter.content
    assert write_volume(state, "p", workflow, None, model, sections=["t1"])["failed"] == []
    assert "第1版巡检报告" not in chapter.content
    assert chapter.content.count("第2版巡检报告") == 1
    assert chapter.content.count("交付闭环收束") == 1


def test_table_last_cell_plain_and_unspaced_ordered_continuations_close_precisely():
    plain = """| 故障 | 措施 |
| --- | --- |
| 宕机 | 定位故障
并切换备库 |
| 网络中断 | 切换链路 |
"""
    out = sanitize_markdown(plain)
    assert "| 宕机 | 定位故障；并切换备库 |" in out
    assert "| 网络中断 | 切换链路 |" in out

    ordered = """| 故障 | 措施 |
| --- | --- |
| 宕机 | 1.定位故障
2.切换备库 |
"""
    out = sanitize_markdown(ordered)
    assert "| 宕机 | 1.定位故障；切换备库 |" in out

    closed = """| 故障 | 措施 |
| --- | --- |
| 宕机 | 1. 定位故障 |
1. 归档确认
"""
    out = sanitize_markdown(closed)
    assert "| 宕机 | 1. 定位故障 |" in out
    assert "\n1. 归档确认" in out
    assert "归档确认 |" not in out


def test_table_decimal_thresholds_and_underfilled_row_continue_until_width():
    decimals = """| 指标 | 阈值 |
| --- | --- |
| 响应时间 | 2.5 毫秒
3.5 毫秒为告警阈值 |
"""
    out = sanitize_markdown(decimals)
    assert "2.5 毫秒" in out
    assert "3.5 毫秒为告警阈值" in out
    assert "；5 毫秒为告警阈值" not in out

    three_cols = """| 故障 | 处置 | 复核 |
| --- | --- | --- |
| 宕机 | 1. 定位故障 |
2. 切换备库 | 已复核 |
"""
    out = sanitize_markdown(three_cols)
    row = next(line for line in out.splitlines() if line.startswith("| 宕机 |"))
    assert len([cell for cell in row.strip().strip("|").split("|")]) == 3
    assert "定位故障" in row and "切换备库" in row and row.rstrip().endswith("已复核 |")
    assert "已复核" not in out.replace(row, "")


def test_duplicate_delivery_paragraph_dedupe_resets_at_section_boundaries():
    promise = "我司承诺在服务期内按照招标文件要求完成巡检、记录、复核、报告输出与归档闭环，确保交付物可追溯。"
    markdown = f"""# 1 服务方案

## 1.1 巡检服务

{promise}

## 1.2 应急服务

{promise}

{promise}
"""
    out = sanitize_markdown(markdown)
    assert out.count(promise) == 2
    first = out.index("## 1.1 巡检服务")
    second = out.index("## 1.2 应急服务")
    assert promise in out[first:second]
    assert out[second:].count(promise) == 1


def test_merge_continuation_repeated_table_header_appends_new_rows_without_losing_prior_rows():
    body = """## 1.1 应急处置

| 故障 | 措施 |
| --- | --- |
| 数据库宕机 | 切换备库 |
| 网络中断 | 切换链路 |
| 存储异常 | 隔离卷 |
| 应用假死 | 重启应用 |
| 备份失败 | 重跑备份 |"""
    extra = """| 故障 | 措施 |
| --- | --- |
| 中间件异常 | 重启服务 |
| 主机异常 | 迁移实例 |"""
    merged = _merge_continuation(body, extra)
    rows = [line for line in merged.splitlines() if line.startswith("|") and "---" not in line]
    assert len(rows) == 8  # 表头 + 既有 5 行 + 续写 2 行
    for token in ("数据库宕机", "备份失败", "中间件异常", "主机异常"):
        assert token in merged

    first = "本项目按招标要求建立巡检机制。\n\n巡检步骤如下。\n交付闭环收束：输出报告并归档。"
    rewritten = "本项目按招标要求建立巡检机制。\n\n重新编写的巡检步骤。\n交付闭环收束：输出报告并归档。"
    assert _merge_continuation(first, rewritten) == rewritten
