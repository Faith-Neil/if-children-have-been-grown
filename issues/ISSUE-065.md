为什么有这个文件：登记技术卷写作质量、正文后处理、DOCX 导出清洗、跨章口径一致与 Prompt 结构规范的统一变更。

它解决什么问题：避免表格炸裂、目录重号、内部标记泄漏、财务条款误入技术章节、质检假失败、跨章数值冲突、重复专题表和机械填表体被分散修补而缺少统一验收口径。

# ISSUE-065：技术卷写作质量与 DOCX 导出确定性清洗、跨章口径账本及企业级 Prompt 升级

| 项目 | 内容 |
|---|---|
| Issue ID | ISSUE-065 |
| 类型 | change |
| 优先级 | P0 |
| 状态 | in-review |
| 登记日期 | 2026-11-30 |
| 最后更新日期 | 2026-11-30 |
| revision | writing-quality-docx-polish-r1 |
| 关联 Task | [BE-ISS065-T01](../docs/tasks/ISS065-WRITING-QUALITY-DOCX-POLISH.md#be-iss065-t01)、[BE-ISS065-T02](../docs/tasks/ISS065-WRITING-QUALITY-DOCX-POLISH.md#be-iss065-t02)、[BE-ISS065-T03](../docs/tasks/ISS065-WRITING-QUALITY-DOCX-POLISH.md#be-iss065-t03)、[BE-ISS065-T04](../docs/tasks/ISS065-WRITING-QUALITY-DOCX-POLISH.md#be-iss065-t04)、[BE-ISS065-T05](../docs/tasks/ISS065-WRITING-QUALITY-DOCX-POLISH.md#be-iss065-t05) |
| 关联 PR | [PR #61](https://github.com/Faith-Neil/if-children-have-been-grown/pull/61)（已创建未合并） |
| 本地验收 | 已执行：[iss065-writing-quality-verification-2026-11-30](../docs/testing/iss065-writing-quality-verification-2026-11-30.md)；本轮为离线回归，未重跑 30B 整卷 |
| 合入 | 未合入 |
| 发布 | 未发布 |
| 交付说明 | 已补齐：[BE-ISS065-T01](../docs/delivery/BE-ISS065-T01.md)～[BE-ISS065-T05](../docs/delivery/BE-ISS065-T05.md) |
| 代码 / 流程解释 | 已补齐：[BE-ISS065-T01](../docs/code/BE-ISS065-T01.md)～[BE-ISS065-T05](../docs/code/BE-ISS065-T05.md) |
| 验证记录 | 已登记：[iss065-writing-quality-verification-2026-11-30](../docs/testing/iss065-writing-quality-verification-2026-11-30.md)；本轮为离线回归，未做 30B 全卷重跑 |

## 现象与证据

1. 技术卷正文与 Markdown→DOCX 导出链路存在模型输出的 Unicode/全角竖线、表格单元格硬换行、缺少分隔行或空行等表格破损问题，导致 Word 中表格炸裂或退化为纯文本。
2. 章节内部二级标题存在模型重启编号、重复/乱序编号和短标题未编号，典型表现包括第 3 章 `3.7` 后再现 `3.6`、第 7 章出现 `1./2./3.`、第 8 章短标题无编号。
3. 正文或表格中残留 `(按标：...)`、`[标:...]` 剥离后的无主语引导词、同章重复引用块、AI 自证尾句和相邻叠字笔误。
4. PDF 抽取文本存在中文汉字间多余空格；财务资格条款与投标格式填表碎片仍可能进入技术覆盖挂载池，造成第 7 章写财务或格式碎片误挂载。
5. `technical_quality` 规则 1 与规则 7 对已拦截的 `non_technical` / `fragment` / `merged_into` 条款统计口径不严，出现“未挂目录条款 41 条”假失败。
6. 逐节生成缺少全书统一口径账本和主题独占分工，导致服务期、响应时限、巡检/培训频次、日志留存、可用率等跨章冲突，以及多张重复故障应急/巡检/培训表。
7. 千问 30B 章节写作仍偏机械填表体，存在模板废话开场、自证收尾、每小节“两段话 + 1 张表”同质化和编造假人名/未证实硬参数风险。

## 影响与分流

- 影响范围：技术卷逐节生成后处理、Markdown→DOCX 导出净化、条款抽取清洗、RAG Query 前文本规范化、技术质量 8 条、Volume Writing Ledger、章节写作 System/User Prompt、OpenAPI/前后端契约验证与离线实样本回归。
- 本次处理范围：五张任务卡 BE-ISS065-T01～T05，严格按用户给定规则、正则边界与 Prompt 模板方向实施；只做确定性工程优化，不等待 30B 重跑整卷。
- 不处理范围：不合并 PR；不触碰或提交 `.audit/`；不使用真实客户原件入库；不放宽废标红线导出门禁；不把本轮离线回归写成真实 30B 全卷重新生成验收。
- 依赖：PR #60 已合入 main（merge commit `9e8d440455e3dc96904372e51b9e6216f155ae11`），本 Issue 分支基于该 main。

## 实施任务与互链

| Task ID | 输入与目标 | 涉及路径 | 验收 | 当前状态 |
|---|---|---|---|---|
| [BE-ISS065-T01](../docs/tasks/ISS065-WRITING-QUALITY-DOCX-POLISH.md#be-iss065-t01) | 正文后处理与 DOCX 导出确定性清洗器 | `backend/bid-core/icg/domain/`、`backend/bid-core/icg/infra/`、`tests/backend/` | AC-01 | in-review |
| [BE-ISS065-T02](../docs/tasks/ISS065-WRITING-QUALITY-DOCX-POLISH.md#be-iss065-t02) | 上游清洗、财务/格式碎片拦截与质检口径修补 | `backend/bid-core/icg/domain/technical_clause_cleaning.py`、`technical_quality.py`、RAG Query 前清洗链 | AC-02 | in-review |
| [BE-ISS065-T03](../docs/tasks/ISS065-WRITING-QUALITY-DOCX-POLISH.md#be-iss065-t03) | Volume Writing Ledger 跨章口径一致与主题独占分工 | `technical_volume.py`、Prompt 组装与 `generation_orchestrator` | AC-03 | in-review |
| [BE-ISS065-T04](../docs/tasks/ISS065-WRITING-QUALITY-DOCX-POLISH.md#be-iss065-t04) | 千问 30B 企业级服务方案写作 Prompt 升级 | `technical_volume.py`、Prompt 组装相关模块 | AC-04 | in-review |
| [BE-ISS065-T05](../docs/tasks/ISS065-WRITING-QUALITY-DOCX-POLISH.md#be-iss065-t05) | 质量 8 条新检出规则、完整单测与离线实样本回归 | `technical_quality.py`、`tests/backend/test_iss065_writing_quality_and_sanitizer.py`、聚焦回归 | AC-05 | in-review |

## 验收条目

| 编号 | 可检查的完成条件 | 结果与证据 |
|---|---|---|
| AC-01 | 表格竖线/断行/分隔行/空行确定性修复；章节子标题编号自动纠偏且不破坏普通步骤列表；内部痕迹、重复引用块、无主语引导词、自证尾句与叠字清理；真实破损片段可导出为 Word 原生表格且正文无残留竖线标记 | 已执行（离线回归） |
| AC-02 | 中文汉字间空格折叠且英文/数字合理空格保留；财务资格与人员表格式碎片归入非技术/格式拦截；质量规则 1/7 不再把已拦截非技术、碎片和 merged 条款算成未挂目录 | 已执行（离线回归） |
| AC-03 | 逐节生成注入全书锁定口径卡；每节生成后提取关键承诺数值与专题表类型并传入后续 Prompt；前序专题表禁止重复造表，缺真实人员/品牌/算法/认证信息时禁止脑补并标注待人工补充；目录规划引导避免空心章节 | 已执行（离线回归） |
| AC-04 | Prompt 明确禁止模板废话开场与 AI 自证收尾；强制总—分—总与 4 种表达形式混排；按章节语义分配主表达形式；表格约束为标准 ASCII 竖线、单元格不换行且每章 1～2 张核心主表 | 已执行（离线回归） |
| AC-05 | 质量检查新增破损表格、子标题跳号/重号、假人名集群、AI 自证尾句、跨章核心数值冲突检测；新增测试文件覆盖用户列明场景；聚焦回归、OpenAPI、前端类型/构建/单测、治理检查和 8710 `/health` 验证如实通过或记录限制 | 已执行（离线回归） |

## 六份基线 impact 与同步表

| 基线 | impact：有影响 / 无影响 / 待评估及原因 | 更新路径 / 章节 | revision / Issue ID / 日期 | 同步状态 |
|---|---|---|---|---|
| PRD | 无影响：本轮不改业务需求范围、角色权限、废标门禁或两卷导出流程，仅在既有主路径内提高确定性写作与导出质量 | `docs/PRD.md` 无需本轮变更 | writing-quality-docx-polish-r1 / ISSUE-065 / 2026-11-30 | 已核对 |
| ROADMAP | 无影响：不改变里程碑顺序、范围或发布门禁 | `docs/ROADMAP.md` 无需本轮变更 | 同上 | 已核对 |
| ARCHITECTURE | 有影响：正文后处理/导出共享清洗与 Volume Writing Ledger 跨节数据流已在 `docs/ARCHITECTURE.md` §7.1 补充；不改变产品主路径和部署边界 | `docs/ARCHITECTURE.md` | 同上 | 已同步 |
| TASK_BOARD | 有影响：新增五张 ISS065 任务卡 | `docs/TASK_BOARD.md` 总看板 | 同上 | 已同步 |
| PROJECT_STATUS | 有影响：登记 ISSUE-065 当前焦点与 PR #60 合入事实 | `docs/PROJECT_STATUS.md` 当前焦点 | 同上 | 已同步 |
| DOCUMENT_INDEX | 有影响：登记 ISSUE-065 与任务卡文件 | `docs/DOCUMENT_INDEX.md` D-1152～D-1153 | 同上 | 已登记 |

## 处理与复核记录

| 日期 | revision / 状态 | 完成事实、问题与下一步 | 证据 / 复核人 |
|---|---|---|---|
| 2026-11-30 | writing-quality-docx-polish-r1 / in-review | 按用户指令登记 Issue 与五张任务卡；PR #60 已确认合入 main，分支已创建；随后完成五模块实现、离线回归与 PR #61 创建。本轮收尾继续清零 Devin Review 9 项问题；仍为离线验证，未做 30B 全卷重跑 | 用户本轮指令 / 本地验证记录 |

## 本地验收与后续合入发布

- 本地验收结论与日期：2026-11-30 已执行离线回归；见验证记录。
- 验证方式、通过及失败项、未覆盖范围：见验证记录；本轮以单元测试、集成测试与真实破损形态离线回归为主，未等待/未声称 30B 重跑整卷。
- 六份基线同步与互链复核：已同步；ARCHITECTURE §7.1 已补充共享清洗与 Ledger 数据流。
- PR 状态：[PR #61](https://github.com/Faith-Neil/if-children-have-been-grown/pull/61) 已创建未合并。
- 合入提交与日期：未合入。
- 发布版本与日期：未发布。

关闭只表示本地验收和同步已完成。本 Issue 当前为 in-review；即使完成实现，任务与 Issue 最高只能保持 in-review，严禁擅自标 done/closed。
