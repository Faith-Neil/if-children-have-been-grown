# 为什么有这个文件：RAGFlow 只对 PDF（和表格）使用 DeepDOC 版面识别，.doc / .docx 只有文字、没有页码位置。
# 它解决什么问题：招标文件经常是老版 Word。先转成 PDF 再上传，DeepDOC 才能按页还原文字和位置。

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
import tempfile
from typing import Any
from pathlib import Path, PurePosixPath

log = logging.getLogger(__name__)

CONVERT_FAILED = "这份 Word 没能转成 PDF，DeepDOC 无法按页识别版面。请安装 LibreOffice 或 Microsoft Word 后重试。"
_OLE = b"\xd0\xcf\x11\xe0"
_ZIP = b"PK\x03\x04"


DOCX_CORRUPT = "这份 .docx 已损坏或不是合法的 Word 文档（压缩包结构无法读取），请重新导出或另存后上传。"
DOC_LEGACY_BLOCKED = (
    "老式 .doc 需要 LibreOffice 或 Microsoft Word 转换后才能按页识别版面。"
    "请把文件另存为 .docx 或 .pdf 后重新上传，或在服务器安装 LibreOffice 后重试。"
)
NATIVE_DOCX_NOTICE = (
    "当前环境未安装 LibreOffice / Word 或转换不可用，已改用原生 DOCX 解析上传："
    "文字与表格可正常检索，但没有逐页版面位置。安装 LibreOffice 后重新上传可按页精准识别复杂版面。"
)


# Zip Bomb / 解压资源攻击防护（CWE-409）：条目数、声明总量、真实解压量三重上限 + 高压缩比熔断。
# 预算贴合真实政企标书：带大量截图/嵌图的历史标书常达数百条目、解压后上百 MB；
# 压缩比熔断只针对解压体积 ≥1MB 的成员，正常高压缩率小 XML 不误报。
DOCX_MAX_ENTRIES = int(os.environ.get("ICG_DOCX_MAX_ENTRIES", "2000"))
DOCX_MAX_TOTAL_UNCOMPRESSED = int(os.environ.get("ICG_DOCX_MAX_TOTAL_MB", "256")) * 1024 * 1024
DOCX_MAX_MEMBER_BYTES = int(os.environ.get("ICG_DOCX_MAX_MEMBER_MB", "64")) * 1024 * 1024
DOCX_MAX_RATIO = 100.0
DOCX_RATIO_MIN_MEMBER = 1024 * 1024

_WORDPROCESSINGML_DOCUMENT = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}document"


def _read_member_capped(archive: Any, name: str, cap: int) -> bytes | None:
    """流式读取单个 ZIP 成员并累计真实解压字节，超过 cap 立即返回 None（熔断）。"""
    collected = bytearray()
    with archive.open(name) as stream:
        while True:
            piece = stream.read(65536)
            if not piece:
                break
            collected += piece
            if len(collected) > cap:
                return None
    return bytes(collected)


def _document_xml_safe(xml: bytes) -> bool:
    """禁止 DTD / <!ENTITY（XXE 与 Billion Laughs）；正文 XML 必须可解析且根节点为 WordprocessingML document。"""
    head = xml[:4096].upper()
    if b"<!DOCTYPE" in head or b"<!ENTITY" in head:
        return False
    import xml.etree.ElementTree as ET
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return False
    tag = root.tag if isinstance(root.tag, str) else ""
    return tag == _WORDPROCESSINGML_DOCUMENT or tag == "document" or tag.endswith("}document")


# 校验结论：ok=合法；corrupt=结构损坏/正文 XML 非法；over_budget=超出资源安全预算（文档本身未必损坏）。
DOCX_OVER_BUDGET = (
    "这份 .docx 超出安全处理预算（条目或解压体积过大），已按安全口径拒绝。"
    "请把它另存为 .pdf 后上传，或安装 LibreOffice 后改走转换路径。"
)


def inspect_docx_package(data: bytes) -> str:
    """返回 ok / corrupt / over_budget。绝不全量解压所有成员（防 Zip Bomb 资源耗尽）。"""
    import io as _io
    import zipfile
    if not data.startswith(_ZIP):
        return "corrupt"
    try:
        with zipfile.ZipFile(_io.BytesIO(data)) as archive:
            infos = archive.infolist()
            if not infos:
                return "corrupt"
            if len(infos) > DOCX_MAX_ENTRIES:
                return "over_budget"
            declared = sum(max(0, int(info.file_size)) for info in infos)
            if declared > DOCX_MAX_TOTAL_UNCOMPRESSED:
                return "over_budget"
            # 高压缩比熔断只针对解压体积 ≥1MB 的成员：小 XML 天然高压缩率，不算炸弹特征。
            for info in infos:
                if int(info.file_size) >= DOCX_RATIO_MIN_MEMBER and int(info.compress_size) > 0 \
                        and int(info.file_size) / max(1, int(info.compress_size)) > DOCX_MAX_RATIO:
                    return "over_budget"
            if "word/document.xml" not in archive.namelist():
                return "corrupt"
            info = archive.getinfo("word/document.xml")
            if int(info.file_size) > DOCX_MAX_MEMBER_BYTES:
                return "over_budget"
            xml = _read_member_capped(archive, "word/document.xml", DOCX_MAX_MEMBER_BYTES)
            if xml is None or not xml.strip():
                return "corrupt"
            return "ok" if _document_xml_safe(xml) else "corrupt"
    except (zipfile.BadZipFile, ValueError, OSError, RuntimeError):
        return "corrupt"


def valid_docx_package(data: bytes) -> bool:
    """合法 .docx 布尔门面：仅 inspect_docx_package 为 ok 时 True。"""
    return inspect_docx_package(data) == "ok"


def office_magic(suffix: str, data: bytes) -> bool:
    """只有真实 Word 二进制或 docx 压缩包才转换。测试里的纯文本假文件保持原样。"""
    if suffix == ".doc":
        return data.startswith(_OLE)
    if suffix == ".docx":
        return data.startswith(_ZIP)
    return False


def prepare_for_deepdoc(filename: str, data: bytes, diag: dict | None = None) -> tuple[str, bytes] | str | None:
    """Word 原件转为 PDF。None 表示不是 Word，调用方仍上传原件。字符串是失败说明。
    diag 传入 dict 时回填结构化失败原因：converter_missing / timeout / exit_failed。"""
    suffix = PurePosixPath(filename).suffix.lower()
    if suffix not in {".doc", ".docx"} or not office_magic(suffix, data):
        return None
    pdf = convert_office_to_pdf(data, suffix, diag=diag)
    if not pdf:
        return CONVERT_FAILED
    stem = PurePosixPath(filename).stem or "tender"
    return f"{stem}.pdf", pdf


def convert_doc_to_docx(data: bytes, diag: dict | None = None) -> bytes | None:
    """用本地 LibreOffice 将老式二进制 .doc 转成 .docx；失败返回 None。"""
    if not office_magic(".doc", data):
        return None
    binary = _soffice()
    if not binary:
        if diag is not None:
            diag["reason"] = "converter_missing"
        return None
    with tempfile.TemporaryDirectory(prefix="icg-docx-") as folder:
        directory = Path(folder)
        source = directory / "source.doc"
        target = directory / "source.docx"
        source.write_bytes(data)
        profile = directory / "lo-profile"
        try:
            result = subprocess.run(
                [binary, f"-env:UserInstallation={profile.as_uri()}", "--headless", "--norestore",
                 "--convert-to", "docx", "--outdir", str(directory), str(source)],
                timeout=180, capture_output=True, check=False,
            )
        except subprocess.TimeoutExpired:
            log.warning("libreoffice docx conversion timed out")
            if diag is not None:
                diag["reason"] = "timeout"
            return None
        except OSError as exc:
            log.warning("libreoffice docx conversion failed: %s", type(exc).__name__)
            if diag is not None:
                diag["reason"] = "exit_failed"
            return None
        if result.returncode != 0:
            log.warning("libreoffice docx conversion exited %s", result.returncode)
            if diag is not None:
                diag["reason"] = "exit_failed"
            return None
        if target.is_file() and target.stat().st_size > 0:
            converted = target.read_bytes()
            if converted.startswith(_ZIP):
                return converted
        if diag is not None and "reason" not in diag:
            diag["reason"] = "exit_failed"
        return None


def convert_office_to_pdf(data: bytes, suffix: str, diag: dict | None = None) -> bytes | None:
    with tempfile.TemporaryDirectory(prefix="icg-office-") as folder:
        directory = Path(folder)
        source = directory / f"source{suffix}"
        source.write_bytes(data)
        target = directory / "source.pdf"
        if _libreoffice(source, directory, diag) and target.is_file() and target.stat().st_size > 0:
            return target.read_bytes()
        if sys.platform == "win32" and _word(source, target, diag) and target.is_file() and target.stat().st_size > 0:
            return target.read_bytes()
        if diag is not None and "reason" not in diag:
            # 两条转换路径都没真正执行（无 soffice 且非 Windows Word 环境）：转换器缺失。
            diag["reason"] = "converter_missing"
        return None


def _soffice() -> str | None:
    # 显式环境变量优先：服务器自定义安装路径不进 PATH 时（如绿色版/非默认目录）也能用。
    configured = (os.environ.get("ICG_SOFFICE_PATH") or "").strip().strip('"')
    if configured and Path(configured).is_file():
        return configured
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return found
    candidates = (
        Path(r"C:\Program Files\LibreOffice\program\soffice.exe"),
        Path(r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"),
        Path("/usr/bin/soffice"),
        Path("/usr/lib/libreoffice/program/soffice"),
    )
    for path in candidates:
        if path.is_file():
            return str(path)
    return None


def _libreoffice(source: Path, directory: Path, diag: dict | None = None) -> bool:
    binary = _soffice()
    if not binary:
        return False
    profile = directory / "lo-profile"
    try:
        result = subprocess.run(
            [binary, f"-env:UserInstallation={profile.as_uri()}", "--headless", "--norestore",
             "--convert-to", "pdf", "--outdir", str(directory), str(source)],
            timeout=180, capture_output=True, check=False,
        )
    except subprocess.TimeoutExpired:
        log.warning("libreoffice pdf conversion timed out")
        if diag is not None:
            diag["reason"] = "timeout"
        return False
    except OSError as exc:
        log.warning("libreoffice pdf conversion failed: %s", type(exc).__name__)
        if diag is not None:
            diag["reason"] = "exit_failed"
        return False
    if result.returncode != 0:
        log.warning("libreoffice pdf conversion exited %s", result.returncode)
        if diag is not None:
            diag["reason"] = "exit_failed"
        return False
    return True


def _word(source: Path, target: Path, diag: dict | None = None) -> bool:
    script = (
        "$ErrorActionPreference = 'Stop'; "
        "$word = New-Object -ComObject Word.Application; "
        "try { "
        "$word.Visible = $false; $word.DisplayAlerts = 0; "
        "$doc = $word.Documents.Open($env:ICG_OFFICE_SRC, $false, $true); "
        "$doc.ExportAsFixedFormat($env:ICG_OFFICE_PDF, 17); "
        "$doc.Close($false) "
        "} finally { $word.Quit() }"
    )
    env = os.environ.copy()
    env["ICG_OFFICE_SRC"] = str(source)
    env["ICG_OFFICE_PDF"] = str(target)
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            timeout=180, capture_output=True, check=False, env=env,
        )
    except subprocess.TimeoutExpired:
        log.warning("word pdf conversion timed out")
        if diag is not None:
            diag["reason"] = "timeout"
        return False
    except OSError as exc:
        log.warning("word pdf conversion failed: %s", type(exc).__name__)
        if diag is not None:
            diag["reason"] = "exit_failed"
        return False
    if result.returncode != 0:
        log.warning("word pdf conversion exited %s", result.returncode)
        if diag is not None:
            diag["reason"] = "exit_failed"
        return False
    return True
