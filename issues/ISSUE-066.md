为什么有这个文件：登记 PR #61 真机导出样本暴露的编号污染、断表合并、单节双份拼接、事实伪造风险、资料简介误注入与编辑台纸面呈现升级。

它解决什么问题：避免导出清洗回归、写作事实红线与编辑器体验修复分散进行，缺少统一验收与追溯。

# ISSUE-066：导出清洗回归根治、全局事实防伪造红线与编辑台 Word 纸张升级

| 项目 | 内容 |
|---|---|
| Issue ID | ISSUE-066 |
| 类型 | bug |
| 优先级 | P0 |
| 状态 | in-review |
| 登记日期 | 2026-11-30 |
| 最后更新日期 | 2026-11-30 |
| revision | sanitizer-word-editor-fact-guard-r1 |
| 关联 Task | [BE-ISS066-T01](../docs/tasks/ISS066-SANITIZER-WORD-EDITOR-FACT-GUARD.md#be-iss066-t01)、[BE-ISS066-T02](../docs/tasks/ISS066-SANITIZER-WORD-EDITOR-FACT-GUARD.md#be-iss066-t02)、[FE-ISS066-T03](../docs/tasks/ISS066-SANITIZER-WORD-EDITOR-FACT-GUARD.md#fe-iss066-t03) |
| 关联 PR | [PR #62](https://github.com/Faith-Neil/if-children-have-been-grown/pull/62)（已创建未合并） |
| 本地验收 | 聚焦后端 190 passed；前端 764 passed；类型检查、生产构建、OpenAPI、治理、git diff 与本地 health 检查通过 |
| 合入 | 未合入 |
| 发布 | 未发布 |
| 交付说明 | [BE-ISS066-T01](../docs/delivery/BE-ISS066-T01.md)、[BE-ISS066-T02](../docs/delivery/BE-ISS066-T02.md)、[FE-ISS066-T03](../docs/delivery/FE-ISS066-T03.md) |
| 代码 / 流程解释 | [BE-ISS066-T01](../docs/code/BE-ISS066-T01.md)、[BE-ISS066-T02](../docs/code/BE-ISS066-T02.md)、[FE-ISS066-T03](../docs/code/FE-ISS066-T03.md) |
| 验证记录 | [ISSUE-066 验证记录](../docs/testing/iss066-sanitizer-word-editor-fact-guard-2026-11-30.md) |

## 现象与证据

1. PR #61 真机导出样本出现非标题行被强加 `1.1` / `1.2`，正文残留 `---`、裸 `###` / `####` 与 Prompt 模板字面标签（如 `【机制/要点名】：`）。
2. 多行 Markdown 表格在单元格硬换行后被过度续接，多个数据行被合并成一个长单元格；部分模型省略行首/行尾 `|` 的数据行未拆分为独立表格行。
3. 同一叶子节生成或重写后出现两套完整正文首尾拼接，包含两份相同交付闭环与不同系统描述。
4. Prompt 中字面模板示例诱发模型照抄占位标签；全局事实表已登记的项目名称、甲方、服务期、SLA、驻场模式、项目经理、核心型号与技术路线需要成为最高事实基准，未登记人名、合同编号、历史案例、CVE 与未证实技术栈严禁编造。
5. 企业资料库工具型产品简介被机械注入知识产权、履约信用、类似业绩、人员职责、服务周期与退场等无关章节，存在夸大为甲方现场部署大模型平台风险。
6. 日志留存周期跨章冲突、假人名检测未区分全局事实表已登记姓名，疑似伪造历史合同编号缺少人工核验提示。
7. 编辑台仍有 Markdown 源码感，需要升级为 Word A4 纸张样式，同时不得破坏 PR #60 的选区偏移映射、写作助手替换预览与撤销。

## 影响与分流

- 影响范围：`export_sanitizer.py`、`technical_volume.py`、`technical_volume_sessions.py`、写作 Prompt、RAG 资料注入、`technical_quality.py`、`PaperEditor` / `paper-markdown.ts`、前后端测试与治理文档。
- 本次处理范围：按用户给定确定性规则修复并补回归；最高仅 in-review，不标 done/closed。
- 不处理范围：不合并 PR；不触碰或提交 `.audit/`；不提交工作区未跟踪文件 `nul` / `probe_state.json`；不放宽废标红线导出门禁；不把 Mock 绿灯写成真实 30B 全卷重跑。
- 依赖：PR #61 已合入 main（merge commit `7895b89c5d8eda0bc7a6c5bd7f1751f6b6533c2f`），本 Issue 分支基于该 main。

## 实施任务与互链

| Task ID | 输入与目标 | 涉及路径 | 验收 | 当前状态 |
|---|---|---|---|---|
| [BE-ISS066-T01](../docs/tasks/ISS066-SANITIZER-WORD-EDITOR-FACT-GUARD.md#be-iss066-t01) | 根治编号污染、断表合并与同节双份拼接 | `backend/bid-core/icg/domain/export_sanitizer.py`、`technical_volume.py`、`technical_volume_sessions.py`、`tests/backend/test_iss066_sanitizer_and_fact_guard.py` | AC-01～AC-03 | in-review |
| [BE-ISS066-T02](../docs/tasks/ISS066-SANITIZER-WORD-EDITOR-FACT-GUARD.md#be-iss066-t02) | 全局事实最高基准、防伪造红线、materials 引用边界与质检增强 | `technical_volume.py`、`writing_knowledge_prompt.py`、`technical_rag.py`、`technical_quality.py`、后端测试 | AC-04～AC-07 | in-review |
| [FE-ISS066-T03](../docs/tasks/ISS066-SANITIZER-WORD-EDITOR-FACT-GUARD.md#fe-iss066-t03) | PaperEditor Word A4 纸张样式与富文本渲染升级 | `frontend/web/src/editor/PaperEditor.tsx`、`paper-markdown.ts`、`shared/styles.css`、`frontend/web/tests/unit/` | AC-08 | in-review |

## 验收条目

| 编号 | 可检查的完成条件 | 结果与证据 |
|---|---|---|
| AC-01 | 清洗器面对 `---`、`### 一、...`、`#### 1. ...`、`【机制/要点名】：...`、`1. 巡检范围` 时不生成 `1.1 ---` / `1.2 ###`，最终正文和 Word 目录无裸 `###`、无 `---`、无占位标签 | 通过：`test_cleaner_removes_horizontal_rules_inner_hashes_template_labels_and_bad_numbering` |
| AC-02 | 真实破损 6 行应急表与 2 行故障分级表清洗后行数列数还原；`.docx` 经 `python-docx` 校验 `len(table.rows)` 与每列内容无串行 | 通过：6 行应急表导出 7 行、2 行分级表导出 3 行，单元格无串行 |
| AC-03 | 单节重复写入/重生成/提交严格原位覆盖，绝不出现双份正文拼接 | 通过：`replace_section_body`、整节重输续写识别与 `write_volume` 同叶重复生成回归覆盖 |
| AC-04 | Prompt 清除字面模板示例与 `---` 诱导，明确禁止裸井号标题、模板元话术与伪造人名/合同/案例/CVE/未登记技术栈；全局事实表已登记事实 100% 沿用且质检不误报 | 通过：System Prompt 红线与事实表姓名放行回归覆盖 |
| AC-05 | materials 工具型产品简介仅作为我司后台运维支撑工具点题，不夸大部署；无关章节降低或抑制强制注入 | 通过：导语边界落地；无关章节 `products` 简介在 `retrieve_for_section` 出口抑制且记录 `product_intro_suppressed` |
| AC-06 | 日志留存 `180天 vs 3年 vs 7年` 冲突检出；事实表登记项目经理不被假人名规则误报，未登记高频虚构姓名被检出；疑似伪造历史合同编号提示人工核验 | 通过：天/月/年归一化冲突、登记/未登记姓名边界、合同编号人工核验提示回归覆盖 |
| AC-07 | OpenAPI check、受影响后端回归 0 failed、治理检查通过；真实服务 `/health` 为 healthy/persistent/mysql | 通过：后端聚焦 190 passed / 0 failed，OpenAPI、治理检查通过；真实服务 `/health` 为 healthy/persistent/mysql |
| AC-08 | PaperEditor 正确渲染合法 Markdown，相邻有序列表序号递增；A4 纸张视觉符合指定颜色、宽度、边距、层级与表格样式；既有 10/10 映射测试与全量前端测试 0 failed | 通过：paper-markdown+映射 15/15，全量前端 764 passed / 0 failed，tsc 与 build 通过 |

## 六份基线 impact 与同步表

| 基线 | impact：有影响 / 无影响 / 待评估及原因 | 更新路径 / 章节 | revision / Issue ID / 日期 | 同步状态 |
|---|---|---|---|---|
| PRD | 无影响：不改变业务需求范围、角色权限、废标门禁或两卷导出主流程，仅修复既定主路径质量缺陷 | `docs/PRD.md` 无需本轮变更 | sanitizer-word-editor-fact-guard-r1 / ISSUE-066 / 2026-11-30 | 已核对 |
| ROADMAP | 无影响：不改变里程碑顺序、范围或发布门禁 | `docs/ROADMAP.md` 无需本轮变更 | 同上 | 已核对 |
| ARCHITECTURE | 无影响：不改分层边界、服务拓扑、接口契约或持久化模型，仅在既有导出净化、RAG 注入、质检与编辑器模块内修复 | `docs/ARCHITECTURE.md` 无需本轮变更 | 同上 | 已核对 |
| TASK_BOARD | 有影响：新增 ISS066 三张任务卡 | `docs/TASK_BOARD.md` 总看板 | 同上 | 已同步 |
| PROJECT_STATUS | 有影响：登记 ISSUE-066 当前焦点 | `docs/PROJECT_STATUS.md` 当前焦点 | 同上 | 已同步 |
| DOCUMENT_INDEX | 有影响：登记 ISSUE-066、任务卡、三份交付、三份代码说明与验证记录 | `docs/DOCUMENT_INDEX.md` D-1165～D-1173 | 同上 | 已登记 |

## 处理与复核记录

| 日期 | revision / 状态 | 完成事实、问题与下一步 | 证据 / 复核人 |
|---|---|---|---|
| 2026-11-30 | sanitizer-word-editor-fact-guard-r1 / in-review | 三张任务实现完成并交付；聚焦后端 190 passed、前端 764 passed、tsc/build/OpenAPI/git diff 通过；治理与本地 health 已核验；PR #62 已创建，不合并 | 本轮自动化验证记录 |
| 2026-11-30 | sanitizer-word-editor-fact-guard-r2 / in-review | Devin Review 5 项封板修复完成：断表末格续行与闭合边界、跨小节重复段落保留、续写重复表头无缝续表、引用块嵌套列表映射、覆盖视图重生成复检反馈闭环；后端聚焦 234 passed、前端 768 passed、OpenAPI/tsc/build/治理/git diff 通过；PR #62 更新后不自动合并 | 本轮自动化验证记录 |
| 2026-11-30 | sanitizer-word-editor-fact-guard-r3 / in-review | Devin Review 二次 5 项封板修复完成：小数阈值不误判列表、未满列表格续列、引用列表起始编号保留、未挂载条款禁止重生成、复检成功严格以服务端目标与完成事件为准；后端聚焦 235 passed、前端 771 passed、OpenAPI/tsc/build/治理/git diff 通过；PR #62 更新后不自动合并 | 本轮自动化验证记录 |

## 本地验收与后续合入发布

- 本地验收结论与日期：2026-11-30 进入 in-review；后端聚焦 190 passed / 0 failed，前端 764 passed / 0 failed，类型检查、生产构建、OpenAPI 与 git diff 检查通过。
- 2026-11-30 封板追加验证：后端直接受影响聚焦回归 234 passed / 0 failed，前端全量 768 passed / 0 failed，引用块列表映射聚焦 17/17 passed，OpenAPI、tsc、build、治理检查与 git diff --check 通过。
- 2026-11-30 二次封板验证：后端新增回归 11/11 passed，直接受影响聚焦回归 235 passed / 0 failed；前端全量 771 passed / 0 failed，引用块列表映射聚焦 18/18 passed。
- 验证方式、通过及失败项、未覆盖范围：见 [ISSUE-066 验证记录](../docs/testing/iss066-sanitizer-word-editor-fact-guard-2026-11-30.md)；未用真实 30B 重跑整卷。
- 六份基线同步与互链复核：PRD/ROADMAP/ARCHITECTURE 无结构性影响，TASK_BOARD/PROJECT_STATUS/DOCUMENT_INDEX/issues/index 已同步。
- PR 状态：[PR #62](https://github.com/Faith-Neil/if-children-have-been-grown/pull/62) 已创建未合并。
- 合入提交与日期：未合入。
- 发布版本与日期：未发布。

关闭只表示本地验收和同步已完成。本 Issue 当前为 in-review；即使完成实现，任务与 Issue 最高只能保持 in-review，严禁擅自标 done/closed。
