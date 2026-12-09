为什么有这个文件：登记 PR #69 合入后只读取证发现的抽取韧性、通用评分表解析、SLA 识别、自动挂载与残片门禁缺陷，并跟踪两笔干净提交的根治过程。

它解决什么问题：避免把 token 截断、静默解析失败、合同块编造评分、降质状态脱节、单一来源假门禁、服务窗口误判、单遍挂载顺序依赖和短碎片误放行继续分散成不可追踪的样本补丁。

# ISSUE-077：抽取韧性、跨形态通用评分解析与重解析状态一致性根治

| 项目 | 内容 |
|---|---|
| Issue ID | ISSUE-077 |
| 类型 | bug |
| 优先级 | P0 |
| 状态 | in-review |
| 登记日期 | 2026-12-09 |
| 最后更新日期 | 2026-12-09 |
| revision | extract-resilience-generic-scoring-r3 |
| 关联 Task | [BE-ISS077-T01](../docs/tasks/ISS077-EXTRACT-RESILIENCE-GENERIC-SCORING.md#be-iss077-t01)、[BE-ISS077-T02](../docs/tasks/ISS077-EXTRACT-RESILIENCE-GENERIC-SCORING.md#be-iss077-t02) |
| 关联 PR | [PR #70](https://github.com/Faith-Neil/if-children-have-been-grown/pull/70)（未合并；分支 `feat/iss-077-extract-resilience-generic-scoring`） |
| 本地验收 | 已执行；按两张任务卡分别执行新增单测、受影响存量套件、冒烟、OpenAPI 与治理门禁 |
| 合入 | 未合入 |
| 发布 | 未发布 |
| 交付说明 | [BE-ISS077-T01](../docs/delivery/BE-ISS077-T01.md)、[BE-ISS077-T02](../docs/delivery/BE-ISS077-T02.md) |
| 代码 / 流程解释 | [BE-ISS077-T01](../docs/code/BE-ISS077-T01.md)、[BE-ISS077-T02](../docs/code/BE-ISS077-T02.md) |
| 验证记录 | [ISSUE-077 验证记录](../docs/testing/iss077-extract-resilience-generic-scoring-2026-12-09.md) |

## 现象与证据

PR #69 合入后的只读取证发现以下共性缺陷仍存在，且均不依赖任何单一行业样本：

1. **主抽取输出预算与截断黑盒（P0）**：`EXTRACT_CALL.max_tokens=1200` 对多需求、多评分、多废标的真实块不足；`quote` 若复制整段 `criteria` 会进一步挤占输出预算。JSON 尾部截断或解析失败时缺少 `finish_reason`、token 用量、逐块失败原因与可挽救对象审计，出现 `attempted=true, accepted=0, rejected=0, error=""` 的静默黑盒。
2. **主抽取防编造门禁不足（P0）**：合同或通用条款块中的模型幻觉 `scoring` 项可能绕过原文分值核验进入矩阵；调大输出预算前必须先收紧该门禁。
3. **降质与重解析状态不一致（P0）**：低覆盖率、截断降质或 `scoring_extract_missing=true` 时，`workflow["extract_degraded"]`、parse job 状态与 `actual["parse_confirmed"]` 可能脱节；被新版文件 `superseded_by` 替代的旧版文件条目可能残留在 `technical_sidecars.rejection_items` 等 sidecar 集合中。
4. **评分表跨形态解析不足与假门禁（P0）**：DeepDOC/OCR 线性化后的混排超长行、表头数据粘连、单行多个 `项目名（N分）`、OCR 数字噪声不能通用拆分；超长行硬丢弃会丢技术评分项。与此同时，明确非综合评分法或只有单行百分比摘要而无逐项细则的招标文件会被误判为“评分表漏抽”，形成假 409。
5. **服务窗口被误作 SLA 时限（P1）**：`7×24小时`、`5×8小时` 等服务时间窗口表达被误解析为 `24小时` 或 `8小时` 响应 SLA，污染事实表与核验。
6. **自动挂载顺序依赖与残片门禁（P1）**：`auto_mount_remaining` 单遍扫描受条款排序影响；目录省略点残行、裸连词开头短句、断尾残句及 2–5 字纯枚举短语可能穿门；带「未要求驻场的标段不含本条」尾注的条款在招标明确要求驻场时不得误豁免。

## 最高设计红线：严格通用化

1. 生产代码严禁出现任何具体机构、项目、客户、行业特例或真实样本名；所有规则必须面向三类跨行业通用形态：标准多列表、单一来源/百分比摘要、OCR 混排合并长行表。
2. 严守冻结面：不得修改 `knowledge_base.py`、`kb_admin.py`、`kb_preprocess.py`、`ragflow_client.py`、`ragflow_pipelines.py`，以及 `technical_rag.py` 核心检索阶梯与 history 排他底线。
3. 两笔干净提交：Commit 1 只覆盖 token 预算、截断可观测/挽救、防编造门禁与状态一致性；Commit 2 只覆盖跨形态评分解析、SLA 纠偏、多遍自动挂载与残片/条件豁免。
4. 不得提交 `.audit/`、`nul`、`probe_state.json`、`frontend/web/test-results/`；严禁裸 `git add -A`、强推或自动合并 PR。

## 影响与分流

- 影响范围：招标解析、评分矩阵、事实表、自动目录挂载、解析确认门禁、废标 sidecar 与后续生成输入。
- 本次处理范围：用户指定的两笔提交及对应测试、文档、治理登记。
- 不涉及部分：冻结面检索链路、知识库摄入/重绑定、真实生产服务部署与真实招标文件验收；如涉及只能在验证记录中诚实标注未执行。
- 依赖与阻塞解除条件：无新增外部依赖；所有验证均以合成跨行业样本和现有离线门禁为准。

## 实施任务与互链

| Task ID | 输入与目标 | 涉及路径 | 验收 | 当前状态 |
|---|---|---|---|---|
| [BE-ISS077-T01](../docs/tasks/ISS077-EXTRACT-RESILIENCE-GENERIC-SCORING.md#be-iss077-t01) | 抽取 token 预算、截断可观测/挽救、主抽取防编造门禁与重解析状态一致性 | `openai_model.py`、`technical_model_extract.py`、`scoring_table.py`、`technical_clause_extract.py`、`tender_orchestrator.py` 及新增/受影响测试 | AC-01～AC-04 | in-review |
| [BE-ISS077-T02](../docs/tasks/ISS077-EXTRACT-RESILIENCE-GENERIC-SCORING.md#be-iss077-t02) | 跨三类形态通用评分表解析、`7×24` SLA 纠偏、多遍自动挂载与残片门禁 | `scoring_table.py`、`technical_clause_extract.py`、`metric_slots.py`、`outline_auto_mount.py`、`technical_clause_cleaning.py` 及新增/受影响测试 | AC-05～AC-09 | in-review |

## 验收条目

| 编号 | 可检查的完成条件 | 结果与证据 |
|---|---|---|
| AC-01 | `EXTRACT_CALL.max_tokens` 提升且 Prompt 明确 quote 15–45 字逐字短句、禁止合同/通用条款块编造 scoring；相关断言同步 | 通过；`test_extract_call_token_budget_is_3200_without_thinking` |
| AC-02 | 抽取审计记录 `finish_reason`、token、逐块失败；截断 JSON 仅挽救括号闭合的完整对象并显式 `truncated=True`；fallback error 不再为空黑盒 | 通过；截断挽救、逐块审计与空输出 error 测试 |
| AC-03 | 主抽取 scoring 合入矩阵前强制 `verify_llm_scoring_items`；未通过项进 rejected 审计不写矩阵 | 通过；幻觉 quote/缺失分值拒收测试；封板补充分值归属正反例 |
| AC-04 | 降质/截断/评分缺失时 `parse_confirmed` 不误置 true；替换文件重解析后旧版 sidecar 条目清除 | 通过；sidecar 清理与端到端降质确认/同源重试闭环测试 |
| AC-05 | 标准多列表、单一来源/百分比摘要、OCR 混排合并长行表三类跨行业合成形态测试通过，且无样本硬编码 | 通过；三类形态合成测试与混排档位边界测试 |
| AC-06 | `7×24`/`5×8` 服务窗口不再误判为响应时长，真实时限解析保持准确 | 通过；服务窗口与真实时限正反测试 |
| AC-07 | 自动挂载最多 3 遍不动点收敛，消除顺序依赖且无新增挂载时提前结束 | 通过；二遍收敛测试 |
| AC-08 | 3 点目录行、裸连词/断尾残句、2–5 字纯枚举短语过滤与驻场/远程条件豁免精度测试通过，存量 6 字评分点测试全绿 | 通过；清洗与条件豁免测试、受影响套件 238 passed |
| AC-09 | 后端新增与受影响套件、`smoke_t06.py`、`export_openapi.py --check`、治理检查、治理测试、`git diff --check` 全部记录真实结果；前端门禁仅在 OpenAPI/契约变更涉及时执行 | 后端、前端、治理检查、治理测试与 `git diff --check` 均已实跑通过，证据见验证记录 |
| AC-10 | 反过拟合：生产代码 grep 不到新增 fixtures 的合成机构/项目/行业特例词 | 通过；生产代码无新增机构/项目/行业特例词，测试均为合成跨行业样本 |

## 六份基线 impact 与同步表

| 基线 | impact：有影响 / 无影响 / 待评估及原因 | 更新路径 / 章节 | revision / Issue ID / 日期 | 同步状态 |
|---|---|---|---|---|
| PRD | 无影响；缺陷修复不改变产品范围与验收口径 | `docs/PRD.md` 无需变更 | extract-resilience-generic-scoring-r3 / ISSUE-077 / 2026-12-09 | 已复核 |
| ROADMAP | 无影响；缺陷修复不改变阶段、依赖或发布顺序 | `docs/ROADMAP.md` 无需变更 | 同上 | 已复核 |
| ARCHITECTURE | 无影响；解析与核验内部韧性修复不改变模块边界或部署架构 | `docs/ARCHITECTURE.md` 无需变更 | 同上 | 已复核 |
| TASK_BOARD | 有影响；新增 BE-ISS077-T01～T02 并跟踪状态 | `docs/TASK_BOARD.md` 总看板 | 同上 | 已同步，最高 in-review |
| PROJECT_STATUS | 有影响；新增 ISSUE-077 当前进展与限制 | `docs/PROJECT_STATUS.md` ISSUE-077 小节 | 同上 | 已同步，最高 in-review |
| DOCUMENT_INDEX | 有影响；登记 Issue、任务书及后续交付/代码/验证文档 | `docs/DOCUMENT_INDEX.md` D-1249～D-1255 | 同上 | 已同步 |

## 处理与复核记录

| 日期 | revision / 状态 | 完成事实、问题与下一步 | 证据 / 复核人 |
|---|---|---|---|
| 2026-12-09 | extract-resilience-generic-scoring-r1 / in-progress | 已按用户指令登记 Issue 与两张任务卡；BE-ISS077-T01 开工，BE-ISS077-T02 待 T01 干净提交后开工 | 用户任务说明 |
| 2026-12-09 | extract-resilience-generic-scoring-r2 / in-review | 两笔提交与 PR #70 封板追加均已实现；清零 4 个 Review Bug，补齐降质确认/同源重试端到端闭环；最高仅 in-review | 本地测试与门禁证据 |
| 2026-12-09 | extract-resilience-generic-scoring-r3 / in-review | 最后精准封板：修正两条旧测试夹具以适配防编造核验，清零混排标题偏移、跨页续评、连接词给分表达 3 个边界 Bug，并复核降质人工确认实通；最高仅 in-review | 本地测试与门禁证据 |

## 本地验收与后续合入发布

- 本地验收结论与日期：2026-12-09 已执行，合成样本与离线门禁通过。
- 验证方式、通过及失败项、未覆盖范围：见 `docs/testing/iss077-extract-resilience-generic-scoring-2026-12-09.md`；未执行真实招标文件与真实内网模型验证。
- 六份基线同步与互链复核：已执行；PRD/ROADMAP/ARCHITECTURE 无影响，看板/状态/索引已同步。
- PR 状态：PR #70 已创建，未合并。
- 合入提交与日期：未合入。
- 发布版本与日期：未发布。

关闭只表示本地验收和同步已完成。本 Issue 最高只能推进到 in-review；done/closed 必须由 QA、PD、主 Agent 与人类 PM 按流程核准。
