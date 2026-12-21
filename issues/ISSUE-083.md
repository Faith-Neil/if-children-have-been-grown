为什么有这个文件：登记真实服务类招标端到端回放暴露的 RAG 选库失配、编造与越权承诺、覆盖视图失真、状态机绕行等系统性缺陷，以及经仓库所有者拍板的四阶段收敛设计。

它解决什么问题：避免标杆方案注入为零、故障笔记抢占参考首位、无证据认证与法律措辞流入正文、451 行响应类型为空、未确认解析却能确认大纲继续破坏跨行业标书主链路。

# ISSUE-083：RAG 精准选库、四层写作约束、Evidence Gate 与覆盖视图收口

| 项目 | 内容 |
|---|---|
| Issue ID | ISSUE-083 |
| 类型 | change |
| 优先级 | P0 |
| 状态 | in-review |
| 登记日期 | 2026-12-18 |
| 最后更新日期 | 2026-12-21 |
| revision | spec-landing-section-boundary-r1 |
| 关联 Task | [BE-ISS083-T00](../docs/tasks/ISS083-SYSTEM-CONVERGENCE.md#be-iss083-t00)、[BE-ISS083-T01](../docs/tasks/ISS083-SYSTEM-CONVERGENCE.md#be-iss083-t01)、[BE-ISS083-T02](../docs/tasks/ISS083-SYSTEM-CONVERGENCE.md#be-iss083-t02)、[BE-ISS083-T03](../docs/tasks/ISS083-SYSTEM-CONVERGENCE.md#be-iss083-t03) |
| 关联 PR | PR #77（T00，已合入 main@e300397）；PR #78（T01，已合入 main@ed55119）；PR #79（T02，已合入 main@6098b1c）；PR #80（T03，open/in-review，分支 feat/iss-083-pr3-state-machine-ssot-and-redline-board） |
| 本地验收 | 通过（详见验证记录） |
| 合入 | T00/T01/T02 已分别经 PR #77/#78/#79 合入；T03 未合入 |
| 发布 | 未发布 |
| 设计真源 | [2026-12-18 ISSUE-083 架构与实施设计方案（定稿）](../docs/superpowers/specs/2026-12-18-iss083-architecture-design.md) |
| 交付说明 | [BE-ISS083-T00](../docs/delivery/BE-ISS083-T00.md)、[BE-ISS083-T01](../docs/delivery/BE-ISS083-T01.md)、[BE-ISS083-T02](../docs/delivery/BE-ISS083-T02.md)、[BE-ISS083-T03](../docs/delivery/BE-ISS083-T03.md) |
| 代码 / 流程解释 | [BE-ISS083-T00](../docs/code/BE-ISS083-T00.md)、[BE-ISS083-T01](../docs/code/BE-ISS083-T01.md)、[BE-ISS083-T02](../docs/code/BE-ISS083-T02.md)、[BE-ISS083-T03](../docs/code/BE-ISS083-T03.md) |
| 验证记录 | [PR-0 验证记录](../docs/testing/iss083-spec-landing-section-boundary-2026-12-18.md)、[PR-1 验证记录](../docs/testing/iss083-pr1-rag-routing-sanitization-2026-12-21.md)、[PR-2 验证记录](../docs/testing/iss083-pr2-fact-sheet-evidence-gate-2026-12-21.md)、[PR-3 验证记录](../docs/testing/iss083-pr3-state-machine-ssot-redline-board-2026-12-21.md) |

## 现象与证据（真实服务类招标端到端回放与只读审计）

外部只读核查（GitHub Issue #76，基线 `origin/main` = `760512e`）实证技术分册五类问题：

1. **RAG 选库失配（P0）**：标杆服务方案注入 0 块；故障短切片相似度均值 0.655 高于历史方案的 0.475，18 节里 9 节的首条参考是故障笔记；检索词混入资格条款；产品库、物料库为空时静默降级。
2. **文风与内容厚度（P0）**：机械前缀、自称混用、缺少"承诺 → 机制步骤 → 工具/台账/审批回退 → 交付物验收"四层写法，跨章重复。
3. **编造与越权承诺（P0）**：无证据的认证、案例数量、可用性百分比；延保句被写成"不可撤销 / 已纳入承诺函"；事实表把评分表行当成 SLA 基线。
4. **覆盖视图失真（P1）**：518 行里 510 行带告警，2272 条引用只有 63 条唯一；451 行响应类型为空；解析未确认却能确认大纲。
5. **质量核对 8 条定位错位（P1）**。

代码核查关键结论（设计文档 §0 E1～E10）：451 行响应类型为空的真因是 `technical_response_distill.py` 三处 `section_body()` 未传 `outline_heading_markers(outline)`，正文以编号子标题开头时整节被截成 0 字（快照复算 18 节中 16 节为 0 字，传标记后全部非空）；告警放大来自后端任务级告警按行复制 + 前端按 `task_id` 回填双处；事实表污染来自模型 `payload["sla"]` 未经评分行过滤直接取值；`confirm_directory` 与 `confirm_outline_plan` 两条确认路径不检查 `parse_confirmed`。

## 拍板决策（2026-12-18，仓库所有者）

1. 拆分顺序固定：PR-0（方案落盘 + 切节修复）→ PR-1（RAG）与 PR-2（事实表/约束/门禁）→ PR-3（状态机/回流/三分流/红线台）；全部合入 main 后统一发版 `.17`。
2. Evidence Gate 按分层阻断执行（内部评审稿 / 正式递交稿两级）。
3. 批准新增拍板接口 `POST /api/v1/projects/{project_id}/commitments/{entry_id}/decision` 与错误码 `EVIDENCE_GATE_BLOCKED`、`COMMITMENT_DECISION_REQUIRED`（PR-2 落地时同步后端错误码表、OpenAPI 与前端 `codes.ts`）。
4. 质量核对 8 条用户面在 PR-3 下线（须待 PR-2 Evidence Gate 合并后），检测函数下沉 L3 复用。

5 条边界修正（防误杀运维标识符、监控阈值百分比放行、导出阻断分层、跨章去重防误删、标签回填闭环与状态机测试适配）原文见[设计文档拍板决策节](../docs/superpowers/specs/2026-12-18-iss083-architecture-design.md)，并写死进对应任务卡验收条件。

## 影响与分流

- 影响范围：后端 RAG 检索/消费、写作 Prompt 与自愈、事实表与承诺账本、Evidence Gate、工作流状态机、覆盖视图与矩阵、知识库管理；前端覆盖视图/写作评审/拍板抽屉（PR-1～PR-3）。
- 本次处理范围（PR-0）：方案定稿落盘 + 切节修复（S5）+ 治理同步；不涉及 PR-1/2/3 业务代码。
- 本次处理范围（PR-1，已经 PR #78 合入）：Taxonomy 数据驱动、四维标签与空库显式状态、query 净化、章节路由 + 库内分位归一 + 预算配比、消费层事实记号净化、API/前端同步。
- 本次处理范围（PR-2，已经 PR #79 合入）：事实表纠偏、四层写作约束、Evidence Gate、承诺分级拍板与跨章去重。
- 本次处理范围（PR-3，in-review）：状态机守卫、SSOT 回流、上游三分流、红线台与质量 8 条用户面退役。
- 依赖与阻塞解除条件：PR-1/PR-2 已合入；PR-3 待 PR CI、QA/PD 与 PM 复核。

## 最高设计红线

1. 100% 跨行业通用，严禁真实客户/项目专名、行业分支硬编码进代码；规则全部走 taxonomy 数据文件。
2. 不改 `ragflow_client.py` 连接/鉴权/请求方式，`${company_id}::` 租户前缀与本标临时库隔离不变。
3. 接口只增不删一个版本，OpenAPI 零漂移；workflow JSON 读时补默认，不做批量迁移。
4. 严禁触碰或部署 `192.168.35.17` / `192.168.35.19`；全部 PR 合入 main 后统一发版 `.17`。
5. 逐文件暂存；Issue 与任务卡最高 `in-review`；不动 ISSUE-073～082 状态；不提交 `.audit/`、`nul`、`probe_state.json`、`frontend/web/test-results/`。
6. 系统永不自动产出 `deviate`。

## 实施任务与互链

| Task ID | 输入与目标 | 涉及路径 | 验收 | 当前状态 |
|---|---|---|---|---|
| [BE-ISS083-T00](../docs/tasks/ISS083-SYSTEM-CONVERGENCE.md#be-iss083-t00) | PR-0 方案落盘与切节修复（S5） | 设计文档、Issue/任务卡/治理同步、`technical_volume.py`、`technical_response_distill.py`、`technical_outline.py`（单轨清查登记的同类第四处）、`tests/backend/test_iss083_section_boundary.py` | AC-01～AC-08 | in-review |
| [BE-ISS083-T01](../docs/tasks/ISS083-SYSTEM-CONVERGENCE.md#be-iss083-t01) | PR-1 RAG 精准选库、四维标签、章节路由与净化 | `technical_rag.py`、`technical_query_plan.py`、`technical_rag_consume.py`、taxonomy 三文件、回填脚本；前端知识库管理页 | 设计 §8.2 + 边界修正 1/5 | in-review |
| [BE-ISS083-T02](../docs/tasks/ISS083-SYSTEM-CONVERGENCE.md#be-iss083-t02) | PR-2 事实表纠偏、四层写作约束、Evidence Gate、承诺分级与跨章去重 | `technical_fact_sheet.py`、`evidence_gate.py`（新）、`section_selfheal.py`（新）、`commitment_ledger.py`、拍板路由；前端拍板抽屉 | 设计 §8.3 + 边界修正 1/2/3/4 | in-review |
| [BE-ISS083-T03](../docs/tasks/ISS083-SYSTEM-CONVERGENCE.md#be-iss083-t03) | PR-3 状态机、SSOT 回流、上游三分流、红线台与下线质量 8 条用户面 | `workflow_guards.py`（新）、`redline_board.py`（新）、`matrix.py`、`scoring_table.py`、`technical_digest.py`；前端覆盖视图 | 设计 §8.4 + 边界修正 5 | in-review |

## 验收条目（BE-ISS083-T00 / PR-0）

| 编号 | 可检查的完成条件 | 结果与证据 |
|---|---|---|
| AC-01 | 定稿设计文档落盘 `docs/superpowers/specs/`，严格保留原稿全部 8 节架构、SSOT 表、16 项减法清单与验收标准，4 项拍板决定与 5 条边界修正完整合入 | 通过；`docs/superpowers/specs/2026-12-18-iss083-architecture-design.md`（557 行），拍板决策节逐字记录修正原文 |
| AC-02 | Issue、任务卡、看板、项目进度、文档索引、交付/代码/验证文档同步；治理检查 exit 0、零死链 | 通过；见验证记录门禁实跑 |
| AC-03 | `technical_volume.py` 新增薄封装 `section_body_for(content, outline, heading)`，内部统一传入 `outline_heading_markers(outline)` | 通过；实现见代码说明 |
| AC-04 | `technical_response_distill.py` 三处（`distill_response_types`/`refresh_distilled_types`/`coverage_response_type`）统一改调 `section_body_for`；`response_trace.py:103` 经核查已传 markers 无需改动并补回归锁定 | 通过；grep 单轨证据见验证记录 |
| AC-05 | `tests/backend/test_iss083_section_boundary.py` 落盘：补丁 6 条合成测试 + 1 条 response_trace 追踪回归，真实依赖环境全部通过 | 通过；9 例全绿（补丁 6 + 封装一致性 1 + 目录重排保留 1 + 追踪回归 1），见验证记录 |
| AC-06 | ISS076/080/082 蒸馏/覆盖受影响回归套件 0 failed | 通过；见验证记录 |
| AC-07 | `export_openapi.py --check` exit 0（契约零漂移）；未改前端代码、未改 RAGFlow 连接与租户隔离 | 通过；见验证记录 |
| AC-08 | 除切节修复（S5）外无 PR-1/2/3 业务代码提前落地 | 通过；diff 审查仅含文档与切节修复三个生产文件加测试文件 |

## 后续

PR-0/PR-1/PR-2 已分别经 PR #77/#78/#79 合入 main。PR-3 已创建为 PR #80 并追加最终封板提交，最高 in-review；待 PR CI、QA 签署、PD 产品验收与 PM 确认。全部合入 main 后统一发版 `.17`。
