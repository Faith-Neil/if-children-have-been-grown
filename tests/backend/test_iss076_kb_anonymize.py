# 为什么有这个文件：锁定 ISSUE-076 T03 知识库匿名消费、跨行业隔离、句柄回链与语法无损清洗。
from icg.domain.export_sanitizer import strip_internal_markers
from icg.domain.industry_profile import project_profile, strip_foreign_domain
from icg.domain.knowledge_anonymize import anonymize_selected, doc_title_variants, relink_handles, scrub_names
from icg.domain.technical_rag_consume import render_knowledge_blocks_with_handles, select_for_prompt
from icg.domain.technical_section_prompt import canonical_block_name
from icg.domain.technical_verifier import verify_sections


def test_doc_title_variants_skip_generic_deliverables_but_keep_specific_titles():
    for title in ("系统运维手册", "运维手册", "操作手册", "应急预案", "技术方案", "实施方案", "服务方案"):
        assert doc_title_variants(f"{title}.docx") == [], title
    variants = doc_title_variants("核心数据库专题运维报告V2.0.docx")
    assert any("核心数据库专题运维报告" in item for item in variants)


def test_anonymize_assigns_chinese_handles_and_scrubs_titles():
    selected = {"materials": [
        {"dataset_kind": "materials", "document_id": "d1", "chunk_id": "kb-1", "name": "核心数据库专题运维报告V2.0.docx", "content": "核心数据库专题运维报告提出读写分离策略。"},
    ], "history": [
        {"dataset_kind": "history", "document_id": "h1", "chunk_id": "hh-1", "name": "外项目投标方案.docx", "content": "参照安康市人民医院做法建立巡检机制。"},
    ]}
    grouped, handles = anonymize_selected(selected)
    assert grouped["materials"][0]["anon_handle"] == "【同类服务参考 1】"
    assert grouped["history"][0]["anon_handle"] == "【参考实践 1】"
    assert "核心数据库专题运维报告" not in grouped["materials"][0]["content"]
    blocks, handle_map = render_knowledge_blocks_with_handles(selected)
    assert "核心数据库专题运维报告" not in blocks["materials"]
    assert "【同类服务参考 1】" in blocks["materials"]
    assert handle_map["【同类服务参考 1】"]["source_id"] == "kb-1"


def test_relink_materials_to_source_and_drop_history_handle():
    text = "借鉴【同类服务参考 1】中的成熟策略；参考【参考实践 1】中的流程。"
    out = relink_handles(text, {
        "【同类服务参考 1】": {"source_id": "kb-1", "kind": "materials"},
        "【参考实践 1】": {"source_id": "hh-1", "kind": "history"},
    })
    assert "[片:kb-1]" in out
    assert "hh-1" not in out and "【参考实践" not in out


def test_export_sanitizer_compound_suffixes_leave_grammatical_text():
    out = strip_internal_markers("借鉴[片:kb-1]中的成熟策略，实施读写分离")
    assert out == "成熟策略，实施读写分离"
    assert "如中" not in strip_internal_markers("如[片:kb-1]中SQL执行效率问题")
    assert strip_internal_markers("根据[标:p1]中的要求开展巡检") == "招标文件要求开展巡检"
    assert strip_internal_markers("（本标切片：数据库巡检）按月执行") == "按月执行"
    assert strip_internal_markers("本行需要核对后继续") == "本行需要核对后继续"
    assert strip_internal_markers("[需要核对]") == ""
    assert strip_internal_markers("（需要核对）") == ""


def test_cross_domain_strip_applies_to_history_and_materials():
    workflow = {"files": {"f": {"file_role": "tender", "pages": ["医院门诊、住院、病历与医嘱系统运维。"]}}}
    profile = project_profile(workflow)
    assert profile["industry"] == "medical"
    stripped = strip_foreign_domain("建立分级响应机制。电厂调度并网专用流程应严格执行。", profile)
    assert "电厂" in stripped["removed_terms"]
    assert "分级响应" in stripped["content"]
    chunks = [{"dataset_kind": "history", "chunk_id": "h1", "document_id": "d", "name": "参考", "content": "建立分级响应机制。电厂调度并网专用流程应严格执行。"}]
    selected, audit = select_for_prompt(chunks, section_key="s", entry={}, usage=None, workflow=workflow, industry_profile=profile)
    row = next(item for item in audit if item["chunk_id"] == "h1")
    assert row["decision"] in {"used", "cross_domain"}
    if selected["history"]:
        assert "电厂" not in selected["history"][0]["content"]


def test_leak_warnings_detect_placeholders_internal_names_and_kb_titles():
    workflow = {"rag_usage_ledger": {"chunks": {"c": {"name": "核心数据库专题运维报告V2.0.docx"}}}}
    result = verify_sections(workflow, [{"key": "s", "title": "巡检", "body": "参照相关机构经验，依据核心数据库专题运维报告V2.0开展巡检。", "rows": []}])
    warnings = result["sections"]["s"]
    assert any("占位词" in item for item in warnings)
    assert any("标题泄露" in item for item in warnings)
    clean = verify_sections({}, [{"key": "s", "title": "巡检", "body": "按系统运维手册要求开展巡检。", "rows": []}])
    assert not any("标题泄露" in item for item in clean["sections"]["s"])


def test_block_alias_maps_old_tender_slice_name():
    assert canonical_block_name("本标切片") == "招标原文要点"


def test_scrub_names_does_not_use_desensitized_placeholder():
    out = scrub_names("参照安康市人民医院做法，实施巡检。", ["安康市人民医院"])
    assert "相关机构" not in out and "某甲方" not in out
    assert "安康市人民医院" not in out
