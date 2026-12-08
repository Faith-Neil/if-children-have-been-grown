为什么有这个文件：把 ISSUE-076 的通用化根治拆成 5 张可独立验收、逐卡提交的任务卡。

它解决什么问题：明确每张卡的输入、目标、涉及路径与验收口径，保证纯 SWE 执行时零歧义，且每张卡不越界修改冻结面（PR #63/#68 知识库与检索链路）。

# ISS076-GENERIC-PARSE-MOUNT-KB-VERIFY：通用化招标解析、自动挂载、知识库匿名消费与核验去误报升级任务卡

| 项目 | 内容 |
|---|---|
| 关联 Issue | [ISSUE-076](../../issues/ISSUE-076.md) |
| 登记日期 | 2026-12-08 |
| 版本 | r1 |

通用约束（全卡适用）：
1. 严禁样本硬编码：词表只表达语言/领域本体，不含客户名、代理名、项目名、文件名；判定以当前项目动态数据为准。
2. 冻结面：`knowledge_base.py`、`kb_admin.py`、`kb_preprocess.py`、`ragflow_client.py`、`ragflow_pipelines.py`、`technical_rag.py` 检索阶梯与 history 排他底线不得修改。
3. 每卡完成：新增测试 + 受影响存量套件 0 failed + OpenAPI 同步（如涉及）+ `docs/delivery/<TASK_ID>.md` 与 `docs/code/<TASK_ID>.md` 后逐文件 `git add` 干净提交，状态最高推至 in-review。

<a id="be-iss076-t01"></a>
## BE-ISS076-T01：招标主体身份锚定 + 列感知评分表 + 零命中兜底与确认门禁

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS076-T01 |
| 状态 | in-review |
| 输入 | main @ 96bb055；蓝图 §2.2/§2.3 签名与算法；边界修正 1（不误杀合法咨询类业主） |
| 目标 | 业主/代理/项目名按角色锚定抽取且可疑时显性警示；评分表列感知解析覆盖跨页/合并单元格/一格一行形态；信号存在但 0 抽取时事务外 LLM 定向兜底（quote 逐条回原文校验）；仍 0 时确认目录 409 `SCORING_EXTRACT_MISSING` 可显式确认放行 |
| 涉及路径 | `backend/bid-core/icg/domain/tender_identity.py`（新）、`backend/bid-core/icg/domain/scoring_table.py`（新）、`technical_model_extract.py`、`technical_clause_extract.py`、`technical_digest.py`、`technical_fact_sheet.py`、`tender_orchestrator.py`、`technical_outline.py`、`outline_orchestrator.py`、`workflow_schemas.py`、`parse_jobs.py`、`parse_review.py`、`tests/backend/test_iss076_identity_scoring.py`（新）、`tests/backend/iss076_fixtures.py`（新） |
| 验收 | AC-01～AC-04 |
| 依赖 | 无 |

实施要点：
1. `tender_identity.extract_identity`：标签锚定（`标签：值` / Markdown 同行相邻格 / 一格一行）+ 句式锚定（`受…委托`、`（招标人）`/`（招标代理机构）`括注）+ 打分；值命中代理特征罚分但不直接清空——若候选明确由业主标签锚定且不等于已识别 `agency_name`，无更高分候选时仍保留为 `client_name` 并由 `identity_warnings` 提醒人工复核（边界修正 1）。
2. `scoring_table.parse_scoring_tables`：表头列同义词映射、跨页续表、合并单元格左侧缺格继承、裸数字分值列、一格一列序变体；技术/商务分离进 `skipped_business` 审计。
3. LLM 兜底在 `tender_orchestrator` 事务外预跑；`verify_llm_scoring_items` quote 紧凑后必须能在原文命中，否则进 `rejected` 审计，绝不静默接受。
4. `PlanRequest.acknowledge_scoring_missing` + `confirm_directory` 409 门禁；`EXTRACTOR_VERSION` 升 `tech-extract-3`；`GlobalFactSheet` 增 `identity_warnings`/`agency_name` 只读派生。

<a id="be-iss076-t02"></a>
## BE-ISS076-T02：条款清洗门禁 + 统一挂载口径 + 初始编目自动挂载 + response_type 派生

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS076-T02 |
| 状态 | in-review |
| 输入 | BE-ISS076-T01 完成；蓝图 §2.4 |
| 目标 | 目录页码行/极短无动作碎片/表头碎片进清洗门禁（补全优先、审计留痕）；`plan_validation`/质量规则 1/7/`outline.missing`/未挂载池四处口径统一为 `is_mount_candidate`；初始编目确定性自动挂载（标注自动归属）；用户删章退回项保留 409 门禁不再自动挂走；`response_type` 派生投影 comply/pending_review，系统永不自动 deviate |
| 涉及路径 | `technical_scope.py`（新）、`outline_auto_mount.py`（新）、`technical_response_distill.py`（新）、`technical_clause_cleaning.py`、`technical_response_plan.py`、`technical_outline.py`、`technical_digest_outline.py`、`technical_quality.py`、`technical_volume.py`、`workflow_schemas.py`、`tests/backend/test_iss076_clause_mount.py`（新） |
| 验收 | AC-01～AC-05 |
| 依赖 | BE-ISS076-T01 |

实施要点：
1. `is_mount_candidate` 为唯一判定，`technical_outline._mountable_clauses`、`validate_plan`、`technical_quality` 全部委托；merged 行由目标代表不单独计数。
2. `uncovered` 精确差集：以「编号+标题行仍存在于正文」判定节点存在性，删除标题文本回退。
3. `auto_mount_remaining` 只在 `build_from_mounts`/`apply_response_plan` 调用；字符 bigram Dice 打分确定性；`replace_outline` 记录 `pool_origin=user_removed`/`mount_origin=manual`；`confirm_directory(auto_mount_unassigned=True)` 对 user_removed 项保持 409（details 含 `user_removed_requirement_ids`），删除「其他服务承诺」倾倒。
4. response_type 派生写入 `response_tasks[*].distilled_response_types`（过提交白名单）；`coverage_rows` 哈希不一致时读时现算不回写。
5. 同步清理 `technical_volume.py` L1779/L2153/L2158-2160 样本硬编码与 `technical_clause_cleaning.py` L38 行业特判泛化。

<a id="ai-iss076-t03"></a>
## AI-ISS076-T03：知识库匿名消费 + 跨行业隔离 + 语法无损清洗 + 泄露核验

| 项目 | 内容 |
|---|---|
| Task ID | AI-ISS076-T03 |
| 状态 | in-review |
| 输入 | BE-ISS076-T02 完成；蓝图 §2.5；边界修正 2（标题泄露防误报 + 删引用无残骸） |
| 目标 | 喂入 Prompt 的 materials/history 切片全匿名句柄化（`【参考实践 N】`），真实文档名仅留 `rag_audit`；句级剥离异行业业务场景词、低残留整块门控；脱敏占位词不进正文；导出净化删引用无语法残骸；verifier 动态比对当前项目检索命中文档标题与占位词/内部标签 |
| 涉及路径 | `knowledge_anonymize.py`（新）、`industry_profile.py`（新）、`taxonomy/industry_lexicon.json`（新）、`technical_rag_consume.py`、`writing_knowledge_prompt.py`、`technical_section_prompt.py`、`technical_volume.py`、`export_sanitizer.py`、`technical_verifier.py`、`tests/backend/test_iss076_kb_anonymize.py`（新） |
| 验收 | AC-01～AC-05 |
| 依赖 | BE-ISS076-T02 |

实施要点：
1. `doc_title_variants`/`_leak_warnings` 排除通用交付物短名（系统运维手册/运维手册/操作手册/应急预案/技术方案/实施方案/服务方案等），重点拦截 ≥8 字专题方案/报告名或带版本/具体模块修饰的文档名（边界修正 2a）。
2. `strip_internal_markers` 介词+引用正则支持复合尾缀（中的/内的/所述的/所示的），单测覆盖 `借鉴[片:kb-1]中的成熟策略，实施读写分离` 与 `如[片:kb-1]中SQL执行效率问题` 清洗后语句通顺（边界修正 2b）。
3. 句柄生成后 `relink_handles` 回链 `[片:source_id]`，保持依据可追溯红线；真实 name 仅留 `rag_audit.top`/`rag_usage_ledger`。
4. 行业画像：≥10 行业词表 JSON；招标原文出现的词永远视为本行业；句级剥离后剩余 <60 字或 <40% 整块门控 `decision="cross_domain"`。
5. 块名「本标切片」→「招标原文要点」，`BLOCK_ALIASES` 兼容；HISTORY_HEADING 改为省略外项目专名不得用代称；删 `writing_knowledge_prompt.py` 农信特判。

<a id="be-iss076-t04"></a>
## BE-ISS076-T04：度量槽位 + 核验器去误报 + 技术栈本体 + 核验刷新 + 写作账本口径

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS076-T04 |
| 状态 | in-review |
| 输入 | AI-ISS076-T03 完成；蓝图 §2.6～§2.8；边界修正 3（比较方向显式化） |
| 目标 | SLA 拆响应/到场/恢复 × 严重度多维槽位同维比对；区间值（N-M/不少于/不超过）正确识别；技术栈上下位本体消未登记误报、登记版本外高版本仍告警；条号索引扫全部招标原文页支持 2–4 级；正文任何落盘/重写后核验全量刷新（惰性+写入双保险）；总人数/驻场人数分维；账本锁定团队人数/巡检/备份/演练并区分招标硬承诺与内部响应目标 |
| 涉及路径 | `metric_slots.py`（新）、`taxonomy/stack_taxonomy.json`（新）、`technical_fact_prefill.py`、`technical_fact_sheet.py`、`technical_verifier.py`、`technical_volume.py`、`technical_assistant.py`、`technical_response_plan.py`、`technical_quality.py`、`generation_orchestrator.py`、`technical_section_prompt.py`、`workflow_schemas.py`、`tests/backend/test_iss076_verifier_ledger.py`（新） |
| 验收 | AC-01～AC-06 |
| 依赖 | AI-ISS076-T03 |

实施要点：
1. `metric_slots.compare` 显式三方向：上限型（响应/到场/恢复时长，正文 ≤ 事实表为 stricter/ok）、下限型（日志留存/人数/最低频次，正文 ≥ 事实表为 stricter/ok）、区间型（落入区间 ok，超出 disjoint）（边界修正 3）。
2. 人员配置表通用识别（岗位/角色 + 人数列求和），删 `DBA工程师` 硬编码；告警仅在跨节同维不交、`onsite > total`、总人数被表述为驻场时产生。
3. `refresh_verification`（写入时落盘）+ `effective_verify_warnings`（读时惰性现算）；删 `technical_assistant.py` 的 `except Exception: pass`，异常显式写入 `technical_verify.error`。
4. `_VOLUME_LEDGER_KEYS` 追加 total_team_size/onsite_staff_count/inspection_cadence/backup_policy/drill_cadence；`volume_ledger_prompt` 分「招标硬承诺」与「内部响应目标」两组渲染。
5. 存量核验套件（iss069/tv-m0-t26/t29/iss068）必须 0 failed 且不得改断言。

<a id="fe-iss076-t05"></a>
## FE-ISS076-T05：前端身份警示、自动归属标签、待核状态与契约同步

| 项目 | 内容 |
|---|---|
| Task ID | FE-ISS076-T05 |
| 状态 | in-review |
| 输入 | BE-ISS076-T04 完成；蓝图 §3 T05；边界修正 4（测试扩展名 + 完整构建门禁） |
| 目标 | types.ts 同步新字段；事实表身份警示 Alert；确认目录 SCORING_EXTRACT_MISSING 409 显式确认重提；删章退回项在未挂载弹窗置顶标「已删章节」；目录树自动归属 Tag；覆盖视图 pending_review 金色「待核」、null 不再默认绿 |
| 涉及路径 | `frontend/web/src/shared/types.ts`、`frontend/web/src/editor/EditorPage.tsx`、`frontend/web/src/project/OutlineTreeView.tsx`、`frontend/web/src/project/CoverageView.tsx`、`frontend/web/tests/unit/iss076-*.test.*`（新） |
| 验收 | AC-01～AC-03 |
| 依赖 | BE-ISS076-T04 |

实施要点：
1. 先检查 `frontend/web/package.json` 单元测试匹配规则，新增测试使用运行器实际执行的扩展名，汇报中确认新增用例数真实计入总通过数（边界修正 4a）。
2. Layout First：不堆砌说明书式文案；零 Antd 告警。
3. 完整门禁：`pnpm --dir frontend/web exec tsc -b --noEmit`、`pnpm --dir frontend/web build`、`pnpm --dir frontend/web test`、`pnpm --dir frontend/web lint` 全绿（边界修正 4b）。
