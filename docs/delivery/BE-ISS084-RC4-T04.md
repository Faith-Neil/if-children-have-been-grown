# BE-ISS084-RC4-T04：容量规划与大纲模式交付

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS084-RC4-T04 |
| 代码解释 | [代码说明](../code/BE-ISS084-RC4-T04.md) |
| 验收 | [定向与集成验证](../testing/iss084-rc4-t04-verification.md) |
| 项目进度 | 本地已实现主要根因收敛，in-review；真实环境、PM 放行待后续。 |
<!-- task-delivery:end -->

- 关联 [ISSUE-084](../../issues/ISSUE-084.md)，基线 main@76bb6fd；未合入、未部署。

## 实际变更

模型语义结构与确定性可行分配分离，保留原评分父项分值与身份，必要时加真实子叶。主响应 ID、上下文预算与最小响应成本核验；约束引用不冒充主责，超长不可分或预算不可行明确拒绝。实际 Prompt 强制项超预算不静默裁掉。失败切换保留旧模式与正文。

## 验收与限制

149 条合成主责，7 批模型集中挂首叶，扩展到 9 叶，最大 31≤37；实际提示词保留 141 个技术义务点，新增 8 例、39 定向复测、质量正反例 5/5。制造真机未重跑。

## 文档同步

PRD 产品范围不扩大，防误操作及递交门禁见 rc4 补充；ROADMAP 依赖与退出验收；ARCHITECTURE 状态、来源、资格、渲染契约见已登记设计。Issue/任务卡/看板/索引/项目进度同步；不改受保护文件及原始参考文档，不写真实数据。最高 in-review，不建议标 done。

## 二轮评审与 CI 修复

对应任务的修复、实际回归与未验证限制见 [二轮验证](../testing/iss084-rc4-review-repair-verification.md)。保留 in-review，不建议标 done。

第三轮 CI 与评审：内部系统迁移和用户确认身份分离。实际结果及局限见 [三轮验证](../testing/iss084-rc4-review-repair-verification.md)；保持 in-review。
