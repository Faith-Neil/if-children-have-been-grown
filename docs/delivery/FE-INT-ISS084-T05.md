为什么有这个文件：记录 FE-INT-ISS084-T05（PR-5 前端镜像/主题切换、体裁徽标、红线台新标签与全链路合龙）的实际交付、验收证据、项目进度与同步记录。

它解决什么问题：防止 Wave 1 四个后端 PR 虽然分别合入，却在真实生产链路拼接处失效；同时避免前端只接到字段名、评委索引和形式合规要求仍不能从产品主路径被用户看见、确认和导出。

# FE-INT-ISS084-T05 交付说明

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | FE-INT-ISS084-T05 |
| 代码解释 | [FE-INT-ISS084-T05](../code/FE-INT-ISS084-T05.md) |
| 验收 | 本地指定门禁实跑通过：ISSUE-084 后端 209 passed / 0 failed，邻近后端回归 248 passed / 0 failed，前端 827/827 与 TypeScript lint 通过，生产构建通过，核心 Playwright 7/7 通过，`smoke_t06.py`、OpenAPI `--check` 均通过；详见[验证记录](../testing/iss084-t05-verification.md) |
| 项目进度 | PR-5 本地实现、端到端合龙与治理收口完成，最高 in-review；PR CI、QA 签署、PD 产品验收与人类 PM 确认尚未完成，不建议当前标 done |
<!-- task-delivery:end -->

| 项目 | 内容 |
|---|---|
| Task ID | FE-INT-ISS084-T05 |
| 状态 | in-review |
| 关联 Issue | [ISSUE-084](../../issues/ISSUE-084.md) |
| 任务卡 | [ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE](../tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#fe-int-iss084-t05) |
| 设计真源 | [2026-12-21 ISSUE-084 架构设计与多智能体并行实施计划（定稿）](../superpowers/specs/2026-12-21-iss084-architecture-design.md) |
| 分支 | `feat/iss-084-pr5-frontend-and-e2e-convergence` |
| 基线 | `origin/main @ de03f59`（PR #85 合入后） |
| 验证日期 | 2026-12-22 |

## 关联与状态

- 日期：2026-12-22；里程碑：ISSUE-084 收官 PR-5。
- Wave 1 四个并行后端 PR 已全部合入 `main`：PR #82（T04）、#83（T01）、#84（T02）、#85（T03）；PR #81（T00）已在更早合入。
- 本卡分三笔提交收口：后端边界集成、共享契约与前端集成、端到端全链路测试与治理收口。
- 状态上限：`in-review`。未连接、未写入、未部署 `192.168.35.17` / `192.168.35.19`；未执行真实三行业终验，不代表已经上线。

## 完成内容

### 1. Commit 1：Wave 1 跨卡集成与 16 项后端边界清零

提交 `26738be fix(iss084-pr5): close wave-one backend integration edges` 已把四个后端 PR 的跨卡拼接缝补齐，并用 `tests/backend/test_iss084_pr5_edge_closeout.py` 锁定：

1. 锁外刷新目录草稿保留 `form_requirements` 与 `outline_mode_preference`，写回保留 `outline_mode` / `outline_mode_reason`，防止生产模型环境下刷新目录冲掉镜像体裁节。
2. 已废止文件页严格排除出评分恢复与评分法检测，旧版招标文件的删除评分项不再进入新大纲。
3. `build_digest` → `plan_technical_outline` → L2 Prompt 贯通 `sub_items`、`required_phrases`、`grading_rubric`。
4. 纯权重汇总表不触发评分镜像；无评审细则的 `评分因素 | 权重` 汇总行不误启 mirror。
5. 嵌套二级偏离表按确认目录真实节边界识别，移动到 `1.2 《技术偏离表》` 后不重复导出。
6. Word 评分表尾部空备注不再让裸数字分值行左移丢失。
7. 备注列编号清单只进入形式约束，不污染评分二级子项。
8. 正文提及原厂授权书的交付承诺函不再被误判为授权委托书而误杀。
9. 形式库跨文件合并前深拷贝，旧文件 `deviations_only` 不污染新版。
10. 技术评分兜底只看技术卷已验证评分项，商务/价格行不顶替技术评分门禁。
11. 定向兜底合并按 `(volume, name)` 去重，商务同名项不吞技术兜底项。
12. 共享形式模板合并保留全部评分链并集，再派生 `linked_scoring_ids`。
13. 相邻多信函不拼出幽灵第三模板。
14. 用户正文动词「需要核对」不再被导出净化器删词，只有独立标记行或显式括号注记被清理。
15. 商务章用户显式保存的无编号 `##` / `###` 标题保留为 Word 原生 Heading2/Heading3，同时仍清除内部引用标记。
16. `由<租户工商全称>持有...` 介词开头持证声明可放行，合作方持证仍按主体严格核验。

### 2. Commit 2：共享契约、OpenAPI 与前端页面集成

提交 `8cc5dff feat(iss084-pr5): wire shared contracts and frontend integration` 完成：

- `HumanIssue.paragraph_index` 从 `-1` 哨兵正式升级为 `int | None`；卷级问题在前端显示「整卷范围」，不同卷级问题不再错并同组。`spec/openapi/demo-v1.json` 与 `frontend/web/src/shared/types.ts` 已同步。
- `section_refs.py` 支持「详细流程见第 4 节。」这类一级章无点号引用，同时保留外部文献白名单豁免。
- 导语/卷首内部断链携带 `document:preamble` 跳转目标；前端红线台可定位，不再置灰禁用修复按钮。
- 目录编排顶栏提供克制的 `评分镜像 | 主题编排` Segmented 切换；切回主题模式时展示轻量 `outline_mode_reason`。
- `saveDirectory` 显式透传 `rendering_genre`、`form_template_id`、`scoring_item_id`；目录行右侧轻量展示分值徽标与「承诺函」「应答表」体裁标签。
- 解析页只读分类树新增「形式与格式要求」折叠组，展示应答表列结构、承诺函四要素与签章/封装/电子版规则。
- `redlineRootCauseLabel` 补齐 `scoring_phrase_missing`、`scoring_visual_buried`、`form_compliance_invalid`、`form_seal_packaging` 四个中文根因标签。

### 3. Commit 3：端到端真实链路合龙与集成缺口清零

新增 `tests/backend/test_iss084_e2e_pipeline.py`，使用零真实客户名的跨行业合成招标文件，按真实生产函数贯通：

`解析/抽取 → build_digest → scoring_mirror 大纲 → 蓝图体裁与预算 → L2 分体裁 Prompt/正文 → 确定性偏离表 → 红线台 → export markdown/attachment 净化 → docx 渲染选项 → Word .docx XML/结构 QA`。

同步更新 `test_iss076_*`、`test_iss078_parse_granularity.py` 与 `test_iss080_parse_unification.py` 的评分分流回归口径：商务/价格评分事实保留用于索引，但仍由 volume 门禁禁止进入技术挂载；技术卷客观项过滤行为不变。

端到端探测发现并修复了 5 个只有跨卡合龙才会暴露的真实集成缺口：

1. **真实任务锚点被导出净化器截断**：生产 task_id 形如 `task-<32位hex>`，通用 hex ID 清理会把 `[[ref:task-...]]` 内部 ID 删掉。现在 `export_sanitizer.strip_internal_markers` 先保护完整 `[[ref:...]]` 锚点，再做通用净化，导出后 0 残留且 docx 超链接可用。
2. **承诺函体裁节被误判评分要素缺失**：红线台评分目视检查仍覆盖 `narrative` 与 `structured_table` 评分节；`commitment_letter`、`deviation_table` 由形式合规检查负责，不再误报 `scoring_phrase_missing`。
3. **镜像结构已覆盖的评分编号仍误报未挂载**：镜像树叶子已结构承接评分组/子项时，validation 不再把这些 digest ref 错报为未挂载池问题。
4. **卷首《评标索引表》漏商务/价格评分行**：技术 digest 继续只供技术叙述挂载；商务/价格评分行从有效 requirements 补充进卷首索引，分别指向《商务分册》与《报价文件 / 开标一览表》。同名「培训转移方案」可同时保留技术 S 编号行与商务指引行。
5. **商务/价格客观评分行被解析层或模型仲裁丢弃**：技术卷客观业绩/人员量化项仍不进技术写作矩阵；明确商务/价格分区的评分行携带 volume 完整保留，模型「客观/报价项」拒收只约束技术写作、不再删除这些索引事实，且不进入技术大纲任务。

## 验收证据摘要

| 门禁 | 结果 |
|---|---|
| ISSUE-084 后端套件 | 209 passed / 0 failed |
| ISSUE-083/076/068/079 指定回归 | 248 passed / 0 failed |
| 前端权威测试 | 827 passed / 0 failed |
| 前端 TypeScript lint | exit 0 |
| 前端生产构建 | exit 0 |
| 核心 Playwright `iss064-workflow-qc.spec.ts` | 7 passed / 0 failed |
| `smoke_t06.py` | passed=true，E1～E7 全部通过 |
| OpenAPI `--check` | exit 0，运行应用与契约 100% 一致 |
| `workflow_orchestrator.py` | 349 行，未修改且满足 ≤350 行硬门禁 |

治理检查、治理测试与 `git diff --check` 的最终实跑结果以[验证记录](../testing/iss084-t05-verification.md)为准。

## 文档与基线同步

- `docs/TASK_BOARD.md`、`docs/PROJECT_STATUS.md`、`issues/ISSUE-084.md`、`issues/index.md`、`docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md` 已将 T00～T05 统一收口到 `in-review`。
- `docs/DOCUMENT_INDEX.md` 中 T01～T05 交付/代码/验证条目的状态由 PR-0 预建桩 `planned` 收口为 `in-review`，摘要同步为实施完成记录。
- PRD、ROADMAP、ARCHITECTURE 三份里程碑快照未改：本卡实现的是 ISSUE-084 已定稿设计范围内的产品能力，不改变基线范围、里程碑排序或仓库结构；无须假借文档版本变更冒充额外产品验收。
- 不修改 ISSUE-073～083 状态；不修改 `workflow_orchestrator.py`、`frozen_error_codes.py`、`infra/ragflow_client.py` 或本标 tender 临时库。

## 限制与后续

- 全部测试数据均为跨行业合成数据，零真实客户名；未使用真实客户原件。
- 未连接真实 RAGFlow、真实内网 Qwen、生产 MySQL；未连接或部署 `192.168.35.17` / `192.168.35.19`。
- 本地门禁通过不等于 QA/PD 签署或生产终验。按既定决策，全部 PR 合入 main 后才统一发版 `.17` 执行三行业真机终验；当前不建议 PM 标 done。

## rc3 Part 2 补充记录（2026-12-28）

恢复深链接期间项目骨架、技术单卷形式要求共用展示。实现及定向、集成门禁详见 [rc3 Part 2 验证记录](../testing/iss084-rc3-part2-verification.md)；状态保持 in-review，不代表正式上线验收。
