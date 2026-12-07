为什么有这个文件：登记历史标书 Word 原生快速解析与 RAGFlow 摄入并发热修。

它解决什么问题：集中记录用户拍板的性能修复边界、脱敏前置约束、旧 PDF 任务清理、生产验证证据与尚未覆盖的真实大文件性能限制，避免把“去掉 DeepDOC 瓶颈”误写成“10MB 多文件吞吐已验收”。

# ISSUE-074：历史标书 Word 原生快速解析与摄入并发

| 项目 | 内容 |
|---|---|
| Issue ID | ISSUE-074 |
| 类型 | bug |
| 优先级 | P0 |
| 状态 | in-review |
| 登记日期 | 2026-12-04 |
| 最后更新日期 | 2026-12-04 |
| revision | word-native-fastparse-r2 |
| 关联 Task | [BE-ISS074-T01](../docs/tasks/ISS074-NATIVE-WORD-FASTPARSE.md#be-iss074-t01) |
| 关联 PR | [PR #68](https://github.com/Faith-Neil/if-children-have-been-grown/pull/68)（已创建，未合并） |
| 本地验收 | 通过：37 项定向回归、OpenAPI、生产部署与合成 DOCX 链路核验 |
| 合入 | 未合入 |
| 发布 | 已热修发布到 192.168.35.17：`icg-app:word-native`（源提交 `ada6bc7`），未合并 main |
| 交付说明 | [BE-ISS074-T01 交付](../docs/delivery/BE-ISS074-T01.md) |
| 代码 / 流程解释 | [BE-ISS074-T01 代码说明](../docs/code/BE-ISS074-T01.md) |
| 验证记录 | [iss074-native-word-fastparse-2026-12-04](../docs/testing/iss074-native-word-fastparse-2026-12-04.md) |

## 现象与决定

用户发现上传的是 `.docx`，系统却先转换成 PDF 再解析；约 19.7MB 转换 PDF 在 RAGFlow `v1.0.0-rc2` 的 DeepDOC Parser 阶段长时间运行，进度二十多分钟只从约 21% 到 27% 左右，且未产生 chunk。RAGFlow VM 只有 4 核 CPU，当时只有 1 个 ingestor，单核长期约 100%。

用户明确拍板：

1. 不做原生 Word 与 PDF 对照实验，`.doc/.docx` 直接原生快速解析。
2. 不得影响脱敏等功能。
3. 强行终止并删除正在进行、由 Word 转出的 PDF 解析任务。
4. 合理热修应同时把 ingestor 调到 3 个，使 5～10 个约 10MB Word 文件能并行排队/解析，同时保留 MySQL、Infinity 与系统余量。

## 影响与分流

- 影响范围：知识库历史标书/资料类 Word 上传、数据集重建搬库、RAGFlow 摄入并发运行方式、解析总耗时结构。
- 不影响：公司租户隔离、数据集命名空间、知识库检索范围、上传大小限制、PDF 原文件解析路径、历史标书脱敏前置约束。
- 不纳入：LLM 关键词/元数据抽取提速、embedding 模型提速、RAGFlow pipeline DSL 重写、前端上传交互改造、真实 10MB/5～10 文件压测验收。
- 风险：原生 Word 的版面/页码结构保留能力弱于 PDF+DeepDOC；这是用户明确选择的速度优先策略。后续若复杂表格/版面召回不足，应另立质量议题，不得静默恢复预转换。

## 实施任务与互链

| Task ID | 输入与目标 | 涉及路径 | 验收 | 当前状态 |
|---|---|---|---|---|
| [BE-ISS074-T01](../docs/tasks/ISS074-NATIVE-WORD-FASTPARSE.md#be-iss074-t01) | 用户拍板原生 Word 快路径；保留脱敏；3 ingestor；清理旧 PDF 任务 | `backend/bid-core/icg/domain/kb_admin.py`、知识库预处理/校验测试、RAGFlow 运行配置 | AC-01～AC-07 | in-review |

## 验收条目

| 编号 | 可检查的完成条件 | 结果与证据 |
|---|---|---|
| AC-01 | 明确记录慢速根因：Word 被预转 PDF 后进入 CPU 版 DeepDOC，单 ingestor 单核长期跑满 | 通过：现场进度、进程 CPU、文档大小与 pipeline 证据已记录 |
| AC-02 | 上传链路变为“原始 Word → 历史标书脱敏/预处理 → 原生 Word 上传 RAGFlow” | 通过：代码与生产合成 DOCX 核验，RAGFlow 文件名/MIME 保持 DOCX |
| AC-03 | 脱敏不得被绕过，RAGFlow 入库字节不得含原始敏感串 | 通过：生产入库字节不含合成采购人/编号/金额；同版本复算存在对应占位符 |
| AC-04 | 合法 Word 原生上传；损坏/超预算 `.docx` 与伪造 `.doc` 仍被拒绝 | 通过：37 项定向回归包含相关用例 |
| AC-05 | 数据集重建/搬库路径与新上传一致，不再把 Word 补转 PDF | 通过：`_migration_upload` 原生恢复逻辑与测试适配完成 |
| AC-06 | RAGFlow 运行 3 个 ingestor，旧 PDF 任务被强行终止并清理 | 通过：容器内 3 个 ingestor；旧 document/ingestion_task/task 记录消失，CPU 回落 |
| AC-07 | 生产部署与性能边界如实记录，不虚称真实 10MB 多文件场景已验收 | 通过：`icg-app:word-native` 健康上线；合成小文件 pipeline 112.42s 与未覆盖项已记录 |

## 六份基线 impact 与同步表

| 基线 | impact：有影响 / 无影响 / 待评估及原因 | 更新路径 / 章节 | revision / Issue ID / 日期 | 同步状态 |
|---|---|---|---|---|
| PRD | 无影响：不改变产品范围、角色或知识库业务边界，只调整既有上传解析性能策略 | `docs/PRD.md` 不改 | word-native-fastparse-r2 / ISSUE-074 / 2026-12-04 | 已核对 |
| ROADMAP | 无影响：不改变里程碑或发布顺序 | `docs/ROADMAP.md` 不改 | 同上 | 已核对 |
| ARCHITECTURE | 有影响：Word 原生快路径替代默认 PDF 预转换；3 ingestor 是运行边界 | `docs/ARCHITECTURE.md` RAGFlow 章节 | 同上 | 已同步 |
| TASK_BOARD | 有影响：新增 BE-ISS074-T01 | `docs/TASK_BOARD.md` | 同上 | 已同步为 in-review |
| PROJECT_STATUS | 有影响：记录热修发布、验证与限制 | `docs/PROJECT_STATUS.md` | 同上 | 已同步为 in-review |
| DOCUMENT_INDEX | 有影响：登记 Issue、任务卡、交付、代码说明、验证记录 | `docs/DOCUMENT_INDEX.md` | 同上 | 已同步 |

## 处理与复核记录

| 日期 | revision / 状态 | 完成事实、问题与下一步 | 证据 / 复核人 |
|---|---|---|---|
| 2026-12-04 | word-native-fastparse-r2 / in-review | 用户拍板直接原生解析；完成代码热修、测试适配、镜像发布、3 ingestor 运行、旧 PDF 任务清理和生产合成 DOCX 链路核验；脱敏前置保留。真实 10MB/5～10 文件总吞吐尚未实测，需用户重新上传原 Word 后继续测量 | pytest、OpenAPI、SSH/Docker/RAGFlow MySQL/生产服务核验，主 Agent |

## 本地验收与后续合入发布

- 本地验收结论与日期：2026-12-04 定向回归 37 passed，OpenAPI 通过。
- 验证方式、通过及失败项、未覆盖范围：见验证记录；真实 10MB/多文件吞吐未覆盖。
- 六份基线同步与互链复核：已同步。
- PR 状态：[PR #68](https://github.com/Faith-Neil/if-children-have-been-grown/pull/68) 已创建，未合并。
- 合入提交与日期：未合入。
- 发布版本与日期：2026-12-04 已热修发布 `icg-app:word-native` 到 192.168.35.17；该发布来自未合并分支，不能写成 main 已发布。

## PR #68 封板补充（2026-12-07）

PR #68 封板补充：历史老式 .doc 必须先转 .docx 并完成脱敏，否则 422 Fail-Closed；重建迁移恢复存量 DOCX 结构/资源预算预检。状态保持 in-review。

## PR #68 最终收口补充（2026-12-07）

PR #68 最终收口补充：`.doc` 转换后的 ZIP-DOCX 存量件可按真实字节魔数直接迁移重建，不再误判 OLE2。状态保持 in-review。
