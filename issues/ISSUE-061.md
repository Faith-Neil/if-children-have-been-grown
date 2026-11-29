为什么有这个文件：登记上线前最后一轮前端体验收口、覆盖视图质检台重构与遗留前端缺陷清零。

它解决什么问题：覆盖视图 161 行平铺噪声明细与导出主链路割裂，编辑台工具栏重复/溢出，PR #52～#56 遗留真实前端缺陷和 main 基线破损测试阻碍上线前验收。

# ISSUE-061：覆盖视图重构为导出前质检台、编辑台工具栏修复与遗留前端缺陷清零

| 项目 | 内容 |
|---|---|
| Issue ID | ISSUE-061 |
| 类型 | change |
| 优先级 | P0 |
| 状态 | in-review |
| 登记日期 | 2026-11-28 |
| 最后更新日期 | 2026-11-30 |
| revision | frontend-final-ux-qc-r1 |
| 关联 Task | [FE-UX-COVERAGE-QC-DOCK](../docs/tasks/FE-UX.md#fe-ux-coverage-qc-dock)、[FE-UX-EXPORT-QC-LOOP](../docs/tasks/FE-UX.md#fe-ux-export-qc-loop)、[FE-UX-EDITOR-TOOLBAR-FIX](../docs/tasks/FE-UX.md#fe-ux-editor-toolbar-fix)、[FE-UX-LEGACY-BUG-CLEARANCE](../docs/tasks/FE-UX.md#fe-ux-legacy-bug-clearance)、[FE-UX-RELEASE-QUALITY-GATE](../docs/tasks/FE-UX.md#fe-ux-release-quality-gate) |
| 关联 PR | [PR #58](https://github.com/Faith-Neil/if-children-have-been-grown/pull/58) 已合入 main；密码修改审计分类后续修复随 [PR #59](https://github.com/Faith-Neil/if-children-have-been-grown/pull/59) 已合入 main；Issue 与任务卡仍按用户要求保持 in-review |
| 本地验收 | 已执行，见 `docs/testing/2026-11-28-iss061-final-ux-verification.md` |
| 合入 | 主体已合入 main（`aaad478`，2026-11-29）；后续修复已合入 main（`4bf1a56`，2026-11-29） |
| 发布 | 未发布 |
| 交付说明 | `docs/delivery/FE-UX-COVERAGE-QC-DOCK.md` 等五卡交付已登记 |
| 代码 / 流程解释 | `docs/code/FE-UX-COVERAGE-QC-DOCK.md` 等五卡说明已登记 |
| 验证记录 | `docs/testing/2026-11-28-iss061-final-ux-verification.md` |

## 现象与证据

用户 2026-11-28 在 PR #57 合并后明确本轮为上线前最后一个前端体验与收官 PR，要求基于最新 main 处理以下事实：

1. 覆盖视图仍以逐行平铺明细为主。重庆中烟实证口径为 161 行，存在同一章多条要求重复刷屏、核验警示只显示计数且与导出阻断处理割裂的问题，用户无法把它作为导出前质检台使用。
2. 编辑台富文本格式工具栏出现第二个蓝色「开始生成」按钮；右侧 `自动保存已暂停` 与 `未保存修改` 在常见桌面视口挤占 `版本`、`保存草稿`、`提交本节` 单行布局。
3. PR #52～#56 遗留真实前端缺陷包括：窄屏编辑台无法打开写作助手、项目列表排序/涉密筛选/删除刷新缺陷、解析核对按钮误跳回覆盖视图、审计日志仅检索最新 100 条且筛选项不真实、公司管理员模型管理卡片权限边界不当、平台管理员助手输出上限/超时配置透传待核查、RAGFlow 地址在密钥为空时无法直接保存。
4. main 基线仍有 14 条前端过时单测与 `tests/backend/test_compliance_rules_scope.py::test_r29_...` 既有失败，导致上线前无法得到全绿质量门禁。

本地交接约束：真实 MySQL 端口为 3407；`.audit/` 存真实客户导出文件，严禁入库、严禁裸 `git add -A`，必须逐文件暂存。

## 影响与分流

- 影响范围：`frontend/web/src/project/CoverageView.tsx`、覆盖视图与编辑台导出链路、`frontend/web/src/editor/EditorPage.tsx` 及样式、项目列表、审计日志、公司/平台后台设置弹窗、前端权威单元测试、Playwright 巡检、受影响的导出/解析核对跳转。
- 本次处理范围：覆盖视图三聚焦筛选、按章聚合折叠、警示原地展开与消警/确认/跳编辑闭环、导出阻断引导与返回导出闭环；编辑台工具栏重复按钮与响应式收敛；列明的遗留前端真实 Bug；main 基线过时测试清零；验收文档与治理同步。
- 不处理范围：不放宽 `RULES_INCOMPLETE` / `CHECK_BLOCKER_EXISTS` 导出门禁；不修改 `.audit/`；不将本轮前端收官冒充真实两卷导出全链路已上线；不擅自把任务或 Issue 标 done/closed。
- 依赖：PR #57 已合入 main；本地 Node/pnpm/Python 测试环境可用；真实浏览器 Playwright 可按本地合成或既有测试夹具执行。

## 实施任务与互链

| Task ID | 输入与目标 | 涉及路径 | 验收 | 当前状态 |
|---|---|---|---|---|
| [FE-UX-COVERAGE-QC-DOCK](../docs/tasks/FE-UX.md#fe-ux-coverage-qc-dock) | 覆盖视图重构为导出前质检台：三聚焦视图、按章折叠、警示原地闭环 | `frontend/web/src/project/`、前端测试 | AC-01～AC-04 | in-review |
| [FE-UX-EXPORT-QC-LOOP](../docs/tasks/FE-UX.md#fe-ux-export-qc-loop) | 导出阻断弹窗直达质检台，质检台主按钮返回/执行导出 | `frontend/web/src/editor/`、`frontend/web/src/project/`、前端测试 | AC-05～AC-06 | in-review |
| [FE-UX-EDITOR-TOOLBAR-FIX](../docs/tasks/FE-UX.md#fe-ux-editor-toolbar-fix) | 删除重复生成按钮、状态徽章收敛、窄屏写作助手与 409 恢复浏览器验证 | `frontend/web/src/editor/`、`frontend/web/src/styles.css` 或实际样式文件、Playwright | AC-07～AC-09 | in-review |
| [FE-UX-LEGACY-BUG-CLEARANCE](../docs/tasks/FE-UX.md#fe-ux-legacy-bug-clearance) | 清零项目列表、解析核对跳转、审计日志、后台设置与 RAGFlow 密钥遗留 Bug | `frontend/web/src/project/`、`frontend/web/src/admin/`、前后端受影响测试 | AC-10～AC-14 | in-review |
| [FE-UX-RELEASE-QUALITY-GATE](../docs/tasks/FE-UX.md#fe-ux-release-quality-gate) | 清理 main 基线破损测试并跑通上线前验收门禁 | `frontend/web/tests/`、`tests/backend/`、`docs/testing/`、OpenAPI/治理脚本 | AC-15～AC-18 | in-review |

## 验收条目

| 编号 | 可检查的完成条件 | 结果与证据 |
|---|---|---|
| AC-01 | 覆盖视图顶部提供「待处理问题」（默认）、「高分评分点核对」「全部技术要求」三视图，问题视图聚合负偏离、生成失败、废标待核与未消警核验警示 | 本地通过；见验证登记 \|
| AC-02 | 默认按章节聚合折叠为状态卡片，展示标题、覆盖条款数、响应/确认状态与核验警示条数；展开后才看逐条要求，消除重复刷屏 | 本地通过；见验证登记 \|
| AC-03 | 章节卡片内可直接展开核验警示原文，并提供「跳编辑台修改该段」「已核无误，消警」「确认本节」；保留哈希防篡改与消警留痕 | 本地通过；见验证登记 \|
| AC-04 | 保留 PR #57 底部默认折叠「已过滤的非技术与残句条款」只读查阅区 | 本地通过；见验证登记 \|
| AC-05 | 编辑台导出存在质检提醒或检查阻断时，弹窗同时提供「去覆盖质检台处理」与「仍前往导出页（可导出内部稿）」，数量口径明确区分，点击质检入口直达筛选好的待处理问题视图 | 本地通过；见验证登记 \|
| AC-06 | 覆盖质检台顶部提供清晰导出入口；质检提醒不硬阻断内部稿，正式递交版继续由导出页与服务端门禁拦截，形成生成 → 质检消警 → 导出闭环 | 本地通过；见验证登记 \|
| AC-07 | 富文本格式工具栏不再出现重复的第二个蓝色「开始生成」按钮，仅保留顶栏流程操作区入口 | 本地通过；见验证登记 \|
| AC-08 | `自动保存已暂停` 与 `未保存修改` 合并为紧凑状态徽章；1280px/1440px 下版本、保存草稿、提交本节单行对齐不换行不贴边溢出 | 本地通过；见验证登记 \|
| AC-09 | 窄屏编辑台可打开写作助手；补齐「提交 409 → 点击恢复 → 继续编辑再保存」真实浏览器交互验证 | 本地通过；见验证登记 \|
| AC-10 | 项目列表最近更新排序纳入基本信息修改时间；涉密筛选走后端全量过滤；删除项目成功后自动刷新当前分页 | 本地通过；见验证登记 \|
| AC-11 | 解析核对按钮不再误跳覆盖视图，正确指向解析核对视图 | 本地通过；见验证登记 \|
| AC-12 | 审计日志支持分页、关键词/操作人/日期服务端检索，不再局限最新 100 条或本地二次过滤；筛选器下拉提供真实账号与公司操作，system 选项不跨租户泄露 | 本地通过；见验证登记 \|
| AC-13 | 模型管理仅限 `platform_admin`；公司管理员侧隐藏不可操作空管理卡片，并通过租户授权只读候选接口正常配置任务路由；平台管理员助手输出上限与超时配置透传核查并修复 | 本地通过；见验证登记 \|
| AC-14 | RAGFlow 密钥为空时提供显式「不使用密钥」操作，平台管理员可直接修改地址并保存且不报 422 | 本地通过；见验证登记 \|
| AC-15 | 14 条 main 基线过时前端单测修复或清理，与当前已上线功能一致；前端全量单元测试 0 failed | 本地通过；见验证登记 \|
| AC-16 | `tests/backend/test_compliance_rules_scope.py::test_r29_...` 因 `password_min_length` 缺失导致的既有失败修复 | 本地通过；见验证登记 \|
| AC-17 | `pnpm --dir frontend/web exec tsc -b --noEmit`、`pnpm --dir frontend/web build`、前端全量单测、受影响后端测试、`python backend/bid-core/export_openapi.py --check`、Playwright 关键巡检按真实结果通过或如实记录 | 本地通过；见验证登记 \|
| AC-18 | `docs/testing/` 登记验证方式与局限；治理检查通过；任务保持 in-review，不擅自标 done | 本地通过；见验证登记 \|

## 六份基线 impact 与同步表

| 基线 | impact：有影响 / 无影响 / 待评估及原因 | 更新路径 / 章节 | revision / Issue ID / 日期 | 同步状态 |
|---|---|---|---|---|
| PRD | 无影响：本轮是既有导出前检查与编辑台主链路的体验/缺陷修复，不扩大产品范围、不改变业务规则 | `docs/PRD.md` | frontend-final-ux-qc-r1 / ISSUE-061 / 2026-11-28 | 已核对 |
| ROADMAP | 无影响：不调整里程碑顺序，仅完成上线前收官质量门禁 | `docs/ROADMAP.md` | 同上 | 已核对 |
| ARCHITECTURE | 有影响：覆盖视图状态聚合、导出阻断跳转与前端状态流变化 | `docs/ARCHITECTURE.md` | 同上 | 已同步 |
| TASK_BOARD | 有影响：新增五张 FE-UX 收官任务卡；PR #58 合入、密码修改审计分类后续修复随 PR #59 合入后五卡仍为 in-review，与任务卡、本 Issue、`issues/index.md` 一致 | `docs/TASK_BOARD.md` | frontend-final-ux-qc-r1 / ISSUE-061 / 2026-11-30 | 已同步 |
| PROJECT_STATUS | 有影响：记录 ISSUE-060 收口、ISSUE-061 开工、PR #58 合入 main、密码修改审计分类后续修复随 PR #59 合入与 in-review 复核状态 | `docs/PROJECT_STATUS.md` | frontend-final-ux-qc-r1 / ISSUE-061 / 2026-11-30 | 已同步 |
| DOCUMENT_INDEX | 有影响：登记 ISSUE-061 与后续交付/验证文档 | `docs/DOCUMENT_INDEX.md` | 同上 | 已登记 |

## 处理与复核记录

| 日期 | revision / 状态 | 完成事实、问题与下一步 | 证据 / 复核人 |
|---|---|---|---|
| 2026-11-28 | frontend-final-ux-qc-r1 / in-progress | 已基于 PR #57 合入后的 main 切出 `feat/iss-061-coverage-dashboard-and-fe-polish`；完成 ISSUE-060 收口前置提交并登记本轮五张任务卡；下一步实施覆盖质检台 | 用户本轮指令 |
| 2026-11-28 | frontend-final-ux-qc-r1 / in-review | 五张任务卡实现与本地验收完成；类型、构建、前端单测、受影响后端测试、OpenAPI 与 4 条 Playwright 关键巡检通过；任务/Issue 保持 in-review，待 PM 复核，不合并 | `docs/testing/2026-11-28-iss061-final-ux-verification.md` |
| 2026-11-28 | frontend-final-ux-qc-r1 / in-review | Devin Review 收尾清零：恢复内部稿导出通道并明确弹窗计数，修复章节排序、审计跨租户 system 选项/服务端日期过滤/操作人映射、公司管理员任务模型候选 403 与 sensitive 更新排序；架构与状态文档已同步，任务/Issue 保持 in-review，待 PM 复核，不合并 | `docs/testing/2026-11-28-iss061-final-ux-verification.md` |
| 2026-11-28 | frontend-final-ux-qc-r1 / in-review | Devin Review 黄灯封板：仅修复审计日期跨时区、审计分类过滤、operator 严格匹配与覆盖章节风险排序；3 条 Investigate 按用户指令放行未改；任务/Issue 保持 in-review，待 PM 复核，不合并 | `docs/testing/2026-11-28-iss061-final-ux-verification.md` |
| 2026-11-29 | frontend-final-ux-qc-r1 / in-review | PR #58 已由用户合入 main（`aaad478`）；看板、任务卡、Issue 索引与项目状态统一为 in-review 复核。合入后补齐 Devin Review 遗留黄灯：改密事务实际写入 `user.change_password`，前后端审计分类原先只识别 `user.password_change`，导致「敏感数据调阅」筛选漏掉改密记录；现两者均归入 sensitive，旧名保留兼容。随 `fix/pre-release-hotfix` 提交，不标 done | `docs/testing/2026-11-28-iss061-final-ux-verification.md` |
| 2026-11-30 | frontend-final-ux-qc-r1 / in-review | PR #59 已合入 main（merge commit `4bf1a568dc9b32ead7ed0673225a50ab0c527204`），其中包含密码修改审计分类后续修复；本行仅同步合入事实，Issue 与五张任务卡仍保持 in-review，不标 done/closed | PR #59 合入事实 |

## 本地验收与后续合入发布

- 本地验收结论与日期：2026-11-28 本地通过，见验证登记。
- 验证方式、通过及失败项、未覆盖范围：见 `docs/testing/2026-11-28-iss061-final-ux-verification.md`。
- 六份基线同步与互链复核：已同步；PRD/ROADMAP 无影响理由保留，ARCHITECTURE 影响记录于五张代码说明。
- PR 状态：PR #58 已合入 main（`aaad478`）；密码修改审计分类后续修复随 PR #59 已合入 main（`4bf1a56`）。
- 合入提交与日期：主体 `aaad478`，2026-11-29；后续修复 merge commit `4bf1a568dc9b32ead7ed0673225a50ab0c527204`，2026-11-29。
- 发布版本与日期：未发布。
