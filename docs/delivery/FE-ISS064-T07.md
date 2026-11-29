为什么有这个文件：登记 FE-ISS064-T07 编辑台写作助手 prefill、候选三种写回方式、diff 预览与撤销的实际交付和验收证据。

它解决什么问题：帮助复核者区分已经落地的前端代码路径、节键/标题匹配缺陷的修复证据，以及仍需 QA 复验的并发冲突证据。

# FE-ISS064-T07：编辑台写作助手写回闭环交付

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | FE-ISS064-T07 |
| 代码解释 | [FE-ISS064-T07 代码解释](../code/FE-ISS064-T07.md) |
| 验收 | 已执行前端权威测试 `pnpm --dir frontend/web test`：746 passed / 0 failed（含 section_key 修复后复跑）；`pnpm --dir frontend/web exec tsc -b --noEmit`：exit 0；`pnpm --dir frontend/web build` 通过。节 key/标题不匹配缺陷已修复：后端 rewrite 候选回传 `section_key`，前端优先按节键定位，契约断言见 `tests/backend/test_technical_assistant.py::test_rewrite_section_returns_checked_candidate`；真实浏览器闭环由 `frontend/web/e2e/iss064-workflow-qc.spec.ts` 第 6 用例「写作助手候选替换当前节正文经预览写入，撤销后正文恢复」实测通过（7/7，2026-11-30）。409/423 并发端到端仍未收口，留存 QA-ISS064-T08。 |
| 项目进度 | ISSUE-064 八张卡均保持 in-review，0/8 done；本记录只是交付草稿与本地证据，不代表 QA/PD/PM 签署通过。 |
<!-- task-delivery:end -->

## 关联与状态

- 日期、里程碑、Issue、任务卡：2026-11-30；写标主流程与质检收口；[ISSUE-064](../../issues/ISSUE-064.md)；[FE-ISS064-T07](../tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#fe-iss064-t07)。
- 分支、提交、PR：分支 `feat/iss-064-workflow-qc-rag-writing`；改动仍在工作区未提交，基线合并提交为 `4bf1a568dc9b32ead7ed0673225a50ab0c527204`；PR 待创建。
- 本地验收状态：前端单测、类型检查和生产构建通过；真实浏览器 Apply 预览/写入/撤销闭环已在 iss064-workflow-qc spec 实测通过；整卡仍是 in-review，待 QA/PD/PM 签署。
- 合入 / 发布状态：未合入、未发布。

## 完成内容与变更文件

1. 新增 [technical-section-apply-core.ts](../../frontend/web/src/editor/technical-section-apply-core.ts)：严格按确认目录整行标题识别节边界；同名标题按目录顺序前进匹配；把编辑器全文偏移换算为 trim 后节正文相对偏移；构造 rewrite/apply 请求；本地预览与后端三种写回模式同口径。
2. [technical-assistant.ts](../../frontend/web/src/editor/technical-assistant.ts)：扩展 prefill、session、quick instruction 与 assistant apply path/类型支持。
3. [PaperEditor.tsx](../../frontend/web/src/editor/PaperEditor.tsx)：新增 `selectedText()`、`scrollToHeading()`、`sectionHeadings/onSectionChange/onSelection/caretOffset` 支撑，编辑器光标所在节会同步到助手作用小节。
4. [EditorAssistantPanel.tsx](../../frontend/web/src/editor/EditorAssistantPanel.tsx)：技术分册写作助手选择小节；显示当前节少量招标要点与质量警示；候选卡提供“替换当前节正文 / 替换选中片段 / 在光标处插入”三种入口和撤销入口；候选 precheck/数字核对未通过时禁用写入。
5. [EditorPage.tsx](../../frontend/web/src/editor/EditorPage.tsx)：消费覆盖视图 prefill，自动展开助手、填充指令、选择小节并滚动到确认目录标题；切换章节清理预览、撤销状态和选区；Apply 前显示 `data-testid="section-apply-preview"` 双栏 diff；确认后携带 `base_revision` 与 `lease_token` 调正式 Apply API；成功后更新本地章节、fingerprint、清候选并支持一次撤销。
6. [useEditorOperations.ts](../../frontend/web/src/editor/useEditorOperations.ts) 与 [section-stream.ts](../../frontend/web/src/editor/section-stream.ts)：为节级候选生成与写回流程接入必要操作/状态。
7. [shared/types.ts](../../frontend/web/src/shared/types.ts)：补充 `SectionApplyMode`、`TechnicalSectionApplyResult` 等类型。
8. 新增 [technical-section-apply.test.mjs](../../frontend/web/tests/unit/technical-section-apply.test.mjs)，更新 [technical-assistant.test.mjs](../../frontend/web/tests/unit/technical-assistant.test.mjs)：覆盖节边界、偏移、请求体、三种预览、409/423 文案、prefill 与节会话。

9. [iss064-workflow-qc.spec.ts](../../frontend/web/e2e/iss064-workflow-qc.spec.ts)：浏览器写入/撤销闭环用例原因「后端 rewrite 候选 `section` 为标题、前端按节键匹配」缺陷挂起；本分支已修复——rewrite 候选回传 `section_key`（backend/bid-core/icg/domain/technical_assistant.py），`openApplyPreview` 优先用 `section_key` 定位（frontend/web/src/editor/EditorPage.tsx），契约回归断言写入 tests/backend/test_technical_assistant.py；修复后 spec 7/7 通过（2026-11-30 实测）。

范围边界：后端 Apply 事务、锁/版本/审计属于 BE-ISS064-T04；覆盖视图质量入口属于 FE-ISS064-T06。

## 代码解释

编辑器坐标换算、预览/确认/撤销顺序和冲突处理见 [FE-ISS064-T07 代码解释](../code/FE-ISS064-T07.md)。

## 验收结果

| 验收项 | 本地结果与证据 |
|---|---|
| prefill 自动展开助手并滚动到小节 | 已实现：`takePrefill` 后设置 section/instruction、展开右侧或窄屏 drawer，并按 outline number/title 调 `scrollToHeading`。 |
| 候选卡三种应用方式 | 代码入口已实现：`apply-replace-section`、`apply-replace-selection`、`apply-insert-cursor`；无有效选区时禁用替换选中片段并给提示。「替换当前节正文」真实浏览器闭环已通过 spec 第 6 用例。 |
| diff 预览 | 组件已实现：modal testid `section-apply-preview`，左右显示写入前/写入后，确认后才调 API；浏览器用例实测打开预览并写入成功（antd Modal 根节点为零尺寸 portal，可见性断言落在预览内容元素上）。 |
| 撤销 | 代码路径已实现：成功写入后记录 `before_body`，可再用 replace_section 写回；撤销后清空撤销状态。spec 第 6 用例实测「写入 → 撤销 → 正文恢复」通过。 |
| 409/423 提示 | 单元级已实现：409 提示刷新并重新生成候选且触发 reload；423 提示其他成员编辑稍后再试。没有真实双客户端冲突证据。 |
| 切换章节清理状态 | 已实现：chapterId 变化时清空 apply preview、last apply 和 paper selection。 |
| 前端权威测试 | `pnpm --dir frontend/web test`：746 passed / 0 failed；这些测试主要验证纯逻辑和静态契约，不能覆盖上述浏览器集成缺陷。 |
| 类型与构建 | `tsc -b --noEmit` exit 0；`pnpm --dir frontend/web build` 成功。 |
| 浏览器 Apply 预览/撤销 | 通过：节键缺陷修复后，`pnpm exec playwright test --config e2e/playwright.config.ts iss064-workflow-qc` 7/7 通过（2026-11-30），含预览写入与撤销恢复断言。 |
| 并发端到端 | 未收口：当前 spec 没有可运行的双客户端 409/423 Apply 场景；QA-ISS064-T08 不能把它写成通过。 |

## 项目进度

ISSUE-064 当前八张卡（BE-ISS064-T01～T04、FE-ISS064-T05～T07、QA-ISS064-T08）均为 in-review，0/8 done。本卡的实现证据与交付草稿已补齐，但 QA 签署、PD 产品验收、主 Agent 确认和人类 PM 核准尚未完成；下一任务是 QA-ISS064-T08 独立复验。

## 文档与 Issue 同步

| 对象 | 更新或无影响的理由 |
|---|---|
| PRD | 未更新：本卡实现既有编辑锁定与写作助手主路径，不新增产品需求；交互细节是否需回写实施视图待 ISSUE-064 收口统一核对。 |
| ROADMAP | 无影响：不改变里程碑顺序或发布计划。 |
| ARCHITECTURE | 有影响但本轮未改架构文档：前端正式调用 Apply 契约与编辑器坐标协议已在代码解释中记录，架构同步待主 Agent/QA 收口统一处理。 |
| Issue 看板/详情 | 未更新状态：[ISSUE-064](../../issues/ISSUE-064.md) 已登记本卡 in-review；本文仅补交付证据。 |
| TASK_BOARD / PROJECT_STATUS | 未更新：按纪律八卡仍 in-review；交付链接与进度由主 Agent 统一同步。 |
| DOCUMENT_INDEX | 未更新：本轮按指令只起草交付与代码解释文档，不修改治理索引；索引登记待主 Agent 收口。 |

## 风险与后续

- 候选 `section` 标题/节 key 不匹配缺陷已修复并有契约与浏览器双重证据；剩余限制是 409/423 并发端到端与真实模型/8710 写入链路仍待 QA-ISS064-T08 收口。
- 并发冲突场景仍未端到端通过，不能声称多人协作闭环已验收。
- 撤销只保留最近一次助手写入的 before_body，不是通用版本回退；更完整回退仍应走版本历史。
- 预览与后端算法在纯函数层面尽量同口径，但真实浏览器光标、复杂表格/多光标边界仍需 QA。
- 本卡未合入、未发布，不能写成真实服务上线。
