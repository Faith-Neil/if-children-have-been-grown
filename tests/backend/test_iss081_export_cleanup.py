import re
import sys
from io import BytesIO
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'backend' / 'bid-core'))

from docx import Document
from icg.domain.domain import Export
from icg.domain.export_sanitizer import normalize_section_subheadings
from icg.infra.docx_style import DocxMeta, build_docx


def document(content):
    data = build_docx(Export("e", "", 1, "", "", "f.docx", "t", content), project_name="\u5408\u6210\u9879\u76ee", meta=DocxMeta(kind="internal", volume_name="\u6280\u672f\u5206\u518c"))
    return Document(BytesIO(data))


def visible_texts(doc):
    values = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                values.extend(p.text for p in cell.paragraphs)
    return values


def test_bold_italic_multiplication_and_unnumbered_h1_are_clean_in_docx():
    doc = document("# \u6280\u672f\u65b9\u6848\n# \u670d\u52a1\u65b9\u6848\n\u672c\u8282\u5305\u542b**\u52a0\u7c97\u627f\u8bfa**\u4e0e*\u659c\u4f53\u5f3a\u8c03*\uff0c\u670d\u52a1\u7a97\u53e3\u4e3a7*24\uff0c\u5de5\u4f5c\u65f6\u95f4\u4e3a5*8\u3002\n")
    texts = visible_texts(doc)
    scrubbed = [re.sub(r"\d+\*\d+", "", text) for text in texts]
    assert not any("*" in text for text in scrubbed)
    first = next(p for p in doc.paragraphs if p.text == "\u670d\u52a1\u65b9\u6848")
    assert first.style.name != "Heading 1"
    assert any(run.bold for run in first.runs)
    assert any("\u52a0\u7c97\u627f\u8bfa" in p.text for p in doc.paragraphs)
    assert any("\u659c\u4f53\u5f3a\u8c03" in p.text for p in doc.paragraphs)


def test_cross_chapter_numbered_subheading_is_renumbered():
    body = "\u6b63\u6587\u3002\n\n### 2.1.1 \u5de1\u68c0\u7ec4\u7ec7\n\n\u6267\u884c\u5185\u5bb9\u3002\n"
    corrected = normalize_section_subheadings(body, 3)
    assert "### 3.1.1 \u5de1\u68c0\u7ec4\u7ec7" in corrected
    assert "2.1.1" not in corrected
    corrected7 = normalize_section_subheadings(body, 7)
    assert "### 7.1.1 \u5de1\u68c0\u7ec4\u7ec7" in corrected7


def test_overlong_heading_line_does_not_enter_heading3_or_toc():
    tail = "\u7cfb\u7edf\u5efa\u6210\u540e\u6309\u7167\u6708\u5ea6\u8ba1\u5212\u5f00\u5c55\u5de1\u68c0\uff0c\u53d1\u73b0\u5f02\u5e38\u540e\u7acb\u5373\u542f\u52a8\u5904\u7f6e\u6d41\u7a0b\uff0c" * 8
    content = "### 2.1.1 \u5de1\u68c0\u7ec4\u7ec7\u3002" + tail
    doc = document(content)
    heading3 = [p.text for p in doc.paragraphs if p.style.name == "Heading 3"]
    assert not any(len(text) > 60 for text in heading3)
    assert not any(len(text) > 60 and "Heading" in p.style.name for p in doc.paragraphs for text in [p.text])
    assert any(len(p.text) > 100 and p.style.name not in {"Heading 1", "Heading 2", "Heading 3"} for p in doc.paragraphs)
