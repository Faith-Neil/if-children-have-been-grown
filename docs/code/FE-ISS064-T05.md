为什么有这个文件：说明 FE-ISS064-T05 前端页签顺序与下一步动线代码的实际行为。

它解决什么问题：帮助复核者确认哪些自动跳转被移除、按钮什么时候出现，以及导出页旧提示为什么必须删除。

# FE-ISS064-T05：代码解释

- 对应任务、Issue、交付文档：[FE-ISS064-T05](../tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#fe-iss064-t05)、[ISSUE-064](../../issues/ISSUE-064.md)、[交付文档](../delivery/FE-ISS064-T05.md)。
- 日期、实际代码路径、提交 / PR：2026-11-30；`frontend/web/src/project/project-header-core.ts`、`frontend/web/src/project/TenderTab.tsx`、`frontend/web/src/editor/EditorPage.tsx`、`frontend/web/src/project/CoverageView.tsx`、`frontend/web/src/project/ProjectPages.tsx`；工作区未提交，PR 待创建。

## 改了什么以及为什么

原行为有三处割裂：解析完成后会自动跳页，用户还没看清招标文件解析结果就被带走；编辑台目录卡仍暴露“导出”路径，导出页又用旧硬编码质量提示重复警告；页签顺序把“分析/覆盖视图”排在“编辑台”之前，和实际“先写、再质检、再导出”的操作顺序相反。

目标行为是把主路径显式变成：招标文件解析确认 → 编辑台撰写/生成 → 覆盖视图质检 → 检查与导出，并让每一步都由用户点击明确下一步。

## 入口和调用顺序

1. [project-header-core.ts](../../frontend/web/src/project/project-header-core.ts) 第 142～146 行定义页签数组：`overview/tender/editor/analyze/export/settings`。技术-only 项目仍沿用既有标签映射，把 `analyze` 显示为“覆盖视图”；本卡只改顺序，不新增路由。
2. [TenderTab.tsx](../../frontend/web/src/project/TenderTab.tsx) 第 134～141 行 `parseFinished`：解析 job 完成时只刷新工作区并清掉 job 状态，不再自动 `navigate('editor')` 或 `navigate('analyze')`。
3. 同文件第 225～232 行：当技术-only、抽取成功、存在技术目录草稿且没有降质时渲染成功 Alert；动作区包含：
   - 未确认目录时的辅助按钮“去确认目录”；
   - 主按钮 `data-testid="tender-next-editor"`，文案“下一步：进入编辑台撰写”，点击 `navigate('editor')`。
4. [EditorPage.tsx](../../frontend/web/src/editor/EditorPage.tsx) 中生成的目录操作配置不再传 `onExport`；旧的 `openExportPath`、`exportGuide` 状态和导出引导弹窗已删除。目录卡只保留下一步质检方向。
5. 同文件约第 1227 行：编辑台操作区渲染 `data-testid="editor-next-coverage"`，文案“下一步：进入覆盖视图质检”，点击 `navigate('analyze')`。
6. [CoverageView.tsx](../../frontend/web/src/project/CoverageView.tsx) 第 301～310 行：覆盖视图头部保留“回编辑台”，主按钮 `data-testid="coverage-go-export"` 点击 `navigate('export')`。
7. [ProjectPages.tsx](../../frontend/web/src/project/ProjectPages.tsx) 第 575 行附近：导出页侧栏删除 `technical-quality-export-warning` 的静态质量八条 Alert，只保留“需要核对”等由当前后端状态派生的提示。

## 数据与状态

- 页签状态仍由路由和权限系统控制；本卡不改权限、不改 workspace 数据，不改导出检查门禁。
- “下一步”按钮是显式导航，不代表前置业务条件已经完成。真正的检查拦截仍由导出页、后端检查任务和 `RULES_INCOMPLETE/CHECK_BLOCKER_EXISTS` 门禁承担。
- 旧导出引导弹窗曾用 coverage issue 和 blocker 计数决定是否直接跳导出；它被删除是为了避免编辑台绕过覆盖视图质检，也避免重复维护一套静态提示口径。
- 公司默认模型下拉“跟随公司默认（当前：…）”不是本分支新增业务代码；本分支只增加 regression 测试。文档和验收不得把它误写为本卡新能力。

## 关键判断与异常

- 解析失败、抽取为空或降质时不渲染“目录草稿就绪”的成功 Alert，自然不会给错误下一步。
- 已确认目录后不再显示“去确认目录”辅助入口，但主按钮仍进入编辑台撰写。
- 覆盖视图的“前往检查与导出”不做通过性判断；如果仍有阻断，导出页/后端必须继续拦截。这样导航按钮不会伪装成质量签署。
- 本卡没有浏览器端真实点击证据；`data-testid` 静态契约测试只能证明源码中存在正确入口。

## 验证与限制

已验证：

- `frontend/web/tests/unit/iss064-workflow.test.mjs` 断言页签顺序、三处下一步 testid/文案、导出页旧提示移除和编辑台导出引导移除。
- 前端权威套件 `pnpm --dir frontend/web test`：746 passed / 0 failed。
- `pnpm --dir frontend/web exec tsc -b --noEmit`：exit 0；`pnpm --dir frontend/web build`：built in 7.35s。

限制：

- 未运行 Playwright 浏览器链路和 8710 真机验收；最终交互证据由 QA-ISS064-T08 收口。
- 静态测试不能证明视觉布局是否满足 Layout First；PD 需要在浏览器中验收。
- 本卡不解除任何导出阻断；“前往检查与导出”只是导航入口。
