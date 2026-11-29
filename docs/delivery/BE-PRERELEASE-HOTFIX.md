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

见 `docs/code/BE-PRERELEASE-HOTFIX.md`。
