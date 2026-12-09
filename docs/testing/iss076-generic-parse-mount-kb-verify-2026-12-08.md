# ISSUE-076 通用化招标解析/自动挂载/知识库匿名消费/核验去误报验证记录（2026-12-08）

| 项目 | 内容 |
|---|---|
| Issue | [ISSUE-076](../../issues/ISSUE-076.md) |
| Task | [BE-ISS076-T01](../tasks/ISS076-GENERIC-PARSE-MOUNT-KB-VERIFY.md#be-iss076-t01) |
| 验证日期 | 2026-12-08 |
| 验证结论 | T01 本卡新增测试与受影响存量套件通过；两项基线既有失败经 main@96bb055 对照证实非本卡引入 |

## 跨行业合成样本设计

`tests/backend/iss076_fixtures.py` 提供四组完全虚构的合成样本，机构、项目、地名均为编造，严禁对应任何真实客户：

| 场景 | 行业/类型 | 结构特征 | 验证目标 |
|---|---|---|---|
| A | 医疗信息化运维 | 公告首页先代理后业主；`序号\|评审因素\|评分标准\|分值` 表跨 2 页；续表首行缺序号格（合并单元格）；裸数字分值列；细则超 400 字；含商务部分行 | 身份不被代理锁死；裸数字列解析；跨页续表；长细则不丢行；商务行排除 |
| B | 政务/金融系统集成 | 前附表一格一行变体（条款号/条款名称/编列内容逐格逐行）；评分表一格一行且列序为 评审项目/分值/评审标准 | 一格一行身份抽取穿透结构性填充行；一格一行评分表列序重排 |
| C | 制造业应用运维 | 评分仅以正文段落（N分）散写，无表头无评分关键词行 | 有评分信号但确定性抽取为 0，触发 LLM 兜底路径 |
| D | 能源硬件采购对照 | 无评分信号、无身份标签锚定 | 无信号不误报；无锚定宁缺不编 |

## T01 新增测试（tests/backend/test_iss076_identity_scoring.py，21 passed）

- 身份锚定：场景 A 业主不被首页代理机构锁死；模型 who 误读为代理时角色锚定仍裁决业主；场景 B 一格一行前附表身份抽取；项目名不落入「代理服务费」条目。
- 边界约束 1（防误杀合法咨询类业主）：`招标人：清源市轨道交通项目管理有限公司` 保留为 client_name 并产生人工复核警示；业主=代理机构值时产生疑似代理警示；对照组 D 无锚定不编造。
- 列感知评分表：场景 A 裸数字分值列 4 行全抽出（含跨页合并单元格续表行）；超 400 字细则行不整行丢弃；商务部分行不进技术评分；场景 B 一格一行列序变体抽出。
- 信号：裸数字列的表有信号；散写（N分）段落有信号；对照组 D 无信号。
- 零命中兜底：场景 C 确定性抽取为 0 但信号存在；`verify_llm_scoring_items` 拒收 quote 无法回原文命中的编造项；无本地模型时 `error="no local model"` 显式记录；假模型产出可校验项被接受、编造项进 rejected。
- 409 门禁：`scoring_extract_missing=true` 且未确认时 `confirm_directory` 抛 `SCORING_EXTRACT_MISSING`（details 带 signal_pages）；`acknowledge_scoring_missing=True` 放行。
- 反过拟合：生产代码（`backend/bid-core/icg/**` 含 taxonomy JSON）不得出现任何合成样本专名。

## 受影响存量套件实跑结果

| 套件 | 结果 |
|---|---|
| test_iss069_scoring_extract / test_tv_m0_t29 / test_technical_digest / test_iss068_fact_prefill / test_parse_jobs / test_outline_plan_service / test_tv_m0_t31 / test_tv_m0_t32 | 132 passed, 0 failed |
| test_technical_only / test_tender_extraction / test_technical_response_plan / test_technical_coverage_view / test_tender_files / test_technical_tender_ground / test_parse_decisions / test_parse_postprocess / test_parse_quality / test_technical_digest | 113 passed, 0 failed |
| test_history_bid_parse_acceptance / test_tender_document_retrieval / test_tender_remote_parse / test_parse_model_lock / test_parse_model_resolution_error / test_ai_outline_score_weight / test_iss069_conditional_prefill | 45 passed, 4 skipped, 0 failed |
| test_parse_review / test_parse_omissions / test_technical_constraint_check / test_technical_quality / test_technical_section_constraints / test_outline_contract_draft / test_outline_generation_start | 全部通过（同批 75 passed 中除 test_technical_sources 外 0 failed） |

## 基线既有失败对照（非本卡引入，已取证）

以下失败在 main@96bb055  pristine worktree 中逐项复现，失败测试名单与断言形态完全一致：

1. `test_workflow_orchestrator_modular.py::test_workflow_orchestrator_line_count`——main 上 `workflow_orchestrator.py` 已为 366 行（硬上限 350），git 确认本卡未触碰该文件。
2. `test_technical_sources.py` 11 项失败（test_extract_keeps_scoring_points_and_spec_clauses_on_one_row、test_outline_uses_tender_title_and_blocks_confirm_until_each_clause_has_a_heading、test_history_hit_defaults_to_no_deviation_and_model_rows_confirm_one_by_one、test_fill_technical_responses_judges_once_per_task、test_technical_matrix_uses_closest_history_and_keeps_material_sources、test_technical_matrix_keeps_material_sources_when_no_history、test_matching_history_stays_no_deviation_and_lower_history_is_negative、test_draft_failure_does_not_write_a_satisfied_response、test_generate_writes_six_parts_without_blocking_internal_export、test_deviation_table_copies_the_tender_sample、test_merged_deviation_table_is_technical_only）——main 基线同文件同 11 项失败（11 failed, 8 passed），疑与 Windows 本地环境相关，不属 ISSUE-076 范围，建议单独立项排查。

## 修复过程记录（开发中发现的回归与根因）

1. 列感知解析初版会在 CQ 式内嵌分值表（`条款号|评分因素|评分标准`，分值以 `（N分）`/`（0-2分）` 内嵌）上产出无父项上下文的劣化重复行，并通过宽松子串包含把状态机的 14 分父项行吸走（test_hierarchical_parent_children_with_parent_context 红）。修复：表头无分值列且分值只能从内嵌形态抠出的表整体让位状态机（列解析只认领带分值列语义的表）；合并 identity 改为「精确相等或父前缀尾段相等」，杜绝父子行互吸。
2. 一格一行前附表中 `采购人` 行的下一行是结构性填充词 `编列内容`，初版把填充词当值。修复：向前看最多 4 行穿透填充行（条款号/条款名称/编列内容/序号数字），填充词全局禁止作为身份值。
3. `technical_facts["客户名"]` 在模型 who 不再直写后产生 KeyError（test_technical_tender_ground 2 项红）。修复：身份裁决移到 payload 解析之后执行（非预跑路径也能拿到 who 候选），裁决结论写回 `technical_facts["客户名"]` 供 digest/写作提示等下游消费——写回的是角色锚定裁决结果而非模型原值。
4. 反过拟合探针词「星河市」与 main 既有 docstring 通用示例（83574e9 引入）撞名，夹具改用「澄澜市」保持探针纯净。

## OpenAPI 契约

`python backend/bid-core/export_openapi.py --check` 初次报漂移（PlanRequest 新增 acknowledge_scoring_missing、GlobalFactSheet 新增 agency_name/identity_warnings、错误码新增 SCORING_EXTRACT_MISSING 均为预期契约变更），重新导出后零漂移。diff 仅含上述新增字段与 auto_mount_unassigned 描述更新。

## 局限

- LLM 兜底链路以假模型单测覆盖 quote 校验/拒收/无模型显式记录；真实本地 Qwen 的端到端兜底效果需在生产服务器用真实招标文件验收（离线不可断言项）。
- 场景 C 的散写评分段落兜底依赖模型产出质量，本卡只保证机制正确（信号→兜底→校验→门禁），不保证任意真实文件的抽全率。

## BE-ISS076-T02 验证（2026-12-08）

| 项目 | 结果 |
|---|---|
| 新增套件 test_iss076_clause_mount.py | 20 passed |
| response_plan/identity_scoring/tender_ground/quality/t31/outline×3 | 136 passed |
| ai_outline×5/t29_precision | 65 passed |
| matrix/digest/deviation×2/volume×2/iss068/iss069/docx_cover | 84 passed |
| coverage_view/constraint×2/technical_only | 42 passed |
| T23 pool facts（规格更新后） | 2 passed |
| volume_finalize_gate | 9 passed + 1 基线失败 |
| smoke_non_demo | 42 批内通过 + 2 基线失败 |
| test_technical_sources | 11 failed/8 passed，与 96bb055 基线失败名单逐项一致 |
| export_openapi.py --check | 零漂移 |

基线对照取证（pristine 96bb055 worktree）：test_volume_finalize_in_non_demo_eight_roles_environment、
test_smoke_non_demo_pipeline×2、test_technical_sources×11、test_workflow_orchestrator_line_count 均为既有失败。
迭代插曲：short_no_action 首轮阈值 ≤6 误伤 6 字评分点「备份恢复演练」被 digest 存量测试捕获，按蓝图口径修正为 ≤5 后全绿。

## AI-ISS076-T03 续作验证记录（进行中）

| 验证项 | 命令 | 结果 |
|---|---|---|
| T03 新增单元测试 | `python -m pytest tests/backend/test_iss076_kb_anonymize.py -q` | 8 passed |
| Prompt 块名回归 | `python -m pytest tests/backend/test_iss068_volume_blueprint_prompt.py -q` | 19 passed |
| 导出净化定向回归 + T03 | `python -m pytest tests/backend/test_tv_m0_t29_precision_export.py::test_export_sanitizer_t29_residues tests/backend/test_tv_m0_t29_precision_export.py::test_export_sanitizer_is_project_fact_neutral_and_scopes_basis_logic tests/backend/test_iss076_kb_anonymize.py -q` | 10 passed |
| 冻结面与核验器回归 | `python -m pytest tests/backend/test_tv_m0_t26_verifier_schedule.py tests/backend/test_kb_admin.py tests/backend/test_iss067_final_closure.py tests/backend/test_iss067_session_lock_docx_degrade.py -q` | 45 passed |

说明：本节当前为单元级合成验证记录，不代表真实 RAGFlow 或真机招标文件验证已完成。

| T03 追加关联回归 | `python -m pytest tests/backend/test_iss068_rag_consumption.py tests/backend/test_technical_rag.py tests/backend/test_tv_m0_t28_export_deviation.py tests/backend/test_iss066_sanitizer_and_fact_guard.py tests/backend/test_iss069_memory_prompt_leak.py -q` | 67 passed |

| T04 新增槽位/技术栈/核验账本 | `python -m pytest tests/backend/test_iss076_metric_slots.py tests/backend/test_iss076_stack_taxonomy.py tests/backend/test_iss076_verifier_ledger.py -q` | 10 passed |
| T04 ISS076+冻结面合并 | `python -m pytest tests/backend/test_iss076_*.py tests/backend/test_kb_admin.py tests/backend/test_iss067_final_closure.py tests/backend/test_iss067_session_lock_docx_degrade.py -q` | 98 passed |
| T04 OpenAPI | `python backend/bid-core/export_openapi.py --check` | OK |

| T04 残余闭环新增 | `python -m pytest tests/backend/test_iss076_t04_closure.py -q` | 5 passed |
| T04 受影响+ISS076合并复跑 | `python -m pytest tests/backend/test_iss076_*.py tests/backend/test_iss069_matrix_verifier.py tests/backend/test_tv_m0_t26_verifier_schedule.py tests/backend/test_tv_m0_t29_precision_export.py tests/backend/test_iss068_fact_prefill.py tests/backend/test_verify_warnings_dismiss.py tests/backend/test_iss068_volume_blueprint_prompt.py -q` | 120 passed |

| T05 前端类型检查 | `pnpm --dir frontend/web exec tsc -b --noEmit` | 通过 |
| T05 前端构建 | `pnpm --dir frontend/web build` | 通过 |
| T05 前端单测 | `pnpm --dir frontend/web test` | 807 passed / 0 failed |
| T05 前端 lint | `pnpm --dir frontend/web lint` | 通过 |

## PR #69 最终封板验证记录（2026-12-08）

### 本轮 Review 边界修复

| 项 | 修复结论 | 回归证据 |
|---|---|---|
| P0 自动取锁误抢他人锁/误提交草稿 | 新增显式 `same_account_only` 取锁协议；前端自动恢复只在快照提示同账号持锁时使用，服务端在取锁事务内复核当前实际持锁人。实际持锁人为他人时直接 409，不走跨账号接管；该模式也绝不自动提交他人过期草稿。显式强制接管理由路径保持原语义 | `tests/backend/test_lock_autocommit.py` 覆盖同账号跨会话重取、过期快照下乙持锁且乙有草稿时拒绝且不提交、显式接管仍按原语义提交、乙过期草稿不被同账号模式提交；`frontend/web/tests/unit/lock-takeover.test.mjs` 8 passed |
| 评分兜底跨相邻评分项错收分值 | quote 所在起始行已有明示分值且与模型分值冲突时立即拒收；续行窗口遇新序号、新独立评分条目或新 Markdown 评分行即截断，不再向下一评分项扩窗凑分值 | 运维方案原文 5 分、模型报 10 分且下一项 10 分的对抗用例拒收 |
| 共用表头下独立分区标签 | 有活动表头时独立分区标签立即切换当前活动分区并清空合并单元格继承缓存；无活动表头时仍写入 `pending_part` | 技术表后另起「商务部分（10分）」并重复相同表头，商务交付计划不进入技术评分 |
| 混合评分标题 | 「技术、商务及价格评分」类综合标题保持中性，不再被单一价格/商务词误归类；只有明确单一分区标题才设置默认分区 | 混合标题下通用评分表运维方案裸数字 20 正常抽出 |
| 评分点核验跨句拼凑 | 二字碎片只在单个响应单元内计数：普通正文按句、表格按整行；保留表格行内对象/动作分列表达 | 「验证访客身份 / 写入数据库 / 恢复通行」三句不得拼成「验证数据库恢复」；同句与同一表格行真实响应均不误报 |

### CI 根因修复记录

| 红点 | 真实根因 | 修复 |
|---|---|---|
| GitHub backend `session_live_http.py` Connection refused | 持久化门禁收紧后，普通 uvicorn 子进程缺少 `ICG_DATABASE_URL` 会按设计拒绝内存仓储；live HTTP 脚本本已声明使用合成种子数据，却没有给该显式测试子进程设置 `ICG_ALLOW_MEMORY=1`，且 stderr 被吞掉导致 CI 只剩连接拒绝 | 两个 live HTTP 脚本只对合成测试子进程显式设置 `ICG_ALLOW_MEMORY=1`，并将 stderr 继承到 CI 日志；不放宽生产或 `ICG_REQUIRE_MYSQL=1` 门禁 |
| E2E `selection-rewrite` 键盘选区 flake | ProseMirror 选区气泡依赖浏览器 `document.selectionchange`，键盘快速划选时事件可能滞后/丢失；编辑器自身 `selectionUpdate` 才是可靠真相源 | PaperEditor `onSelection` 回调直接同步气泡状态，浏览器事件仅作补充 |
| E2E `streaming-ux` 交接跳动 | 程序化跟随滚动只异步等待 scroll 事件更新交接锚点，SSE 完成帧可能早于最后 scroll 事件，使恢复位置滞后一个滚动增量 | 每次程序化写入 `scrollTop` 时同步记录最后真实滚动位置，交接仍恢复用户/跟随的最后真实位置；未调大 80px 阈值 |

### 最终本地验证证据

| 门禁 | 结果 |
|---|---|
| 后端受影响套件（Review closeout、identity scoring、lock autocommit、technical quality、verifier schedule、table parse） | 62 passed / 0 failed；锁协议补充后 `test_lock_autocommit.py` 单独复跑 |
| 后端 live session HTTP | `TOTAL 15 PASS 15` |
| OpenAPI | `python backend/bid-core/export_openapi.py --check` 零漂移 |
| 前端类型 | `pnpm --dir frontend/web exec tsc -b --noEmit` 通过 |
| 前端 lint | `pnpm --dir frontend/web lint` 通过 |
| 前端单元 | `pnpm --dir frontend/web test` 807 passed / 0 failed |
| 前端构建 | `pnpm --dir frontend/web build` 通过 |
| E2E 定向 | `selection-rewrite.spec.ts`、`streaming-ux.spec.ts`（2 条）、`responsive-audit.spec.ts` 全部 passed |
| 上一轮后端全量基线 | 1917 passed / 58 skipped / 0 failed（本轮只追加定向后端变更，最终 CI 以 GitHub backend 为准） |

### 存量断言变更对照

| 断言 | 变更原因 |
|---|---|
| LLM 分值拒收原因允许 `score_conflicts_source` | 原断言只覆盖无法在原窗找到分值；新增更精确的「quote 起始行明示分值冲突」拒收原因，拒收语义未放宽 |
| 同账号初次取锁不再使用固定接管文案 | 自动恢复改用 `same_account_only` 安全模式；跨账号强制接管仍必须显式填写理由，锁保护语义增强而非放宽 |

Issue 与任务卡继续保持 `in-review`；本记录不声称人工 PM 验收完成。

## PR #69 封板追加验证（2026-12-08，smoke_t06 与评分表终轮）

### scoring_table.py 五项收尾边界

| 边界 | 修复口径 | 回归 |
|---|---|---|
| 标题括号修饰语 | 分区判断先剥离 `（...）`/`(...)` 修饰语；括号外明确并列的多分区标题仍保持中性 | 「第六章 商务评分（技术人员配置）」归商务；「第六章 技术、商务及价格评分」保持中性 |
| 独立分区标签继承 | 活动表头下标签同时切换当前分区并记录 `pending_part`；紧随其后、列结构不同的新表头可继承；离开评分片段或新结构标题时清理 | 同表头续行、新增「序号」列表头、离开分区三种场景均覆盖 |
| 换行小数/通用字段续行 | `2.5分` 不再被误当序号；`评分标准：`/`评审标准：`/`分值：` 等通用字段行不作为新评分项边界 | 换行 `2.5分`、名称与 `评分标准：...满分5分` 分行均可核验接收 |
| 分区总分误否决 | quote 候选必须确实从窗口首行开始；冲突起始行只跳过该错误候选，不否决准确候选；真正 quote 行分值冲突仍拒收 | 「技术部分（30分）」不否决后续运维方案 5 分；原 5/10 分对抗用例仍拒收 |
| 表格序号误判分值 | 裸数字单元格按位置区分序号与分值；首列唯一裸数字不足以否决同项续行真实分值 | `| 1 | 运维方案 | ... |` + `| | | 5 |` 可核验接收 |

### smoke_t06 根因与契约对齐

1. uvicorn 子进程 Connection refused 的真实根因同 live HTTP：合成冒烟脚本未显式声明 `ICG_ALLOW_MEMORY=1`，持久化门禁按设计拒绝普通子进程内存仓储。修复只作用于 `smoke_t06.py` 明确合成数据子进程，生产 MySQL 门禁不变。
2. `PATCH /requirements` 422 的真实响应为 `VALIDATION_ERROR`：响应正文由知识库检索/生成链路 SSOT 产生，不能手写。冒烟已按正式契约改为挂载章节与证据后提交 `response_type: comply`，由服务端生成中性响应文本；未放宽生产校验。
3. `POST /api/projects` 旧断言要求普通编写人 403，但现行三角色合同明确 `member` 可以新建项目并成为项目负责人（`docs/architecture/application-session-contract.md`）；冒烟已改为断言 member 建项契约，项目内写权限仍按成员分工验证。
4. `PROJECT_LEAD_COMPANY_ROLE_REQUIRED` 旧断言属于已废弃八角色登录模型；现行合同中项目负责人是项目成员身份，不再由登录公司角色区分。保留并继续验证「最后一名负责人不可降级」等现行硬约束。
5. smoke 错误诊断现在输出响应 JSON，但递归遮蔽 password/secret/token/salt/hash 字段，避免把凭据样字段写入日志。

### 本轮验证证据

| 验证 | 结果 |
|---|---|
| 评分/锁/表格定向后端套件 | 82 passed / 0 failed |
| `python tests/backend/session_live_http.py` | TOTAL 15 PASS 15，exit 0 |
| `python tests/backend/qa_error_idempotency_live_http.py` | 50/50 passed，exit 0 |
| `cd backend/bid-core && python smoke_t06.py` | `"passed": true`，exit 0 |

追加：CI `e2e` 在 `streaming-ux` 仍出现交接滚动差 408。根因定位为 Chromium 滚动锚定在流式纸面与正式编辑器同帧替换时按 DOM 变化二次调整 `scrollTop`，覆盖交接锚点；已在 `.editor-scroll` 显式关闭 `overflow-anchor`，编辑器滚动由应用自身的跟随/暂停/恢复逻辑管理，未调整测试阈值。

## PR #69 最终收尾验证（2026-12-08，e2e 与评分表 1 红 5 黄）

### `b1fbef5` 后 e2e 唯一红点根因

GitHub `e2e` 失败规格为 `streaming-ux.spec.ts` 的「simulated SSE failure rolls back without a streaming canvas and explains the failure」：页面等待 `生成失败：模拟生成中断` 超时，错误快照中按钮仍是「开始生成」，说明模拟请求没有进入本次生成链路。根因不是失败分支生产逻辑失效，而是 mock workspace 直接继承共享种子项目里的真实 `technical_volume` jobs；编辑台按正确的“恢复进行中会话”逻辑先订阅旧 job，随后点击生成被 `streamLive` 守卫正确拒绝，形成只在全量顺序下出现的顺序污染。修复是在模拟流式夹具中显式清空 `workspace.jobs`，隔离无关真实会话；生产自动恢复语义未改。

同时修正第一条 streaming 用例的测量竞争：先在「正文已写入」提示出现后取交接前 scrollTop；该提示在 reveal.settled() 完成后、交接延迟前出现，是确定同步点，再断言交接偏差仍小于原阈值 80。失败用例同时等待编辑纸面就绪，避免慢速 CI 上点击被加载期禁用状态吞掉。阈值未调大，断言未删除。

### scoring_table.py 本轮收口

| 项 | 收口结果 |
|---|---|
| R294 pending_part 泄漏 | 表内分区单元格明确切换后立即清 `pending_part`；第一批实际使用独立标签分区的数据行也消费并清理它 |
| R248-250 标题括号修饰 | 已确认「第六章 商务评分（技术人员配置）」归商务、「第六章 技术、商务及价格评分」保持中性并有回归 |
| R482-486 首列带单位分值 | 首列排除仅限纯数字序号；`5分` 即使位于首列仍作为真实分值证据 |
| R497 重复分区空因素续行 | 无表头表格中首列重复同一分区且评分因素列为空的行可作为同项续行进入核验窗口 |
| R504 独立标题边界 | 短独立标题紧随其后出现 `评分标准：`/`评审标准：` 等通用字段时构成新评分项边界 |
| R584 细则行 quote 向上归项 | quote 只摘细则续行时，允许向上纳入同一条目的名称/分值起始行；仍不得跨分区标题或另一评分项 |

### 本轮验证证据

| 验证 | 结果 |
|---|---|
| `pytest tests/backend/test_iss076_*.py tests/backend/test_tv_m0_t22_table_parse.py tests/backend/test_tv_m0_t25_query_plan_rag.py tests/backend/test_lock_autocommit.py -q` | 112 passed / 0 failed |
| `python backend/bid-core/smoke_t06.py` | `"passed": true`，exit 0 |
| `python backend/bid-core/export_openapi.py --check` | 通过，零漂移 |
| `streaming-ux.spec.ts --repeat-each=3` | 6 passed / 0 failed |
| `responsive-audit.spec.ts` + `selection-rewrite.spec.ts` | 2 passed / 0 failed |
| `pnpm --dir frontend/web exec tsc -b --noEmit` | 通过 |
| `pnpm --dir frontend/web lint` | 通过 |
| `pnpm --dir frontend/web test` | 807 passed / 0 failed |
| `pnpm --dir frontend/web build` | 通过 |

## PR #69 最终精准封板验证（2026-12-08，selection-rewrite 与评分表 3+1 项）

### `selection-rewrite.spec.ts:61` 真实根因

CI artifact 显示用例超时点仍在等待 `bubble-polish-btn`，最终截图中正文已渲染但没有任何真实浏览器选区。复核 `PaperEditor`/`EditorPage` 后确认：气泡由 ProseMirror `selectionUpdate` 与正文内 `selectionchange` 同步驱动，生产组件没有在后端丢选区；失败发生在选区形成之前。原用例只等 `paper-editor-held` 与正文文本出现，随后直接点击 `.ProseMirror` 的几何中心。该元素 `min-height: 480px`，几何中心通常落在正文下方空白区域；同时慢速 CI 上文本可见并不等价于 `contenteditable=true` 已就绪。因此键盘事件可能在尚未建立真实可编辑光标的位置发出，后续 `ArrowRight`/`Shift+ArrowRight` 没有形成 DOM/ProseMirror 选区，气泡自然不会显示。

修复属于用例与真实用户行为对齐：先断言 `.ProseMirror` 的 `contenteditable` 已为 `true`，再点击包含目标正文的文本节点本身建立焦点，随后用 `ControlOrMeta+Home` 与键盘 Shift 选区。未调大超时、未删断言、未修改或放宽生产锁/只读语义。

### scoring_table.py 最后收口

| 项 | 最终口径 | 回归 |
|---|---|---|
| R646-649 虚构引文 | 先要求完整规范化 quote 在原文连续命中并计算起止行；只有真实命中后才向上补同项名称/分值。移除“原文单行是 quote 子串即建候选”的放宽；quote 自身跨评分项也不建候选 | 原文只有「覆盖巡检与应急保障」、quote 拼接「须配备驻场人员」必须 `quote_not_found` 拒收 |
| R346-349 跨表头分区继承 | `pending_part` 统一为当前评分分区的跨表头继承状态：普通数据行不消费；表内分区单元格、结构标题/独立分区标签会更新；明确离开评分区域才清空 | 商务分区换「序号」列新表头仍归商务；表内切技术后换新表头，运维方案归技术 |
| R537-543 无表头续行例外 | 重复分区 + 评分因素空列只有在后续单元格不含新「评分项名称+分值」时才视为续行；合写与分列分值都识别 | 第 2 行 `容灾方案（3分）` 不被并入上一 `运维方案`，跨项细则引用拒收 |
| R504-505 旧反例复核 | 独立短标题紧跟 `评分标准：` 仍构成新条目边界 | `巡检方案` 错配恢复演练 5 分拒收；真实 `数据库恢复方案` + `满分5分` 正常接收 |

### 本轮验证证据

| 验证 | 结果 |
|---|---|
| `pytest tests/backend/test_iss076_*.py tests/backend/test_tv_m0_t22_table_parse.py tests/backend/test_tv_m0_t25_query_plan_rag.py tests/backend/test_lock_autocommit.py -q` | 117 passed / 0 failed |
| `python backend/bid-core/smoke_t06.py` | `"passed": true`，exit 0 |
| `python backend/bid-core/export_openapi.py --check` | 通过，零漂移 |
| `selection-rewrite.spec.ts --repeat-each=5` | 5 passed / 0 failed |
| `selection-rewrite.spec.ts` + `streaming-ux.spec.ts` + `responsive-audit.spec.ts` | 4 passed / 0 failed |
| `pnpm --dir frontend/web exec tsc -b --noEmit` | 通过 |
| `pnpm --dir frontend/web lint` | 通过 |
| `pnpm --dir frontend/web test` | 807 passed / 0 failed |
| `pnpm --dir frontend/web build` | 通过 |

Issue 与任务卡继续保持 `in-review`；本记录不声称人工 PM 验收完成。
