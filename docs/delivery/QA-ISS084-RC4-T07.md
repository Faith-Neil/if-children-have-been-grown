# QA-ISS084-RC4-T07：独立离线与产品验收阶段交付

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | QA-ISS084-RC4-T07 |
| 代码解释 | 无业务代码，见各开发卡代码说明及独立试验 |
| 验收 | [QA 独立签署](../testing/iss084-rc4-qa-verification.md)、[PD 独立复核](../testing/iss084-rc4-pd-review.md) |
| 项目进度 | 独立受影响后端复测 791/791、13 旧失败全部修复、浏览器 delta 18/18；in-review。完整 CI/现场四样本/PM 验收待完成，不建议标 done。 |
<!-- task-delivery:end -->

关联 [ISSUE-084](../../issues/ISSUE-084.md)；不部署，不访问真实生产环境。MySQL 由 CI 独立验证；真实 Qwen/RAGFlow 与原始样本的生成、实际 Word 重分页、真实环境性能需 PM 授权后执行。治理状态不超过 in-review。

## 二轮评审与 CI 修复

对应任务的修复、实际回归与未验证限制见 [二轮验证](../testing/iss084-rc4-review-repair-verification.md)。保留 in-review，不建议标 done。

第三轮 CI 与评审：完整后端回归与审查复核。实际结果及局限见 [三轮验证](../testing/iss084-rc4-review-repair-verification.md)；保持 in-review。
