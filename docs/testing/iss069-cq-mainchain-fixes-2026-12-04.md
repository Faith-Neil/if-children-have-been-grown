# ISSUE-069 验证记录（2026-12-04）

## 范围与方法

- 4 个新增定向测试：`test_iss069_scoring_extract.py`（9）、`test_iss069_conditional_prefill.py`（8）、`test_iss069_memory_prompt_leak.py`（9）、`test_iss069_matrix_verifier.py`（7），合计 33 项。
- 受影响存量套件：`test_iss068_fact_prefill`、`test_iss068_volume_blueprint_prompt`、`test_tv_m0_t31_clause_cleaning`、`test_matrix`、`test_tv_m0_t26_verifier_schedule`、`test_technical_only`、`test_iss066_sanitizer_and_fact_guard`、`test_tv_m0_t23_outline_pool_facts`、`test_technical_coverage_view`、`test_tv_m0_t32_outline_two_stage`、`test_response_trace`、`test_system_chapters`。
- 遵循测试门禁分级：未触发后端全量 pytest；逐卡定向 + 受影响套件。
- OpenAPI：`workflow_schemas.py` 的 `response_origin` 枚举新增两值，已重导出 `spec/openapi/demo-v1.json`，`export_openapi.py --check` 零漂移。

## 关键判定

1. `test_matrix` 首用例 coverage 断言在 **main 基线已红**（50≠100，worktree 实证），非本分支回归；随裁决 A 契约演进重写为显式模拟提炼回填。
2. 追溯表 business 行消失为 T01 kind 演进暴露的存量过滤缺陷（`row_is_non_tech` 文本兜底误伤合法商务册行），实现侧修复而非改测试。
3. 重庆中烟真实样板（清缓存重解析+重生成）为全链路总验收，依赖内网模型环境；本地以真实招标样例行（第 26-27 页评分表、第 37 页 6.2 条、第 45-49 页业务系统介绍）合成 fixture 验证。

## 局限

- `deviate_section_rows` 生成期偏离判定路径沿用既有行为；生成后逐行提炼回填 `row.response` 的机制登记为后续开放项。
