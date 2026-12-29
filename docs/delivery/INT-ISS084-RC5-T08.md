# INT-ISS084-RC5-T08：问题读取热点及分阶段性能度量

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | INT-ISS084-RC5-T08 |
| 代码解释 | [代码说明](../code/INT-ISS084-RC5-T08.md) |
| 验收 | [RC5 离线验证](../testing/iss084-rc5-field-verification.md) |
| 项目进度 | 已有阶段代码及定向验证，完整合龙和真实现场待验。 |
<!-- task-delivery:end -->

- 关联 [ISSUE-084](../../issues/ISSUE-084.md)，分支 fix/iss084-rc5-field-convergence，基线 main@88c0a08。
- 实际实现：本章问题定位使用请求内源行索引与唯一文本查询 memo；复查及企业已知事实集合在同一次读取复用，按实际块/原始选择区分；不跨请求缓存客户正文、不弱化授权。workspace/章节问题真实 GET 成功响应 Server-Timing 仅记录数值耗时。
- 验收：真实内存 HTTP 合成压力 701 段/300 要求/200 问题，5 次暖请求中位数 1188.51→90.88ms，重复已知数值提取 200→2、复查 200→1，结果 200 行一致；复跑中位 57.80ms，非生产承诺。8/8 确认权限/定位/缓存回归。
- 限制：现有 scoped read 会在返回状态中重建会话；未切到可能破坏撤权复核的路径。完整 workspace、DB 和生成中的 health 实测 SLO 待现场。
- 状态最高 in-review，不建议 PM 标 done。没有真实环境访问、部署或自动合并。
- PRD/ROADMAP/ARCHITECTURE/Issue/任务卡/TASK_BOARD/PROJECT_STATUS/DOCUMENT_INDEX：已登记 RC5 业务质量收敛及阶段边界；不扩大业务范围，不关闭既有 Issue。
