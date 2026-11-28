为什么有这个文件：登记重庆中烟跨行业真标暴露的招标条款清洗分流与目录规划两类 P0 写标质量缺陷。

它解决什么问题：物理残句和商务/资格/格式条款混入技术要求导致假「负偏离」阻断导出；目录规划静默退回规则模板并按每章 9 条硬截断，核心高分评分点被倾倒进「其他服务承诺」。

# ISSUE-060：招标条款清洗分流与强制模型规划目录

| 项目 | 内容 |
|---|---|
| Issue ID | ISSUE-060 |
| 类型 | bug |
| 优先级 | P0 |
| 状态 | closed |
| 登记日期 | 2026-11-28 |
| 最后更新日期 | 2026-11-28 |
| revision | outline-llm-req-cleaning-r1 |
| 关联 Task | [TV-M0-T31](../docs/tasks/TV-M0.md#tv-m0-t31)、[TV-M0-T32](../docs/tasks/TV-M0.md#tv-m0-t32)、[TV-M0-T33](../docs/tasks/TV-M0.md#tv-m0-t33) |
| 关联 PR | [PR #57](https://github.com/Faith-Neil/if-children-have-been-grown/pull/57)（已合并） |
| 本地验收 | 通过；2026-11-28 真实 MySQL 3407 与内网模型实证，详见 `docs/testing/2026-11-28-iss060-cq-real-validation.md` |
| 合入 | 已合入 main：`72cc309`（2026-11-28） |
| 发布 | 未发布 |
| 交付说明 | `docs/delivery/TV-M0-T31.md`、`docs/delivery/TV-M0-T32.md`、`docs/delivery/TV-M0-T33.md` |
| 代码 / 流程解释 | `docs/code/TV-M0-T31.md`、`docs/code/TV-M0-T32.md`、`docs/code/TV-M0-T33.md` |
| 验证记录 | `docs/testing/2026-11-28-iss060-cq-real-validation.md` |

## 现象与证据

用户 2026-11-28 基于重庆中烟真实项目（`project-741441c54d364cfb8c16c24e3e8d1937`）验收反馈登记两项 P0 写标质量缺陷：

1. 招标书实测解析出 161 条要求，其中混入物理残句与非技术方案条款。残句样本包括 `) ，年度 服务费为¥ 元`、`运维服务地点：`、`运维任务:（见服务方`、`三年`、`| 采用数据库`、`第一条 服务内容与范围`；非技术方案条款样本包括 `不得高于最高限价`、`需提供基本账户证明`、`不得进入清算或破产`、`投标文件应按第六章格式编写`、`投标文件修改需书面通知`。这些碎片或纯商务/资格/格式条款进入技术目录挂载与技术偏离判定后，导致第 1 章与第 9 章大批条款被误判为「负偏离」，进而阻断导出。
2. 技术目录规划在真实模型环境下静默退回规则兜底：第 1～10 章每章被硬截断在 9 条，剩余 72 条（含 60 分、30 分、15 分核心评分大项）被倾倒进第 11 章「其他服务承诺」。此前 Review 还指出 `technical_digest_outline.py:213-216` 对目录失败/超时记录识别不到真实适配器超时。

本地交接约束：真实 MySQL 端口为 3407；`.audit/` 存真实客户导出文件，严禁入库、严禁裸 `git add -A`。

## 影响与分流

- 影响范围：招标解析后处理、条款入库/确认数据结构、技术目录规划、评分点挂载、技术偏离表负偏离判定、前端目录失败恢复入口、OpenAPI 契约与后端/前端测试。
- 本次处理范围：残句修复与过滤、技术 vs 非技术范围分流、负偏离误判加固、强制模型两阶段目录规划、真实失败上浮与「重新生成目录」恢复入口、取消每章 9 条硬上限、重庆中烟真实 MySQL 验证。
- 不处理范围：不放宽 `RULES_INCOMPLETE` / `CHECK_BLOCKER_EXISTS` 导出门禁；不把真实客户文件或 `.audit/` 输出入库；不声称真实模型/RAGFlow 已验证除非本轮实际跑通并留证。
- 依赖：本机真实 MySQL 3407 可达；重庆中烟项目或其招标文件可用于定向验证；真实模型调用必须遵守内网零外泄红线。

## 实施任务与互链

| Task ID | 输入与目标 | 涉及路径 | 验收 | 当前状态 |
|---|---|---|---|---|
| [TV-M0-T31](../docs/tasks/TV-M0.md#tv-m0-t31) | 招标条款残句清洗、技术/非技术分流与假负偏离加固 | `backend/bid-core/icg/domain/`、`backend/bid-core/icg/app/` 或既有解析编排、相关后端测试 | AC-01～AC-04 | done |
| [TV-M0-T32](../docs/tasks/TV-M0.md#tv-m0-t32) | 强制模型两阶段目录规划、失败上浮/重试入口、取消每章 9 条硬上限 | `technical_outline.py`、`technical_digest_outline.py`、相关编排、前端目录页 | AC-05～AC-08 | done |
| [TV-M0-T33](../docs/tasks/TV-M0.md#tv-m0-t33) | 重庆中烟真实 MySQL 3407 定向验证、前后对比实证与回归留档 | 本地 MySQL、重庆中烟项目、`docs/testing/`、回归命令 | AC-09～AC-11 | done |

## 验收条目

| 编号 | 可检查的完成条件 | 结果与证据 |
|---|---|---|
| AC-01 | 对长度过短、悬空标点/冒号/未闭合括号结尾、无实质要求动作或纯标题序号的碎片，优先回溯原文完整句补全；仍不能构成有效独立要求的残句被丢弃且不进入技术要求列表 | 残句补全/过滤已实现并有真实样本 |
| AC-02 | 资格审查、保证金/限价/付款、投标文件装订/签署/密封/修改格式等纯商务与形式条款被标记为 `non_technical`，进入「非技术/资格格式条款（已过滤）」查阅区 | 商务/资格/格式条款已分流 |
| AC-03 | `non_technical` 条款不参与技术目录挂载、不进入技术偏离表、不得触发技术方案负偏离；仅在存在真实技术能力缺口时才标负偏离 | 分流行退出技术挂载/偏离，系统假判断清理 |
| AC-04 | 残句补全/丢弃、商务/资格/格式分流、假负偏离防护有自动化单元测试 | 聚焦测试通过 |
| AC-05 | 真实模型环境下技术目录必须由大模型生成；允许 JSON 修复与最多 2 次自动重试；失败后明确上浮错误，前端提供「重新生成目录」按钮，严禁静默塞入通用 11 章规则目录 | 失败上浮与前端重跑入口实现 |
| AC-06 | `technical_digest_outline.py` 目录失败/超时记录能正确识别真实适配器超时；有失败注入测试 | 超时识别有失败注入测试 |
| AC-07 | 两阶段规划：先生成贴合项目语境的章节骨架，再将清洗后的全部有效技术要求与评分点按语义全量均衡挂载；移除每章最多 9 条与其余倾倒兜底章的硬编码截断，高分评分点落入核心技术章节 | 真实模型两阶段目录实证完成，无 9 条截断/兜底倾倒 |
| AC-08 | 模型失败不静默降级、适配器超时记录、取消 9 条上限后的全量均衡挂载有自动化单元测试 | 模型失败/截断修复/均衡挂载测试通过 |
| AC-09 | 使用本地真实 MySQL（端口 3407）与重庆中烟项目/招标文件实跑一轮清洗与目录规划；PR 描述贴出清洗前 161 条 vs 清洗后有效技术要求数、残句/非技术过滤样本、真实模型目录结构与各章挂载分布 | 重庆中烟真机实证完成并留档 |
| AC-10 | 后端聚焦回归、`python backend/bid-core/export_openapi.py --check`、前端 `pnpm --dir frontend/web exec tsc -b --noEmit`、`pnpm --dir frontend/web build`、`node scripts/check-project-governance.cjs` 按真实结果通过或如实记录失败 | 后端/OpenAPI/前端类型与构建通过；治理检查收尾执行 |
| AC-11 | 验证方式与局限登记到 `docs/testing/`；不伪造真实模型/RAGFlow 结果，不把 Mock 绿灯冒充真机验收 | 验证方式与局限已登记 |

## 六份基线 impact 与同步表

| 基线 | impact：有影响 / 无影响 / 待评估及原因 | 更新路径 / 章节 | revision / Issue ID / 日期 | 同步状态 |
|---|---|---|---|---|
| PRD | 无影响：本 Issue 修复既有主链路质量缺陷，不扩大产品范围或改变业务规则 | `docs/PRD.md` | outline-llm-req-cleaning-r1 / ISSUE-060 / 2026-11-28 | 已核对 |
| ROADMAP | 无影响：不改变里程碑顺序，属于当前技术卷主路径质量阻断修复 | `docs/ROADMAP.md` | 同上 | 已核对 |
| ARCHITECTURE | 有影响：解析后处理、条款分类、目录规划失败语义与评分点挂载约束变化 | `docs/ARCHITECTURE.md` | 同上 | 已同步 |
| TASK_BOARD | 有影响：新增 TV-M0-T31～T33 | `docs/TASK_BOARD.md` | 同上 | 已登记 |
| PROJECT_STATUS | 有影响：记录 ISSUE-060 开工状态 | `docs/PROJECT_STATUS.md` | 同上 | 已登记 |
| DOCUMENT_INDEX | 有影响：登记本 Issue 并更新 TV-M0 任务卡索引 | `docs/DOCUMENT_INDEX.md` | 同上 | 已登记 |

## 处理与复核记录

| 日期 | revision / 状态 | 完成事实、问题与下一步 | 证据 / 复核人 |
|---|---|---|---|
| 2026-11-28 | outline-llm-req-cleaning-r1 / in-progress | 已基于 PR #56 合入后的 main 切出 `feat/iss-060-outline-llm-and-req-cleaning`，并完成 ISSUE-059 收口前置提交；T31～T33 均已推进到 in-review，PR #57 已创建，Review 修复轮正在复核 | 用户本轮指令 |
| 2026-11-28 | outline-llm-req-cleaning-r1 / closed | PR #57 已合入 main（merge commit `72cc309`）；按用户本轮明确指示将 TV-M0-T31～T33 标为 done 并关闭 Issue；未发布 | 用户本轮收口指令 / PR #57 merge commit |

## 本地验收与后续合入发布

- 本地验收结论与日期：2026-11-28 通过；真实 MySQL 3407 与内网 `qwen3:30b-a3b-instruct-2507-q4_K_M` 实证完成。
- 验证方式、通过及失败项、未覆盖范围：见 `docs/testing/2026-11-28-iss060-cq-real-validation.md`；确定性 validation 的行级覆盖/标题启发式警告已如实保留，未冒充全链路导出验收。
- 六份基线同步与互链复核：已执行；本收口仅更新状态、合入事实与索引，不扩大产品范围。
- PR 状态：[PR #57](https://github.com/Faith-Neil/if-children-have-been-grown/pull/57) 已合并。
- 合入提交与日期：`72cc309`，2026-11-28。
- 发布版本与日期：未发布。
