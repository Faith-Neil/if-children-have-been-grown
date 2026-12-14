# ISSUE-080 验证记录（2026-12-14）

## 实跑结果

| 门禁 | 结果 |
|---|---|
| `python -m pytest tests/backend/test_iss080_*.py tests/backend/test_iss076_*.py tests/backend/test_iss077_*.py tests/backend/test_iss078_*.py tests/backend/test_iss079_*.py tests/backend/test_technical_constraint_check.py tests/backend/test_technical_section_constraints.py tests/backend/test_parse_quality.py tests/backend/test_matrix.py tests/backend/test_iss069_matrix_verifier.py tests/backend/test_iss068_volume_blueprint_prompt.py tests/backend/test_volume_cross_review.py tests/backend/test_volume_finalize_gate.py tests/backend/test_tv_m0_t31_clause_cleaning.py tests/backend/test_tv_m0_t23_outline_pool_facts.py tests/backend/test_outline_generation_start.py tests/backend/test_outline_plan_service.py -q --tb=short` | 418 passed, 0 failed |
| `python -m pytest tests/backend/test_iss080_constraint_closure.py tests/backend/test_technical_constraint_check.py -q --tb=short` | 29 passed, 0 failed |
| `python -m pytest tests/backend/test_iss080_commitment_ledger.py -q --tb=short` | 12 passed, 0 failed |
| `python backend/bid-core/smoke_t06.py` | exit 0；`passed=true`；`real_model_called=false` |
| `python backend/bid-core/export_openapi.py --check` | exit 0；OpenAPI 契约 100% 一致 |
| `node scripts/check-project-governance.cjs` | exit 0；1066 份 Markdown、570 项任务、80 项 Issue |
| `node --test tests/governance/*.test.cjs` | 12 passed, 0 failed |
| `git diff --check` | exit 0 |

## 本轮 Review P0 回归证据

1. 事实表顺序集成：初始 30 分钟冻结后人工改 15 分钟并重冻结，`prompt_fact_sheet_json` 标量与 `commitment_ledger.entries[0].frozen_value` 均为 15 分钟；30 分钟仅保留在 `tender_baseline`。
2. supersede 端到端：旧版条款经历 `user_removed` 与真实替代状态后，新版同 `matter_key` 解析生成新的活跃行并进入未挂载池；旧行保持 `rejected/superseded`，审计包含 `user_removed_reset` 与新版行 ID。
3. 实质覆盖正反例：只写「核心系统每日巡检并留档」不能覆盖「核心系统故障恢复时间不得超过2小时」；正文写明故障恢复动作与 2 小时时限可通过。RPO、ISO 27001、A100 等英文缩写/标准/型号未被正文携带时不得放行；量化门槛缺失时不得放行。
4. 写后蒸馏正反例：无人工矩阵判定时，30 分钟要求写成 60 分钟输出 `pending_review`；正文写 30 分钟输出 `comply`；账本为 `missing_evidence` 输出 `pending_review`；`exceed` 账本要求正文兑现更严冻结值。所有路径均无自动 `deviate`。

## 边界

以上为本地单元/集成与后台冒烟验证；真实 RAGFlow、真实内网模型、生产 MySQL 全链路与生产重部署未在本轮验证。`.audit/`、`nul`、`probe_state.json`、`frontend/web/test-results/` 仍为未跟踪工作区文件，未纳入提交。
