# BE-ISS084-RC5-T02：安全诊断与日志

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS084-RC5-T02 |
| 代码解释 | [代码说明](../code/BE-ISS084-RC5-T02.md) |
| 验收 | [RC5 离线验证](../testing/iss084-rc5-field-verification.md) |
| 项目进度 | 已有阶段代码及定向验证，完整合龙和真实现场待验。 |
<!-- task-delivery:end -->

- 关联 [ISSUE-084](../../issues/ISSUE-084.md)，分支 fix/iss084-rc5-field-convergence，基线 main@88c0a08。
- 实际实现：HTTP/SSE 响应和浏览器异常诊断脱敏；原始 URI/异常正文不写 access/error 日志，保留 trace、模板和已知错误分类。模型接口避免回显请求凭据，跨分块凭据 fail-closed；目录拒绝将原始输出写入摘录，仅记录受控结构键及计数。
- 验收：安全后端定向 61 passed/1 skipped、助手流式及新 canary 24/24，前端定向 28/28、类型检查通过。
- 限制：不声称已经查明现场令牌泄漏路径；真实凭据和现场日志未查看。
- 状态最高 in-review，不建议 PM 标 done。没有真实环境访问、部署或自动合并。
- PRD/ROADMAP/ARCHITECTURE/Issue/任务卡/TASK_BOARD/PROJECT_STATUS/DOCUMENT_INDEX：已登记 RC5 业务质量收敛及阶段边界；不扩大业务范围，不关闭既有 Issue。
