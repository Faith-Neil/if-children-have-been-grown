# 为什么有这个文件：核对 ISSUE-083 PR-1 章节路由、库内分位归一与预算配比（S9/S10）。
# 它解决什么问题：路由表数据化后，非故障节不得再查 fault_cases；短切片归一化后不得压过长文档；
# fault_cases ≤ 20% 知识预算；标杆文档同节优先。
from __future__ import annotations

from types import SimpleNamespace

from icg.domain.technical_rag import retrieve_dual, wants_fault_cases
from icg.domain.technical_rag_consume import select_for_prompt


class _Hit:
    def __init__(self, kind, name, score=0.9, meta=None, content="正文" * 80):
        self.source_id = name
        self.name = name
        self.content = content
        self.score = score
        self.dataset_kind = kind
        self.reference_only = kind == "history"
        self.document_id = f"doc-{name}"
        self.chunk_ids = [f"c-{name}"]
        self.cite_tag = "[片]"
        self.meta_fields = meta or {}


class _Kb:
    """按 kinds 返回合成命中的假知识库；repository 缺省（无子库配置走 materials 兼容路）。"""

    def __init__(self, results=None):
        self.results = results or {}
        self.calls = []

    def search(self, company_id, query, *, limit=4, kinds=None, **kwargs):
        kind = next(iter(kinds or {"history"}))
        self.calls.append(kind)
        return list(self.results.get(kind, [])), ""


def _kb_with_subkinds(results):
    """带四物理库配置的假库：read_index 读到 history+manuals+fault_cases+products。"""
    class Repo:
        def read(self):
            return SimpleNamespace(service_stores={
                "kb_index": {"alpha": {"datasets": {
                    "history": {"dataset_id": "h"}, "manuals": {"dataset_id": "m"},
                    "fault_cases": {"dataset_id": "f"}, "products": {"dataset_id": "p"}}}}})
    kb = _Kb(results)
    kb.repository = Repo()
    return kb


def test_fault_cases_only_for_emergency_sections():
    results = {k: [_Hit(k, f"{k}-doc", 0.8, content=f"{k} 专用正文内容。" * 40)]
               for k in ("history", "manuals", "fault_cases", "products")}
    kb = _kb_with_subkinds(results)
    chunks, audit = retrieve_dual(kb, "alpha", "数据库巡检", section_type="operation_maintenance",
                                  allow_fault_cases=False)
    assert "fault_cases" not in kb.calls
    assert not any(c["dataset_kind"] == "fault_cases" for c in chunks)

    kb2 = _kb_with_subkinds(results)
    chunks2, _ = retrieve_dual(kb2, "alpha", "应急预案", section_type="emergency_plan",
                               allow_fault_cases=True)
    assert "fault_cases" in kb2.calls
    assert any(c["dataset_kind"] == "fault_cases" for c in chunks2)


def test_wants_fault_cases_driven_by_route_table():
    assert wants_fault_cases("重大故障应急处置与抢修预案") is True
    assert wants_fault_cases("数据库日常巡检与健康检查") is False
    # 要点文本提到故障也不放行：判定只看节类型（要点只参与节类型推断，不做 haystack 命中）
    assert wants_fault_cases("数据库运维", points=["故障处理流程"], section_type="operation_maintenance") is False
    assert wants_fault_cases("团队介绍", blueprint={"assigned_cases": ["fault_cases"]}) is True


def test_quantile_normalization_keeps_long_doc_above_short_chunk():
    long_content = "数据库健康巡检的标准流程与检查项清单。" * 40
    short_content = "报错"
    history = [_Hit("history", "hist-long", 0.5, content=long_content)]
    manuals = [_Hit("manuals", "manual-short", 0.95, content=short_content)]
    kb = _kb_with_subkinds({"history": history, "manuals": manuals, "products": []})
    chunks, audit = retrieve_dual(kb, "alpha", "巡检", section_type="operation_maintenance")
    by_name = {c["name"]: c for c in chunks}
    assert by_name["manual-short"]["score"] < by_name["hist-long"]["score"]


def test_document_type_boost_and_industry_boost():
    hits = [
        _Hit("history", "boosted", 0.5, meta={"document_type": "service_plan", "industry": "finance"}, content="服务方案内容甲。" * 40),
        _Hit("history", "plain", 0.5, meta={"document_type": "other", "industry": "manufacturing"}, content="普通方案内容乙。" * 40),
    ]
    kb = _kb_with_subkinds({"history": hits})
    chunks, _ = retrieve_dual(kb, "alpha", "运维", section_type="operation_maintenance", bid_industry="finance")
    by_name = {c["name"]: c for c in chunks}
    assert by_name["boosted"]["score"] > by_name["plain"]["score"]


def test_benchmark_tier_prioritized():
    hits = [
        _Hit("history", "benchmark", 0.5, meta={"quality_tier": "benchmark"}, content="标杆方案内容甲。" * 40),
        _Hit("history", "normal", 0.9, meta={"quality_tier": "normal"}, content="普通方案内容乙。" * 40),
    ]
    kb = _kb_with_subkinds({"history": hits})
    chunks, _ = retrieve_dual(kb, "alpha", "运维", section_type="operation_maintenance")
    by_name = {c["name"]: c for c in chunks}
    assert by_name["benchmark"]["score"] > by_name["normal"]["score"]


def test_fault_budget_cap_twenty_percent_in_consume():
    long_text = "故障处置过程与根因分析。" * 40
    chunks = [
        {"chunk_id": "f1", "dataset_kind": "fault_cases", "name": "case1", "content": long_text, "score": 0.9},
        {"chunk_id": "f2", "dataset_kind": "fault_cases", "name": "case2", "content": long_text, "score": 0.5},
        {"chunk_id": "m1", "dataset_kind": "manuals", "name": "manual", "content": "运维手册内容。" * 40, "score": 0.8},
    ]
    selected, injected = select_for_prompt(chunks, section_key="s1", entry={}, usage=None, workflow=None)
    fault_chars = sum(len(c["content"]) for c in selected["materials"] if str(c.get("dataset_kind")) == "fault_cases")
    total = fault_chars + sum(len(c["content"]) for c in selected["materials"] if str(c.get("dataset_kind")) != "fault_cases")
    assert fault_chars <= total * 0.2 + 1 or fault_chars == 0
    assert any(row.get("decision") == "budget_fault_cap" for row in injected)


def test_route_weights_recorded_in_audit():
    kb = _kb_with_subkinds({"history": [_Hit("history", "h", 0.8)], "products": [_Hit("products", "p", 0.8)]})
    _, audit = retrieve_dual(kb, "alpha", "架构", section_type="technical_architecture")
    routes = {r["route"]: r for r in audit["routes"]}
    assert routes["history"]["route_weight"] == 1.0
    assert routes["products"]["route_weight"] == 0.8
    assert "manuals" in routes or routes.get("products")
