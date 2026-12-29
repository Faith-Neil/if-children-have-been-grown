"""RC4 deterministic applicability and claim admission, synthetic/offline only."""
from types import SimpleNamespace

from icg.domain.scope_rules import check_r30
from icg.domain.technical_rag import retrieve_for_section
from icg.domain.technical_rag_consume import (
    render_knowledge_blocks, select_for_prompt,
)
from icg.domain.technical_verifier import verify_sections
from icg.domain.technical_volume import produce_section


def _hit(product, index, kind="materials", score=0.9):
    return SimpleNamespace(
        source_id=f"synthetic-{index}", name=f"synthetic-{index}",
        content=f"{product} 日常巡检包括连接检测、异常日志分析和运行记录归档。" * 12,
        score=score, dataset_kind=kind, reference_only=kind == "history",
        document_id=f"doc-{index}", chunk_ids=[f"chunk-{index}"],
        cite_tag="[片]", meta_fields={"product_name": product} if product else {},
    )


class _Kb:
    def __init__(self, hits):
        self.hits = hits
        self.calls = []

    def search(self, company_id, query, *, limit=4, kinds=None, **kwargs):
        self.calls.append((query, limit))
        return [hit for hit in self.hits if hit.dataset_kind in kinds][:limit], ""


def _workflow():
    return {"global_fact_sheet_snapshot": {"tech_route": "Oracle、PostgreSQL"}}


def test_product_scope_precedes_route_topk_and_persists_consumption_decision():
    hits = [*[_hit("PostgreSQL", i) for i in range(7)], _hit("Oracle", 8, score=0.2),
            _hit("", 9, score=0.8)]
    kb = _Kb(hits)
    wf = _workflow()
    raw, audit = retrieve_for_section(kb, "synthetic", "日常巡检", wf,
                                      section_title="日常巡检", breadcrumb="1 Oracle维护 / 1.1 日常巡检")
    assert audit["product_scope"] == ["oracle"]
    assert any(limit > 7 for _, limit in kb.calls)
    assert any(item["chunk_id"] == "chunk-8" for item in raw)
    assert not any("PostgreSQL" in item["content"] for item in raw)
    selected, audit_rows = select_for_prompt(raw, section_key="s",
        entry={"title": "日常巡检", "path": "1 Oracle维护 / 1.1 日常巡检"},
        usage=None, workflow=wf)
    assert selected["materials"][0]["chunk_id"] == "chunk-8"
    assert any(item.get("source_chunk_id") == "chunk-8" and item["decision"] == "used" for item in audit_rows)
    assert "本公司可写的产品清单" not in render_knowledge_blocks(selected, wf)["materials"]


def test_zero_exact_does_not_authorize_other_product_and_shared_section_is_generic():
    chunks = [
        {"chunk_id": "foreign", "dataset_kind": "manuals", "content": "PostgreSQL 实例巡检与运行日志分析。" * 12},
        {"chunk_id": "generic", "dataset_kind": "manuals", "content": "检查实例运行状态、异常日志与处理记录。" * 12},
        {"chunk_id": "unknown-model", "dataset_kind": "manuals", "meta_fields": {"model": "SyntheticModel-9"},
         "content": "检查设备运行状态及异常日志并保留过程记录。" * 12},
    ]
    for entry in ({"title": "Oracle巡检"}, {"title": "共享沟通机制"}):
        selected, audit = select_for_prompt(chunks, section_key="s", entry=entry, usage=None, workflow=_workflow())
        assert [c["chunk_id"] for c in selected["materials"]] == ["generic"]
        assert sum(a["decision"] == "product_mismatch" for a in audit) == 2


def test_training_duration_and_staff_role_do_not_borrow_same_number(monkeypatch):
    model = SimpleNamespace(is_real_model=True, is_local=True, last_finish_reason="stop")
    row = {"id": "r", "text": "提供2天培训；团队共6人，驻场2人；服务器3台。", "technical_clause": True}
    wf = {"requirements": {"r": row}}
    body = "我公司承诺提供2天培训；驻场6人；服务器3台；交换机3台；另免费培训3天。"
    monkeypatch.setattr("icg.domain.technical_volume._complete_section", lambda *args, **kw: body)
    task = {"task_id": "s"}
    output = produce_section("实施方案", row, model, task=task, workflow=wf)
    assert "2天培训" in output and "服务器3台" in output
    assert "驻场6人" not in output and "交换机3台" not in output and "免费培训3天" not in output
    assert {f["semantic"] for f in task["evidence_gate"]["fact_admission"]} >= {"staff", "asset_quantity", "training_duration"}


def test_partner_claim_needs_current_own_product_evidence(monkeypatch):
    from icg.domain.technical_volume import _admit_generated_facts
    text = "本公司为Oracle金牌经销商。"
    wf = _workflow()
    wf["requirements"] = {"r": {"text": "投标人须为Oracle金牌经销商。"}}
    wf["certificate_library"] = [{"name": "PostgreSQL金牌经销商证书", "status": "confirmed", "source_tier": "own"}]
    assert _admit_generated_facts(text, [], wf, "")[1]
    wf["certificate_library"][0]["name"] = "Oracle金牌经销商证书"
    wf["certificate_library"][0]["expiry_date"] = "2000-01-01"
    assert _admit_generated_facts(text, [], wf, "")[1]
    del wf["certificate_library"][0]["expiry_date"]
    assert _admit_generated_facts(text, [], wf, "") == (text, [])


def test_r30_matches_action_and_training_preserves_engineering_reference():
    wf = {"requirements": {"r": {"text": "提供2天培训，故障1小时内响应。", "chapter_id": "c"}}}
    chapter = SimpleNamespace(id="c", project_id="p", title="服务实施", volume="technical",
        content="采用工程方法。\nCPU告警阈值参考80%，日志分析采用多层过滤。\n承诺2天培训，故障60分钟内响应；另外承诺60分钟内到场。")
    state = SimpleNamespace(chapters={"c": chapter}, workflows={})
    project = SimpleNamespace(id="p", company_id="synthetic")
    result = check_r30(state, project, wf)
    issues = [i for i in result.issues if i["code"] == "EXTRA_NUMERIC_COMMITMENT"]
    assert len(issues) == 1 and issues[0]["details"]["values"] == ["60分钟"]
    assert not any(i["code"] == "SCOPE_PARAGRAPH_WITHOUT_CLAUSE" for i in result.issues)


def test_verifier_warns_other_registered_product_in_scoped_child():
    warnings = verify_sections(_workflow(), [{"key": "s", "title": "巡检", "path": "1 Oracle / 1.1 巡检",
        "body": "检查PostgreSQL实例运行状态、分析日志并记录处置结果。", "rows": []}])["sections"]["s"]
    assert any("跨章节产品" in w for w in warnings)

def test_shared_technical_delivery_can_use_scoped_project_union_but_not_foreign():
    chunks = [
        {"chunk_id": name, "dataset_kind": "manuals", "content": product + " 技术培训涵盖连接检测和异常处置记录。" * 10}
        for name, product in (("a", "Oracle"), ("b", "PostgreSQL"), ("foreign", "MySQL"))
    ]
    selected, audit = select_for_prompt(chunks, section_key="s", entry={"title": "培训实施"},
                                        usage=None, workflow=_workflow())
    assert any(item["chunk_id"] in ("a", "b") for item in selected["materials"])
    assert not any(item["chunk_id"] == "foreign" for item in selected["materials"])
    assert any(row["chunk_id"] == "foreign" and row["decision"] == "product_mismatch" for row in audit)
    narrow, narrow_audit = select_for_prompt(chunks, section_key="s", entry={"title": "Oracle培训"},
                                               usage=None, workflow=_workflow())
    assert [item["chunk_id"] for item in narrow["materials"]] == ["a"]
    assert any(row["chunk_id"] == "b" and row["decision"] == "product_mismatch" for row in narrow_audit)


def test_equal_headcount_cannot_cross_explicit_site_or_staff_role():
    from icg.domain.technical_volume import _admit_generated_facts
    wf = {"requirements": {"r": {"text": "团队6人其中驻场2人。站点A驻场3人。"}}}
    supported = "团队6人，驻场2人。站点A驻场3人。"
    assert _admit_generated_facts(supported, [], wf, "") == (supported, [])
    for text in ("驻场6人。", "站点B驻场3人。", "项目经理6人。"):
        assert _admit_generated_facts(text, [], wf, "")[1]


def test_post_budget_trace_reports_actual_prompt_handle_status(monkeypatch):
    from icg.domain.technical_volume import _section_user
    monkeypatch.setattr("icg.domain.technical_section_prompt.build_section_prompt",
        lambda *args, **kwargs: ("【参考实践 1】 已保留片段", {}))
    wf = {}
    blocks = {"materials": "【参考实践 1】 已保留片段\n【参考实践 2】 被丢弃片段"}
    _section_user("实施", [], {"task_id": "s"}, wf, "", knowledge_blocks=blocks)
    trace = wf["_prompt_budgets"]["s"]["consumed_handles"]
    assert trace["【参考实践 1】"]["status"] == "full"
    assert trace["【参考实践 2】"]["status"] == "not_rendered"


def test_unrelated_negation_does_not_exempt_private_capability():
    from icg.domain.technical_volume import _admit_generated_facts
    assert _admit_generated_facts("本公司已取得原厂授权，项目尚未启动。", [], {}, "")[1]
    negative = "本公司尚未取得原厂授权。"
    assert _admit_generated_facts(negative, [], {}, "") == (negative, [])


def test_nonnumeric_commercial_responsibility_requires_explicit_basis():
    from icg.domain.technical_volume import _admit_generated_facts
    text = "我公司免费提供备机，并终身免费维护。"
    supported = {"requirements": {"r": {"text": "须免费提供备机"}}}
    output, findings = _admit_generated_facts(text, [], supported, "")
    assert "免费提供备机" in output
    assert "终身免费维护" not in output
    assert [item["semantic"] for item in findings] == ["commercial_claim"]


def test_hallucinated_product_heading_never_expands_actual_project_scope():
    hits = [_hit("MySQL", 1), _hit("Oracle", 2), _hit("PostgreSQL", 3), _hit("", 4)]
    wf = _workflow()
    raw, audit = retrieve_for_section(_Kb(hits), "synthetic", "MySQL巡检", wf, section_title="MySQL巡检")
    assert audit["product_scope"] == []
    assert audit["product_scope_reason"] == "explicit_product_outside_trusted_project"
    assert not any(c["chunk_id"] in {"chunk-1", "chunk-2", "chunk-3"} for c in raw)
    foreign = {"chunk_id": "foreign", "dataset_kind": "manuals", "content": "MySQL巡检运行记录归档与异常日志分析。" * 12}
    selected, decisions = select_for_prompt([foreign], section_key="s", entry={"title": "MySQL巡检"},
                                            usage=None, workflow=wf)
    assert not selected["materials"]
    assert decisions[0]["product_scope_reason"] == "explicit_product_outside_trusted_project"


def test_source_backed_product_without_tech_route_is_admissible_but_model_candidate_is_not():
    from icg.domain.technical_rag_consume import _product_scope
    wf = {"requirements": {"r": {"text": "提供 Oracle 数据库维护。", "status": "confirmed"}},
          "global_fact_sheet_snapshot": {"tech_route": {"value": "MySQL", "source_kind": "model_candidate"},
               "fact_sources": {"tech_route": {"value": "MySQL", "source_kind": "model_candidate"}},
               "target_models": ["MySQL"]}}
    assert _product_scope({"title": "Oracle维护"}, wf)[0] == {"oracle"}
    assert _product_scope({"title": "MySQL维护"}, wf)[2] == "explicit_product_outside_trusted_project"
    assert _product_scope({"title": "维护", "own_points": ["MySQL培训"]}, wf)[0] == set()


def test_explicit_product_exclusion_cannot_be_undone_by_inferred_snapshot_or_title():
    from icg.domain.technical_rag_consume import _product_scope
    wf = {"requirements": {"r": {"status": "confirmed", "text": "本项目仅包含 Oracle 数据库维护，不包括 MySQL 产品。"}},
          "global_fact_sheet_snapshot": {"tech_route": "Oracle、MySQL"}}
    assert _product_scope({"title": "Oracle维护", "own_points": [wf["requirements"]["r"]["text"]]}, wf)[0] == {"oracle"}
    assert _product_scope({"title": "MySQL维护"}, wf)[2] == "explicit_product_excluded_by_source"
    raw, audit = retrieve_for_section(_Kb([_hit("MySQL", 1), _hit("Oracle", 2), _hit("", 3)]),
                                      "synthetic", "MySQL运维", wf, section_title="MySQL运维")
    assert audit["product_scope_reason"] == "explicit_product_excluded_by_source"
    assert {c["chunk_id"] for c in raw} <= {"chunk-3"}


def test_negative_action_does_not_exclude_independently_included_product_and_comparator_not_scope():
    from icg.domain.technical_rag_consume import _product_scope
    wf = {"requirements": {"r": {"text": "本项目包含 Oracle 数据库维护；不包括 Oracle 数据迁移。技术选型参考 MySQL。"},
                           "r2": {"text": "Oracle 与 PostgreSQL 相比各有特点。"}},
          "global_fact_sheet_snapshot": {"tech_route": "Oracle、MySQL、PostgreSQL"}}
    assert _product_scope({"title": "Oracle维护"}, wf)[0] == {"oracle"}
    assert not _product_scope({"title": "MySQL维护"}, wf)[0]
    assert not _product_scope({"title": "PostgreSQL维护"}, wf)[0]


def test_current_task_audits_keep_over_twenty_and_replace_only_regenerated_tasks():
    from icg.domain.technical_volume import _merge_current_rag_audits
    outline = {"headings": [{"number": str(i), "level": 1, "title": f"节{i}", "task_id": f"t{i}"} for i in range(1, 31)]}
    old = [{"task_id": f"t{i}", "consumed_handles": {"old": {"source_id": str(i)}}} for i in range(1, 31)]
    old.append({"task_id": "deleted"})
    fresh = [{"task_id": "t3", "consumed_handles": {"new": {"source_id": "updated"}}}]
    merged = _merge_current_rag_audits(old, fresh, outline)
    assert len(merged) == 30
    assert merged[0]["consumed_handles"]["old"]["source_id"] == "1"
    assert merged[2] == fresh[0]
    assert not any(row["task_id"] == "deleted" for row in merged)
