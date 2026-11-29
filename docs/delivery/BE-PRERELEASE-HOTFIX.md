# BE/FE-PRERELEASE-HOTFIX 交付：预发布热修（ISSUE-063）

- 日期：2026-11-29
- 分支：`fix/pre-release-hotfix`（本地提交，未推送、未建 PR、未合并）
- 关联：ISSUE-063；取证 `.audit/覆盖视图-招标要求-重庆中烟-2026-11-29-project-538117.md` 与 `.audit/覆盖视图-生成中断诊断-重庆中烟-2026-11-29-project-47031dab.md`（不入库）

## 实际修改

### P0-1 后台任务写回身份解耦
- `icg/domain/domain.py`：`Principal` 新增 `task_execution` 标记与 `task_principal()` 转换；`_project` 对任务执行身份跳过会话存活复查，仍校验账号启用、项目存在、公司归属/成员关系；普通交互身份语义不变。
- `icg/domain/parse_jobs.py`、`icg/domain/technical_volume_sessions.py`：HTTP 入口完成完整鉴权后，后台执行链路统一转换为任务执行身份，保留 operator/company 审计归属。

### P0-2 正文逐节落库
- `icg/domain/technical_volume.py`：新增 `replace_section_body`（按 `{number} {title}` 精确行定位、到下一编号标题截止的原位拼接；标题缺失时原样返回，绝不拼错位置）。
- `icg/domain/technical_volume_sessions.py`：`section.done` 事件独立短事务把该节正文落库；中断/服务停止时已生成节保留；最终 `commit_volume` 仍负责全卷一致性提交。

### P0-3 目录失败必达与中间态自愈
- `icg/domain/tender_orchestrator.py`：编排异常在独立保护下把 `tree_model_failed=true` 与失败原因写回。
- `icg/domain/technical_outline.py`：工作区读取状态对账——规则草稿且关联任务已终态失败/无活跃任务时直接呈现失败态；规则草稿标题去重。

### P1-1/P1-2 目录挂载治理
- `technical_digest_outline.py`：`_first_leaf_descendant` + `_normalize_mounts` 父节点挂载自动下推到首个叶子后代（修复标题回退覆盖编号导致下推失效的缺陷）；`plan_validation` 对最终合并树重算。
- `leaf_share_cap`：叶子 ≥8 时单叶上限收紧至 25%（3~7 叶 50%）；`_mount_batches` 阶段二超过 22 条分批挂载后统一合并校验。
- 提示词清理 `"..."` 省略号占位与 `S-xx` 无关示例。
- `technical_outline.py`：`enforce_leaf_mounts` 落库归一，保证父节点绝不带 `task_id/requirement_ids`。

### P1-4 清单净化
- `technical_clause_cleaning.py`：新增残句信号（无主句条件从句、`dangling_enumeration` 以「等」结尾且缺强动作词的枚举残尾、`form_label` 表单抬头、`footnote` 表格脚注）；`_STRONG_ACTION` 守卫避免「应急」误伤合法条款；`merge_near_duplicates` 合并同一原文句衍生的整句+子串近重复对保留完整句；廉洁/回扣/商业贿赂归 `integrity`、纯甲方配合义务归 `counterparty_duty`、诚信/真实性承诺函归 `commitment`。

### P1-5 废标抽取噪声
- `technical_clause_extract.py`：`toc_noise_line` 过滤目录页文本与点线表格残块；`normalize_rejection_pair` 修复 text/quote 错位正反义颠倒（如 `允许再分包`+`不允许` → `不允许再分包`），消除叠词。

### P1-6 公司默认项目模型
- `task-model-routes` 同区新增 `default_model_config_id`（复用 options 同口径校验：本公司/system、非 demo、非公网、非占位）；API schema 与 OpenAPI 契约同步。
- `_effective_model_config` 统一继承链：项目显式绑定 → 对应任务路由 → 公司默认项目模型 → 公司「章节长文写作」路由首选 → 公司已存模型/平台兜底。

### P1-7 前端
- `ProjectSettingsPage.tsx`：项目模型来源徽章（`项目单独指定`/`跟随公司默认`）；无任务路由权限的普通项目负责人，「目录、抽取与偏离」改为只读说明（跟随公司统一配置，由公司管理员在管理后台配置），不再显示灰置下拉框。

## 3407 默认命中 `qwen3.5:9b` 排查结论

`saved_company_model()` 在公司无显式默认时按「数字后缀最大的本地配置」取兜底——3407 库中 `qwen3.5:9b` 是最近添加/编号最大的本地配置，因此被隐式选中，与 `/admin/rules` 的任务路由无关，造成口径割裂。本修复引入显式 `default_model_config_id` 后，未绑定项目统一继承公司默认，不再漂移。（3407 凭据不在仓库内，结论基于代码路径分析。）

## 验收证据

- 聚焦热修回归 `tests/backend/test_prerelease_hotfix.py`：11 passed（会话过期写回、splice、父节点下推、集中度/分批、残句/分流/近重复、废标归一、公司默认继承与校验拒绝）。
- 既有后端回归：`test_tv_m0_t31/t32`、`test_parse_jobs`、`test_generation_session`、`test_task_model_routes` 等全绿（含修复过度分流导致的一处既有用例回归）。
- OpenAPI 契约：`python backend/bid-core/export_openapi.py --check` 100% 一致。
- 前端：`pnpm test` 732/732 passed；`tsc -b --noEmit` 与 build、全量后端回归与治理检查结果见交付时同步记录。

## 项目进度与同步

- TASK_BOARD / PROJECT_STATUS / DOCUMENT_INDEX 同步更新；建议 QA/PD 签署后由 PM 标 done。

## 代码解释

## 第三轮：Devin Review 终审复核清零（2026-11-29）

| 项 | 修复 | 验证 |
|---|---|---|
| CWE-862 逐节落库越权 | `_persist_section_done` 每节落库前用 `DemoService._project` 实时复核发起人账号/公司/项目权限，撤权即抛错中止任务 | `test_per_section_persist_aborts_when_initiator_revoked_mid_generation` |
| CWE-863 公司停用 | `task_execution` 身份显式校验 `company_disabled`，公司停用后解析/目录/逐节/整卷写回一律拒绝 | `test_task_execution_writeback_rejected_after_company_disabled` |
| 版本号倒退 | `_apply_technical_volume` 改为基于 live 章节版本单调递增，不再用启动快照覆盖 | `test_commit_volume_revision_never_regresses_after_per_section_writes` |
| retry_failed 截断 | `section_body`/`replace_section_body` 新增 `outline_heading_markers` 目录真实标题行定界，内嵌编号小标题不再误作节边界 | `test_retry_failed_preserves_nested_numbered_subheadings_in_untried_sections` |
| merged_into 统一排除 | digest `_rows`、outline `_clauses`、validate_plan 行统一排除；合并前核对原文页、评分与红线属性 | `test_near_duplicate_merge_never_merges_scoring_redline_or_cross_page_rows`、`test_merged_into_rows_excluded_from_digest_outline_and_pool` |
| 本地限定任务被绑定阻断 | 非涉密项目非本地绑定对 `local_only` 任务不生效，继续向下解析合规本地配置；涉密/公网 fail-closed 不变 | `test_non_local_binding_does_not_block_local_only_structure_task` |
| 非技术分类误伤 SLA | integrity/counterparty_duty/commitment 启用投标人技术义务豁免（须含投标人侧义务动词） | `test_integrity_commitment_exemption_for_mixed_sla_sentences` |
| 废标表格行误丢 | 含「否决/无效/废标」处置谓语的表格正文行保留，仅纯表头/多列编号碎片过滤 | `test_rejection_table_rows_with_clause_number_kept_header_noise_dropped` |
| 凭据泄露 | 两份 ISSUE-062 文档中的本地验证口令替换为脱敏占位 | 全局检索，残余为开发种子口令设计文档与测试夹具（非生产凭据） |
| retry_failed 透传 | 普通生成接口 `_draft_technical_volume` 与流式入口一致消费 `retry_failed` | `test_draft_technical_volume_passes_retry_failed` |
| 项目模型契约 | 新增 `ProjectModelConfigResponse` 正式声明 `bound`/`source`，OpenAPI 已同步 | `test_project_model_config_response_declares_bound_and_source` |
| 治理补齐 | `docs/tasks/P0-HOTFIX.md` 补 BE/FE-PRERELEASE-HOTFIX 任务卡，`docs/TASK_BOARD.md` 补条目 | 治理检查通过 |
| 流式生成幂等重放回归 | `_write` 幂等指纹与乐观并发版本分离（`fingerprint_expected`），后台任务用 live 版本重试不再让同键重放误判 409 | `test_section_stream` 9 passed |
| 进度屏障测试语义对齐 | 逐节落库设计下成功节正文按设计保留，被阻断的是整卷提交动作；更新断言为新语义 | `test_iss059_review_hotfix` 8 passed |
| 目录树 max_tokens 陈旧断言 | `83574e9` 已将 TREE_CALL 提升到 8192，测试断言同步 | `test_technical_response_plan` 39 passed |

回归证据：受影响后端 26 个测试文件 349+ passed / 0 新增 failed；仅存的 3 个失败为 `test_export_template_attachments.py` 既有 `MATRIX_RESPONSE_MISSING` 主流程问题（main 上同样失败，用户明确本轮不动）；凭据扫描确认 `X_2026` 为仓库开发种子账号统一口令，tests/ 内 69 处为登录夹具功能性使用，docs/issues 16 处为历史文档记录，非生产凭据泄露。

见 `docs/code/BE-PRERELEASE-HOTFIX.md`。
