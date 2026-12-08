为什么有这个文件：登记真实多行业知识库（20+ 历史标书、5 份运维手册、15 份故障案例）下跑应用系统运维招标暴露出的 5 类共性系统缺陷，以及通用化根治方案的任务拆分与验收。

它解决什么问题：避免继续面向单一测试样本打补丁，把「招标主体身份误抽、评分表 0 抽取静默退化、垃圾条款混入与强制手动挂载、知识库喂料泄露文件名与异行业串词、核验器系统性误报、全书口径不自洽」集中登记为一个 P0 工程缺陷并跟踪到收口。

# ISSUE-076：通用化招标解析、自动挂载、知识库匿名消费与核验去误报升级

| 项目 | 内容 |
|---|---|
| Issue ID | ISSUE-076 |
| 类型 | bug |
| 优先级 | P0 |
| 状态 | in-review |
| 登记日期 | 2026-12-08 |
| 最后更新日期 | 2026-12-08 |
| revision | generic-parse-mount-kb-verify-r1 |
| 关联 Task | [BE-ISS076-T01](../docs/tasks/ISS076-GENERIC-PARSE-MOUNT-KB-VERIFY.md#be-iss076-t01)、[BE-ISS076-T02](../docs/tasks/ISS076-GENERIC-PARSE-MOUNT-KB-VERIFY.md#be-iss076-t02)、[AI-ISS076-T03](../docs/tasks/ISS076-GENERIC-PARSE-MOUNT-KB-VERIFY.md#ai-iss076-t03)、[BE-ISS076-T04](../docs/tasks/ISS076-GENERIC-PARSE-MOUNT-KB-VERIFY.md#be-iss076-t04)、[FE-ISS076-T05](../docs/tasks/ISS076-GENERIC-PARSE-MOUNT-KB-VERIFY.md#fe-iss076-t05) |
| 关联 PR | 未创建（分支 `feat/iss-076-generic-parse-mount-kb-verify`，基于 main @ 96bb055 即 PR #68 合入后） |
| 本地验收 | 合成单测与指定门禁已执行；生产真机验收待执行 |
| 合入 | 未合入 |
| 发布 | 未发布 |
| 实施蓝图 | 用户批准的 Plan `plan-14cb833f057105fb.md`（含源码级根因、通用化架构、任务卡、跨行业验证矩阵、风险边界） |

## 现象与证据

在真实多行业知识库（20+ 历史标书、5 份运维手册、15 份故障案例）下跑应用系统运维招标测试，暴露 5 类共性系统缺陷：

1. **招标主体身份抽取错误与评分表 0 抽取静默退化（P0）**：招标文件前附表/公告同时含「招标人/采购人」与「招标代理机构/招标代理服务费」时，代理机构被误抽为业主、「招标代理服务」被误抽为项目名；跨页合并单元格或表头变体（`评审因素/评分标准/分值`）的评标办法表评分点抽取为 0，`scoring_extract_missing` 静默退化为无分值权重写作。
2. **上游垃圾条款混入与不得不手动挂载要点（P0）**：目录页码行、2～5 字无动作碎片、资格/付款/格式表头碎片混入条款池；已 `merged_into` 的条款仍被 `plan_validation` 与质量规则 1/7 计为未映射；`outline.missing` 用条款原文匹配短标题导致几乎全量假阳性；覆盖视图 `response_type` 恒为空。
3. **知识库喂料泄露内部文件名、内部标签与异行业案例串词（P0）**：真实文档名直进写作 Prompt 并被模型复述；`本标切片：`、`需要核对`、删标后语法残骸漏进正文；跨行业故障案例的专属业务词串进无关行业标书。
4. **核验器 5 类系统性误报（P1）**：SLA 多维混比、`N-M` 区间值误拆、技术栈上下位词误报、条号索引截断误报、陈旧警告不刷新与总人数/驻场人数混比。
5. **全书口径与备份/演练/团队人数不自洽（P1）**：写作账本未锁定总人数 vs 驻场人数、备份频率、演练周期、巡检区间，不同章节各写一套，甚至擅自扩写未登记高版本。

## 最高设计红线：严格通用化

1. 严禁样本硬编码：生产代码不得硬编码任何具体客户名、招标代理机构名、具体标段/项目名、特定知识库文件名或单一业务特例词；存量的「昆明/航空/DBA工程师/农信/烟草行业不良行为名单/方案服务评分表」等样本特判同批清理或泛化。
2. 动态数据驱动而非静态黑名单：防标题泄露动态读取当前检索命中文档标题集合；防异行业串词基于「本标行业/业务画像 vs 案例领域特征」通用机制；防技术栈误报基于通用技术栈本体（Taxonomy）。
3. 跨行业回归验证：新增测试必须使用跨行业合成样本（至少覆盖医疗信息化、政务/金融集成、通用应用运维 3 类不同结构招标文件与多行业知识库），并附反过拟合断言（生产代码内 grep 不到合成机构名/文件名）。

## 用户已拍板的关键设计取舍

1. 覆盖视图 `response_type` 用派生投影（生成与核验闭环后从本标正文与 Global Fact Sheet 派生），不回写、不污染矩阵枚举与矩阵人工流程；系统永不自动产出 `deviate`。
2. 异行业知识库切片采用「句级剥离 + 低残留整块门控」，剥离审计留痕。
3. 自动兜底挂载仅用于初始编目阶段：模型初挂后立即对剩余合法技术条款做确定性语义挂载（标注自动归属，允许微调）；**用户手动删除章节后，被删章节的高分/必答条款退回未挂载池并保留安全门禁（409），不能再次自动挂走**。
4. 边界修正（开工前并入）：身份抽取不得误杀合法咨询类业主；标题泄露防误报须排除通用交付物短名；度量槽位比较须显式区分上限型/下限型/区间型；前端测试用运行器实际执行的扩展名并跑完整构建门禁。

## 冻结面（不得修改，保护 PR #63/#68）

`icg/domain/knowledge_base.py`、`icg/domain/kb_admin.py`、`icg/domain/kb_preprocess.py`、`icg/infra/ragflow_client.py`、`icg/infra/ragflow_pipelines.py`、`technical_rag.py` 中的 `retrieve_dual`/`_call_kb_search`/`_metadata_fallback_ladder`/`_filter_history_hits`。本 Issue 只改消费侧与核验侧。

## 实施任务与互链

| Task ID | 输入与目标 | 涉及路径 | 验收 | 当前状态 |
|---|---|---|---|---|
| [BE-ISS076-T01](../docs/tasks/ISS076-GENERIC-PARSE-MOUNT-KB-VERIFY.md#be-iss076-t01) | 招标主体身份锚定 + 列感知评分表 + 零命中兜底与确认门禁 | `backend/bid-core/icg/domain/tender_identity.py`、`scoring_table.py`、`technical_model_extract.py`、`technical_clause_extract.py`、`technical_digest.py`、`technical_fact_sheet.py`、`tender_orchestrator.py`、`technical_outline.py`、`workflow_schemas.py` | 场景 A/B/C/D 的 T01 断言；存量评分/解析套件 0 failed | in-progress |
| [BE-ISS076-T02](../docs/tasks/ISS076-GENERIC-PARSE-MOUNT-KB-VERIFY.md#be-iss076-t02) | 条款清洗门禁 + 统一挂载口径 + 初始编目自动挂载 + response_type 派生 | `technical_scope.py`、`outline_auto_mount.py`、`technical_response_distill.py`、`technical_clause_cleaning.py`、`technical_response_plan.py`、`technical_outline.py`、`technical_digest_outline.py`、`technical_quality.py`、`technical_volume.py` | 场景 C 的 T02 断言；四处挂载口径一致；删章门禁 409 | in-review |
| [AI-ISS076-T03](../docs/tasks/ISS076-GENERIC-PARSE-MOUNT-KB-VERIFY.md#ai-iss076-t03) | 知识库匿名消费 + 跨行业隔离 + 语法无损清洗 + 泄露核验 | `knowledge_anonymize.py`、`industry_profile.py`、`taxonomy/industry_lexicon.json`、`technical_rag_consume.py`、`writing_knowledge_prompt.py`、`technical_section_prompt.py`、`export_sanitizer.py`、`technical_verifier.py` | 场景 A 的 T03 断言；引用清洗无残骸；冻结面回归 | in-review |
| [BE-ISS076-T04](../docs/tasks/ISS076-GENERIC-PARSE-MOUNT-KB-VERIFY.md#be-iss076-t04) | 度量槽位 + 核验器去误报 + 技术栈本体 + 核验刷新 + 账本口径 | `metric_slots.py`、`taxonomy/stack_taxonomy.json`、`technical_fact_prefill.py`、`technical_fact_sheet.py`、`technical_verifier.py`、`technical_volume.py`、`technical_assistant.py`、`generation_orchestrator.py` | 场景 B/C 的 T04 断言；ISS068/069/TV-M0-T26/T29 存量核验套件 0 failed | in-review |
| [FE-ISS076-T05](../docs/tasks/ISS076-GENERIC-PARSE-MOUNT-KB-VERIFY.md#fe-iss076-t05) | 前端身份警示、自动归属标签、待核状态与契约同步 | `frontend/web/src/shared/types.ts`、`editor/EditorPage.tsx`、`project/OutlineTreeView.tsx`、`project/CoverageView.tsx` | tsc/build/test/lint 全绿；新增用例真实计入 | in-review |

## 验收条目

| 编号 | 可检查的完成条件 | 结果与证据 |
|---|---|---|
| AC-01 | 跨行业合成场景 A（医疗）/B（政务金融）/C（制造运维）/D（能源硬件对照）全部断言通过 | 未执行 |
| AC-02 | 反过拟合断言：生产代码目录 grep 不到 fixtures 中的合成机构名/文件名 | 未执行 |
| AC-03 | 存量核验与解析套件（iss069/iss068/tv-m0-t23/t26/t29/t31/t32 等）0 failed，需改写断言的逐项在交付文档说明理由 | 未执行 |
| AC-04 | OpenAPI 零漂移；前端 tsc/build/test/lint 全绿 | 未执行 |
| AC-05 | PR #63/#68 冻结面回归（test_kb_admin/iss067 等）0 failed，证明未破坏检索与知识库链路 | 未执行 |
| AC-06 | 真实多份招标文件部署验收（真机项）按蓝图 §5 诚实区分「单测通过」与「真机验证」记录 | 未执行 |
