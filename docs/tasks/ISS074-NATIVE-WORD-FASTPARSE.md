为什么有这个文件：把 ISSUE-074 的历史标书 Word 原生快速解析与 RAGFlow 摄入并发热修拆成可独立验收的后端任务卡。

它解决什么问题：明确修复边界是去除上传前 Word→PDF 预转换、保留脱敏预处理、校验 Word 文件合法性，并核验 3 个 ingestor 的生产并发能力；不把总解析耗时未实测的大文件性能写成已完成。

# ISS074-NATIVE-WORD-FASTPARSE：历史标书 Word 原生快速解析任务卡

| 项目 | 内容 |
|---|---|
| 关联 Issue | [ISSUE-074](../../issues/ISSUE-074.md) |
| 登记日期 | 2026-12-04 |
| 版本 | r1 |

<a id="be-iss074-t01"></a>
## BE-ISS074-T01：Word 原生上传快路径与三摄入进程热修

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS074-T01 |
| 状态 | in-review |
| 输入 | 用户明确拍板：不做对照实验，`.doc/.docx` 直接原生快速解析；不得影响脱敏；强行终止并删除正在进行、由 Word 转出的 PDF 解析任务；RAGFlow ingestor 合理调整为 3 个 |
| 目标 | 上传链路变为“原始 Word → 历史标书脱敏/预处理 → 原生 Word 上传 RAGFlow”；合法 `.docx/.doc` 不再预转 PDF；损坏或超预算 `.docx` 仍 422；重建/搬库路径与新上传一致；生产 3 个 ingestor 可并行排队解析 |
| 涉及路径 | `backend/bid-core/icg/domain/kb_admin.py`、`backend/bid-core/icg/domain/kb_preprocess.py`（调用关系核验）、`backend/bid-core/icg/domain/office_pdf.py`（校验函数复用）、`tests/backend/test_kb_admin.py`、`tests/backend/test_iss067_session_lock_docx_degrade.py`、`tests/backend/test_tv_m0_t24_four_datasets_preprocess.py`、RAGFlow docker-compose 运行配置 |
| 验收 | AC-01～AC-07 |
| 依赖 | ISSUE-073 的 rc2 摄入流程绑定兼容修复 |

实施要点：
1. 保留 `preprocess_history_upload` 在 Word 上传前执行，脱敏后的字节才是 RAGFlow 入库字节；不绕过、不后置、不删除该步骤。
2. 删除新上传与搬库路径的 LibreOffice Word→PDF 预转换；`.docx` 使用 DOCX MIME，`.doc` 使用 MS Word MIME。
3. `.docx` 继续使用 `inspect_docx_package` 做 ZIP/OOXML 结构与安全预算校验；`.doc` 继续用魔数识别，伪造内容不得进入 RAGFlow。
4. RAGFlow 4 核 VM 从 1 个 ingestor 调整为 3 个；每个 ingestor 1 个 worker，最多 3 个摄入任务并行，其余排队。
5. 对用户明确授权删除的旧 PDF 解析任务执行 stop/delete；残留进程通过重启 RAGFlow 容器终止，并复核数据库记录消失。
6. 诚实记录小文件真实管道耗时与未覆盖的 10MB/多文件实测限制，不把“去掉 DeepDOC 瓶颈”虚称为“全部解析性能已达标”。
