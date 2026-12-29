# AI-ISS084-RC5-T06：RAG 数据状态与消费审计

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | AI-ISS084-RC5-T06 |
| 代码解释 | [代码说明](../code/AI-ISS084-RC5-T06.md) |
| 验收 | [RC5 离线验证](../testing/iss084-rc5-field-verification.md) |
| 项目进度 | 已有阶段代码及定向验证，完整合龙和真实现场待验。 |
<!-- task-delivery:end -->

- 关联 [ISSUE-084](../../issues/ISSUE-084.md)，分支 fix/iss084-rc5-field-convergence，基线 main@88c0a08。
- 实际实现：本地登记数量不代表远端库实际状态；区分本地未同步、配置错误、超时/404/权限/零召回/过滤空，报错不传反射敏感信息。多产品共同节在已验证项目产品内分配候选和预算，记录 dataset/doc/source/chunk/消费；保留历史快照兼容和硬隔离。Schema/OpenAPI/TS 同步。
- 验收：检索初始定向 65 项通过、契约/新状态 22 项通过、最终预算和适用性定向 42 项通过；OpenAPI check 通过阶段记录。
- 限制：无 .19 只读现场权限或原始证据，实际远端数量/解析状态/超时404根因未知；不能宣称真实选库已修好。
- 状态最高 in-review，不建议 PM 标 done。没有真实环境访问、部署或自动合并。
- PRD/ROADMAP/ARCHITECTURE/Issue/任务卡/TASK_BOARD/PROJECT_STATUS/DOCUMENT_INDEX：已登记 RC5 业务质量收敛及阶段边界；不扩大业务范围，不关闭既有 Issue。
