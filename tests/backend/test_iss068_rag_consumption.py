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
    blocks = render_knowledge_blocks(selected, {})
    if blocks:
        assert "chunk_id" not in blocks.get("history", "") and "写法范式参考" in blocks.get("history", "")
    assert rag_summary({"history_hits": 1, "material_hits": 2, "injected_counts": {"history": 1}})["injected_counts"] == {"history": 1}
