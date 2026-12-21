为什么有这个文件：记录 BE-ISS083-T02（PR-2）全部验证实跑数据与局限，作为 QA 签署与 PM 决策依据。

它解决什么问题：把合成测试、受影响回归、门禁实跑与已知局限集中留档，防止「测绿即上线」的口径漂移。

# ISSUE-083 PR-2 验证记录（2026-12-21）

| 项目 | 内容 |
|---|---|
| 范围 | 事实表源头纠偏、period_type、L1/L2 约束、L3 自愈、Evidence Gate、承诺分级拍板、跨章去重、前端类型/抽屉/节级展示 |
| 环境 | 本地合成数据与 mock；未连接 `.17`/`.19`；真实 RAGFlow/模型连通性受 `ICG_RUN_REAL_*` 门控未启用 |
| 分支 | `feat/iss-083-pr2-fact-sheet-writing-constraints-and-evidence-gate`（基线 `origin/main @ ed55119`） |

## 新增合成套件（36 例，全部通过）

| 套件 | 例数 | 覆盖点 |
|---|---|---|
| `test_iss083_fact_source.py` | 3 | `is_scoring_row_text` 判定；评分行只进审计不进事实表；SLA 优先 `sla_slots` |
| `test_iss083_period_type.py` | 3 | `classify_period_role` 分角色；`extract_service_profile` 打 period_type；延保/预案与服务期不冲突；「备件库存」不误报跨行业 |
| `test_iss083_evidence_gate.py` | 8 | 三证据源消费；监控阈值百分比放行；internal_review 与 submission 分层阻断差异；release_key 逐条放行审计；verifier 单轨消费无双轨 |
| `test_iss083_commitment_tier.py` | 7 | T0～T3 分类；T2 approve 转 T1 且账本版本 +1；T3 在线拍板抛 `COMMITMENT_DECISION_REQUIRED`；角色权限校验 |
| `test_iss083_selfheal.py` | 8 | 自称统一并保护 `[标:]`/引号/合同引用；机械前缀删除；表格占位收敛；伪标题降级；`MON_GET_DATABASE`/`SQL0964C`/`HADR_STATE`/`APT_CONFIG_FILE` 保留 |
| `test_iss083_cross_dedupe.py` | 7 | ≥0.78 & ≥120 字双门槛；表格/产品名/评分点段保护；数值冲突段分流 `metric_slots.compare`；替换审计字段完整 |

## 受影响回归

- 全套 `tests/backend` 回归：**2287 passed / 58 skipped / 0 failed**（47m21s；含 `test_iss080_commitment_ledger.py`、`test_iss081_section_prompt.py`、全部 `test_iss082_*`、错误码冻结表测试）。
- 修错记录：评分行判定收紧导致评分细则单元格漏判（已放宽为任一单元格 `parse_score` 命中）；中文数词时间句漏打 `period_type`；`[标:]` 保护区间误吞整行（收窄至括号本体）；`COMMITMENT_DECISION_REQUIRED`/`EVIDENCE_GATE_BLOCKED` 漏登记 `errors.py` 状态表（已补 409）；事实表结构化对象直接顶掉标量读取，改为「标量值 + `fact_sources` 平行映射」兼容全部存量消费者；人工改表后快照 `fact_sources` 未同步导致 prompt 读旧口径（已同步）；`test_tv_m0_t25` 四库检索测试在 `ed55119` 基线已红（PR-1 封板 #4 的遗留），按生产真实调用形态补传 `section_title`；必答要点剥离误伤评分细则行（剥离只作用于必答要点，评分细则行保持原文单列）；项目级 SLA 要点过滤原依赖「SLA 恰好进事实表」的巧合，改为 `build_section_prompt` 显式复用 `_section_points` 语义；`test_technical_rag` system prompt 断言按 §4.2 零负偏离禁令口径更新；续写测试 fake 按 `_CONTINUE_SYSTEM` 特征区分首轮/续写轮；`generation_orchestrator.VOLUME_DRAFT_KEYS` 补 `cross_dedupe_audit`/`fact_source_audit` 持久化白名单。

## 工程门禁实跑（全部 exit 0）

| 门禁 | 结果 |
|---|---|
| `python -m pytest tests/backend -x -q` | 见上，0 failed |
| `pnpm --dir frontend/web test` | 811 passed / 0 fail |
| `pnpm --dir frontend/web lint`（`tsc -b --noEmit`） | exit 0 |
| `python backend/bid-core/export_openapi.py --check` | exit 0（契约 100% 一致） |
| `python backend/bid-core/smoke_t06.py` | exit 0 |
| `node scripts/check-project-governance.cjs` | exit 0 |
| `node --test tests/governance/*.test.cjs` | 12 pass |
| `git diff --check` | exit 0 |

## 红线核查

- `infra/ragflow_client.py`、本标 tender 临时库逻辑、`${company_id}::` 租户隔离零改动；PR-3 范围（状态机/红线台/质量 8 条用户面/覆盖视图）未触碰。
- `technical_verifier.py` 编造类判定已下沉为消费 `evidence_gate` 结果，无第二套判定并存。
- `taxonomy/product_family.json` 缺失时 `taxonomy_data` 加载器优雅回退（PR-1 并行兼容）。
- 合成测试零真实客户名；无公网模型/外部服务调用。

## 局限

- 全部验证为本地合成数据与 mock；真实 RAGFlow/MySQL/Qwen 链路未在本卡实跑。
- T3 拍板语义按设计冻结为「禁止在线拍板」，仅验证错误码与门禁，不含法务流程集成。
- `gh pr checks` 以 CI 快照为准，不等于人工复核结论。

---

# 封板轮（Devin Review 8 项修复，2026-12-21 追加）

## 修复明细与回归证据

| # | 缺陷 | 修复 | 回归用例 |
|---|---|---|---|
| 1 | Evidence Gate issue 缺 `CheckIssue` 必填 `id`，检查后工作区读挂、无法按 id 放行 | `gate_issue_id` 确定性 id（sha1(code\|category\|chapter\|quote\|ordinal)），同一正文重复扫描幂等；`gate_issues_for_body`/`gate_issues` 全部携带；`workflow_orchestrator._public_check` 读侧对历史缺 id 条目按同一口径兜底补全 | `test_gate_issues_carry_stable_deterministic_id`、`test_t2_pending_issue_carries_id`、`test_api_check_workspace_reload_and_release_by_id`（真实 API：注入 `[待人工补充：真实案例]` 章节 → POST /checks 200 → GET /workspace 200 → 按返回 id 放行 200） |
| 2 | 跨章去重在整章文本上子串搜首个匹配，可能改错节 | 新增 `_section_spans` 按大纲标题行一次性解析每节全局 `(start,end)` 边界；段落偏移在节切片内映射为全书坐标；替换严格按起始偏移降序应用 | `test_section_boundary_precise_replacement`：两节相同 150+ 字段落 → 审计 1 条（2→1），第 1 节切片与原文逐字节一致，第 2 节精确替换为「相关机制见 1 节。」，其余内容不动 |
| 3 | 单节/失败重试时去重改写未选中节 | `dedupe_cross_sections` 新增 `editable_sections` 参数；`write_volume` 在 section/sections/retry_failed 场景仅传本轮重生成节编号集合；未选中节仍参与归属与相似判定但绝不替换 | `test_editable_sections_unselected_readonly` + `test_write_volume_retry_never_rewrites_unselected_section`（retry_failed 集成：失败节重新生成与未选中节重复段，未选中节正文按 `section_body` 口径逐字节不变；跨节重复无法自动消解时质量系统标「需要核对」留人工属既有设计） |
| 4 | `sla_deviation_hits` 扫混合证据语料，辅助上传/拒决承诺误拦合规标书 | 新增 `sla_baseline_corpus`：仅招标/补遗/澄清/技术规格书文件页（contract/attachment 等辅助 role 排除）+ tier∈{T0,T1} 且 decision≠reject 的账本承诺；范围/严重等级匹配由 `metric_slots.compare` 既有 severity 逻辑承担 | `test_sla_auxiliary_upload_and_rejected_commitment_not_baseline`（招标 4h + 附件 2h + 拒决 T2 2h，正文 4h → 内部/递交均不阻断）、`test_sla_effective_t1_commitment_is_baseline`（生效 T1 仍作基准，正文弱于它即负偏离）、既有 `test_sla_negative_deviation_blocked` 持续通过 |
| 5 | 两条生成路径不持久化账本，生成期拍板/事实表编辑可被旧快照覆盖 | 流式与 `_draft_technical_volume` 均在 `write_volume` 前捕获 `{ledger_version, fact_sheet_hash}` 锚点，drafted 携带深拷贝账本；`_apply_technical_volume` 写回前比对活态版本/哈希，任一变动即跳过覆写 | `tests/backend/test_iss083_ledger_persistence.py`：`test_regeneration_persists_refrozen_ledger_to_workspace`（改全局响应时限 15分钟 → 重新生成 → 工作区账本版本推进且 frozen_value 立即反映新值）、`test_concurrent_manual_decision_not_overwritten_by_generation`（门控流式模型挂起生成 → 并发 approve T2 → 落盘后条目仍为 T1 且 approved_by 留痕、版本不回退） |
| 6 | `_collapse_table_placeholders` 截断无占位符的普通长单元格 | 删除 `len(raw) > 60` 普通长单元格截断分支；仅占位符标记命中且超长的单元格收敛 | `test_table_plain_long_cell_preserved_placeholder_collapsed`（>100 字实施/验收说明单元格完整无损、无省略号，超长占位符单元格收敛为 `[待人工补充]`） |
| 7 | `run_heal` 未消解重叠区间，外层整句与内层短语重复替换产生碎屑 | 替换前两阶段消解：完全包含关系丢内层（外层整句优先），残余部分重叠按区间长度贪心保留，保证严格互不重叠后降序替换；被吸收命中标 `action=absorbed` 留痕 | `test_heal_overlap_resolution_single_clean_placeholder`（无佐证战绩句含 99.99% → 单个干净 `[待人工补充：真实案例]`，无「并通过验收」截断尾部，区间两两不重叠） |
| 8 | `_CERT` 声称动词与证书后缀同时可选，「系统集成」等通用术语误命中 | 拆 `_CERT_STRONG`（强证书名：动词或后缀至少其一）与 `_CERT_GENERIC`（系统集成：动词+后缀必须同时具备）；替换区间仅限声称短语 | `test_certification_requires_claim_context`：`采用系统集成方案完成数据交换。`/`方案须符合信息安全标准要求。` 自愈后逐字节原样；`已通过ISO27001认证`/`持有系统集成三级资质证书` 仍识别并替换为 `[资质占位符：类型=证书]` |

## 封板轮门禁实跑

| 门禁 | 结果 |
|---|---|
| 全部 11 个 `test_iss083_*.py` 套件（含新增） | 86 passed / 0 failed |
| `test_iss080_*`/`test_iss081_*`/`test_iss082_*` + checks/export/generation_session/section_stream/volume_finalize_gate | 118 passed / 8 skipped（真机门控）/ 0 failed |
| generation_context/candidate_write_guard/error_idempotency/workflow_orchestrator_modular/system_chapters/technical_coverage_view/tv_m0_t25/t26/t28 | 118 passed / 1 failed→修复后全绿（`test_workflow_orchestrator_line_count` 行数硬门禁 364>350：读侧 id 兜底瘦身为 `chapter_issues.backfill_gate_issue_ids` 两行调用，349 行达标，重跑 22 passed） |
| iss064/065/066/068/069/071/076 + export_batch/export_snapshot/volume_cross_review/reference_flow | 113 passed / 0 failed |
| `python backend/bid-core/export_openapi.py --check` | exit 0（契约零漂移，本轮无 schema 变化） |
| `python backend/bid-core/smoke_t06.py` | exit 0（passed=true） |
| `node scripts/check-project-governance.cjs` / `node --test tests/governance/*.test.cjs` / `git diff --check` | exit 0 / 12 pass / exit 0 |

---

# 终修轮（Devin Review 7 项修复，2026-12-21 追加，PR #79 最后一笔）

## 修复明细与回归证据

| # | 缺陷 | 修复 | 回归用例 |
|---|---|---|---|
| 1 | `sla_baseline_corpus` 与事实表构造混入已废止（`superseded_by` 非空）文件/条款；`_sla_auto` 跳过评分行后仍拼接未过滤原列表 `[:3]`，评分加分条件渗入 SLA 基准 | ① `evidence_gate.sla_baseline_corpus`/`evidence_corpus`/`_tender_corpus`、② `technical_fact_sheet._tender_corpus`、③ `technical_fact_prefill` 两处页遍历、④ `commitment_ledger.entries_from_workflow` 全部严格跳过废止文件/条款（重冻账本不带回已替代义务）；`_sla_auto` 先在整列表剔除评分行再取前 3 句拼接，强约束基准与派生槽位同源 | `test_sla_superseded_file_version_not_baseline`（旧版 2h 被新版 4h 替代，正文 4h → 内部/递交均不误拦）、`test_sla_scoring_bonus_row_not_baseline`（条款 30 分钟 + 评分 15 分钟加分，正文 30 分钟 → 不误判负偏离；机制实证：不过滤时 `compare` 判定 weaker）、`test_sla_auto_excludes_scoring_rows_from_joined_text`、`test_fact_sheet_skips_superseded_files` |
| 2 | 认证正则替换区间可吞噬同句并列交付动作 | `_CERT_STRONG`/`_CERT_GENERIC` 过渡字符非贪婪且不超过 12 字、排除句读逗号，替换严格限于「声称动词 + 证书/体系标识 + 认证/资质后缀」本体；`_CERT_SUFFIX` 复合后缀（`认证证书`/`资质证书`）交替优先，杜绝截半残留孤儿「证书」 | `test_cert_replacement_preserves_delivery_action`：`我公司持有ISO27001认证并每月提交巡检报告。` 自愈后证书声称替换、`并每月提交巡检报告。` 逐字完整保留；手工复验复合后缀无残留 |
| 3 | 重冻账本只续存 approve、reject 丢失退回待拍板；值/依据变化仍沿用旧批准 | 决策复用绑定「稳定条款身份（commitment_key）+ 归一化承诺值（frozen_value 去空白）+ 有效依据（tender_baseline.value）」：两者均未变才同时续存 approve/reject 及 `approved_by`/`approved_at`/`decision_note`；任一变化即不继承、重新判级待拍板；已拒绝条目不退回待拍板（`t2_pending_hits` 经 `approved_by` 天然跳过） | `test_reject_preserved_across_refreeze_and_no_repend`（拒绝 4h→2h 缩短后重冻：decision=reject、审计字段留痕、不再触发待拍板拦截）、`test_approve_preserved_across_refreeze`、`test_value_or_basis_change_requires_redecision`（批准 2h 后重匹配变 1h：不继承、回待拍板） |
| 4 | 门禁无企业资料视图，`state.library` 已登记证书/人员/产品材料不作证据，误替换合规持证声明 | 新增 `enterprise_materials_view(state, project_id, workflow)`：复用 `check_orchestrator`/`staff_proof_rules` 解析语义（company_id 匹配 + status confirmed + type != history + 未过期，`evidence_expired` 复用），纳入矩阵已绑定证据、拟派人员、适用公司证书/产品材料；生成（`write_volume`→`_draft_one`→`produce_section`→`run_heal`）、检查（`run_check`）、定稿（`check_volume_blockers`）、导出（`export_service`）四入口统一构造传入；证书核验按规范化证书/体系标识（`ISO27001`/`ISO 27001` 去空白大写归一）比对**企业证据侧**——招标原文出现的证书名是「要求」而非「持有证据」，明确不得据此放行 | `test_matrix_bound_cert_evidence_passes_gate`（矩阵绑定本公司有效 ISO 27001、招标页与事实表均无证书文本 → 持证声明有据放行、不误替换）、`test_enterprise_materials_view_excludes_unusable`（他公司/已拒绝/历史类/已过期一律排除）；手工实证：仅招标提及证书时仍命中不误放行 |
| 5 | 门禁 id/`release_key` 不区分具体命中，同章相同摘录连带放行 | `hit_key_for`：category + 命中位置（span 起始，无 span 时 entry_id）+ 摘录指纹（sha1-8）；进 `details.hit_key` 与 `gate_issue_id` 种子；`release_key` 统一纳入 `hit_key`——重查与 `volume_finalize` 共用同一函数口径一致 | `test_hit_identity_distinct_and_finalize_partial_release`（同章两节各 `[待人工补充：真实案例]` → id/key 两两不同；仅放行第一节 → `check_volume_blockers` 仍 EVIDENCE_GATE_BLOCKED 且「共 1 项」；两节均放行 → 通过）、`test_t2_pending_identical_excerpts_distinct_identity`（同摘录两条 T2 → 不同 id/key 且重复扫描幂等） |
| 6 | 部分重试/整卷生成时去重可改写失败（保留旧正文）/取消/跳过节 | `write_volume` 计算 `editable` 为「本轮成功生成并应用正文补丁」的节编号集合（patch 有 body 且非 failed/cancelled），无论整卷还是部分重试；失败/取消/跳过节只作只读参考参与归属与相似判定 | `test_write_volume_failed_retry_section_byte_preserved`（重试第 2 节模型故障 → 最终装配后第 2 节与第 1 节重复旧正文均逐字节不变）；既有 `test_write_volume_retry_never_rewrites_unselected_section` 持续通过 |

## 过程修错

- `materials` 穿线首版误引用 `write_volume` 闭包变量 `gate_materials` 于模块级 `_draft_one` 内部（NameError 致全部生成失败）：既有回归 `test_write_volume_retry_never_rewrites_unselected_section` 立即变红暴露，改为 `_draft_one` 显式 `materials` 形参逐级传递后全绿——穿线错误被既有套件当场拦截，未流入提交。
- 证书标识比对首版作用于全证据语料（含招标原文），自查发现「招标要求某证书 ≠ 企业持有证据」语义越界，收窄为企业证据侧（资料视图 + 已登记档案字段）比对并补反正手工实证。

## 终修轮门禁实跑

| 门禁 | 结果 |
|---|---|
| 全部 12 个 `test_iss083_*.py` 套件（含新增 13 例终修回归） | 111 passed / 0 failed |
| checks_export_blocker_gate/checks_exports_persistence/volume_finalize_gate/submission_finalize_gate/generation_session/section_stream/workflow_orchestrator_modular/volume_cross_review | 43 passed / 8 skipped（真机门控）/ 0 failed |
| iss080/081/082 + iss068_volume_blueprint_prompt/reference_flow/technical_constraint_check/tv_m0_t28/t29 | 171 passed / 0 failed |
| tv_m0_t25/t26/t30 + candidate_write_guard/error_idempotency/system_chapters/technical_coverage_view/evidence_candidates/generation_context/outline_generation/ai_outline_expand/chapter_generation_rag_flow | 128 passed / 0 failed |
| iss079/iss081_dehardcode/iss081_export_cleanup/iss080_parse_unification/export_batch/export_snapshot/export_naming | 39 passed / 0 failed |
| iss064/065/066/069/071/076 系列（含 conditional_prefill/metric_slots/matrix_verifier 等 13 套件） | 233 passed / 0 failed |
| `python backend/bid-core/export_openapi.py --check` | exit 0（契约零漂移，本轮无 schema 变化） |
| `python backend/bid-core/smoke_t06.py` | exit 0（passed=true） |
| `node scripts/check-project-governance.cjs` / `node --test tests/governance/*.test.cjs` / `git diff --check` | exit 0（1091 文档）/ 12 pass / exit 0 |
