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

## Devin Review 六项修复验证（2026-12-04 第二轮）

PR #65 Review 检出 6 处真实缺陷（4 个 P0），全部修复并补定向回归 `test_iss069_review_fixes.py`（9 项）：

1. **双分册非技术/资格行死锁**：`fill_technical_responses` 停填作用域收窄至 `technical_clause` 行（仅它们有正文 SSOT 提炼路径）；`patch_requirement` 在人工选定响应方式后按「本标条款 + 确认口径」中性生成响应文本（`response_origin="manual"`，严禁历史编造）；双分册真实主流程回归断言资格行不因响应空被误拦。
2. **定稿与合规共享判定**：新增 `effective_response_present` 单一口径——awaiting+technical_clause 行仅当挂载章节正文已生成有效内容（非空、无待补/待人工补充/待确认）才视为已响应；`check_orchestrator`、`compliance_rules`（R09/R23）、`volume_finalize` 四处共用；章节挂载、占位符、负偏离与证据校验不放松。
3. **评分合并元数据补全**：评分行命中既有占位行时合并 `kind/score_item/score/criteria` 而非跳过；评分项身份按 matter_key 精确匹配，宽松包含仅限无评分身份的占位行且每行至多补全一项，独立子项不折叠；重庆中烟评分页走无模型落库 + build_digest 双层验证。
4. **digest 豁免过滤**：`build_digest` 与 `_mountable_clauses` 共用 `service_conditional_exempted` 豁免口径，豁免行不进模型目录输入清单，矩阵保留审计行且拦截清单如实标注原因。
5. **sanitizer 混合承诺句**：`不额外承诺/不新增资源承诺/杜绝超额承诺` 移出无条件删除，需回声上下文（全局项目事实/未列入的资源等）或句首纯防守型否定才判元说明；`normalize_written_markdown` 与 `find_format_defects` 共用同一判定。
6. **跨页编号条款豁免**：新增 `_file_blobs` 按单文件连续拼接页文，`extract_service_profile` 与 `exempted_conditional_segments` 共用跨页分段；第 37 页 6.2 + 第 38 页尾注形态回归锁定。

### 契约演进说明（第二轮）

- `response_origin` 枚举新增 `"manual"`（人工确认口径中性生成），OpenAPI 已重导出零漂移。
- 探针实证：双分册普通解析路径的行 `technical_clause` 全为 False——awaiting/SSOT 路径仅存于 technical_only 项目；双分册行的合法响应路径即人工响应方式确认 + 中性生成，与 Review 要求的「响应确认流程」一致。
- 状态仍保持 in-review：重庆中烟真实样板总验收（清缓存重解析 + 重生成）待内网模型环境执行。
