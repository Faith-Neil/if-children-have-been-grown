# BE-ISS074-T01 代码说明

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS074-T01 |
| 关联 Issue | [ISSUE-074](../../issues/ISSUE-074.md) |
| 主要路径 | `backend/bid-core/icg/domain/kb_admin.py` |
| 变更提交 | `c54136b`、`ada6bc7` |

## 设计变化

原实现把 `.doc/.docx` 先送入 `prepare_for_deepdoc`，通过 LibreOffice/本机 Word 转成 PDF，再把 PDF 上传到 RAGFlow。这样可以让 PDF 走 DeepDOC 版面分析，但在 4 核 CPU 的 RAGFlow VM 上，19.7MB 转换 PDF 长时间停在 Parser 阶段，单个 ingestor 持续占用约 1 个 CPU 核。

本任务按用户拍板改为速度优先的固定链路：

```text
原始 Word → 历史标书脱敏/预处理 → Word 合法性校验 → 原生 Word 上传 RAGFlow
```

PDF 文件仍按 PDF 路径上传；本任务不删除 PDF 的 DeepDOC 能力，只是不再把 Word 强行转成 PDF。

## 关键实现

### 1. 上传主路径

`KbAdminService.upload` 中，历史标书仍先执行 `preprocess_history_upload(filename, data, user_meta)`。该步骤返回的字节才是后续入库字节，因此脱敏仍然在 RAGFlow 上传前完成。

随后按后缀分流：

- `.docx`：调用 `inspect_docx_package(data)`。结果不是 `ok` 时按 `over_budget` 或结构损坏返回 422 `INVALID_DOCX`；合法时设置 DOCX MIME。
- `.doc`：调用 `office_magic(".doc", data)` 做复合文档魔数校验；不合法返回 422；合法时设置 `application/msword`。
- 其他类型：保持原逻辑，PDF 不经过本分支。

上传给 RAGFlow 的 `upload_name` 不再改成 `.pdf`，`content_type` 也不再改成 `application/pdf`。

### 2. 数据集重建/搬库路径

`_migration_upload` 与新上传保持同一语义：如果存储字节是 PDF，仍按 PDF 恢复；如果字节是合法 Word，则按原始 `.doc/.docx` 后缀与对应 MIME 恢复，不再补做 LibreOffice 转换。

这样避免重建数据集时新旧两条路径不一致，也避免把 Word 字节错误标记为 PDF。

### 3. 安全与完整性边界

本任务没有删除或弱化以下机制：

- 历史标书上传前去实体化/脱敏；
- `.docx` ZIP/OOXML 结构校验与资源预算校验；
- `.doc` 魔数校验；
- 公司租户数据集隔离；
- RAGFlow pipeline 绑定与元数据写回；
- 上传大小限制。

### 4. 测试适配

此前部分测试用普通文本伪装 `.docx`。原生路径启用后，这类测试数据会被正确拒绝，因此测试夹具改成生成最小合法 DOCX ZIP 包。`test_iss067_session_lock_docx_degrade.py` 的语义也从“转换失败时降级原生 DOCX”更新为“合法 DOCX 直接原生上传、损坏 DOCX 仍 422”。

## 非目标

- 不优化 LLM 元数据抽取、embedding 或 RAGFlow pipeline DSL。
- 不调整上传大小限制。
- 不修改前端交互或 API schema。
- 不声称单个 10MB 文件总耗时可线性下降 3 倍；3 个 ingestor 是吞吐改进。

## PR #68 封板补充：`.doc` 脱敏 Fail-Closed 与重建预检

新增 `convert_doc_to_docx` 使用本地 LibreOffice `--convert-to docx`。历史标书老式 `.doc` 在上传和重建迁移中都必须先转换为 `.docx`，通过统一 `inspect_docx_package` 校验后进入既有 DOCX XML 脱敏链路；无转换器、转换失败或脱敏链路未实际执行时返回 422，不调用 RAGFlow。`_validate_docx_or_raise` 同时供新上传与 `_migration_upload` 使用，恢复重建前的 corrupt/over_budget 分流。

## PR #68 最终收口补充

`_migration_upload` 现在先按下载字节魔数判断真实格式。ZIP-DOCX 不再因为用户原文件名是 `.doc` 而误判为老式 OLE2；只有字节本身具备 OLE2 `.doc` 头时才进入历史标书转换与脱敏链路。
