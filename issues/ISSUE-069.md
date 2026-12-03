为什么有这个文件：登记重庆中烟真机验收暴露的元话术泄漏、条件排除绕过、评分表丢失、跨章冲突未拦截与二级结构缺失的精准修复 Issue。

它解决什么问题：把 2026-12-04 重庆中烟（五标段）真机项目 workflow 快照取证定位的五类主路径缺陷纳入同一变更链，避免无登记直接改写作/解析主路径。

# ISSUE-069：元话术泄漏封死、条件排除堵漏、评分表强挂载、跨章冲突拦截与二级子标题结构

| 项目 | 内容 |
|---|---|
| Issue ID | ISSUE-069 |
| 类型 | bug |
| 优先级 | P0 |
| 状态 | closed |
| 登记日期 | 2026-12-04 |
| 最后更新日期 | 2026-12-04 |
| revision | cq-mainchain-forensics-r1 |
| 关联 Task | [BE-ISS069-T01](../docs/tasks/ISS069-CQ-MAINCHAIN-FIXES.md#be-iss069-t01)、[BE-ISS069-T02](../docs/tasks/ISS069-CQ-MAINCHAIN-FIXES.md#be-iss069-t02)、[BE-ISS069-T03](../docs/tasks/ISS069-CQ-MAINCHAIN-FIXES.md#be-iss069-t03)、[BE-ISS069-T04](../docs/tasks/ISS069-CQ-MAINCHAIN-FIXES.md#be-iss069-t04)、[BE-ISS069-T05](../docs/tasks/ISS069-CQ-MAINCHAIN-FIXES.md#be-iss069-t05) |
| 关联 PR | [PR #65](https://github.com/Faith-Neil/if-children-have-been-grown/pull/65)（已合并） |
| 本地验收 | 通过；终板定向门禁 66 passed / 0 failed；合并聚焦套件 162 项 0 failed；OpenAPI 零漂移；8710 验活 healthy/persistent/mysql |
| 合入 | 已合入 main：`bb91903`（2026-12-04） |
| 发布 | 未发布 |
| 交付说明 | [T01](../docs/delivery/BE-ISS069-T01.md)、[T02](../docs/delivery/BE-ISS069-T02.md)、[T03](../docs/delivery/BE-ISS069-T03.md)、[T04](../docs/delivery/BE-ISS069-T04.md) |
| 代码 / 流程解释 | [T01](../docs/code/BE-ISS069-T01.md)、[T02](../docs/code/BE-ISS069-T02.md)、[T03](../docs/code/BE-ISS069-T03.md)、[T04](../docs/code/BE-ISS069-T04.md) |
| 验证记录 | [iss069-cq-mainchain-fixes-2026-12-04](../docs/testing/iss069-cq-mainchain-fixes-2026-12-04.md)；取证快照 `.audit/iss069-rootcause-2026-12-04/`（本机证据，不入库） |

## 现象与证据

取证对象：`project-eb1ccacdbe8b4690bd66d823387e9e4e`（重庆中烟应用系统运维服务五标段，technical_only），招标原件 60 页 `.doc`，生成稿 revision 13。全部结论有 `.audit/iss069-rootcause-2026-12-04/evidence_*.txt` 可执行复现。

1. **驻场条款双漏**：`extract_service_profile` 的 `_sentences` 按句号切分，把 `…安排驻点运维人员。（未要求驻场的标段不含本条）` 切成两句，主干句不再含条件排除标注，`_CONDITIONAL_CLAUSE` 过滤被绕过；条件性合同模板句以 80 字硬截断（截在半句）进入事实表 `on_site_staff` 并注入每节 prompt，`[待人工补充：具体人数]` 铺遍 5 节。同时 `远程运维/临时现场服务` 碎片被挂进第 2 节巡检，服务模式条款无挂载排除机制。ISSUE-068 AC-09 只覆盖单句形态，未覆盖"句号+括号尾注"。
2. **元话术泄漏三通道**：(a) `render_memory_block` 拼接 `前文已详述…：巡检（1）；故障应急（1）；SLA响应（1）` 机器记号逐字进 prompt（`label（number）`，number 来自第 1 节概述词频误判"已详述"，且同主题不去重）；(b) `_cross_text` 把示例句 `按第9节确立的口径执行，本节从本职责角度明确衔接动作。` 逐字写进 prompt 被模型誊抄到第 4/5 节末尾，owner 缺失时字面量 `主责章节` 进 prompt；(c) `_chapter_running_summary` 的 `lstrip("|-*#> ")` 吃掉表格行首 `|` 使表格行绕过跳过逻辑，含 `巡检（1）` 的表格行因带数字被优先选为摘要再注入后续节，形成放大回路。`不额外承诺`/`已在前文详述，本节不再重复` 为模型对记忆块指令的复述。export_sanitizer `主责(?:叶子)?节` 匹配不到 `主责章节`，清洗只在导出时做。
3. **评分表解析阶段丢失**：招标文件第 20-24 页评标办法前附表含完整评分表（系统理解 4 分、7 个 0-2 分子项含"重要时期（两会）安全保障"、服务承诺 5 分"原数据、原代码排错性修改"、质量保证 7 分）；本项目 146 条 requirement 的 score 全部为 null，`原代码/两会/重要时期` 零命中，22-28 页条款数为零。机制：(a) 解析复用 2026-11-29 缓存，当时模型读标 pages_read=4；(b) 正则兜底 `_noise` 丢含 `|`≥2 表格行、`DROP` 含 `评分标准|分值构成|评标委员会` 毙掉评分行（评分标准原文恰以"评标委员会对…"开头）；(c) 幸存碎片被兜底一律标 scoring，造成 55 行假评分行。在途系统业务介绍散文被切碎错挂第 3 节，4 分系统理解评分项缺失使业务介绍无通道注入第 1 节。
4. **跨章数字冲突与虚构条款号未拦截**：第 3 节严重故障响应 30 分钟 vs 第 10 节表格 15 分钟；`招标文件2.7条/7.2条` 为虚构引用（6.4/6.5/6.6/6.7 为真）。verifier 仅覆盖 4 个事实指标且大量假阳性（24 小时/5 年保密期被误抓），`跨节口径冲突` 警示淹没真冲突。
5. **生成稿无二级子标题**：全书 10 节均为一级标题+加粗领起段，无 `X.Y` 二级结构，长节阅读与评审定位困难。

附带发现（登记但不扩大本 Issue 范围）：矩阵 response 存在"历史做法"编造对比与复制粘贴污染，另立后续 Issue 跟进。

## 影响与分流

- 影响范围：`backend/bid-core/icg/domain/technical_section_prompt.py`、`technical_blueprint.py`、`technical_volume.py`、`export_sanitizer.py`、`technical_fact_prefill.py`、`technical_clause_extract.py`、`technical_model_extract.py`、`technical_verifier.py`、目录挂载编排与后端测试。
- 本次处理范围：按 T01～T05 五个任务卡精准修复；每卡定向测试 0 failed；最高仅 in-review。
- 不处理范围：矩阵 response"历史做法"编造链（另立 Issue）；不触碰 `.audit/`、`nul`、`probe_state.json`；不自动合并 PR；不动导出 Word 版式基线。
- 依赖：无；当前 main 即 ISSUE-068 合入后状态。

## 实施任务与互链

| Task ID | 输入与目标 | 涉及路径 | 验收 | 当前状态 |
|---|---|---|---|---|
| [BE-ISS069-T01](../docs/tasks/ISS069-CQ-MAINCHAIN-FIXES.md#be-iss069-t01) | 解析层评分表确定性抽取、完整性门禁与业务系统介绍结构化 | technical_clause_extract、technical_fact_prefill、technical_fact_sheet、technical_digest、parse_jobs、tender_orchestrator、后端测试 | AC-01～AC-06 | in-progress |
| [BE-ISS069-T02](../docs/tasks/ISS069-CQ-MAINCHAIN-FIXES.md#be-iss069-t02) | 条件性驻场条款整条级豁免堵漏与挂载联动 | technical_fact_prefill、technical_clause_extract、technical_outline、后端测试 | AC-07～AC-10 | ready |
| [BE-ISS069-T03](../docs/tasks/ISS069-CQ-MAINCHAIN-FIXES.md#be-iss069-t03) | 蓝图/滚动记忆机器记号与指令回声泄漏封死 | technical_blueprint、technical_section_prompt、technical_volume、export_sanitizer、后端测试 | AC-11～AC-15 | ready |
| [BE-ISS069-T04](../docs/tasks/ISS069-CQ-MAINCHAIN-FIXES.md#be-iss069-t04) | 矩阵"历史做法"根除（停自动填充严SSOT）与跨章一致性/条款号错配收口 | technical_matrix、tender_orchestrator、technical_verifier、后端测试 | AC-16～AC-20 | ready |

生成稿二级子标题结构已分流至 [ISSUE-070](ISSUE-070.md)，不在本 Issue 范围。矩阵"历史做法"按用户裁决停自动填充：解析后行保持 pending，偏离表生成后从正文+事实表单向提炼。缓存机制按裁决采用版本标记+完整性门禁+重解析提示，不自动清数据。

## 验收条目

| 编号 | 可检查的完成条件 | 结果与证据 |
|---|---|---|
| AC-01 | 评分表头状态机抽取：数据行无评分关键词时（`（4分）/独立评审`、`得5分`、`（0-2分）`）仍抽出；商务部分分值不混入技术评分 | 未执行 |
| AC-02 | 14 分服务方案父项+7 个 0-2 分子项（含两会）、7 分质保父项+子项层级还原，子项 score_item 带父上下文 | 未执行 |
| AC-03 | `_kept` 兜底不再盲标 scoring；程序性评标行、报价/资质客观分不误收 | 未执行 |
| AC-04 | 抽取器版本落盘；评分覆盖/页读比完整性门禁进降质消息；parse_review 版本提示不自动清数据 | 未执行 |
| AC-05 | 业务系统介绍按标题边界读取跨页入 facts；30MB/月、5个以内接口开发量化指标命中；泛化词不入 | 未执行 |
| AC-06 | T01 定向测试 0 failed | 未执行 |
| AC-07 | 整条级豁免：尾注命中`不含本条/不适用本条/未要求驻场`时整条编号条款排除（覆盖 6.2 跨两段形态）；进审计 | 未执行 |
| AC-08 | 整条豁免不误伤第五章真实 7×24 远程运维、5*8 外 2 小时到场、一般 2h/严重 24h SLA（带断言） | 未执行 |
| AC-09 | `_clip` 标点边界收尾；空白模板人数句不进 facts；豁免条款不占挂载名额 | 未执行 |
| AC-10 | T02 定向测试 0 failed | 未执行 |
| AC-11 | render_memory_block 无 `label（n）` 机器记号、同主题去重、无指令括号回声；首节概述不凭词频抢占主题 | 未执行 |
| AC-12 | _cross_text 无逐字示例句、任何形态不输出"主责章节"字面量；SECTION_SYSTEM_V2 增交叉指引/不承诺式/凭记忆编条号禁令 | 未执行 |
| AC-13 | _chapter_running_summary 不选表格行/待补充行/元说明行 | 未执行 |
| AC-14 | sanitizer 覆盖`主责章节/按第N节确立的口径/不额外承诺/已在前文详述/不新增资源承诺/杜绝超额承诺`；主题词（n）后缀剥除；合法承诺句不误删 | 未执行 |
| AC-15 | T03 定向测试 0 failed | 未执行 |
| AC-16 | 矩阵解析后无"历史做法"口吻自动填充（保持 pending）；错贴相关性下限校验生效 | 未执行 |
| AC-17 | 跨节故障分级响应/到场/修复数字冲突检出（含表格行）；保密年限、7×24 不误报 | 未执行 |
| AC-18 | 条款号双管：不存在出虚构警示；存在但语境错配且不在本节挂载集出错配警示；真实正确引用（如 6.5 健康巡检、8.1/8.2 保密）不误报 | 未执行 |
| AC-19 | 全部警示仅入 confirm_reasons 不阻断导出 | 未执行 |
| AC-20 | T04 定向测试 0 failed | 未执行 |

## 六份基线 impact 与同步表

| 基线 | impact | 更新路径 / 章节 | revision / Issue ID / 日期 | 同步状态 |
|---|---|---|---|---|
| PRD | 无影响：本 Issue 为既有 PRD 主路径质量缺陷修复，不新增产品行为 | 不改动 | ISSUE-069 / 2026-12-04 | 已核对 |
| ROADMAP | 无影响：缺陷修复不改变里程碑口径 | 不改动 | 同上 | 已核对 |
| ARCHITECTURE | 无影响：分层与上下文边界不变，仅在既有 domain 模块内修复 | 不改动 | 同上 | 已核对 |
| TASK_BOARD | 有影响：新增 BE-ISS069-T01～T05 | `docs/TASK_BOARD.md`、`docs/tasks/ISS069-CQ-MAINCHAIN-FIXES.md` | 同上 | 待处理 |
| PROJECT_STATUS | 有影响：登记真机验收缺陷链 | `docs/PROJECT_STATUS.md` | 同上 | 待处理 |
| DOCUMENT_INDEX | 有影响：新增 Issue、任务卡、交付与验证文档 | `docs/DOCUMENT_INDEX.md` | 同上 | 待处理 |

## 处理与复核记录

| 日期 | revision / 状态 | 完成事实、问题与下一步 | 证据 / 复核人 |
|---|---|---|---|
| 2026-12-04 | cq-mainchain-forensics-r1 / in-progress | 已登记；三件事根因全部可执行复现（见 `.audit/iss069-rootcause-2026-12-04/evidence_theory_confirm.txt`）；开始 T01～T05 实施 | 本机取证，不入库 |

## 本地验收与后续合入发布

- 本地验收结论与日期：待执行。
- 验证方式、通过及失败项、未覆盖范围：待填写。
- 六份基线同步与互链复核：待执行。
- PR 状态：未创建。
- 合入提交与日期：未合入。
- 发布版本与日期：未发布。

关闭只表示本地验收和同步已完成。合入、发布另行填写真实证据，不能以 closed 或任务 done 代替。
