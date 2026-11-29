为什么有这个文件：说明 BE-ISS064-T04 写作助手 Apply 写回代码的事务顺序、冲突语义和状态变化。

它解决什么问题：帮助复核者判断候选正文为什么可以被安全写入，以及为什么 409/423 只是诚实冲突提示而不是数据损坏。

# BE-ISS064-T04：代码解释

- 对应任务、Issue、交付文档：[BE-ISS064-T04](../tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t04)、[ISSUE-064](../../issues/ISSUE-064.md)、[交付文档](../delivery/BE-ISS064-T04.md)。
- 日期、实际代码路径、提交 / PR：2026-11-30；`backend/bid-core/icg/domain/technical_assistant.py`、`backend/bid-core/icg/api/selection_rewrite.py`、`backend/bid-core/icg/domain/workflow_schemas.py`、`spec/openapi/demo-v1.json`；工作区未提交，PR 待创建。

## 改了什么以及为什么

原行为只有写作助手“重写预览/补全”路径，候选内容不能直接按目录边界正式写回；前端如果自行拼接正文，会绕过编辑锁、版本号和审计，破坏并发协作与版本追溯。

目标行为是：服务端提供正式 `POST /api/v1/projects/{project_id}/technical-sections/apply`，把候选内容、模式、基准版本、选中文字或光标位置一次性交给后端，由后端在同一事务中完成权限、锁、版本、选区和节边界校验，然后写正文、留版本、重检质量并审计。

## 入口和调用顺序

1. API 路由在 [selection_rewrite.py](../../backend/bid-core/icg/api/selection_rewrite.py) 注册：`POST /projects/{project_id}/technical-sections/apply`，operationId `applyTechnicalSection`，请求模型来自 `TechnicalSectionApplyRequest`。
2. `apply` 入口在 [technical_assistant.py](../../backend/bid-core/icg/domain/technical_assistant.py) 第 252～380 行。第 259～269 行先做请求形状校验：节名和 text 必填、mode 必须属于三种、base_revision 必须可转整数。
3. 第 271～380 行的 closure 交给 `repository.transaction` 执行。事务内顺序是：
   - 读取项目、workflow、技术目录章节；章节不存在返回 404。
   - `_chapter_writer` 做章节写权限校验。
   - 检查 chapter lock：其他成员持有未过期锁返回 423 `EDIT_LOCKED`；携带 lease token 时走 `_lease` 续租/归属校验。
   - `chapter.revision != base_revision` 返回 409 `VERSION_CONFLICT`。
   - 按确认目录查节；不存在返回 404。
4. 第 292～321 行确定写入范围：先用 `outline_heading_markers` 和 `section_body` 取当前节正文；再把 `cursor_offset` 钳制到节正文长度范围。
5. 三种模式在第 300～321 行组装 `after_body`：
   - `replace_section`：候选 text 整体替换本节正文。
   - `replace_selection`：找出选中文字在本节正文中的所有出现位置，选离 cursor 最近的一处替换；找不到返回 409 `REVISION_CONFLICT`。
   - `insert_at_cursor`：按光标左右是否已有空行/空白决定是否补空行，再插入候选 text。
6. 第 322 行用 `replace_section_body` 只替换确认目录边界内的 body；标题行和其他节保留。
7. 第 323～335 行提交状态：章节正文与 revision 递增、项目 revision 递增、追加版本快照、清理不超过基准版本的本人草稿。
8. 第 336～366 行重新计算质量 8 条，并只对本节运行 verifier；警示写入 response task 的 `verify_warnings`，同时维护 `technical_verify.sections` 与 summary。
9. 第 367～378 行写 `technical_section.applied` 审计，并返回 before/after、整章 content、质量结果和 revision/fingerprint。

## 数据与状态

- `selected_text` 与 `cursor_offset` 都按 trim 后的节正文坐标解释；前端必须先把编辑器全文坐标换算成 body 相对坐标，这一半由 FE-ISS064-T07 的 `technical-section-apply-core.ts` 保证。
- `before_body/after_body` 返回给前端用于 diff、撤销和复核；`content` 是写回后的整章正文。
- 版本快照 `version_origin=assistant_edit`、`edit_mode=technical_section_apply` 保证它不会伪装成人工编辑或生成器落盘。
- `lease_token` 是可选的；无 token 时后端仍拒绝其他成员持锁写入，但不会把锁归属扩展成新的编辑器锁协议。
- verifier 失败被包在局部 try/except 中，不阻断正文事务；质量 8 条仍会重算。这是为了不让辅助核验异常使已成功写入的正文回滚，但也意味着 verifier 中断没有显式错误字段。

## 关键判断与异常

| 条件 | 结果 |
|---|---|
| mode 不在三种允许值 | 422 `VALIDATION_ERROR` |
| 缺少 section/text/base_revision | 422 `VALIDATION_ERROR` |
| 项目/章节/节不存在或无章节写权限 | 404 或权限异常，遵循既有 RFC 7807 错误链 |
| 他人持有未过期章节锁 | 423 `EDIT_LOCKED` |
| `base_revision` 过期 | 409 `VERSION_CONFLICT` |
| replace_selection 找不到原选中文字 | 409 `REVISION_CONFLICT` |
| 光标偏移非法或超界 | 不报错，先转换失败回退末尾、再钳制在正文范围内 |

rewrite 侧也同步收窄：非法 mode 422；`replace_selection` 无选中文字 422；选中文字已不在当前节正文 409；模型调用期间正文 revision 或输入指纹变化 409，防止把过期候选当新候选。

## 验证与限制

已验证：

- `test_section_apply_success_conflict_and_contract` 覆盖成功写入、质量/verify/审计快照、过期 base_revision 409、query 参数污染拒绝和非法 mode 422。
- 聚焦套件总计 10 passed / 0 failed；OpenAPI check 100% consistent。完整命令见 [交付文档](../delivery/BE-ISS064-T04.md)。

限制：

- 423 `EDIT_LOCKED` 的分支由代码显式实现，但本聚焦测试文件没有直接构造双用户持锁断言；真实并发端到端也没有完成。
- 浏览器端到端另行暴露前端集成缺陷：rewrite 响应里的 `section` 是标题，而前端 Apply 预览把它当节 key 使用，导致 `test.fixme` 中的预览/撤销闭环无法打开；该缺陷在 FE-ISS064-T07 记录，不改变本后端事务语义。
- `insert_at_cursor` 的后端单测覆盖不足，主要依赖前端核心测试与后端实现对照；QA 需要补真实接口级用例。
- 当前事务验证使用内存仓储；MySQL 生产持久化门禁下的并发与版本链仍需 QA-ISS064-T08 收口。
