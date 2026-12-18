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


# 正式章节标题（# / ## 且 ≤2 段编号）由确认目录生成，偏离表按此编号引用；
# 伪标题与内部子标题用 ### 层级模拟。
SAMPLE = """## 3.1 巡检服务

巡检正文。

### 3.1.5 我方承诺在接到故障通知后第一时间安排工程师进行处理

这段其实是一整句承诺，不是标题。

### 3.1.3 日常巡检包含设备运行状态、告警信息与容量指标等多项内容如下：

这行以引导语收尾也不是标题。

### 3.1.9 巡检频次安排

频次正文。

## 3.2 故障响应

响应正文。偏离表引用：详见第 3.2 节。

### 3.2.2 响应流程

### 3.2.2.1 流程细目

细目正文。

### 3.2.2.3 备用流程细目

备用细目正文。

## 3.3 备份策略

备份正文。
"""


def test_sentence_headings_demoted_and_not_in_docx_headings():
    doc = _docx(SAMPLE)
    headings = _heading_texts(doc)
    joined = "\n".join(headings)
    assert "如下：" not in joined
    assert "第一时间安排工程师" not in joined
    # 降级文本仍在正文（剥掉编号前缀后作为段落保留）
    body = "\n".join(p.text for p in doc.paragraphs)
    assert "我方承诺在接到故障通知后第一时间安排工程师进行处理" in body
    assert "日常巡检包含设备运行状态" in body


def test_official_chapter_headings_never_renumbered():
    doc = _docx(SAMPLE)
    headings = _heading_texts(doc)
    for official in ("3.1 巡检服务", "3.2 故障响应", "3.3 备份策略"):
        assert official in headings
    body = "\n".join(p.text for p in doc.paragraphs)
    assert "详见第 3.2 节" in body


def test_inner_numbering_continuous_and_cascaded():
    out = blocks(SAMPLE)
    headings = [b.text for b in out if b.kind == "heading"]
    assert "3.1.1 巡检频次安排" in headings        # 3.1.9 → 3.1.1
    assert "3.2.1 响应流程" in headings            # 3.2.2 → 3.2.1
    assert "3.2.1.1 流程细目" in headings          # 3.2.2.1 仅父前缀变化也写回
    assert "3.2.1.2 备用流程细目" in headings      # 3.2.2.3 级联并连续重排
    doc = _docx(SAMPLE)
    doc_headings = _heading_texts(doc)
    assert "3.2.1.1 流程细目" in doc_headings
    assert "3.2.1.2 备用流程细目" in doc_headings
    all_text = "\n".join(p.text for p in doc.paragraphs)
    assert "3.2.2.1" not in all_text
    assert "3.2.2.3" not in all_text


def test_legal_short_headings_untouched():
    md = "# 2 服务方案\n\n## 2.1 总体架构\n\n正文。\n\n## 2.2 部署、调试与验收\n\n正文。\n"
    doc = _docx(md)
    headings = _heading_texts(doc)
    assert "2.1 总体架构" in headings and "2.2 部署、调试与验收" in headings


def test_system_prompt_heading_and_table_rules():
    assert "名词短语" in SECTION_SYSTEM_V2 and "管道表格" in SECTION_SYSTEM_V2
