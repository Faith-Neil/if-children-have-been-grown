import sys
from io import BytesIO
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'backend' / 'bid-core'))

from docx import Document
from icg.domain.domain import Export
from icg.domain.technical_section_prompt import SECTION_SYSTEM_V2
from icg.infra.docx_markdown import blocks
from icg.infra.docx_style import DocxMeta, build_docx


def _docx(markdown: str) -> Document:
    data = build_docx(
        Export("e", "", 1, "", "", "f.docx", "t", markdown),
        project_name="合成项目",
        meta=DocxMeta(kind="internal", volume_name="技术分册"),
    )
    return Document(BytesIO(data))


def _heading_texts(doc: Document) -> list[str]:
    return [p.text for p in doc.paragraphs if p.style.name.startswith("Heading")]


SAMPLE = """# 3 运维服务

本节正文。

## 3.1 巡检内容与执行标准

巡检正文。

## 3.5 我方承诺在接到故障通知后第一时间安排工程师进行处理

这段其实是一整句承诺，不是标题。

## 3.3 日常巡检包含设备运行状态、告警信息与容量指标等多项内容如下：

这行以引导语收尾也不是标题。

## 3.9 备份策略

备份正文。
"""


def test_sentence_headings_demoted_and_not_in_docx_headings():
    doc = _docx(SAMPLE)
    headings = _heading_texts(doc)
    joined = "\n".join(headings)
    assert "如下：" not in joined
    assert "第一时间安排工程师" not in joined
    assert all(len(t) <= 24 for t in headings)
    # 降级文本仍在正文（剥掉编号前缀后作为段落保留）
    body = "\n".join(p.text for p in doc.paragraphs)
    assert "我方承诺在接到故障通知后第一时间安排工程师进行处理" in body


def test_sibling_numbering_continuous_no_gaps():
    doc = _docx(SAMPLE)
    nums = [t.split()[0] for t in _heading_texts(doc) if t and t[0].isdigit()]
    children = [n for n in nums if n.startswith("3.")]
    assert children == [f"3.{i}" for i in range(1, len(children) + 1)]


def test_blocks_level_demotion_and_renumber():
    out = blocks(SAMPLE)
    headings = [b.text for b in out if b.kind == "heading"]
    assert "3.1 巡检内容与执行标准" in headings
    assert "3.2 备份策略" in headings  # 原 3.9 重排为 3.2
    assert not any("如下：" in h or "第一时间" in h for h in headings)


def test_legal_short_headings_untouched():
    md = "# 2 服务方案\n\n## 2.1 总体架构\n\n正文。\n\n## 2.2 部署、调试与验收\n\n正文。\n"
    doc = _docx(md)
    headings = _heading_texts(doc)
    assert "2.1 总体架构" in headings and "2.2 部署、调试与验收" in headings


def test_system_prompt_heading_and_table_rules():
    assert "名词短语" in SECTION_SYSTEM_V2 and "管道表格" in SECTION_SYSTEM_V2
