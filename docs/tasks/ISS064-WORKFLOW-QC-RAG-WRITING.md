为什么有这个文件：把 ISSUE-064 的写标主流程重构、覆盖视图动态质检、写作助手逐节落库融合与 RAGFlow 检索调优拆成可验收任务卡。

它解决什么问题：避免目录韧性、检索质量、动态质检、助手落库、前端引导和 QA 验收混成一张大卡，导致无法逐项核对或未经签署就标 done。

# ISS064-WORKFLOW-QC-RAG-WRITING：写标主流程、覆盖质检、写作助手与 RAGFlow 检索调优

日期：2026-11-30。关联 [ISSUE-064](../../issues/ISSUE-064.md)。分支 `feat/iss-064-workflow-qc-rag-writing`；关联 PR #60（已创建未合并）。

八张卡按用户指令登记为 in-review，仅表示提交复核。交付文档、独立代码说明、QA 签署、PD 产品验收、主 Agent 确认与人类 PM 核准未完成前，严禁标 done；ISSUE-064 严禁 closed。不得把本文件中的候选路径或既有未提交改动冒充已完成验收。

<a id="be-iss064-t01"></a>

## BE-ISS064-T01 · 目录骨架冷加载韧性与重跑目录权限放开

| 字段 | 内容 |
|---|---|
| 状态 | in-review |
| 估算 | 4 小时 |
| 关联 Issue | [ISSUE-064](../../issues/ISSUE-064.md) |
| 依赖 | PR #59 已合入 main（merge commit `4bf1a568dc9b32ead7ed0673225a50ab0c527204`）；真实内网 30B 模型可用于冷加载复核 |
| PRD / 架构出处 | [ISSUE-064](../../issues/ISSUE-064.md) 背景 1～2；主路径「上传 → 目录确认 → 分节生成」 |
| 完成时交付 | `docs/delivery/BE-ISS064-T01.md` |
| 代码解释 | `docs/code/BE-ISS064-T01.md` |

范围：① 目录骨架阶段使用独立 `SKELETON_CALL` 调用档案，超时 420 秒，避免 30B 冷加载被普通 JSON 调用超时误杀；② `ModelCallError` 上浮底层超时/连接失败等原因链，重试等待语义清晰；③ `POST /api/v1/projects/{project_id}/technical-outline/rebuild-model` 的项目负责人、公司管理员、平台管理员权限放开，编写人、只读成员与外公司账号仍拒绝；④ 前端重跑目录提示只能消费真实权限结果，不能只靠按钮禁用。

候选文件：`backend/bid-core/icg/infra/openai_model.py`、`backend/bid-core/icg/domain/technical_digest_outline.py`、`backend/bid-core/icg/domain/tender_orchestrator.py`、`backend/bid-core/icg/api/workflow.py`、`tests/backend/test_iss064_workflow_qc_rag_writing.py`；前端权限提示契约涉及 `frontend/web/src/project/outline-rebuild-core.ts` 与 `OutlineRebuildNotice.tsx`。

当前条件：工作区已有相关未提交实现改动，但本卡交付与真机冷加载复核未完成前不得视为验收通过。

实施步骤：

1. 核对 PR #59 后 main 基线与现有目录编排权限矩阵。
2. 实现/复核 `SKELETON_CALL`、错误链与重跑目录权限，保持涉密与本地模型门禁不削弱。
3. 运行聚焦后端测试与必要的 8710 冷加载验证。
4. 写 `docs/delivery/BE-ISS064-T01.md` 与 `docs/code/BE-ISS064-T01.md`，同步 Issue、看板、项目状态与索引。

可验证验收：

- [ ] `SKELETON_CALL.timeout_seconds == 420`，且骨架阶段实际使用该档案；`TREE_CALL` 不回流到较短超时。
- [ ] 注入底层 `RetryableModelError("timeout")` 时，`ModelCallError` 文案包含底层原因，`__cause__` 保留原异常。
- [ ] 项目负责人调用重跑目录不被 403；公司管理员、平台管理员按项目归属可用；编写人/只读 403，外公司账号 403 或 404。
- [ ] 无权限用户看不到或不能使用重跑入口；即使绕过前端直接调用 API 也被后端拒绝。
- [ ] 8710 或真实内网模型冷加载验证如实记录成功、失败与耗时；未执行时交付必须写明限制。
- [ ] 专属交付与代码说明存在，验证命令、结果和局限完整。

<a id="be-iss064-t02"></a>

## BE-ISS064-T02 · RAGFlow 检索全链调优与真机实证

| 字段 | 内容 |
|---|---|
| 状态 | in-review |
| 估算 | 8 小时（跨检索、入库与真机评测；必要时继续拆卡） |
| 关联 Issue | [ISSUE-064](../../issues/ISSUE-064.md) |
| 依赖 | [BE-ISS064-T01](ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t01)；真实 RAGFlow 与公司四库配置可用于门控实证 |
| PRD / 架构出处 | [ISSUE-064](../../issues/ISSUE-064.md) 背景 3；B5/B6 内网零外泄红线 |
| 完成时交付 | `docs/delivery/BE-ISS064-T02.md`；另需 `docs/testing/` RAGFlow 优化前后对比报告 |
| 代码解释 | `docs/code/BE-ISS064-T02.md` |

范围：① Query 降噪：新增/使用 `extract_search_keywords`，剔除「甲方、投标人、技术服务方案」等程序性套话，保留 IBM/AIX/Oracle/SLA/7×24 等高信号词，禁止招标原文整句和重复拼接进入 query；② TOC/目录块与标题碎片过滤，近似重复块去重；③ 外项目命中只做正分封顶式降权，不得产生负分；④ 运行时脱敏与外项目专名检测分层，原始片段影子只留内存、不落审计；⑤ 词面重叠重排，程序性套话降权；⑥ materials 检索 0.35 无命中时自适应降阈到 0.25，不把降阈冒充默认阈值变更；⑦ 历史与资料切块 profile 调整为 `hierarchy=2`、`chunk_token_cap=900`；⑧ tender 临时索引 TOC 过滤与词面重排；⑨ 入库前清理 Word 自动目录行；⑩ 真机对比 44.5% 碎片块基线与调优后命中质量。

候选文件：`backend/bid-core/icg/domain/technical_rag.py`、`technical_query_plan.py`、`knowledge_base.py`、`kb_preprocess.py`、`technical_tender_index.py`、`backend/bid-core/icg/infra/ragflow_client.py`、`backend/bid-core/icg/infra/ragflow_pipelines.py`、`tests/backend/test_technical_rag.py`、`tests/backend/test_iss064_workflow_qc_rag_writing.py`。

当前条件：工作区已有相关未提交实现改动；真机 RAGFlow 对比报告尚未登记，不能用假服务绿灯声称生产检索质量已达标。

实施步骤：

1. 核对现有四物理库、tenant `${company_id}::` 命名空间与 runtime desensitize 边界。
2. 实现/复核 Query、过滤、去重、降权、重排、阈值、profile 与 tender 索引调整。
3. 运行聚焦单测；真实 RAGFlow 测试必须受显式环境门控并记录网络/服务限制。
4. 登记优化前后对比报告、`docs/delivery/BE-ISS064-T02.md` 与 `docs/code/BE-ISS064-T02.md`。

可验证验收：

- [ ] 对「甲方要求投标人根据本项目涉及 IBM AIX Oracle SLA 7×24 提供技术服务方案」抽取的 terms 保留 IBM/AIX/Oracle/SLA/7×24，剔除甲方/投标人/技术服务方案；section query 不超过 60 字且不重复拼接。
- [ ] 典型 TOC 行与标题壳被识别过滤；短但有实质措施/证据内容的切片不被误删。
- [ ] 同库同内容近似重复块只保留高分/首条；不同数据集或不同内容不误并。
- [ ] 词面重叠重排能把含 IBM/AIX/巡检等关键词的实质块排在程序性套话块前；所有分数不为负。
- [ ] 含外项目专名的历史命中不被删除，但分数封顶在干净命中之后且保持正分；无干净命中时只轻度降权，不清零。
- [ ] 运行时脱敏后进入 Prompt/审计的内容不含原始外项目正文；审计最多记录专名清单与文档名，原始影子不落库。
- [ ] materials 首次按 0.35 检索，零命中时仅本次自适应重试 0.25；history 阈值不被误改。
- [ ] history 与 materials profile 为 `hierarchy=2`、`chunk_token_cap=900`；tender 临时索引过滤 TOC 并按 query 重排。
- [ ] 真机前后对比报告包含 44.5% 碎片块基线、调优后碎片/TOC 占比、有效命中率、零命中率、负例误召与限制；受阻时诚实记录 blocked，不得伪造。
- [ ] 专属交付、代码说明与测试报告存在，且明确内网零外泄边界未削弱。

<a id="be-iss064-t03"></a>

## BE-ISS064-T03 · 质量 8 条动态化与批量节重生成

| 字段 | 内容 |
|---|---|
| 状态 | in-review |
| 估算 | 6 小时 |
| 关联 Issue | [ISSUE-064](../../issues/ISSUE-064.md) |
| 依赖 | [BE-ISS064-T01](ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t01)；既有 `technical_verify` / constraint check 数据链 |
| PRD / 架构出处 | [ISSUE-064](../../issues/ISSUE-064.md) 背景 4；编辑锁定与检查拦截主路径 |
| 完成时交付 | `docs/delivery/BE-ISS064-T03.md` |
| 代码解释 | `docs/code/BE-ISS064-T03.md` |

范围：① `evaluate_quality` 输出动态质量 8 条：每条含 `status`、`checked`、`suggestion`、`affected_sections`，全量结果含覆盖统计（`total_count`、`covered_count`、`warning_count` 等）；② 使用 `outline_heading_markers` 以确认目录真实标题行作为节边界，正文内部编号小标题（如 `1.1.1`）不得被误截；③ `verify_warnings` 与套话、量化指标、项目结合、商务灌水检查联动，受影响小节带 `task_id`、目录号、标题、原因与 `rewrite_hint`；④ `GenerateRequest.sections` 支持勾选批量节重生成，只替换指定节并保留其他节正文与成功节内部小标题；⑤ OpenAPI 契约同步。

候选文件：`backend/bid-core/icg/domain/technical_quality.py`、`technical_volume.py`、`generation_orchestrator.py`、`workflow_schemas.py`、`backend/bid-core/icg/api/workflow.py`、`spec/openapi/demo-v1.json`、`tests/backend/test_iss064_workflow_qc_rag_writing.py`。

当前条件：工作区已有相关未提交实现改动；导出页前端消费属于 FE-ISS064-T06，不在本卡完成。

实施步骤：

1. 核对质量 8 条原静态口径、constraint check 与 verifier 输出结构。
2. 实现/复核动态命中结构、覆盖统计与目录边界保护。
3. 实现/复核 `sections` 批量节重生成全链路透传与契约。
4. 运行聚焦后端测试、OpenAPI `--check`，写交付与代码说明。

可验证验收：

- [ ] 对每个质量规则都能返回 `status`（passed/warning/pending 或实际约定值）、`checked`、`suggestion`、`affected_sections`；命中项含章节定位与改写提示。
- [ ] 结果包含覆盖统计；测试场景 8 条规则全部 checked 时 `total_count == covered_count == 8`，警示数与命中一致。
- [ ] `verify_warnings` 能联动到「结合客户实际 / 措施可落地 / 扣住项目核心」等相关规则，同一节重复命中需去重。
- [ ] 套话（如「完全满足、全力配合」）与评分点缺少量化指标能产生受影响小节和具体 rewrite hint。
- [ ] 正文内部 `1.1.1` 等成功节编号小标题不被当成目录边界截断；只有确认目录标题行能切分小节。
- [ ] `GenerateRequest.sections` 批量重生成只替换指定 task/section；未指定节正文和内部小标题完整保留，失败节不回滚已成功节。
- [ ] `python backend/bid-core/export_openapi.py --check` 通过或差异如实登记；RFC 7807 错误体不新增非冻结错误码。
- [ ] 专属交付与代码说明存在，验证命令、结果和局限完整。

<a id="be-iss064-t04"></a>

## BE-ISS064-T04 · 写作助手单节落库闭环

| 字段 | 内容 |
|---|---|
| 状态 | in-review |
| 估算 | 6 小时 |
| 关联 Issue | [ISSUE-064](../../issues/ISSUE-064.md) |
| 依赖 | [BE-ISS064-T03](ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t03)；既有编辑锁、章节版本与技术质检链 |
| PRD / 架构出处 | [ISSUE-064](../../issues/ISSUE-064.md) 背景 5；编辑锁定与版本冲突主路径 |
| 完成时交付 | `docs/delivery/BE-ISS064-T04.md` |
| 代码解释 | `docs/code/BE-ISS064-T04.md` |

范围：① 新增 `POST /api/v1/projects/{project_id}/technical-sections/apply`；② 支持 `replace_section`、`replace_selection`、`insert_at_cursor` 三种应用方式；③ 同一事务内校验章节编辑权、编辑锁/lease token、`base_revision` 与目录边界，失败不写半截正文；④ 写入生成版本快照/审计，`chapter_revision` 与 `project_revision` 单调递增；⑤ 自动重算并返回 `technical_quality`；⑥ 响应包含 `before_body` / `after_body` / 全章 `content`，支持前端一键撤销；⑦ 409 `VERSION_CONFLICT`、423 `EDIT_LOCKED`、404/422 边界符合统一错误体。

候选文件：`backend/bid-core/icg/api/selection_rewrite.py`、`backend/bid-core/icg/domain/technical_assistant.py`、`backend/bid-core/icg/domain/technical_volume.py`、`spec/openapi/demo-v1.json`、`tests/backend/test_iss064_workflow_qc_rag_writing.py`。

当前条件：工作区已有相关未提交实现改动；前端深度融合属于 FE-ISS064-T07，本卡只验收后端闭环和契约。

实施步骤：

1. 核对章节写权限、编辑锁、版本乐观锁和既有选区改写候选结构。
2. 实现/复核 apply 事务、三种写入模式、快照/审计与质检刷新。
3. 运行聚焦后端测试与 OpenAPI `--check`。
4. 写交付与代码说明，明确撤销只是再次写入 before_body 还是独立版本语义。

可验证验收：

- [ ] `replace_section` 只替换目录边界内本节正文，标题行与其他节不动，内部编号小标题不被误截。
- [ ] `replace_selection` 只在选中文本仍唯一/可定位时替换；选中文字已变化返回 409，不写正文。
- [ ] `insert_at_cursor` 按光标位置插入，光标越界/缺失按契约拒绝或落到明确位置，不静默错位。
- [ ] 同一事务内编辑权、锁与 `base_revision` 校验失败时无任何正文、版本或质检状态变化。
- [ ] 成功写入后 `chapter_revision` 至少递增 1 且不倒退；并发旧版本再写返回 409 `VERSION_CONFLICT`。
- [ ] 响应含 `before_body`、`after_body`、全章内容与刷新后的 `technical_quality`；用 before_body 再次写入可完成一键撤销并形成新版本。
- [ ] 编辑锁被他人持有返回 423；无写权限返回 403；错误体符合 `{code,message,details,traceId}`。
- [ ] 专属交付与代码说明存在，验证命令、结果和局限完整。

<a id="fe-iss064-t05"></a>

## FE-ISS064-T05 · 写标主流程重构与公司默认模型体验收口

| 字段 | 内容 |
|---|---|
| 状态 | in-review |
| 估算 | 5 小时 |
| 关联 Issue | [ISSUE-064](../../issues/ISSUE-064.md) |
| 依赖 | [BE-ISS064-T01](ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t01)、[BE-ISS064-T03](ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t03)、[BE-ISS064-T04](ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t04) |
| PRD / 架构出处 | [ISSUE-064](../../issues/ISSUE-064.md) 背景 6～7；Layout First 原则 |
| 完成时交付 | `docs/delivery/FE-ISS064-T05.md` |
| 代码解释 | `docs/code/FE-ISS064-T05.md` |

范围：① 项目页签顺序固定为 概览→招标文件→编辑台→覆盖视图→检查与导出→项目设置；② 招标文件页、编辑台、覆盖视图三处提供「下一步」主按钮引导，分别进入当前主流程下一环节，不用说明文字堆砌替代布局；③ 解析/生成/质检/导出状态变化时下一步可用性与目标真实一致，不死链、不跳回错误页；④ `/admin/rules` 公司默认模型体验核验收口：公司默认、任务路由跟随默认、项目显式绑定/继承来源的展示与操作口径一致；⑤ 保持 1280/1440 常见桌面视口布局不溢出。

候选文件：`frontend/web/src/app/`、`frontend/web/src/shell/`、`frontend/web/src/project/`、`frontend/web/src/editor/`、`frontend/web/src/admin/`、`frontend/web/tests/`、Playwright 巡检脚本。

当前条件：本卡为前端主流程重构；不能以现有静态页签或局部提示修补冒充完成，也不能把后端 in-review 当作前端已实现证据。

实施步骤：

1. 核对现有路由、项目页签、权限与 `/admin/rules` 模型继承展示。
2. 实现页签顺序、下一步主按钮与状态联动，遵循 Layout First。
3. 补前端单元测试与 Playwright 主路径场景。
4. 写交付与代码说明，记录未能覆盖的真实浏览器/真机限制。

可验证验收：

- [ ] 项目页签 DOM/视觉顺序严格为 概览→招标文件→编辑台→覆盖视图→检查与导出→项目设置，无旧顺序残留。
- [ ] 招标文件页「下一步」按解析/目录状态进入编辑台或覆盖视图中正确的下一步页面；目录失败时不把用户导向死路。
- [ ] 编辑台「下一步」进入覆盖视图质检台；覆盖视图「下一步」进入检查与导出，跳转 state/prefill 不丢失。
- [ ] 三处下一步均为明确主按钮，布局自然表达流程，不新增说明书式次级标签。
- [ ] `/admin/rules` 公司默认模型、任务路由「跟随公司默认」、项目绑定来源徽标/说明与后端 `bound/source` 契约一致；解绑后恢复跟随默认。
- [ ] 1280×720 与 1440×900 视口无横向溢出、按钮遮挡或页签换行错乱。
- [ ] 前端单测与 Playwright 场景覆盖页签顺序和下一步跳转；专属交付与代码说明存在。

<a id="fe-iss064-t06"></a>

## FE-ISS064-T06 · 覆盖视图内置质量 8 条质检台

| 字段 | 内容 |
|---|---|
| 状态 | in-review |
| 估算 | 6 小时 |
| 关联 Issue | [ISSUE-064](../../issues/ISSUE-064.md) |
| 依赖 | [BE-ISS064-T03](ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t03)、[FE-ISS064-T05](ISS064-WORKFLOW-QC-RAG-WRITING.md#fe-iss064-t05) |
| PRD / 架构出处 | [ISSUE-064](../../issues/ISSUE-064.md) 背景 4；ISSUE-061 覆盖视图质检台方向 |
| 完成时交付 | `docs/delivery/FE-ISS064-T06.md` |
| 代码解释 | `docs/code/FE-ISS064-T06.md` |

范围：① 覆盖视图内置动态质量 8 条质检台，展示覆盖数、通过/警示/pending 总览与各规则命中章节明细；② 每条命中展示目录号、标题、原因、改写提示；③ 「去编辑台调整」联动编辑台并 prefill 当前节/问题/改写提示；④ 支持单节重生成与勾选批量重生成，调用 `GenerateRequest.sections`；⑤ 重生成完成后自动刷新覆盖视图、质量结果与警示；⑥ 移除导出页写死的质量 8 条静态提示，避免双真相源；⑦ 保留导出阻断门禁，不用质检提醒替代 `RULES_INCOMPLETE` / `CHECK_BLOCKER_EXISTS`。

候选文件：`frontend/web/src/project/CoverageView.tsx` 及覆盖视图子组件/纯逻辑、`frontend/web/src/editor/`、`frontend/web/src/project/`、`frontend/web/tests/`、Playwright 巡检脚本。

当前条件：后端动态质量结构与批量重生成必须先按 BE-ISS064-T03 核对；本卡不得自行伪造静态质量数据。

实施步骤：

1. 核对覆盖视图现有章节聚合、警示消警/跳编辑闭环与导出阻断入口。
2. 接入动态质量 8 条数据与批量重生成契约，移除导出页静态提示。
3. 补前端单元测试和 Playwright 质检台场景。
4. 写交付与代码说明。

可验证验收：

- [ ] 质检台总览数字与后端 `total_count/covered_count/warning_count` 等字段一致，不在前端重新发明口径。
- [ ] 每条规则可展开命中章节明细；空命中、pending、warning 展示状态区分清楚。
- [ ] 命中项显示改写提示；点击「去编辑台调整」能定位对应节并 prefill 问题/提示。
- [ ] 单节重生成只请求当前节；勾选多节批量重生成请求体含对应 `sections`，按钮状态防重复提交。
- [ ] 重生成完成后自动刷新覆盖行、质量 8 条和警示，不要求用户手动刷新页面；失败保留原正文并显示可追踪错误。
- [ ] 导出页不再出现写死的质量 8 条提示；导出阻断仍由服务端门禁和检查页真实结果决定。
- [ ] 前端单测、Playwright 场景、专属交付与代码说明齐全。

<a id="fe-iss064-t07"></a>

## FE-ISS064-T07 · 写作助手深度融合与一键撤销

| 字段 | 内容 |
|---|---|
| 状态 | in-review |
| 估算 | 6 小时 |
| 关联 Issue | [ISSUE-064](../../issues/ISSUE-064.md) |
| 依赖 | [BE-ISS064-T04](ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t04)、[FE-ISS064-T05](ISS064-WORKFLOW-QC-RAG-WRITING.md#fe-iss064-t05)、[FE-ISS064-T06](ISS064-WORKFLOW-QC-RAG-WRITING.md#fe-iss064-t06) |
| PRD / 架构出处 | [ISSUE-064](../../issues/ISSUE-064.md) 背景 5；编辑锁、409 恢复与防编造追溯红线 |
| 完成时交付 | `docs/delivery/FE-ISS064-T07.md` |
| 代码解释 | `docs/code/FE-ISS064-T07.md` |

范围：① 写作助手自动绑定当前节：标题、招标要点、质检警示、当前正文与知识库引用状态进入上下文，不要求用户手工复制；② 提供替换全节、替换选区、光标插入三种应用方式；③ 应用前展示改前/改后对比预览，明确引用与数字预检/核验警示；④ 应用调用 BE-ISS064-T04 单节落库闭环，不直接改本地 TipTap 后绕过版本/锁；⑤ 成功后刷新正文、版本、质检警示，提供一键撤销；⑥ 409 时引导刷新/恢复，423 显示锁冲突，严禁静默覆盖他人正文。

候选文件：`frontend/web/src/editor/`、`frontend/web/src/project/`、`frontend/web/src/shared/`、`frontend/web/tests/`、Playwright 巡检脚本。

当前条件：后端 apply 契约必须先按 BE-ISS064-T04 核对；本卡不得用本地假写入或仅插入编辑器内容冒充落库。

实施步骤：

1. 核对现有写作助手问答/按节修改、选区改写与编辑锁状态流。
2. 实现当前节自动绑定、三种应用方式、对比预览、apply 调用与撤销。
3. 补前端单元测试与真实浏览器场景（含 409/423）。
4. 写交付与代码说明。

可验证验收：

- [ ] 打开写作助手时自动显示/使用当前节标题、挂载招标要点与质检警示；切节后上下文不串节。
- [ ] 替换全节、替换选区、光标插入三种方式分别生成符合后端语义的请求；替换选区必须带真实 selected_text，光标插入带 cursor_offset。
- [ ] 应用前有改前/改后对比预览，用户确认后才调用 apply；引用缺失、数字无依据或核验警示未消除时如实提示，不自动编造。
- [ ] 应用成功后正文来自服务端返回/刷新后的真相源，`chapter_revision` 更新，质检警示自动刷新，无目录重复渲染。
- [ ] 一键撤销使用 before_body 经同一 apply/版本链形成新版本，不直接本地回滚造成服务端/编辑器分裂。
- [ ] 409 时提示正文已更新并提供刷新后重新生成/恢复路径；423 时显示他人编辑锁，不覆盖。
- [ ] 窄屏/1280 视口助手可用，Layout First，无说明书式堆字；前端单测与 Playwright 场景、交付与代码说明齐全。

<a id="qa-iss064-t08"></a>

## QA-ISS064-T08 · ISSUE-064 端到端验收与真机实证

| 字段 | 内容 |
|---|---|
| 状态 | in-review |
| 估算 | 8 小时（含真机；网络/服务受限时如实延长或 blocked） |
| 关联 Issue | [ISSUE-064](../../issues/ISSUE-064.md) |
| 依赖 | [BE-ISS064-T01](ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t01)、[BE-ISS064-T02](ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t02)、[BE-ISS064-T03](ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t03)、[BE-ISS064-T04](ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t04)、[FE-ISS064-T05](ISS064-WORKFLOW-QC-RAG-WRITING.md#fe-iss064-t05)、[FE-ISS064-T06](ISS064-WORKFLOW-QC-RAG-WRITING.md#fe-iss064-t06)、[FE-ISS064-T07](ISS064-WORKFLOW-QC-RAG-WRITING.md#fe-iss064-t07) |
| PRD / 架构出处 | [ISSUE-064](../../issues/ISSUE-064.md) 验收条目；QA 独立签署规范 |
| 完成时交付 | `docs/delivery/QA-ISS064-T08.md` |
| 代码解释 | 若新增/修改测试代码则补 `docs/code/QA-ISS064-T08.md`；若仅执行验证则写明无业务代码变化及原因 |

范围：① 独立复跑前后端权威测试；② Playwright 主流程验收页签顺序、下一步跳转、质检台、批量重生成、写作助手应用与撤销；③ OpenAPI 契约零漂移、tsc、build、治理检查；④ 8710 重启后的真机验证；⑤ `docs/testing/` 登记 RAGFlow 优化前后对比报告；⑥ 输出 QA 签署表，明确是否建议 PM done，但 QA 不得自行标 done。

候选文件：`tests/backend/test_iss064_workflow_qc_rag_writing.py`、`tests/backend/test_technical_rag.py`、`frontend/web/tests/`、Playwright 配置与测试、`docs/testing/`、`spec/openapi/demo-v1.json`。

当前条件：本卡是独立质量门禁，不承担业务实现；发现实现缺口时只能如实记录并退回对应 BE/FE 卡，不得伪造绿灯。

实施步骤：

1. 复跑后端聚焦与相关回归：`python -m pytest tests/backend/test_iss064_workflow_qc_rag_writing.py tests/backend/test_technical_rag.py`（可按实际收窄/扩大并记录）。
2. 复跑前端权威单测 `pnpm --dir frontend/web test`，类型检查 `pnpm --dir frontend/web exec tsc -b --noEmit`，构建 `pnpm --dir frontend/web build`。
3. 执行 Playwright 主流程场景：页签顺序、三处下一步、覆盖视图质检台、单节/批量重生成、写作助手三种应用与撤销、409/锁冲突路径。
4. 执行 `python backend/bid-core/export_openapi.py --check` 与 `node scripts/check-project-governance.cjs`。
5. 重启 8710 后用真实 MySQL 3407、内网模型与真实 RAGFlow 验证主链路；显式门控真实测试，网络/服务受阻时保留诊断证据。
6. 登记 RAGFlow 优化前后对比报告、QA 签署报告、`docs/delivery/QA-ISS064-T08.md`；有测试代码变化时补 `docs/code/QA-ISS064-T08.md`。

可验证验收：

- [ ] 后端聚焦与相关回归结果逐条记录；失败不得改写为通过，跳过须说明门控和原因。
- [ ] 前端权威单测、tsc、build 结果逐条记录；若存在历史遗留失败，区分本 Issue 引入与既有问题。
- [ ] Playwright 至少覆盖：页签顺序；招标文件页/编辑台/覆盖视图下一步跳转；质检台命中明细与「去编辑台调整」prefill；单节重生成与勾选批量重生成；写作助手三种应用、撤销、409/锁冲突提示。
- [ ] `export_openapi.py --check` 零漂移或差异原因、责任卡与修复记录明确。
- [ ] `node scripts/check-project-governance.cjs` 输出如实记录；与本次无关的历史遗留违规不扩大改动。
- [ ] 8710 重启真机验证包含服务版本、登录角色、项目、目录重跑、检索、生成、质检、助手写入/撤销与导出链路；失败点有追踪号或日志摘要。
- [ ] RAGFlow 优化前后对比报告包含 44.5% 碎片块基线、调优后碎片/TOC 占比、有效命中、零命中、负例误召、materials 降阈效果与限制。
- [ ] QA 签署报告包含标准表格 `| 卡ID | 结论 | 证据 | 是否建议 PM done |`；QA 只建议，不自行标 done。
- [ ] 专属交付存在；若有测试代码变化，代码说明存在。

## 状态纪律

- 八张卡当前最高只能为 in-review。`done` 必须由 QA 签署证据、PD 产品验收核准、主 Agent 确认后向人类 PM 推荐，由人类 PM 最终设置。
- 每卡完成时必须交付 `docs/delivery/<TASK_ID>.md`；有代码变化必须同步 `docs/code/<TASK_ID>.md`。本登记文件不是交付证据替代品。
- 不得将静态演示、假服务测试、未提交工作区改动或本治理登记写成真实服务已经实现、验收通过或上线。
