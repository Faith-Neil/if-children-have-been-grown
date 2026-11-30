为什么有这个文件：记录 FE-ISS066-T03 的实际修改、验收证据与未完成边界。

它解决什么问题：防止把确定性工程修复误写成已完成业务验收，并保留 QA/PD/PM 复核入口。

# FE-ISS066-T03：PaperEditor Word A4 纸张样式与富文本渲染升级

| 字段 | 内容 |
|---|---|
| 状态 | in-review；QA 签署、PD 产品验收、主 Agent 确认与人类 PM 核准前严禁 done。 |
| Issue | [ISSUE-066](../../issues/ISSUE-066.md) |
| 任务卡 | [FE-ISS066-T03](../tasks/ISS066-SANITIZER-WORD-EDITOR-FACT-GUARD.md#fe-iss066-t03) |
| 代码说明 | [FE-ISS066-T03 代码说明](../code/FE-ISS066-T03.md) |

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | FE-ISS066-T03 |
| 代码解释 | [FE-ISS066-T03 代码说明](../code/FE-ISS066-T03.md) |
| 验收 | 2026-11-30：paper-markdown+paper-offset-mapping 15/15 passed；全量前端 tests 764 passed / 0 failed；pnpm exec tsc -b --noEmit 通过；pnpm build 通过。PR #60 偏移映射、选区边界与替换/撤销相关既有测试保持通过。 |
| 项目进度 | ISSUE-066 实现完成并建议进入 review；建议 PM 标 done 之前仍必须完成 QA/PD/主 Agent/人类 PM 签署。 |
<!-- task-delivery:end -->

## 实际修改

- 修改范围：frontend/web/src/editor/paper-markdown.ts、frontend/web/src/shared/styles.css、frontend/web/tests/unit/paper-markdown.test.mjs。
- 实际内容：paper-markdown 增加 horizontalRule 与 blockquote 解析/序列化，###/####、加粗、无序/有序列表和标准表格继续作为 ProseMirror 富文本节点渲染；相邻有序列表序列化自然递增；编辑区改为浅灰工作区与居中 A4 卡片，按指定宽度、边距、正文行高、标题层级、表格边框/表头底色和招标引用蓝条升级。
- 未做事项：已创建 [PR #62](https://github.com/Faith-Neil/if-children-have-been-grown/pull/62)，未合并；未触碰或提交 `.audit/`；未提交工作区未跟踪文件 `nul` / `probe_state.json`；未把离线单测或 Mock 结果写成真实 30B 全卷重跑。

## 验证与限制

paper-markdown+paper-offset-mapping 15/15 passed；全量前端 tests 764 passed / 0 failed；pnpm exec tsc -b --noEmit 通过；pnpm build 通过。PR #60 偏移映射、选区边界与替换/撤销相关既有测试保持通过。

限制：本轮是确定性清洗、Prompt/RAG/质检规则与编辑器呈现修复；未重新生成真实项目全卷，真实 30B 模型表现仍需用户在真机样本上复核。

## 三件套与索引同步

已同步 TASK_BOARD、PROJECT_STATUS、DOCUMENT_INDEX、issues/index 与任务卡。PRD/ROADMAP/ARCHITECTURE 无结构性变化：本轮在既有分节生成、质检、导出与编辑台链路内修复缺陷，不改产品流程、里程碑或架构边界。
