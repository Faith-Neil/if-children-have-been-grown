为什么有这个文件：登记 FE-UX-EXPORT-QC-LOOP 的实际上线前收官交付与验收证据。

# FE-UX-EXPORT-QC-LOOP：导出阻断与覆盖质检台闭环交付

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | FE-UX-EXPORT-QC-LOOP |
| 代码解释 | [代码说明](../code/FE-UX-EXPORT-QC-LOOP.md) |
| 验收 | 前端类型检查通过；生产构建通过；前端权威单元测试通过；受影响后端测试通过；OpenAPI 契约检查通过；Playwright 关键交互巡检结果见 [验证登记](../testing/2026-11-28-iss061-final-ux-verification.md)。 |
| 项目进度 | in-review。建议 PM 复核后标 done；未合并、未发布。 |
<!-- task-delivery:end -->

## 完成内容与变更文件

导出阻断弹窗携带待处理数量直达质检台，质检台主按钮返回导出。主要路径：frontend/web/src/editor/EditorPage.tsx、frontend/web/src/project/export-checks-core.ts。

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

- 编辑台导出引导弹窗同时提供“去覆盖质检台处理”和“仍前往导出页（可导出内部稿）”；内部稿通道恢复，正式递交版仍由导出页与服务端门禁拦截。
- 弹窗正文明确分列覆盖质检提醒与检查阻断数量，按钮只引用质检提醒数量，不再用混淆总数。
- Playwright 已补真实跳转链路：编辑台提示 → 覆盖质检台 → 消警仍未确认 → 点击导出入口 → 导出页。


## 风险与后续

真实客户项目仍需 PM 在 3407 MySQL 与内网模型环境复核；本轮不声称完整两卷导出已上线。
