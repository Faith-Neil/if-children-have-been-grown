为什么有这个文件：如实记录 ISSUE-084 三行业真机终验 hotfix 分支 `fix/iss-084-live-hotfix` 四笔提交的修复项、根因、验证命令、真实结果与未验证边界，供 QA/PD/PM 复核同一批证据。

它解决什么问题：防止把本地合成数据测绿误写成 `.17` 真机复测已通过；同时把每条 P0/P1/P2 缺陷的根因定位与防御边界写清，便于后续复查。

# ISSUE-084 真机终验 hotfix 验证记录（2026-12-22）

| 项目 | 内容 |
|---|---|
| Issue | [ISSUE-084](../../issues/ISSUE-084.md) |
| 分支 | `fix/iss-084-live-hotfix` |
| 基线 | `origin/main @ b61f256`（PR #86 合入后） |
| 验证日期 | 2026-12-22 |
| 状态 | in-review |
| 结论 | 本地指定门禁全部通过；**未在 `.17` 真机复测**，不代表生产发版或三行业终验复演已完成 |

## 验证环境与红线确认

- 本机 Windows 工作区；后端 Python 3.12；全部跨行业合成中文夹具；零客户/项目专名进入源码、测试与文档。
- 未连接、未写入、未部署 `192.168.35.17` / `192.168.35.19`；样本 3 在 `.17` 的收尾全程未被打扰。
- `git diff --name-only main` 无 `frontend/web/`、无 `.audit/`、无 `frozen_error_codes.py`、无 `infra/ragflow_client.py`；`workflow_orchestrator.py` 保持 349 行且零改动。
- `.audit/iss084-live-20261222/` 证据只读使用，未入库。

## 提交清单（4 笔）

| 序 | 哈希 | 范围 |
|---|---|---|
| 1 | `6204db7` | 解析确认死锁与重解析半迁移（P0-4 + P2-3） |
| 2 | `2580965` | Evidence Gate 三层 SLA 误判（P0-1） |
| 3 | `4465d68` | 评分三分流、漏行、双源重复与加分制子项（P0-2 + P0-3 + P1-3） |
| 4 | `8864755` | 序列化、形式模板识别、正文加粗、编号互换与导语保留（P1-2 + P1-1 + P1-4 + P1-5 + P2-1） |

## 根因定位如实记录

### P0-4 解析确认死锁（Commit 1）

近似重复合并（`near_duplicate_substring`）只写 `merged_into`/`merge_reason`，不写 `merge_status`、不把被合并行推进 `rejected` 终态；`reconcile_merge_metadata` 又在 `clean_technical_requirements` 之前执行，修复窗口在僵尸条款诞生前关闭；`confirm_parse` 与 `parse/review` 的 pending 统计口径不一致。三者叠加导致 273/274 全确认后仍 409。修复：对齐 `_attach` 通道完整元数据与终态推进、清洗后再 reconcile、统一 pending 口径。

### P2-3 重解析矛盾态（Commit 1）

`tender_orchestrator` 迁移条款状态时，`response_origin="manual"` 会随空响应一并复制，产生 `pending + 空 response + manual` 永久卡死行。修复：跨重解析迁移事务化处理（三者同留或同重置），并在读取清理中防御性归位存量矛盾行。

### P0-1 Evidence Gate 误判（Commit 2）

三层独立根因：① 账本冻结 SLA 义务时丢失源句严重度上下文，仅适用于一级故障的到场时长被退化为 general 基线覆盖二级故障的合规承诺——冻结时保留显式 severity 元数据并优先读取；② `提供解决方案` 等响应阶段交付措辞被误归 `recovery` 维度——维度关键词判定修正；③ 表格单元格 16 字符窗口跨 `|` 误绑——时长绑定严禁跨单元格边界。负例拦截能力（T3 违约金改写、自相矛盾弱承诺）保留并有回归。

### P0-2 评分三分流与漏行（Commit 3）

三层独立根因：① 商务资质类评分表标题中间夹词形态不命中部分区识别，且行内出现「服务/技术」泛词时明确商务主语被反判 technical——标题识别放宽、明确商务主语锁定；② **结构性漏行**：无分值列评分表按分工红线整体让位状态机，而状态机对商务/价格分区行直接 `continue` 跳过、`_objective_row` 又过滤资质/业绩行，导致此类表中的商务评分行没有任何解析器覆盖——状态机改为携带准确 volume 完整保留，跨分区父子层级重置；③ OCR 噪声（`1OO` 字母 O、空格拆数字）与合并单元格拆分（标题行在上、裸分值行在下）使整行丢失——分值上下文限定归一 + 标题延续修复。

### P0-3 双源重复（Commit 3）

拼接格把「项名 + 合计N分 + 多句评分细则」整段作为项名，与状态机恢复的干净项名永不匹配，digest 按原文精确分组导致同一评分项双份挂载（S-03,S-03,…）。修复：拼接文本确定性拆分为简洁项名 + 细则，`scoring_item_key` 统一四来源身份键，digest 按 (volume, key) 合并双源行并互补五件套字段，真父子行保持独立。

### P1-3 加分制流水句（Commit 3）

`parse_criteria_hierarchy` 只识别编号列举构型（A–D），无编号「…，加10分；…，加10分」流水句产出零子项。修复：新增 family E 加分制构型，含冒号引导导语识别与档位增益/扣分项防误切护栏。另排查 `technical_extract_model` 与 `digest.source`：`digest.source` 无任何消费者，属序列化展示层缺口而非门禁 bug，本分支不做行为变更。

### P1-2 工作区序列化（Commit 4）

`Workspace` schema 早已声明 `form_requirements`/`form_compliance_checklist`，但 `workspace_fields()` 从未填充——契约在、数据无，前端折叠组恒空。修复：两字段序列化进 `/workspace` 并剥离 `_` 前缀内部桥接键；`commitment_ledger` 原本已序列化（写前冻结后有数据）。

### P1-1 形式模板识别（Commit 4）

① 偏离表标题抓取只取紧邻上一行短文本，填写说明/填充词介入后退化到表格首格内容——改为填充词拒识 + 向上回溯最近编号式表单/章节标题；② 偏离表 `placement` 硬编码 `standalone_attachment`，镜像编织要求 `inline_section` 而 0 形式节织入——偏离表按卷归属判定（technical/both → inline_section，business → business_volume）；③ 承诺函卷归属扫描整 chunk，格式区尾部封装/递交说明污染推断——只看标题 + 承诺事项 + 收尾；④ 桥接键两侧归一尺不一致（父子复合键、空格噪声）导致 `_linked_scoring_keys` 对不上 S 编号——统一 `scoring_item_key` 并按父段退化匹配。

### P1-4 正文零加粗（Commit 4）

本地小模型稳定忽略 Prompt 的 `**加粗**` 指令（ Prompt 已有强制要求，真机输出 `**` 计数仍为 0）。修复：Prompt 锚点指令补强（星号必须原样保留、节内至少 2 处）+ `produce_section` 末端确定性最小加粗兜底——required_phrases 在标题行/首段前 160 字命中处每短语至多补一处 `**…**`，围栏代码/表格/行内代码/已加粗不动。

### P1-5 前两章内嵌小节号互换（Commit 4）

已查明事实链：真机大纲为「每章单节」结构（L1 章 + 唯一 L2 叶子节），正文内嵌小节号是**模型硬编码文本**而非渲染编号；唯一的纠错通道 `normalize_written_markdown` 按设计只收非点号章号，对点号叶子节完全禁用——模型抄错上下文编号后**全链路没有任何确定性纠正**，重排亦不触达内嵌文本，故倒挂告警永不消失。离线无法复现模型在两种模式下恰好互换前两章编号的完整触发链（与并发写作时邻节上下文可见性相关的模型行为），这一点如实标注为残余未知。修复（纵深防御全覆盖）：新增 `renumber_embedded_subheadings` 在生成写回与大纲迁移/重排两处按所属节号对「节号+一级」深度内嵌编号标题按出现顺序确定性重编，有序列表/交叉引用/表格/代码不动；无论模型从哪个上下文抄错编号，导出编号必然与大纲一致。

### P2-1 卷首导语（Commit 4）

模式切换迁移时，首个标题之前的卷首导语被扔进 `orphaned_content` 恢复列表。修复：导语保留在迁移正文顶部（重复迁移幂等），仅无法定位归属段进孤池。

## 本地门禁实跑汇总

| 门禁 | 实际命令 | 真实结果 |
|---|---|---|
| 封板后端回归矩阵 | `python -m pytest -q tests/backend/test_iss084_*.py tests/backend/test_iss083_*.py tests/backend/test_iss076_*.py tests/backend/test_iss078_*.py tests/backend/test_iss079_*.py tests/backend/test_iss080_*.py tests/backend/test_iss068_*.py tests/backend/test_iss069_*.py` | **808 passed / 0 failed**，119s |
| 解析邻近套件 | `python -m pytest -q tests/backend/test_parse_decisions.py tests/backend/test_parse_jobs.py tests/backend/test_parse_model_lock.py tests/backend/test_parse_omissions.py tests/backend/test_parse_postprocess.py tests/backend/test_parse_quality.py tests/backend/test_parse_review.py` | **54 passed / 0 failed**，128s（Commit 3 后） |
| Commit 4 后解析邻近补跑 | `python -m pytest -q tests/backend/test_parse_decisions.py tests/backend/test_parse_jobs.py tests/backend/test_parse_omissions.py tests/backend/test_parse_postprocess.py tests/backend/test_parse_quality.py tests/backend/test_parse_review.py tests/backend/test_iss082_*.py` | **84 passed / 0 failed**，146s |
| 生成/导出邻近套件 | `python -m pytest -q tests/backend/test_export_snapshot.py tests/backend/test_section_pipeline_stages.py tests/backend/test_section_stream.py tests/backend/test_volume_cross_review.py tests/backend/test_volume_finalize_gate.py tests/backend/test_chapter_generation_rag_flow.py` | **37 passed / 0 failed**，181s |
| hotfix 新增回归 | `python -m pytest -q tests/backend/test_iss084_live_parse_hotfix.py tests/backend/test_iss084_live_evidence_gate.py tests/backend/test_iss084_live_scoring.py tests/backend/test_iss084_live_finalize.py` | **60 passed / 0 failed**，12s |
| 后端全量套件（CI 同口径） | `python -m pytest tests/backend -q` | **2634 passed / 0 failed** / 58 skipped，3007s（修复提交 `de40dc3` 后实跑） |
| 端到端冒烟 | `python backend/bid-core/smoke_t06.py` | exit 0 |
| OpenAPI 契约 | `python backend/bid-core/export_openapi.py --check` | exit 0；`[OK] OpenAPI contract (demo-v1.json) is 100% consistent`（零漂移——P1-2 为数据填充修复，schema 早已声明字段） |
| 治理检查 | `node scripts/check-project-governance.cjs` | exit 0；治理检查通过：1111 份 Markdown、582 项任务、84 项 Issue |
| 治理测试 | `node --test tests/governance/*.test.cjs` | pass 12 / fail 0 |
| Git 空白检查 | `git diff --check` | exit 0 |
| 行数硬门禁 | `wc -l backend/bid-core/icg/domain/workflow_orchestrator.py` | 349 行；`git diff --name-only main` 中无该文件 |

## 样本门禁复演对比（如实边界）

### Evidence Gate 真实复演（2026-12-22 本机，证据取自 `live-runs/sample1-it/full-gate-rehearsal.txt` 的脱敏槽位）

修复前证据中的基线槽位：`response/general 15`、`arrival/critical 40`、`recovery/critical 1440`、`arrival/major 120`，以及**严重度退化产物** `arrival/general 40` 与 `arrival/general 120`；由此产生 3 条误判阻塞（`arrival/major 120` vs general 40、`arrival/minor 240` vs general 40、跨管符误绑的 `response/critical 40` vs general 15）。

修复后同一招标 SLA 句结构的本地复演结果（临时脚本，未入库）：

| 复演项 | 修复前 | 修复后 |
|---|---|---|
| 基线槽位严重度 | `arrival/general 40/120` 退化覆盖 | `arrival/critical 40`、`arrival/major 120`、`arrival/minor 240` 分级保留，无 general 退化 |
| 二级故障 2 小时到场正文 | 误判阻塞 | **放行（0 hits）** |
| `1小时临时恢复/4小时根因/24小时修复` 正文 | 误判阻塞（recovery 30 分钟虚基线） | **放行（0 hits）** |
| 表格 `\| 电话响应15分钟 \| 40分钟内到达现场 \|` | 误绑 `response/critical 40` | **仅 response/critical 15，无跨格误绑** |
| 一级故障 2 小时到场正文（真弱承诺） | 阻塞 | **仍阻塞（1 hit）** |
| `40分钟内电话响应`（响应 15 分钟基线） | 阻塞 | **仍阻塞（1 hit）** |

结论：三类误判阻塞全部消除，真实弱承诺与 T3 违约金改写拦截能力保留（后者另有 `test_real_weak_response_and_t3_rewrite_still_blocked` 负例回归）。样本 1 终检中其余 EVIDENCE_GATE 条目（T3 越权改写、占位符残留等）属设计内真实拦截，不在本次修复范围。

### 评分链路复演

- 样本 1 评分表拼接形态与样本 3 合并单元格/OCR 噪声形态已按结构化特征复演进 `tests/backend/test_iss084_live_scoring.py`（合成内容）：双源重复合并、商务行 volume 保留不漏行、加分制流水句子项、`1OO` 归一均有直接覆盖。

### 未复演项（如实标注）

- 未在 `.17` 用三份真实标书重新跑全链路；样本 3 的 `.doc` 本地无法还原 DeepDOC 解析输入（无 soffice/libreoffice），OCR 修复按文本形态特征验证而非原文件复跑；P1-5 模型错号的确切触发链未离线复现，纵深防御保证输出正确性但模型行为根因标注为残余未知。

## CI 首轮失败如实记录与修复（2026-12-23）

PR #87 首轮 CI（run `51314682426`）`backend` job 曾 **6 failed / 2628 passed**：`test_technical_rag`、`test_technical_sources`、`test_prerelease_hotfix`、`test_draft_one_section_stages` 中 stand-in/自定义 writer 生成路径全部报 `UnboundLocalError: blueprint_entry`。根因：P1-4 加粗兜底读取的 `blueprint_entry` 此前只在本地模型分支内赋值，走 stand-in 路径时变量未绑定，异常被生成捕获层吞成「自动生成失败」占位。该套件文件不在本任务指定回归矩阵内，本地首轮未覆盖，如实记录此遗漏。修复：`de40dc3` 将蓝图查询提升至分支链之前，三条生成路径共享；修复后本地 CI 同口径全量套件 **2634 passed / 0 failed**（含此前失败的全部 6 例）。

## 封板轮：Devin Review 6 项回归清零（2026-12-23）

PR #87 Devin Review 指出热修引入的 6 项回归，封板提交一次性清零并补回归 `tests/backend/test_iss084_live_seal.py`（15 例全绿，全合成夹具）：

| 序 | 级别 | 缺陷与根因 | 修复 |
|---|---|---|---|
| 1 | P0 | `sla_baseline_slots` 账本回读未套用评分行排除，加分型评分 SLA（15 分钟加分项）升格为强制底线误杀合规 30 分钟承诺 | 回读路径（source 反查/quote/baseline/冻结文本）统一 `mandatory_only` 逐行排除评分行；独立硬性 SLA 拦截保留负例 |
| 2 | P0 | 状态机不识别 `一、商务评分表` 等标题分卷，缺省 `technical` 与已确认 `business` 行体积冲突分裂为两份重复评分项 | 状态机复用 `scoring_table.part_hint_from_heading`；新增 `volume_defaulted` 标记，缺省值不参与体积冲突、合并后让位已确认分区 |
| 3 | P0 | `split_scoring_item_text` 把 `技术能力：接口规范`/`技术能力：兼容要求` 截成同一键 `技术能力`，独立评分项合并丢分 | 冒号/分隔符后段无评分细则证据且为简短子标题（≤8 字）时不剥离；digest 全链路两项独立成组、2/3 分各自保留 |
| 4 | P0 | `renumber_embedded_subheadings` 把软件版本号清单行（`2.3.4 数据库客户端`/`5.6.1 备份工具`）当错号标题改写 | 无 `#` 标记且紧邻行同为点号数字行的成簇行判定为版本/清单列表，保持原样；孤立错号标题重编能力不变（迁移路径同验） |
| 5 | P1 | 空分值列行拆分后标题边界总分（`（10分）`）丢失，行分值退化为细则第一条加分条件分（`得2分`） | 新增 `title_boundary_score` 候选，优先级位于显式分值列/位置分之后、条件分之前 |
| 6 | P1 | 键值双列 SLA 表格（`| 响应时限 | 30分钟 |`）完全漏提取，投标弱承诺与招标底线双向均不可比 | 恰好两格且动作格无时长/时长格无动作时按显式结构虚拟拼接复用邻近绑定；三列及以上与两格各自含动作+时长的行保持跨绑禁令 |

验证：封板回归 15/15 通过；`split` 既有证据型冒号拆分（`合同案例：近五年…`）行为不变；多列矩阵负例（`| 电话响应15分钟 | 40分钟内到达现场 |`、P1 级五列矩阵）保持不误绑。

## 未验证项与风险

1. 三行业真机复测（`.17`）未执行——需要人工在样本 3 收尾完成后安排；本分支不触碰两台机器。
2. 加粗兜底只在 required_phrases 命中标题/首段前 160 字时生效；蓝图无 phrases 的节保持原样。
3. 形式模板「标题夹在单元中段无空行分隔」的极端排版仍可能漏判标题（本次按真实证据形态修复，未穷举所有排版）。
