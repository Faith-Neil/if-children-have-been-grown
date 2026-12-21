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
