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
| ISSUE-083 定向后端套件 | `python -m pytest -q tests/backend/test_iss083_*.py` | **141 passed / 0 failed**，26.97s |
| 全量后端回归 | `python -m pytest -q tests/backend --tb=short` | **2344 passed / 58 skipped / 0 failed**，2329.14s；32 个既有 datetime adapter DeprecationWarning |
| 前端权威单元测试 | `pnpm --dir frontend/web test` | **813 passed / 0 failed**，10846.5ms |
| 前端类型门禁 | `pnpm --dir frontend/web lint`（`tsc -b --noEmit`） | exit 0 |
| 主链路 Playwright | `iss064-workflow-qc.spec.ts` 指定 spec 实跑 | **7 passed / 0 failed**，41.1s |
| 后端烟测 | `python backend/bid-core/smoke_t06.py` | exit 0；`passed=true`；`real_model_called=false`；`word_layout_verified=false` |
| OpenAPI 契约 | `python backend/bid-core/export_openapi.py --check` | exit 0；契约与运行 FastAPI 应用 100% 一致 |
| 治理检查 | `node scripts/check-project-governance.cjs` | exit 0；最终文档计数见下文「治理复跑」 |
| 治理测试 | `node --test tests/governance/*.test.cjs` | 12/12 pass |
| 补丁空白检查 | `git diff --check` | exit 0（仅 LF→CRLF 提示，无 whitespace error） |

> 全量后端回归按 pytest 进程自身最终汇总记录；本轮进程 exit 0，最终汇总行无 failed/error。

## 新增 PR-3 测试套件

以下 8 个新文件共 22 例，已包含在 `test_iss083_*.py` 141 passed 中：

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

## 旧测试与 E2E 夹具适配证据

- 受影响后端测试（如 `test_technical_sources.py`、`test_outline_plan_service.py`、`test_section_stream.py`、`test_technical_rag.py`、`test_verify_warnings_dismiss.py` 等）按正式顺序补齐条款确认与 `parse/confirm`，未放宽状态机守卫。
- `frontend/web/e2e/iss064-workflow-qc.spec.ts` 的假模型夹具先完成矩阵条款/事实确认、遗漏扫描处理与 `parse/confirm`，再确认目录与生成。
- E2E 真实浏览器断言：固定页签顺序、招标文件页不静默跳页、确认解析后进入编辑台、生成完成后三栏红线台可见、技术红线/跨章数值冲突/人工补录聚合出现、跳章节动作预填写作助手、质量 8 条控制台与命中行消失、导出入口仍可用。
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
| `node scripts/check-project-governance.cjs` | exit 0；1094 份 Markdown、576 项任务、83 项 Issue |
| `node --test tests/governance/*.test.cjs` | exit 0；12/12 pass |
| `git diff --check` | exit 0；仅 LF→CRLF 提示，无 whitespace error |

## 局限

- 全部验证为本地合成数据与假模型；未真实连接 RAGFlow/MySQL/Qwen。
- 真实标书的召回质量、生成速度与人工处理效率不属于本卡验证范围。
- `GET /api/v1/projects/{id}/outline/plan` 仍是 frozen 未实现迁移路由；本卡验证的是当前实际用户面 `/workspace` 载荷。
- OpenAPI 强类型 schema 覆盖工作区红线台、`plan_confirmed_effective`、`generated_unchecked` 与覆盖行响应类型字段；矩阵 `routing_state`、评分 `volume/response_mode`、废标 `triage` 因既有端点宽松 `additionalProperties` 未在 spec 独立强类型化，本卡未借势做契约迁移。
- `gh pr checks` 结果需以 PR 创建后的 CI 为准，本地绿灯不等于人工 QA/PD 签署。
