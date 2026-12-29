# BE-ISS084-RC5-T03：来源清册与显性需求锚点

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS084-RC5-T03 |
| 代码解释 | [代码说明](../code/BE-ISS084-RC5-T03.md) |
| 验收 | [RC5 离线验证](../testing/iss084-rc5-field-verification.md) |
| 项目进度 | 已有阶段代码及定向验证，完整合龙和真实现场待验。 |
<!-- task-delivery:end -->

- 关联 [ISSUE-084](../../issues/ISSUE-084.md)，分支 fix/iss084-rc5-field-convergence，基线 main@88c0a08。
- 实际实现：从有效解析页构建 exact file/page/line/span/quote/hash，源编号表/清单、独立强制义务、矩阵及 digest 链接；防止结构标题和选择性句误作强制条款，保留不同物理行，阻止近似合并吞掉独立源义务。来源无法回溯时标 unresolved。
- 验收：来源清册新增合成回归含实际 DOCX upload/parse/workspace；定向 form 62/62、受影响 API/grounding 63/63（阶段数据，完整集成另见 QA）。
- 限制：同源旧版本受保护的重新解析尚不自动启用；现有解析重建矩阵路径需先设计事务化留存，真实四样本 gold 仍待。
- 状态最高 in-review，不建议 PM 标 done。没有真实环境访问、部署或自动合并。
- PRD/ROADMAP/ARCHITECTURE/Issue/任务卡/TASK_BOARD/PROJECT_STATUS/DOCUMENT_INDEX：已登记 RC5 业务质量收敛及阶段边界；不扩大业务范围，不关闭既有 Issue。


2026-12-30 PR #93 评审收口：Devin Review 三项收口：物理显性服务锚点先完成层级判断再区分结构标题与独立短条款；与当前原文位置及实际矩阵条件豁免同时匹配的驻场义务保留审计状态，不伪造有效义务。 验证记录见 [RC5 验证](../testing/iss084-rc5-field-verification.md)，状态仍 in-review。

2026-12-30 PR #93 第二批评审修复：独立质保等无编号来源义务与其续行作为物理边界，防止前一驻场豁免段吞入；识别“需”动作而非“需求/需方”等名词，父级有独立职责时保留自身矩阵条款。 来源组合 100/100 通过，额外嵌套边界 1/1，仍 in-review。详见 [RC5 离线验证](../testing/iss084-rc5-field-verification.md)。
