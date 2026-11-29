为什么有这个文件：把 ISSUE-065 的技术卷写作质量、DOCX 导出清洗、上游条款清洗、跨章口径账本、Prompt 升级与质量检测拆成可验收任务卡。

它解决什么问题：避免导出清洗、条款分流、跨章口径、写作模板和质量检出混成一张大卡，导致无法逐项核对或未经签署就标 done。

# ISS065-WRITING-QUALITY-DOCX-POLISH：写作质量、导出清洗、口径账本与企业级 Prompt

日期：2026-11-30。关联 [ISSUE-065](../../issues/ISSUE-065.md)。分支 `feat/iss-065-writing-quality-and-docx-polish`；关联 [PR #61](https://github.com/Faith-Neil/if-children-have-been-grown/pull/61)（已创建未合并）。

五张卡开工时登记为 in-progress；实现、交付、验证完成后最高只能转 in-review。QA 签署、PD 产品验收、主 Agent 确认与人类 PM 核准未完成前，严禁标 done；ISSUE-065 严禁 closed。本轮只做确定性工程优化与离线回归，不等待 30B 重跑整卷，不触碰或提交 `.audit/`。

<a id="be-iss065-t01"></a>

## BE-ISS065-T01 · 正文后处理与 DOCX 导出确定性清洗器

| 字段 | 内容 |
|---|---|
| 状态 | in-review |
| 估算 | 6 小时 |
| 关联 Issue | [ISSUE-065](../../issues/ISSUE-065.md) |
| 依赖 | PR #60 已合入 main（merge commit `9e8d440455e3dc96904372e51b9e6216f155ae11`）；既有逐节落库与 Markdown→DOCX 导出链 |
| PRD / 架构出处 | 主路径「分节生成 → 编辑锁定 → 检查拦截 → 两卷导出」；导出前确定性净化门禁 |
| 完成时交付 | [docs/delivery/BE-ISS065-T01.md](../delivery/BE-ISS065-T01.md) |
| 代码解释 | `docs/code/BE-ISS065-T01.md` |

范围：① 在技术卷正文落库/后处理与 Markdown→DOCX 导出链路新增并共用确定性规范化函数；② 表格行中的 `⎮`（U+23AE）与全角 `｜`（U+FF5C）统一为标准 ASCII `|`；③ 修复表格单元格内部硬换行，识别以 `1.`/`2.`/`3.` 或非空内容开头且随后出现闭合竖线的未闭合续行，合并回同一表格行，单元格内列表项用 `；` 连接；④ 确保表头与表体之间有标准 `| --- | --- |` 分隔行，表格上下各留 1 个空行；⑤ 已知父章编号 `N` 时规范二级子标题：模型重启编号改 `N.k`、重复/乱序按出现顺序重排、未编号短标题补齐，严禁破坏普通有序步骤列表；⑥ 清理 `(按标：...)` / `（按标：...）`、`[标:...]` 剥离后行首无主语引导词、同章重复招标引用块、AI 自证尾句与 `复制、复制、` 等相邻叠字。

候选文件：`backend/bid-core/icg/domain/export_sanitizer.py`、`backend/bid-core/icg/domain/technical_volume.py`、`backend/bid-core/icg/infra/docx_markdown.py`、`backend/bid-core/icg/domain/export_service.py`、`tests/backend/test_iss065_writing_quality_and_sanitizer.py`。

实施步骤：

1. 核对现有逐节落库、导出净化、Markdown 表格解析与 Word 表格生成调用顺序。
2. 新增通用格式/语法净化函数，严禁硬编码单项目业务事实。
3. 在逐节落库与导出前共用该函数，保持编辑台与导出读取同一正文真相源。
4. 用真实破损片段离线构造 `.docx`，用 `python-docx` 校验表格对象与正文残留。

可验证验收：

- [ ] 含 `⎮` / `｜`、单元格内 `1.\n2.\n3.` 硬换行的破损表格清洗后为标准单行 Markdown 表格，并能被 DOCX 解析器转成 Word 表格对象。
- [ ] 缺分隔行或上下空行的表格被修复；正文普通 `1. 2. 3.` 步骤列表不被改成章节标题。
- [ ] 第 3 章重号 `3.6`、第 7 章 `1./2./3.`、第 8 章未编号短标题经规范后为连续 `N.1 / N.2 ...`。
- [ ] `(按标：SLA响应)`、孤立 `明确规定：`、同章重复引用块、AI 自证尾句、`复制、复制，` 全部清理干净。
- [ ] 导出 `.docx` 字节经 `python-docx` 校验：`doc.tables` 数量与单元格内容正确，正文段落 0 残留 `⎮` 或裸露 Markdown 竖线表格。

<a id="be-iss065-t02"></a>

## BE-ISS065-T02 · 上游清洗、财务/格式碎片拦截与质检口径修补

| 字段 | 内容 |
|---|---|
| 状态 | in-review |
| 估算 | 5 小时 |
| 关联 Issue | [ISSUE-065](../../issues/ISSUE-065.md) |
| 依赖 | [BE-ISS065-T01](ISS065-WRITING-QUALITY-DOCX-POLISH.md#be-iss065-t01) 可并行；PR #60 的 dynamic quality 基线 |
| PRD / 架构出处 | 招标解析确认 → 矩阵响应 → 覆盖挂载主路径；不编造与依据可追溯底线 |
| 完成时交付 | [docs/delivery/BE-ISS065-T02.md](../delivery/BE-ISS065-T02.md) |
| 代码解释 | `docs/code/BE-ISS065-T02.md` |

范围：① 在条款抽取清洗层与 RAG Query 构造前新增确定性正则，折叠中文字符之间夹杂的单个/多个半角或全角空格（如 `高 效→高效`、`严 重→严重`），保留英文单词间及数字与英文间合理空格；② 在 `technical_clause_cleaning.py` 中将纯财务资格条款（如「财务状况要求」「按要求提供财务状况证明」且不含技术运维动作）归入 `non_technical` / `qualification`；③ 将投标格式填表表头碎片（如 `拟派往本项目的人员配备情况表.*序号|姓名|年龄|身份证号码`）归入 `format` / `fragment` 拦截；④ 修补 `technical_quality.py` 规则 1 与规则 7 `_clauses` 统计范围，明确排除 `requirement_scope in {"non_technical", "fragment"}` 与已 `merged_into` 条款；⑤ 所有真实命中的警示项必须能关联章节 `task_id` 与 `review_titles`。

候选文件：`backend/bid-core/icg/domain/technical_clause_cleaning.py`、`backend/bid-core/icg/domain/technical_quality.py`、`backend/bid-core/icg/domain/technical_query_plan.py`、`backend/bid-core/icg/domain/technical_tender_index.py`、`tests/backend/test_iss065_writing_quality_and_sanitizer.py`。

可验证验收：

- [ ] `高 效→高效`、`严 重→严重`、`服 务→服务`、`认 为→认为`、`检 测→检测`；英文词间空格与数字/英文合理空格不被破坏。
- [ ] 纯财务资格条款不进入技术覆盖挂载池；含明确技术运维动作的复合条款不误拦。
- [ ] 人员配备情况表等投标格式表头碎片被归入格式/碎片拦截，不进入技术覆盖挂载池。
- [ ] 面对 41 条已拦截非技术/碎片条款时，质量规则 1/7 不再假报「未挂目录条款 41 条」。
- [ ] 真实命中的警示项含具体 `task_id` 与 `review_titles`，可供覆盖视图跳转。

<a id="be-iss065-t03"></a>

## BE-ISS065-T03 · Volume Writing Ledger 跨章口径一致与主题独占分工

| 字段 | 内容 |
|---|---|
| 状态 | in-review |
| 估算 | 6 小时 |
| 关联 Issue | [ISSUE-065](../../issues/ISSUE-065.md) |
| 依赖 | [BE-ISS065-T01](ISS065-WRITING-QUALITY-DOCX-POLISH.md#be-iss065-t01)；全局事实表与逐节生成编排链 |
| PRD / 架构出处 | 分节生成主路径；全局事实表唯一正确链路；跨章事实一致性由生成前注入与生成后校验保障 |
| 完成时交付 | [docs/delivery/BE-ISS065-T03.md](../delivery/BE-ISS065-T03.md) |
| 代码解释 | `docs/code/BE-ISS065-T03.md` |

范围：① 在进入逐节生成前，从全局事实表与本标提取并锁定「本标已锁定关键数值表」，注入每一节 Prompt：服务期、响应/到达时限、严重/一般故障恢复目标、巡检基准频次、培训基准频次、驻场/服务模式、日志留存基准、可用率目标；招标未限定项标注「招标未限定，由主责章节定义后全书沿用，严禁跨章冲突」；② 每节生成后用轻量正则/提取器记录本节新确立关键承诺数值与专题表格类型（故障应急表、巡检计划表、培训计划表、SLA响应矩阵、安全加固表、人员配备表），追加到后续章节 Prompt；③ 写第 k 节时告知前序章节已详述并建表专题，严禁重复造同类表，需要提及用 1 句话跨章引用；④ 禁止编造张伟/李娜/王强/陈晨/刘洋等虚拟实名、年龄、证书号，缺失字段标注 `[待人工补充：姓名/证书编号]`；⑤ 未在本标文件与企业资料库出现的商业软硬件品牌、中间件、加密算法或个人认证严禁脑补，缺项用通用合规表述或 `[待人工补充]`；⑥ 目录规划增加技术条款数 ≥40 时优先两级清晰结构、避免空心章节的校验与引导。

候选文件：`backend/bid-core/icg/domain/technical_volume.py`、`backend/bid-core/icg/domain/generation_orchestrator.py`、Prompt 组装相关模块、`tests/backend/test_iss065_writing_quality_and_sanitizer.py`。

可验证验收：

- [ ] Prompt 中包含全书统一基准口径卡；未限定项明确写「招标未限定，由主责章节定义后全书沿用，严禁跨章冲突」。
- [ ] 前序章节输出故障应急/巡检/培训等专题表后，后续章节 Prompt 包含已建表清单与禁重复造表指令。
- [ ] 跨章引用句式引导为「具体分级响应与巡检周期见第 X 章对应机制」，篇幅留给本节独有执行细则。
- [ ] Prompt 含禁止编造假实名、证书号、未证实品牌/中间件/算法/认证的硬红线与 `[待人工补充]` 标注要求。
- [ ] 技术条款数 ≥40 的目录规划上下文包含两级结构与空心章节合并引导。

<a id="be-iss065-t04"></a>

## BE-ISS065-T04 · 千问 30B 企业级服务方案写作 Prompt 升级

| 字段 | 内容 |
|---|---|
| 状态 | in-review |
| 估算 | 4 小时 |
| 关联 Issue | [ISSUE-065](../../issues/ISSUE-065.md) |
| 依赖 | [BE-ISS065-T03](ISS065-WRITING-QUALITY-DOCX-POLISH.md#be-iss065-t03) 的账本上下文可共用；本地模型不改外发边界 |
| PRD / 架构出处 | 分节生成主路径；内网本地 Qwen 约束；反八股与防串标校验 |
| 完成时交付 | [docs/delivery/BE-ISS065-T04.md](../delivery/BE-ISS065-T04.md) |
| 代码解释 | `docs/code/BE-ISS065-T04.md` |

范围：针对 `qwen3:30b-a3b-instruct-2507-q4_K_M` 指令遵循特点升级章节写作 System/User Prompt：① 禁止每章机械重复项目背景开场，仅第 1 章综述写清背景，其余章节直接切入管理目标与核心痛点；② 禁止章末 AI 自证套话，章末改为 1～2 句可执行交付物清单或闭环验收口径；③ 强制「总述定位（1 段 ≤150 字）→ 多元形式分述落地 → 交付闭环收束」；④ 一章内综合交替使用精炼总分正文、加粗导语无序列表、有序编号 SOP、1～2 张高信息密度核心主表，严禁所有小节「两段话 + 1 张表」；⑤ 表格只用标准 ASCII `|`，单元格严禁换行/禁用 `⎮`，多要点用 `；`；⑥ 按章节语义分配主表达形式：综述/架构、运维流程/应急/变更、团队/考核/协同分别采用不同结构。

候选文件：`backend/bid-core/icg/domain/technical_volume.py`、Prompt 组装相关模块、`tests/backend/test_iss065_writing_quality_and_sanitizer.py`。

可验证验收：

- [ ] Prompt 文本明确包含禁止模板废话开场、禁止 AI 自证收尾与章末交付闭环要求。
- [ ] Prompt 文本明确包含总—分—总节奏、4 种表达形式混排及每种形式适用场景。
- [ ] Prompt 文本明确包含每章 1～2 张核心主表、ASCII 竖线、单元格不换行、多要点用 `；` 的表格硬约束。
- [ ] Prompt 文本按综述/架构、流程/应急/变更、团队/考核/协同给出主表达形式分配。
- [ ] 不引入公网模型、外部服务或任何正文/事实/Prompt 外泄路径。

<a id="be-iss065-t05"></a>

## BE-ISS065-T05 · 质量 8 条新检出规则、完整单测与离线实样本回归

| 字段 | 内容 |
|---|---|
| 状态 | in-review |
| 估算 | 6 小时 |
| 关联 Issue | [ISSUE-065](../../issues/ISSUE-065.md) |
| 依赖 | [BE-ISS065-T01](ISS065-WRITING-QUALITY-DOCX-POLISH.md#be-iss065-t01)～[BE-ISS065-T04](ISS065-WRITING-QUALITY-DOCX-POLISH.md#be-iss065-t04) |
| PRD / 架构出处 | 覆盖视图导出前质检台；诚实记录阻断门禁；主 Agent 五条金标准 |
| 完成时交付 | [docs/delivery/BE-ISS065-T05.md](../delivery/BE-ISS065-T05.md)；另需 `docs/testing/` 验证记录 |
| 代码解释 | `docs/code/BE-ISS065-T05.md` |

范围：① 在 `technical_quality`（规则 4/5/8 或对应细项）加入确定性检测：表格语法破损（`⎮` 或未闭合多行破损表格）、子标题跳号/重号（如 `3.7` 后再现 `3.6` 或第 7 章出现 `1.`）、疑似虚拟人名集群（同表 ≥3 个张伟/李娜/王强/刘洋/陈晨/赵莉/吴涛/周婷）与 AI 自证尾句、跨章核心数值冲突（培训次数/年、日志留存期、可用率明显矛盾）；② 新增 `tests/backend/test_iss065_writing_quality_and_sanitizer.py`，覆盖用户列明的破损表格 DOCX 实测、编号纠偏、内部痕迹清理、PDF 空格折叠、财务/格式碎片拦截、质检口径、Ledger/Prompt 与新增质量检出；③ 跑新增测试与受影响后端聚焦回归（`test_iss064*`、`test_technical*`、`test_export*` 等，0 failed）；④ 跑 `python backend/bid-core/export_openapi.py --check`、前端 `tsc -b --noEmit`、`pnpm --dir frontend/web build`、`pnpm --dir frontend/web test`、`node scripts/check-project-governance.cjs`；⑤ 安全环境加载后重启本地 `127.0.0.1:8710` 验证 `/health`，不得丢失 `ICG_SECRET_KEY`。

候选文件：`backend/bid-core/icg/domain/technical_quality.py`、`tests/backend/test_iss065_writing_quality_and_sanitizer.py`、受影响后端测试、`docs/testing/iss065-writing-quality-verification-2026-11-30.md`。

可验证验收：

- [ ] 四类新增确定性检测均能命中并返回具体章节与修改提示；干净样本不误报。
- [ ] 新增测试文件全部通过，且包含 `python-docx` 对真实导出字节的对象级校验。
- [ ] 受影响后端聚焦回归 0 failed；失败项必须区分存量与新引入并修复新引入问题。
- [ ] OpenAPI check、前端类型检查、生产构建、前端单测、治理检查全部通过；若环境受限如实记录。
- [ ] 8710 重启后 `/health` 正常，安全环境变量加载方式不泄漏、不覆盖 `ICG_SECRET_KEY`。
- [ ] 交付文档明确「建议 PM 标 done」，但实际状态最高 only in-review；不声称真实 30B 已重跑整卷。
