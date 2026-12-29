# AI-ISS084-RC5-T04：统一事实判定与 R30

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | AI-ISS084-RC5-T04 |
| 代码解释 | [代码说明](../code/AI-ISS084-RC5-T04.md) |
| 验收 | [RC5 离线验证](../testing/iss084-rc5-field-verification.md) |
| 项目进度 | 已有阶段代码及定向验证，完整合龙和真实现场待验。 |
<!-- task-delivery:end -->

- 关联 [ISSUE-084](../../issues/ISSUE-084.md)，分支 fix/iss084-rc5-field-convergence，基线 main@88c0a08。
- 实际实现：新 claim_contracts 和 evaluate_generated_claims 生成原句、语义、源依据、位置与待核验判定；付款顺序向量及完整性与真实来源比对，重复正确计划单独处理；质保、频次、量值动作、工作日/自然时长、未核验能力和联系方式。R30 不按标题推定免扫，输出扫描计数/哈希和失败原因；付款错误正式门禁硬阻断，不能用占位替换抹去冲突证据。
- 验收：新增合成 Claim/R30 及真实本地 HTTP 阻断测试；初始既有 46 个 RC3/RC4/R30 重点回归通过，最终集成另见 QA。
- 限制：语义判定仍需实际原文与模型复验，不能把空扫描或未接真实模型认定成功。
- 状态最高 in-review，不建议 PM 标 done。没有真实环境访问、部署或自动合并。
- PRD/ROADMAP/ARCHITECTURE/Issue/任务卡/TASK_BOARD/PROJECT_STATUS/DOCUMENT_INDEX：已登记 RC5 业务质量收敛及阶段边界；不扩大业务范围，不关闭既有 Issue。


2026-12-30 PR #93 评审收口：Devin Review：付款完整计划依实际来源的事件种类、顺序、比例及合计 100% 判定，而非固定四季度。重复/漏项/错序/矛盾来源仍阻断。 验证记录见 [RC5 验证](../testing/iss084-rc5-field-verification.md)，状态仍 in-review。
