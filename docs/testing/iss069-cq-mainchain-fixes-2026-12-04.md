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

## Devin Review 二轮封板修复验证（2026-12-04 第三轮）

二次 Review 检出上轮修复引入的 4 处边界缺陷，全部修复并补定向回归（`test_iss069_review_fixes.py` 增至 14 项）：

1. **跨页分段结构边界收束**：`_STRUCTURE_BOUNDARY` 识别 `第X章/第X部分/附件/一级大标题`，编号条款段遇边界即收束，豁免作用域不延伸进下一章；普通续段与 `(1)`/`①` 子项跨页归属保留。回归：跨章场景下一章未编号 7×24 远程运维正常进事实表不被连坐，跨页子项续段豁免不受影响。
2. **manual 响应同步刷新**：`explicit_response` 扩至 `response_type/deviation_reason/reason` 任一显式变更；空响应或 `response_origin == "manual"` 的行按最新方式+说明重新生成；非 manual 独立来源文本保护策略不变。回归：偏离+说明 → 改满足后文本刷新、旧偏离口径清除；仅改说明也同步。
3. **评分合并两阶段严格化**：合并循环全集精确匹配优先（优先已标 scoring/score_item 行），宽松兜底加同页约束；**真正劫持点在落库去重循环**——`_same` 宽松包含会把评分行折叠进先写入的他页普通行并覆盖其文本/页码，已修为 matter_key 精确相等命中、宽松去重仅限同文件同页且双方不涉及评分身份。回归：第 2 页普通条款不被第 1 页评分项劫持，评分点页码来源保持第 1 页。
4. **星号关键条款实质匹配核验**：`effective_response_present` 对 critical 行复用 `_match_response_unit`/`_response_units` 实质命中判定（technical_volume 偏离提炼同一逻辑），仅章节非空或兜底文本不算有效；不回写 row.response。`_is_critical_row` 对齐 check_orchestrator 既有口径。**补漏**：R28（关键技术指标未填写具体响应参数）是一轮修复漏网的同类规则，同步接入共享判定。回归：无关非空正文定稿 409 → 实质承诺正文 200。

### 诚实边界（第三轮）

- technical_only 萃取链路会剥离行首 ★（SPEC_LINE 正则 `^(?:★\s*)?(\d+...)` 不捕获星号且无 importance 落库），属存量行为；fix4 集成测试经仓储接缝补标 importance=star（与 store_retrieved_response 同一测试授权模式），星号萃取保真建议另立 Issue。
- 存量陈旧认证用例 `test_volume_finalize_in_non_demo_eight_roles_environment`（401 at 建项）在不含本分支改动的 HEAD 上同样失败，与本轮无关。
- 状态仍保持 in-review。

## 封板收口修复验证（2026-12-04 第四轮，合并前最终）

三项收口修复，`test_iss069_review_fixes.py` 增至 19 项全绿：

1. **待补小节不误回退整章**：`_content_response_detail` 区分「无小节结构的扁平正文」与「目标小节明确存在但正文为待补/空」——后者禁止回退整章，直接保持 unavailable/待生成后回填；扁平正文整章回退未命中实质内容时同样必须 unavailable，严禁「已制定专项响应措施」兜底模板把未响应包装成已响应。回归：1.1 巡检方案待补 + 1.2 培训已写完时巡检行 unavailable。
2. **R28 未标星关键指标统一实质匹配 + 片段级负偏离**：`effective_response_present` 新增 `force_substantive`，R28 筛出的全部条款（含未标星带「关键技术指标」字样）统一要求逐条正文实质匹配；新增 `distilled_response_fragment` 公开提炼片段，R28 的指标/负偏离校验在 awaiting 态下作用于片段而非空 response；时限类数值负偏离按单位归一比较（4小时恢复 vs 条款 2小时 = 负偏离）。回归：培训正文阻断 / 4小时负偏离阻断 / 2小时通过。
3. **`_STRUCTURE_BOUNDARY` 收窄**：移除裸 `^[一二三四五六七八九十]+[、.．]`，仅保留 `第X章/第X部分/附件` 级标题，避免编号条款内嵌「一、人员安排」切断豁免尾注。回归：6.2 内嵌「一、人员安排」整条仍豁免 + 跨第三章不连坐保持。

### 开放项登记（止损说明）

- **关键条款等价改述**（如条款写「恢复服务」、正文写「重启数据库实例并恢复业务」类同义表达）当前不被实质匹配识别，按用户裁决**明确止损不改匹配算法**，记入已登记的「生成后逐行提炼回填 row.response」后续开放项一并处理；现状宁可保守拦截也不放宽误放行。
- 状态仍保持 in-review。

## 终板补丁验证（2026-12-04 第五轮，合并前最后）

修复 d933693 引入的 2 处 P0 误杀/导出定位回归，`test_iss069_review_fixes.py` 增至 26 项：

1. **R28 时限 action 分桶 + 单位族 + 否定保护**（`compliance_rules.py`）：时限提取改为 `(action, unit_family, value)` 五元组——action 归一 response（响应/受理）/onsite（到场、到达现场，兼容「之内到达现场」）/recovery（恢复/修复/解决，兼容「内完成恢复」），仅同 action 互比，恢复与响应绝不混比；unit_family 区分 workday 与 calendar_time，招标自然日而正文写工作日且天数相同/更大视为不满足，不静默放行；负偏离文本扫描前剥离「无/不存在/没有/未/并无/亦无…负偏离」局部否定表述，同句超时数值承诺仍由数值校验拦截。回归 5 项：action 混比/到场兼容/工作日族/否定保护/集成三态。
2. **`outline_heading_markers` 透传**（`technical_volume.py`/`response_trace.py`）：偏离表 `table_rows` 与追溯表节正文定位传入目录真实标题行，`1.1 巡检安排` 下紧接的内嵌编号标题 `1.1.1 巡检步骤` 不再被误切为节边界导致判空回填；`_boundary` 空集合回退防御。回归 2 项：节定位单元 + `table_rows` 全链路接线（含真待补小节保持 unavailable 的反向断言）。

### 止损登记（用户裁决，不改）

- Review #2/#3/#4/#7 中除上述 2 项外明确止损不改；#3/#4/#7 记入已登记的「生成后逐行提炼回填 row.response」后续开放项。
- 状态仍保持 in-review。
