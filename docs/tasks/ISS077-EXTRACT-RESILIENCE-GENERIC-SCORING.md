为什么有这个文件：把 ISSUE-077 的抽取韧性与通用评分解析根治拆成两张可独立验收、对应两笔干净提交的任务卡。

它解决什么问题：明确每笔提交的范围、输入、冻结面、涉及路径、验收和禁止事项，避免把防编造门禁、状态一致性、跨形态评分解析、SLA 纠偏、多遍挂载与残片清洗混成一笔不可审阅的大补丁。

# ISS077-EXTRACT-RESILIENCE-GENERIC-SCORING：抽取韧性、跨形态通用评分解析与重解析状态一致性任务卡

| 项目 | 内容 |
|---|---|
| 关联 Issue | [ISSUE-077](../../issues/ISSUE-077.md) |
| 登记日期 | 2026-12-09 |
| 版本 | extract-resilience-generic-scoring-r3 |
| 基线 | origin/main @ 09bbab8（PR #69 合入后） |
| 分支 | `feat/iss-077-extract-resilience-generic-scoring` |

通用约束（全卡适用）：

1. 严禁样本硬编码：生产代码不得出现具体机构、项目、客户、行业特例或真实样本名；测试使用跨行业合成样本，且必须附反过拟合断言。
2. 冻结面：不得修改 `knowledge_base.py`、`kb_admin.py`、`kb_preprocess.py`、`ragflow_client.py`、`ragflow_pipelines.py`，以及 `technical_rag.py` 核心检索阶梯与 history 排他底线。
3. 两笔干净提交：BE-ISS077-T01 对应 Commit 1，BE-ISS077-T02 对应 Commit 2；逐文件 `git add`，严禁裸 `git add -A`。
4. 状态纪律：任务卡和 Issue 最高只能推进到 `in-review`；严禁自行标 `done` 或 `closed`。
5. 验收记录必须诚实区分单测/合成样本、受影响存量套件、OpenAPI/冒烟/治理门禁和未执行的真机验证。

<a id="be-iss077-t01"></a>
## BE-ISS077-T01：抽取 token 预算、截断可观测/挽救、主抽取防编造门禁与重解析状态一致性

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS077-T01 |
| 状态 | in-review |
| 输入 | origin/main @ 09bbab8；ISSUE-077 AC-01～AC-04；用户指定的 Commit 1 范围 |
| 目标 | 提升主抽取输出预算并收紧 quote 与防编造 Prompt；消除截断/解析失败黑盒；主抽取 scoring 强制原文分值核验；修复降质状态脱节和替换文件重解析后的旧版 sidecar 残留 |
| 涉及路径 | `backend/bid-core/icg/infra/openai_model.py`、`backend/bid-core/icg/domain/technical_model_extract.py`、`backend/bid-core/icg/domain/scoring_table.py`、`backend/bid-core/icg/domain/technical_clause_extract.py`、`backend/bid-core/icg/domain/tender_orchestrator.py`、`tests/backend/test_iss077_extract_resilience.py`（新）及受影响既有测试 |
| 验收 | AC-01～AC-04；本卡新增单测与受影响既有套件 0 failed；`export_openapi.py --check` 实际执行并记录 |
| 依赖 | 无 |
| 对应提交 | Commit 1 |

实施要点：

1. `EXTRACT_CALL.max_tokens` 从 `1200` 提升至 `3200`，保持 `enable_thinking=False` 与 `json_mode=True`；同步核查并更新 `test_openai_compatible_model.py` 中对应断言。
2. 主抽取与评分兜底 Prompt 明确要求 `quote` 只填 15–45 字原文逐字定位短句，严禁复制整段 `criteria`；`EXTRACT_SYSTEM` 明确禁止在无真实分值/评分标准的合同或通用条款块中编造 `scoring` 项。
3. 抽取调用返回并记录 `finish_reason`、`completion_tokens` 与原始内容长度；`_parse_payload` 在 `json.loads` 失败且检测到尾部截断时，只挽救 `requirements` / `scoring` / `rejections` 中括号已闭合的完整对象并显式标记 `truncated=True`，绝不拼凑半截对象。
4. `technical_extract_model` 审计记录 `truncated_chunks`、`parse_failed_chunks`、`chunk_failures`（含块序号、原因、`finish_reason`）；`scoring_extract_audit.llm_fallback` 记录 `finish_reason` 和明确 `error`（如 `json_truncated` / `json_parse_failed` / `empty_model_output`），消除空 error 黑盒。
5. 主抽取 `payload["scoring"]` 合入矩阵前必须经过 `verify_llm_scoring_items` 原文引文与分值校验；未通过项记入审计 `rejected`，不得写入矩阵。
6. 低覆盖率降质、截断降质或 `scoring_extract_missing=true` 时，`workflow["extract_degraded"]` 与 parse job 错误状态保持一致；`tender_orchestrator.py` 不得无条件把 `actual["parse_confirmed"]` 置为 `True`，正常无降质解析保持原最短路径行为。
7. 替换文件重解析后，`technical_sidecars.rejection_items` 及同类 sidecar 集合按当前 `effective_files` 过滤或重建，彻底清除被 `superseded_by` 替代的旧版文件条目。

<a id="be-iss077-t02"></a>
## BE-ISS077-T02：跨三类形态通用评分表解析、`7×24` SLA 纠偏、多遍自动挂载与残片门禁

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS077-T02 |
| 状态 | in-review |
| 输入 | BE-ISS077-T01 已干净提交；ISSUE-077 AC-05～AC-10；用户指定的 Commit 2 范围 |
| 目标 | 通用支持标准多列表、单一来源/百分比摘要、OCR 混排合并长行表；消除非综合评分/无细则文件假 409；纠正服务窗口 SLA 误判；自动挂载多遍收敛；补齐残片清洗与条件豁免精度 |
| 涉及路径 | `backend/bid-core/icg/domain/scoring_table.py`、`backend/bid-core/icg/domain/technical_clause_extract.py`、`backend/bid-core/icg/domain/metric_slots.py`、`backend/bid-core/icg/domain/outline_auto_mount.py`、`backend/bid-core/icg/domain/technical_clause_cleaning.py`、`tests/backend/test_iss077_generic_scoring.py`（新）、`tests/backend/test_iss077_mount_cleaning.py`（新）及受影响既有测试 |
| 验收 | AC-05～AC-10；跨行业新增单测与受影响存量套件 0 failed；存量 6 字评分点测试保持全绿 |
| 依赖 | BE-ISS077-T01 |
| 对应提交 | Commit 2 |

实施要点：

1. OCR 混排与内嵌分值：移除 `technical_clause_extract.py` 中超长行直接整行丢弃的硬上限；`scoring_table.py` 增加通用“内嵌分值混排表”提取分支，规范化 OCR 数字噪声（如 `1OO分`→`100分`、`3 0 分`→`30分`），从粘连表头与超长单元格按 `主题（N分）` 边界拆分逻辑评分项，同时保持标准多列表与扣分制/封顶制兼容。
2. 非综合评分/无细则识别：明确勾选 `单一来源（√）`、`最低价评标法（√）`、`最低价评分法（√）` 或全文只有单行百分比分配摘要而无逐项评分表/分值细则时，不触发 `scoring_extract_missing=true` 假告警与 409。
3. SLA 纠偏：识别并剥离 `7×24小时`、`7*24小时`、`5×8小时`、`5*8小时`、`7天*24小时` 等服务时间窗口表达；保留 `30分钟内响应`、`2小时内到场`、`24小时内解决` 等真实时限解析。
4. 自动挂载：`auto_mount_remaining` 升级为最多 3 遍的不动点收敛循环，每遍仅重扫上遍 `unplaced` 条款；无新增挂载即提前结束，消除排序依赖。
5. 残片清洗：`toc_line` 放宽到 3 个及以上省略点；过滤裸连词开头或明显断尾短残句；收紧 `list_point` 碎片白名单和 `short_no_action` 动作判定，避免 `采用`、`支持` 等泛动词在 ≤5 字纯枚举短语中误豁免，同时保住真实评分点与存量 6 字评分点测试。
6. 条件豁免：仅在全文确实存在明确远程/非驻场标段信号，或缺乏明确驻场人数/现场值守硬要求时，才对带「未要求驻场的标段不含本条」尾注的条款启用豁免；招标明确要求驻场时绝不误豁免。


## 封板追加修复（2026-12-09）

在 PR #70 审查后，同一分支追加一笔封板提交，不回撤原两笔提交边界，仅补齐两卡遗留闭环：

1. 降质解析保留 `parse_confirmed=False`；`extract_degraded` / `scoring_extract_missing` / `scoring_fallback_truncated` 允许同源重试，正常无降质解析仍保留 `SAME_SOURCE_FILES` 门禁；技术分册解析页在降质未确认时展示降质原因、「重新解析」和「我已核对，确认解析结果」。
2. 模型分值必须落入明确给分表达或评分表分值列，SLA 时长、数量单位、条款序号与百分比权重不得冒充评分。
3. OCR 混排拆分只在评分区域生效，过滤给分档位/等级词，`criteria` 以下一个合法评分项标题为边界。
4. 任一有效文件评分兜底 `truncated=True` 时聚合为项目级 `scoring_fallback_truncated`，即使挽救出部分评分项仍判定降质并在任务与重解析提示中明确要求核对或重新解析。

## 最后精准封板（2026-12-09）

在 PR #70 持续审查与 `backend` CI 结果后，同一分支再追加最后一笔精准封板提交：

1. 仅修正 `test_technical_digest.py` 两条旧夹具：补入含评分项、分值、criteria 与 quote 的合成原文，保持原业务断言不变，绝不放宽主抽取防编造核验。
2. 混排评分项使用清洗后标题的真实起始偏移切分，前项 `criteria` 不被下一个匹配的正则起点截空。
3. 混排评分区域跨物理页延续，遇明确非评分章节结构标题退出；评分状态机同步遵守该结构边界。
4. `分值为N分`、`本项为N分`、`计N分` 等连接词给分表达接入模型核验与规则抽取，继续拒绝时长、数量、条款序号和百分比权重冒充评分。
5. 复核旧 Review 线程：降质未确认解析在人工逐条处理后 `can_confirm=True`，`confirm_parse` 实通并清除 `PARSE_NOT_CONFIRMED`。

## 两笔提交边界

| 提交 | 允许包含 | 禁止混入 |
|---|---|---|
| Commit 1 | T01 涉及的生产代码、测试、必要 OpenAPI 快照（如契约变化） | T02 的 OCR 混排表、SLA、挂载、残片与条件豁免改动 |
| Commit 2 | T02 涉及的生产代码与测试 | T01 的 token 预算、截断挽救、状态一致性或 sidecar 清理改动 |

## 交付与门禁

1. 每卡完成后保存 `docs/delivery/<TASK_ID>.md` 与 `docs/code/<TASK_ID>.md`，并同步 `docs/testing/iss077-extract-resilience-generic-scoring-2026-12-09.md`。
2. 最终执行：`test_iss077_*.py`、`test_iss076_*.py`、评分/解析/核验/抽取/冻结面受影响套件、`python backend/bid-core/smoke_t06.py`、`python backend/bid-core/export_openapi.py --check`。
3. 如涉及 OpenAPI 变更，同步前端类型并执行 `tsc / lint / test / build`；如不涉及，必须写明不涉及原因。
4. 收尾执行 `node scripts/check-project-governance.cjs`、`node --test tests/governance/*.test.cjs`、`git diff --check`。
5. 普通 `git push` 后用 `gh pr create` 创建 PR，不自动合并。
