# ISSUE-074 验证记录：Word 原生快速解析与摄入并发

| 项目 | 内容 |
|---|---|
| Issue | [ISSUE-074](../../issues/ISSUE-074.md) |
| Task | [BE-ISS074-T01](../tasks/ISS074-NATIVE-WORD-FASTPARSE.md#be-iss074-t01) |
| 验证日期 | 2026-12-04 |
| 验证结论 | 本地定向回归、OpenAPI、生产部署、3 ingestor、原生 DOCX 上传与脱敏前置核验通过；真实 10MB/5～10 文件总吞吐未实测，不得虚标完成 |

## 本地回归

执行：

```bash
PYTHONPATH=backend/bid-core python -m pytest \
  tests/backend/test_kb_admin.py \
  tests/backend/test_iss067_session_lock_docx_degrade.py \
  tests/backend/test_tv_m0_t24_four_datasets_preprocess.py \
  tests/backend/test_iss059_review_hotfix.py -q
```

结果：**37 passed in 48.12s**。

OpenAPI：

```bash
PYTHONPATH=backend/bid-core python backend/bid-core/export_openapi.py --check
```

结果：`[OK] OpenAPI contract (demo-v1.json) is 100% consistent with running FastAPI application.`

## 生产部署核验

- 最终镜像包：`icg-app-word-native.tar.gz`
- SHA-256：`eb5245ba00246b82cbe6accce53b026b9e0023c20d9626f32032ed9af5c7de42`
- 远端哈希一致后 `docker load`；运行镜像 `icg-app:word-native`，源提交 `ada6bc7`。
- 当前容器：`icg-app`，状态 Up。
- 回滚容器保留：`icg-app-pre-word-native-20261204095533`（`icg-app:be24129`），更早的 `764f8f1` 与 `b5debf2` 回滚现场也仍保留。
- `/health` 返回：`production / mysql / persistent=true / single_process=true / healthy=true`。
- 前端 `/` 返回 HTTP 200。
- 容器内代码核验：存在 `ISSUE-074` 与 `inspect_docx_package` 原生快路径。

## RAGFlow ingestor 并发核验

RAGFlow 容器重启后，`ps` 可见 3 个 `bin/ragflow_server --ingestor` 进程。每个 ingestor 日志显示 `Worker pool started with 1 workers`。因此并行上限是 3 个摄入任务；更多文件排队。重启后三个进程 CPU 均回落到约 1% 以下，说明旧 PDF 残留 CPU 任务已终止。

## 旧 PDF 解析任务清理核验

用户明确授权删除的旧文档：`6df92752a80f49b8835dc1041a3b118e`。

操作顺序与事实：

1. RAGFlow stop/delete API 调用返回 HTTP 200。
2. 但一个 ingestor 仍约 100% CPU，说明执行任务仍在进程内残留。
3. 按“强行终止”授权重启 RAGFlow 容器。
4. 重启后 RAGFlow MySQL 中该文档的 `document`、`ingestion_task`、`task` 查询均无记录；旧任务不再占用 CPU。

注意：rc2 删除执行中文档时，API 可能返回 success，同时服务端日志写有 `task ... is executing, cannot be removed`。因此不能只看 HTTP 200，需要复核数据库/文档列表。该语义已写入交付限制。

## 生产原生 DOCX 上传与脱敏核验

用生产容器内真实服务路径上传一个约 1.4KB 的合成最小 DOCX 到 `history`：

- 上传入口耗时约 1.60s。
- RAGFlow 文档名保持 `zz-iss074-native-verify.docx`。
- MIME 为 `application/vnd.openxmlformats-officedocument.wordprocessingml.document`。
- RAGFlow 文档最终完成：`progress=1`、`chunk_num=1`、`process_duration=112.42s`。
- 验证文档在 pipeline 完成后已删除；RAGFlow MySQL 中最终无该 document 记录。
- `kb_index` 最终无验证文件残留，5 个数据集 warning 均为空。

脱敏核验：

- 下载 RAGFlow 实际入库 DOCX 字节并检查 `word/document.xml`，合成原始敏感串 `佛山市中医院`、`LSYY-2024-019`、`186.50万元` 均不存在。
- 同版本代码对同一输入复算，替换结果包含 `[某甲方]`、`[项目编号]`、`[合同金额]` 等占位符。
- 初次自动化检查曾误把 `[某项目]` 当作必须出现的占位符；实际项目编号/金额分别使用更具体的 `[项目编号]` / `[合同金额]` 占位符。该检查口径已纠正，不构成脱敏失败证据。

## 结果解释与未覆盖

1. 本修复消除的是“Word 必须先转 PDF 并进入 DeepDOC 版面分析”的前置瓶颈。原生 DOCX 在 pipeline DSL 中使用 `flatten_media_to_text + remove_toc` 的 Word 解析路径，不再逐页做 DeepDOC。
2. 小文件总管道耗时仍为 112.42s，说明后续 LLM 关键词/元数据抽取、标题切块、tokenizer、embedding 仍占时间。后续如需继续提速，应单独评估这些组件和模型服务，而不是把本卡扩大成无限性能工程。
3. 未上传真实 10MB 用户文件，也未同时进行 5～10 个真实文件压测；不能声称该场景已达标。当前可确认的是：单文件不再走 DeepDOC，最多 3 个摄入任务可并行，其余排队。
4. 未执行完整业务验收：登录、建项、招标解析、矩阵、生成、编辑锁定、检查拦截、两卷导出均不属于本任务。
5. 未在最终 `word-native` 切换前再生成独立数据库快照；当日早些时候的 MySQL/blob 备份与多层回滚容器仍存在。本热修无 schema 变更，blob 已挂载在宿主机，但运维偏差如实记录。

## PR #68 封板回归：历史 `.doc` 脱敏 Fail-Closed 与重建预检（2026-12-07）

针对 Devin Review 的 Critical 安全发现，已补两条防线：

1. 历史标书老式二进制 `.doc` 不再允许未脱敏直接入库。上传与重建迁移均先尝试本地 LibreOffice `--convert-to docx`，转换后的 `.docx` 必须先通过 OOXML 结构/资源预算校验，再执行既有 DOCX 字节脱敏链路；无转换器或转换失败时返回 422 `FILE_CONVERSION_FAILED`，提示另存为 `.docx`，且在触碰 RAGFlow 前 Fail-Closed。
2. 数据集重建迁移恢复对存量 `.docx` 的 `inspect_docx_package` 结构与资源预算预检；损坏或超预算文件在切换/新建数据集前即拒绝，PDF 魔数恢复逻辑不变。

新增/更新回归：无转换器 `.doc` 422 且 RAGFlow 零调用；有转换器时合成采购人/项目名称不进入入库字节且出现脱敏占位符；损坏存量 DOCX 重建不切换数据集；`test_iss067_final_closure.py` 7 passed。状态仍为 in-review。

## PR #68 最终收口：`.doc` 转换件可按真实字节格式重建（2026-12-07）

Devin Review 确认上一轮仍有一个确定性缺陷：历史 `.doc` 首次上传时已转成 ZIP-DOCX 入库，但重建预检仍凭用户原文件名 `.doc` 要求 OLE2 文件头，导致整库无法重建。现已改为同时结合 `upload_name` 与字节魔数识别：ZIP-DOCX 直接做结构与资源预算校验并按 DOCX 迁移；只有字节确为 OLE2 `.doc` 且属于历史标书库时才重新走转换与脱敏链路。端到端回归覆盖“`.doc` 上传成功 → 立即重建 → 新库迁移成功”。状态仍为 in-review。
