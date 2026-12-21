为什么有这个文件：说明 BE-ISS083-T02（PR-2）后端与前端代码的结构、数据流与关键判定位置，供复核与后续 PR-3 复用。

它解决什么问题：把事实来源、周期角色、写作约束、自愈、门禁、承诺分级与跨章去重的实现锚点集中登记，避免复审时逐文件盲查。

# BE-ISS083-T02 代码说明

## 事实表源头纠偏（`domain/technical_fact_sheet.py`）

- `fact_value`/`fact_source`/`fact_object`：结构化条目 `{value, source_kind, source_ref, period_type}`；旧字符串读时包装为 `source_kind="legacy"`。
- `is_scoring_row_text`：管道行拆单元格，任一单元格 `scoring_table.parse_score` 命中即判评分行；命中行只进 `scoring_row` 审计、不参与事实取值。
- SLA 取值顺序：`metric_slots.sla_slots` → 冻结 `commitment_ledger` → 人工条目 → 模型候选（须过评分行过滤且在招标原文有 ≥8 字连续匹配）。
- `classify_period_role`：按语境打 `service_period`/`warranty_period`/`warranty_extension`/`plan_deadline`/`delivery_deadline`，支持中文数词。
- `update_global_fact_sheet`/`prompt_fact_sheet_json` 同步结构化读写。

## 周期角色比对（`domain/technical_verifier.py`）

- `_period_fact_conflicts` 只比对同 `period_type` 角色的值；延保与预案期限不再与服务期误报冲突。
- 编造类判定统一改为消费 `evidence_gate` 结果（单轨），本文件不再保留第二套硬判定。

## 写作约束（`domain/technical_section_prompt.py`）

- `SECTION_SYSTEM_V2`：自称 `{bidder_self_name}`、禁机械应答前缀、承诺 → 机制步骤 → 工具/台账/审批回退 → 交付物验收口径四层写法、零负偏离、禁越权法律措辞、无源不写百分比/认证/案例数。
- `_compact_fact_lines` 丢弃 `scoring_row` 来源；评分细则单列，分值不作为事实值注入「全局项目事实」。
- `_commitment_lines` 按 tier 渲染：T0/T1 正常输出、T2 输出「待商务确认」提示、T3 不输出。
- 企业资料块追加公司可写产品清单；为空时显式渲染人工补充提示。

## L3 自愈（`domain/section_selfheal.py`，新增）

- `heal_section_body(text, workflow=...)` 返回 `(正文, report)`，在 `technical_volume.py` 模型输出后、规范化前调用。
- 保护区间：`[标:…]` 引文、引号内原文、合同条款引用（`合同/承诺函/招标文件 … 条款/附件/约定/引用`）。
- 自称统一：`我方/本方/本公司/乙方` → `bidder_self_name`（默认「我公司」，读 `export_settings`）。
- 机械前缀：句首/行首「我方应答：完全响应」「响应：满足」等删除。
- 表格长占位单元格收敛为 `[待人工补充]`；伪标题（句体式编号行）降级补句号。
- 红线：不删除全大写英文标识符/`sql\w+`；跨产品记号净化仅在 RAG 消费层。

## Evidence Gate（`domain/evidence_gate.py`，新增）

- `run_evidence_gate(workflow, content, mode="heal"|"block")`：三证据源——招标原文页、冻结账本+事实表、企业登记档案（证书库/产品库元数据/人员/案例）。
- `taxonomy/legal_terms.json` 驱动法律措辞词表；`[标:]` 引文与合同引用语境放行。
- 百分比仅校验承诺性/战绩性语境；监控阈值上下文（CPU/内存/磁盘/连接池/表空间/队列/阈值/告警/预警）放行。
- `mode="heal"` 结果落 `task.evidence_gate`；`mode="block"` 由 `check_orchestrator.run_check` 与 `volume_finalize.check_volume_blockers` 调用。
- 导出分层：`internal_review` 仅硬阻断 T3 法律措辞与 SLA 负偏离（资质占位/T2 待拍板带提示放行）；`submission` 全量阻断，逐条 `release_key` 放行留审计；阻断以 `EVIDENCE_GATE_BLOCKED` 抛出并携带节号/片段/类别/缺失证据源。

## 承诺分级（`domain/commitment_ledger.py`）

- 条目 `tier`：`T0` 招标强制（redline 或 comply/missing_evidence 且无人工值）、`T1` 已登记可承诺（默认/有人工值）、`T2` 超招标增值待商务拍板、`T3` 法律/资金承诺。
- `apply_decision(wf, key, action, note, user, now)`：`approve|reject`；写 `approved_by`/`approved_at`；T2 approve 转 T1；T3 抛 `COMMITMENT_DECISION_REQUIRED`；账本 `version+1`。
- 路由 `POST /api/v1/projects/{project_id}/commitments/{entry_id}/decision`（`api/workflow.py`），角色限项目负责人/商务/公司管理；请求体 `CommitmentDecisionRequest`（`workflow_schemas.py`）。

## 跨章去重（`domain/cross_dedupe.py`，新增）

- `dedupe_cross_sections(content, outline, workflow=...)`：段落级 5-gram SimHash，阈值 `SIMILARITY_THRESHOLD=0.78`、`MIN_PARAGRAPH_CHARS=120`。
- 保护：Markdown 表格行、产品词表命中段、评分点段一律不替换；数值密集段（≥2 个数值表述）交 `metric_slots.compare`。
- 归属：蓝图 `owned_themes` 命中最高者保留；无信号时按目录顺序先出现者保留，其余替换为「相关机制见 X.Y 节」，审计记 `from_section`/`to_section`/`fingerprint`/`similarity`/`replacement`。

## 前端

- `shared/types.ts`：承诺条目 `tier`/`approved_by`/`approved_at`、`CommitmentDecisionRequest`、节级 `evidence_gate` 工作区类型。
- `shared/codes.ts`：`EVIDENCE_GATE_BLOCKED`、`COMMITMENT_DECISION_REQUIRED`。
- `editor/CommitmentDrawer.tsx`：拍板抽屉（approve/reject + note）。
- `editor/EditorPage.tsx`：节级 Evidence Gate 状态聚合展示与抽屉挂载。
