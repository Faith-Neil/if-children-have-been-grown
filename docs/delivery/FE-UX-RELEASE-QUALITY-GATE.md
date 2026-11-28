为什么有这个文件：登记 FE-UX-RELEASE-QUALITY-GATE 的实际上线前收官交付与验收证据。

# FE-UX-RELEASE-QUALITY-GATE：上线前测试清零与收官验证登记交付

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | FE-UX-RELEASE-QUALITY-GATE |
| 代码解释 | [代码说明](../code/FE-UX-RELEASE-QUALITY-GATE.md) |
| 验收 | 前端类型检查通过；生产构建通过；前端权威单元测试通过；受影响后端测试通过；OpenAPI 契约检查通过；Playwright 关键交互巡检结果见 [验证登记](../testing/2026-11-28-iss061-final-ux-verification.md)。 |
| 项目进度 | in-review。建议 PM 复核后标 done；未合并、未发布。 |
<!-- task-delivery:end -->

## 完成内容与变更文件

清理过时前端测试，修复 company settings 字段缺口，跑通类型/构建/单测/后端/OpenAPI/Playwright/治理。主要路径：frontend/web/tests、tests/backend、spec/openapi/demo-v1.json、docs/testing。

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

- 新增审计服务端模式、任务路由只读候选接口与章节排序测试；前端全量单元测试更新为 730 passed / 0 failed。
- 修复既有 `test_task_model_routes.py` 夹具：模型配置按平台管理员权限边界由平台管理员代建，路由仍由公司管理员保存；同时适配引用标记预检。
- OpenAPI 契约已重新导出并检查，新增任务路由候选接口与审计日期参数纳入 `spec/openapi/demo-v1.json`。


## 风险与后续

真实客户项目仍需 PM 在 3407 MySQL 与内网模型环境复核；本轮不声称完整两卷导出已上线。
