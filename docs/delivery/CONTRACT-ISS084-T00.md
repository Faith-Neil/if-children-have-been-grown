为什么有这个文件：记录 CONTRACT-ISS084-T00 的实际交付、验收证据、项目进度与同步记录。

它解决什么问题：避免契约冻结、锚点底座与治理预注册缺少可追溯交付闭环，防止 Wave 1 四个并行分支偏离已拍板定稿或在共享索引上产生合并冲突。

# CONTRACT-ISS084-T00 交付说明

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | CONTRACT-ISS084-T00 |
| 代码解释 | [CONTRACT-ISS084-T00](../code/CONTRACT-ISS084-T00.md) |
| 验收 | AC-01～AC-08 全部通过；新增 20 例锚点单测全绿、OpenAPI/治理/前端 lint 门禁实跑；详见[验证记录](../testing/iss084-t00-verification.md) |
| 项目进度 | PR-0 本地实现与验证完成，最高 in-review；T01～T05 保持 planned；建议 PM 暂不定 done，待 QA/PD/CI 复核 |
<!-- task-delivery:end -->

| 项目 | 内容 |
|---|---|
| Task ID | CONTRACT-ISS084-T00 |
| 状态 | in-review |
| 关联 Issue | [ISSUE-084](../../issues/ISSUE-084.md) |
| 实际修改 | 契约冻结与锚点底座 + 治理预注册（单笔提交） |
| 验收证据 | `tests/backend/test_iss084_section_refs.py` 20 例全绿；`export_openapi.py --check`、治理检查、治理测试、前端 lint、`git diff --check` exit 0；详见验证记录 |
| 项目进度 | 本地实现与验证完成，最高 in-review；待 PR CI 与人工复核 |
| 代码解释 | [CONTRACT-ISS084-T00](../code/CONTRACT-ISS084-T00.md) |
| 验证记录 | [ISSUE-084 PR-0 验证记录](../testing/iss084-t00-verification.md) |

## 关联与状态

- 日期：2026-12-21；里程碑：ISSUE-084 三段管线升级 PR-0；任务卡：[ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE](../tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#contract-iss084-t00)
- 分支 `feat/iss-084-pr0-contracts-and-stubs`，基线 `origin/main @ af121f8`（PR #80 合入后；mergeCommit `4501d26` 树与 af121f8 完全一致，diff 为空已核实）
- 本地验收状态：通过；合入/发布状态：未合入、未发布

## 完成内容与变更文件

1. `docs/superpowers/specs/2026-12-21-iss084-architecture-design.md`（新增）：定稿架构设计正式落盘——7 节架构、全链路数据流、9 条单轨收口说明、评分五件套与形式模板 Schema、评分镜像大纲、分体裁 Prompt、确定性偏离表、卷首《评标索引表》PAGEREF、红线台扩展、导出结构 QA、PR #80 七处尾项精确归口、多智能体 DAG 与文件互斥矩阵、8 项三行业真机终验量化指标。
2. `issues/ISSUE-084.md`（新增）：按模板登记，状态 in-review，互链设计文档与六张任务卡；如实登记 ISSUE-083 本地文件与权威 PR #80 合入状态的治理同步缺口（按红线不在本卡修改）。
3. `docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md`（新增）：CONTRACT-ISS084-T00（in-review）/ BE-ISS084-T01～T04 / FE-INT-ISS084-T05（planned）六卡，共享热点禁令与文件互斥边界写死进各卡验收。
4. `backend/bid-core/icg/domain/workflow_schemas.py`：新增 `RenderingGenre`/`OutlineMode`/`FormGenre`/`ColumnSemanticRole` 四个 Literal 类型与 `FormColumnSpec`/`FormRequirement` 两个响应模型；`OutlineHeadingInput`/`TechnicalHeading` 增加 `rendering_genre`/`form_template_id`/`scoring_item_id`/`score_weight`/`word_budget`；`TechnicalOutline` 增加 `outline_mode`/`outline_mode_reason`；`PlanRequest` 增加 `outline_mode`；`Workspace` 增加 `form_requirements`/`form_compliance_checklist`——全部带安全默认值，读时向后兼容，零数据库迁移。
5. `spec/openapi/demo-v1.json`：`export_openapi.py` 重新导出，`--check` exit 0 零漂移。
6. `frontend/web/src/shared/types.ts`：同步上述契约的 TypeScript 类型声明（全部可选字段）；`DigestScoringItem` 补充评分五件套可选透传字段。
7. `backend/bid-core/icg/domain/section_refs.py`（新增）：`format_section_ref` / `resolve_section_refs`（重排动态解析 + 删节回退"相关章节" + 断链审计 + 量词折叠 + `for_docx_hyperlink` 保留标记）/ `scan_internal_section_refs`（外部文献紧邻白名单豁免 + 断链扫描）。
8. `backend/bid-core/icg/taxonomy/tech_vocab.json`：version 1→2，新增 `allowed_latin_abbreviations` 通用技术缩写数据数组（SLA/VPN/CMDB/RTO/RPO/ISO/ITSS/CMMI/CPU/RAM/IOPS/SQL/API 等 90+ 项，纯数据驱动）。
9. `tests/backend/test_iss084_section_refs.py`（新增）：20 例合成测试——锚点格式、正常解析、重排后动态更新、删节安全回退与断链审计、量词折叠、多锚点、空文本、无目录回退、docx 超链接模式保留标记、输出零锚点泄漏、有效引用不断链、缺失节号断链、招标文件/合同/标准豁免、混合场景、空内容、三级节号、豁免窗口边界。
10. T01～T05 交付/代码/验证文档桩 15 份（预创建含必填元信息头，标注"待实施"），连同 T00 三份一次性注册进 `docs/DOCUMENT_INDEX.md`（D-1296～D-1316）；`docs/TASK_BOARD.md` 追加六行任务行；`docs/PROJECT_STATUS.md` 新增 ISSUE-084 章节；`issues/index.md` 追加 ISSUE-084 行——Wave 1 四个并行分支无需修改任何公共索引文件。

## 验收结果

逐项见[验证记录](../testing/iss084-t00-verification.md)；摘要：

- AC-01 方案落盘完整性：通过（定稿含 7 节架构、DAG 与文件互斥矩阵、验收标准）。
- AC-02 治理同步：通过（治理检查 exit 0，零死链，T00～T05 全部文档桩预注册）。
- AC-03 契约冻结：通过（`export_openapi.py --check` exit 0；types.ts lint 通过）。
- AC-04 锚点底座：通过（三函数实现，20 例单测全绿）。
- AC-05 词表扩充：通过（version=2，缩写数组落盘）。
- AC-06 单测覆盖：通过（20 passed / 0 failed，含豁免窗口边界负向用例）。
- AC-07 冻结面与无抢跑：通过（diff 审查未含 `workflow_orchestrator.py`/`frozen_error_codes.py`/`ragflow_client.py` 及 Wave 1 独占文件；`workflow_orchestrator.py` 保持 349 行零改动）。
- AC-08 极速门禁：通过（全部 exit 0，总耗时约 2 分钟）。

## 项目进度

- 本卡（PR-0）完成本地实现与验证；BE-ISS084-T01～T04（Wave 1 并行）与 FE-INT-ISS084-T05（Wave 2 合龙）保持 planned，依赖本卡合入。
- 下一任务：PR-0 评审合入后，T01～T04 四个智能体并行开工（生产文件两两交集为空，可按任意顺序合入）；T05 在 T01～T04 全部合入后收口。

## 文档与 Issue 同步

| 对象 | 更新或无影响的理由 |
|---|---|
| PRD | 无影响：本卡为契约冻结与架构方案落盘，不改 PRD 范围、页面、业务规则或验收口径 |
| ROADMAP | 无影响：六阶段拆分属 ISSUE-084 内部实施顺序，不改里程碑出口与发布顺序（统一发版 .17 为既定拍板） |
| ARCHITECTURE | 有影响：ISSUE-084 架构设计定稿已落盘 `docs/superpowers/specs/` 并登记索引；ARCHITECTURE.md 正文骨架不变（模块边界未动，T01～T05 落地时按实际变化再同步） |
| Issue 看板/详情 | 已登记 ISSUE-084（in-review）并互链六张任务卡 |
| TASK_BOARD / PROJECT_STATUS | 已同步：T00 in-review，T01～T05 planned |
| DOCUMENT_INDEX | 已登记 D-1296～D-1316 |

## 风险与后续

- 豁免窗口设计偏差如实登记：`scan_internal_section_refs` 的外部文献白名单豁免采用「关键词与引用紧邻（≤8 字）且间隔段不含句末标点」判定，而非设计文档 §4.5 粗粒度的"前视 20 字"——原因是散文噪声词（如"另有规定。…"）会在 20 字窗口内跨引用污染豁免（开发期单测实证），紧邻判定更精确；该细化已写进 `section_refs.py` 头注释，T03/T04 消费时以此为准。
- `for_docx_hyperlink=True` 模式当前仅保留原始标记（合同约定的透传行为），Word 原生超链接渲染属 T03 范围，本卡未提前实现。
- 全部为合成样本与单元级验证；未连真实 RAGFlow、真实内网模型或生产 MySQL；未重启未部署 `.17`/`.19`。
- 本卡最高 in-review，不建议 PM 标 done；待 QA 签署、PD 产品验收与 CI 复核。
