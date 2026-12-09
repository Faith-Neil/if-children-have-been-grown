# 为什么有这个文件：为知识库测试提供最小合法 DOCX 字节夹具。
# 它解决什么问题：避免继续用纯文本伪装 .docx，同时让进程内 Fake RAGFlow 能从未压缩 ZIP 字节中检索到测试文本。

from __future__ import annotations

import io
import zipfile

WNS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def valid_docx(text: str = "巡检服务方案正文", *, searchable: bool = False) -> bytes:
    """生成结构合法的最小 DOCX。searchable=True 时用 ZIP_STORED，便于假检索服务读到明文 XML。"""
    buffer = io.BytesIO()
    compression = zipfile.ZIP_STORED if searchable else zipfile.ZIP_DEFLATED
    with zipfile.ZipFile(buffer, "w", compression) as archive:
        archive.writestr("[Content_Types].xml", "<?xml version='1.0'?><Types xmlns='x'></Types>")
        archive.writestr(
            "word/document.xml",
            f"<?xml version='1.0'?><w:document xmlns:w='{WNS}'><w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>",
        )
    return buffer.getvalue()
