为什么有这个文件：记录 ISSUE-067 的验证方式、结果与局限。

# ISSUE-067 验证记录（2026-12-01）

| 项目 | 内容 |
|---|---|
| 关联 Issue | [ISSUE-067](../../issues/ISSUE-067.md) |
| revision | session-lock-rag-docx-degrade-r1 |

## 验证结果

| 门禁 | 结果 |
|---|---|
| `tests/backend/test_iss067_session_lock_docx_degrade.py` | 9 passed / 0 failed |
| 受影响后端回归（test_kb_admin、test_iss059_backend_hotfix、test_tender_remote_parse、test_knowledge_base、test_application_session、test_password_login） | 90 passed / 1 failed / 3 skipped；唯一失败 `test_company_password_policy_applies_on_next_change_only` 经 main 基线 worktree 复现同样失败，属存量问题与本分支无关 |
| 前端全量 `pnpm --dir frontend/web test` | 772 passed / 0 failed（含新增 ragSourceLabel 单测） |
| `pnpm --dir frontend/web exec tsc -b --noEmit` | 通过 |
| `pnpm --dir frontend/web build` | 通过 |
| `python backend/bid-core/export_openapi.py --check` | 100% consistent |
| `node scripts/check-project-governance.cjs` | 通过 |
| `git diff --check` | 通过 |
| 本地 `/health` | healthy: true, persistent: true, repository: mysql |

## 逐项验收映射

- AC-01：`test_session_sliding_expiration_keeps_active_user_alive`（活动滑动后续命、idle 超时仍过期、60s 节流）、`test_authenticate_slides_session_activity`（真实 authenticate 滑动 service_stores 时间戳）。
- AC-02：writeDraftWith/writeCommitWith 换用 `acquireForWrite`——同账号另一会话持锁时自动以「同一账号回到本节」接管；他人持锁原样报错。
- AC-03：`ragSourceLabel` 前端单测 9 断言；后端 `_balanced_top_entries` 轮转均衡（上限 6）。
- AC-04：`test_valid_docx_degrades_to_native_upload_with_notice_when_conversion_unavailable`、`test_history_docx_degrade_preserves_desensitization_chain`。
- AC-05：`test_corrupt_docx_still_rejected_422_when_conversion_unavailable`（INVALID_DOCX）、`test_legacy_doc_blocked_with_actionable_422_when_conversion_unavailable`（含 .docx/.pdf 与 LibreOffice 出路）。
- AC-06：`test_converter_path_still_preferred_when_available` + 存量 `test_doc_upload_is_converted_before_ragflow_upload`。
- AC-07：`test_soffice_env_path_is_honored`、`test_valid_docx_package_check`；`_migration_upload` 同口径分级。
- AC-08：KnowledgeBaseAdminPage 上传后 conversion_notice 非阻断 warning 条。

## 局限

- 跨账号接管「填写理由」对话框 UI 未实现；后端 409 语义保留。
- 本机无 LibreOffice，降级路径经 monkeypatch 模拟转换不可用验证；部署镜像已含 libreoffice-writer + fonts-noto-cjk（既有），三机实测留待部署窗口按 deploy/README 核验命令执行。
- 会话滑动在 MySQL 持久化下每会话每分钟最多一次写库，负载可忽略；SSE 长连接期间无其他操作时仍按 idle 计时，属 PRD 语义内行为。

## 第二轮 Review 收尾验证（2026-12-01）

| 门禁 | 结果 |
|---|---|
| `tests/backend/test_iss067_review_closure.py`（新增 13 项） | 会话 3 项（轮询不续期/闲置过期/定向写入）、DOCX 安全 4 项（Zip Bomb/坏 XML+零 RAGFlow 调用/XXE/合法件）、迁移文件名 1 项、检索端到端 1 项、审计 fallback_reason 1 项、脱敏内容替换 1 项、转换诊断 1 项 |
| 前端 `lock-takeover.test.mjs`（新增 7 项） | 持锁人变更场景全覆盖 |
| 单测/模拟与三机实测边界 | 降级与诊断路径均为 monkeypatch 模拟转换不可用的单测结论；三台内网服务器真实 LibreOffice 转换路径留待部署窗口按 deploy/README 核验，本节结论不得外推为生产实测 |

## 封板轮 Review 收尾验证（2026-12-01 第三轮）

| 项 | 验证 |
|---|---|
| MySQL 续期行级合并 | `test_iss067_mysql_touch_merge.py`（mysql 标记，真实 MySQL 双实例回放）：甲乙续期 → 全新 Repository 实例（模拟重启空内存）仅为甲续期 → 乙时间戳仍在库中未被抹掉；旧时间戳迟到续期不回退更新的值 |
| DOCX 预算校准 | `test_iss067_final_closure.py`：350 条目多图标书 inspect=ok 且上传/重建均降级成功；高压缩比大成员熔断判 over_budget 而非 corrupt；既有 Zip Bomb/坏 XML/XXE 用例保持通过 |
| 同账号接管放宽 | 普通编写人会话 A 持锁 → 会话 B 无理由仍 409、带理由 200 接管成功；接管他人（manager）锁仍 403 |
| fallback_reason 落盘 | 从持久化索引 read_index 重读条目，顶层 fallback_reason == converter_missing |
| 通知轮询路径核对 | NotificationBell 轮询 URL `/api/v1/notifications/unread-count` 与 `/api/v1/notifications?...` 均命中后端 `/api/v1/notifications` 前缀跳过规则，无漏网轮询接口；mark/open 等 POST 为主动操作照常续期 |
