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

## 第三轮收口（Review 1 Bug + 3 Investigate）

| 项 | 结论 | 证据 |
| --- | --- | --- |
| 失锁冻结（前端） | 心跳续约收到 423 LOCK_LOST 时进入 `lockLost` 冻结态：自动取锁副作用经 `shouldAutoAcquireLock` 纯函数门禁严禁静默抢锁，页面展示「当前章节已在另一窗口接管，编辑已暂停」警示条与显式「重新接管并加载最新草稿」按钮；恢复时 `planResumeRecovery` 对比服务端草稿序号/内容，服务端更新或内容不同一律加载服务端最新版本，绝不把本地过时正文配上新序号覆盖服务端草稿 | `frontend/web/src/editor/lock-recovery.ts`、`useEditorLock.ts`、`EditorPage.tsx`；`tests/unit/lock-recovery.test.mjs` 8 项全过（含双会话 seq5/seq6 场景） |
| session_times 并发 409 | `StateEntryStore.save` 对 `service_store/session_times` 键的乐观更新冲突改为专用合并重试（`_merge_session_times_retry`）：SELECT FOR UPDATE 读库内最新行，本事务新增/推进的令牌按单调 max 合并、删除的令牌（注销/改密）照样删除，重试成功不再抛 409 | `state_entries.py`；真实 MySQL `test_iss067_mysql_touch_merge.py::test_session_times_concurrent_touch_merge_retry_keeps_all_sessions` 通过：并发 touch（甲）+既有（乙）+新增（丙）三方时间戳均不丢 |
| 重建 over_budget 分流 | `_migration_upload` 与上传同一分流：超预算提示「另存为 PDF 或安装 LibreOffice」（DOCX_OVER_BUDGET），不再误报文件损坏 | `kb_admin.py`；`test_iss067_final_closure.py::test_rebuild_over_budget_reports_budget_not_corrupt` |
| 压缩比熔断断言收紧 | 样本构造前置断言解压体积 ≥1MB 且压缩比 >100，`inspect_docx_package` 严格等于 `over_budget`，移除 `ok` 放行 | `test_iss067_final_closure.py::test_over_budget_ratio_bomb_reports_budget_not_corrupt` |

边界不变：全部状态保持 in-review；MySQL 验证使用独立 icg_test 库（共享测试库，测试内做行级清理隔离），真实验收库 icg 未被触碰。

## 第四轮补丁（b4f71f1 引入的 3 Bug + 1 测试清理）

| 项 | 结论 | 证据 |
| --- | --- | --- |
| 合并写回内存快照 | session_times 合并重试成功后立即把合并映射同步回当前内存工作快照，下一事务不再拿旧快照覆盖数据库 | mysql_repository.py transaction 收尾同步；真实 MySQL test_merge_then_real_login_never_regresses_other_instance：冲突合并后真实 auth_login，实例乙推进的 2500.0 时间戳未回退、四方令牌俱在 |
| 测试清理令牌级 | 共享 icg_test 库不再整行 DELETE session_times，仅移除本文件专属测试 token | _reset_session_times_row 改为读行-删测试令牌-写回 |
| 恢复编辑版本/指纹同步 | planResumeSync 统一裁决：过期草稿（base_revision 落后于 revision）绝不参与正文抉择、加载正式正文并保留核对入口；无论保留/加载都同步 latest.revision 与最新草稿序号；有效草稿用其来源指纹、正式正文按提交后同一逻辑刷新项目指纹 | lock-recovery.ts planResumeSync；EditorPage resumeEditing 重接；4 项新前端回归含指定三场景（相同文字 v4 无冲突/不同文字加载 v4+项目指纹/过期草稿加载正式正文） |

domain.py:1095-1096 旧线程确认无需改动：前端失锁冻结（lockLost + shouldAutoAcquireLock 门禁）已生效。
