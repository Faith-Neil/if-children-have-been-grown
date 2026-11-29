为什么有这个文件：说明 FE-ISS064-T07 编辑台写作助手从 prefill 到候选预览、Apply、撤销的代码运行过程。

它解决什么问题：帮助复核者理解前端如何把编辑器全文坐标转换成后端节正文坐标，以及为什么过期版本不会被静默覆盖。

# FE-ISS064-T07：代码解释

- 对应任务、Issue、交付文档：[FE-ISS064-T07](../tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#fe-iss064-t07)、[ISSUE-064](../../issues/ISSUE-064.md)、[交付文档](../delivery/FE-ISS064-T07.md)。
- 日期、实际代码路径、提交 / PR：2026-11-30；`frontend/web/src/editor/technical-section-apply-core.ts`、`frontend/web/src/editor/EditorPage.tsx`、`frontend/web/src/editor/EditorAssistantPanel.tsx`、`frontend/web/src/editor/PaperEditor.tsx`、`frontend/web/src/editor/technical-assistant.ts`；工作区未提交，PR 待创建。

## 改了什么以及为什么

原助手只能生成候选或走整章写入，无法把候选安全地写回确认目录中的某一节；编辑器正文使用全文坐标，后端 Apply 使用节正文相对坐标，如果直接传光标/选区会写错位置。多人协作时还必须显式处理 `base_revision` 409 和他人持锁 423。

> 更新（2026-11-30）：该缺陷已修复——rewrite 候选回传 `section_key`，前端 `openApplyPreview` 优先按节键定位；契约断言 `tests/backend/test_technical_assistant.py::test_rewrite_section_returns_checked_candidate`，浏览器证据 `frontend/web/e2e/iss064-workflow-qc.spec.ts` 第 6 用例通过。以下为缺陷原始分析存档。
目标行为是：用户从覆盖视图或质量命中跳回编辑台后，助手已选中对应小节并带改写要求；候选可在“替换整节、替换选中片段、插入光标处”三种方式中选择，先看 diff 预览，确认后调用后端正式 Apply API；成功后支持一次撤销，冲突时提示下一步。当前代码路径已按这个目标铺设，但真实浏览器闭环被下文“候选 section 标题/节 key 不匹配”缺陷阻断。

## 入口和调用顺序

1. 覆盖视图通过 `storePrefill` 保存 section、instruction、outline number/title 和来源。进入 [EditorPage.tsx](../../frontend/web/src/editor/EditorPage.tsx) 后，prefill effect 调 `takePrefill`，设置 `assistantPrefill`、`techSection`、指令输入和右侧面板；窄屏时打开助手 drawer；延迟调用 `paperRef.current?.scrollToHeading(...)` 滚动到目录标题。
2. [PaperEditor.tsx](../../frontend/web/src/editor/PaperEditor.tsx) 接收确认目录 `sectionHeadings`。编辑器光标/选区变化时回传全文偏移；`onSectionChange` 用当前偏移所在节同步 `techSection`。
3. [technical-section-apply-core.ts](../../frontend/web/src/editor/technical-section-apply-core.ts) 的 `sectionRangeByKey` 先按确认目录构造整行标题边界，取当前节 trim 后 body 和全文范围；`bodyRelativeOffset` 把全文 offset 换成 body 相对 offset；`selectionWithinSection` 只接受完整落在本节内的选区。
4. 用户点击生成候选时，`suggestCurrentSection` 判断是否有有效选区：有选区用 `replace_selection`，否则用 `replace_section`；rewrite 请求由 `buildRewriteBody` 携带 mode 与 selected_text。
5. [EditorAssistantPanel.tsx](../../frontend/web/src/editor/EditorAssistantPanel.tsx) 第 169～175 行展示少量招标要点/质量警示，第 216～226 行给候选卡三种应用按钮；precheck 失败、数字未确认、无锁、忙或章节缺失时禁用写入。
6. 点击应用按钮进入 `EditorPage.openApplyPreview`：确认当前 chapter 有范围、没有未保存修改；根据 mode 收集 selected_text 或光标 offset；用 `previewSectionApply` 在本地生成 after_body，打开 `section-apply-preview` modal。**当前集成缺陷在这里**：`openApplyPreview` 优先使用 `value.section || techSection`，后端 rewrite 候选的 `section` 返回的是小节标题，而 `sectionRangeByKey` 只匹配 leaf key（task_id/requirement_id），导致标题永远匹配不上，真实浏览器中预览不打开；e2e 注释已如实记录。
7. 若预览能打开，用户确认后 `postSectionApply` 调 `sectionApplyPath(projectId)`，请求体由 `buildSectionApplyBody` 生成：`section/mode/text/base_revision/selected_text/cursor_offset/lease_token`。
8. 成功后用响应 `content/chapter_revision/input_fingerprint` 更新本地章节与编辑器内容，清空 preview 和候选，记录 `before_body` 作为一次撤销依据，并触发 workspace reload。
9. 撤销按钮把 `before_body` 作为 text，再以 `replace_section` 走同一个正式 Apply API；它不是绕过审计的本地回滚，因此也会留下新的 assistant_edit 版本。

## 数据与状态

- `techSection` 是确认目录叶子的 key，优先 task_id；同名标题按目录顺序匹配，不靠标题文本唯一性。候选对象里的 `section` 当前可能是标题，不能直接当作同一类 key 使用；这是当前阻断浏览器 Apply 预览的缺陷根因。
- `paperSelection` 保存编辑器全文坐标；只有 `selectionWithinSection` 成功时才用于 replace_selection。
- `applyPreview` 保存 candidate、mode、section、beforeBody、afterBody、selectedText、cursorOffset；modal 显示的就是将要提交的局部正文口径。
- `lastAssistantApply` 只保存最近一次成功写入的 section 与 before_body；切换 chapter 时和 preview/selection 一起清空。
- 409 时前端触发 reload，让用户基于最新正文重新生成候选；423 只提示他人正在编辑，不自动抢锁。

## 关键判断与异常

- 有未保存修改时不打开 Apply 预览，要求先保存或撤销，避免把过期编辑器内容当成后端基准。
- 无有效选区时 replace_selection 按钮禁用；insert_at_cursor 光标缺失时回退节尾。
- `previewSectionApply` 与后端算法保持同一替换语义：replace_selection 找离 cursor 最近的选中文字出现位置；insert_at_cursor 按上下文补空行。
- `applyErrorNotice` 只特殊处理 409/423；其他错误仍交给统一 report，避免吞掉服务器真实错误。
- 切换章节清空未完成 preview/撤销状态，防止把上一节候选误写入新章节。

## 验证与限制

已验证：

- `technical-section-apply.test.mjs` 五个用例覆盖节边界、正文内编号小标题、偏移换算、rewrite/apply 请求体、三种预览、409/423 文案。
- `technical-assistant.test.mjs` 覆盖 sectionsOf、prefill 只消费一次、coverage instruction、问答会话和数字核对。
- 前端权威套件 746 passed / 0 failed；类型检查 exit 0；生产构建成功。

限制：

- `frontend/web/e2e/iss064-workflow-qc.spec.ts` 中“候选替换当前节正文经预览写入，撤销后正文恢复”仍是 `test.fixme`；阻断原因不是测试脚本缺失，而是候选 `section` 标题与前端节 key 不匹配。
- 当前 spec 没有可运行的双客户端 409/423 Apply 冲突场景；409/423 只验证了纯函数提示和部分后端单测。
- 单元测试不模拟真实浏览器 selection/caret 在所有复杂表格、撤销栈和中文输入法组合场景的行为。
- 撤销会产生新的正式版本，而不是恢复旧 revision；版本历史语义需向用户明确。
