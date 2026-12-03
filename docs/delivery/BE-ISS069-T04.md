为什么有这个文件：记录 BE-ISS069-T04 实际完成内容、验收证据与限制。

它解决什么问题：交付可追溯；状态最高推至 in-review，由 QA/PD/PM 验收后收口。

# BE-ISS069-T04 交付：矩阵红线与跨章一致性收口

| 项目 | 内容 |
|---|---|
| 状态 | done；PR #65 已合入 main（`bb91903`），按用户/PM 本轮明确指示收口；未发布 |
| 关联 Issue | [ISSUE-069](../../issues/ISSUE-069.md) |
| 任务卡 | [ISS069-CQ-MAINCHAIN-FIXES](../tasks/ISS069-CQ-MAINCHAIN-FIXES.md) |

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS069-T04 |
| 代码解释 | [代码说明](../code/BE-ISS069-T04.md) |
| 验收 | `test_iss069_matrix_verifier.py` 7/7；test_matrix 11/11、test_technical_only 4/4 契约演进后全绿。 |
| 项目进度 | done。合并聚焦测试（4 定向 + 全部受影响存量套件）实跑 0 failed；终板定向门禁 66 passed / 0 failed；OpenAPI 零漂移；治理检查通过；PR #65 已合入 main（`bb91903`），按用户/PM 合后指示收口。 |
<!-- task-delivery:end -->

## 实际修改

1. `technical_matrix.py`：`fill_technical_responses` 停自动填充——历史命中只沉淀 `material_sources` 候选，response/response_type 留空标 `awaiting_generation`，偏离表待正文生成后经 `technical_deviation_llm` 单向提炼（`_FORBIDDEN` 门禁既有）；`guard_technical_confirm` 契约演进——awaiting 行确认的是条款分流归属而非响应内容。
2. `technical_verifier.py`：跨章互查指标扩严重故障 SLA/人员变更报备/巡检频次；新增 `_clause_reference_warnings` 双检测——虚构条款号 + 真条号张冠李戴（主题冲突判定）。
3. `workflow_schemas.py`：`response_origin` 合法化 `awaiting_generation`/`generation_distilled`；OpenAPI 已重导出零漂移。
4. `check_orchestrator.py`/`compliance_rules.py`：MATRIX_RESPONSE_MISSING/R09/R23 对 awaiting+technical_clause 行按 SSOT 豁免（技术册交付真源是已生成正文）。

## 有意修改的存量断言对照

| 旧断言 | 新断言 | 理由 |
|---|---|---|
| test_matrix 首用例断言 coverage 100 依赖解析期历史比对自动填充 | 显式模拟生成提炼回填后断言 coverage 100 | 裁决 A 停自动填充：响应只能来自本标正文生成后单向提炼或人工核对；该用例在 main 基线已红（50≠100） |
| confirm 门禁要求 response 非空 | awaiting_generation 行允许确认分流归属 | 停填充后 response 在生成前本就为空，确认对象为分流正确性 |
| MATRIX_RESPONSE_MISSING/R09/R23 对全部空响应行阻断 | awaiting+technical_clause 行豁免 | 技术册交付真源是已生成正文（SSOT），矩阵 response 由生成后提炼负责 |


## 开放项

生成后逐行提炼回填 row.response 的机制尚未实现（现仅偏离表内容提炼），登记为后续开放项；deviate_section_rows 生成期偏离判定路径沿用既有行为未停。


## 验收证据

`test_iss069_matrix_verifier.py` 7/7；test_matrix 11/11、test_technical_only 4/4 契约演进后全绿。真实样板（重庆中烟五标段清缓存重解析+重生成）为全链路总验收，随 PR 汇报。

## 限制

- 真实样板全链路重生成需内网模型环境，本地以合成 fixture + 真实招标文件样例行验证。
