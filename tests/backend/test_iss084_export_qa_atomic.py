# 为什么有这个文件：锁定 ISSUE-084 PR-3 导出结构 QA 四层白名单与 blob `.tmp` 原子落盘契约。
# 它解决什么问题：坏 docx、章节丢失/跳号、内部锚点或超长占位符不得进入下载快照；
# 工程指令/产品词/缩写/本标原文拉丁词不得被误杀，校验失败的临时文件必须清理。

import os
from io import BytesIO
from zipfile import ZipFile

import pytest

from icg.domain.domain import Export
from icg.domain.export_batch import ExportRenderError, render_batch
from icg.domain.export_qa import docx_validator, isolated_latin_warnings, validate_docx_file, verify_docx_structure
from icg.infra.blob_store import blob_dir, get_blob, put_blob
from icg.infra.docx_style import build_docx


def _docx(content: str) -> bytes:
    return build_docx(Export("", "", 1, "", "", "qa.docx", "合成项目", content))


def _valid_outline() -> dict:
    return {"headings": [
        {"number": "1", "title": "总体方案"},
        {"number": "1.1", "title": "巡检安排"},
        {"number": "1.2", "title": "应急响应"},
        {"number": "2", "title": "服务保障"},
    ]}


def test_verify_docx_structure_accepts_continuous_numbering_and_collects_precise_latin_warnings():
    content = "\n".join([
        "# 1 总体方案",
        "中文叙述使用 MON_GET_DATABASE、SQL0964C、APT_CONFIG_FILE、ORA-01555、v$session、SHA-256 与 ISO27001。",
        "中文叙述使用 SLA、CMDB、RTO/RPO、sqlplus、kubectl、WebLogic 和 OceanBase，但 provide ensure management according 应提示。",
        "## 1.1 巡检安排",
        "正文。",
        "## 1.2 应急响应",
        "正文。",
        "# 2 服务保障",
        "正文。",
    ])
    result = verify_docx_structure(_docx(content), _valid_outline(), {})
    assert result["ok"] is True
    assert result["heading_count"] == 4
    tokens = {item["token"] for item in result["isolated_latin_warnings"]}
    assert {"provide", "ensure", "management", "according"} <= tokens
    assert not {"MON_GET_DATABASE", "SQL0964C", "APT_CONFIG_FILE", "ORA-01555", "SHA-256", "ISO27001", "SLA", "CMDB", "RTO/RPO", "sqlplus", "kubectl", "WebLogic", "OceanBase"} & tokens


def test_isolated_latin_whitelist_includes_tender_source_and_target_model_terms():
    workflow = {
        "files": {"f1": {"pages": ["招标文件要求兼容 GaussDB 与 openEuler 平台。"]}},
        "global_fact_sheet": {"target_models": ["KingbaseES"]},
    }
    warnings = isolated_latin_warnings("我们按本标要求适配 GaussDB、openEuler 与 KingbaseES，但 according 不应残留。", workflow)
    assert [item["token"] for item in warnings] == ["according"]


@pytest.mark.parametrize("content,expected", [
    ("# 1 总体方案\n\n## 1.1 巡检安排\n\n## 1.3 跳号章节\n", "跳号"),
    ("# 1 总体方案\n\n### 1.1.1 悬空章节\n", "悬空"),
])
def test_verify_docx_structure_hard_blocks_numbering_jump_and_dangling_level(content, expected):
    with pytest.raises(ExportRenderError) as caught:
        verify_docx_structure(_docx(content), None, {})
    assert "导出结构 QA 未通过：章节标题缺失或编号跳号" in str(caught.value)
    assert expected in str(caught.value)


def test_verify_docx_structure_hard_blocks_missing_outline_heading_in_order():
    content = "# 1 总体方案\n\n## 1.1 巡检安排\n正文"
    with pytest.raises(ExportRenderError, match="章节标题缺失"):
        verify_docx_structure(_docx(content), _valid_outline(), {})


@pytest.mark.parametrize("marker", ["[[ref:task_1", "[标:source]", "[片:fragment]", "[证:evidence]"])
def test_verify_docx_structure_hard_blocks_internal_markers(marker):
    content = "# 1 总体方案\n正文残留 " + marker + "。"
    with pytest.raises(ExportRenderError) as caught:
        verify_docx_structure(_docx(content), None, {})
    assert "内部锚点/引用标记" in str(caught.value)


def test_verify_docx_structure_hard_blocks_long_unresolved_table_placeholder():
    content = "\n".join([
        "# 1 总体方案",
        "| 事项 | 内容 |",
        "| --- | --- |",
        "| 人员 | [表格占位符：拟派项目负责人真实姓名与证书编号] |",
    ])
    with pytest.raises(ExportRenderError, match="超长裸占位符"):
        verify_docx_structure(_docx(content), None, {})


def test_validate_docx_file_rejects_corrupt_zip(tmp_path):
    bad = tmp_path / "broken.docx"
    bad.write_bytes(b"not-a-zip")
    with pytest.raises(ExportRenderError, match="docx"):
        validate_docx_file(bad)


def test_docx_validator_records_nonblocking_latin_audit_in_workflow(tmp_path):
    path = tmp_path / "valid.docx"
    path.write_bytes(_docx("# 1 总体方案\n中文叙述混入 provide 残留。"))
    workflow = {}
    validator = docx_validator(outline=None, workflow=workflow, volume="technical")
    validator(path)
    audit = workflow["export_qa_audit"]["technical"]
    assert audit["ok"] is True
    assert [item["token"] for item in audit["isolated_latin_warnings"]] == ["provide"]


def test_put_blob_fsyncs_validates_then_atomically_replaces_and_cleans_tmp(tmp_path, monkeypatch):
    monkeypatch.setenv("ICG_BLOB_DIR", str(tmp_path))
    fsynced = []
    real_fsync = os.fsync

    def spy_fsync(fd):
        fsynced.append(fd)
        return real_fsync(fd)

    monkeypatch.setattr(os, "fsync", spy_fsync)
    seen = []

    def validator(path):
        seen.append(path)
        assert path.name.startswith(".tmp-")
        assert path.read_bytes() == b"docx-bytes"

    digest = put_blob(b"docx-bytes", validator=validator)
    assert fsynced
    assert len(seen) == 1
    assert get_blob(digest) == b"docx-bytes"
    assert not list(blob_dir().glob("**/.tmp-*"))


def test_put_blob_validator_failure_never_promotes_and_removes_tmp(tmp_path, monkeypatch):
    monkeypatch.setenv("ICG_BLOB_DIR", str(tmp_path))

    def reject(path):
        raise RuntimeError("structure qa failed")

    with pytest.raises(RuntimeError, match="structure qa failed"):
        put_blob(b"broken-docx", validator=reject)
    assert not list(blob_dir().glob("**/.tmp-*"))
    assert not list(blob_dir().glob("*/*"))


def test_render_batch_passes_docx_validator_into_atomic_blob_write(tmp_path, monkeypatch):
    monkeypatch.setenv("ICG_BLOB_DIR", str(tmp_path))
    validated = []

    def validator(path):
        validated.append(path.name)
        assert path.name.startswith(".tmp-")
        with ZipFile(path) as archive:
            assert archive.testzip() is None

    document = {"title": "合成项目", "content": "# 1 总体方案\n正文", "attachments": []}
    entry = {"volume": "technical", "filename": "技术分册.docx"}
    render_batch({"technical": document}, [entry], validators={"technical": validator})
    assert validated
    assert entry["blob"] and entry["docx_sha256"]
    assert not list(blob_dir().glob("**/.tmp-*"))
