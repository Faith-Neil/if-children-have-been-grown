# BE-ISS084-RC4-T04：容量规划与大纲模式代码说明

关联 [ISSUE-084](../../issues/ISSUE-084.md)、[交付](../delivery/BE-ISS084-RC4-T04.md)、[验证](../testing/iss084-rc4-t04-verification.md)。

## 入口与数据流

核心模块：outline_capacity / technical_digest_outline / scoring_mirror_outline / outline_auto_mount / technical_outline / technical_blueprint / technical_scope / technical_quality。

模型语义结构与确定性可行分配分离，保留原评分父项分值与身份，必要时加真实子叶。主响应 ID、上下文预算与最小响应成本核验；约束引用不冒充主责，超长不可分或预算不可行明确拒绝。实际 Prompt 强制项超预算不静默裁掉。失败切换保留旧模式与正文。

## 局限

149 条合成主责，7 批模型集中挂首叶，扩展到 9 叶，最大 31≤37；实际提示词保留 141 个技术义务点，新增 8 例、39 定向复测、质量正反例 5/5。制造真机未重跑。

## 二轮审查补充

目录内容变更经同事务版本化，历史正文与草稿保留；不变则不增版本。 见 [二轮验证](../testing/iss084-rc4-review-repair-verification.md)。

第三轮评审：内部系统迁移归属和真实授权签名分离；同目录唯一有序证明成立时保留完整原文字节，歧义迁移拒绝。 [验证记录](../testing/iss084-rc4-review-repair-verification.md)。
