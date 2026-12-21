为什么有这个文件：记录 BE-ISS083-T03（PR-3 状态机、SSOT 回流、上游三分流、红线台与下线质量 8 条用户面）的实际交付、验收证据、项目进度与同步记录。

它解决什么问题：避免解析未确认却能确认大纲、响应类型多头派生、任务级告警刷屏覆盖行、评分/废标输入混流，以及质量 8 条用户面与 Evidence Gate 双轨并存。

# BE-ISS083-T03 交付说明

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS083-T03 |
| 代码解释 | [BE-ISS083-T03](../code/BE-ISS083-T03.md) |
| 验收 | 定稿 §4.5、§6、S1～S5、S14～S16 落地；新增 8 套 22 例合成/静态测试与 PR #80 封板 13 例回归，`test_iss083_*.py` 154 例全绿；受影响后端套件 302 例全绿；前端 813/813、Playwright 56/1 skipped（目标 spec 7/7）、OpenAPI、smoke 与治理门禁实跑；详见[验证记录](../testing/iss083-pr3-state-machine-ssot-redline-board-2026-12-21.md) |
| 项目进度 | PR-3 本地实现与验证完成，最高 in-review；建议 PM 暂不定 done，待 QA/PD/CI 复核 |
<!-- task-delivery:end -->

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS083-T03 |
| 状态 | in-review |
| 关联 Issue | [ISSUE-083](../../issues/ISSUE-083.md) |
| 实际修改 | PR-0/PR-1/PR-2 遗留 8 处尾项收口；`require_parse_confirmed` 状态机守卫；整卷 `technical_volume` 循环记录与 `generated_unchecked`；矩阵 `routing_state` 与 `effective_response_type` SSOT；`sla_slots` 节级记忆化；评分行 `volume/response_mode` 与废标项五类 `triage`；三栏红线台；覆盖行停止复制任务级告警；质量 8 条用户面退役；前端红线台切换；OpenAPI 与旧测试/E2E 适配 |
| 验收证据 | `pytest -q tests/backend/test_iss083_*.py`：154 passed / 0 failed；受影响后端套件：302 passed / 0 failed；`pnpm --dir frontend/web test`：813 passed / 0 failed；`pnpm --dir frontend/web lint` exit 0；Playwright 56 passed / 1 skipped（`iss064-workflow-qc.spec.ts` 7/7）；`smoke_t06.py` passed=true；OpenAPI `--check` exit 0；治理检查/治理测试/`git diff --check` exit 0 |
| 项目进度 | 本地实现与验证完成，最高 in-review；待 PR CI 与人工复核 |
| 代码解释 | [BE-ISS083-T03](../code/BE-ISS083-T03.md) |
| 验证记录 | [ISSUE-083 PR-3 验证记录](../testing/iss083-pr3-state-machine-ssot-redline-board-2026-12-21.md) |

## 关联与状态

- 日期：2026-12-21；里程碑：ISSUE-083 四阶段收敛 PR-3；任务卡：[ISS083-SYSTEM-CONVERGENCE](../tasks/ISS083-SYSTEM-CONVERGENCE.md#be-iss083-t03)
- 分支 `feat/iss-083-pr3-state-machine-ssot-and-redline-board`，基线 `origin/main @ 6098b1c`（PR #79 合入后）
- 已落提交：Commit 1 `5b0401e`（PR-0/PR-1/PR-2 遗留尾项）；Commit 2 `91fbb03`（状态机、SSOT 与红线台后端核心）；Commit 3 为前端/OpenAPI/测试收口提交；Commit 4 为本文件同步所在的 PR #80 最终封板提交
- 本地验收状态：通过；合入/发布状态：未合入、未发布

## 编码前置影响面核查（任务卡验收条件 3）

- `domain/compliance_rules.py`：R32 等规则消费的是章节/承诺/证据的合规结果，不承担解析确认状态机职责；本卡只在目录确认、大纲确认和技术整卷生成入口统一前置 `require_parse_confirmed`，不改变合规规则判定方向，不重复拦截。
- `domain/chapter_generation.py`：既有 `record_loop` 只服务分章/候选生成路径（`generation_candidate` 等）；PR-3 新增的是整卷完成后的 `technical_volume` 循环事实。`write_volume` 只在整卷（非 `section`/`sections` 局部重生成）时登记，流式快照试写后由 `_apply_technical_volume` 在 live workflow 提交事务内补记，和流式/分章路径无写冲突。

## 完成内容与变更文件

### Commit 1：PR-0 / PR-1 / PR-2 遗留 8 处尾项收口（`5b0401e`）

1. `domain/technical_volume.py`：`normalize_heading_line` 改为只剥离成对行内 Markdown/HTML 格式符（含 `<u>…</u>` 及粗体嵌套），保留未闭合单星脚注；`test_iss083_section_boundary.py` 补回归。
2. `domain/kb_admin.py`：PATCH 仅记录显式提交的非空键并覆写本地 `meta_fields`，未提交键保留原解析标签，显式空串键仍删除；`test_kb_admin.py` 补上传值≠解析值且仅 PATCH `quality_tier` 的回归。
3. `domain/technical_fact_sheet.py:is_scoring_row_text` 与 `domain/evidence_gate.py:sla_baseline_corpus`：评分行判定要求显式分值/权重语义或序号列之外的独立裸数字分值列；服务时限表不再因首列序号 `1` 被当作评分行丢弃。
4. `domain/check_orchestrator.py:release_key`：仅 `hit_key` 非空时纳入放行键；无 `hit_key` 的普通警告保持原键格式，重查不丢人工放行。
5. `domain/commitment_ledger.py`：决定复用绑定稳定来源条款 ID、归一化承诺值与有效基准；同类同值但来源不同的承诺不互相继承批准/拒绝。
6. `domain/library_orchestrator.py` + `domain/evidence_gate.py`：抽取统一挂接资格口径，排除 `reference_only` 与缺少本项目协议的合作方材料；持证声明按实际持有人区分证据侧。
7. `domain/evidence_gate.py:_cert_token_set`：分级资质保留规范化等级，正文声称具体等级时不同等级或无等级证书不能佐证；保留 ISO 编号空白归一化，复核 R26-28 无残留吞字分支。
8. 上述尾项均在既有套件中补精确回归，不扩大 PR-3 业务范围。

### Commit 2：PR-3 后端核心（`91fbb03`）

1. **状态机守卫（§6.1/S14）**：新增 `domain/workflow_guards.py`；`require_parse_confirmed` 接入 `technical_outline.confirm_directory`、`outline_plan.confirm_outline_plan`、`technical_volume.assert_ready` 与流式生成预检，未确认解析统一 409 `PARSE_NOT_CONFIRMED`；`plan_confirmed_effective = parse_confirmed and plan_confirmed` 读时派生，不做数据库批量迁移。
2. **章节循环状态（§6.2/S15）**：整卷生成完成后登记 `record_loop(kind="technical_volume")`；既有未闭环人工问题按指纹重带，不伪装已解决；`human_queue` 对有正文但无 loop 记录的存量章节返回 `generated_unchecked`，并同步 `field_metadata.py`、API schema 与前端循环页。
3. **路由确认口径（§6.3/S16）**：`matrix.routing_state(row)` 成为唯一派生；行确认且已有分卷时同事务补写 `volume_confirmed_at`；`routing_pending` 与 xlsx 分流确认列统一读该口径。
4. **SSOT 回流与记忆化（§6.4）**：整卷生成后、写作助手单节写入后、人工编辑保存后均触发 `refresh_distilled_types`；矩阵行新增 `effective_response_type`、`response_type_source`、`routing_state`；xlsx 响应方式列改用 effective 值；`metric_slots.memoized_sla_slots` 按节正文哈希做有界 LRU 记忆化，返回新 list 且 Slot 不可变，不改变判定结果。
5. **三分流（§6.5/S2）**：`scoring_table.py` 增加通用价格公式检测，评分行 `volume ∈ {technical,business,price}`，价格公式不进技术大纲；预留 `response_mode ∈ {narrative,evidentiary,hybrid}` 读时推断字段。`technical_digest.py` 对废标/否决项打 `triage ∈ {tech_redline,business,qualification,format,unclassified}`，仅 `tech_redline` 进入技术约束与红线台第一类；删除 `technical_quality.COMMERCIAL`。
6. **红线台与质量 8 条用户面退役（§4.5/§6.6/S1/S3/S4）**：新增 `domain/redline_board.py:build_redline_board`，按 `(category,root_cause_code,normalized_fact_key,section)` 聚合三类：技术废标红线/负偏离阻断、跨章核心数值冲突、人工补录与商务拍板；`coverage_rows.verify_warnings` 只保留行级告警，任务级告警进入确认原因与红线台，不再逐行复制；`technical_quality` 用户面字段保留但恒为 `null`，`evaluate_quality` 检测函数保留供底层复用且无用户面调用。

### Commit 3：前端、OpenAPI、测试与旧测试适配（本交付文档同笔）

1. 前端 `CoverageQualityPanel.tsx`/`coverage-quality-core.ts` 从质量 8 条控制台切换为三栏红线台；删除 `task_id` 回填任务告警逻辑；`CoverageView.tsx`/`coverage-qc.ts` 展示 `effective_response_type` 与 `manual/derived` 来源角标，统计与排序同用 effective 值。
2. `EditorPage.tsx`/`EditorAssistantPanel.tsx` 移除质量 8 条入口，`technical-assistant.ts` 接受空质量面板；`ParseTab.tsx`/`TenderTab.tsx` 补齐技术标解析确认入口；`ChapterLoopPage.tsx` 展示 `generated_unchecked`；`shared/types.ts` 同步全部新增字段并保留未知枚举兜底。
3. `spec/openapi/demo-v1.json` 由 `python backend/bid-core/export_openapi.py`（无参写文件）重新导出，`--check` exit 0；强类型 schema 已覆盖红线台、`plan_confirmed_effective`、`generated_unchecked` 以及覆盖行 `effective_response_type`/`response_type_source`。矩阵 `routing_state`、评分行 `volume/response_mode`、废标 `triage` 是运行时只增字段，但对应矩阵/评分/摘要端点仍使用宽松 `additionalProperties` 载荷，契约未为它们新增独立强类型 schema；该边界如实登记，未手改大 spec。
4. 新增 `test_iss083_coverage_no_copy.py`、`test_iss083_parse_guard.py`、`test_iss083_loop_state.py`、`test_iss083_routing_state.py`、`test_iss083_scoring_volume.py`、`test_iss083_digest_triage.py`、`test_iss083_redline_board.py`、`test_iss083_single_track.py` 8 套 22 例。
5. 适配受影响历史后端单测与 Playwright 夹具：按正式顺序先逐条确认矩阵/事实并调用 `parse/confirm`，再确认目录/生成；未放宽任何状态机守卫。`iss064-workflow-qc.spec.ts` 改为真实断言三栏红线台、跳章节预填与质量 8 条用户面消失。

### Commit 4：PR #80 Devin Review 8 项最终封板（本轮止损提交）

1. 证书持有人判定改为声明所在分句边界内解析；本公司显式主语优先，合作方声明按句内合作实体匹配，新增 `ISO27001` 本公司/合作方交叉回归。
2. 红线台改读过滤人工消警后的有效任务级警示；跨节服务期限等冲突聚合进第二栏，保留 `task_id` 与警示原文。前端红线台接通既有消警端点，后端保留操作人与时间；覆盖行仍不复制任务级警示，E2E 增加真实点击消警断言。
3. 工作区红线台复用与定稿/正式检查一致的 `enterprise_materials_view` 和 `check_releases`；已登记本公司证书或已按完整 `hit_key` 放行的门禁命中不再重复出现。
4. 整卷约束检查仍有 missing/conflict 时，循环记录转成卷级人工队列事实并停于 `NEED_HUMAN`，禁止误记 `ALL_RESOLVED`。
5. 整卷重生成继承旧人工问题时仅按段落键/唯一摘录重定位，失败标 `needs_review`；保留原始定位依据与检查版本，严禁旧行号错绑新段落。
6. 无 `hit_key` 普通警告读取放行记录时兼容无空槽与末尾空槽两种历史键；带 `hit_key` 命中仍严格匹配完整身份。
7. 非技术评分行过滤收口进 `technical_scope.is_mount_candidate`；自动挂载、未挂载池与确认校验同口径，`build_response_tasks` 复用同一分流helper且不误删废标约束。
8. 评分行从表格解析、Clause 转换、去重合并、LLM 兜底到 matrix 初始化全程保留 `scoring_volume` 与 `response_mode`；合并单元格继承的 `business` 不再重置为 `technical`。
9. 新增 `tests/backend/test_iss083_pr80_seal.py` 13 例跨行业合成回归；除 8 项原始缺陷外，回归还锁住指名组织持证边界、占位符/T2 放行身份、约束缺口修复后关闭、重复摘录下原段落键定位与商务评分行树校验。OpenAPI 因 `RedlineBoardItem.task_id/warning` 字段更新重新导出并通过契约检查。

## 接口边界说明

- 当前运行时承载大纲计划读模型并驱动前端覆盖视图的既有接口仍是 `GET /api/v1/projects/{id}/workspace`；本卡在该实际用户面载荷新增 `redline_board`、`coverage_rows` 行级边界与 `technical_quality=null`。
- `GET /api/v1/projects/{id}/outline/plan` 在仓库契约中仍是 BE-M0-T06 留下的 `frozen` 且 `x-implemented=false` 的路由迁移草案，不是当前前端消费接口；本卡未借势实施该路由迁移/解冻，避免把 PR-3 扩成旧契约迁移工程。状态机与红线台语义已在实际运行路径落地。

## 验收结果

逐项见[验证记录](../testing/iss083-pr3-state-machine-ssot-redline-board-2026-12-21.md)；摘要：

- 状态机：通过。解析未确认时 `/plan`、直接大纲确认与整卷生成都为 409 `PARSE_NOT_CONFIRMED`；存量 `plan_confirmed_effective` 读时派生。
- 循环状态：通过。整卷生成登记 `technical_volume`；有正文无 loop 的存量章节显示 `generated_unchecked`，不再计 `not_started`。
- 路由与 SSOT：通过。`routing_state` 单一口径；行确认同事务补写 `volume_confirmed_at`；矩阵/xlsx/覆盖视图同用 `effective_response_type`；三个回流时机均有回归。
- 上游三分流：通过。报价公式判 `price` 不进技术大纲；废标项五类分流，仅 `tech_redline` 进技术约束与红线台第一类。
- 红线台：通过。三栏聚合计数、空库去重、动作路由、跳章节预填均有后端合成测试与真实浏览器 E2E 证据。
- 质量 8 条用户面：通过。workspace 与助手写入返回 `null`，前端控制台消失，`evaluate_quality` 无用户面调用，检测能力未物理删除。
- 边界修正 #5：通过。历史后端测试和 E2E 夹具均按正式顺序先 `parse/confirm`；未放宽守卫。

## 项目进度

- PR-0/PR-1/PR-2 已分别经 PR #77、PR #78、PR #79 合入 main；本卡为 ISSUE-083 收官 PR-3。
- 本卡完成本地实现与全套验证，最高 in-review；待 PR CI、QA 签署、PD 产品验收与 PM 确认，不建议当前标 done。

## 文档与 Issue 同步

| 对象 | 更新或无影响的理由 |
|---|---|
| PRD | 无影响：本卡收敛既有主流程状态机、覆盖视图与质量门禁，不新增 PRD 范围外页面或业务承诺 |
| ROADMAP | 无影响：四阶段拆分属 ISSUE-083 内部实施顺序，不改统一发版 `.17` 拍板 |
| ARCHITECTURE | 有影响：新增 `workflow_guards.py` 与 `redline_board.py` 两个 domain 模块；模块边界仍属既有 backend domain 层，定稿设计文档仍为准绳 |
| Issue 看板/详情 | ISSUE-083 保持 in-review；T03 行状态、交付/代码/验证链接已同步；T00/T01/T02 状态未改动 |
| TASK_BOARD / PROJECT_STATUS | 已同步：T03 in-review，PR-3 等待 PR CI 与人工复核 |
| DOCUMENT_INDEX | 已登记 D-1293～D-1295 |

## 风险与后续

- 存量 workflow JSON 不做批量迁移；`plan_confirmed_effective`、响应类型来源与新枚举均读时兼容默认值。
- 历史已确认且缺少 `volume_confirmed_at` 的存量矩阵行不会批量改写；后续行确认事务会按新口径补写，读侧始终统一派生，不产生第二套风险口径。
- 全部验证为本地合成数据、假模型与 mock；真实 RAGFlow/MySQL/内网 Qwen 链路未在本卡实跑，未连接、未部署 `.17`/`.19`。
- 本卡最高 in-review，不建议 PM 标 done；待 QA 签署、PD 产品验收与 CI 复核。
