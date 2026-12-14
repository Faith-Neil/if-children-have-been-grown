# BE-ISS080-T01 代码说明

| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS080-T01 |
| 状态 | in-review |
| 关联 | [ISSUE-080](../../issues/ISSUE-080.md) / [任务卡](../tasks/ISS080-PARSE-UNIFICATION-COMMITMENT-LEDGER.md#be-iss080-t01) |

## 实现说明

- 清洗分流同时消费 text 与原始 quote，并用禁止性谓语 + 廉洁风险语义类组合识别廉政条款；保密、信息安全、知识产权不因通用禁止句式误分流。
- 行业识别改为关键词命中数 × 区分度权重的置信计分。
- 模型评分审计拒绝的同页同主题客观项不得被规则侧补回；旧版 supersede 语境的 user_removed 在新版命中时回归挂载池并留审计。
- constraint_check 增加全卷 unaddressed 检测与明确否定/退让语义检测，双重否定不误报。
- commitment_ledger 分类 SLA、人数、频次、质保、交付、红线和资质业绩；stance 只会自动产出 comply/exceed/missing_evidence，绝不自动 deviate。

未触碰冻结面；所有新增测试均为跨行业合成样例；未提交 `.audit/`、`nul`、`probe_state.json`、`frontend/web/test-results/`。
