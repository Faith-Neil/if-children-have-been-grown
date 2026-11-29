为什么有这个文件：记录 QA-ISS064-T08 对 ISSUE-064 全部八张任务卡的独立复测、真机冒烟、浏览器证据与 QA 签署意见。

它解决什么问题：防止把单测绿灯、假服务通过或未重启的旧服务当成真实验收；把 main 既有失败、本分支修复与未验证边界分清楚，供 PD 与 PM 决定是否标 done。

# QA-ISS064-T08：ISSUE-064 端到端验收与真机实证交付

| 项 | 内容 |
|---|---|
| 状态 | in-review；QA 只建议不标 done，done 须 PD 产品验收 + 主 Agent 确认 + 人类 PM 核准 |
| Issue | [ISSUE-064](../../issues/ISSUE-064.md) |
| 任务卡 | [QA-ISS064-T08](../tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#qa-iss064-t08) |
| 代码说明 | 无独立业务代码说明：本卡新增的测试代码（`tests/backend/test_iss064_workflow_qc_rag_writing.py`、`frontend/web/e2e/iss064-workflow-qc.spec.ts` 等）随各 BE/FE 卡代码说明记录，原因见下文「代码解释」节 |

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | QA-ISS064-T08 |
| 代码解释 | 无独立代码说明文档。理由：本卡是质量门禁卡，新增内容全部为验证资产（后端测试文件、Playwright spec、真机对比报告），其业务行为已在 BE-ISS064-T01～T04、FE-ISS064-T05～T07 的代码说明中解释；不重复造文档。 |
| 验收 | 后端聚焦回归 84 passed / 1 skipped（最终代码）+ 契约补测 19 passed；前端权威单测 746 passed / 0 failed；tsc exit 0；build 通过；OpenAPI `--check` 100% consistent；治理检查通过（934 份文档）；Playwright iss064-workflow-qc 7/7 通过；8710 重启后真实 MySQL 持久化冒烟通过；真机 RAGFlow 两轮对比报告已登记 [D-1136](../DOCUMENT_INDEX.md)。全量后端回归失败清单逐条对照干净 main 基线，结论见下。 |
| 项目进度 | ISSUE-064 八张卡均 in-review；本卡完成后仍不标 done——按纪律需 PD 产品验收、主 Agent 确认、人类 PM 核准。 |
<!-- task-delivery:end -->

## 关联与状态

- 日期、里程碑、Issue、任务卡：2026-11-30；无里程碑变更；[ISSUE-064](../../issues/ISSUE-064.md)；[QA-ISS064-T08 任务卡](../tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#qa-iss064-t08)。
- 分支、提交、PR：分支 `feat/iss-064-workflow-qc-rag-writing`；PR #60 已创建（未合并）：https://github.com/Faith-Neil/if-children-have-been-grown/pull/60 。
- 本地验收状态：见下述逐项证据。
- 合入 / 发布状态：未合入、未发布。

## 验证证据逐项记录

### 1. 后端聚焦回归（最终代码）

命令：`PYTHONIOENCODING=utf-8 .venv/Scripts/python.exe -m pytest tests/backend/test_iss064_workflow_qc_rag_writing.py tests/backend/test_technical_rag.py tests/backend/test_technical_quality.py tests/backend/test_knowledge_base.py tests/backend/test_technical_assistant.py tests/backend/test_technical_coverage_view.py tests/backend/test_technical_constraint_check.py -q --tb=short -p no:cacheprovider`

结果：**84 passed, 1 skipped**（146.91s，证据 `.audit/iss064-focused-final.log`，工作区外诊断不入库）。skip 为真实服务门控用例，非失败。

section_key 契约补测：`tests/backend/test_technical_assistant.py` 含 `test_rewrite_section_returns_checked_candidate` 新增断言（rewrite 候选按标题或节键请求都必须回传 `section_key`），与 iss064 套件合计 **19 passed**（118.17s）。

### 2. 前端权威单测 / 类型 / 构建

- `pnpm --dir frontend/web test`：**746 passed / 0 failed / 0 skipped**（section_key 修复后复跑确认）。
- `pnpm --dir frontend/web exec tsc -b --noEmit`：exit 0。
- `pnpm --dir frontend/web build`：通过（chunk >500k 体积提示为既有现象，与本 Issue 无关）。

### 3. Playwright 浏览器证据

`pnpm exec playwright test --config e2e/playwright.config.ts iss064-workflow-qc`：**7/7 通过**（1.1m，真实 Chromium + 真实后端内存模式 + 进程内假模型分类响应）：

1. 页签顺序固定为 概览→招标文件→编辑台→覆盖视图→检查与导出→项目设置（3.2s）；
2. 招标文件解析成功出现下一步按钮、解析过程不自动跳页（7.0s）；
3. 编辑台确认目录后显示「下一步：进入覆盖视图质检」、不再有直达导出按钮（3.2s）；
4. 覆盖视图质量核对台展开 8 条规则、命中跳编辑台预填指令、单节 `{section}` 与批量 `{sections:[...]}` 重生成载荷正确（28.7s）；
5. 写作助手光标跟随当前节、候选三种写回入口齐备（4.6s）；
6. 写作助手候选替换当前节正文经预览写入、撤销后正文恢复（5.1s）——**本节键缺陷修复后的关键闭环证据**；
7. 覆盖视图下一步恒为「下一步：前往检查与导出」（2.1s）。

全量 Playwright（57 用例）由 Wave 3 子代理实测：51 passed / 2 skipped / 4 failed；4 项失败均复核为与本分支无关的既有问题（password-login 超时、review-regressions 文案、responsive-audit 与 selection-rewrite 在套件并发下 flaky、隔离运行均通过），其中 review-regressions 的 500 文案不再外露一点建议另立 Issue 由产品裁决，不在本分支扩大改动。

### 4. OpenAPI 契约与治理

- `python backend/bid-core/export_openapi.py --check`：`[OK] OpenAPI contract (demo-v1.json) is 100% consistent with running FastAPI application.`
- spec diff 人工复核：新增路径仅 `/api/v1/projects/{project_id}/technical-sections/apply`；新增 schema 仅 `TechnicalQualitySectionHit`/`TechnicalSectionApplyRequest`/`TechnicalSectionApplyResult`；`CoverageRow`/`ResponseTask` 仅新增 `verify_warnings`/`dismissed_warnings_count` 声明；`GenerateRequest` 仅新增 `sections`；零删除、零意外变更。
- `node scripts/check-project-governance.cjs`：治理检查通过（934 份 Markdown、533 项任务、64 项 Issue）。

### 5. 8710 真机冒烟（重启后真实服务）

- 重启方式：沿用原 uvicorn 命令行，环境从原进程完整迁移（`ICG_DATABASE_URL`/`ICG_REQUIRE_MYSQL=1`/`ICG_SECRET_KEY`/`ICG_ALLOW_DEMO_LOGIN=0` 等），未新建配置。
- `GET /health`：`{"status":"ok","repository":"mysql","persistent":true,"healthy":true,"effective_model":"company_real"}`。
- 登录：`alpha-manager`、`alpha-company-admin`、`platform-admin` 真实账号均登录成功（`ICG_ALLOW_DEMO_LOGIN=0` 下凭据登录）。
- 数据完整：项目列表返回重庆中烟等真实项目；`technical-sections/apply` 端点按契约校验（非法载荷 422）；模型配置列表读取正常（5 条 alpha 公司配置）。
- 模型链路：`POST /api/v1/model-configs/{id}/test` 经服务端真实调用内网 `192.168.0.246:11434` 实测通过——`qwen3:30b-a3b-instruct-2507-q4_K_M` `{"ok":true}` 18.8s（含冷加载）、`qwen3.5:9b` `{"ok":true}` 8.9s；证明 `ICG_SECRET_KEY` 解密、provider 解析、`trust_env=False` 内网直连与真实模型往返全链路在重启后的服务上可用。
- 内网模型服务器直连探活：`/api/version` 应答 `0.40.9`；`qwen3.5:27b` 冷加载实测 **18.05s**、eval 2.3s——印证 30B 级模型冷加载远超普通 JSON 调用超时的设计判断，SKELETON_CALL 420s 裕量充足。

### 6. RAGFlow 优化前后对比

完整数据见 [ISSUE-064 RAGFlow 检索调优真机前后对比](../testing/iss064-ragflow-retrieval-tuning-2026-11-30.md)（D-1136）。关键数字：

| 指标 | 调优前 | 调优后（第二轮复测） |
|---|---|---|
| full-chain history Query 平均长度 | 基线 | 缩短 35.3%（第一轮口径 47.7%，差异原因报告有述） |
| tender / history / materials 有效命中 | 8/8、8/8、7/8 | 8/8、8/8、8/8 |
| history 最终合并负分样本 | 8/8 含负分 | 0/8 |
| 外项目专名正文残留 | — | 0/22（文件名仍有 14/22 带旧客户名，已记限制） |
| materials 0.25 自适应重试 | 从未触发（`skipped` 判定 bug） | 真实触发（3 探针实测 `[0.35, 0.25]` 调用序列） |
| raw 宽口径噪声（history） | 32.4% | 35.2%（未根治，应用层过滤兜底） |

诚实结论：本轮调优是**安全性、候选清洁度与 materials 零命中重试机制的改进**，不是检索相关性全面提升；44.5% 碎片基线因调优前完整快照未保留无法用同一分母复算，报告如实保留该限制。

### 7. 全量后端回归与 main 既有失败分流

全量回归命令：`python -m pytest tests/backend --tb=short -q`（最终代码）。结果：**1581 passed / 84 failed / 55 skipped**（1:07:16，日志 `.audit/iss064-full-regression-final.log`，工作区外）。

84 项失败逐条对照干净 main 基线（`4bf1a56` worktree 同批 nodeid 复跑）结论：

- **81/84 在干净 main 上同样失败**——属 main 既有失败簇（如 test_reference_flow 9 项、test_dict_config_rbac_glue 7 项、test_technical_sources 5 项、test_merge_checklist 5 项、test_export_batch 5 项、test_assistant_kb_sessions 3 项、test_ai_snippet_retrieval 等），与本分支无关，建议另立清淤 Issue；
- **3/84 在基线通过、在本分支失败**，已全部闭环处理：
  1. `test_readonly_member_writes`——**真分支缺陷**：新增 `technical-sections/apply`（及 rewrite）端点在章节不存在时先 404 后 403，只读成员泄露资源状态；已修复为 `require_project_writer` 先于存在性检查，修复后测试通过；
  2. `test_kb_admin`——T02 任务卡刻意契约变更（history/materials profile `chunk_token_cap` 1100→900、`hierarchy` 3→2），测试期望过时；已按新契约更新，14 项全绿；
  3. `test_v1_lease`——顺序污染型 flaky：本分支隔离运行通过，基线 84 选集运行亦失败，非代码回归。

净结论：**本分支引入的回归为 1 项（只读成员 403/404 顺序），已在提交前修复并有测试证据；其余全部为 main 既有失败或刻意契约更新**。

### 7.5 PR #60 Devin Review 六项清零（2026-11-30 第二轮）

PR #60 收到 Devin Review 6 项意见（2 Critical + 3 Bug + 1 Investigate），本轮逐一清零，全部有测试证据：

| 编号 | 问题 | 修复与证据 |
|---|---|---|
| Critical 1 | `technical-sections/apply` 未校验段落锁（CWE-863） | apply 事务内接入与普通编辑一致的 `refuse_locked_change`：锁定段落必须原样保留，否则 409 `PARAGRAPH_LOCKED`；回归 `test_apply_rejects_overwriting_locked_paragraph`（有写权成员覆盖他人锁定段落被拒）通过 |
| Critical 2 | 编辑租约仅在收到令牌时校验（CWE-862） | 改为与 `commit_version` 一致的无条件强校验：schema 层 `lease_token` 必填，事务内 `_lease` 核验会话一致性；回归 `test_apply_rejects_missing_or_foreign_session_lease` 覆盖未传令牌 422、同账号另一会话持锁 423、持锁本人可写三种场景 |
| Bug 3 | 撤销助手写入可覆盖后续人工修改 | 前端撤销记录保存 `applied_revision` 与写入后节正文、编辑器有未提交修改时禁用撤销；撤销请求携带 `applied_revision`+`expected_current_body`，后端事务内校验（A→助手B→人工C 时 409 `UNDO_CONFLICT` 拒绝覆盖）；回归 `test_undo_rejected_after_human_modification_but_allowed_when_untouched` 通过 |
| Bug 4 | 候选与写入模式脱绑（选区改写可误替换整节） | 面板在生成前显式选择写入模式（替换当前节正文/替换选中片段/在光标处插入）；候选与生成时 mode/section_key/选区强绑定，任一变化即作废需重新生成；预览与应用只有与生成模式一致的单一入口；前端单测 `bindingChanged`/`candidateMatchesBinding` 9 项断言通过 |
| Bug 5 | 选区/光标偏移用截断序列化量长度，加粗/表格/列表处错位 | 废除截断算法，改为完整文档序列化同趟产出 ProseMirror 位置→Markdown 偏移映射表（`serializeDocWithMapping`/`pmPositionToMarkdownOffset`），文档不可变缓存复用；`tests/unit/paper-offset-mapping.test.mjs` 用真实 ProseMirror schema 交叉校验位置算术，覆盖「**巡检记录** 中选『检』替换不伤『录』」、表格单元格、列表项选区与光标插入共 5 项全绿 |
| Investigate | `issues/ISSUE-064.md` 证据链接过期 | 已替换「关联 PR 待创建」「验证记录待补」文案，链接 PR #60、`docs/delivery/QA-ISS064-T08.md`、`docs/testing/iss064-ragflow-retrieval-tuning-2026-11-30.md`，保持 in-review 并单列待 QA/PD/PM 签署项 |

本轮回归证据：`test_iss064_workflow_qc_rag_writing.py` 13/13、`test_technical_assistant.py`+`test_readonly_member_writes.py`+`test_paragraph_locks.py`+`test_lock_autocommit.py` 23/23、前端 `pnpm test` 755/755、`tsc -b --noEmit` 零错误、OpenAPI 导出一致。`UNDO_CONFLICT` 已按冻结表流程登记入 409 错误码组。

### 7.6 PR #60 Review 第三轮六项清零（2026-11-30 封板）

| 编号 | 问题 | 修复与证据 |
|---|---|---|
| 1 | 选区终点吞加粗闭合符 | `pmPositionToMarkdownOffset` 边界三分（start/end/caret）：选区终点在格式切换边界取前段终点、绝不吞入尾部 `**`/`</u>`；PaperEditor 选区与光标全部走全量映射表，无旧截断逻辑残留；`paper-offset-mapping.test.mjs` 新增完整加粗词、句尾加粗、普通文本紧邻加粗、下划线、跨边界选区共 5 项回归，10/10 全绿 |
| 2 | CRLF 候选写入后无法撤销 | apply 落库后从实际落库内容用 `section_body` 重提 `after_body`（LF 规范逐字一致）；新增 `test_crlf_candidate_applies_then_undo_succeeds`（CRLF 写入→立即撤销成功 + 人工再改后 409 UNDO_CONFLICT 对照）与 `test_undo_after_editing_other_section_keeps_both_bodies_correct`（仅改另一节后撤销本节，两节正文均正确），聚焦套件 15/15 |
| 3 | 无小节章节发送按钮被锁死 | `selectionModeBlocked` 抽为 core 纯函数并加 `sectionMode` 守卫：整章模式不消费 applyMode，残留 replace_selection 不再锁发送；core 单测 4 项断言通过 |
| 4 | ISSUE-064 残留占位 | 「待 QA-ISS064-T08 复核/执行」全部替换为实际证据链接；过期「取证边界」节重写为当前事实；复核记录追加本轮行；保持 in-review 与待签署项 |

### 8. QA 签署表

| 卡ID | 结论 | 证据 | 是否建议 PM done |
|---|---|---|---|
| BE-ISS064-T01 | 部分通过 | SKELETON_CALL 420s/重试 cause 链/熔断识别/权限矩阵有聚焦测试；冷加载有 18.05s 直连实证；但 8710 上完整目录重跑真机演示未执行 | 否（建议 PD 复核后由 PM 决定；真机目录重跑可补录） |
| BE-ISS064-T02 | 部分通过 | 真机两轮对比报告 D-1136；安全性/清洁度/自适应重试机制改进实证充分；raw 噪声与 Query 碎片未根治 | 否（报告自身建议部分通过，遗留问题入 backlog） |
| BE-ISS064-T03 | 通过（单元/契约层） | 动态质量 8 条契约、批量节重生成、叶子对齐有聚焦测试与真实 MySQL 探针形态验证 | 待 PD 产品验收后建议 |
| BE-ISS064-T04 | 通过（单元/契约层） | apply 事务/409/423/快照/撤销契约测试；section_key 契约回归测试 | 待 PD 产品验收后建议 |
| FE-ISS064-T05 | 通过 | 746 前端单测 + Playwright 用例 1/2/3/7 浏览器证据 | 待 PD 产品验收后建议 |
| FE-ISS064-T06 | 通过 | Playwright 用例 4 质检台/命中跳转/单节批量载荷浏览器证据 | 待 PD 产品验收后建议 |
| FE-ISS064-T07 | 通过 | 节键缺陷修复 + 契约断言 + Playwright 用例 5/6 预览写入撤销闭环 | 待 PD 产品验收后建议 |
| QA-ISS064-T08 | 本卡 | 本文件 | 不适用 |

QA 不自行标 done；以上「待 PD 产品验收后建议」表示 QA 层面未发现反对证据，最终由 PD/主 Agent/PM 按纪律签署。

## 项目进度

ISSUE-064 八张卡全部到达 in-review 并具备交付文档；本卡完成独立复测与签署意见。剩余：PR #60 创建与人类评审、PD 产品验收、PM 最终标 done；真机完整写标链路（真实模型逐节生成到导出）建议作为独立验收活动补录。

## 文档与 Issue 同步

| 对象 | 更新或无影响的理由 |
|---|---|
| PRD | 无影响：本 Issue 为主流程体验与质量内建改造，不改变 PRD MVP v1.8 的功能边界；gap 覆盖度不变。 |
| ROADMAP | 无影响：不新增里程碑。 |
| ARCHITECTURE | 无影响：未引入新服务或新上下文边界；质量台/助手落库均在既有 editor/project 域与 bid-core 上下文内。 |
| Issue 看板/详情 | 已同步：ISSUE-064 登记 in-review，验收证据以本文件为准。 |
| TASK_BOARD / PROJECT_STATUS | 已同步：八张卡交付列已链接交付文档；PROJECT_STATUS 由治理登记维护。 |
| DOCUMENT_INDEX | 已同步：D-1136～D-1150 登记对比报告与七卡交付/代码说明；本文件登记为 D-1151（待索引更新后生效）。 |

## 风险与后续

1. 真机完整写标链路（真实 30B 逐节生成、质检、导出两卷）未在本轮执行；模型服务器此前有崩溃史（见 `.audit` 诊断，工作区外），建议 PD/PM 验收时安排一次受控真机演示。
2. RAGFlow raw 噪声未根治、Query 长尾碎片、tender 相关性不稳定、materials 覆盖薄——已在 T02 交付与对比报告登记，建议另立优化 Issue。
3. 409/423 并发写入的端到端浏览器证据未收口（单元契约已覆盖）。
4. main 既有失败簇（assistant_kb_sessions/technical_sources/export_template 等）建议另立清淤 Issue，不在本分支扩大改动。
5. review-regressions 中工作区 500 文案不再外露一点，建议产品裁决是刻意降级还是回归。
