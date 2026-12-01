为什么有这个文件：定义 ISSUE-067 三张任务卡，集中承载会话续期、DOCX 降级与前端容错/展示修复。

它解决什么问题：任务卡与看板双向一致，避免只登记看板缺少卡定义。

# ISS067：会话滑动续期、检索来源纠偏与知识库 DOCX 降级任务卡

<!-- governance-baseline:start -->
| 项目 | 内容 |
|---|---|
| 治理版本 | g1.1 |
| 更新日期 | 2026-12-01 |
| 关联 Issue | ISSUE-067 |
<!-- governance-baseline:end -->

<a id="be-iss067-t01"></a>
## BE-ISS067-T01：会话滑动续期与检索来源均衡展示

| 项目 | 内容 |
|---|---|
| 状态 | in-review |
| 优先级 | P0 |
| 关联 Issue | [ISSUE-067](../../issues/ISSUE-067.md) |
| 输入 | PRD v1.8 §5.12.1 无操作超时语义；真机重复登录审计证据 |
| 目标 | 认证通过即滑动续期（节流写库），活跃使用不掉线；rag_summary 来源轮转均衡 |
| 涉及路径 | `backend/bid-core/icg/domain/platform_security.py`、`domain.py`、`technical_rag.py`、`tests/backend/test_iss067_session_lock_docx_degrade.py` |
| 验收 | AC-01、AC-03（见 Issue） |
| 交付 | [docs/delivery/BE-ISS067-T01.md](../delivery/BE-ISS067-T01.md) |

<a id="be-iss067-t02"></a>
## BE-ISS067-T02：知识库 DOCX 原生降级与转换探测增强

| 项目 | 内容 |
|---|---|
| 状态 | in-review |
| 优先级 | P0 |
| 关联 Issue | [ISSUE-067](../../issues/ISSUE-067.md) |
| 输入 | 本机与三机无 LibreOffice 硬阻断证据；deploy/Dockerfile 已预装核查 |
| 目标 | 合法 .docx 降级原生上传+提示；坏件/老式 doc 严格 422；ICG_SOFFICE_PATH 探测；重建链路同口径 |
| 涉及路径 | `backend/bid-core/icg/domain/office_pdf.py`、`kb_admin.py`、后端测试 |
| 验收 | AC-04～AC-07 |
| 交付 | [docs/delivery/BE-ISS067-T02.md](../delivery/BE-ISS067-T02.md) |

<a id="fe-iss067-t03"></a>
## FE-ISS067-T03：编辑锁写入容错、检索标签纠偏与降级提示展示

| 项目 | 内容 |
|---|---|
| 状态 | in-review |
| 优先级 | P0 |
| 关联 Issue | [ISSUE-067](../../issues/ISSUE-067.md) |
| 输入 | 同账号挤锁 409 裸抛取证；浮层错标取证 |
| 目标 | 写入内核同账号自动接管；ragSourceLabel 对齐后端 kind；上传降级警示条 |
| 涉及路径 | `frontend/web/src/editor/EditorPage.tsx`、`project/CoverageView.tsx`、`project/coverage-live.ts`、`library/KnowledgeBaseAdminPage.tsx`、`frontend/web/tests/unit/coverage-live.test.mjs` |
| 验收 | AC-02、AC-03、AC-08 |
| 交付 | [docs/delivery/FE-ISS067-T03.md](../delivery/FE-ISS067-T03.md) |
