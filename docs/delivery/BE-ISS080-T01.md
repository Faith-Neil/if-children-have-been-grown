# BE-ISS080-T01 交付说明

| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS080-T01 |
| 状态 | in-review |
| 关联 | [ISSUE-080](../../issues/ISSUE-080.md) / [任务卡](../tasks/ISS080-PARSE-UNIFICATION-COMMITMENT-LEDGER.md#be-iss080-t01) / PR #73 |

## 完成内容

三笔实现提交已完成解析单轨化与 `supersede` 解耦、废标 `L0/L1` 全卷闭环、写前自动冻结 `commitment_ledger`。账本经 `technical_facts.commitment_ledger` 冻结，并兼容投影至 `global_fact_sheet` / `prompt_fact_sheet_json`；蓝图卡注入 `owned_commitments` 与 `referenced_commitments`；`write_volume` 启动前自动重冻结，人工事实表值优先。

本轮追加一笔精准封板提交，清零 Devin Review 4 个 P0：

1. `prompt_fact_sheet_json` 不再读取 `global_fact_sheet_snapshot` 中的陈旧 `commitment_ledger` 副本；其余事实字段保持快照语义。人工将响应承诺从 30 分钟改为 15 分钟并重冻结后，Prompt 标量与账本冻结值均为 15 分钟，30 分钟只保留为招标 baseline。
2. `apply_technical_extract` 的活跃去重索引排除因旧版文件替代产生的 `rejected` / `superseded` 历史行。新版文件重解析同 `matter_key` 条款时生成新的活跃行并进入新版挂载池；旧行历史与 `user_removed` 重置审计保留。
3. 废标红线覆盖判定废弃“任意 4 字中文片段命中即通过”和“无特征默认通过”。新判定同时核验核心义务主体、具体动作/交付、英文缩写/数字/型号与量化门槛；特征不可靠时记 `unaddressed` 待核，绝不默认通过。
4. `commitment_ledger` 被严格限定为写前计划立场。写后 `refresh_distilled_types` 必须先确认正文实质命中且量化承诺兑现冻结值；漏写、放宽、冲突或 `missing_evidence` 均保持 `pending_review`。系统仍不自动产出 `deviate`，人工矩阵判定继续最高优先。

## 验收

- ISS076～080 及受影响清洗、评分、目录、约束、矩阵、事实表、蓝图、技术卷定向套件：418 passed, 0 failed。
- `python backend/bid-core/smoke_t06.py`：exit 0，`passed=true`；未调用真实模型。
- `python backend/bid-core/export_openapi.py --check`：exit 0，契约 100% 一致。
- `node scripts/check-project-governance.cjs`：exit 0。
- `node --test tests/governance/*.test.cjs`：12 passed, 0 failed。
- `git diff --check`：exit 0。

## 边界与红线核查

未触碰冻结面文件、前端代码或 OpenAPI 契约；所有新增测试均为跨行业合成样例；未提交 `.audit/`、`nul`、`probe_state.json`、`frontend/web/test-results/`；未新增前端阻塞弹窗或确认步骤；未修改 ISSUE-073～079 状态。

本轮是本地单元/集成与后台冒烟验证。真实 RAGFlow、真实内网模型、生产 MySQL 全链路与生产重部署未在本轮验证，不作生产可用或上线宣称。任务最高保持 in-review，建议 QA/PD/PM 复核后再决定是否合并 PR #73。
