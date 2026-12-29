# BE-ISS084-RC5-T05：双锚点目录和确认

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS084-RC5-T05 |
| 代码解释 | [代码说明](../code/BE-ISS084-RC5-T05.md) |
| 验收 | [RC5 离线验证](../testing/iss084-rc5-field-verification.md) |
| 项目进度 | 已有阶段代码及定向验证，完整合龙和真实现场待验。 |
<!-- task-delivery:end -->

- 关联 [ISSUE-084](../../issues/ISSUE-084.md)，分支 fix/iss084-rc5-field-convergence，基线 main@88c0a08。
- 实际实现：原评分镜像主干保留，已证显性服务锚点按原件顺序镜像并保留物理 ID；混合模式唯一主挂载及独立章，已有 score subitem 与原文匹配时明确绑定；现有 public mode 兼容，源模式单独显示。容量保留同一来源、成功批次映射，局部失败重试；确认前核对锚点覆盖和源版本、人工改目录不能吞原必须项。
- 验收：原评分模式、容量、版本回归和新双锚点测试通过阶段定向；实际 DOCX 端到端合成测试及最新汇合待 QA 确认。
- 限制：未执行真实模型大纲、制造高密度负载、实际源 8 项；未证语义或真正歧义仍阻断。
- 状态最高 in-review，不建议 PM 标 done。没有真实环境访问、部署或自动合并。
- PRD/ROADMAP/ARCHITECTURE/Issue/任务卡/TASK_BOARD/PROJECT_STATUS/DOCUMENT_INDEX：已登记 RC5 业务质量收敛及阶段边界；不扩大业务范围，不关闭既有 Issue。


2026-12-30 PR #93 评审收口：Devin Review：双锚点目录及确认不挂载已核实的条件豁免锚，同时保留独立短清单叶子；其他未核实或未豁免的必答项继续阻断，无条件静默降级。 验证记录见 [RC5 验证](../testing/iss084-rc5-field-verification.md)，状态仍 in-review。

2026-12-30 PR #93 第二批评审修复：目录只排除已证实豁免的源锚；独立质保、其解释续行及有明确动作的父级均按独立源身份挂载，不以子级链接代替父级义务。合成 DOCX 实际上传、解析、目录确认通过。 来源组合 100/100 通过，额外嵌套边界 1/1，仍 in-review。详见 [RC5 离线验证](../testing/iss084-rc5-field-verification.md)。
