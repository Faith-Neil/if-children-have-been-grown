为什么有这个文件：记录 BE-ISS067-T01 实际完成内容、验收证据与限制。

它解决什么问题：交付可追溯，状态最高 in-review，建议 PM 复核后标 done。

# BE-ISS067-T01 交付：会话滑动续期与检索来源均衡展示

| 项目 | 内容 |
|---|---|
| 状态 | in-review（建议 PM 标 done 前待 QA/PD 验收） |
| 关联 Issue | [ISSUE-067](../../issues/ISSUE-067.md) |
| 任务卡 | [../tasks/ISS067-SESSION-LOCK-RAG-DOCX-DEGRADE.md](../tasks/ISS067-SESSION-LOCK-RAG-DOCX-DEGRADE.md) |
| 验证记录 | [../testing/iss067-session-lock-rag-docx-degrade-2026-12-01.md](../testing/iss067-session-lock-rag-docx-degrade-2026-12-01.md) |

## 实际修改（含 Review 收尾）

1. `platform_security.py`：`SESSION_TOUCH_MIN_INTERVAL_SECONDS`(60s)、`session_touch_due`、`touch_session`。
2. `domain.py authenticate`：滑动续期，`touch: bool = True` 显式可控；续期优先走仓储 `touch_session` 定向写入。
3. `main.py current_user`：`GET /api/v1/notifications*` 被动轮询路由 `touch=False`（CWE-613）；SSE 生成流、编辑保存与其他真实操作照常续期，未放行全部 GET。
4. `memory_repository.py` / `mysql_repository.py`：新增轻量 `touch_session`——内存单点修改 / MySQL 单行 `INSERT ... ON DUPLICATE KEY UPDATE` 写 `demo_state_entry` 的 session_times 行，rev 递增靠既有缓存失效机制保持一致，绝不走全库加载与全量 diff 事务；写失败只告警不阻断（安全方向退化）。
5. `technical_rag.py`：审计 `top` 改为对完整合并结果先 `_balanced_top_entries` 轮转再截取（修正初版「先截 8 条再轮转」仍漏历史命中的缺陷）。

## 验收证据

- `tests/backend/test_iss067_session_lock_docx_degrade.py` 滑动续期 2 项、`test_iss067_review_closure.py` 会话 3 项 + 检索端到端 1 项全部通过。
- 端到端合并→摘要回归：本标 2 + 产品 3 + 手册 3 + 历史 2（历史位于第 9、10 位），审计 top 与 rag_summary 浮层均含历史标书条目。

## 基线同步结论

- PRD v1.8：无需更新——§5.12.1 本就规定「无操作超时」，本次是实现对齐 PRD 语义。
- ROADMAP / ARCHITECTURE：无影响——会话生命周期语义不变，仓储层新增定向写入属既有持久化结构内的实现细化，`demo_state_entry` 表结构未变。
- OpenAPI：`authenticate` 为内部服务方法，无契约变化，`export_openapi.py --check` 通过。

## 限制

- 跨账号接管「填写理由」对话框 UI 未做（后端 409 语义保留）。
- test_password_login 公司密码策略用例失败为 main 基线存量问题，与本任务无关。
