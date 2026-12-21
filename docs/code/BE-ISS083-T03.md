为什么有这个文件：说明 BE-ISS083-T03 三笔提交的实际代码路径、调用顺序、状态流、关键判断与限制。

它解决什么问题：让复核者能核对状态机守卫、SSOT 回流、三分流、红线台聚合与前端切换是否按定稿设计落地，而不是只看文件名猜测行为。

# BE-ISS083-T03：代码解释

- 对应任务、Issue、交付文档：[BE-ISS083-T03](../tasks/ISS083-SYSTEM-CONVERGENCE.md#be-iss083-t03)、[ISSUE-083](../../issues/ISSUE-083.md)、[交付说明](../delivery/BE-ISS083-T03.md)
- 日期：2026-12-21；分支 `feat/iss-083-pr3-state-machine-ssot-and-redline-board`；基线 `origin/main @ 6098b1c`
- 实际代码路径：`backend/bid-core/icg/domain/`、`backend/bid-core/icg/api/chapter_loop.py`、`backend/bid-core/icg/api/selection_rewrite.py`、`frontend/web/src/`、`spec/openapi/demo-v1.json`、`tests/backend/`、`frontend/web/tests/unit/`、`frontend/web/e2e/iss064-workflow-qc.spec.ts`

## 改了什么以及为什么

### 1. 先收口 8 处已知 Review 尾项

这些改动不是新业务范围，而是上线前清零 PR-0/PR-1/PR-2 已识别欠账：

- `technical_volume.normalize_heading_line` 从粗暴删除所有 `*`/反引号，改为只剥离成对 Markdown/HTML 行内格式符；单星脚注和未闭合字面值保留，避免正文 `2 应急响应*` 被误判成目录标题。
- `kb_admin.update_document` 只用 PATCH 显式非空键覆写本地 `meta_fields`；未提交键保留原解析标签，显式空串仍表示删除。
- `technical_fact_sheet.is_scoring_row_text` 与 Evidence Gate SLA 基准语料不再把「首列序号 + 服务时限文本」误判为评分行。
- `check_orchestrator.release_key` 只在存在 `hit_key` 时扩展键构成，普通警告的既有放行记录不因重查失效。
- `commitment_ledger` 的决定复用绑定稳定来源条款、归一化承诺值与有效基准，避免同类同值承诺因废止重排串继承。
- Evidence Gate 企业资料视图复用 library 挂接资格规则；`reference_only` 与无协议合作方材料不能佐证本公司持证声明。
- 分级资质 token 保留等级，避免 `ITSS三级` 被拿去佐证 `ITSS一级`。

### 1A. PR #80 最终封板的 8 项 Review 修复

本轮封板不改变业务范围，只把 Devin Review 指出的真实口径缺口收紧：

1. `evidence_gate.certification_hits` 先把证书声明截回所在句号/分号/换行边界内；句内「我公司/本公司/投标人/我司」优先判定为本公司声明，合作方声明只在句内实体别名可核验时匹配对应合作方材料，禁止跨句借用主体。句内指名组织会阻断单合作方泛指回退；本公司完整工商名称只按登记持有人别名认定，材料正文偶然提到第三方不等于该第三方持证。
2. `redline_board` 改读 `technical_verifier.effective_verify_warnings`：任务级警示按根因进入三类红线台，跨节数值警示按事实键聚到 `numeric_conflict`；每项保留 `task_id` 与原警示原文。前端红线台复用既有 `verify-warnings/dismiss` 端点按 `(task_id, warning)` 精确消警，后端保留操作人与时间，覆盖行仍不复制任务级警示。
3. `technical_outline.workspace_fields` 构造红线台时传入与定稿/正式检查一致的 `enterprise_materials_view` 和 `check_releases`；Evidence Gate 命中按完整 `hit_key` 口径读取放行记录，已登记本公司材料或已放行命中不再重复列为红线。
4. `technical_volume._record_volume_loop` 把本次整卷约束检查中的 missing/conflict 转成卷级人工队列事实（不伪造段落行号）；只要仍有缺口，`stop_reason` 是 `NEED_HUMAN`，不得记 `ALL_RESOLVED`。
5. 整卷重生成继承旧人工问题时先按原段落键、再按唯一摘录在新正文重定位；`line_trusted=False`，旧行号绝不直接套到新正文。定位失败则 `paragraph_index=None`、`location_status=needs_review`，并保留原始行号、原段落键、原摘录、原 loop 与原检查/结果版本；重复重生成时原始定位依据不被覆盖，当前段落键失效且摘录不唯一时还会回退原始段落键。
6. `check_orchestrator.release_record_for` 只读兼容无 `hit_key` 普通警告的两种历史键格式（无空槽 canonical 与末尾空槽过渡格式）；带 `hit_key` 的门禁命中仍只允许完整身份严格匹配。
7. `technical_scope.is_mount_candidate` 统一排除 `scoring_volume ∈ {business, price}` 的评分行，自动挂载、未挂载池与确认校验共用同一判定；`build_response_tasks` 复用同一分流helper，只过滤非技术评分行，不把废标约束行误删；目录树内部挂载计数也不再给商务/价格评分行保留技术挂载名额。
8. 评分表解析、规则评分行转 `TechnicalClause`、机器行去重合并、定向模型兜底到 matrix 初始化全链路透传 `volume/scoring_volume` 与 `response_mode`；合并单元格继承的 `business` 不再被重置为 `technical`，显式合法的兜底 `response_mode` 在校验后仍保留。

### 2. 状态机统一前置守卫

新增 `backend/bid-core/icg/domain/workflow_guards.py`：

- `parse_confirmed(workflow)` 只读布尔；
- `require_parse_confirmed(workflow)` 在未确认解析时抛 409 `PARSE_NOT_CONFIRMED`；
- `plan_confirmed_effective(workflow)` 读时派生 `parse_confirmed and plan_confirmed`，不迁移存量数据。

接入点：

1. `technical_outline.confirm_directory`：技术目录确认；
2. `outline_plan.OutlinePlanService.confirm_outline_plan`：大纲计划确认服务；
3. `technical_volume.assert_ready`：技术整卷生成领域入口；
4. `generation_orchestrator.prepare_technical_stream`：流式生成预检，先检查解析确认，再检查技术大纲/目录状态，避免 409 被 `REQUIREMENT_NOT_READY` 掩盖。

### 3. 整卷循环记录与 `generated_unchecked`

`technical_volume.write_volume` 在整卷生成完成且非局部 `section/sections` 重生成时调用 `_record_volume_loop`：

- 不重新执行自动修正循环，也不改写正文；
- 已存在且未闭环的人工问题按原指纹带入新 loop，避免重新生成把问题伪装成已解决；
- 流式路径先在快照 workflow 试写，`_apply_technical_volume` 提交时用 `volume_loop_recorded` 标记在 live workflow 同事务补记。

`human_queue` 对「有正文但无 loop 记录」的存量章节构造只读 `generated_unchecked` 状态；该枚举同步进 `field_metadata.py`、OpenAPI schema 与前端 `ChapterLoopPage`。

### 4. 响应矩阵与响应类型 SSOT

`matrix.py`：

- `routing_state(row)` 是唯一派生：行 `status=confirmed` 且有 `volume_confirmed_at` 才为 `confirmed`；
- `routing_pending` 风险与 xlsx「分流确认」列都读该函数；
- 行确认接口在状态转为 confirmed 且已有分卷时同事务补写 `volume_confirmed_at`；
- 每行新增 `effective_response_type`、`response_type_source`、`routing_state`。

`technical_response_distill.py` 仍是响应类型 SSOT：

- 人工矩阵值优先；
- 任务落盘投影在正文哈希与账本版本一致时复用；
- 否则按最新正文现算但不回写任务。

三个刷新时机：

1. 整卷生成后：`write_volume` 调 `refresh_distilled_types`；
2. 写作助手单节写入后：`technical_assistant.apply_section` 调；
3. 人工编辑保存后：`domain.py` 保存版本路径调。

`metric_slots.memoized_sla_slots` 用节正文 sha256 摘要做 256 条有界 LRU 缓存；返回新 list，Slot 本体为 frozen dataclass，正文任一字节变化即换 key，只压降重复现算，不改变判定。

### 5. 评分行与废标项三分流

`scoring_table.py`：

- `price_formula_item` 用通用价格公式形态（基准价/报价/乘除/权重）识别报价得分公式；
- `scoring_volume` 输出 `technical|business|price`；
- `infer_response_mode` 预留 `narrative|evidentiary|hybrid`，读时推断，不破坏既有契约；
- `build_response_tasks` 只消费 technical 评分行，price 不进技术大纲。

`technical_digest.py`：

- `triage_rejection_item` 将废标/否决项分为 `tech_redline|business|qualification|format|unclassified`；
- `rejection_lines(..., technical_only=True)` 默认只返回 `tech_redline`；
- 技术大纲、助手上下文与红线台第一类只消费技术红线，商务保证金、资格证照、签字盖章格式项不再混入技术写作约束。

### 6. 三栏红线台与质量 8 条用户面退役

新增 `redline_board.build_redline_board(workflow, outline, content)`：

1. `technical_redline`：技术废标红线未实质响应、负偏离阻断与 Evidence Gate 阻断；
2. `numeric_conflict`：用 memoized SLA/频次/人数槽位按事实键跨章聚合冲突取值；
3. `manual_completion`：`[待人工补充]`、`[资质占位符]`、T2 待拍板承诺、空库提示。

聚合键是 `(category, root_cause_code, normalized_fact_key, section)`；空库事实按 dataset kind 去重；每组只暴露一个主动作：跳章节、打开商务拍板、打开资料库或打开检查台。

`technical_outline.workspace_fields` 把 `redline_board` 写入实际运行时工作区载荷；`coverage_rows` 只保留行级告警，`technical_quality` 保留字段但恒为 `null`。`technical_quality.evaluate_quality` 没有用户面调用，正文也不再插入「需要核对」质量标记。

### 7. 前端切换

- `CoverageQualityPanel.tsx` 改为三栏红线台，行内聚合组只显示根因、事实键、影响节、计数与单一处理动作；
- `CoverageView.tsx`/`coverage-qc.ts` 使用 `effective_response_type` 展示响应类型并标记 `manual/derived` 来源，统计、排序与负偏离计数同口径；
- `EditorPage.tsx` 与 `EditorAssistantPanel.tsx` 移除质量 8 条入口，保留节级 Evidence Gate 与写作助手；
- `ParseTab.tsx`/`TenderTab.tsx` 技术标也显式提供解析确认入口，确认后才能进入编辑台；
- `ChapterLoopPage.tsx` 展示 `generated_unchecked`；
- `shared/types.ts` 对新增枚举使用宽类型兜底，未知后端枚举不会让前端崩溃。

## 入口和调用顺序

### 状态机主路径

1. 上传/解析完成后，用户先确认条款、事实与遗漏扫描；
2. `POST /parse/confirm` 写入 `workflow.parse_confirmed=true`；
3. 技术目录确认（`/plan` 技术分支或大纲确认服务）先经过 `require_parse_confirmed`；
4. `plan_confirmed=true` 后，整卷生成入口再经 `assert_ready`/流式预检；
5. 任一顺序颠倒都返回 409 `PARSE_NOT_CONFIRMED`，不再以目录/生成错误掩盖状态机错误。

### 整卷生成与循环/回流

1. `write_volume` 生成各节正文并装配整卷；
2. 跨章去重、核验、约束检查与 Evidence Gate 结果写入 workflow；
3. `refresh_distilled_types(workflow, chapter.content)` 刷新响应类型投影；
4. 整卷场景 `_record_volume_loop` 登记 `technical_volume` loop；
5. 流式路径的 `_apply_technical_volume` 在 live workflow 事务中补记 loop 并提交快照字段。

### 覆盖视图红线台

1. 前端请求 `/workspace`；
2. `workspace_fields` 读取 outline、章节正文与 workflow；
3. `build_redline_board` 汇总技术红线、跨章数值冲突和人工补录/商务拍板；
4. 前端三栏渲染，动作按 `kind` 路由到编辑台、拍板抽屉、资料库或检查台。

## 数据与状态

- 不修改数据库 schema，不做批量迁移；新增字段均读时兼容缺省。
- `workflow` 内新增/消费的键包括 `response_tasks[].distilled_response_types`、`distilled_body_hash`、`distilled_ledger_version`、`technical_sidecars.rejection_items`、`technical_quality`（仅兼容清理）、`redline_board`（读时派生，不持久化）。
- 矩阵行新增字段是接口投影，不写回 requirement。
- memoized SLA 缓存是进程内临时态，非持久化真相源。
- OpenAPI 强类型契约新增工作区红线台、`plan_confirmed_effective`、`generated_unchecked` 与覆盖行响应类型字段；矩阵、评分、摘要端点仍沿用宽松 `additionalProperties`，因此 `routing_state`、`volume/response_mode`、`triage` 是运行时只增字段而非新增独立强类型 schema。`technical_quality` 字段保留一个版本但返回 `null`。

## 关键判断与异常

- 未确认解析：统一 409 `PARSE_NOT_CONFIRMED`。
- 行确认同事务补 `volume_confirmed_at`；若行无分卷则保持 pending，不虚构分卷确认。
- `release_key` 兼容普通警告旧键格式，仅 Evidence Gate 命中使用 `hit_key` 精细身份。
- 价格公式判 `price` 后不进技术 response task；技术/商务评分行按内容保留 narrative/evidentiary 推断。
- 红线台只读聚合，不放行、不改写正文、不自动拍板；所有处理仍回到既有权限和门禁。

## 验证与限制

验证细节见[PR-3 验证记录](../testing/iss083-pr3-state-machine-ssot-redline-board-2026-12-21.md)。本实现只在本地合成数据、假模型与 mock 下验证；未连接真实 RAGFlow、真实内网模型或生产 MySQL，未部署 `.17`/`.19`。

当前运行时用户面仍由 `/workspace` 承载大纲计划读模型；`GET /outline/plan` 是仓库中 frozen 且未实现的旧路由迁移草案，本卡未实施该路由迁移。这个边界已在交付说明显式登记。
