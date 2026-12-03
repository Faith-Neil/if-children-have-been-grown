为什么有这个文件：记录 FE-ISS068-T02 实际完成内容、验收证据与限制。

# FE-ISS068-T02 交付：编辑台 `<br>` 往返与目录撞车告警展示

| 项目 | 内容 |
|---|---|
| 状态 | done；PR #64 已合入 main（`ed7dcd3`），按用户/PM 本轮明确指示收口；未发布 |
| 关联 Issue | [ISSUE-068](../../issues/ISSUE-068.md) |
| 任务卡 | [ISS068-VOLUME-COHERENCE-RAG-DOCX](../tasks/ISS068-VOLUME-COHERENCE-RAG-DOCX.md) |
| 验证记录 | [iss068-volume-coherence-rag-docx-2026-12-03](../testing/iss068-volume-coherence-rag-docx-2026-12-03.md) |

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | FE-ISS068-T02 |
| 代码解释 | [代码说明](../code/FE-ISS068-T02.md) |
| 验收 | `<br>` 往返映射与目录主题 warnings 定向测试通过；合前前端 tsc/build/test 通过，最终封板受影响套件 168 passed, 0 failed。 |
| 项目进度 | done。PR #64 已合入 main（merge commit `ed7dcd3`），按用户/PM 本轮明确指示收口；未发布。 |
<!-- task-delivery:end -->

## 实际修改

1. `paper-markdown.ts`：字面量 `<br>` 在表格单元格中解析为 ProseMirror hardBreak，Markdown/doc/offset 映射保持往返；`<br/>` 等变体不误改。
2. `shared/types.ts`：`plan_validation` 增加可选 `warnings`。
3. `CoverageView.tsx`：目录主题撞车提示以独立 info Alert 展示，`data-testid="plan-theme-warning"`；不改变 validation passed、不进入阻断错误。

## 验收证据

- paper-markdown 定向 21/21 通过；新增 `<br>` 往返和偏移映射断言。
- 前端最终门禁：`tsc -b --noEmit` 通过、production build 通过、权威单测 795/795 passed。

## 基线同步结论

PRD/ROADMAP 无影响：本卡是对既有编辑台所见即所得与覆盖视图告警能力的缺陷修复，不调整产品范围。OpenAPI 未漂移，`warnings` 位于既有 `dict[str, Any]` 内部。

## 限制

告警只提示合并建议，不自动重排或合并目录；`confirm_directory` 409 门禁语义不变。
