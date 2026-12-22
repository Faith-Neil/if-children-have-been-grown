# 为什么有这个文件：锁定 ISSUE-084 跨章动态锚点 [[ref:task_id]] 解析与断链扫描契约。
# 它解决什么问题：防止目录重排后章号漂移导致静态引用断链，防止导出稿残留内部锚点，
# 并保证外部文献（招标文件/合同/标准）引用不被误判为断链。

from icg.domain.section_refs import (
    format_section_ref,
    resolve_section_refs,
    scan_internal_section_refs,
)


def _outline_v1():
    return {
        "headings": [
            {"level": 1, "number": "1", "title": "项目理解", "task_id": "task_1"},
            {"level": 2, "number": "1.1", "title": "项目背景", "task_id": "task_1_1"},
            {"level": 2, "number": "1.2", "title": "需求分析", "task_id": "task_1_2"},
            {"level": 1, "number": "2", "title": "技术方案", "task_id": "task_2"},
            {"level": 2, "number": "2.1", "title": "总体架构", "task_id": "task_2_1"},
            {"level": 2, "number": "2.2", "title": "高可用设计", "task_id": "task_2_2"},
            {"level": 3, "number": "2.2.1", "title": "集群部署", "task_id": "task_2_2_1"},
        ]
    }


def _outline_v2_reordered():
    return {
        "headings": [
            {"level": 1, "number": "1", "title": "技术方案", "task_id": "task_2"},
            {"level": 2, "number": "1.1", "title": "总体架构", "task_id": "task_2_1"},
            {"level": 2, "number": "1.2", "title": "高可用设计", "task_id": "task_2_2"},
            {"level": 3, "number": "1.2.1", "title": "集群部署", "task_id": "task_2_2_1"},
            {"level": 1, "number": "2", "title": "项目理解", "task_id": "task_1"},
            {"level": 2, "number": "2.1", "title": "项目背景", "task_id": "task_1_1"},
        ]
    }


class TestFormatSectionRef:
    def test_format_section_ref_returns_anchor(self):
        assert format_section_ref("task_1") == "[[ref:task_1]]"
        assert format_section_ref("task_2_2_1") == "[[ref:task_2_2_1]]"


class TestResolveSectionRefs:
    def test_resolve_valid_task_id_replaces_with_number(self):
        outline = _outline_v1()
        text = "相关机制详见第 [[ref:task_2_2]] 节。"
        resolved, audit = resolve_section_refs(text, outline)
        assert resolved == "相关机制详见第 2.2 节。"
        assert audit == []

    def test_resolve_after_reorder_updates_to_new_number(self):
        outline_v2 = _outline_v2_reordered()
        text = "相关机制详见第 [[ref:task_2_2]] 节。"
        resolved, audit = resolve_section_refs(text, outline_v2)
        assert resolved == "相关机制详见第 1.2 节。"
        assert audit == []

    def test_resolve_deleted_section_falls_back_to_safe_text(self):
        outline = _outline_v1()
        text = "相关机制详见第 [[ref:task_9_9]] 节。"
        resolved, audit = resolve_section_refs(text, outline)
        assert "[[ref:" not in resolved
        assert "相关章节" in resolved
        assert len(audit) == 1
        assert audit[0]["kind"] == "dangling_anchor"
        assert audit[0]["task_id"] == "task_9_9"

    def test_resolve_collapses_duplicate_measure_words(self):
        outline = _outline_v1()
        text = "详见第 [[ref:task_2_2]] 节。"
        resolved, _ = resolve_section_refs(text, outline)
        assert resolved == "详见第 2.2 节。"
        assert "第 第" not in resolved
        assert "节 节" not in resolved

    def test_resolve_multiple_refs_in_one_text(self):
        outline = _outline_v1()
        text = "架构见 [[ref:task_2_1]]，高可用见 [[ref:task_2_2]]。"
        resolved, audit = resolve_section_refs(text, outline)
        assert "2.1" in resolved
        assert "2.2" in resolved
        assert "[[ref:" not in resolved
        assert audit == []

    def test_resolve_empty_text_returns_empty(self):
        resolved, audit = resolve_section_refs("", _outline_v1())
        assert resolved == ""
        assert audit == []

    def test_resolve_no_outline_falls_back_for_all(self):
        text = "详见 [[ref:task_1]]。"
        resolved, audit = resolve_section_refs(text, {})
        assert "[[ref:" not in resolved
        assert len(audit) == 1

    def test_resolve_for_docx_hyperlink_preserves_markup(self):
        text = "详见第 [[ref:task_2_2]] 节。"
        resolved, audit = resolve_section_refs(text, _outline_v1(), for_docx_hyperlink=True)
        assert resolved == text
        assert audit == []

    def test_resolve_no_leak_of_anchor_in_output(self):
        outline = _outline_v1()
        text = "A [[ref:task_1]] B [[ref:task_x]] C"
        resolved, _ = resolve_section_refs(text, outline)
        assert "[[ref:" not in resolved


class TestScanInternalSectionRefs:
    def test_scan_valid_reference_is_not_broken(self):
        outline = _outline_v1()
        content = "总体架构设计详见第 2.1 节。"
        results = scan_internal_section_refs(content, outline)
        assert len(results) == 1
        assert results[0]["valid"] is True
        assert "broken" not in results[0]

    def test_scan_missing_section_marks_broken(self):
        outline = _outline_v1()
        content = "备用方案详见第 5.3 节。"
        results = scan_internal_section_refs(content, outline)
        assert len(results) == 1
        assert results[0]["valid"] is False
        assert results[0].get("broken") is True

    def test_scan_external_tender_document_exempted(self):
        outline = _outline_v1()
        content = "根据招标文件第 3.2 节的要求，我们提供如下方案。"
        results = scan_internal_section_refs(content, outline)
        assert len(results) == 1
        assert results[0].get("exempt") is True
        assert results[0].get("exempt_prefix") == "招标文件"
        assert "broken" not in results[0]

    def test_scan_external_contract_exempted(self):
        outline = _outline_v1()
        content = "合同第 4.1 节约定的服务期限为准。"
        results = scan_internal_section_refs(content, outline)
        assert len(results) == 1
        assert results[0].get("exempt") is True
        assert results[0].get("exempt_prefix") == "合同"

    def test_scan_external_standard_exempted(self):
        outline = _outline_v1()
        content = "依据 GB 标准第 2.3 节执行测试。"
        results = scan_internal_section_refs(content, outline)
        assert len(results) == 1
        assert results[0].get("exempt") is True

    def test_scan_multiple_refs_mixed(self):
        outline = _outline_v1()
        content = "架构见第 2.1 节。招标文件第 9.9 节另有规定。备用见第 8.8 节。"
        results = scan_internal_section_refs(content, outline)
        assert len(results) == 3
        valid = [r for r in results if r.get("valid") and not r.get("exempt")]
        broken = [r for r in results if r.get("broken")]
        exempt = [r for r in results if r.get("exempt")]
        assert len(valid) == 1
        assert len(broken) == 1
        assert len(exempt) == 1

    def test_scan_empty_content_returns_empty(self):
        assert scan_internal_section_refs("", _outline_v1()) == []

    def test_scan_no_refs_returns_empty(self):
        assert scan_internal_section_refs("纯中文叙述无节号引用。", _outline_v1()) == []

    def test_scan_three_level_section_ref(self):
        outline = _outline_v1()
        content = "集群部署详见第 2.2.1 节。"
        results = scan_internal_section_refs(content, outline)
        assert len(results) == 1
        assert results[0]["section_ref"] == "2.2.1"
        assert results[0]["valid"] is True

    def test_scan_single_number_top_level_section_ref(self):
        outline = _outline_v1()
        content = "详细流程见第 4 节。"
        results = scan_internal_section_refs(content, outline)
        assert len(results) == 1
        assert results[0]["section_ref"] == "4"
        assert results[0]["valid"] is False
        assert results[0].get("broken") is True

    def test_scan_single_number_top_level_valid_ref(self):
        outline = _outline_v1()
        content = "详细流程见第 2 节。"
        results = scan_internal_section_refs(content, outline)
        assert len(results) == 1
        assert results[0]["section_ref"] == "2"
        assert results[0]["valid"] is True
        assert "broken" not in results[0]

    def test_scan_single_number_external_ref_still_exempted(self):
        outline = _outline_v1()
        content = "招标文件第 4 节另有规定。"
        results = scan_internal_section_refs(content, outline)
        assert len(results) == 1
        assert results[0].get("exempt") is True
        assert "broken" not in results[0]

    def test_scan_exempt_window_boundary(self):
        outline = _outline_v1()
        # 白名单词距引用超过 20 字，不应豁免
        content = "招标文件规定了很多内容，包括但不限于各种条款，详见第 9.9 节。"
        results = scan_internal_section_refs(content, outline)
        assert len(results) == 1
        assert "exempt" not in results[0]
        assert results[0].get("broken") is True
