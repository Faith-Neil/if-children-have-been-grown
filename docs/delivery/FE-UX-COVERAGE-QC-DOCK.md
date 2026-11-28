为什么有这个文件：登记 FE-UX-COVERAGE-QC-DOCK 的实际上线前收官交付与验收证据。

# FE-UX-COVERAGE-QC-DOCK：覆盖视图重构为导出前质检台交付

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | FE-UX-COVERAGE-QC-DOCK |
| 代码解释 | [代码说明](../code/FE-UX-COVERAGE-QC-DOCK.md) |
| 验收 | 前端类型检查通过；生产构建通过；前端权威单元测试通过；受影响后端测试通过；OpenAPI 契约检查通过；Playwright 关键交互巡检结果见 [验证登记](../testing/2026-11-28-iss061-final-ux-verification.md)。 |
| 项目进度 | in-review。建议 PM 复核后标 done；未合并、未发布。 |
<!-- task-delivery:end -->

## 完成内容与变更文件

三聚焦视图、按章聚合折叠、警示原文、消警/确认/跳编辑与过滤条款保留。主要路径：frontend/web/src/project/CoverageView.tsx、coverage-qc.ts、coverage-qc.test.mjs。

## 验收结果

- `pnpm --dir frontend/web exec tsc -b --noEmit`：通过。
- `pnpm --dir frontend/web build`：通过。
- `pnpm --dir frontend/web test`：全量单元测试通过（最终次数以验证登记为准）。
- 受影响后端 pytest 与 `python backend/bid-core/export_openapi.py --check`：通过。
- Playwright：`frontend/web/e2e/iss061-final-ux.spec.ts` 覆盖工具栏、窄屏助手、质检台消警与 409 恢复。

## 文档与 Issue 同步

| 对象 | 更新或无影响的理由 |
|---|---|
| PRD | 无影响：不扩大业务规则，只修复既有主链路体验与缺陷 |
| ROADMAP | 无影响：仍属上线前收官质量门禁 |
| ARCHITECTURE | 有影响：覆盖质检聚合、导出阻断引导与审计/项目列表查询契约已在代码说明记录 |
| Issue 看板/详情 | ISSUE-061 保持 in-review |
| TASK_BOARD / PROJECT_STATUS | 已同步 in-review |
| DOCUMENT_INDEX | 已登记本交付、代码说明与验证记录 |

## Devin Review 收尾修正

- 修正章节排序键：`Math.min` 不再恒并入 `0`，生成失败、负偏离与高风险章节真实排在前面，并补充排序单测。
- 质检台导出入口不再因质检提醒硬禁用；按钮文案区分“前往导出页（内部稿可导出）”与无问题时的确认导出。
- Playwright mock 已修正：消警只清警示，不自动把覆盖行标成已人工确认。
- 黄灯封板补充：章节排序先按章内最高质检风险（失败、负偏离、废标待核、核验警示），同风险再按状态与章节号；已生成负偏离章节先于无问题待生成章节。



## 风险与后续

真实客户项目仍需 PM 在 3407 MySQL 与内网模型环境复核；本轮不声称完整两卷导出已上线。
