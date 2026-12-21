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


# ---------------------------------------------------------------- Review 封板回归

class _CondKb(_Kb):
    """记录每次 search 的 metadata_condition 的假库。"""

    def search(self, company_id, query, *, limit=4, kinds=None, metadata_condition=None,
               max_chunks_per_doc=2):
        kind = next(iter(kinds or {"history"}))
        self.calls.append(kind)
        self.conditions.append(metadata_condition)
        return list(self.results.get(kind, [])), ""


def _cond_kb_with_subkinds(results):
    kb = _CondKb(results)
    kb.conditions = []

    class Repo:
        def read(self):
            return SimpleNamespace(service_stores={
                "kb_index": {"alpha": {"datasets": {
                    "history": {"dataset_id": "h"}, "manuals": {"dataset_id": "m"},
                    "fault_cases": {"dataset_id": "f"}, "products": {"dataset_id": "p"}}}}})
    kb.repository = Repo()
    return kb


def test_multi_model_multi_family_first_round_hit():
    """封板#3：多型号 OR + 多产品族不得合成同一 AND 下发；产品族应用侧核对，首轮命中两份规格。"""
    plan = SimpleNamespace(
        history_queries=[], product_queries=["目标型号规格"], manual_queries=[], fault_case_queries=[],
        history_metadata_condition=None, manual_metadata_condition=None, fault_metadata_condition=None,
        product_metadata_condition={"logic": "or", "conditions": [
            {"name": "model", "comparison_operator": "is", "value": "Model-A100"},
            {"name": "model", "comparison_operator": "is", "value": "Model-B200"}]},
    )
    hits = [
        _Hit("products", "specA", 0.9, meta={"model": "Model-A100", "product_family": "database"}, content="甲型号规格正文。" * 40),
        _Hit("products", "specB", 0.9, meta={"model": "Model-B200", "product_family": "middleware"}, content="乙型号规格正文。" * 40),
        _Hit("products", "specX", 0.9, meta={"model": "Model-A100", "product_family": "operating_system"}, content="异族型号规格。" * 40),
    ]
    kb = _cond_kb_with_subkinds({"products": hits})
    chunks, _ = retrieve_dual(kb, "alpha", "型号规格", section_type="operation_maintenance",
                              query_plan=plan, bid_families={"database", "middleware"})
    names = {c["name"] for c in chunks}
    assert {"specA", "specB"} <= names
    assert "specX" not in names
    sent = [c for c in kb.conditions if c]
    assert sent, "首轮应带元数据条件检索"
    for cond in sent:
        assert cond.get("logic") in ("and", "or")
        names_in_cond = {c["name"] for c in cond["conditions"]}
        assert "product_family" not in names_in_cond, "产品族不得并入请求条件"


def test_fault_routing_uses_section_title_not_points():
    """封板#4：节类型仅依据小节标题；要点提「故障」不查 fault_cases，故障标题节正常查。"""
    from icg.domain.technical_rag import retrieve_for_section

    def full_kb():
        return _kb_with_subkinds({k: [_Hit(k, f"{k}-doc", 0.8, content=f"{k} 专用正文内容。" * 40)]
                                  for k in ("history", "manuals", "fault_cases", "products")})

    chunks, audit = retrieve_for_section(
        full_kb(), "alpha", "日常运维", {"files": {}},
        points=["故障处理流程"], section_title="日常运维")
    assert audit["section_type"] == "operation_maintenance"
    assert not any(r["route"] == "fault_cases" for r in audit["routes"])

    chunks2, audit2 = retrieve_for_section(
        full_kb(), "alpha", "网络故障应急预案", {"files": {}},
        section_title="网络故障应急预案")
    assert audit2["section_type"] == "emergency_plan"
    assert any(r["route"] == "fault_cases" for r in audit2["routes"])
    assert any(c["dataset_kind"] == "fault_cases" for c in chunks2)


def test_fault_pick_after_materials_small_case_fits():
    """封板#5：手册先占位，高分大案例超限额被跳过、小案例递补；最终故障占比 ≤20%，资料不空。"""
    chunks = [
        {"chunk_id": "f1", "dataset_kind": "fault_cases", "name": "big", "content": "故障长案例处置过程记录。" * 25, "score": 0.95},
        {"chunk_id": "f2", "dataset_kind": "fault_cases", "name": "small", "content": "故障短案例处置记录。" * 5, "score": 0.9},
        {"chunk_id": "m1", "dataset_kind": "manuals", "name": "manual", "content": "手册标准操作流程内容。" * 30, "score": 0.8},
        {"chunk_id": "h1", "dataset_kind": "history", "name": "hist", "content": "历史服务方案写法参考内容。" * 40, "score": 0.7, "reference_only": True},
    ]
    selected, injected = select_for_prompt(chunks, section_key="s1", entry={}, usage=None, workflow=None)
    assert any(c["dataset_kind"] == "manuals" for c in selected["materials"]), "手册必须注入，不得 0 资料"
    fault = [c for c in selected["materials"] if c["dataset_kind"] == "fault_cases"]
    assert [c["name"] for c in fault] == ["small"]
    knowledge = (sum(len(c["content"]) for c in selected["materials"])
                 + sum(len(c["content"]) for c in selected["history"]))
    fault_chars = sum(len(c["content"]) for c in fault)
    assert fault_chars <= knowledge * 0.2 + 1
    assert any(r.get("decision") == "budget_fault_cap" for r in injected)


def test_history_truncated_to_fill_half_share():
    """封板#6：历史不足 50% 时下一条整块超上限 → 安全截断补足，不整条丢弃。"""
    chunks = [
        {"chunk_id": "m1", "dataset_kind": "manuals", "name": "manual", "content": "手册正文。" * 140, "score": 0.9},
        {"chunk_id": "h1", "dataset_kind": "history", "name": "h1", "content": "历史写法句子甲。" * 60, "score": 0.9, "reference_only": True},
        {"chunk_id": "h2", "dataset_kind": "history", "name": "h2", "content": "历史写法句子乙。" * 60, "score": 0.8, "reference_only": True},
    ]
    selected, _ = select_for_prompt(chunks, section_key="s1", entry={}, usage=None, workflow=None)
    history_chars = sum(len(c["content"]) for c in selected["history"])
    material_chars = sum(len(c["content"]) for c in selected["materials"])
    assert len(selected["history"]) == 2, "第二条历史应被截断保留而非整条丢弃"
    assert history_chars >= (history_chars + material_chars) * 0.5


def test_comprehensive_materials_route_with_subkinds():
    """封板#7：综合 materials 库与 manuals 子库并存时两路都召回；manuals 只查一次不重复。"""
    class Repo:
        def read(self):
            return SimpleNamespace(service_stores={
                "kb_index": {"alpha": {"datasets": {
                    "history": {"dataset_id": "h"}, "materials": {"dataset_id": "mat"},
                    "manuals": {"dataset_id": "m"}, "products": {"dataset_id": "p"}}}}})

    kb = _Kb({
        "history": [_Hit("history", "hist", 0.8, content="历史方案写法内容。" * 40)],
        "materials": [_Hit("materials", "std", 0.8, content="综合库技术标准内容。" * 40)],
        "manuals": [_Hit("manuals", "man", 0.8, content="手册操作规范内容。" * 40)],
        "products": [],
    })
    kb.repository = Repo()
    chunks, audit = retrieve_dual(kb, "alpha", "巡检", section_type="operation_maintenance")
    routes = {r["route"] for r in audit["routes"]}
    assert "materials" in routes and "manuals" in routes
    assert kb.calls.count("manuals") == 1
    names = {c["name"] for c in chunks}
    assert "std" in names and "man" in names


def test_candidate_pool_expanded_before_family_filter():
    """封板#2：启用产品族过滤时候选池放大到 max(top_k*4,12)，先过滤再截断——
    前 3 条全是异族手册、第 4 条才是本标族时必须成功召回第 4 条，而非返回空。"""
    mw = "中间件运维手册的操作步骤与注意事项。" * 30
    db = "数据库运维手册的巡检项目与阈值。" * 30
    hits = [
        _Hit("manuals", "mw-1", 0.95, meta={"product_family": "middleware"}, content=mw),
        _Hit("manuals", "mw-2", 0.93, meta={"product_family": "middleware"}, content=mw),
        _Hit("manuals", "mw-3", 0.91, meta={"product_family": "middleware"}, content=mw),
        _Hit("manuals", "db-1", 0.89, meta={"product_family": "database"}, content=db),
    ]

    class _PagedKb(_CondKb):
        """模拟 RAGFlow 页大小行为：只返回前 limit 条。"""

        def search(self, company_id, query, *, limit=4, kinds=None, metadata_condition=None,
                   max_chunks_per_doc=2):
            kind = next(iter(kinds or {"history"}))
            self.calls.append(kind)
            self.conditions.append(metadata_condition)
            return list(self.results.get(kind, []))[:limit], ""

    kb = _PagedKb({"manuals": hits})
    kb.conditions = []

    class Repo:
        def read(self):
            return SimpleNamespace(service_stores={
                "kb_index": {"alpha": {"datasets": {
                    "history": {"dataset_id": "h"}, "manuals": {"dataset_id": "m"}}}}})
    kb.repository = Repo()
    chunks, audit = retrieve_dual(kb, "alpha", "数据库巡检", section_type="operation_maintenance",
                                  bid_families={"database"})
    assert any(c["name"] == "db-1" for c in chunks), "第 4 条本标族手册必须穿透候选池被召回"
    assert not any(c["name"].startswith("mw-") for c in chunks)


def test_mixed_query_never_classified_as_section_title():
    """封板#4：query 由标题+要点关键词混拼，严禁回退当作标题——
    「日常运维 + 明确容灾目标」即使缺省 section_title 也不得触发 fault_cases。"""
    from icg.domain.technical_rag import retrieve_for_section, section_query

    def full_kb():
        return _kb_with_subkinds({k: [_Hit(k, f"{k}-doc", 0.8, content=f"{k} 专用正文内容。" * 40)]
                                  for k in ("history", "manuals", "fault_cases", "products")})

    query = section_query("日常运维", points=["明确容灾目标"])
    assert "容灾" in query, "混合 query 中确含要点关键词，防止测试退化"
    _, audit = retrieve_for_section(full_kb(), "alpha", query, {"files": {}},
                                    points=["明确容灾目标"], section_title="日常运维")
    assert audit["section_type"] == "operation_maintenance"
    assert not any(r["route"] == "fault_cases" for r in audit["routes"])
    # 缺省标题时按蓝图/空标题分类，query 文本不参与应急判定
    _, audit2 = retrieve_for_section(full_kb(), "alpha", query, {"files": {}},
                                     points=["明确容灾目标"])
    assert audit2["section_type"] != "emergency_plan"


def test_fault_cap_preserves_history_share():
    """封板#5：700 字手册 + 798 字历史 + 140 字故障 → 故障被非历史余额拒收，
    最终 history 占比 ≥50% 且故障占比 ≤20%。"""
    # 注：history 单块存在 600 字块级上限（存量 GROUP_CAPS 设计），798 字历史以两片计入。
    chunks = [
        {"chunk_id": "m1", "dataset_kind": "manuals", "name": "manual",
         "content": "册" * 700, "score": 0.9},
        {"chunk_id": "h1", "dataset_kind": "history", "name": "hist-a",
         "content": "史" * 500, "score": 0.9, "reference_only": True},
        {"chunk_id": "h2", "dataset_kind": "history", "name": "hist-b",
         "content": "料" * 298, "score": 0.85, "reference_only": True},
        {"chunk_id": "f1", "dataset_kind": "fault_cases", "name": "case",
         "content": "障" * 140, "score": 0.95},
    ]
    selected, injected = select_for_prompt(chunks, section_key="s1", entry={}, usage=None, workflow=None)
    history_chars = sum(len(c["content"]) for c in selected["history"])
    material_chars = sum(len(c["content"]) for c in selected["materials"])
    fault_chars = sum(len(c["content"]) for c in selected["materials"]
                      if str(c.get("dataset_kind")) == "fault_cases")
    knowledge = history_chars + material_chars
    assert knowledge > 0
    assert history_chars / knowledge >= 0.5 - 1e-9, f"history {history_chars}/{knowledge}"
    assert fault_chars <= knowledge * 0.2 + 1
