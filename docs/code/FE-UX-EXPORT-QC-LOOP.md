# FE-UX-EXPORT-QC-LOOP：代码解释

- 对应任务、Issue、交付文档：FE-UX-EXPORT-QC-LOOP / ISSUE-061 / [交付](../delivery/FE-UX-EXPORT-QC-LOOP.md)
- 日期、实际代码路径、提交 / PR：2026-11-28；frontend/web/src/editor/EditorPage.tsx、frontend/web/src/project/CoverageView.tsx、frontend/web/src/project/coverage-qc.ts；PR #58（待复核，未合入）

## 改了什么以及为什么

导出引导弹窗将覆盖质检提醒与检查阻断分开计数，同时提供质检台处理和继续前往导出页两个入口。覆盖质检问题只作为导出前提醒，不硬阻断内部稿；正式递交版仍由导出页状态和服务端门禁决定。

## 入口和调用顺序

前端从项目页签、编辑台主路径或后台设置页进入对应组件；服务端筛选与审计分页通过 `/api/v1` 查询参数进入领域服务或仓储，再返回分页元数据。覆盖质检台使用 `coverage-qc.ts` 统一计算问题、评分点和章节聚合，避免页面与导出引导口径分叉。

## 数据与状态

项目列表涉密筛选、审计日志分页检索和公司设置字段由后端契约承载；编辑器本地脏状态、助手抽屉、指纹恢复与覆盖消警仍遵循既有 revision、lease、哈希/审计留痕机制，不放宽导出门禁。

## 关键判断与异常

负偏离、生成失败、废标待核和未消警警示进入待处理问题；模型管理仍仅限 platform_admin，公司管理员只配置任务路由；RAGFlow 显式“不使用密钥”才传空串，未触碰密钥时保持掩码/继承语义。

## 验证与限制

见 [验证登记](../testing/2026-11-28-iss061-final-ux-verification.md)。浏览器覆盖质检台使用注入合成覆盖行验证交互闭环，真实 161 行客户项目仍需 PM 现场复核。
