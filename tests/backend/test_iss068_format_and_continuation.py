# 为什么有这个文件：锁定 ISSUE-068 续写双份、元说明、表格结构与 Word 格式根治契约。
# 它解决什么问题：防止 stop 误续写、整节重写误拼接、表格 <br> 炸列、引用块表格丢失和标题双序号复发。
from io import BytesIO
import sys
from xml.etree import ElementTree
from zipfile import ZipFile

sys.path.insert(0, __file__.replace("tests\\backend\\test_iss068_format_and_continuation.py", "backend\\bid-core").replace("tests/backend/test_iss068_format_and_continuation.py", "backend/bid-core"))

from icg.domain.domain import Export
from icg.domain.export_sanitizer import find_format_defects, sanitize_markdown, strip_model_meta_commentary
from icg.domain.technical_volume import (
    _CONTINUE_SYSTEM,
    SECTION_SYSTEM,
    _continuation_is_fresh_section,
    _merge_continuation,
    _trim_broken_tail,
    _unclosed_tail,
    produce_section,
)
from icg.infra.docx_style import DocxMeta, build_docx

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def test_close_markers_and_fresh_section_guard_require_structure():
    assert not _unclosed_tail("本项目建设闭环完成。**")
    assert not _unclosed_tail("依据《招标文件》")
    closed = "依据《招标文件》"
    assert _trim_broken_tail(closed) == closed
    assert _unclosed_tail("服务范围包括巡检、")

    body = "一、服务目标\n" + "本项目建立服务闭环。" * 90 + "\n\n二、服务方式\n已写到半截，"
    short_extra = "一、服务目标\n仅补一句。"
    long_same_shape = "一、服务目标\n" + "本项目建立服务闭环并按招标要求形成完整保障体系。" * 30
    assert _continuation_is_fresh_section(body, short_extra)
    assert len(long_same_shape) > 600
    assert _continuation_is_fresh_section(body, long_same_shape)
    # 纯长度不是独立 OR 条件：没有结构重写信号时，长文本续写必须保留。
    plain_extra = "先把半截补完整。" + "随后补充具体执行动作、记录留痕和复核闭环。" * 40
    assert len(plain_extra) > 600
    assert not _continuation_is_fresh_section("半截正文，", plain_extra)
    assert "随后补充具体执行动作" in _merge_continuation("半截正文，", plain_extra)


def test_stop_finish_reason_never_triggers_continuation_and_cleans_orphan_bold(monkeypatch):
    calls = []

    def fake_complete(model, user, *, on_delta, cancel, profile=None, system=None):
        calls.append(system)
        return "本节按招标要求形成巡检、复核、报告、归档与持续改进闭环，确保服务过程可追溯并跨越小节边界。**"

    class Model:
        last_finish_reason = "stop"
        def suggest(self, *args, **kwargs):
            return "unused"

    monkeypatch.setattr("icg.domain.technical_volume._complete_section", fake_complete)
    monkeypatch.setattr("icg.domain.technical_volume._finish_reason", lambda model: "stop")
    monkeypatch.setattr("icg.domain.technical_volume._local_model", lambda model: True)
    text = produce_section("巡检安排", {"text": "每月巡检"}, Model(), workflow={"global_fact_sheet_snapshot": {}})
    assert len(calls) == 1
    assert "跨越小节边界。" in text
    assert "**" not in text


def test_stop_finish_reason_preserves_paired_bold(monkeypatch):
    calls = []

    def fake_complete(model, user, *, on_delta, cancel, profile=None, system=None):
        calls.append(system)
        return "**巡检执行：**本节按招标要求形成巡检、复核、报告、归档与持续改进闭环，确保服务过程可追溯。"

    class Model:
        last_finish_reason = "stop"
        def suggest(self, *args, **kwargs):
            return "unused"

    monkeypatch.setattr("icg.domain.technical_volume._complete_section", fake_complete)
    monkeypatch.setattr("icg.domain.technical_volume._finish_reason", lambda model: "stop")
    monkeypatch.setattr("icg.domain.technical_volume._local_model", lambda model: True)
    text = produce_section("巡检安排", {"text": "每月巡检"}, Model(), workflow={"global_fact_sheet_snapshot": {}})
    assert len(calls) == 1
    assert "**巡检执行：**" in text


def test_length_finish_reason_uses_continuation_system(monkeypatch):
    calls = []

    def fake_complete(model, user, *, on_delta, cancel, profile=None, system=None):
        calls.append(system)
        # ISSUE-083 PR-2：首轮 System Prompt 升级为 section_system_v2（自称可配），
        # 续写轮仍固定使用 _CONTINUE_SYSTEM；按续写轮特征区分即可。
        if system != _CONTINUE_SYSTEM:
            return "本节先写巡检组织和记录要求，"
        return "随后补充复核、报告输出与归档闭环，确保执行过程完整可追溯。"

    class Model:
        last_finish_reason = "length"
        def suggest(self, *args, **kwargs):
            return "unused"

    monkeypatch.setattr("icg.domain.technical_volume._complete_section", fake_complete)
    monkeypatch.setattr("icg.domain.technical_volume._finish_reason", lambda model: "length")
    monkeypatch.setattr("icg.domain.technical_volume._local_model", lambda model: True)
    text = produce_section("巡检安排", {"text": "每月巡检"}, Model(), workflow={"global_fact_sheet_snapshot": {}})
    assert calls[1] == _CONTINUE_SYSTEM
    assert "巡检组织" in text and "归档闭环" in text


def test_hard_cleaning_quote_table_br_meta_nested_and_placeholders():
    dirty = """> 说明：本节主责输出核心主表，不输出其他主表
> | 场景 | 动作 |
> | --- | --- |
> | 宕机 | 1. 定位<br>2. 切换 |

✅ 主责节核心主表如下
- 7×24小时远程支持：
  - 电话支持
  - 远程诊断
本表因招标文件未明确不输出主表。正文保留〔指标〕。
"""
    assert "主责输出核心主表" not in strip_model_meta_commentary(dirty)
    assert "因招标文件未明确巡检频次，我司按每月一次执行。" in strip_model_meta_commentary("因招标文件未明确巡检频次，我司按每月一次执行。")
    out = sanitize_markdown(dirty)
    assert "> |" not in out
    assert "| 宕机 | 定位；切换 |" in out
    assert "<br>" not in out
    assert "**7×24小时远程支持：**" in out
    assert "  - 电话支持" not in out
    assert "不输出主表" not in out
    assert "〔指标〕" in out  # 只检测，不在导出层编造替代事实
    defects = find_format_defects("正文保留〔指标〕。〔日期〕〔本标对应平台〕")
    assert any("占位符" in item for item in defects)
    assert not any("<br>" in item or "引用块" in item or "嵌套列表" in item for item in find_format_defects(out))


def test_docx_heading_has_outline_without_numbering_and_bold_survives():
    markdown = "# 1 总体方案\n正文\n## 1.1 巡检安排\n正文含**关键承诺**。\n### 1.1.1 日常巡检与维护\n正文。\n"
    data = build_docx(Export("e", "c", 1, "", "", "f.docx", "t", markdown), project_name="合成项目", meta=DocxMeta(kind="internal", volume_name="技术分册"))
    with ZipFile(BytesIO(data)) as archive:
        styles = ElementTree.fromstring(archive.read("word/styles.xml"))
        document = ElementTree.fromstring(archive.read("word/document.xml"))
    headings = [item for item in styles.iter(W + "style") if (item.get(W + "styleId") or "").startswith("Heading")]
    assert headings
    assert all(item.find(f".//{W}numPr") is None for item in headings)
    assert all(item.find(f".//{W}numPr") is None for item in document.iter(W + "p"))
    expected_outline = {"Heading1": "0", "Heading2": "1", "Heading3": "2"}
    for style_id, level in expected_outline.items():
        item = next(item for item in headings if item.get(W + "styleId") == style_id)
        assert item.find(f".//{W}outlineLvl").get(W + "val") == level
    paragraphs = list(document.iter(W + "p"))
    texts = ["".join(node.text or "" for node in para.iter(W + "t")) for para in paragraphs]
    def pstyle(para):
        marker = para.find(f"{W}pPr/{W}pStyle")
        return None if marker is None else marker.get(W + "val")
    body_h3 = [text for para, text in zip(paragraphs, texts) if pstyle(para) == "Heading3"]
    assert sum("1.1.1 日常巡检与维护" in text for text in body_h3) == 1
    assert any(para.find(f".//{W}b") is not None and "关键承诺" in "".join(node.text or "" for node in para.iter(W + "t")) for para in paragraphs)
    assert all("**" not in text for text in texts)
    refs = [node.text or "" for node in document.iter(W + "instrText")]
    assert sum("PAGEREF" in item for item in refs) == 3


def test_table_cell_cleaning_preserves_negative_values_and_decimals():
    from icg.domain.export_sanitizer import normalize_table_cell_breaks
    body = "\n".join([
        "| 指标 | 值 |",
        "| --- | --- |",
        "| 温度 | -10℃ |",
        "| 范围 | -20~60℃ |",
        "| 耗时 | 1.5s |",
        "| 条目 | 1) 正常条目 |",
        "| 项目 | - 列表项 |",
    ])
    out = normalize_table_cell_breaks(body)
    assert "-10℃" in out and "-20~60℃" in out and "1.5s" in out
    assert "正常条目" in out and "列表项" in out


def test_complementary_service_commitment_survives_but_chapter_meta_is_removed():
    legal = "远程支持与驻场服务形成互补，重大故障由驻场工程师在30分钟内响应。"
    meta = "本节与第3章形成互补，主表不在本节展开。"
    assert strip_model_meta_commentary(legal) == legal
    assert "形成互补" not in strip_model_meta_commentary(meta)
    assert not find_format_defects(legal)
    assert find_format_defects(meta)
