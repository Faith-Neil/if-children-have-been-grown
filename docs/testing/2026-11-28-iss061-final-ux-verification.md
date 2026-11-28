为什么有这个文件：登记 ISSUE-061 上线前前端收官的验证命令、结果与未覆盖边界。

# ISSUE-061 上线前前端收官验证登记

| 日期 | revision | 范围 | 结论 |
|---|---|---|---|
| 2026-11-28 | frontend-final-ux-qc-r1 | 覆盖质检台、导出闭环、编辑台工具栏/窄屏助手、项目列表/审计/后台设置遗留 Bug、测试基线清零、Devin Review 收尾 | 本地验证通过；任务保持 in-review，未合并未发布 |

## 已执行验证

| 验证 | 命令 / 方式 | 结果 |
|---|---|---|
| 前端类型检查 | `pnpm --dir frontend/web exec tsc -b --noEmit` | 通过，exit 0 |
| 前端生产构建 | `pnpm --dir frontend/web build` | 通过，Vite 构建成功；仅有既存 chunk 体积提示 |
| 前端全量单测 | `pnpm --dir frontend/web test` | 730 passed / 0 failed |
| 覆盖质检纯逻辑 | `node --test tests/unit/coverage-qc.test.mjs` | 5 passed（含章节风险排序） |
| 项目列表服务端查询契约 | `node --test tests/unit/project-list-server-query.test.mjs` | 3 passed |
| RAGFlow 密钥语义 | `node --test tests/unit/ragflow-config-modal.test.mjs` | 6 passed |
| 审计服务端模式 | `node --test tests/unit/audit-server-mode.test.mjs` | 4 passed（服务端直渲染、`user.login`、system 自动锁定、日期参数） |
| 任务路由只读候选前端契约 | `node --test tests/unit/task-model-route-options.test.mjs` | 1 passed |
| 公司设置与合规范围 | `python -m pytest tests/backend/test_compliance_rules_scope.py -q` | 12 passed |
| 审计/后台 RBAC | `python -m pytest tests/backend/test_issue059_audit_rbac.py tests/backend/test_admin_rbac_security_cleanup.py tests/backend/test_company_settings_rbac_glue.py -q` | 19 passed |
| 审计分页与项目涉密筛选新增回归 | 两条聚焦 pytest | 2 passed |
| Devin Review 后端收尾回归 | `python -m pytest tests/backend/test_compliance_rules_scope.py tests/backend/test_issue059_audit_rbac.py tests/backend/test_admin_rbac_security_cleanup.py tests/backend/test_company_settings_rbac_glue.py tests/backend/test_issue059_round3_review.py tests/backend/test_project_dictionary_alignment.py tests/backend/test_task_model_routes.py -q` | 61 passed（跨租户 system 选项、跨页日期过滤、任务路由候选、sensitive 更新时间、任务路由既有套件） |
| OpenAPI 契约 | `python backend/bid-core/export_openapi.py --check` | 通过，100% consistent |
| Playwright 关键巡检 | `npx playwright test -c e2e/playwright.config.ts e2e/iss061-final-ux.spec.ts` | 4 passed / 0 failed |

## Playwright 覆盖点

1. 1440px 与 1280px 编辑台工具栏右侧 `版本`、`保存草稿`、`提交本节` 保持同一行；格式工具栏不含重复「开始生成」。
2. 960px 窄屏编辑台可打开右侧写作助手抽屉。
3. 编辑台导出提示进入覆盖质检台，默认待处理问题视图、按章折叠、展开警示原文；点击「已核无误，消警」后警示消失但不自动确认本节，再点击导出入口进入导出页；底部过滤条款只读区保留。
4. 「提交 409 INPUT_FINGERPRINT_STALE → 点击恢复 → 提交成功 → 继续编辑 → 保存草稿」真实 Chromium 闭环通过。

## 基线测试清理

- 编辑器历史栈闭包测试已按当前“同一项目页签切换不重新读取工作区”的真实实现改写，迟到 401、dirty guard 与 indexed history 仍保留验证。
- 已下线的 `dict-config-page` 与旧 `company-settings-sync` 测试文件清理；公司设置表单/API 静态契约改为当前真实页面与后端字段。
- `test_task_model_routes.py` 夹具按平台管理员模型管理边界修正：平台管理员代建租户模型，公司管理员保存任务路由；模型回复补真实引用标记以通过现行预检。
- 项目快照测试对齐当前 20 列持久化结构（含最近访问与项目状态），不是放宽业务门禁。
- `UpdateCompanySettingsRequest` 补齐密码策略、会话、循环轮次、查重字数与 `custom_settings` 字段，`test_r29_...` 已通过。

## 局限与诚实边界

- Playwright 覆盖质检台用例通过路由注入合成覆盖行验证交互闭环；没有宣称重庆中烟 161 行真实项目已在 3407 MySQL 中完成质检。
- 未执行完整两卷导出，不声称导出全链路上线。
- 真实内网模型、真实 RAGFlow 与生产容器未在本轮重跑。
