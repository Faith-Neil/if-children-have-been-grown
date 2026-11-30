为什么有这个文件：记录 BE-ISS065-T05 的实际修改、验收证据与未完成边界。

它解决什么问题：防止把确定性工程优化写成已完成业务验收，也防止遗漏 PR #60 存量失败与新引入失败的区分。

# BE-ISS065-T05：质量 8 条新检出规则、完整单测与离线实样本回归

| 字段 | 内容 |
|---|---|
| 状态 | in-review；QA 签署、PD 产品验收、主 Agent 确认与人类 PM 核准前严禁 done |
| Issue | [ISSUE-065](../../issues/ISSUE-065.md) |
| 任务卡 | [BE-ISS065-T05](../tasks/ISS065-WRITING-QUALITY-DOCX-POLISH.md#be-iss065-t05) |
| 代码说明 | [BE-ISS065-T05 代码说明](../code/BE-ISS065-T05.md) |

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS065-T05 |
| 代码解释 | [BE-ISS065-T05 代码说明](../code/BE-ISS065-T05.md) |
| 验收 | 2026-11-30：新增 9 tests 全部通过；test_iss064* 15 passed；前端 761/761；OpenAPI 100% 一致；治理检查通过。 |
| 项目进度 | ISSUE-065 实现完成并建议进入 review；建议 PM 标 done 之前仍必须完成 QA/PD/主 Agent/人类 PM 签署。 |
<!-- task-delivery:end -->

## 实际修改

- 修改范围：technical_quality.py / tests/backend/test_iss065_writing_quality_and_sanitizer.py。
- 实际内容：新增破损表格、编号重号/重启、假人名集群、AI 自证尾句、跨章培训频次/日志留存/可用率冲突检测，并返回章节和修改提示。
- 未做事项：未等待 30B 重跑整卷；未触碰 `.audit/`；未提交 `nul`、`probe_state.json`；未合并 PR。

## 验证与限制

新增 9 tests 全部通过；test_iss064* 15 passed；前端 761/761；OpenAPI 100% 一致；治理检查通过。

受影响后端聚焦回归另执行 `test_iss064*`、`test_technical*`、`test_export*`：207 passed、15 failed。15 个失败均能在 PR #60 合并前 CI 日志中找到同名失败，判定为 PR #60 存量失败，不是本轮新引入；本轮新增/直接受影响聚焦套件为 0 failed。

## 三件套与索引同步

已同步 TASK_BOARD、PROJECT_STATUS、DOCUMENT_INDEX、issues/index 与任务卡。PRD/ROADMAP/ARCHITECTURE 无结构性变化：本轮是在既有分节生成、质检与导出链路内做确定性增强，不改产品流程、里程碑或架构边界。
