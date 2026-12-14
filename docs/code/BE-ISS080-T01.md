# BE-ISS080-T01 代码说明

| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS080-T01 |
| 状态 | in-review |
| 关联 | [ISSUE-080](../../issues/ISSUE-080.md) / [任务卡](../tasks/ISS080-PARSE-UNIFICATION-COMMITMENT-LEDGER.md#be-iss080-t01) |

## 实现说明

### 解析单轨化与 supersede 解耦

- `technical_clause_cleaning.py` 同时消费清洗后 `text` 与原始 `quote`，并用禁止性谓语 + 廉洁风险语义类组合识别廉政条款；保密、信息安全、知识产权不因通用禁止句式误分流。
- `industry_writing_guide.py` 改为关键词命中数 × 区分度权重的置信计分，避免跨行业文本顺带提到技术词时抢占行业判断。
- `technical_clause_extract.py` / `scoring_table.py` 保留混排评分项完整 `criteria`，并让模型评分审计拒绝的同页同主题客观项不再被规则侧补回。
- `technical_clause_extract.py` 的活跃去重索引现在排除 `effective_status == "superseded"`、带文件替代标记或来源文件已被替代的历史行。新版文件重解析同 `matter_key` 时创建新的有效活跃行；`_inactive_superseded_hit` 只用于识别旧行并补写 `supersede_mount_audit.new_requirement_id`，不再把新版来源追加进 rejected 旧行后静默吞掉。

### 废标红线实质闭环

- `technical_constraint_check.py` 继续统一负责 `L0/L1` 技术硬约束全卷闭环、写反/放宽检测与冲突状态。
- 新增 `technical_constraint_coverage.py` 作为跨行业实质覆盖判定模块：抽取核心义务主体、动作/交付动词、英文缩写、标准/型号 token、服务窗口与量化门槛；时限类上限按更短或等同为兑现，人数/频次/比例/容量类下限按更高或等同为兑现。无法可靠提取特征时返回未覆盖，由上层记 `unaddressed`。
- `_violates` 的明确否定、退让、部分响应与另行收费检测保留；正常承诺和双重否定不按违背处理。

### 写前承诺账本与写后蒸馏

- `commitment_ledger.py` 分类 SLA、人数、频次、质保、交付、红线和资质业绩；自动 stance 只会是 `comply`、`exceed` 或 `missing_evidence`，绝不自动产出 `deviate`。
- `technical_fact_sheet.py` 的 `prompt_fact_sheet_json` 对其他事实字段继续使用确认快照，但 `commitment_ledger` 始终读取 `workflow["technical_facts"]["commitment_ledger"]` 的 live 冻结结果，避免人工改表并重冻结后 Prompt 仍注入旧值。
- `technical_response_distill.py` 将账本严格限定为写前计划立场。人工/矩阵 `row.response_type` 仍最高优先；非人工行必须先由正文命中核验通过，再用冻结值生成量化槽位或通用数量约束检查正文。漏写、放宽、冲突、缺量化承诺或 `missing_evidence` 均为 `pending_review`。
- 写后投影记录 `distilled_ledger_version`；账本版本变化后，覆盖视图不再沿用旧的哈希一致投影，而是按最新正文与最新账本现算。`coverage_response_type` 与 `technical_response_plan._coverage_type` 已统一传入 workflow。

## 兼容与边界

未触碰冻结面；未删除既有 workflow/workspace 只读投影键；未改前端代码或 OpenAPI 契约；所有新增测试均为跨行业合成样例。真实 RAGFlow、真实内网模型与生产 MySQL 不在本轮验证范围内。
