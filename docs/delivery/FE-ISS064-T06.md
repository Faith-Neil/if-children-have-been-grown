为什么有这个文件：登记 FE-ISS064-T06 覆盖视图质量 8 条核对台、警示联动与批量节重生成的实际交付和验收证据。

它解决什么问题：帮助复核者确认前端如何消费后端动态质量契约，以及批量重生成请求、进度和跳转编辑台的边界。

# FE-ISS064-T06：覆盖视图质量核对台交付

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | FE-ISS064-T06 |
| 代码解释 | [FE-ISS064-T06 代码解释](../code/FE-ISS064-T06.md) |
| 验收 | 已执行前端权威测试 `pnpm --dir frontend/web test`：746 passed / 0 failed；`pnpm --dir frontend/web exec tsc -b --noEmit`：exit 0；`pnpm --dir frontend/web build`：built in 7.35s，只有 Vite 配置/包体积提示。未执行 Playwright 浏览器证据与 8710 真机验收，收口归 QA-ISS064-T08。 |
| 项目进度 | ISSUE-064 八张卡均保持 in-review，0/8 done；本记录只是交付草稿与本地证据，不代表 QA/PD/PM 签署通过。 |
<!-- task-delivery:end -->

## 关联与状态

- 日期、里程碑、Issue、任务卡：2026-11-30；写标主流程与质检收口；[ISSUE-064](../../issues/ISSUE-064.md)；[FE-ISS064-T06](../tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#fe-iss064-t06)。
- 分支、提交、PR：分支 `feat/iss-064-workflow-qc-rag-writing`；改动仍在工作区未提交，基线合并提交为 `4bf1a568dc9b32ead7ed0673225a50ab0c527204`；PR 待创建。
- 本地验收状态：前端单测、类型检查和生产构建通过；整卡仍是 in-review。
- 合入 / 发布状态：未合入、未发布。

## 完成内容与变更文件

1. 新增 [coverage-quality-core.ts](../../frontend/web/src/project/coverage-quality-core.ts)：统一质量规则 `passed/warning/pending` 口径与总览计数；pending 不计入通过或警示；空 rules 时仍保留 8 条规则总数口径。
2. 同文件实现 `qualityHitsForSection`，按 `task_id` 绑定命中章节，供编辑台把质量警示与当前节合并展示。
3. 同文件实现 `rowsWithDerivedWarnings`：优先使用 coverage row 自带 `verify_warnings`，缺失时兼容 `response_tasks` 数组/对象形态，并合并 `technical_verify.sections` 的警示，避免后端字段过渡形态造成红标丢失。
4. 同文件实现 `qualityInstruction`：把规则名、命中原因和 rewrite hint 转成“去编辑台调整”的助手 prefill。
5. 同文件实现 `sectionStreamRequestBody` 与批量进度 reducer：单节继续发送 `{section}`，多节发送 `{sections:[...]}` 且去重；识别 `sections.fanout/section.done/section.failed/section.cancelled`。
6. 新增 [CoverageQualityPanel.tsx](../../frontend/web/src/project/CoverageQualityPanel.tsx)：折叠总览显示通过/警示/待覆盖；展开按规则列状态、detail、命中章节、原因和改写提示；命中可勾选；支持“去编辑台调整”“重新生成本节”“批量重新生成所选章节（N）”；运行结束后清空选择。
7. [CoverageView.tsx](../../frontend/web/src/project/CoverageView.tsx)：接入质量面板；`regenerateSections` 通过技术卷流式端点发送批量请求，带 `If-Match` 与 `Idempotency-Key`；运行期间显示批量进度并在完成后刷新 workspace。
8. 新增 [coverage-quality.test.mjs](../../frontend/web/tests/unit/coverage-quality.test.mjs)：覆盖计数、命中绑定、警示兼容、单节/多节请求和批量进度。

范围边界：后端动态质量契约与批量生成属于 BE-ISS064-T03；助手 prefill 在编辑台的落地、预览和 Apply 属于 FE-ISS064-T07。

## 代码解释

面板交互、数据兜底和流式进度处理见 [FE-ISS064-T06 代码解释](../code/FE-ISS064-T06.md)。

## 验收结果

| 验收项 | 本地结果与证据 |
|---|---|
| 总览显示通过/警示/待覆盖 | 已实现：测试断言 `qualityCounts` 与 `qualityOverview`，pending 不计入 warning。 |
| 命中按 task_id 绑定并带改写提示 | 已实现：测试断言 `qualityHitsForSection` 返回规则与 hit；面板渲染 rewrite hint。 |
| verify_warnings 兼容联动 | 已实现：测试覆盖 row 自身、response_tasks 数组/对象和 technical_verify.sections 三种来源。 |
| 去编辑台调整 | 已实现：`adjustQualityHit` 写入 prefill 并导航 editor；prefill 自动展开助手由 FE-ISS064-T07 验证。 |
| 单节/多节重生成请求 | 已实现：单节 `{section}`，多节 `{sections}` 且去重；流式请求带 `If-Match` 和 `Idempotency-Key`。 |
| 批量进度与结束刷新 | 已实现：reducer 记录 done/failed/cancelled；完成后 `reload()`，finally 清空运行态。 |
| 前端权威测试 | `pnpm --dir frontend/web test`：746 passed / 0 failed。 |
| 类型与构建 | `tsc -b --noEmit` exit 0；`pnpm --dir frontend/web build` 成功。 |

未验证范围：未执行真实浏览器点击覆盖视图、未连真实 8710 后端流式生成、未验证真实模型局部失败，收口归 QA-ISS064-T08。

## 项目进度

ISSUE-064 当前八张卡（BE-ISS064-T01～T04、FE-ISS064-T05～T07、QA-ISS064-T08）均为 in-review，0/8 done。本卡的实现证据与交付草稿已补齐，但 QA 签署、PD 产品验收、主 Agent 确认和人类 PM 核准尚未完成；下一任务是 QA-ISS064-T08 独立复验。

## 文档与 Issue 同步

| 对象 | 更新或无影响的理由 |
|---|---|
| PRD | 未更新：本卡实现既有“生成→质检消警→导出”主路径界面，不新增产品需求；覆盖视图实施视图待 ISSUE-064 收口统一核对。 |
| ROADMAP | 无影响：不改变里程碑顺序或发布计划。 |
| ARCHITECTURE | 有影响但本轮未改架构文档：前端消费动态质量与批量节流式请求的契约已在代码解释中记录，架构同步待主 Agent/QA 收口统一处理。 |
| Issue 看板/详情 | 未更新状态：[ISSUE-064](../../issues/ISSUE-064.md) 已登记本卡 in-review；本文仅补交付证据。 |
| TASK_BOARD / PROJECT_STATUS | 未更新：按纪律八卡仍 in-review；交付链接与进度由主 Agent 统一同步。 |
| DOCUMENT_INDEX | 未更新：本轮按指令只起草交付与代码解释文档，不修改治理索引；索引登记待主 Agent 收口。 |

## 风险与后续

- 前端对 `technical_verify.sections` 做兼容兜底，但后端持久化形态仍需与 BE-ISS064-T03 一并由 QA/PD 对照契约复核。
- 批量进度只显示计数，不显示逐节标题级明细；是否满足产品可用性需 PD 浏览器验收。
- 质量面板操作依赖 `canWrite` 与章节权限；权限矩阵未在本卡单独浏览器复验。
- 本卡未合入、未发布，不能写成真实服务上线。
