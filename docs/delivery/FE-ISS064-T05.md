为什么有这个文件：登记 FE-ISS064-T05 页签主流程顺序、三处下一步入口与导出页清洁化的实际交付和验收证据。

它解决什么问题：帮助复核者区分导航/动线整理已经验证的部分，与尚未完成的浏览器端到端及 QA 签署收口。

# FE-ISS064-T05：主流程页签与下一步动线交付

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | FE-ISS064-T05 |
| 代码解释 | [FE-ISS064-T05 代码解释](../code/FE-ISS064-T05.md) |
| 验收 | 已执行前端权威测试 `pnpm --dir frontend/web test`：746 passed / 0 failed；`pnpm --dir frontend/web exec tsc -b --noEmit`：exit 0；`pnpm --dir frontend/web build`：built in 7.35s。未执行 Playwright 浏览器证据与 8710 真机验收，收口归 QA-ISS064-T08。 |
| 项目进度 | ISSUE-064 八张卡均保持 in-review，0/8 done；本记录只是交付草稿与本地证据，不代表 QA/PD/PM 签署通过。 |
<!-- task-delivery:end -->

## 关联与状态

- 日期、里程碑、Issue、任务卡：2026-11-30；写标主流程与质检收口；[ISSUE-064](../../issues/ISSUE-064.md)；[FE-ISS064-T05](../tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#fe-iss064-t05)。
- 分支、提交、PR：分支 `feat/iss-064-workflow-qc-rag-writing`；改动仍在工作区未提交，基线合并提交为 `4bf1a568dc9b32ead7ed0673225a50ab0c527204`；PR 待创建。
- 本地验收状态：前端单测与 TypeScript 编译检查通过；整卡仍是 in-review。
- 合入 / 发布状态：未合入、未发布。

## 完成内容与变更文件

1. [project-header-core.ts](../../frontend/web/src/project/project-header-core.ts)：页签顺序调整为 `overview → tender → editor → analyze → export → settings`；技术-only 模式把 `analyze` 显示为“覆盖视图”，实际用户动线为“概览→招标文件→编辑台→覆盖视图→检查与导出→项目设置”。
2. [TenderTab.tsx](../../frontend/web/src/project/TenderTab.tsx)：解析完成不再自动跳页；目录草稿就绪时提供 `data-testid="tender-next-editor"` 的主按钮“下一步：进入编辑台撰写”，未确认目录时保留“去确认目录”辅助入口。
3. [EditorPage.tsx](../../frontend/web/src/editor/EditorPage.tsx)：在编辑台生成目录卡/操作区提供 `data-testid="editor-next-coverage"` 的主按钮“下一步：进入覆盖视图质检”；移除旧的 `onExport` 直接导出入口与导出引导弹窗状态。
4. [CoverageView.tsx](../../frontend/web/src/project/CoverageView.tsx)：覆盖视图头部提供 `data-testid="coverage-go-export"` 的主按钮“下一步：前往检查与导出”，同时保留“回编辑台”。
5. [ProjectPages.tsx](../../frontend/web/src/project/ProjectPages.tsx)：导出页删除旧的硬编码质量 8 条提示 `technical-quality-export-warning`；动态质量结果统一由覆盖视图/质检面板承担，避免双处重复、过期口径。
6. [iss064-workflow.test.mjs](../../frontend/web/tests/unit/iss064-workflow.test.mjs)：静态契约覆盖页签顺序、三处下一步按钮、导出页移除旧硬编码提示；[task-model-routes-core.test.mjs](../../frontend/web/tests/unit/task-model-routes-core.test.mjs) 补充“跟随公司默认”下拉回归，但该能力本身在基线代码已存在，本卡只作为导航 regression 证据，不误报为新增实现。

范围边界：本卡只负责导航与主流程动线；覆盖视图质量面板属于 FE-ISS064-T06，助手 prefill/Apply 属于 FE-ISS064-T07。

## 代码解释

页面状态、跳转时机和移除旧入口的原因见 [FE-ISS064-T05 代码解释](../code/FE-ISS064-T05.md)。

## 验收结果

| 验收项 | 本地结果与证据 |
|---|---|
| 页签顺序为 招标文件→编辑台→覆盖视图→检查与导出 | 已实现并在 `iss064-workflow.test.mjs` 断言 `project-header-core.ts` 的实际顺序；技术-only 标签由既有映射显示为“覆盖视图”。 |
| 招标文件页解析完成不自动跳走，给下一步 | 已实现：成功提示中主按钮 `tender-next-editor` 进入编辑台；自动跳转逻辑已删除。 |
| 编辑台给覆盖视图下一步 | 已实现：主按钮 `editor-next-coverage` 导航到 `analyze`；文案为“下一步：进入覆盖视图质检”。 |
| 覆盖视图给导出下一步 | 已实现：主按钮 `coverage-go-export` 导航到 `export`；文案为“下一步：前往检查与导出”。 |
| 编辑台移除直接导出与导出引导弹窗 | 已实现：`openExportPath`/`exportGuide` 与目录卡 `onExport` 已删除，保留 `onCoverage` 进入覆盖视图。 |
| 导出页删除旧硬编码质量 8 条提示 | 已实现：`technical-quality-export-warning` 不再渲染；测试断言源文件没有该 testid。 |
| 前端权威测试 | `pnpm --dir frontend/web test`：746 passed / 0 failed。 |
| TypeScript 与构建 | `pnpm --dir frontend/web exec tsc -b --noEmit`：exit 0；`pnpm --dir frontend/web build` 成功，只有 Vite 配置/包体积提示。 |

未验证范围：未执行 Playwright 浏览器点击链、8710 真机和关演示/MySQL 生产模式验收；构建产物Smoke与最终端到端由 QA-ISS064-T08 收口。

## 项目进度

ISSUE-064 当前八张卡（BE-ISS064-T01～T04、FE-ISS064-T05～T07、QA-ISS064-T08）均为 in-review，0/8 done。本卡的实现证据与交付草稿已补齐，但 QA 签署、PD 产品验收、主 Agent 确认和人类 PM 核准尚未完成；下一任务是 QA-ISS064-T08 独立复验。

## 文档与 Issue 同步

| 对象 | 更新或无影响的理由 |
|---|---|
| PRD | 未更新：本卡把既有 PRD 主路径在界面上理顺，不新增产品需求；页面文案与动线是否需回写实施视图待 ISSUE-064 收口统一核对。 |
| ROADMAP | 无影响：不改变里程碑顺序或发布计划。 |
| ARCHITECTURE | 无影响：不改变前后端边界、状态真相源或 API 契约。 |
| Issue 看板/详情 | 未更新状态：[ISSUE-064](../../issues/ISSUE-064.md) 已登记本卡 in-review；本文仅补交付证据。 |
| TASK_BOARD / PROJECT_STATUS | 未更新：按纪律八卡仍 in-review；交付链接与进度由主 Agent 统一同步。 |
| DOCUMENT_INDEX | 未更新：本轮按指令只起草交付与代码解释文档，不修改治理索引；索引登记待主 Agent 收口。 |

## 风险与后续

- 当前证据主要来自静态源文件契约和单元测试，不等于真实浏览器点击链已验收。
- 删除导出引导弹窗后，覆盖问题与 blocker 的提示责任转移到覆盖视图/导出检查链；QA 需确认用户不会在无线索情况下误入导出。
- `analyze` 在非技术-only 语境仍可能显示“分析”；本卡按 ISSUE-064 的技术标-only 产品口径验收。
- 本卡未合入、未发布，不能写成真实服务上线。
