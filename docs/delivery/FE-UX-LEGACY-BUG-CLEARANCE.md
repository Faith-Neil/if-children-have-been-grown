为什么有这个文件：登记 FE-UX-LEGACY-BUG-CLEARANCE 的实际上线前收官交付与验收证据。

# FE-UX-LEGACY-BUG-CLEARANCE：PR #52～#56 遗留前端真实 Bug 清零交付

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | FE-UX-LEGACY-BUG-CLEARANCE |
| 代码解释 | [代码说明](../code/FE-UX-LEGACY-BUG-CLEARANCE.md) |
| 验收 | 前端类型检查通过；生产构建通过；前端权威单元测试通过；受影响后端测试通过；OpenAPI 契约检查通过；Playwright 关键交互巡检结果见 [验证登记](../testing/2026-11-28-iss061-final-ux-verification.md)。 |
| 项目进度 | in-review。建议 PM 复核后标 done；未合并、未发布。 |
<!-- task-delivery:end -->

## 完成内容与变更文件

涉密服务端过滤、删除刷新、updated_at 排序、审计分页检索、任务路由、超时/上限透传、不使用密钥显式保存。主要路径：项目列表、审计日志、公司设置、模型与 RAGFlow 弹窗及前后端契约。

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

- 审计 `system` 筛选项只从当前租户可见审计记录推导，补跨租户隔离回归；起止日期下沉服务端，在 `total` 与分页前过滤，纯日期兼容口径按服务器本地日期转换为次日 00:00:00（不含）。
- 服务端分页模式不再本地二次过滤；`item.operator` 固定作为操作人，`user_id` / `target_user_id` 作为受影响账号单独保存，`user.login` 与 system 自动锁定记录均可真实渲染。
- 新增 `GET /api/v1/task-model-routes/options` 只读候选接口，范围与保存校验一致且不返回密钥/地址；公司管理员可拉取、选择并保存任务路由，模型管理接口仍未放开。
- `sensitive` 纳入实际基本信息变更时间口径：仅切换涉密标记会推进 `updated_at` 并参与最近更新排序，重复保存相同值不推进，人工修改标记字段范围不变。
- 黄灯封板补充：前端日期控件提交浏览器本地时区 ISO 边界；后端统一 UTC 并按 `[start, end)` 过滤；新增 `category` 服务端过滤；`operator` 只匹配真实执行人，不再匹配受影响账号。


## 风险与后续

真实客户项目仍需 PM 在 3407 MySQL 与内网模型环境复核；本轮不声称完整两卷导出已上线。
