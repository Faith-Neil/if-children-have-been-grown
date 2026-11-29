为什么有这个文件：记录 BE-ISS065-T02 的实际修改、验收证据与未完成边界。

它解决什么问题：防止把确定性工程优化写成已完成业务验收，也防止遗漏 PR #60 存量失败与新引入失败的区分。

# BE-ISS065-T02：上游清洗、财务/格式碎片拦截与质检口径修补

| 字段 | 内容 |
|---|---|
| 状态 | in-review；QA 签署、PD 产品验收、主 Agent 确认与人类 PM 核准前严禁 done |
| Issue | [ISSUE-065](../../issues/ISSUE-065.md) |
| 任务卡 | [BE-ISS065-T02](../tasks/ISS065-WRITING-QUALITY-DOCX-POLISH.md#be-iss065-t02) |
| 代码说明 | [BE-ISS065-T02 代码说明](../code/BE-ISS065-T02.md) |

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS065-T02 |
| 代码解释 | [BE-ISS065-T02 代码说明](../code/BE-ISS065-T02.md) |
| 验收 | 2026-11-30：43 passed（iss065+technical_quality+TV-M0-T31）；41 条拦截条款场景规则 1/7 indicator 不再假失败。 |
| 项目进度 | ISSUE-065 实现完成并建议进入 review；建议 PM 标 done 之前仍必须完成 QA/PD/主 Agent/人类 PM 签署。 |
<!-- task-delivery:end -->

## 实际修改

- 修改范围：text_normalization.py / technical_clause_cleaning.py / technical_query_plan.py / technical_rag.py / technical_quality.py。
- 实际内容：CJK 字间空格折叠；财务状况条款归 qualification；人员表头碎片归 fragment；质量规则 1/7 排除 non_technical、fragment_filtered 与 merged_into。
- 未做事项：未等待 30B 重跑整卷；未触碰 `.audit/`；未提交 `nul`、`probe_state.json`；未合并 PR。

## 验证与限制

43 passed（iss065+technical_quality+TV-M0-T31）；41 条拦截条款场景规则 1/7 indicator 不再假失败。

受影响后端聚焦回归另执行 `test_iss064*`、`test_technical*`、`test_export*`：207 passed、15 failed。15 个失败均能在 PR #60 合并前 CI 日志中找到同名失败，判定为 PR #60 存量失败，不是本轮新引入；本轮新增/直接受影响聚焦套件为 0 failed。

## 三件套与索引同步

已同步 TASK_BOARD、PROJECT_STATUS、DOCUMENT_INDEX、issues/index 与任务卡。PRD/ROADMAP/ARCHITECTURE 无结构性变化：本轮是在既有分节生成、质检与导出链路内做确定性增强，不改产品流程、里程碑或架构边界。
