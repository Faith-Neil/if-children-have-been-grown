为什么有这个文件：说明前端各部分怎样配合、怎样读取和保存数据。

它解决什么问题：避免模块连接后出现数据不一致或互相覆盖。

# 智能投标系统前端架构说明

<!-- governance-baseline:start -->
| 项目 | 当前值 |
|---|---|
| 治理版本 | g1.1 |
| 更新日期 | 2026-10-11 |
| 关联 Issue | ISSUE-007 |
<!-- governance-baseline:end -->

2026-11-03 技术分册（[ISSUE-047](../issues/ISSUE-047.md)）：新建项目的侧栏不再进入企业资料库和写作档案，创建请求固定 `technical_only`。目录、矩阵、正文和偏离表在集成分支 `feat/iss-047-technical-volume-mvp` 上按 [决定](decisions/2026-11-03-technical-volume-mvp.md) 实现，不合入 main。本文其余结构描述仍是两册。

2026-11-28（[ISSUE-061](../issues/ISSUE-061.md)）：覆盖视图的前端架构基线确定为“导出前质检台”。`project/coverage-qc.ts` 是唯一纯逻辑口径，统一计算待处理问题、高分评分点、全部技术要求、章节聚合、章节风险排序与一次性跳转焦点；`CoverageView` 只负责按章节折叠渲染、原地展开核验警示、跳编辑台、消警与确认。编辑台导出按钮发现覆盖质检提醒或检查阻断时打开导出前引导弹窗，同时提供“去覆盖质检台处理”和“仍前往导出页（可导出内部稿）”；覆盖质检问题本身不再硬禁用内部稿导出入口。是否生成内部稿或正式递交版仍由导出页的导出类型、内容/权限状态与服务端 `RULES_INCOMPLETE`、`CHECK_BLOCKER_EXISTS` 等门禁决定，正式递交版阻断语义不变。质检台焦点通过 `sessionStorage` 一次性传递，不作为服务端业务事实源。

2026-10-28 Wave 11（[ISSUE-040](../issues/ISSUE-040.md)）：后台新增 `icg/domain/chapter_loop.py`（PRD §5.7.4 章节循环规则：处理路径、停止条件、问题指纹）、`human_queue.py`（人工处理队列）、`volume_review.py`（交叉复核与定稿快照）、`post_process.py`（星号/废标兜底扫描），路由在 `icg/api/chapter_loop.py` 与 `icg/api/volumes.py`。前端对应 `project/ManualQueuePage.tsx`、`VolumeFinalizePanel.tsx`、`OmissionsDrawer.tsx`，纯逻辑在 `project/main-path-core.ts`。已定稿分册的章节写入在后台 `_chapter_writer` 统一拒绝；解锁轮次进入项目输入指纹。持久化边界：MySQL 模式下仅 `volumes`、`volume_reviews`、`volume_epochs`、`human_queue`、`post_process` 五个工作流键写入 `demo_project_workflow_state`（Alembic 0012），其余工作流键仍在进程内存（[ISSUE-041](../issues/ISSUE-041.md)）。

写作输入由共享组装器从账号公司、当前项目与已确认本章方案构造；仅输入本章矩阵、合格证据、选中可选事实及全部必备事实。候选保存实际输入快照及指纹，快照/候选自身不进入指纹；变量先校验，来源或方案改变需重新确认。source_scope为新增实施字段，不表示逐段溯源已完成。

T14/T15已本地验收：项目成员、分册负责人和本节编写人在同一事务存储中管理，公司操作角色与资源范围共同校验；页面使用后台权限，每次后台操作仍重新判定。逐章方案分别记确认人与依赖摘要，生成只核对本章，项目确认状态由全部章节汇总；检查/输出有本册或全部范围，并绑定项目输入。交接保留正文历史和每人私有草稿，解除旧编辑权；旧接口、原件、任务与下载都遵守项目范围。模型每次调用前后及保存结果前再次核对，撤权不能留下部分候选。

团队、基本信息、逐章方案分别保留页面已读依据。冲突刷新仅更新后台状态，旧填写仍保留并暂停写入；使用者明确查看新旧内容后才载入最新依据。单章操作只更新该行，批量大纲还核对章节清单和顺序。新增可信会话后实际49路径57操作见[契约](architecture/icg-reference-contract.md)；既有成员验证见[成员验收](testing/2026-10-10-project-assignments.md)。后续259卡按同一业务核心扩展，不提前建立无实现微服务。

ISSUE-009 / APP-M2-T001增加[可信会话与导航契约](architecture/application-session-contract.md)：当前账号和资源权限从后台现有会话读取，公司/角色不可由客户端提升。实际页面先会话再读获准数据；新权限立即收紧缓存项目/章节操作，条款权限须新workspace读回；会话序号和同授权对象阻止迟到读取。原8角色矩阵与当前3演示身份兼容模式分列；manager未映射company_admin且无公司管理入口，旧资料细权限仍待迁移。布局、浏览器路由和全页离开保护继续本卡，阶段验证见[记录](testing/2026-10-11-application-session.md)。

ISSUE-008 / T16已本地验收，把相同原则用于现有文字资料及公司SLA模板表单：原公司版本、公司和完整记录内容构成已读依据，后台刷新只更新当前状态；保存传原版本，核对载入时真实重读最新状态。两个集合各自保存对应GET版本，不能混用并行读取的版本；完整集合供核验，搜索只过滤显示。完整ACL、确认审核和附件治理尚未因此实现。

当前实施：`frontend/web`正式页面按ICG示例重建，通过同源接口连接`backend/bid-core`；主链路在同一公司隔离与事务存储下扩展文件、条款、矩阵、事实、证据、计划、任务、检查和两册输出。旧后台验收页作为开发工具。数据库、模型、解析器独立替换；实际字段见[接口约定](architecture/icg-reference-contract.md)。正式产品与旧demo分别验收，生产数据库和部署不因本地页面贯通自动完成。

2026-11-04（ISSUE-049）：产品启动改为 [`Start-Product.ps1`](../backend/bid-core/Start-Product.ps1)，未连通 MySQL 时拒绝启动。公司虚拟机的放置见 [Docker 部署说明](operations/docker-vm-deployment.md)：一个 MySQL 8 容器加一个应用容器，应用只绑定虚拟机环回地址，worker 仍为 1。单元测试在未设置连接串时仍可使用内存仓库。该说明不是已经部署到公司虚拟机，也不表示 RAGFlow 或本地模型已经接通。

2026-10-12：ISSUE-011 在既有模型口后增加可显式启用的 OpenAI 兼容对话适配器。项目经理于 10-12 12:10 在 QA 签署后确认，AI-02 为 done，ISSUE-011 为 closed。未打开配置时默认仍是演示替身；调用失败继续返回 502，不改写成演示成功。ISSUE-010 已 closed（user decision, relayed by PM）：业务库为 MySQL 8；对话模型由配置页提供，设计见 [配置驱动的对话模型](architecture/model-config-provider.md)；嵌入与向量库用 RAGFlow 自带能力，设计见 [RAGFlow 检索适配器](architecture/ragflow-retrieval-adapter.md)；生产生成只在内网。两份设计都未实现。内存实现继续用于测试。该适配器不是内网模型已接通。ISSUE-016 已依据 QA 签署 2fe6198（REV-M0-T16）标为 closed，AI-03 为 done。检索口仍只在内存中运行。它不进入 `create_app`，不连接 MySQL，也不连接 RAGFlow。重排使用 RAGFlow 自带的重排器，重排模型在 RAGFlow 内配置（用户 10-12 14:34 确认，见 [内网部署草案](operations/intranet-deployment-plan.md)）。适配器仍未实现。

2026-10-12（ISSUE-005）：`/api/v1` 错误体和 24 小时幂等回执已提交复查。本轮不引入驱动、迁移或表结构，测试仍用内存仓库。状态表不在本文重复。

## 工程治理结构（ISSUE-003）

服务承诺新增结构化公司模板与项目取值，通过同一Repository保存；事实直接读取项目承诺，取值不在事实表复制。单位比较、风险批准、检查与变量替换在后台执行。模板业务版本与记录版本分开，模板/来源/承诺变化使引用需复核并进入统一输入摘要，阻止旧检查/候选/下载继续用。接口与字段见[服务承诺约定](architecture/icg-reference-contract.md)。

本轮共同保护：工作区、生成候选与旧建议使用统一输入摘要，引用资料改变后旧候选/检查/导出失效；敏感项目两个模型入口共用本地路由门禁。失败解析可能保存任务并增加版本，页面按错误详情刷新。旧草稿或历史正文核对后只保存新个人草稿，提交才更新正式正文。实际新增接口与两代错误字段见[主流程约定](architecture/icg-reference-contract.md)，当前同步任务不假称202排队/SSE恢复已实现。

| 路径 | 职责 |
|---|---|
| [docs/TASK_BOARD.md](TASK_BOARD.md) / [docs/tasks/](tasks/README.md) | 里程碑总览与任务卡，记录依赖、范围、验收 |
| [issues/](../issues/index.md) | 需求、版本、Bug及决策的来源和闭环状态 |
| [docs/governance/WORKFLOW.md](governance/WORKFLOW.md) | Issue → 任务 → 实现 → 验收 → 交付 → 文档同步流程 |
| [docs/templates/](templates/README.md) | 任务、交付、代码解释模板 |
| [docs/delivery/](DOCUMENT_INDEX.md) / [docs/code/](DOCUMENT_INDEX.md) | 每任务验收、进度和实际代码解释 |
| [docs/PROJECT_STATUS.md](PROJECT_STATUS.md) | 基于任务事实的项目进度 |
| [docs/DOCUMENT_INDEX.md](DOCUMENT_INDEX.md) | 文档版本、状态、日期和来源登记 |
| [scripts/check-project-governance.cjs](../scripts/check-project-governance.cjs) | 结构一致性检查，无第三方依赖 |

检查程序读取实际维护文档，校验共享治理块、本地链接、已完成任务交付字段、Issue验收证据与索引登记。它不创建业务接口或假设后端存在，不能代替功能验收和架构评审。真实业务代码与模拟原型继续按原架构边界区分。

本次变化的代码解释见 [FE-M0-T02](code/FE-M0-T02.md)，规则依据见 [工作流](governance/WORKFLOW.md)。

全工作区根包含活动项目和 `ICG/` 历史来源；客户合同根、凭据和运行数据不进入远端。`tools/workspace-sync/` 提供自动WIP提交/推送及clean状态的远端快进获取；双方分叉保全，由维护者处理。凭据和运行状态放工作区外。该工程工具不提供生产应用的业务数据同步。

图片目录与渐进代码边界见 [目录方案](architecture/repository-layout.md)；前后端契约及风险见 [技术审查](reviews/2026-10-09-technical-readiness.md)。目录名不等于独立服务已建立，数据库、编辑器和编排选型仍待评审。

## 1. 架构目标

前端架构需要满足：

- 长文编辑稳定
- AI 任务可追踪
- 多角色权限清晰
- 页面间状态一致
- 编辑与检查闭环可追溯
- 私有化部署环境可运行
- 后续可扩展更多行业模板与标书类型

## 2. 前端模块拆分

建议按业务域拆分：

```text
app-shell
dashboard
project
tender-document
response-matrix
project-fact
chapter
editor
assistant
checking
knowledge-base
writing-profile
export
admin
```

其中 `editor` 与 `assistant` 独立模块化。

原因：

- 正文编辑
- 段落定位
- 引用来源
- 问题定位
- AI 选区
- Diff
- 自动保存
- 编辑锁
- 版本管理

这些能力复杂且高频，不宜散落在普通页面组件内。

## 3. 路由结构

建议：

```text
/dashboard

/projects
/projects/:projectId

/projects/:projectId/documents
/projects/:projectId/matrix
/projects/:projectId/facts
/projects/:projectId/chapters
/projects/:projectId/chapters/:chapterId/plan
/projects/:projectId/chapters/:chapterId/progress
/projects/:projectId/editor/:chapterId
/projects/:projectId/check
/projects/:projectId/export
/projects/:projectId/settings

/kb
/kb/company
/kb/people
/kb/qualifications
/kb/cases
/kb/snippets
/kb/history

/writing
/writing/profile
/writing/templates
/writing/samples
/writing/terms
/writing/task-cards

/admin
/admin/users
/admin/roles
/admin/company-settings
/admin/models
/admin/audit
```

## 4. 页面 Shell

### 4.1 全局 Shell

组成：

- 左侧一级导航
- 顶部全局搜索
- 项目快速切换
- 消息 / 待办
- 用户菜单

### 4.2 项目 Shell

进入项目后顶部保留：

- 项目名称
- 项目状态
- 投标截止时间
- 项目负责人

二级导航（ISSUE-048）：

- 概览
- 招标文件
- 分析确认
- 编辑台
- 检查与导出
- 项目设置

旧地址 `parse`、`matrix`、`facts`、`manual` 转到分析确认，`checks` 转到检查与导出。

## 5. 状态管理

状态应分三层：

### 5.1 服务端业务状态

例如：

- 章节状态
- 分册状态
- 项目状态
- 检查任务状态
- 导出任务状态

服务端为唯一事实源。

### 5.2 页面会话状态

例如：

- 当前选中章节
- 当前筛选
- Drawer 是否打开
- 当前版本对比选择

可保存在前端 store。

### 5.3 编辑器临时状态

例如：

- 未提交草稿
- 当前选区
- 光标位置
- 本地 Undo / Redo 栈

编辑器状态要与后端草稿自动保存解耦。

技术卷流式生成采用“生成态只读画布 + 完成态编辑器”的双层交接：SSE 积压仍立即重放，实时增量经 `createDeltaCoalescer` 合并后由 `TextReveal` 柔和追赶；生成期间 `StreamingPaperView` 复用纸面排版并安全渲染中间态 Markdown，TipTap 实例只保留不重建。`volume.done` 且揭示追上后，服务端落盘正文在绘制前一次性写回 TipTap，并恢复滚动位置。该设计只改变前端展示节奏，不改变后端 SSE 契约。

## 6. 编辑器架构

建议编辑器拆成：

```text
EditorShell
├─ ChapterHeader
├─ DocumentEditor
├─ ParagraphMetaLayer
├─ SourceDrawer
├─ IssueDrawer
├─ AssistantPanel
├─ DiffModal
├─ SaveIndicator
└─ EditLockBanner
```

### 6.1 段落级元数据

正文和段落元数据不要混成纯 HTML。

建议逻辑结构：

```text
paragraph_id
content
source_refs
edit_mode
version_id
issue_refs
lock_state
```

这样才能稳定支持：

- 来源追踪
- 段落问题
- 增量复查
- AI 局部修改
- 版本对比

## 7. AI 助手交互架构

### 7.1 问答模式

输入：

- 当前项目
- 当前章节
- 对话历史
- 可选知识库上下文

输出：

- 文本回答
- 来源引用

不写正文。

### 7.2 修改模式

输入：

- 选区原文
- 前后文
- 用户指令
- 招标条款
- 项目事实
- 知识库检索结果
- 写作档案
- 对话历史

输出：

- 3～5 个修改建议
- 每个建议的来源
- 每个建议的修改类型

用户确认后才写入正文。

### 7.1 技术卷正文清洗与跨节写作账本

技术卷正文采用同一真相源贯穿编辑台与导出：

1. 单节正文生成后先经过 `export_sanitizer.normalize_written_markdown` 做确定性格式清洗，再写入章节正文；
2. 整册 Markdown→DOCX 导出前再次经过同一入口，统一处理表格竖线、断行表格、章节内编号、内部标注疤痕、重复引用与 AI 自证分句，避免编辑台所见与 Word 导出分叉；
3. DOCX 表格 XML 必须包含标准 `w:tblGrid`，保证 Word/WPS 与 `python-docx` 都能按真实表格对象读取。

跨节生成使用 Volume Writing Ledger：

```text
全局事实表 / 已确认事实
        ↓
全书统一基准口径卡
        ↓
当前已提交章节正文实时重建账本
        ↓
逐节 Prompt（禁止跨章冲突、禁止重复专题表、禁止编造人名和未证实参数）
        ↓
完成正文提取新承诺与专题表类型 → 持久化 workflow.volume_writing_ledger
```

启动整卷、批量或单节重生成时，后端以当前最新已提交章节正文实时重建账本，而不是直接信任历史缓存；用户手工改写前序章节后，旧承诺和旧专题表记录不得继续注入后续 Prompt。同步提交与流式提交路径都必须把 `volume_writing_ledger` 随工作流草稿持久化，保证分次独立生成请求之间仍能传递同一口径。

## 8. 任务状态模型

长任务统一：

```text
queued
running
succeeded
failed
```

适用于：

- 文件解析
- 章节生成
- 合规检查
- 全文检查
- Word 导出

前端要允许用户离开页面后继续任务，重新进入时从服务端恢复状态。

## 9. 编辑锁

采用章节级独占编辑锁。

前端状态：

```text
editable
readonly_locked_by_other
lock_expired
taking_over
```

需要：

- 心跳
- 超时
- 强制接管
- 接管原因
- 锁失效后的草稿保护

## 10. 自动保存

建议：

- 编辑后延迟自动保存
- 页面离开前强制刷新草稿
- 保存失败有明确状态
- 网络恢复后可重试
- 不使用频繁 Toast

自动保存的是“草稿”，正式提交才创建章节版本。

## 11. 版本机制

每次正式写入创建新版本。

来源：

- chapter_generate
- manual_edit
- assistant_edit
- rollback

回退不覆盖历史版本，而是生成新版本。

## 12. 权限

登录角色是三个（ISSUE-048）。`platform_admin` 管理公司和用户、平台配置，不打开投标正文、不生成、不导出。`company_admin` 管理本公司普通用户、知识库和本项目规则覆盖，可以建项目、确认分析并导出。`member` 可以新建项目并走完四段，可以查看本公司知识库但不能改；创建者成为该项目负责人。项目内的负责人和编写人记在项目成员上，不是登录角色。旧的集团管理员、资料管理员、项目负责人、投标编写人、审核人和只读成员登录角色收成 `member`。种子账号 `admin` 不再绕过正文隔离。

前端权限分两层：

### 12.1 路由权限

控制用户能否进入：

- 系统管理
- 企业资料库
- 模型配置等

### 12.2 操作权限

即使能进入页面，也要控制：

- 编辑
- 定稿
- 解锁
- 强制接管
- 导出
- 查看敏感资料

前端只负责展示与交互控制，最终权限必须由服务端再次验证。

## 13. 搜索架构

全局搜索至少支持：

- 项目
- 章节
- 招标条款
- 评分项
- 人员
- 项目案例
- 资质
- 方案片段

结果按类型分组展示。

## 14. 错误处理

统一优先级：

```text
系统错误
  ↓
权限限制
  ↓
编辑锁
  ↓
业务阻断
  ↓
普通警告
  ↓
正常状态
```

错误展示建议分：

- 页面级 Error State
- 区域级 Error State
- Inline Error
- Toast

避免所有问题都使用 Toast。

## 15. 组件体系

### 通用组件

- Table
- Tree
- Tabs
- Drawer
- Modal
- Tooltip
- Timeline
- EmptyState
- ErrorState
- LoadingState

### 业务组件

- ProjectRiskCard
- ChapterTree
- GenerationTimeline
- AIEditor
- SourceCard
- IssuePanel
- VersionCompare
- CitationTrace
- EditLockBanner
- SaveIndicator
- ResponseCoverage
- FactConflictCard

## 16. 响应式策略

一期以桌面 Web 为主。

建议：

- ≥ 1440px：完整三栏编辑台
- 1200～1439px：左侧章节树可折叠
- < 1200px：右侧助手改成 Drawer
- 移动端：只支持查看、审批、待办，不支持完整长文编辑

## 17. 性能重点

优先关注：

- 大章节长文渲染
- 大型响应矩阵
- 章节树
- Diff
- 大量检查问题
- 长对话历史

建议：

- 表格虚拟滚动
- 长文分块渲染
- Drawer 延迟加载
- Diff 按需计算
- 对话历史分页
- 来源详情按需加载

## 18. 审计与可追溯

所有关键交互应携带：

- operator_id
- project_id
- chapter_id
- version_id
- operation_type
- timestamp

包括：

- 章节编辑
- AI 建议采纳
- 回退
- 强制接管
- 分册解锁
- 导出
- 查看敏感资料

## 19. 建议目录结构

> **现行实现与八域收敛说明（DOC-SYNC-1）：**
> 在质量整改 WP-2 落地后，现行权威前端工程结构已收敛为 8 大业务域子目录（`app/`、`shell/`、`project/`、`editor/`、`library/`、`admin/`、`status/`、`shared/`），详见 `docs/architecture/repository-layout.md` 与 `AGENTS.md`。下述 `features/` 分组为早期方案草案，现行开发严格遵循八域分层。

```text
src/
├─ app/
├─ components/
├─ features/
│  ├─ dashboard/
│  ├─ project/
│  ├─ tender-document/
│  ├─ response-matrix/
│  ├─ project-fact/
│  ├─ chapter/
│  ├─ editor/
│  ├─ assistant/
│  ├─ checking/
│  ├─ knowledge-base/
│  ├─ writing-profile/
│  ├─ export/
│  └─ admin/
├─ hooks/
├─ services/
├─ stores/
├─ types/
└─ utils/
```

## 20. 架构原则总结

1. 业务状态以服务端为准。
2. 编辑器独立模块化。
3. AI 不静默修改正文。
4. 草稿与正式版本分离。
5. 长任务可离开页面继续。
6. 所有重要修改可追溯。
7. 错误、权限、锁、业务状态按优先级展示。

写作收尾增加原子来源校验：Draft/Version请求携带input_fingerprint，草稿响应保存原基准；来源项目写事务同时核对来源摘要、租约和章revision。页面候选采纳/草稿恢复保留原基准，明确人工复核后才绑定新值。通用事实解析识别完整数字+已知单位，错误/重复后缀在模型结果、检查和输出共同阻断。

## 最新分支复核修复（2026-10-12）

ISSUE-034 / REV-M0-T27修复八项已有约束的缺陷：迟到错误核对来源身份；离开判断采用已显示页面；片段修改与回执串行办理、失败回滚；数据库不裁剪有效回执、删除比较原时间和指纹；租约修改比较原令牌/持有人/会话/到期时间，失配423回滚；证据抽屉重核当前权限并走统一导航。密钥503停止重试由上游0a5b655修复，本轮保留并验证。9c178新增会话、回执、租约、项目基本信息及成员分工入库保留；正文等业务数据仍在内存，完整数据库业务写入与锁核验尚未连成原子事务。[部署草案](operations/intranet-deployment-plan.md)已纠正旧说明，继续单进程、单副本。没有新接口或服务，冻结契约及模型/数据库范围不扩张。真实MySQL需对应环境验证；[复核记录](reviews/2026-10-12-foundation-review.md)。


## 部署安全基线（ISSUE-059，2026-11-27）

- 应用容器端口默认绑定 `127.0.0.1:8710`（`deploy/docker-compose.yml` 的 `${ICG_BIND_HOST:-127.0.0.1}`），明文 HTTP 不暴露网卡；对外访问须经宿主机反向代理 HTTPS 终止后转发回环端口，严禁 `0.0.0.0` 明文直暴。
- `/health` 健康判据：`persistent=true` 时执行轻量 MySQL `SELECT 1` 探活，探活失败即 unhealthy；compose 健康检查随非 200/断言失败判定 unhealthy。


## 2026-11-27 ISSUE-059 第四轮安全边界对齐

- 模型配置 CRUD、密钥轮换与连通性测试严格仅限 platform_admin；项目模型绑定允许 platform_admin、company_admin 与项目负责人，只选择合规本地模型且不暴露 API Key；目录/抽取/偏离任务路由允许 platform_admin 写 system 全局路由、company_admin 写本公司路由。
- 公网模型端点采用 fail-closed：显式项目绑定或任务路由命中的主模型为公网配置时抛出 403 `PUBLIC_MODEL_ENDPOINT_FORBIDDEN`；不合规的公网备用模型会被直接丢弃、绝不请求，只有未指定具体模型、自动扫描默认池时才跳过公网项。
- RAGFlow 平台显式停用是未独立配置租户的终态，继承连接不得再用于数据集创建/同步；公司独立配置优先，首次保存继承密钥掩码不代表新明文密钥。

## 招标条款清洗与模型目录规划（ISSUE-060，2026-11-28）

- 招标要求进入技术卷三张清单前必须经过 `technical_clause_cleaning`：物理残句优先用所在页原文锚定补全；交叉引用、合同空白、纯标题与无法独立成句的碎片标为 `fragment_filtered`；资格、限价/付款、保证金、投标文件格式、合同模板等条款标为 `non_technical`。两类行保留审计，不进入技术目录、矩阵检索、偏离表或技术负偏离判断。
- 技术目录真实模型路径采用两阶段规划：模型先生成章节骨架，再把全部有效 T/S 编号挂载到叶子节点。每阶段允许 JSON 修复和最多 2 次自动重试；长输出截断只修复合法 JSON 前缀，不补写业务内容。重试耗尽后的多次模型候选按评分分值加权仲裁，缺失编号可用其他模型候选的既有叶子位置补齐；仍漏挂的编号进入未挂载池和 409 门禁，不得倾倒「其他服务承诺」。
- 模型可用但目录规划失败时不生成新的规则兜底树冒充结果：后端写 `outline_source/tree_model_failed/outline_reason`，前端编辑台向管理员提供「重新生成目录」恢复入口。


## 写作编排：顺序滚动 + 蓝图 + RAG 消费契约

技术卷默认 sequential：全书蓝图先分配主题 owner 与表格资格，逐节注入滚动记忆、事实表、硬约束和 RAG 三路消费块（history 作为公司成熟服务机制参考）；下一节只允许后台纯检索预取，选材、注入、记账、事件和写作全部留在主线程。RAG 使用持久化 `rag_usage_ledger` 防重复，Prompt 按 6500 字预算审计裁剪。目录主题撞车只写 `plan_validation.warnings` 非阻断提示。

## RAGFlow rc2 摄入流程重绑定兼容（ISSUE-073，2026-12-04）

- 实测 `infiniflow/ragflow:v1.0.0-rc2` 不存在批量 `POST /api/v1/datasets/{id}/documents/apply-parser-config` 路由；数据集级 `pipeline_id` 更新仍可成功。
- 空数据集重绑定不得依赖批量接口。已有文档需要回写解析配置时，客户端优先尝试新版批量接口，HTTP 404 时按 rc2 前端实际契约回退为逐文档 `PATCH /api/v1/datasets/{dataset}/documents/{document}`。
- 该回退只处理 RAGFlow 版本兼容，不改变租户数据集命名空间、知识库检索范围、摄入流程 DSL 或解析性能参数。

## 历史标书 Word 原生快速解析与摄入并发（ISSUE-074，2026-12-04）

- `.doc/.docx` 知识库上传不再先经 LibreOffice 转 PDF；固定链路为“原始 Word → 历史标书脱敏/预处理 → Word 合法性校验 → 原生 Word 上传 RAGFlow”。PDF 原件仍按 PDF 路径进入 DeepDOC。
- 历史标书脱敏/去实体化仍是上传前步骤，RAGFlow 只接收脱敏后的字节；该性能修复不得绕过租户隔离、文件大小限制、DOCX 结构/预算校验或 `.doc` 魔数校验。
- 数据集重建/搬库与新上传一致：存量合法 Word 字节按原后缀和 MIME 恢复，不再补做 PDF 转换；已经是 PDF 的字节仍按 PDF 恢复。
- RAGFlow 4 核生产 VM 运行 3 个 ingestor、每个 1 个 worker；并行上限是 3 个摄入任务，更多文件排队。该配置提高吞吐，不承诺单文件所有阶段线性提速；LLM 元数据抽取与 embedding 仍可能主导总耗时。

## 摄入参数快照与非思考型抽取模型（ISSUE-075，2026-12-06）

- RAGFlow rc2 中 pipeline 画布、数据集 `parser_config`、文档 `parser_config` 是三份配置；数据集绑定/文档上传会复制快照。ICG 以后升级摄入 pipeline 时必须显式回写数据集快照，并同步已有文档快照，否则新文件仍按旧模型抽取。
- 摄入抽取模型必须优先选择内网非思考型 instruct 模型。qwen3:8b 这类 thinking 模型经 Ollama OpenAI 兼容端点默认输出 reasoning，RAGFlow rc2 又不会注入 `reasoning_effort=none`，会在并发抽取时超时并导致 keywords/metadata 为空。
- 当前生产摄入抽取模型为 `qwen3:30b-a3b-instruct-2507-q4_K_M@LLM@OpenAI-API-Compatible`；该选择只影响摄入关键词/元数据抽取，不改变正文生成模型、embedding 模型或公网隔离红线。


## ISSUE-076 通用解析与核验组件（2026-12-08）

技术卷通用化链路新增 `tender_identity`/`scoring_table` 身份与评分抽取、`knowledge_anonymize`/`industry_profile` 知识库匿名消费、`metric_slots` 度量槽位与 `stack_taxonomy` 技术栈本体。核验写路径统一 `refresh_verification`，读路径统一 `effective_verify_warnings`；前端只消费契约字段，不复制后端度量逻辑。

## ISSUE-079 解析净化、去 AI 味写作与导出质检（2026-12-11）

- 解析链路在 `technical_clause_extract` 识别招标文件末尾格式/填写样表区：只有独立成行的正式格式标题开区，目录点线引导符和尾部页码不触发；区域以逐页 `(start, end)` 字符区间表示，可同页多次开闭并跨页延续。`technical_fact_prefill` 按同一区间剔除样表证据，保留同页区间前后的正式需求。
- `technical_clause_cleaning` 对廉洁、资格、商务和程序条款做确定性分流；程序/报价句同时承载投标人侧可执行技术义务（故障恢复、响应时限、巡检、备份等）时保留技术属性，避免混合条款被程序类吞掉。
- 写作链路新增离线 `industry_writing_guide` 与后置 `text_humanizer`：前者只提供本地行业写法提示并在 Prompt 预算紧张时优先让位；后者确定性清洗模板拼贴、叠词和空洞套话，但含等保、ITSS/ITIL、ISO/GB、法规或量化 SLA 的真实合规承诺不得删除。
- `scoring_table` 仅把带确定性量化计分规则的人员加分项判为客观项；酌情、横向对比、合理性等主观综合评审仍进入技术评分矩阵。
- `technical_verifier` 增加轻量防造假 warning：人员配置语境中的典型 AI 占位姓名，以及项目材料中找不到佐证的年份客户战绩只提示人工复核，不篡改正文、不阻断导出。

## rc4 跨链路契约（2026-12-29）

[ISSUE-084 rc4 收敛设计](superpowers/specs/2026-12-29-iss084-rc4-convergence.md)：权威源清册、可行容量规划、证据与事实授权、有效状态/检查及正文导出共同约束。前端段落标记不进入正文，按授权域与版本协调请求；禁止状态、内容与证据的陈旧投影相互覆盖。当前为实施目标，变更实况以各交付记录为据。

### rc4 评审收口：位置与版本边界

局部生成仅在所选正文区间写回，源格式、非目标表格及未选正文不重组；节标识与当前正文不一致时拒绝。人工放行绑定当前检查指纹、实际源命中位置，产物装配须证明同一 occurrence 映射，禁止扩散至新生成的相同句。源评分条目按物理行/列或唯一原文验证，正文结构变更统一版本历史。见 [二轮验证](testing/iss084-rc4-review-repair-verification.md)。

第三轮：采用目录顺序的唯一可证正文边界，重复或缺失不得猜测写回；历史数据读取形态可规范化，而原历史快照、确认指纹与实际签名不改写。无表头评分恢复仅在明确评分块生效。当前警告授权仅可追踪至同一保留原文的精确位置。


RC5（[ISSUE-084](../issues/ISSUE-084.md)，2026-12-29，实施中）：沿用现有版本化 workspace、正文与事实、来源身份、租户隔离和证据门禁，演进全文件响应地图→双锚点→统一事实与响应证据。 真实环境和性能须独立取证，未宣称发布。
