为什么有这个文件：记录 FE-ISS067-T03 实际完成内容、验收证据与限制。

它解决什么问题：交付可追溯，状态最高 in-review，建议 PM 复核后标 done。

# FE-ISS067-T03 交付：编辑锁写入容错、检索标签纠偏与降级提示展示

| 项目 | 内容 |
|---|---|
| 状态 | in-review（建议 PM 标 done 前待 QA/PD 验收） |
| 关联 Issue | [ISSUE-067](../../issues/ISSUE-067.md) |
| 任务卡 | [../tasks/ISS067-SESSION-LOCK-RAG-DOCX-DEGRADE.md](../tasks/ISS067-SESSION-LOCK-RAG-DOCX-DEGRADE.md) |
| 验证记录 | [../testing/iss067-session-lock-rag-docx-degrade-2026-12-01.md](../testing/iss067-session-lock-rag-docx-degrade-2026-12-01.md) |

## 实际修改（含 Review 收尾）

1. `editor/lock-takeover.ts`（新增）：`resolveTakeoverPlan` 纯函数 + `isLockConflict`——撞锁（409/423）后先拉服务端实时锁状态再决策：锁已释放/过期 → 普通重试；本人另一会话持有 → `同一账号回到本节` 自动接管；他人持有 → 原样报错。
2. `EditorPage.tsx`：静默进入路径与写入内核（`writeDraftWith`/`writeCommitWith` 共用的 `acquireForWrite`）统一接入，绝不依赖页面里可能过期的持锁人快照。
3. `coverage-live.ts`：`ragSourceLabel` 对齐后端 dataset_kind（materials/material/products/manuals/fault_cases → 资料库族，history → 历史标书，tender/空 → 本标）；`CoverageView.tsx` 浮层换用。
4. `KnowledgeBaseAdminPage.tsx`：上传响应含 `conversion_notice` 时展示非阻断 warning 警示条（位于 DatasetsTab 内）。

## 验收证据

- 前端全量测试通过；新增 `lock-takeover.test.mjs` 7 项覆盖持锁人变更场景（含快照过期、租约过期、他人活跃持有）；`coverage-live.test.mjs` 检索来源标签 9 断言。

## 基线同步结论

- PRD v1.8：无需更新——编辑锁与接管语义未变，本次为前端容错与展示纠偏。
- ROADMAP / ARCHITECTURE：无影响，无新依赖、无新端点。
- OpenAPI：前端-only 变化，契约检查通过。

## 限制

- 跨账号接管「填写理由」对话框 UI 未实现；后端 409 语义保留，他人持锁仍原样报错。
