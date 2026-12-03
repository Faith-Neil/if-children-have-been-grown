为什么有这个文件：BE-ISS069-T04 代码级修改说明。

# BE-ISS069-T04 代码说明：矩阵红线与跨章一致性收口

## 修改文件与逻辑

1. `technical_matrix.py`：`fill_technical_responses` 停自动填充——历史命中只沉淀 `material_sources` 候选，response/response_type 留空标 `awaiting_generation`，偏离表待正文生成后经 `technical_deviation_llm` 单向提炼（`_FORBIDDEN` 门禁既有）；`guard_technical_confirm` 契约演进——awaiting 行确认的是条款分流归属而非响应内容。
2. `technical_verifier.py`：跨章互查指标扩严重故障 SLA/人员变更报备/巡检频次；新增 `_clause_reference_warnings` 双检测——虚构条款号 + 真条号张冠李戴（主题冲突判定）。
3. `workflow_schemas.py`：`response_origin` 合法化 `awaiting_generation`/`generation_distilled`；OpenAPI 已重导出零漂移。
4. `check_orchestrator.py`/`compliance_rules.py`：MATRIX_RESPONSE_MISSING/R09/R23 对 awaiting+technical_clause 行按 SSOT 豁免（技术册交付真源是已生成正文）。

## 回归风险与防回归断言

`test_iss069_matrix_verifier.py` 7/7；test_matrix 11/11、test_technical_only 4/4 契约演进后全绿。
