# 为什么有这个文件：锁定 ISSUE-068 RAG 三路消费、冷却、门控、去事实化与用量账本契约。
import sys
sys.path.insert(0, __file__.replace("tests\backend\test_iss068_rag_consumption.py", "backend\bid-core").replace("tests/backend/test_iss068_rag_consumption.py", "backend/bid-core"))

from icg.domain.technical_rag import rag_summary
from icg.domain.technical_rag_consume import is_low_information_fragment, record_usage, render_knowledge_blocks, select_for_prompt, usage_without
from icg.domain.writing_knowledge_prompt import neutralize_history_excerpt


def chunk(cid, kind, content, name="资料", doc="d1"):
    return {"chunk_id": cid, "document_id": doc, "dataset_kind": kind, "name": name, "content": content, "cite_tag": "[片:x]"}


def test_cooldown_gate_fragment_and_usage_regression():
    product = chunk("c1", "products", "产品简介：后台运维支撑工具提供 SQL 诊断、基线审核、故障分析与知识沉淀能力。", "产品简介")
    usage = {"version": 1, "chunks": {}}
    entry = {"role": "core_solution", "owned_themes": ["staffing"]}
    workflow = {}
    for index in range(2):
        selected, injected = select_for_prompt([product], section_key=f"s{index}", entry={"role": "overview", "owned_themes": ["inspection"]}, usage=usage, workflow=workflow)
        assert injected[0]["decision"] == "used"
        usage = record_usage(usage, f"s{index}", selected)
    selected, injected = select_for_prompt([product], section_key="s2", entry={"role": "overview", "owned_themes": ["inspection"]}, usage=usage, workflow=workflow)
    assert injected[0]["decision"] == "cooldown"
    selected, injected = select_for_prompt([product], section_key="s3", entry=entry, usage={"version": 1, "chunks": {}}, workflow=workflow)
    assert injected[0]["decision"] == "gated"
    usage = usage_without(usage, ["s1"])
    assert usage["chunks"]["c1"]["sections"] == ["s0"]


def test_history_neutralization_rendering_and_fragments():
    text = "2024年3月使用MySQL 5.7，30分钟响应，2024Q2完成演练。"
    out = neutralize_history_excerpt(text)
    for token in ("MySQL", "5.7", "30分钟", "2024年3月", "2024Q2"):
        assert token not in out
    assert "〔指标〕" in out and "〔日期〕" in out and "〔本标对应平台〕" in out
    assert is_low_information_fragment("序号 | 姓名 | 年龄 | 身份证 | 专业 | 职称 | 拟派 | 联系电话")
    assert is_low_information_fragment("运维服务期")
    hist = chunk("h1", "history", out, "历史方案")
    selected, injected = select_for_prompt([hist], section_key="s", entry={"owned_themes": ["incident"]}, usage={"version": 1, "chunks": {}}, workflow={})
    assert injected[0]["decision"] in ("used", "low_value")
    blocks = render_knowledge_blocks({"history": [hist]}, {})
    assert "chunk_id" not in blocks.get("history", "")
    assert "公司过往同类服务响应参考" in blocks.get("history", "")
    assert "写法范式" not in blocks.get("history", "")
    assert rag_summary({"history_hits": 1, "material_hits": 2, "injected_counts": {"history": 1}})["injected_counts"] == {"history": 1}


def test_tender_cooldown_exempts_overview_and_point_overlap():
    from icg.domain.technical_rag_consume import select_for_prompt
    chunk = {"chunk_id": "tender-1", "dataset_kind": "tender", "name": "本标切片", "content": "每月开展数据库巡检并保留运行记录，巡检结果供验收核对。"}
    usage = {"version": 1, "chunks": {"tender-1": {"kind": "tender", "document_id": "d", "name": "本标切片", "sections": ["s1", "s2"]}}}
    selected, decisions = select_for_prompt([chunk], section_key="s3", entry={"role": "core_solution", "own_points": ["每月开展数据库巡检并保留运行记录"]}, usage=usage, workflow={})
    assert decisions[0]["decision"] == "used" and selected["tender"]
    selected, decisions = select_for_prompt([chunk], section_key="s3", entry={"role": "core_solution", "own_points": ["完全无关的培训服务"]}, usage=usage, workflow={})
    assert decisions[0]["decision"] == "cooldown" and not selected["tender"]


def test_rule_query_plan_separates_history_style_from_stack_queries():
    from icg.domain.technical_query_plan import plan_section_queries
    plan = plan_section_queries(
        "数据库巡检服务", breadcrumb="运维方案", points=["每月巡检 Oracle 数据库"],
        tech_stack=["Oracle", "Linux", "Redis"], themes=["巡检"], use_llm=False,
    )
    assert plan.source == "rule"
    assert plan.history_queries[0].startswith("巡检")
    assert "Oracle" not in plan.history_queries[0]
    assert plan.product_queries[0].startswith("Oracle Linux")
    assert "Redis" not in plan.product_queries[0]
    assert plan.manual_queries[0].startswith("Oracle Linux")


def test_history_neutralization_replaces_stack_raw_spans_across_case_and_spacing():
    text = "历史方案采用Oracle 19C、Oracle19C、Oracle 11G以及Oracle  19c。"
    out = neutralize_history_excerpt(text, workflow={"files": {}})
    for raw in ("Oracle 19C", "Oracle19C", "Oracle 11G", "Oracle  19c"):
        assert raw not in out
    assert out.count("〔本标对应平台〕") == 4


def test_history_neutralization_does_not_swallow_next_line_numbering():
    text = "巡检对象：Linux\n1. 检查系统日志"
    out = neutralize_history_excerpt(text)
    assert "〔本标对应平台〕\n1. 检查系统日志" in out
    assert "Linux" not in out
    assert "1. 检查系统日志" in out
