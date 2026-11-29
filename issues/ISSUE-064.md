为什么有这个文件：登记写标主流程重构、覆盖视图动态质检、写作助手逐节落库融合与 RAGFlow 检索调优的统一变更。

它解决什么问题：避免目录冷加载失败、检索噪声、静态质量提示、写作助手写入断链和主流程引导缺失被分散修复而没有统一验收口径。

# ISSUE-064：写标主流程重构、覆盖视图动态质检、写作助手逐节落库融合与 RAGFlow 检索调优

| 项目 | 内容 |
|---|---|
| Issue ID | ISSUE-064 |
| 类型 | change |
| 优先级 | P0 |
| 状态 | in-review |
| 登记日期 | 2026-11-30 |
| 最后更新日期 | 2026-11-30 |
| revision | workflow-qc-rag-writing-r1 |
| 关联 Task | [BE-ISS064-T01](../docs/tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t01)、[BE-ISS064-T02](../docs/tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t02)、[BE-ISS064-T03](../docs/tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t03)、[BE-ISS064-T04](../docs/tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t04)、[FE-ISS064-T05](../docs/tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#fe-iss064-t05)、[FE-ISS064-T06](../docs/tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#fe-iss064-t06)、[FE-ISS064-T07](../docs/tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#fe-iss064-t07)、[QA-ISS064-T08](../docs/tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#qa-iss064-t08) |
| 关联 PR | [PR #60](https://github.com/Faith-Neil/if-children-have-been-grown/pull/60)（分支 `feat/iss-064-workflow-qc-rag-writing`，已合入 main） |
| 本地验收 | 已登记：[QA-ISS064-T08](../docs/delivery/QA-ISS064-T08.md)（全量回归分流、前端单测全绿、Playwright 7/7、8710 真机冒烟、PR #60 两轮 review 清零证据）；RAGFlow 优化前后对比见 [iss064-ragflow-retrieval-tuning-2026-11-30](../docs/testing/iss064-ragflow-retrieval-tuning-2026-11-30.md) |
| 合入 | 已合入 main（merge commit `9e8d440455e3dc96904372e51b9e6216f155ae11`，2026-11-30） |
| 发布 | 未发布 |
| 交付说明 | 已补齐：`docs/delivery/BE-ISS064-T01.md`～`docs/delivery/QA-ISS064-T08.md` |
| 代码 / 流程解释 | 已补齐：`docs/code/BE-ISS064-T01.md`～`docs/code/FE-ISS064-T07.md` |
| 验证记录 | 已登记：[QA-ISS064-T08](../docs/delivery/QA-ISS064-T08.md) 与 [iss064-ragflow-retrieval-tuning-2026-11-30](../docs/testing/iss064-ragflow-retrieval-tuning-2026-11-30.md)；结论如实标注限制（raw 噪声未根治、真机完整写标链路未录） |

## 现象与证据

1. 目录骨架偶发 `ModelCallError`：30B 本地模型冷加载耗时长，骨架调用沿用较短超时；重试错误链上浮不足，页面难以区分冷加载、断连与模型输出异常。
2. 重跑目录权限过严：原先只允许公司管理员或平台管理员，项目负责人无法在主流程中恢复目录编排失败。
3. RAGFlow 检索噪声高：实证口径包括 44.5% 碎片块、目录/TOC 块霸榜、Query 重复拼接、materials 阈值悬崖、外项目降权产生负分，导致有效历史做法与资料片段被淹没或误伤。
4. 质量 8 条写死在导出页且为静态提示：不能反映当前章节、核验警示、套话/量化指标和覆盖统计，也无法直接定位受影响小节或驱动重生成。
5. 写作助手与逐节落库架构未融合：助手候选缺少按目录边界写回、版本快照、编辑锁/冲突处理、技术质检自动刷新和一键撤销闭环。
6. 写标主流程缺少下一步引导：招标文件页、编辑台、覆盖视图之间存在跳转断点；覆盖视图、检查与导出和项目设置的页签顺序不利于用户按主路径推进。
7. `/admin/rules` 的公司默认模型体验已在 PR #59 后具备后端继承链，但仍需在前端主流程体验中收口验收口径。

## 影响与分流

- 影响范围：技术目录编排与模型调用韧性、RAGFlow 检索全链路、技术质量 8 条动态评估、分节批量重生成、写作助手写入闭环、项目页签与下一步引导、覆盖视图质检台、`/admin/rules` 公司默认模型体验、QA 端到端验收与真机实证。
- 本次处理范围：下方八张任务卡。任务状态按用户指令登记为 in-review，仅表示提交复核；交付文档、QA 签署、PD 产品验收与 PM 核准未完成前严禁标 done，Issue 严禁 closed。
- 不处理范围：不放宽 `RULES_INCOMPLETE` / `CHECK_BLOCKER_EXISTS` 导出门禁；不把检索调优或写作助手闭环声称为正式可递交上线；不把公网模型或外部服务引入正文、Prompt、事实或方案片段链路；不修改真实客户材料与 `.audit/` 证据目录。
- 依赖：PR #59 已合入 main（merge commit `4bf1a568dc9b32ead7ed0673225a50ab0c527204`）；分支 `feat/iss-064-workflow-qc-rag-writing` 基于该 main。真实 RAGFlow、本地 30B 模型、8710 与真实 MySQL 3407 的真机验证必须在 QA-ISS064-T08 中如实记录。

## 当前实现取证边界（2026-11-30，复核后更新）

- 八张任务卡的实现与两轮 PR #60 review 修复均已提交到 `feat/iss-064-workflow-qc-rag-writing`（最新提交含访问控制、撤销防覆盖、模式绑定、偏移边界与 CRLF 规范化修复）；交付与验证证据集中登记在 [QA-ISS064-T08](../docs/delivery/QA-ISS064-T08.md)。
- 证据边界保持诚实：全量后端回归 84 项失败中 81 项为干净 main 基线复现的存量失败；RAGFlow 调优是安全性与候选清洁度改进而非检索相关性全面提升；真机完整写标链路（真实 30B 逐节生成到导出）未执行，建议验收时安排受控真机演示。
- 本 Issue 保持 in-review：QA 签署、PD 产品验收、主 Agent 确认与人类 PM 核准完成前，严禁标 done/closed。

## 实施任务与互链

| Task ID | 输入与目标 | 涉及路径 | 验收 | 当前状态 |
|---|---|---|---|---|
| [BE-ISS064-T01](../docs/tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t01) | 目录骨架冷加载韧性（SKELETON_CALL 420s、错误链上浮）与项目负责人/公司管理员/平台管理员重跑目录权限放开 | `backend/bid-core/icg/infra/openai_model.py`、`backend/bid-core/icg/domain/technical_digest_outline.py`、`backend/bid-core/icg/domain/tender_orchestrator.py`、`backend/bid-core/icg/api/workflow.py` | AC-01 | in-review |
| [BE-ISS064-T02](../docs/tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t02) | RAGFlow 检索全链调优与真机实证 | `backend/bid-core/icg/domain/technical_rag.py`、`technical_query_plan.py`、`knowledge_base.py`、`kb_preprocess.py`、`technical_tender_index.py`、`backend/bid-core/icg/infra/ragflow_client.py`、`ragflow_pipelines.py` | AC-02 | in-review |
| [BE-ISS064-T03](../docs/tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t03) | 质量 8 条动态化与 `GenerateRequest.sections` 批量节重生成 | `backend/bid-core/icg/domain/technical_quality.py`、`technical_volume.py`、`generation_orchestrator.py`、`workflow_schemas.py`、`spec/openapi/demo-v1.json` | AC-03 | in-review |
| [BE-ISS064-T04](../docs/tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t04) | 写作助手单节落库闭环：`POST /technical-sections/apply`、事务、版本快照、编辑锁/409、质检刷新、撤销支持 | `backend/bid-core/icg/api/selection_rewrite.py`、`backend/bid-core/icg/domain/technical_assistant.py`、`backend/bid-core/icg/domain/technical_volume.py` | AC-04 | in-review |
| [FE-ISS064-T05](../docs/tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#fe-iss064-t05) | 写标主流程页签顺序与三处「下一步」引导；`/admin/rules` 公司默认模型体验核验收口 | `frontend/web/src/app/`、`frontend/web/src/shell/`、`frontend/web/src/project/`、`frontend/web/src/admin/` | AC-05 | in-review |
| [FE-ISS064-T06](../docs/tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#fe-iss064-t06) | 覆盖视图内置质量 8 条质检台，移除导出页写死提示 | `frontend/web/src/project/`、`frontend/web/src/editor/`、前端测试 | AC-06 | in-review |
| [FE-ISS064-T07](../docs/tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#fe-iss064-t07) | 写作助手自动绑定当前节、三种应用方式、改前改后预览、单节落库与一键撤销 | `frontend/web/src/editor/`、`frontend/web/src/project/`、前端测试 | AC-07 | in-review |
| [QA-ISS064-T08](../docs/tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#qa-iss064-t08) | 全套单测、Playwright、OpenAPI/tsc/build/治理检查、8710 真机与 RAGFlow 前后对比验收 | `tests/backend/`、`frontend/web/tests/`、`docs/testing/`、8710 运行环境 | AC-08 | in-review |

## 验收条目

| 编号 | 可检查的完成条件 | 结果与证据 |
|---|---|---|
| AC-01 | 30B 冷加载下目录骨架调用按 420 秒档案执行；底层超时/连接错误作为 `ModelCallError` 原因链上浮；项目负责人、公司管理员、平台管理员可重跑目录，编写人/只读/外公司被拒绝 | 证据已登记于 [QA-ISS064-T08](../docs/delivery/QA-ISS064-T08.md)，待 QA 签署复核 |
| AC-02 | Query 不再重复拼接程序性套话；TOC/标题碎片过滤、近似去重、词面重叠重排、正分封顶式外项目降权、运行时脱敏、materials 0.35→0.25 自适应降阈、切块 profile 与 tender 索引过滤均有单测和真机前后对比 | 证据已登记于 [QA-ISS064-T08](../docs/delivery/QA-ISS064-T08.md)，待 QA 签署复核 |
| AC-03 | 质量 8 条输出 `status/checked/suggestion/affected_sections` 与覆盖统计；`outline_heading_markers` 防误截；`verify_warnings` 与套话/量化指标联动；`GenerateRequest.sections` 只重生成指定节并保留其他节和内部编号小标题 | 证据已登记于 [QA-ISS064-T08](../docs/delivery/QA-ISS064-T08.md)，待 QA 签署复核 |
| AC-04 | `POST /api/v1/projects/{project_id}/technical-sections/apply` 支持三种写入模式，同事务校验编辑权、编辑锁与版本；revision 单调递增，409 可复现，before/after 支持一键撤销，技术质检自动刷新 | 证据已登记于 [QA-ISS064-T08](../docs/delivery/QA-ISS064-T08.md)，待 QA 签署复核 |
| AC-05 | 项目页签顺序为 概览→招标文件→编辑台→覆盖视图→检查与导出→项目设置；招标文件页/编辑台/覆盖视图三处「下一步」主按钮可跳转；`/admin/rules` 公司默认模型体验口径一致 | 证据已登记于 [QA-ISS064-T08](../docs/delivery/QA-ISS064-T08.md)，待 QA 签署复核 |
| AC-06 | 覆盖视图质检台展示覆盖数与警示总览、命中章节明细、改写提示，支持「去编辑台调整」prefill、单节重生成、勾选批量重生成与完成后自动刷新；导出页不再写死质量 8 条提示 | 证据已登记于 [QA-ISS064-T08](../docs/delivery/QA-ISS064-T08.md)，待 QA 签署复核 |
| AC-07 | 写作助手自动绑定当前节标题、招标要点与质检警示；三种应用方式均有改前改后对比预览，应用后单节落库且可一键撤销 | 证据已登记于 [QA-ISS064-T08](../docs/delivery/QA-ISS064-T08.md)，待 QA 签署复核 |
| AC-08 | 前后端单测、Playwright 主流程、`export_openapi.py --check`、tsc、build、治理检查、8710 重启真机验证与 RAGFlow 优化前后对比报告全部如实登记；失败/跳过/受限项不得伪造通过 | 证据已登记于 [QA-ISS064-T08](../docs/delivery/QA-ISS064-T08.md)，待 QA 签署复核 |

## 六份基线 impact 与同步表

| 基线 | impact：有影响 / 无影响 / 待评估及原因 | 更新路径 / 章节 | revision / Issue ID / 日期 | 同步状态 |
|---|---|---|---|---|
| PRD | 待评估：页签顺序、覆盖视图质检台与写作助手闭环可能影响前端实施视图；本登记不擅自改写 PRD，待 FE/QA 交付时按实际验收同步 | `docs/PRD.md` | workflow-qc-rag-writing-r1 / ISSUE-064 / 2026-11-30 | 待任务交付复核 |
| ROADMAP | 无影响：本轮不改变里程碑顺序或发布门禁，只是在当前主路径内收口质量与体验缺陷 | `docs/ROADMAP.md` 无需本轮变更 | 同上 | 已核对 |
| ARCHITECTURE | 有影响：检索管线、质量评估数据结构、逐节写入事务与前后端契约变化需在任务交付/代码说明中同步；本登记不替代架构说明 | `docs/ARCHITECTURE.md` 待任务交付复核 | 同上 | 待任务交付复核 |
| TASK_BOARD | 有影响：新增八张 ISS064 任务卡并修正 PR #59 热修卡引用 | `docs/TASK_BOARD.md` 总看板 | 同上 | 已同步 |
| PROJECT_STATUS | 有影响：记录 ISSUE-064 in-review 与 PR #59 已合入事实 | `docs/PROJECT_STATUS.md` 当前焦点 | 同上 | 已同步 |
| DOCUMENT_INDEX | 有影响：登记 ISSUE-064 与新增任务卡文件 | `docs/DOCUMENT_INDEX.md` D-1134～D-1135 | 同上 | 已登记 |

## 处理与复核记录

| 日期 | revision / 状态 | 完成事实、问题与下一步 | 证据 / 复核人 |
|---|---|---|---|
| 2026-11-30 | workflow-qc-rag-writing-r1 / in-review | 按用户指令完成工程治理登记：创建 ISSUE-064、八张任务卡与看板锚点行，同步 PR #59 合入事实；PR #60 已创建未合并、未执行业务验收、未标 done。下一步由实现/QA/PD 按八张卡补齐交付、验证与产品验收 | 用户本轮指令 |
| 2026-11-30 | workflow-qc-rag-writing-r1 / in-review | PR #60 两轮 review 意见全部清零并推送：段落锁/编辑租约两个 Critical、撤销防覆盖（UNDO_CONFLICT）、候选模式绑定、选区偏移边界（start/end/caret 三分）、CRLF 撤销、整章发送锁死；回归证据（后端聚焦 15/15、前端单测全绿、Playwright 7/7、OpenAPI 一致、治理检查通过）见 QA-ISS064-T08 | [QA-ISS064-T08](../docs/delivery/QA-ISS064-T08.md) |

## 本地验收与后续合入发布

- 本地验收结论与日期：2026-11-30 已执行并登记于 [QA-ISS064-T08](../docs/delivery/QA-ISS064-T08.md)（含两轮 review 清零回归）；本登记不声称业务功能已验收。
- 验证方式、通过及失败项、未覆盖范围：已如实登记于 [QA-ISS064-T08](../docs/delivery/QA-ISS064-T08.md) 与 [iss064-ragflow-retrieval-tuning-2026-11-30](../docs/testing/iss064-ragflow-retrieval-tuning-2026-11-30.md)。
- 六份基线同步与互链复核：本登记已同步 TASK_BOARD、PROJECT_STATUS、DOCUMENT_INDEX；PRD 与 ARCHITECTURE 待任务交付复核。
- PR 状态：[PR #60](https://github.com/Faith-Neil/if-children-have-been-grown/pull/60) 已合入 main（分支 `feat/iss-064-workflow-qc-rag-writing`）。
- 合入提交与日期：`9e8d440455e3dc96904372e51b9e6216f155ae11`，2026-11-30。
- 发布版本与日期：未发布。

关闭只表示本地验收和同步已完成。本 Issue 当前仅 in-review；QA 签署、PD 产品验收、主 Agent 确认与人类 PM 核准前，严禁标 done/closed。

### 待签署项（in-review 阻塞项，逐项完成后方可推荐 done）

1. **QA 签署**：对 `docs/delivery/QA-ISS064-T08.md` 的测试证据独立复测并出具签署表（含 PR #60 review 修复后的回归证据）；
2. **PD 产品验收**：对照 PRD v1.8 主流程逐卡出具验收判定，尤其覆盖视图质检台与写作助手闭环的可用性；
3. **主 Agent 确认**：五条金标准复核（主路径推进、安全隔离底线、关演示可用、阻断门禁诚实、无空壳冒充）；
4. **人类 PM 核准**：最终标 done / closed 的唯一决策者。
