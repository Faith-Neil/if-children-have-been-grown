# ISSUE-080 验证记录（2026-12-14）

## 实跑结果

| 门禁 | 结果 |
|---|---|
| `python -m pytest tests/backend/test_iss080_*.py tests/backend/test_iss076_*.py tests/backend/test_iss077_*.py tests/backend/test_iss078_*.py tests/backend/test_iss079_*.py tests/backend/test_technical_constraint_check.py tests/backend/test_technical_section_constraints.py tests/backend/test_parse_quality.py tests/backend/test_matrix.py tests/backend/test_iss069_matrix_verifier.py tests/backend/test_iss068_volume_blueprint_prompt.py tests/backend/test_volume_cross_review.py tests/backend/test_volume_finalize_gate.py tests/backend/test_tv_m0_t31_clause_cleaning.py tests/backend/test_tv_m0_t23_outline_pool_facts.py tests/backend/test_outline_generation_start.py tests/backend/test_outline_plan_service.py -q --tb=short` | 432 passed, 0 failed |
| `python -m pytest tests/backend/test_iss080_constraint_closure.py tests/backend/test_technical_constraint_check.py -q --tb=short` | 41 passed, 0 failed |
| `python -m pytest tests/backend/test_iss080_commitment_ledger.py -q --tb=short` | 14 passed, 0 failed |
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

## Review 封板六项收口证据（2026-12-14）

1. 中文指标名量化门槛：「设备质保期不少于3年」在正文写「设备质保期为3年」时通过，写「设备质保期为1年」时失败；指标名与门槛缺一不放行。
2. 方向区间包含：「系统恢复须不超过2小时」不接受「系统的恢复服务需至少2小时」，接受「系统恢复时间不超过1.5小时」与「2小时内恢复」；范围区间按包含关系核验；蒸馏层同样先经区间包含否决闸，再进入 SLA 槽位核验，不输出 `comply`。
3. 频次周期粒度：复用 `metric_slots.parse_frequency` 保留周期；「每月至少巡检1次」不被「每年巡检1次」覆盖，可被「每月巡检2次」或「每周巡检1次」覆盖。
4. 服务窗口与单次时长分离：「7×24小时远程响应」不被「故障发生后24小时内提供远程应答」覆盖，可被「提供7×24小时全天候远程响应」覆盖；显式窗口同时核验天数与小时数。
5. 动作与主体绑定：「系统恢复时限不得超过2小时」不得借用相邻句「1小时内开始排查」放行；「系统的恢复预计耗时4小时。1小时内开始排查。」保持失败；多动作条款的时限不得交叉借用，显式其他主体的承诺不得转移到红线主体。
6. 标识符完整边界：标准与型号归一化大小写、空格和连字符但保留版本年份；`A100` 不被 `A1000` 放行，`ISO/IEC 27001:2022` 不被 `ISO/IEC 27001:2013` 放行，完整匹配可放行。

配套修正：实质覆盖判定统一走 `technical_constraint_coverage.py`；`technical_constraint_check.py` 仅把既有粗粒度时长解析补齐小数（避免 `1.5小时` 被误读为 `5小时` 并误报放宽），`technical_response_distill.py` 仅调整既有核验顺序，未新增平行频次解析器。
