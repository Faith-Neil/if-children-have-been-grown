为什么有这个文件：说明 BE-ISS079-T01 三笔功能提交与 Review 封板提交的实际代码改动、入口调用关系、数据状态与限制。

它解决什么问题：避免只看到文件清单却不知道每处修改的原因、过程和边界。

# BE-ISS079-T01：代码解释

- 对应任务、Issue、交付文档：[任务卡](../tasks/ISS079-WRITING-QUALITY-DEAI-SANITIZATION.md#be-iss079-t01)；[ISSUE-079](../../issues/ISSUE-079.md)；[交付](../delivery/BE-ISS079-T01.md)
- 日期、实际代码路径、提交 / PR：2026-12-11 起；分支 `feat/iss-079-writing-quality-de-ai-and-sanitization`；PR #72 未合并。功能提交 `b84e577`、`c185dc2`、`97b1a2c`，文档登记 `ef96087`，本说明随 Review 清零封板提交更新。

## 改了什么以及为什么

### Commit 1：解析净化与防穿透（`b84e577`）

- `technical_clause_cleaning.py`：把廉洁、资格、商务、程序类条款稳定分流为 `non_technical`；修复完整 SLA 句因末尾「小时/分钟」最后一个「时/钟」字被误当残句的问题。
- `technical_clause_extract.py`、`technical_fact_prefill.py`：引入格式/样表区识别，避免招标文件末尾填写模板中的示例 SLA、人数、证书占位值进入技术条款或事实预填。
- `scoring_table.py`：客观业绩、报价与确定性人员加分项不进入技术评分矩阵。
- `knowledge_anonymize.py`、`technical_rag_consume.py`、`writing_knowledge_prompt.py`：在知识库喂料前剥离外单位机构名与历史具体日期，降低模型照抄外项目材料的风险。

### Commit 2：写作引擎升级（`c185dc2`）

- `technical_blueprint.py`、`technical_volume.py`：为每节注入全书其余章节大纲、核心事实归属提示与按评分权重计算的目标字数，减少跨章重复背诵。
- `technical_section_prompt.py`：写作 Prompt 禁用星号冒号小标题、八股套话、假人名和假业绩；要求缺少真实人员/业绩/资质证据时使用结构化占位符。
- `industry_writing_guide.py`（新增）：纯离线行业写作指南，只按关键词识别行业类别，不访问公网、不携带真实客户专名。
- `text_humanizer.py`（新增）：生成后确定性去痕器，清洗模板拼贴、叠词病句、悬空占位和星号小标题；设计边界是不改真实 SLA、技术栈版本号和表格结构。

### Commit 3：导出与核验纠偏（`97b1a2c`）

- `export_sanitizer.py`：导出前清除字面星号残留，同时保留 `7*24`、`5*8` 等乘号语义。
- `technical_verifier.py`、`metric_slots.py`：降低人数子集、不同故障等级 SLA、巡检频次、「统信」子串、内部标签与跨行业词的过敏感误报。

### Review 清零封板提交（本轮）

1. `technical_clause_extract.py`
   - `_FORMAT_ZONE_START` / `_FORMAT_ZONE_END` 只接受独立成行的正式标题；
   - `_TOC_LEADER_OR_PAGE` 明确拒绝目录点线引导符与尾部页码；
   - `format_zone_offsets` 从「页粒度起点」改为逐页精确 `(start, end)` 区间列表，允许同页多次开闭与跨页延续；
   - `quote_in_format_zone` 按区间判断引文，兼容旧版 `int/None` 表示，避免存量调用误读。
2. `technical_fact_prefill.py`：`_strip_format_zones` 按精确区间删除样表文本，保留同页区间前后的正常正文，防止误删同页真实需求。
3. `technical_clause_cleaning.py`：程序/报价分类遇到同句独立可执行技术义务时豁免分流；豁免条件要求投标人侧义务与故障恢复、响应时限、巡检、备份等动作同时存在，避免时间数字或纯商务句被误保留。
4. `text_humanizer.py`：删除原 `本项目严格遵循……` 整句盲删规则；新增实质承诺识别。含等保等级、ITSS/ITIL、ISO/IEC/GB 编号、法规名称或量化 SLA 的句子保留，纯空洞套话仍清除。
5. `scoring_table.py`：人员类客观项改为三重判定——评分项属于人员/团队、细则含量化人数/证书/社保/年限、细则含确定性计分规则；任一主观评审词出现即保留为技术评分项。
6. `technical_verifier.py`：新增 `_fabrication_warnings` 轻量核验。
   - 假人名：只在人员配置/拟派人员/人员表语境提示，避免普通文本或结构化占位符误报；
   - 过往战绩：抽取含年份且带「曾为、承接、中标、完成验收、向某机构提供运维」等语义的句子，用招标/技术规范/事实表/项目材料字段组成轻量语料做佐证匹配；找不到同一年份与组织或内容片段时只输出 warning，不改正文、不阻断导出。
7. `technical_section_prompt.py`：补回「历史合同名称」红线准确措辞；预算裁剪时静态行业指南优先让位，避免通用指南挤掉招标原文要点。该改动是补跑存量门禁发现的红灯修复，不扩大业务范围。

## 入口和调用顺序

```text
招标文件页文本
  → technical_clause_extract.format_zone_offsets / apply_technical_extract
  → technical_clause_cleaning.non_tech_category / 清洗与重分流
  → technical_fact_prefill._strip_format_zones → 事实预填
  → scoring_table.normalize_scoring_rows / objective_or_price_item
  → technical_blueprint / technical_section_prompt / technical_volume
  → 模型生成正文
  → text_humanizer.humanize_chapters
  → export_sanitizer / docx_markdown
  → technical_verifier.verify_sections（含防造假 warning）
```

关键边界：格式样表区只在解析和事实证据侧隔离，不修改原始招标文件；防造假核验只给人工复核 warning，不自动删除、不改写正文。

## 数据与状态

- 不改变数据库 schema、API 契约、前端类型或 RBAC。
- 不改变 `workflow.files` 原始页文本；只在解析、事实预填和核验读取路径计算派生区间/语料。
- 核验 warning 继续走既有 `technical_verify` / `refresh_verification` 状态链；新增提示不引入新状态机。
- 未触碰冻结面：`knowledge_base.py`、`kb_admin.py`、`kb_preprocess.py`、`ragflow_client.py`、`ragflow_pipelines.py`、`technical_rag.py` 检索阶梯。

## 关键判断与异常

- 目录行与正文标题的区分依据是整行标题形态 + 目录引导符/页码排除，不使用项目专名或硬编码招标文件结构。
- 样表区区间结束于下一个独立强结构标题行行首；没有结束标题时延续到文档末，保持保守防穿透。
- 混合条款只有「投标人侧义务 + 可执行技术动作」同时成立才保留技术属性；纯总价包干、授权、程序办理仍分流。
- 「严格遵循」句只在存在具体标准、法规、等级或量化指标时保留；这不等于模型生成内容一定真实，仍由核验和人工复核把关。
- 年份战绩佐证匹配是启发式：语料缺项目材料时可能提示复核，语料存在同年同内容时不提示；它是风险提示而非事实真伪裁判。

## 验证与限制

见[验证记录](../testing/iss079-writing-quality-deai-sanitization-2026-12-11.md)。本轮未执行真实招标文件全量重生成、未写生产库、未重启生产服务；本地测试通过不直接证明生产正文质量达标。

## 2026-12-14 最终收口代码说明

- `text_humanizer.py`：重复引导标签扫描改为显式边界驱动，表格按单元格独立处理；`_AI_OPENER_PATTERNS` 与严格合规开头统一走“空洞删除、实质保留/无损剥离前缀”策略；悬空占位只匹配空标签或字面 `具体项`。
- `technical_clause_extract.py`：新增 `mask_format_zones`，用等长空白掩蔽样表字符，保留原始页文本与页内锚点；`quote_in_format_zone` 不再用 24 字短前缀武断判区，改为完整引文和去空白全文的全部命中消歧。
- `technical_model_extract.py`：`extract_with_model` 在构造扫描窗口前统一掩蔽格式样表区，因此事务外预跑与 `apply_technical_extract` 内直接调用走同一防护。
- `technical_clause_cleaning.py`：程序/包干混合句的乙方技术义务识别扩展到迁移、割接、部署、安装调试、调优、升级、培训、文档交付与验收。

实现边界不变：不修改原始招标页文本，不改 API/OpenAPI/前端，不触碰冻结检索面；防穿透是解析与模型输入侧派生掩蔽。
