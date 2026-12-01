为什么有这个文件：记录 BE-ISS066-T01 的实际修改、验收证据与未完成边界。

它解决什么问题：防止把确定性工程修复误写成已完成业务验收，并保留 QA/PD/PM 复核入口。

# BE-ISS066-T01：编号污染、断表合并与同节双份拼接根治

| 字段 | 内容 |
|---|---|
| 状态 | in-review；QA 签署、PD 产品验收、主 Agent 确认与人类 PM 核准前严禁 done。 |
| Issue | [ISSUE-066](../../issues/ISSUE-066.md) |
| 任务卡 | [BE-ISS066-T01](../tasks/ISS066-SANITIZER-WORD-EDITOR-FACT-GUARD.md#be-iss066-t01) |
| 代码说明 | [BE-ISS066-T01 代码说明](../code/BE-ISS066-T01.md) |

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS066-T01 |
| 代码解释 | [BE-ISS066-T01 代码说明](../code/BE-ISS066-T01.md) |
| 验收 | 2026-11-30：tests/backend/test_iss066_sanitizer_and_fact_guard.py 7 passed；iss065+iss066 26 passed；直接或受影响后端聚焦回归 190 passed。python-docx 校验 6 行应急表 len(table.rows)=7、2 行故障分级表 len(table.rows)=3，单元格无串行。 |
| 项目进度 | ISSUE-066 实现完成并建议进入 review；建议 PM 标 done 之前仍必须完成 QA/PD/主 Agent/人类 PM 签署。 |
<!-- task-delivery:end -->

## 实际修改

- 修改范围：export_sanitizer.py、technical_volume.py、tests/backend/test_iss066_sanitizer_and_fact_guard.py、tests/backend/test_iss065_writing_quality_and_sanitizer.py。
- 实际内容：取消叶子节内自动强加 N.k 的激进编号路径；清除独立水平分隔线、模板占位符和元话术；正文内裸 ###/#### 转加粗小标题；重写断表状态机，按表头列数切分真实数据行并兼容缺行首/行尾竖线；识别截断续写模型整节重输，防止两份正文首尾拼接；write_volume 同一叶子重复生成回归证明旧正文原位覆盖。
- 未做事项：已创建 [PR #62](https://github.com/Faith-Neil/if-children-have-been-grown/pull/62)，未合并；未触碰或提交 `.audit/`；未提交工作区未跟踪文件 `nul` / `probe_state.json`；未把离线单测或 Mock 结果写成真实 30B 全卷重跑。

## 验证与限制

tests/backend/test_iss066_sanitizer_and_fact_guard.py 7 passed；iss065+iss066 26 passed；直接或受影响后端聚焦回归 190 passed。python-docx 校验 6 行应急表 len(table.rows)=7、2 行故障分级表 len(table.rows)=3，单元格无串行。

限制：本轮是确定性清洗、Prompt/RAG/质检规则与编辑器呈现修复；未重新生成真实项目全卷，真实 30B 模型表现仍需用户在真机样本上复核。

## 三件套与索引同步

已同步 TASK_BOARD、PROJECT_STATUS、DOCUMENT_INDEX、issues/index 与任务卡。PRD/ROADMAP/ARCHITECTURE 无结构性变化：本轮在既有分节生成、质检、导出与编辑台链路内修复缺陷，不改产品流程、里程碑或架构边界。
