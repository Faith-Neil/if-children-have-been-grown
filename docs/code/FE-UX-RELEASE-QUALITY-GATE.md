# FE-UX-RELEASE-QUALITY-GATE：代码解释

- 对应任务、Issue、交付文档：FE-UX-RELEASE-QUALITY-GATE / ISSUE-061 / [交付](../delivery/FE-UX-RELEASE-QUALITY-GATE.md)
- 日期、实际代码路径、提交 / PR：2026-11-28；frontend/web/tests、tests/backend、spec/openapi/demo-v1.json、docs/testing；PR #58（待复核，未合入）

## 改了什么以及为什么

清理过时前端测试，修复 company settings 字段缺口，跑通类型/构建/单测/后端/OpenAPI/Playwright/治理。原行为把关键核对分散在逐行平铺、重复控件或只限当前分页/最新 100 条的数据切面中，用户在导出前无法形成可靠闭环。

## 入口和调用顺序

前端从项目页签、编辑台主路径或后台设置页进入对应组件；服务端筛选与审计分页通过 `/api/v1` 查询参数进入领域服务或仓储，再返回分页元数据。覆盖质检台使用 `coverage-qc.ts` 统一计算问题、评分点和章节聚合，避免页面与导出引导口径分叉。

## 数据与状态

项目列表涉密筛选、审计日志分页检索和公司设置字段由后端契约承载；编辑器本地脏状态、助手抽屉、指纹恢复与覆盖消警仍遵循既有 revision、lease、哈希/审计留痕机制，不放宽导出门禁。

## 关键判断与异常

负偏离、生成失败、废标待核和未消警警示进入待处理问题；模型管理仍仅限 platform_admin，公司管理员只配置任务路由；RAGFlow 显式“不使用密钥”才传空串，未触碰密钥时保持掩码/继承语义。

## 验证与限制

见 [验证登记](../testing/2026-11-28-iss061-final-ux-verification.md)。浏览器覆盖质检台使用注入合成覆盖行验证交互闭环，真实 161 行客户项目仍需 PM 现场复核。
