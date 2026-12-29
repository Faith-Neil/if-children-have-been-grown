# FE-ISS084-RC5-T01：编辑器原文投影与草稿保护

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | FE-ISS084-RC5-T01 |
| 代码解释 | [代码说明](../code/FE-ISS084-RC5-T01.md) |
| 验收 | [RC5 离线验证](../testing/iss084-rc5-field-verification.md) |
| 项目进度 | 已有阶段代码及定向验证，完整合龙和真实现场待验。 |
<!-- task-delivery:end -->

- 关联 [ISSUE-084](../../issues/ISSUE-084.md)，分支 fix/iss084-rc5-field-convergence，基线 main@88c0a08。
- 实际实现：PaperEditor、paper-markdown、EditorPage：保存原始 Markdown 与纸面投影基准；权限切换的非文档事务不发布草稿，真实编辑只更新受影响块；撤销回原基准保留原字节；光标、问题定位以经核验的源坐标为准，歧义不猜测。
- 验收：实际 localhost 浏览器复现：原基线期待 2 个问题标记而收到 0；RC5 新复杂正文/真实草稿/撤销、旧重复标题续写、工具条/表格、选区改写定向验证通过。最终完整 E2E 另行签署。
- 限制：真实长文、MySQL 以及实际权限负载复验未完成。
- 状态最高 in-review，不建议 PM 标 done。没有真实环境访问、部署或自动合并。
- PRD/ROADMAP/ARCHITECTURE/Issue/任务卡/TASK_BOARD/PROJECT_STATUS/DOCUMENT_INDEX：已登记 RC5 业务质量收敛及阶段边界；不扩大业务范围，不关闭既有 Issue。

2026-12-30 PR #93 CI 路由收口：快速历史导航返回项目时，旧全局会话读取不能覆盖新路由授权/页面；仅已完成并且具有当前项目权限的工作区可复用，普通同项目标签切换保留正在提交后的合法刷新，无冗余请求。原代码浏览器定向红灯，最终连续三轮四例共 12/12，含旧会话成功与 403、真实保存后的单次刷新。仍 in-review，见 [RC5 验证记录](../testing/iss084-rc5-field-verification.md)。
