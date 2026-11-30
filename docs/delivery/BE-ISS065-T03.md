为什么有这个文件：记录 BE-ISS065-T03 的实际修改、验收证据与未完成边界。

它解决什么问题：防止把确定性工程优化写成已完成业务验收，也防止遗漏 PR #60 存量失败与新引入失败的区分。

# BE-ISS065-T03：Volume Writing Ledger 跨章口径一致与主题独占分工

| 字段 | 内容 |
|---|---|
| 状态 | in-review；QA 签署、PD 产品验收、主 Agent 确认与人类 PM 核准前严禁 done |
| Issue | [ISSUE-065](../../issues/ISSUE-065.md) |
| 任务卡 | [BE-ISS065-T03](../tasks/ISS065-WRITING-QUALITY-DOCX-POLISH.md#be-iss065-t03) |
| 代码说明 | [BE-ISS065-T03 代码说明](../code/BE-ISS065-T03.md) |

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS065-T03 |
| 代码解释 | [BE-ISS065-T03 代码说明](../code/BE-ISS065-T03.md) |
| 验收 | 2026-11-30：iss065 Ledger/Prompt 测试通过；test_iss064_workflow_qc_rag_writing.py 15 passed。 |
| 项目进度 | ISSUE-065 实现完成并建议进入 review；建议 PM 标 done 之前仍必须完成 QA/PD/主 Agent/人类 PM 签署。 |
<!-- task-delivery:end -->

## 实际修改

- 修改范围：technical_volume.py / technical_digest_outline.py。
- 实际内容：新增全书统一基准口径卡、逐节承诺与专题表提取、后续 Prompt 防重复造表；目录 Prompt 增加 40 条以上两级结构与空心章节合并引导。
- 未做事项：未等待 30B 重跑整卷；未触碰 `.audit/`；未提交 `nul`、`probe_state.json`；未合并 PR。

## 验证与限制

iss065 Ledger/Prompt 测试通过；test_iss064_workflow_qc_rag_writing.py 15 passed。

受影响后端聚焦回归另执行 `test_iss064*`、`test_technical*`、`test_export*`：207 passed、15 failed。15 个失败均能在 PR #60 合并前 CI 日志中找到同名失败，判定为 PR #60 存量失败，不是本轮新引入；本轮新增/直接受影响聚焦套件为 0 failed。

## 三件套与索引同步

已同步 TASK_BOARD、PROJECT_STATUS、DOCUMENT_INDEX、issues/index 与任务卡。PRD/ROADMAP 无结构性变化；ARCHITECTURE 有影响并已在 `docs/ARCHITECTURE.md` §7.1 补充 export_sanitizer 共享清洗与 Volume Writing Ledger 跨节数据流。该架构补充只描述既有主路径内部的数据流强化，不改变产品流程、里程碑、部署边界或外发模型边界。
