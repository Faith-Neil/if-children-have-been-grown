为什么有这个文件：登记 PR #70 真机验收暴露的目录残片、目录碎片化、身份标签误值、评分行膨胀、截断降质与分值单位误判等共性缺陷，并跟踪一次性根治过程。

它解决什么问题：避免把三份跨行业真实招标文件暴露出的解析粒度与截断重试问题拆成样本补丁，确保重启生产全量生成前先恢复通用解析质量门禁。

# ISSUE-078：解析粒度、身份标签、评分行归并、截断拆分重试与分值单位根治

| 项目 | 内容 |
|---|---|
| Issue ID | ISSUE-078 |
| 类型 | bug |
| 优先级 | P0 |
| 状态 | in-review |
| 登记日期 | 2026-12-10 |
| 最后更新日期 | 2026-12-10 |
| revision | parse-granularity-truncation-split-r1 |
| 关联 Task | [BE-ISS078-T01](../docs/tasks/ISS078-PARSE-GRANULARITY-TRUNCATION-SPLIT.md#be-iss078-t01) |
| 关联 PR | [PR #71](https://github.com/Faith-Neil/if-children-have-been-grown/pull/71)（未合并；分支 `feat/iss-078-parse-granularity-and-truncation-split`） |
| 本地验收 | 已执行；新增回归 20 passed，ISS076/077/078 回归 188 passed，受影响合并套件 350 passed，冒烟/OpenAPI/治理/diff-check 通过 |
| 合入 | 未合入 |
| 发布 | 未发布 |
| 交付说明 | [BE-ISS078-T01](../docs/delivery/BE-ISS078-T01.md) |
| 代码 / 流程解释 | [BE-ISS078-T01](../docs/code/BE-ISS078-T01.md) |
| 验证记录 | [ISSUE-078 验证记录](../docs/testing/iss078-parse-granularity-truncation-split-2026-12-10.md) |

## 现象与证据

PR #70 部署后，三份跨行业真实招标文件真机验收发现以下共性问题。证据保存在本机 `C:\tmp\icg-validation-dd68d9e\`，仅作为只读分析输入，不把任何样本专名写入生产代码或提交文件：

1. 目录残片漏过滤：`运维服务范围... 39` 与 `运维服务期...` 来自 `regex_patch`，字符为 ASCII 三点；前者带尾页码、后者无尾页码，均未命中 `toc_line`，并进入 technical、coverage 与自动目录。
2. 目录树碎片化暴涨：重庆项目 `outline_source=rule`、`tree_model_failed=true`，257 条款生成 63 个标题、53 个任务，其中 42 个叶子只挂 1 条、10 个空标题；根因是模型目录失败后规则兜底按条款逐条碎裂，没有叶子聚合与总数上限。
3. 身份标签误值：标准表格邻格/空值场景把字段标签 `项目编号` 抽成 `project_name`；同一文件 `agency_name` 未抽出。快照未保留完整 `technical_identity.candidates` / `project_evidence`，需在代码路径补充通用观测并回归。
4. 评分行膨胀与混入行：标准四列表中扣分说明、封顶说明、证明材料要求和同一评分项子点被重复成行，12 行简单求和虚高到 255；重庆出现 `的理解` 断行残缺评分名；纯报价/客观业绩加分项不得混入技术评分矩阵。
5. 高密度单页截断仍导致降质：德阳 chunk 3 / page 10 记录 `json_truncated_recovered`，但 `finish_reason` 为空、`completion_tokens=null`；没有对半拆分重试，最终 `extract_degraded=true`、`parse_confirmed=false`。
6. `分贝` 等复合单位存在被误判为分值边界的风险，需共享排除。

## 最高设计红线：严格通用化

1. 生产代码严禁出现任何具体机构、项目、客户、行业特例或真实样本名；规则必须面向表单标签、目录残片、评分说明、客观加分项、截断重试与计量单位等跨行业通用形态。
2. 严守冻结面：不得修改 `knowledge_base.py`、`kb_admin.py`、`kb_preprocess.py`、`ragflow_client.py`、`ragflow_pipelines.py`，以及 `technical_rag.py` 核心检索阶梯与 history 排他底线。
3. 不得提交 `.audit/`、`nul`、`probe_state.json`、`frontend/web/test-results/`；严禁裸 `git add -A`、强推或自动合并 PR。
4. Issue 与任务卡最高只能推进到 `in-review`。

## 影响与分流

- 影响范围：招标解析、条款清洗、自动目录、身份抽取、评分矩阵、模型抽取韧性、解析确认门禁与后续生成输入。
- 本次处理范围：用户指定的 5 项通用修复、单测、离线快照对照验证、治理文档与 PR 创建。
- 不涉及部分：冻结面检索链路、生产数据库手工修复、生产服务重启与真实全量生成；修复合入并重新部署前，不重启重庆中烟全量生成。

## 实施任务与互链

| Task ID | 输入与目标 | 涉及路径 | 验收 | 当前状态 |
|---|---|---|---|---|
| [BE-ISS078-T01](../docs/tasks/ISS078-PARSE-GRANULARITY-TRUNCATION-SPLIT.md#be-iss078-t01) | 一次性根治目录残片/目录碎片化、身份标签误值、评分行膨胀、截断拆分重试与分贝单位误判 | `technical_clause_cleaning.py`、`technical_digest_outline.py`、`tender_identity.py`、`technical_model_extract.py`、`scoring_table.py`、`technical_clause_extract.py`、`openai_model.py` 及新增/受影响测试 | AC-01～AC-08 | in-review |

## 验收条目

| 编号 | 可检查的完成条件 | 结果与证据 |
|---|---|---|
| AC-01 | 3 点/全角省略号/混排空格/无尾页码目录残行稳定归入 `fragment_filtered`，不误杀正文合法长句 | 通过；新增回归与快照重清洗 |
| AC-02 | 200+ 条款场景目录叶子聚合有合理上限，不再生成 50+ 单条碎片任务 | 通过；220 条款合成场景聚合为 1 个高密度主题叶 |
| AC-03 | 表单字段标签黑名单生效，邻格空值绝不把 `项目编号` 等标签当 `project_name`；代理机构跨格结构通用增强 | 通过；邻格标签合成回归 |
| AC-04 | 评分说明/子要点不重复计分，纯报价与客观业绩不混入技术评分矩阵，断行残缺评分名能补全或归并 | 通过；代表行归并与过滤测试 |
| AC-05 | 截断块最多递归 1 层对半拆分重试；拆分成功后不降质，仍失败时如实上报 `finish_reason` / `completion_tokens` | 通过；截断拆分合成测试 |
| AC-06 | 德阳类单一来源/百分比摘要不强行转分值、不报评分缺失、不 409 | 通过；既有 ISS077 行为未改动 |
| AC-07 | `65分贝` 不误抽为 65 分，原文数字与单位不被破坏 | 通过；parse_score 回归 |
| AC-08 | 指定后端测试、离线快照对照、冒烟、OpenAPI、治理门禁、`git diff --check` 全部实跑并诚实记录 | 通过；188 passed ISS 回归、350 passed 受影响合并套件、冒烟/OpenAPI/治理/治理测试/diff-check 实跑 |

## 六份基线 impact 与同步表

| 基线 | impact：有影响 / 无影响 / 待评估及原因 | 更新路径 / 章节 | revision / Issue ID / 日期 | 同步状态 |
|---|---|---|---|---|
| PRD | 无影响；缺陷修复不改变产品范围与验收口径 | `docs/PRD.md` 无需变更 | parse-granularity-truncation-split-r1 / ISSUE-078 / 2026-12-10 | 已复核 |
| ROADMAP | 无影响；缺陷修复不改变阶段、依赖或发布顺序 | `docs/ROADMAP.md` 无需变更 | 同上 | 已复核 |
| ARCHITECTURE | 无影响；解析与编目内部质量修复不改变模块边界或部署架构 | `docs/ARCHITECTURE.md` 无需变更 | 同上 | 已复核 |
| TASK_BOARD | 有影响；新增 BE-ISS078-T01 并跟踪状态 | `docs/TASK_BOARD.md` 总看板 | 同上 | 已同步，最高 in-progress |
| PROJECT_STATUS | 有影响；新增 ISSUE-078 当前进展与限制 | `docs/PROJECT_STATUS.md` | 同上 | 待同步 |
| DOCUMENT_INDEX | 有影响；登记 Issue、任务书及后续交付/代码/验证文档 | `docs/DOCUMENT_INDEX.md` | 同上 | 待同步 |

## 处理与复核记录

| 日期 | revision / 状态 | 完成事实、问题与下一步 | 证据 / 复核人 |
|---|---|---|---|
| 2026-12-10 | parse-granularity-truncation-split-r1 / in-progress | 已基于 PR #70 真机验收快照登记 Issue 与任务卡；开始根因修复 | 用户任务说明与快照只读分析 |

## 本地验收与后续合入发布

- 本地验收结论与日期：2026-12-10 已执行，结论为 in-review，待 QA/PD/PM 复核。
- 验证方式、通过及失败项、未覆盖范围：见验证记录；未覆盖真实三文件完整重跑与生产重生成。
- PR 状态：PR #71 已创建，未合并。
- 合入提交与日期：未合入。
- 发布版本与日期：未发布。

关闭只表示本地验收和同步已完成。本 Issue 最高只能推进到 in-review；done/closed 必须由 QA、PD、主 Agent 与人类 PM 按流程核准。
