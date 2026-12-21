为什么有这个文件：记录 ISSUE-083 PR-3（状态机、SSOT 回流、上游三分流、红线台与质量 8 条用户面退役）的真实验证命令、结果、覆盖范围与局限。

它解决什么问题：防止把局部单测或静态通过误写成全链路通过，并让复核者能重跑同一批门禁。

# ISSUE-083 PR-3 验证记录（2026-12-21）

| 项目 | 内容 |
|---|---|
| Issue | [ISSUE-083](../../issues/ISSUE-083.md) |
| 任务 | [BE-ISS083-T03](../tasks/ISS083-SYSTEM-CONVERGENCE.md#be-iss083-t03) |
| 分支 | `feat/iss-083-pr3-state-machine-ssot-and-redline-board` |
| 基线 | `origin/main @ 6098b1c`（PR #79 合入后） |
| 验证日期 | 2026-12-21 |
| 结论 | 本地工程门禁全部通过；最高 in-review，不代表已合入或已发布 |

## 验证环境

- 本机 Windows 工作区；后端 Python 3.12；前端 pnpm/Vite/Playwright。
- 后端与 E2E 使用合成数据、内存/测试仓储与 OpenAI 兼容假模型；未连接真实 RAGFlow、真实内网 Qwen 或生产 MySQL。
- 未连接、未写入、未部署 `192.168.35.17` / `192.168.35.19`。

## 实跑门禁汇总

| 门禁 | 实际命令/方式 | 真实结果 |
|---|---|---|
| ISSUE-083 定向后端套件 | `python -m pytest -q tests/backend/test_iss083_*.py` | **154 passed / 0 failed**，73.51s |
| 受影响后端套件 | `pytest` ISS076/077/078/079/080、response plan、digest、table parse 指定文件 | **302 passed / 0 failed**，47.35s |
| 全量后端回归 | `python -m pytest -q tests/backend --tb=short` | 封板前基线 **2344 passed / 58 skipped / 0 failed**；封板后进程启动至 17% 无失败，为按用户要求最快收官而终止，**不作为本轮通过门禁** |
| 前端权威单元测试 | `pnpm --dir frontend/web test` | **813 passed / 0 failed**，18144.7ms |
| 前端类型门禁 | `pnpm --dir frontend/web lint`（`tsc -b --noEmit`） | exit 0 |
| 主链路 Playwright | `pnpm run e2e`（包含 `iss064-workflow-qc.spec.ts`） | **56 passed / 1 skipped / 0 failed**，5.1m；目标 spec 7/7 通过 |
| 后端烟测 | `python backend/bid-core/smoke_t06.py` | exit 0；`passed=true`；`real_model_called=false`；`word_layout_verified=false` |
| OpenAPI 契约 | `python backend/bid-core/export_openapi.py --check` | exit 0；契约与运行 FastAPI 应用 100% 一致 |
| 治理检查 | `node scripts/check-project-governance.cjs` | exit 0；最终文档计数见下文「治理复跑」 |
| 治理测试 | `node --test tests/governance/*.test.cjs` | 12/12 pass |
| 补丁空白检查 | `git diff --check` | exit 0（仅 LF→CRLF 提示，无 whitespace error） |

> 本轮用户要求的封板后端门禁是 `test_iss083_*.py` 与受影响模块套件，两者均已完整通过；封板后全量回归未计入验收结论。

## 新增 PR-3 测试套件

以下 8 个 PR-3 新文件共 22 例；连同本轮新增的 `test_iss083_pr80_seal.py` 13 例，均包含在 `test_iss083_*.py` 154 passed 中：

| 文件 | 覆盖点 |
|---|---|
| `tests/backend/test_iss083_coverage_no_copy.py` | 覆盖行不复制任务级 `verify_warnings`；`confirm_reasons` 不再出现「质量八条未达标」 |
| `tests/backend/test_iss083_parse_guard.py` | 未确认解析时 `/plan`、直接大纲确认、整卷生成均 409 `PARSE_NOT_CONFIRMED`；legacy `plan_confirmed_effective` 读时派生；workspace 质量面板为 null |
| `tests/backend/test_iss083_loop_state.py` | 有正文无 loop 的存量章节为 `generated_unchecked`；整卷生成登记 `technical_volume` loop |
| `tests/backend/test_iss083_routing_state.py` | `routing_state` 唯一派生；行确认同事务补 `volume_confirmed_at`；矩阵/xlsx 使用 `effective_response_type` |
| `tests/backend/test_iss083_scoring_volume.py` | 报价公式判 `price` 不进技术大纲；技术/商务/价格三分流；`response_mode` 通用推断 |
| `tests/backend/test_iss083_digest_triage.py` | 废标/否决项五类分流；仅 `tech_redline` 默认进入技术约束 |
| `tests/backend/test_iss083_redline_board.py` | 三栏聚合计数、动作、空库去重、任务 `requirement_ids` 挂载的 L1 行读取、workspace `technical_quality=null`、`memoized_sla_slots` 结果一致且返回独立 list |
| `tests/backend/test_iss083_single_track.py` | 全仓 `section_body(` 调用带 markers；`evaluate_quality` 无用户面调用；覆盖行不复制任务告警；零客户/行业/品牌硬编码扫描 |

## PR #80 最终封板回归（Devin Review 8 项）

新增 `tests/backend/test_iss083_pr80_seal.py` 13 例，全部使用跨行业合成数据：

| 缺陷 | 关键回归断言 |
|---|---|
| 证书持有人跨句借用 | `合作方负责部署。我公司持有ISO27001认证。` 在仅本公司登记该证书时不报缺口；`ISO14001` 仍报；甲/乙两个合作方证书不得互相佐证；单合作方泛指可唯一回退但指名第三方不得借用；本公司完整工商名称按登记持有人认定，材料正文偶然提到第三方不等于该方持证 |
| 红线台接管任务级警示 | 两节服务期限 `12个月/24个月` 聚成一组 `cross_section_numeric_conflict`；每项保留 `task_id+warning`；人工消警后只移除对应项 |
| 前端/接口消警 | 真实 POST `verify-warnings/dismiss` 后 workspace 红线台不再显示该警示，`coverage_rows[].verify_warnings` 仍全空，任务落盘保留 `dismissed_warnings_by/at` |
| 企业资料视图一致 | workspace 级回归登记本公司 `ISO27001` 后，红线台不再出现 `evidence_gate.certification`；direct board 同时覆盖 materials 与 hit-key release 两条路径 |
| 约束缺口不得记完成 | `constraint_check.status=failed` 且有 unaddressed missing 时 loop 为 `NEED_HUMAN/pending_human`，卷级问题 `paragraph_index=None` |
| 重生成禁止旧行号错绑 | 原第 8 行问题在新正文唯一摘录第 12 行时重定位到 12；摘录消失后为 `needs_review/None`，且原始行号、原摘录与原检查版本在重复重生成后仍保留；重复摘录下当前段落键失效时仍可按原始段落键定位 |
| 放行键双格式兼容 | 无 `hit_key` 普通警告可读取末尾空槽过渡键；带 `hit_key` 的门禁命中只产生一个严格候选，不得借用普通警告放行 |
| 非技术评分行统一排除 | `scoring_volume=business` 的项目管理评分行既不是 mount candidate，也不会被自动挂载到同名技术叶子节 |
| 分部/响应模式透传 | 「商务部分」合并单元格续行 `项目管理方案 | 5 | 方案完整合理` 经解析、Clause、matrix 写入仍保持 `business` 与原 `response_mode`；定向模型兜底链路同样验证 |
| 任务级警示浏览器链路 | `iss064-workflow-qc.spec.ts` 在真实 Chromium 中点击红线台消警按钮，断言同一冲突组可消警示数量减少一项 |

## 旧测试与 E2E 夹具适配证据

- 受影响后端测试（如 `test_technical_sources.py`、`test_outline_plan_service.py`、`test_section_stream.py`、`test_technical_rag.py`、`test_verify_warnings_dismiss.py` 等）按正式顺序补齐条款确认与 `parse/confirm`，未放宽状态机守卫。
- `frontend/web/e2e/iss064-workflow-qc.spec.ts` 的假模型夹具先完成矩阵条款/事实确认、遗漏扫描处理与 `parse/confirm`，再确认目录与生成。
- E2E 真实浏览器断言：固定页签顺序、招标文件页不静默跳页、确认解析后进入编辑台、生成完成后三栏红线台可见、技术红线/跨章数值冲突/人工补录聚合出现、红线台任务级警示可调用既有端点人工消警、跳章节动作预填写作助手、质量 8 条控制台与命中行消失、导出入口仍可用。
- 夹具修错记录：初版假模型用全文 `includes('故障响应保障')` 分流，生成提示中的兄弟章节标题导致所有节都写 60 分钟，跨章冲突无法形成；已改为只按提示词首行当前章节标题分流。这是测试夹具修正，不是检测逻辑放宽。

## 关键行为抽查

### 状态机

- `parse_confirmed=false` 时 `/plan` 返回 409 `PARSE_NOT_CONFIRMED`。
- 直接调用 `confirm_outline_plan` 与整卷生成领域入口返回同一错误码。
- `prepare_technical_stream` 先执行 parse guard，避免被 `REQUIREMENT_NOT_READY` 掩盖。

### 循环状态

- 无 loop 但有正文的存量章节返回 `loop.kind=unrecorded`、`status=generated_unchecked`、`loop_no=0`。
- 整卷生成后出现 `kind=technical_volume` 的 loop；局部 section/sections 重生成不冒充整卷记录。

### SSOT 与矩阵导出

- 人工 `response_type` 优先；无人工值时按正文派生并标 `response_type_source=derived`。
- `matrix.xlsx` 响应方式列使用 effective 值，分流确认列使用 `routing_state`。

### 红线台

- 合成工作区中三类同时出现：技术废标红线、一级响应时限 30/60 分钟跨章冲突、`[待人工补充：项目经理姓名]`。
- `dataset_empty` 同一资料库事实从 `response_tasks` 与 audit 两个来源只计一次。
- T2 承诺组动作是 `decide_commitment`，占位符/跨章冲突动作是 `jump_section`。

## 红线核查

- `infra/ragflow_client.py` 与本标 tender 临时库逻辑零改动。
- 未修改 `ISSUE-073～082` 及 `T00/T01/T02` 状态。
- 未提交 `.audit/`、`nul`、`probe_state.json`、`frontend/web/test-results/`。
- 合成测试零真实客户名；无公网模型/外部服务调用。
- `workflow_orchestrator.py` 仍为 349 行，满足 ≤350 行硬门禁。
- 数据库无批量迁移；新增字段读时兼容默认值。

## 治理复跑

本节在交付/代码/验证文档落盘后复跑，结果以最终命令输出为准：

| 门禁 | 结果 |
|---|---|
| `node scripts/check-project-governance.cjs` | exit 0；1085 份 Markdown、576 项任务、83 项 Issue |
| `node --test tests/governance/*.test.cjs` | exit 0；12/12 pass |
| `git diff --check` | exit 0；仅 LF→CRLF 提示，无 whitespace error |

## 局限

- 全部验证为本地合成数据与假模型；未真实连接 RAGFlow/MySQL/Qwen。
- 真实标书的召回质量、生成速度与人工处理效率不属于本卡验证范围。
- `GET /api/v1/projects/{id}/outline/plan` 仍是 frozen 未实现迁移路由；本卡验证的是当前实际用户面 `/workspace` 载荷。
- OpenAPI 强类型 schema 覆盖工作区红线台、`plan_confirmed_effective`、`generated_unchecked` 与覆盖行响应类型字段；矩阵 `routing_state`、评分 `volume/response_mode`、废标 `triage` 因既有端点宽松 `additionalProperties` 未在 spec 独立强类型化，本卡未借势做契约迁移。
- `gh pr checks` 结果需以 PR 创建后的 CI 为准，本地绿灯不等于人工 QA/PD 签署。
