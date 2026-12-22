# 为什么有这个文件：用独立适配器读取上传文件中的真实文字和原文位置。
# 它解决什么问题：不把模型生成的内容当作招标原文，扫描 PDF 与不确定页码明确提示。

from __future__ import annotations

from dataclasses import dataclass, field
from io import BytesIO
from pathlib import PurePosixPath
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

from .domain import DomainError


@dataclass
class ParsedDocument:
    pages: list[str]
    pagination: str
    warnings: list[str] = field(default_factory=list)
    # 扫描件（RAGFlow DeepDOC）逐页文字区域及其位置框，用于原件 PDF 上高亮；文字层 PDF 由浏览器 PDF.js 自己定位
    regions: list[list[dict]] = field(default_factory=list)
    # 分批解析时每批的页码范围 [[起, 止], …]（从 1 起、首尾相接），页面显示“分 N 批”；不分批时为空
    batches: list[list[int]] = field(default_factory=list)


BATCH_PAGES = 200  # 与云端解析服务单次页数上限一致（PRD §5.2.1 规则 1）


def batch_ranges(total: int, size: int = BATCH_PAGES) -> list[list[int]]:
    """把 1..total 页切成首尾相接的若干批：[[1, 200], [201, 400], …]。"""
    return [[start + 1, min(total, start + size)] for start in range(0, total, size)]


def max_pdf_pages() -> int:
    import os
    try:
        return max(1, int(os.environ.get("ICG_PDF_MAX_PAGES", "2000")))
    except ValueError:
        return 2000


class LocalTextParser:
    name = "local-text"
    MAX_EXPANDED_BYTES = 20 * 1024 * 1024

    def parse(self, filename: str, content: bytes) -> ParsedDocument:
        suffix = PurePosixPath(filename).suffix.lower()
        if suffix in (".txt", ".md"):
            try:
                text = content.decode("utf-8-sig")
            except UnicodeDecodeError as error:
                raise DomainError(422, "TEXT_ENCODING", "文本请使用 UTF-8 编码后再上传。") from error
            self._validate_text(text)
            return self._nonempty(ParsedDocument(text.split("\f"), "explicit_form_feed",
                                                 ["文本页码按换页符定位；无换页符时所有原文记为第 1 页。"] ))
        if suffix == ".docx":
            return self._docx(content)
        if suffix == ".pdf":
            return self._pdf(content)
        raise DomainError(422, "FILE_TYPE_UNSUPPORTED", "当前真实解析支持 UTF-8 文本、DOCX 和含文字的 PDF。")

    @staticmethod
    def _validate_text(text: str):
        if any(not (ord(c) in (9, 10, 12, 13) or 32 <= ord(c) <= 0xD7FF
                    or 0xE000 <= ord(c) <= 0xFFFD or 0x10000 <= ord(c) <= 0x10FFFF) for c in text):
            raise DomainError(422, "INVALID_TEXT", "文件含有不能写入 Word 的控制字符。")

    @staticmethod
    def _nonempty(result: ParsedDocument) -> ParsedDocument:
        if not any(page.strip() for page in result.pages):
            raise DomainError(422, "NO_TEXT", "文件中没有可解析的文字。")
        return result

    def _docx(self, content: bytes) -> ParsedDocument:
        namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        try:
            with ZipFile(BytesIO(content)) as archive:
                entries = archive.infolist()
                if len(entries) > 300 or sum(item.file_size for item in entries) > self.MAX_EXPANDED_BYTES:
                    raise DomainError(413, "FILE_EXPANSION_LIMIT", "Word 解压后过大，不能在本地演示中解析。")
                if not {"word/document.xml", "[Content_Types].xml", "_rels/.rels"}.issubset(archive.namelist()):
                    raise DomainError(422, "INVALID_DOCX", "文件不是有效的 DOCX 文档。")
                document = archive.read("word/document.xml")
            if b"<!DOCTYPE" in document.upper() or b"<!ENTITY" in document.upper():
                raise DomainError(422, "INVALID_DOCX", "Word 包含不支持的 XML 声明。")
            root = ElementTree.fromstring(document)
        except (BadZipFile, ElementTree.ParseError, KeyError, RuntimeError) as error:
            raise DomainError(422, "INVALID_DOCX", "无法读取 DOCX 文件结构。") from error
        pages = [""]
        body = root.find(namespace + "body")
        nodes = list(body) if body is not None else list(root)
        for child in nodes:
            if child.tag == namespace + "p":
                self._append_docx_paragraph(child, pages, namespace)
            elif child.tag == namespace + "tbl":
                table_text = self._extract_docx_table(child, namespace)
                if table_text:
                    pages[-1] += table_text + "\n"
            else:
                for paragraph in child.iter(namespace + "p"):
                    self._append_docx_paragraph(paragraph, pages, namespace)
        for page in pages:
            self._validate_text(page)
        return self._nonempty(ParsedDocument(pages, "explicit_docx_breaks_only",
                                             ["DOCX 页码仅按明确分页符定位；未经过 Word 排版，不代表最终印刷页码。"] ))

    @staticmethod
    def _append_docx_paragraph(paragraph: ElementTree.Element, pages: list[str], namespace: str) -> None:
        for element in paragraph.iter():
            if element.tag == namespace + "t":
                pages[-1] += element.text or ""
            elif element.tag == namespace + "tab":
                pages[-1] += "\t"
            elif element.tag == namespace + "br":
                if element.attrib.get(namespace + "type") == "page":
                    pages.append("")
                else:
                    pages[-1] += "\n"
        pages[-1] += "\n"

    @classmethod
    def _extract_docx_table(cls, tbl: ElementTree.Element, namespace: str) -> str:
        """还原 DOCX 表格行列结构，并向下填充 vMerge 纵向合并单元格、展开 gridSpan 横向合并。"""
        vmerge_carry: dict[int, str] = {}
        rendered_rows: list[str] = []
        for tr in tbl.findall(namespace + "tr"):
            col_idx = 0
            cells_out: list[str] = []
            for tc in tr.findall(namespace + "tc"):
                tc_pr = tc.find(namespace + "tcPr")
                span = 1
                vmerge_continue = False
                vmerge_present = False
                if tc_pr is not None:
                    grid_span = tc_pr.find(namespace + "gridSpan")
                    if grid_span is not None:
                        raw_span = grid_span.attrib.get(namespace + "val") or grid_span.attrib.get("val") or "1"
                        try:
                            span = max(1, int(raw_span))
                        except ValueError:
                            span = 1
                    vmerge = tc_pr.find(namespace + "vMerge")
                    if vmerge is not None:
                        vmerge_present = True
                        val = vmerge.attrib.get(namespace + "val") or vmerge.attrib.get("val") or ""
                        vmerge_continue = val != "restart"
                parts: list[str] = []
                for p in tc.findall(namespace + "p"):
                    buf = "".join(el.text or "" for el in p.iter() if el.tag == namespace + "t").strip()
                    if buf:
                        parts.append(buf)
                cell_text = " ".join(parts).strip()
                if vmerge_continue and not cell_text and col_idx in vmerge_carry:
                    cell_text = vmerge_carry[col_idx]
                for offset in range(span):
                    target_col = col_idx + offset
                    if vmerge_present:
                        vmerge_carry[target_col] = cell_text
                    else:
                        vmerge_carry.pop(target_col, None)
                    cells_out.append(cell_text)
                col_idx += span
            # 尾部空单元格也是列位置信息：评分表常见「末尾备注为空」，
            # 若在这里裁掉，下游会把裸数字分值左对齐误当备注列而丢行。
            if any(cells_out):
                rendered_rows.append(" | ".join(cells_out))
        return "\n".join(rendered_rows)

    def _pdf(self, content: bytes) -> ParsedDocument:
        try:
            from pypdf import PdfReader
        except ImportError as error:
            raise DomainError(422, "PDF_ADAPTER_UNAVAILABLE", "PDF 文字读取适配器未安装，请先使用文本或 DOCX。") from error
        try:
            reader = PdfReader(BytesIO(content))
            if reader.is_encrypted:
                raise DomainError(422, "PDF_ENCRYPTED", "加密 PDF 请先提供可读取版本。")
            total = len(reader.pages)
            if total > max_pdf_pages():
                raise DomainError(413, "PDF_PAGE_LIMIT", f"PDF 共 {total} 页，超过本地解析 {max_pdf_pages()} 页的上限，请拆分后上传。")
            # 超过 200 页按页码范围分批提取，再按原页码顺序合并，页码连续（PRD §5.2.1 规则 1、验收 ①）
            ranges = batch_ranges(total) if total > BATCH_PAGES else []
            pages = []
            for first, last in ranges or [[1, total]]:
                pages.extend(reader.pages[index].extract_text() or "" for index in range(first - 1, last))
        except DomainError:
            raise
        except Exception as error:
            raise DomainError(422, "INVALID_PDF", "无法读取 PDF 文件结构。") from error
        if not any(page.strip() for page in pages):
            raise DomainError(422, "OCR_REQUIRED", "此 PDF 没有可提取文字，扫描件需后续接入 OCR；本次未解析成功。")
        for page in pages:
            self._validate_text(page)
        blank = [str(i + 1) for i, page in enumerate(pages) if not page.strip()]
        if blank:
            raise DomainError(422, "OCR_REQUIRED", "PDF 存在无文字页面，不能把部分提取冒充完整解析。", {"pages": blank})
        warnings = [f"共 {len(pages)} 页，按每批 {BATCH_PAGES} 页分 {len(ranges)} 批提取后合并，页码与原件一致。"] if ranges else []
        return self._nonempty(ParsedDocument(pages, "pdf_page_index", warnings, batches=ranges))
