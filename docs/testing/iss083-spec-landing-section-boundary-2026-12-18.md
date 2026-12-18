为什么有这个文件：记录 ISSUE-083 / BE-ISS083-T00 的验证方式、结果与局限。

它解决什么问题：让 QA/PD/PM 复核时能核对实际跑过什么、没跑过什么。

# ISSUE-083 验证记录（2026-12-18）

| 项目 | 内容 |
|---|---|
| 关联 | [ISSUE-083](../../issues/ISSUE-083.md) / [BE-ISS083-T00](../delivery/BE-ISS083-T00.md) |
| 分支 | `feat/iss-083-spec-landing-and-section-boundary-fix`（基线 origin/main @ 760512e，PR #75 合入后） |
| 测试环境 | 系统 Python 3.12 真实依赖（python-docx 等全量安装；`.venv` 缺依赖不可用，沿用 ISSUE-082 验证同一环境） |

## 新增测试

`tests/backend/test_iss083_section_boundary.py`：9 例，全部通过（0.78s）。

| # | 用例 | 覆盖点 | 来源 |
|---|---|---|---|
| 1 | `test_section_body_with_markers_keeps_numbered_subheadings` | 节正文以 `1.1.1` 编号小标题开头时，带 markers 切节保留全部正文、不带 markers 复现截空（负向断言） | 评审补丁 6 例之一 |
| 2 | `test_section_body_for_wrapper_always_applies_markers` | 薄封装与显式传 markers 的 `section_body` 输出逐字一致 | 封装直接覆盖（本卡追加） |
| 3 | `test_distill_projects_sections_that_start_with_subheadings` | 蒸馏投影对编号小标题开头的节产出 `comply` 而非空 | 评审补丁 |
| 4 | `test_refresh_hash_matches_real_section_body` | `refresh_distilled_types` 写入的哈希与真实节正文一致 | 评审补丁 |
| 5 | `test_coverage_reads_stored_projection_after_refresh` | 覆盖视图读取口径与落盘投影一致 | 评审补丁 |
| 6 | `test_manual_response_type_still_wins` | 人工列值优先于投影，契约不变 | 评审补丁 |
| 7 | `test_missing_body_still_projects_nothing` | 无正文不投影，契约不变 | 评审补丁 |
| 8 | `test_replace_outline_preserves_bodies_starting_with_subheadings` | 目录重排后，以编号小标题开头的旧节正文完整迁移不丢失（python-docx 级端到端夹具） | 单轨清查第四处回归（本卡追加） |
| 9 | `test_trace_locates_paragraph_in_section_starting_with_subheadings` | 追溯表在编号小标题开头的节内正确定位段落 | `response_trace.py:103` 回归锁定（用户要求） |

## 单轨清查证据

- `technical_response_distill.py` 内 `section_body(` 直接调用已清零（3 处全部改调 `section_body_for`）。
- 全库扫描 `section_body(` 调用点：`technical_verifier`/`technical_blueprint`/`technical_quality`/`technical_assistant`/`technical_volume` 内部均显式传 markers；`response_trace.py:103` 外层预计算 `trace_markers` 逐行传入（Devin Review 终板修复2），未改动；新发现 `technical_outline.py` `replace_outline` 正文保留提取为同类第四处漏传，已一并修复并登记范围偏差。

## 回归与门禁实跑记录

| 门禁 | 命令 | 结果 |
|---|---|---|
| 后端全量套件 | `python -m pytest tests/backend`（系统 Python 3.12 真实依赖） | **2210 passed, 58 skipped, 0 failed**，2595.61s，exit 0 |
| 新增切节测试 | `python -m pytest tests/backend/test_iss083_section_boundary.py` | 9 passed，0.78s，exit 0 |
| 受影响回归（先行） | 蒸馏/覆盖/账本/导出/大纲/追溯相关 71 例 | 71 passed，14.21s，exit 0 |
| 点名受影响套件（逐文件实跑） | `test_generation_session.py`、`test_iss076_*.py`（8 文件）～`test_iss082_*.py`（iss077×2/iss078×1/iss079×3/iss080×3/iss081×3/iss082×3）、`test_response_trace.py`、`test_technical_coverage_view.py` | **394 passed，0 failed**，52.51s，exit 0 |
| 矩阵与熔断补充 | `test_matrix.py`、`test_iss069_matrix_verifier.py`、`test_iss071_circuit_sse.py` | 22 passed，0 failed，33.94s，exit 0 |
| OpenAPI 契约零漂移 | `python backend/bid-core/export_openapi.py --check` | 契约 100% 一致，exit 0 |
| 端到端冒烟 | `python backend/bid-core/smoke_t06.py` | exit 0（`real_model_called: false`，本地模型替身属预期） |
| 治理检查 | `node scripts/check-project-governance.cjs` | exit 0（验证记录落盘后复跑，见下方收尾记录） |
| 治理检查程序自测 | `node --test tests/governance/*.test.cjs` | 12 pass / 0 fail，exit 0 |
| 前端权威单元测试 | `pnpm --dir frontend/web test` | 810 pass / 0 fail，exit 0（本卡未改前端，验证无连带破坏） |
| 前端类型检查 | `pnpm --dir frontend/web lint`（tsc -b --noEmit） | exit 0 |
| 空白与冲突标记 | `git diff --check` | exit 0 |

## 设计文档落盘核对（AC-01）

- 定稿 557 行，原稿 8 节（§0 核查结论、§1 SSOT、§2 减法清单、§3 RAG 选库、§4 写作约束、§5 Evidence Gate 与去重、§6 状态机与接口、§8 路线图与验收）与附录全部保留；16 项减法清单（S1～S16）逐项在卷。
- 4 项拍板决定（PR 顺序固定与统一发版、分层阻断、拍板接口与错误码、8 条用户面 PR-3 下线）与 5 条边界修正（防误杀运维标识符、监控阈值百分比放行、导出阻断分层、SimHash ≥ 0.78 且 ≥ 120 字去重防误删、标签回填闭环与状态机测试适配）逐字记录于文首决策节，并就地合入 §3.3/§3.7/§4.4/§5.2/§5.4/§6.1/§8 正文。
- 5 条边界修正同步写死进 BE-ISS083-T01/T02/T03 任务卡验收条件。

## CI 复核增补（PR #77 首轮，2026-12-18）

### 首轮结果与 e2e flake 判定

| 检查 | 结果 |
|---|---|
| backend | pass（28m25s；pytest 2210 passed, 58 skipped / 1644.25s + 实时 HTTP 探针） |
| backend-mysql / frontend / governance | pass（2m49s / 1m0s / 18s） |
| e2e | 首轮 1 例失败（4m23s），**重跑同一代码全绿（4m47s）** |

首轮唯一失败：`app-shell.spec.ts:195` 浏览器前进后退路由用例——连续 3 次 goBack + 3 次 goForward 后 URL 已匹配 `/analyze`，但 5s 内页签未呈选中态。判定为**与本 diff 无因果的既有 flake**，证据链：

1. 失败断言是纯前端页签 chrome 状态，不读任何后端数据；失败瞬间快照/aria 显示应用停在工作台页——自研路由快速连续 6 次历史导航下异步 `follow` 竞态，main 同基线（760512e）该用例通过、本分支本地连跑 6/6 通过、CI 重跑通过，非确定性复现。
2. 58/59 用例通过；真正生成技术正文并读取覆盖视图的用例（`iss064-workflow-qc` 生成质量台 13.5s、`matrix` 覆盖视图 864ms）全部通过——后端切节/投影路径在串行共享态全套件下行为正确。
3. 生成用例耗时与 main 持平（13.5s vs 14.5s），覆盖视图打开耗时持平（864ms vs 984ms），端到端无性能回退。

该 flake 属前端路由/测试韧性范畴，超出 PR-0 范围，未在本卡改动；是否登记跟进 Issue 由仓库所有者定夺。

### 性能核查（pytest 时长与生产重算成本）

- **套件级无回退**：本分支 CI pytest 1644s 落于 main 近四次方差带（1126s/1159s/1558s/1672s；折算单测试成本 0.53~0.78 s/条，本分支 0.744 s/条）；本地 A/B 同跑覆盖/矩阵/蒸馏 39 例：分支 41.9s vs main 45.0s（噪声内一致）。1672s 的旧 main 运行说明时长波动由共享 runner 分配主导。
- **生产现算成本量化（如实登记）**：修复后节正文非空，`coverage_response_type` 现算路径（哈希失配或无落盘投影时）实测约 24ms/行（5.8KB SLA 密集节体坏情形合成基准；`sla_slots` 占 57%、`_content_response_detail` 占 43%；提取本身新旧同速约 0.8ms/行，无回退）。存量项目（修复前落盘哈希为空串哈希）与手工编辑后未再生成的状态下，每次 workspace 加载按行现算且读路径不回写（518 行级项目约数秒）；下次生成/重写刷新哈希后读取走 stored 命中（约 1ms/行）。该成本是补上原本应做而被缺陷跳过的投影计算的固有正确性成本，与设计文档 §7.3 读时修复、§8.6 预期感知一致，随刷新自愈。
- **优化空间（不在本卡范围）**：同一任务下各行共享节体，`sla_slots(body)` 可按节体记忆化去除重复扫描（约可削去现算成本一半）；`effective_response_type` 的 SSOT 回流重构属设计文档 §6.4/PR-3 范畴，本卡不提前实现，供 PR-2/PR-3 设计时一并裁决。

## 封板修复实跑记录（PR #77 最终提交，2026-12-18）

本轮清零 Devin Review 在 PR #77 上复核出的 2 个 P0 真实缺陷，TDD 流程：先落失败回归（3 例全红，复现机理与断言见下），再实现修复转绿。

### P0-1 行内格式化标题串节泄漏（`technical_volume.py`）

- **机理**：`section_body` 起始行与 `_boundary` 边界行均为精确字符串比对；编辑器行内修饰标题（`1.2 **应急**`、`**1.2 应急**` 等）永不命中 → 上一节正文泄漏吞并下一节承诺，空节被误判 `comply`（R252 串节根因）。
- **修复**：新增 `normalize_heading_line`（剥离 `**`/`__`/`*`/`` ` `` 并规整空白，仅用于比对、绝不改写正文），统一切换 5 处同口径比对位：`section_body` 起始行、共享 `_boundary`、`replace_section_body` 起始行（避免加粗节重写静默落空）、`_content_response_detail` 的 `section_exists` 判定（否则加粗节误判扁平回退借用整章）、`preamble` 首个标题定位；`outline_heading_markers` 构造侧同步归一化（全部消费方均经 `_boundary` 归一化比对，标题含修饰时语义闭环）。「编号 + 标题」完整匹配语义保留；正文内编号子标题（如 `1.1.1 巡检内容`）不在 markers 内不受影响。
- **回归**：`test_bolded_heading_is_boundary_and_start_line`（4 种修饰变体：起始行+边界行双角色识别）、`test_bolded_next_heading_does_not_leak_commitment_into_placeholder_section`（1.1 仅「待补」保持 `None`，绝不借用 1.2 的 30 分钟承诺误判 comply；1.2 正常投影）。修复前两例均红。

### P0-2 `replace_outline` 重排碰撞覆写（`technical_outline.py`）

- **机理实证**：重排后新编号叶标题（原 `1.1.1 执行步骤` 变为 `2.1.1 执行步骤`）与他章遗留正文里的同文子标题行精确碰撞；二次保存按 markers 切节时起始行匹配到串章位置——实测修复前 tA 节提取出的是任务B正文（串章覆写）。
- **修复**：新增 `demote_colliding_body_lines`——正文写回新骨架前逐行按同一归一化口径检查与任意新目录 marker 的精确碰撞，碰撞行改写为全角括号编号形式 `（N.N.N）标题`（保留原文字与层级语义，归一化后绝不等于任何 `{number} {title}` marker）。
- **回归**：`test_replace_outline_twice_no_collision_overwrite_across_chapters` 连续两次保存调序载荷，两章正文各自完整归属原 `task_id`。修复前实证 `body_a` 内容为任务B正文（红）。附加探针：三次保存幂等（save2 == save3 逐字节一致），碰撞行终态为 `（2.1.1）执行步骤`。
- **夹具说明**：`response_tasks` 须先于目录编辑存在——`_sync_response_tasks` 按既有契约清空未挂载且未预存任务的 `task_id`（ISSUE-061 不变量），非本次缺陷。

### 封板门禁实跑（全部 0 failed / exit 0）

| 门禁 | 结果 |
|---|---|
| `test_iss083_section_boundary.py` | 12 passed（原 9 + 封板新增 3） |
| 点名套件第一批（generation_session、iss080×3、iss082×3、response_trace、technical_coverage_view、matrix、iss069_matrix_verifier、iss071_circuit_sse） | 131 passed / 0 failed（78.1s） |
| 受影响宽网第二批（technical_assistant/constraint_check/digest/only/quality/rag/sources/tender_ground、tv_m0_t23/26/28/30/32、compliance_rules、iss059×2/060/064/065/066/068/069×2/076×3/081、section_stream、parse_jobs、prerelease_hotfix 共 30 文件） | 473 passed / 0 failed / 2 skipped（163.8s） |
| `smoke_t06.py` | exit 0 |
| `export_openapi.py --check` | exit 0（契约零漂移） |
| `check-project-governance.cjs` | exit 0（1085 份 Markdown、576 项任务、83 项 Issue） |
| `node --test tests/governance/*.test.cjs` | exit 0 |
| `git diff --check` | exit 0 |

说明：仓库无 `tests/backend/test_technical_outline*.py` 独立文件，目录编辑逻辑回归由上述 `test_tv_m0_t32_outline_two_stage.py`、`test_iss083_section_boundary.py` 及各 ISSUE 套件中的 `replace_outline` 驱动用例覆盖。

## 边界与局限

- 全部为合成样本与单元/组件级验证；未连真实 RAGFlow、真实内网模型或生产 MySQL。
- 未重启未部署 `192.168.35.17` / `192.168.35.19`；发版按拍板在 PR-1～PR-3 全部合入 main 后统一进行。
- 修复生效后历史项目覆盖视图投影由空变为实际值属预期修正（设计文档 §8.6），需待各项目下次刷新蒸馏自然生效，不批量迁移旧数据。
- 前端测试与 lint 为防连带破坏的例行核验；本卡 diff 不含任何前端文件。
- 系统永不自动产出 `deviate` 的红线保持；人工列 `response_type` 语义不变。
