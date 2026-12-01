为什么有这个文件：登记真机验收发现的会话硬墙踢下线、编辑锁同账号接管裸报错、覆盖视图检索来源错标与本标遮蔽历史命中、知识库 Word 上传无 LibreOffice 硬阻断四项问题。

它解决什么问题：集中验收四块影响真实使用与三机部署的缺陷，避免分散修复缺少统一追溯。

# ISSUE-067：会话滑动续期、编辑锁同账号接管容错、检索来源展示纠偏与知识库 DOCX 原生降级

| 项目 | 内容 |
|---|---|
| Issue ID | ISSUE-067 |
| 类型 | bug |
| 优先级 | P0 |
| 状态 | in-review |
| 登记日期 | 2026-12-01 |
| 最后更新日期 | 2026-12-01 |
| revision | session-lock-rag-docx-degrade-r1 |
| 关联 Task | [BE-ISS067-T01](../docs/tasks/ISS067-SESSION-LOCK-RAG-DOCX-DEGRADE.md#be-iss067-t01)、[BE-ISS067-T02](../docs/tasks/ISS067-SESSION-LOCK-RAG-DOCX-DEGRADE.md#be-iss067-t02)、[FE-ISS067-T03](../docs/tasks/ISS067-SESSION-LOCK-RAG-DOCX-DEGRADE.md#fe-iss067-t03) |
| 关联 PR | 待创建 |
| 本地验收 | 见验证记录 |
| 合入 | 未合入 |
| 发布 | 未发布 |
| 交付说明 | [BE-ISS067-T01](../docs/delivery/BE-ISS067-T01.md)、[BE-ISS067-T02](../docs/delivery/BE-ISS067-T02.md)、[FE-ISS067-T03](../docs/delivery/FE-ISS067-T03.md) |
| 代码 / 流程解释 | [BE-ISS067-T01](../docs/code/BE-ISS067-T01.md)、[BE-ISS067-T02](../docs/code/BE-ISS067-T02.md)、[FE-ISS067-T03](../docs/code/FE-ISS067-T03.md) |
| 验证记录 | [ISSUE-067 验证记录](../docs/testing/iss067-session-lock-rag-docx-degrade-2026-12-01.md) |

## 现象与证据

1. 会话从登录时刻起算硬墙过期（`session_expired` 用登录时间比较），持续操作、模型生成正文期间也被踢下线；PRD v1.8 §5.12.1 明确「会话无操作超过 session_timeout_minutes 后失效」，应为滑动 idle 超时。MySQL 安全审计佐证：alpha-manager 2026-12-01 一天内被迫重复登录 3 次。
2. 「服务方案」章编辑锁被本人另一登录会话持有时，点「保存草稿/提交本节」裸抛 409「接管前必须填写理由」；静默进入路径已有同账号自动接管容错（`EditorPage.acquire`），但写入内核 `writeDraftWith`/`writeCommitWith` 裸调 `acquireLock(null)` 无此容错。取证：lock.takeover 审计 reason=「同一账号回到本节」证明同账号挤锁真实发生。
3. 覆盖视图「知识库检索」浮层：①后端 `dataset_kind=materials`（复数）与子库 products/manuals/fault_cases 前端只认单数 `material`，全部兜底错标「本标」；②`rag_summary` 只截取 merged 前 3 条，本标切片恒排最前，历史标书命中（第 4-6 位）永不可见。真机审计显示历史命中真实存在（乐山医院 Oracle 维保、甘肃农信等，相似度 0.42-0.47）。
4. 知识库上传历史标书/资料 `.docx` 时，环境未装 LibreOffice/Word 即硬 422「这份 Word 没能转成 PDF」阻断；本机与三台内网服务器均无 LibreOffice 时完全无法上传。部署镜像 `deploy/Dockerfile` 核查结果：已预装 `libreoffice-writer` 与 `fonts-noto-cjk`，无需补充。

## 影响与分流

- 影响范围：`platform_security.py`、`domain.py`、`office_pdf.py`、`kb_admin.py`、`technical_rag.py`、`EditorPage.tsx`、`CoverageView.tsx`、`coverage-live.ts`、`KnowledgeBaseAdminPage.tsx`、前后端测试与治理文档。
- 本次处理范围：确定性修复并补回归；最高仅 in-review，不标 done/closed。
- 不处理范围：不合并 PR；不触碰 `.audit/`；跨账号接管的「填写理由」对话框 UI 不在本轮（后端 409 语义保留，前端原样报错）；test_password_login 的公司密码策略用例失败为 main 基线存量问题，与本 Issue 无关。
- 依赖：PR #62 已合入 main（605acc1），本 Issue 分支基于该 main。

## 实施任务与互链

| Task ID | 输入与目标 | 涉及路径 | 验收 | 当前状态 |
|---|---|---|---|---|
| [BE-ISS067-T01](../docs/tasks/ISS067-SESSION-LOCK-RAG-DOCX-DEGRADE.md#be-iss067-t01) | 会话滑动续期 + 检索来源均衡展示 | `backend/bid-core/icg/domain/platform_security.py`、`domain.py`、`technical_rag.py`、`tests/backend/test_iss067_session_lock_docx_degrade.py` | AC-01、AC-03 | in-review |
| [BE-ISS067-T02](../docs/tasks/ISS067-SESSION-LOCK-RAG-DOCX-DEGRADE.md#be-iss067-t02) | 知识库 DOCX 原生降级、坏件/老式 doc 严格 422、soffice 探测增强 | `backend/bid-core/icg/domain/office_pdf.py`、`kb_admin.py`、后端测试 | AC-04～AC-07 | in-review |
| [FE-ISS067-T03](../docs/tasks/ISS067-SESSION-LOCK-RAG-DOCX-DEGRADE.md#fe-iss067-t03) | 编辑锁写入路径同账号容错、检索来源标签纠偏、降级提示展示 | `frontend/web/src/editor/EditorPage.tsx`、`project/CoverageView.tsx`、`project/coverage-live.ts`、`library/KnowledgeBaseAdminPage.tsx`、前端测试 | AC-02、AC-03、AC-08 | in-review |

## 验收条目

| 编号 | 可检查的完成条件 | 结果与证据 |
|---|---|---|
| AC-01 | 活跃使用会话超过超时时长仍有效；无操作超时才过期；续期按最小间隔节流写库 | 通过：`test_session_sliding_expiration_keeps_active_user_alive`、`test_authenticate_slides_session_activity` |
| AC-02 | 锁在本人另一会话时，保存草稿/提交本节自动接管不再裸抛 409；锁在他人名下仍报错 | 通过：writeDraftWith/writeCommitWith 接入 acquireForWrite 同账号容错 |
| AC-03 | 检索浮层 materials 族正确标「资料库」、history 标「历史标书」；命中过多时各类来源轮转均衡展示不被本标遮蔽 | 通过：`ragSourceLabel` 单测与 `_balanced_top_entries` 后端均衡选取 |
| AC-04 | 无 LibreOffice/Word 时合法 .docx 降级原生解析上传成功，响应带非阻断降级提示，历史标书脱敏链完整生效 | 通过：`test_valid_docx_degrades_to_native_upload_with_notice_when_conversion_unavailable`、`test_history_docx_degrade_preserves_desensitization_chain` |
| AC-05 | 损坏/假 .docx 严格 422（INVALID_DOCX）；老式 .doc 422 且提示另存 .docx/.pdf 或安装 LibreOffice | 通过：`test_corrupt_docx_still_rejected_422`、`test_legacy_doc_blocked_with_actionable_422` |
| AC-06 | 转换器可用时仍优先 Word→PDF DeepDOC 路径 | 通过：`test_converter_path_still_preferred_when_available` 与存量 `test_doc_upload_is_converted_before_ragflow_upload` |
| AC-07 | ICG_SOFFICE_PATH 环境变量优先探测；重建迁移链路同一分级口径 | 通过：`test_soffice_env_path_is_honored`；`_migration_upload` 同步分级 |
| AC-08 | 上传降级后前端展示非阻断警示说明 | 通过：KnowledgeBaseAdminPage conversion_notice 警示条 |

## Review 收尾（2026-12-01 第二轮）

Devin Review 扫出 10 项（2 Critical + 3 Bug + 5 Investigate），本轮一次性清零：

| 项 | 处理 |
|---|---|
| 通知轮询续期会话（CWE-613） | `authenticate(touch=)` 显式可控，`GET /api/v1/notifications*` 被动轮询不续期；3 项新回归 |
| 续期全库加载性能雷 | 仓储层 `touch_session` 定向单行 upsert，绝不走全量 diff 事务；间谍测试验证 |
| DOCX 解压无上限 + 正文 XML 不校验（CWE-409） | 三重上限 + 压缩比熔断 + 流式累计 + XXE 禁 DTD/ENTITY + 根节点校验；4 项新回归 |
| 重建降级沿用旧 .pdf 文件名/MIME | `_migration_upload` 重建 `.docx` 名 + DOCX MIME；单测覆盖 |
| 检索均衡轮转在截断后执行 | 改为对完整合并结果先轮转再截取；端到端合并→摘要回归 |
| 写入撞锁依赖过期持锁人快照 | 前端新增 `lock-takeover.ts`，撞锁后先刷新服务端实时锁状态再决策；7 项前端回归 |
| 上传审计缺降级诊断 | `fallback_reason` 结构化写入审计与索引（converter_missing/timeout/exit_failed） |
| 降级脱敏断言不足 | 强化为真实内容替换断言：合成机构名消失、`[某甲方]` 占位符存在 |
| 治理文档进度与基线同步结论 | 三份交付文档补齐 PRD/ROADMAP/ARCHITECTURE 影响结论，状态保持 in-review |

### 基线同步结论

- PRD v1.8：无需更新——所有修复均为实现对齐既有 PRD 语义（§5.12.1 无操作超时、知识库导入约束、涉密红线）。
- ROADMAP：无影响。ARCHITECTURE：部署镜像已含 libreoffice-writer + fonts-noto-cjk（既有），无结构变化。
- OpenAPI：`export_openapi.py --check` 通过，无契约漂移。

## 封板轮（2026-12-01 第三轮）

第二轮 Review 5 项清零：MySQL 续期改 SELECT FOR UPDATE 行级原子合并（不再整行覆盖、时间戳单调不回退，真实 MySQL 双实例回放验证）；DOCX 资源预算校准为 2000 条目/256MB/64MB 且压缩比熔断仅针对 ≥1MB 成员，over_budget 与 corrupt 明确分流；普通编写人同账号另一会话带理由可接管（跨账号限制不变）；fallback_reason 先于索引持久化赋值落盘；tender_remote 测试替身兼容 diag。状态保持 in-review。

### 第三轮收口（2026-12-01 Review 清零）

- 前端失锁冻结：心跳确认锁被接管后进入 lockLost 冻结态，自动取锁门禁严禁静默回抢，显式「重新接管并加载最新草稿」按钮 + `planResumeRecovery` 保证服务端更新草稿绝不
被旧窗口覆盖；新增 8 项前端回归。
- 并发写零 409：`session_times` 乐观更新冲突改为行级合并重试，登录/注销与并发续期交错时不再 409、双方会话时间戳均不丢失（真实 MySQL 验证）。
- 重建链路与上传链路同一 over_budget/corrupt 分流；压缩比熔断测试断言收紧为严格 over_budget。
- 验证记录：`docs/testing/iss067-session-lock-rag-docx-degrade-2026-12-01.md` 第三轮收口章节。

### 第四轮补丁（2026-12-01 Review 清零收尾）

- session_times 合并后同步内存快照，杜绝下一事务旧快照回退（真实 MySQL 双实例 + 真实登录验证）。
- 测试清理改令牌级，不动共享行。
- 恢复编辑：过期草稿不参与正文抉择、版本/序号/指纹同步统一裁决，4 项新前端回归。
