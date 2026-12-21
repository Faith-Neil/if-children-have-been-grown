为什么有这个文件：记录 BE-ISS083-T02（PR-2 事实表纠偏、四层写作约束、Evidence Gate、承诺分级与跨章去重）的实际交付、验收证据、项目进度与同步记录。

它解决什么问题：避免事实表来源失真、越权承诺与法律措辞、章节复述稀释篇幅缺少可追溯交付闭环，防止 PR-3 红线台与状态机收敛建立在无检测能力的空窗上。

# BE-ISS083-T02 交付说明

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS083-T02 |
| 代码解释 | [BE-ISS083-T02](../code/BE-ISS083-T02.md) |
| 验收 | 定稿 §4.2～§4.4、§5 全部落地；新增 6 套 36 例合成测试全绿、全套后端回归 0 failed、smoke/OpenAPI/前端/治理门禁实跑；详见[验证记录](../testing/iss083-pr2-fact-sheet-evidence-gate-2026-12-21.md) |
| 项目进度 | PR-2 本地实现与验证完成，最高 in-review；T03 保持 planned；建议 PM 暂不定 done，待 QA/PD/CI 复核 |
<!-- task-delivery:end -->

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS083-T02 |
| 状态 | in-review |
| 关联 Issue | [ISSUE-083](../../issues/ISSUE-083.md) |
| 实际修改 | 事实表结构化来源与评分行过滤、period_type 语义角色、L1/L2 写作约束升级、L3 自愈、Evidence Gate 单轨下沉、承诺分级 T0～T3 与拍板接口、跨章去重、前端拍板抽屉与节级 Gate 展示、错误码/OpenAPI 契约同步 |
| 验收证据 | `tests/backend/test_iss083_*.py` 6 套 36 例全绿；全套后端回归 0 failed；`export_openapi.py --check`、`pnpm test/lint`、`smoke_t06.py`、治理检查 exit 0；详见验证记录 |
| 项目进度 | 本地实现与验证完成，最高 in-review；待 PR CI 与人工复核 |
| 代码解释 | [BE-ISS083-T02](../code/BE-ISS083-T02.md) |
| 验证记录 | [ISSUE-083 PR-2 验证记录](../testing/iss083-pr2-fact-sheet-evidence-gate-2026-12-21.md) |

## 关联与状态

- 日期：2026-12-21；里程碑：ISSUE-083 四阶段收敛 PR-2；任务卡：[ISS083-SYSTEM-CONVERGENCE](../tasks/ISS083-SYSTEM-CONVERGENCE.md#be-iss083-t02)
- 分支 `feat/iss-083-pr2-fact-sheet-writing-constraints-and-evidence-gate`，基线 `origin/main @ ed55119`（PR #78 合入后）
- 本地验收状态：通过；合入/发布状态：未合入、未发布

## 编码前置影响面核查（任务卡验收条件 6）

- `domain/compliance_rules.py` R32 校验的是「投标有效期承诺」语境下招标强制要求方向（缺承诺算偏离）；Evidence Gate T3 拦截的是技术分册正文里的越权法律措辞（模型自行承诺「不可撤销/连带责任」等），且 `[标:]` 招标原文引用放行。两者对象与方向不同，不重复拦截、不冲突。
- `domain/chapter_generation.py`：分章正文落盘统一走 `technical_volume._draft_one` → 自愈 → 规范化链路；自愈挂载点选在模型输出后、最终规范化前，不旁路既有落盘通道。

## 完成内容与变更文件

**事实表源头纠偏与周期语义（§5.1，S6/S12）**：

1. `domain/technical_fact_sheet.py`：事实条目升级为结构化对象 `{value, source_kind, source_ref, period_type}`，读时兼容旧字符串（包装为 `source_kind="legacy"`，不做批量库迁移）；新增 `is_scoring_row_text`（管道行含分值单元格即判评分行），评分行记 `scoring_row` 审计、绝不进入事实取值；SLA 严格按 `metric_slots.sla_slots` → 冻结账本 → 人工 → 原文可溯源 ≥8 字模型候选顺序取值；`classify_period_role` 区分 `service_period`/`warranty_period`/`warranty_extension`/`plan_deadline`/`delivery_deadline`（含中文数词）。
2. `domain/technical_fact_prefill.py`：`extract_service_profile` 为时间句打 `period_type`，中文数词时间句同样收录。
3. `domain/technical_verifier.py`：`_period_fact_conflicts` 仅同角色比对——延保/预案期限与服务期不再误报冲突；编造类判定统一下沉消费 `evidence_gate` 结果，无双轨。
4. `taxonomy/industry_lexicon.json` + `domain/industry_profile.py`：IT 运维通用短语（备件库存/工单/调度/巡检等）归 `generic_it`，`foreign_domain_terms` 短语优先匹配，消除「库存」按单字误报。

**L1/L2 写作约束（§4.2/§4.3）**：

5. `technical_section_prompt.py`：`SECTION_SYSTEM_V2` 统一自称 `{bidder_self_name}`（公司配置，默认「我公司」）、禁机械应答前缀、四层写法（承诺 → 机制步骤 → 工具/台账/审批回退 → 交付物验收口径）、零负偏离、禁越权法律措辞、无源不写可用性百分比/认证/案例数；`_compact_fact_lines` 丢弃 `scoring_row` 来源；评分细则单列不裸露分值；`_commitment_lines` 仅输出 T0/T1，T2 输出「待商务确认」、T3 不输出；企业资料块渲染公司可写产品清单，为空时显式提示待人工补充。

**L3 写后自愈（§4.4 + 边界修正 #1）**：

6. `domain/section_selfheal.py`（新增）：自称统一（`[标:…]` 引文/引号内原文/合同条款引用保护区间不改写）、去机械应答前缀、表格长占位符单元格收敛、伪标题降级补句号；正文层严禁一刀切删除全大写英文标识符或 `sql\w+`；`technical_volume.py` 在模型输出后、规范化前调用。

**Evidence Gate 与单轨下沉（§5.2，S13）**：

7. `taxonomy/legal_terms.json`（新增）+ `domain/evidence_gate.py`（新增）：接入三证据源（招标原文页 + 冻结账本/事实表 + 企业登记档案含证书库/产品库元数据）；`mode="heal"` 写后自愈结果落 `task.evidence_gate`，`mode="block"` 接入 `check_orchestrator.run_check` 与 `volume_finalize.check_volume_blockers`；内部评审稿仅硬阻断 T3 越权法律措辞与 SLA 负偏离，正式递交稿全量阻断；复用 `check_orchestrator.release_key` 逐条放行并留审计；新错误码 `EVIDENCE_GATE_BLOCKED`/`COMMITMENT_DECISION_REQUIRED` 已登记 `frozen_error_codes.py`、`errors.py`（409）与前端 `codes.ts`。
8. 边界修正 #2：百分比校验仅限承诺性/战绩性语境，CPU/内存/磁盘/连接池/表空间/队列/阈值/告警/预警等监控上下文明确放行。

**承诺分级与拍板接口（§5.3，§7）**：

9. `domain/commitment_ledger.py`：条目 `tier`（T0|T1|T2|T3，读时缺省 T1）；`apply_decision` 支持 approve|reject + note、写入 `approved_by`/`approved_at`、账本版本 +1 触发重算；T2 批准转 T1，T3 禁止在线拍板（`COMMITMENT_DECISION_REQUIRED`）；`POST /api/v1/projects/{project_id}/commitments/{entry_id}/decision` 仅项目负责人/商务/公司管理角色可调。

**跨章去重（§5.4 + 边界修正 #4）**：

10. `domain/cross_dedupe.py`（新增）：段落 5-gram SimHash 相似度 ≥0.78 且 ≥120 字才判重；Markdown 表格/独立产品名/专属评分点段一律不替换；归属节（蓝图 owned_themes 命中最高）保留原段，非归属节替换为「相关机制见 X.Y 节」并记审计；数值密集段（≥2 个数值型表述）不去重，交 `metric_slots.compare`。

**前端（§7）**：

11. `frontend/web/src/shared/types.ts`、`codes.ts`、`editor/CommitmentDrawer.tsx`（新增拍板抽屉）、`editor/EditorPage.tsx`（节级 Evidence Gate 状态展示与承诺抽屉挂载）；`spec/openapi/demo-v1.json` 重新导出，`--check` exit 0。

**测试**：新增 `test_iss083_fact_source.py`（评分行不进事实表、SLA 优先 sla_slots）、`test_iss083_period_type.py`（延保/预案不冲突、备件库存不误报）、`test_iss083_evidence_gate.py`（三证据源、监控阈值放行、两级导出阻断差异、审计放行、无双轨）、`test_iss083_commitment_tier.py`（T0～T3、拍板转 T1 与版本+1、T3 阻断、权限）、`test_iss083_selfheal.py`（自称统一保护引文、去机械前缀、工程标识符保留）、`test_iss083_cross_dedupe.py`（阈值/长度门、保护段、数值冲突分流、审计），合计 36 例。

## 验收结果

逐项见[验证记录](../testing/iss083-pr2-fact-sheet-evidence-gate-2026-12-21.md)；摘要：

- §5.1 事实表来源纠偏 + period_type：通过（评分行仅审计、SLA 按序取值、同角色比对）。
- §4.2/§4.3 L1/L2 约束：通过（自称口径/四层写法/账本分级渲染/产品清单人工提示）。
- §4.4 + 边界修正 #1 L3 自愈：通过（保护区间不改写、工程标识符保留用例落盘）。
- §5.2 + 边界修正 #2/#3 Evidence Gate：通过（三证据源、监控阈值放行、评审稿/递交稿分层阻断、release_key 审计放行、verifier 单轨消费）。
- §5.3 承诺分级与拍板：通过（T0～T3、T2→T1、版本+1、T3 不可在线拍板、角色门禁）。
- §5.4 + 边界修正 #4 跨章去重：通过（≥0.78 & ≥120 字、保护表格/产品名/评分点、数值段交 metric_slots、审计日志）。
- 红线核查：通过（RAG 检索链路与 PR-3 范围未动；`technical_verifier` 无第二套编造判定；无硬编码客户/行业/品牌分支）。

## 项目进度

- 本卡（PR-2）完成本地实现与验证；BE-ISS083-T03（PR-3）保持 planned，依赖本卡合入。
- PR-0/PR-1 已分别经 PR #77、PR #78 合入 main（基线 `ed55119`）。

## 文档与 Issue 同步

| 对象 | 更新或无影响的理由 |
|---|---|
| PRD | 无影响：本卡为生成质量与门禁内部机制，不改 PRD 范围、页面或验收口径 |
| ROADMAP | 无影响：四阶段拆分属 ISSUE-083 内部实施顺序，不改里程碑出口与统一发版 `.17` 拍板 |
| ARCHITECTURE | 有影响：新增 `evidence_gate.py`/`section_selfheal.py`/`cross_dedupe.py` 三个 domain 模块与 `taxonomy/legal_terms.json`；模块边界不变，定稿设计文档仍为准绳 |
| Issue 看板/详情 | ISSUE-083 保持 in-review；T02 行状态与交付/代码/验证链接已同步 |
| TASK_BOARD / PROJECT_STATUS | 已同步：T02 in-review，T03 planned |
| DOCUMENT_INDEX | 已登记 D-1290～D-1292 |

## 风险与后续

- 存量事实条目按 `legacy` 包装兼容读取，无批量迁移；新写入一律结构化。
- T3 条目禁止在线拍板，须按招标文件与法务流程离线确认；内部评审稿对 `[待商务确认]`/资质占位允许带提示导出。
- 真实 RAGFlow/内网模型连通性测试受环境变量门控，本卡全部为合成数据与 mock；未连接、未部署 `.17`/`.19`。
- 本卡最高 in-review，不建议 PM 标 done；待 QA 签署、PD 产品验收与 CI 复核。
