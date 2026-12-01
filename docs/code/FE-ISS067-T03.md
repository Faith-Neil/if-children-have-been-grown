为什么有这个文件：解释 FE-ISS067-T03 的代码改动。

# FE-ISS067-T03 代码说明：编辑锁写入容错、检索标签纠偏与降级提示展示

## BE-ISS067-T01 部分（仅 T01）
- `platform_security.py`：新增 `SESSION_TOUCH_MIN_INTERVAL_SECONDS`(60s)、`session_touch_due`、`touch_session`。
- `domain.py authenticate`：`session_expired` 通过后，距上次活动 ≥60s 则事务滑动 `touch_session` —— 超时按「无操作」计（PRD §5.12.1），生成正文/编辑 autosave/正常点击均续期。
- `technical_rag.py`：`_balanced_top_entries` 按 dataset_kind 轮转选取（上限 6），`rag_summary.top` 不再被本标切片占满前 3。

## BE-ISS067-T02 部分（仅 T02）
- `office_pdf.py`：`_soffice()` 增加 `ICG_SOFFICE_PATH` 优先探测；新增 `valid_docx_package`（zipfile 完整性 + word/document.xml）、`DOCX_CORRUPT`/`DOC_LEGACY_BLOCKED`/`NATIVE_DOCX_NOTICE` 文案。
- `kb_admin.py upload`：转换失败分级——合法 .docx 降级原生上传（`parse_fallback=native_docx` 元数据 + `conversion_notice` 响应字段，脱敏预处理链不变）；坏 .docx 422 INVALID_DOCX；老式 .doc 422 FILE_CONVERSION_FAILED 含出路提示。`_migration_upload` 同一分级口径。

## FE-ISS067-T03 部分（仅 T03）
- `EditorPage.tsx`：新增 `acquireForWrite()`，与静默路径同账号容错对齐；`writeDraftWith`/`writeCommitWith` 换用。
- `coverage-live.ts`：新增导出 `ragSourceLabel`（materials/material/products/manuals/fault_cases→资料库族，history→历史标书，tender/空→本标）；`CoverageView.tsx` 浮层换用。
- `KnowledgeBaseAdminPage.tsx`：上传响应含 `conversion_notice` 时展示非阻断 warning 警示条。
