为什么有这个文件：记录 BE-ISS083-T00 的实际交付、验收证据、项目进度与同步记录。

它解决什么问题：避免方案落盘与切节修复缺少可追溯交付闭环，防止后续 PR-1/2/3 偏离已拍板定稿。

# BE-ISS083-T00 交付说明

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS083-T00 |
| 代码解释 | [BE-ISS083-T00](../code/BE-ISS083-T00.md) |
| 验收 | AC-01～AC-08 全部通过；新增 9 例合成测试全绿、受影响回归 0 failed、smoke/OpenAPI/治理门禁实跑；详见[验证记录](../testing/iss083-spec-landing-section-boundary-2026-12-18.md) |
| 项目进度 | PR-0 本地实现与验证完成，最高 in-review；T01/T02/T03 保持 planned；建议 PM 暂不定 done，待 QA/PD/CI 复核 |
<!-- task-delivery:end -->

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS083-T00 |
| 状态 | in-review |
| 关联 Issue | [ISSUE-083](../../issues/ISSUE-083.md) |
| 实际修改 | Commit 1 方案落盘与治理同步；Commit 2 切节修复与回归测试 |
| 验收证据 | `tests/backend/test_iss083_section_boundary.py` 9 例全绿；受影响套件 0 failed；`export_openapi.py --check`、治理检查 exit 0；详见验证记录 |
| 项目进度 | 本地实现与验证完成，最高 in-review；待 PR CI 与人工复核 |
| 代码解释 | [BE-ISS083-T00](../code/BE-ISS083-T00.md) |
| 验证记录 | [ISSUE-083 验证记录](../testing/iss083-spec-landing-section-boundary-2026-12-18.md) |

## 关联与状态

- 日期：2026-12-18；里程碑：ISSUE-083 四阶段收敛 PR-0；任务卡：[ISS083-SYSTEM-CONVERGENCE](../tasks/ISS083-SYSTEM-CONVERGENCE.md#be-iss083-t00)
- 分支 `feat/iss-083-spec-landing-and-section-boundary-fix`，基线 `origin/main @ 760512e`（PR #75 合入后）
- 本地验收状态：通过；合入/发布状态：未合入、未发布

## 完成内容与变更文件

**Commit 1（方案落盘与治理同步）**：

1. `docs/superpowers/specs/2026-12-18-iss083-architecture-design.md`（新增，557 行）：GitHub Issue #76 评审原稿经仓库所有者 2026-12-18 拍板修订后的定稿——严格保留原稿全部 8 节架构、SSOT 表、16 项减法清单与验收标准，完整合入 4 项拍板决定（PR 顺序固定并统一发版、分层阻断、拍板接口与错误码批准、8 条用户面 PR-3 下线）与 5 条边界修正（防误杀运维标识符、监控阈值百分比放行、导出阻断分层、跨章去重防误删、标签回填闭环与状态机测试适配）；拍板原文集中记录于文首决策节，修正就地合入 §3.3/§3.7/§4.4/§5.2/§5.4/§6.1/§8 对应章节。
2. `issues/ISSUE-083.md`（新增）：按模板登记，状态 in-review，互链设计文档与四张任务卡。
3. `docs/tasks/ISS083-SYSTEM-CONVERGENCE.md`（新增）：BE-ISS083-T00（in-review）/ T01 / T02 / T03（planned）四卡，5 条边界修正写死进对应卡验收条件。
4. `issues/index.md`、`docs/TASK_BOARD.md`、`docs/PROJECT_STATUS.md`、`docs/DOCUMENT_INDEX.md` 同步登记；本交付、代码说明、验证记录三件套建档。

**Commit 2（切节修复 S5 与回归测试）**：

1. `backend/bid-core/icg/domain/technical_volume.py`：新增薄封装 `section_body_for(content, outline, heading)`，内部固定传入 `outline_heading_markers(outline)`。
2. `backend/bid-core/icg/domain/technical_response_distill.py`：`distill_response_types`/`refresh_distilled_types`/`coverage_response_type` 三处切节统一改调 `section_body_for`，修复 E1（节正文以编号子标题开头时整节截空，451 行响应类型为空的真因）。
3. `backend/bid-core/icg/domain/technical_outline.py`：单轨清查发现的同类第四处——`replace_outline` 正文保留提取改调 `section_body_for`（按上一版目录边界），消除目录重排静默丢正文路径；与 S5"统一 markers 切节"处置口径一致，显式登记为范围偏差。
4. `response_trace.py:103`：核查确认已正确传入 markers（Devin Review 终板修复2），生产代码未改动，仅以回归测试锁定。
5. `tests/backend/test_iss083_section_boundary.py`（新增）：9 例合成测试——补丁 6 例（截空复现、蒸馏投影、哈希一致、覆盖读取、人工优先、无正文不投影）+ 封装一致性 1 例 + 目录重排保留 1 例 + 追溯段落定位 1 例。

**范围偏差说明**：`technical_outline.py` 第四处修复超出评审原稿点名的三处，属执行 grep 单轨清查（设计文档 §2 末尾要求）时发现的同一缺陷类，且严重度更高（数据丢失而非投影为空）；已含回归测试，特此显式登记供复核裁决。

## 验收结果

逐项见[验证记录](../testing/iss083-spec-landing-section-boundary-2026-12-18.md)；摘要：

- AC-01 方案落盘完整性：通过（定稿 557 行，8 节/SSOT/16 项减法清单/验收标准全保留，拍板与修正原文在卷）。
- AC-02 治理同步：通过（治理检查 exit 0，零死链）。
- AC-03/AC-04 封装与三处统一：通过（grep 单轨证据：distill 文件内已无无 markers 切节调用）。
- AC-05 新增测试：通过（9 例全绿，含截空负向复现断言）。
- AC-06 受影响回归：通过（ISS076/080/081/082 蒸馏/覆盖/账本/导出套件 0 failed）。
- AC-07 契约与冻结面：通过（`export_openapi.py --check` exit 0；未改前端、未改 RAGFlow 连接与租户隔离）。
- AC-08 无超前业务代码：通过（diff 仅含文档、切节修复三个生产文件与测试文件）。

## 项目进度

- 本卡（PR-0）完成本地实现与验证；BE-ISS083-T01（PR-1）/ T02（PR-2）/ T03（PR-3）保持 planned，依赖本卡合入。
- 下一任务：PR-0 评审合入后，PR-1 与 PR-2 可并行开工，PR-3 依赖 PR-2。

## 文档与 Issue 同步

| 对象 | 更新或无影响的理由 |
|---|---|
| PRD | 无影响：本卡为缺陷修复与架构方案落盘，不改 PRD 范围、页面、业务规则或验收口径 |
| ROADMAP | 无影响：四阶段拆分属 ISSUE-083 内部实施顺序，不改里程碑出口与发布顺序（统一发版 .17 为既定拍板） |
| ARCHITECTURE | 有影响：ISSUE-083 架构设计定稿已落盘 `docs/superpowers/specs/` 并登记索引；ARCHITECTURE.md 正文骨架不变（模块边界未动，PR-1/2/3 落地时按实际变化再同步） |
| Issue 看板/详情 | 已登记 ISSUE-083（in-review）并互链四张任务卡 |
| TASK_BOARD / PROJECT_STATUS | 已同步：T00 in-review，T01～T03 planned |
| DOCUMENT_INDEX | 已登记 D-1281～D-1286 |

## 风险与后续

- 修复生效后，历史项目下次刷新蒸馏时覆盖视图投影由空变为实际值，属预期修正（设计文档 §8.6）；发布说明需向用户解释"响应类型由空变为实际值"。
- 现算成本如实登记：存量项目（哈希失配）与手工编辑后未再生成期间，workspace 加载按行现算投影（坏情形实测约 24ms/行，518 行级项目约数秒），下次生成/重写后自愈回 stored 命中（约 1ms/行）；测试套件级无回退（CI 时长在历史方差带内，本地 A/B 持平）。`sla_slots` 按节体记忆化等优化与 §6.4 SSOT 回流同属 PR-2/PR-3 裁决范畴，本卡未提前实现；逐条量化证据见验证记录 CI 增补节。
- CI 首轮 e2e 出现 1 例与本 diff 无因果的浏览器历史导航 flake（重跑同代码全绿，证据链见验证记录），未改动；是否登记跟进由仓库所有者定夺。
- 全部为合成样本与单元/组件级验证；未连真实 RAGFlow、真实内网模型或生产 MySQL；未重启未部署 `.17`/`.19`。
- 本卡最高 in-review，不建议 PM 标 done；待 QA 签署、PD 产品验收与 CI 复核。
