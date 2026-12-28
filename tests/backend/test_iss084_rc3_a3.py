"""rc3 Part 2: product-specific material, honest budget, and generation fact admission."""
from types import SimpleNamespace

from icg.domain.commitment_ledger import entries_from_workflow
from icg.domain.scope_rules import check_r30, numeric_commitments
from icg.domain.technical_rag_consume import select_for_prompt
from icg.domain.technical_section_prompt import SECTION_SYSTEM_V2, build_section_prompt
from icg.domain.technical_volume import produce_section


def _chunk(cid, product, score, kind="manuals", content=None):
    return {"chunk_id": cid, "name": cid, "dataset_kind": kind, "score": score,
            "meta_fields": {"product_name": product, "product_family": "database"},
            "content": content or f"{product} 日常巡检包括实例状态、日志位置、备份状态与异常处置记录。" * 8,
            "reference_only": kind == "history"}


def test_same_product_wins_before_budget_and_foreign_material_cannot_displace_it():
    workflow = {"global_fact_sheet_snapshot": {"tech_route": "Oracle、达梦、PostgreSQL"}}
    chunks = [_chunk("foreign", "PostgreSQL", 0.99), _chunk("foreign-history", "Oracle", 0.95, "history"),
              _chunk("general", "", 0.90), _chunk("exact", "达梦", 0.35),
              _chunk("exact-history", "达梦", 0.32, "history")]
    selected, audit = select_for_prompt(chunks, section_key="section",
        entry={"title": "达梦巡检", "owned_themes": ["inspection"]}, usage=None, workflow=workflow)
    assert selected["materials"][0]["chunk_id"] == "exact"
    assert selected["history"][0]["chunk_id"] == "exact-history"
    assert not any(item["chunk_id"].startswith("foreign") for values in selected.values() for item in values)
    assert {item["chunk_id"] for item in audit if item["decision"] == "product_mismatch"} == {"foreign", "foreign-"}
    assert "PostgreSQL" not in "".join(item["content"] for values in selected.values() for item in values)


def test_unusable_same_product_does_not_preclude_general_engineering_fallback():
    workflow = {"global_fact_sheet_snapshot": {"tech_route": "达梦"}}
    chunks = [_chunk("short", "达梦", 0.9, content="达梦"),
              _chunk("generic", "", 0.8, content="数据库巡检检查实例运行状态、异常日志并归档处理记录。" * 5)]
    selected, audit = select_for_prompt(chunks, section_key="sec", entry={}, usage=None, workflow=workflow)
    assert [item["chunk_id"] for item in selected["materials"]] == ["generic"]
    assert any(item["chunk_id"] == "short" and item["decision"] == "fragment" for item in audit)


def test_ledger_pretrim_audited_and_never_removes_hard_constraint_or_seventh_anchor():
    phrases = [f"必答要素{x}" for x in "甲乙丙丁戊己庚"]
    ledger = [{"commitment_key": f"technical_spec.{i}", "frozen_value": "工程执行细节和交付物约定" * 10,
               "tier": "T1", "evidence_status": "company_profile"} for i in range(16)]
    prompt, audit = build_section_prompt("工程方法", rows=[], task={}, fact_sheet={}, entry={
        "rendering_genre": "narrative", "required_phrases": phrases, "owned_commitments": ledger})
    assert all(phrase in prompt for phrase in phrases)
    assert "严禁自编任何未在招标原文或上述冻结承诺账本中登记" in prompt
    assert "资质及业绩" in prompt
    assert "冻结承诺账本:block-cap" in audit["trimmed"]
    assert audit["pre_trimmed"]["冻结承诺账本"]["original_chars"] > 700
    assert audit["pre_trimmed"]["冻结承诺账本"]["retained_chars"] <= 700
    assert audit["budget_trimmed"] == []
    assert "正文自然段允许合法闭合的 **核心短语**" in SECTION_SYSTEM_V2
    assert "严禁输出任何字面星号" not in SECTION_SYSTEM_V2
    assert "**加粗**" in prompt


def test_tender_only_and_unrelated_confirmed_facts_do_not_prove_company_qualification():
    rows = {"sla": {"id": "sla", "text": "故障响应不得超过30分钟", "technical_clause": True},
            "cert": {"id": "cert", "text": "投标人持有ISO9001认证证书", "technical_clause": True}}
    workflow = {"requirements": rows,
        "global_fact_sheet_snapshot": {"sla_response": {"value": "30分钟", "source_kind": "tender_clause"}},
        "facts": {"a": {"key": "服务项目名称", "value": "合成项目", "status": "confirmed"}}}
    entries = {e["source_requirement_ids"][0]: e for e in entries_from_workflow(workflow)}
    assert entries["sla"]["evidence_status"] == "tender_only"
    assert entries["cert"]["evidence_status"] == "missing_evidence"
    workflow["certificate_library"] = [{"name": "ISO9001认证证书", "source_tier": "own", "status": "confirmed"}]
    entries = {e["source_requirement_ids"][0]: e for e in entries_from_workflow(workflow)}
    assert entries["cert"]["evidence_status"] == "company_profile"


def test_r30_semantic_numbers_preserves_engineering_example_but_flags_business_promises():
    paragraph = "CPU利用率告警阈值参考80%，查询超时参数设为5秒。承诺故障30分钟内响应，免费延长质保6个月。"
    assert [(item.raw, item.semantic) for item in numeric_commitments(paragraph)] == [
        ("80%", "engineering_reference"), ("5秒", "engineering_reference"), ("30分钟", "sla"), ("6个月", "warranty")]
    chapter = SimpleNamespace(id="c", project_id="p", volume="technical", title="运维方案", content=paragraph)
    project = SimpleNamespace(id="p", company_id="alpha")
    state = SimpleNamespace(chapters={"c": chapter}, projects={"p": project}, workflows={})
    result = check_r30(state, project, {"requirements": {}, "files": {}, "facts": {}})
    issue = next(item for item in result.issues if item["code"] == "EXTRA_NUMERIC_COMMITMENT")
    assert issue["details"]["values"] == ["30分钟", "6个月"]


def test_real_section_writeback_only_admits_supported_contract_numbers_and_capabilities(monkeypatch):
    body = ("我公司按要求在30分钟内响应。另承诺免费延长质保6个月。"
            "我公司已取得原厂授权。依据日志异常分级进行SQL诊断，CPU利用率告警阈值参考80%。\n"
            "| 指标 | 工程参考值 |\n| --- | --- |\n| 查询超时参数 | 5秒 |")
    monkeypatch.setattr("icg.domain.technical_volume._complete_section", lambda *args, **kwargs: body)
    model = SimpleNamespace(is_real_model=True, is_local=True, last_finish_reason="stop")
    row = {"id": "r", "text": "故障响应不得超过30分钟", "technical_clause": True}
    workflow = {"requirements": {"r": row}, "files": {}}
    task = {"task_id": "t", "title": "服务方法"}
    text = produce_section("服务方法", row, model, workflow=workflow, task=task)
    assert "30分钟" in text
    assert "6个月" not in text and "[待商务确认：质保期限]" in text
    assert "原厂授权" not in text and "[待人工补充：企业资质或能力材料]" in text
    assert "SQL诊断" in text and "80%" in text and "5秒" in text
    assert task.get("evidence_gate", {}).get("fact_admission")


def test_capability_admission_rejects_tender_and_untyped_history_even_if_phrase_matches():
    from icg.domain.evidence_gate import EvidenceMaterials
    from icg.domain.technical_volume import _admit_generated_facts

    body = "我公司已取得原厂授权。采用标准接口并保留实施记录。"
    row = {"id": "r", "text": "投标人须取得原厂授权", "technical_clause": True}
    wf = {"requirements": {"r": row}, "files": {"f": {"file_role": "tender", "pages": [row["text"]]}},
          "certificate_library": [{"name": "原厂授权书", "status": "pending"}]}
    for materials in (
        "历史标书：我公司已取得原厂授权",
        EvidenceMaterials("旧方案", [{"source_tier": "own", "text": "旧方案\nsnippet\n我公司已取得原厂授权"}]),
        EvidenceMaterials("采购要求", [{"source_tier": "own", "text": "招标要求\nqualification\n须取得原厂授权"}]),
        EvidenceMaterials("空白模板", [{"source_tier": "own", "text": "原厂授权书模板\nqualification"}]),
        EvidenceMaterials("合作方证书", [{"source_tier": "partner", "text": "原厂授权书\nqualification"}]),
    ):
        result, findings = _admit_generated_facts(body, [row], wf, materials)
        assert "已取得原厂授权" not in result and findings[0]["semantic"] == "private_capability"
    approved = EvidenceMaterials("原厂授权书", [{"source_tier": "own", "text": "原厂授权书\nqualification"}])
    assert _admit_generated_facts(body, [row], wf, approved) == (body, [])
    wf["certificate_library"][0]["status"] = "confirmed"
    assert _admit_generated_facts(body, [row], wf, "") == (body, [])


def test_sla_generation_admission_normalizes_elapsed_days_and_chinese_numerals(monkeypatch):
    from icg.domain.technical_volume import produce_section
    cases = [
        ("一级故障1天内恢复", "一级故障24小时内恢复", False),
        ("故障响应时间不得超过三十分钟", "故障30分钟内响应", False),
        ("故障响应时间不得超过30分钟", "故障三十分钟内响应", False),
        ("故障30秒内响应", "故障三十秒内响应", False),
        ("一级故障1天内恢复", "一级故障48小时内恢复", True),
        ("故障响应时间不得超过三十分钟", "故障四十分钟内响应", True),
        ("一级故障1个工作日内恢复", "一级故障24小时内恢复", True),
        ("一级故障1天内恢复", "一级故障1工作日内恢复", True),
        ("一级故障1个工作日内恢复", "一级故障一工作日内恢复", False),
        ("一级故障30分钟内响应", "一级故障30分钟内到场", True),
        ("一级故障30分钟内响应", "二级故障30分钟内响应", True),
    ]
    for source, generated, rejected in cases:
        body = "我公司承诺" + generated + "，并按要求记录工单及处置过程。及时组织相关职责人员复核结果并归档。"
        monkeypatch.setattr("icg.domain.technical_volume._complete_section", lambda *args, body=body, **kwargs: body)
        model = SimpleNamespace(is_real_model=True, is_local=True, last_finish_reason="stop")
        row = {"id": "r", "text": source, "technical_clause": True}
        task = {"task_id": "t", "title": "服务方法"}
        text = produce_section("服务方法", row, model, workflow={"requirements": {"r": row}}, task=task)
        assert ("[待商务确认：服务时限]" in text) is rejected, (source, generated, text)
        findings = task.get("evidence_gate", {}).get("fact_admission", [])
        assert bool(findings) is rejected
        if not rejected:
            assert generated in text


def test_sla_admission_respects_explicit_general_basis_and_authoritative_scalar():
    from icg.domain.technical_volume import _admit_generated_facts
    row = {"id": "r", "text": "所有故障三十分钟内响应", "technical_clause": True}
    body = "二级故障30分钟内响应。"
    assert _admit_generated_facts(body, [row], {"requirements": {"r": row}}, "") == (body, [])
    sheet = {"global_fact_sheet_snapshot": {"sla_response": {"value": "三十分钟", "source_kind": "manual"}}}
    body = "故障30分钟内响应。"
    assert _admit_generated_facts(body, [], sheet, "") == (body, [])
