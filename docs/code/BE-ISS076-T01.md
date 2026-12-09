# BE-ISS076-T01 代码说明

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS076-T01 |
| 关联 Issue | [ISSUE-076](../../issues/ISSUE-076.md) |
| 交付说明 | [../delivery/BE-ISS076-T01.md](../delivery/BE-ISS076-T01.md) |
| 验证记录 | [../testing/iss076-generic-parse-mount-kb-verify-2026-12-08.md](../testing/iss076-generic-parse-mount-kb-verify-2026-12-08.md) |

## 修改范围

新增：

- `backend/bid-core/icg/domain/tender_identity.py`
- `backend/bid-core/icg/domain/scoring_table.py`
- `tests/backend/iss076_fixtures.py`（跨行业合成样本）
- `tests/backend/test_iss076_identity_scoring.py`

修改：

- `backend/bid-core/icg/domain/technical_model_extract.py`（EXTRACT_SYSTEM who/agency 分离；who_candidates 多块累积；absorb_model_facts 不再直写客户名）
- `backend/bid-core/icg/domain/technical_clause_extract.py`（extract_scoring_rows 列解析优先+状态机补漏合并；身份裁决接线；兜底合并与评分审计）
- `backend/bid-core/icg/domain/tender_orchestrator.py`（事务外评分兜底预跑）
- `backend/bid-core/icg/domain/technical_fact_sheet.py`（身份优先级：technical_identity > 模型候选（非强代理）> 旧缓存（非强代理）> 事实表查找）
- `backend/bid-core/icg/domain/technical_outline.py`（confirm_directory 409 SCORING_EXTRACT_MISSING 门禁）
- `backend/bid-core/icg/domain/outline_orchestrator.py`（acknowledge_scoring_missing 透传）
- `backend/bid-core/icg/domain/technical_digest.py`（recover_scoring_table_rows 去硬编码样本标题）
- `backend/bid-core/icg/domain/workflow_schemas.py`（PlanRequest/GlobalFactSheet 契约）
- `backend/bid-core/icg/domain/errors.py` / `frozen_error_codes.py`（SCORING_EXTRACT_MISSING 注册）
- `backend/bid-core/icg/domain/parse_jobs.py`（完成文案如实化）
- `spec/openapi/demo-v1.json`（契约重导出）

## 实现说明

### 1. tender_identity——角色锚定身份抽取

核心思路：业主、代理机构、项目名是三个不同角色，先各自锚定再裁决，而不是「第一个非空块胜出」。

- **四种表单形态**：`_scan_label_value` 统一扫描——表格相邻单元格（标签格+值格）、单元格内「标签：值」、纯文本「标签：值」、一格一行逐格渲染。一格一行形态下标签行与值行之间常隔着结构性填充行（条款号/条款名称/编列内容/序号数字），向前看最多 4 行穿透；填充词在 `_viable` 全局禁止作为身份值。
- **句式锚定**：`受 X 的委托`（业主）、`X（招标人/采购人）`（业主）、`X（招标代理机构）`（代理）、公告标题「关于 X 的招标/采购」兜底项目名。
- **打分与裁决**：标签锚定基础 3 分、前 3 页 +1、重复出现每次 +0.5（上限 +2）、句式锚定基础 4 分；业主候选值命中代理特征词（代理/咨询/造价/受托/项目管理公司）罚 5 分、与代理行/服务费行同框罚 4 分。先定代理机构，再排除与其同值的业主候选。
- **边界约束 1（防误杀合法咨询类业主）**：罚分只是降权不是排除——无更高分候选时咨询类业主仍保留为 client_name，`identity_warnings` 产出「含咨询/项目管理特征，请人工复核」警示；业主=代理值或命中强代理特征时产出「疑似为招标代理机构」警示。
- **模型 who 候选**：按频次 +1/次（上限 +2）参与加权，命中强代理特征或等于已识别代理时一律排除。无标签锚定且无模型候选时宁缺不编（全空）。

### 2. scoring_table——列感知评分表解析

- **列同义词映射**：`_head_role` 把表头格归类为 number/factor/criteria/score/category 五种列角色，同义词组覆盖评分因素/评审因素/评分项目/评审项目/评分内容…×评分标准/评审标准/评分细则…×分值/分数/满分/标准分/权重…。
- **行解析**：左缺格（跨页合并单元格续表）按列对齐右侧、缺失格继承上一行；多出格并入 criteria，末格为裸数字时按位置分值列对待（表头分值格缺失/合并变体）。
- **分值解析优先级**：score 列 → 行尾位置分值 → factor/criteria 内嵌分值形态（部分总分格 技术部分（30分） 的分值隔离，不作行分值）。
- **分工红线**：表头无分值列且分值只能从内嵌形态抠出的表（CQ 式父子层级表）整体让位原状态机——它是内嵌分值表的权威解析器，列解析若插手会产生无父项上下文的劣化重复行。列解析的主战场是带分值列语义的表。
- **一格一行形态**：`_parse_line_by_line` 识别连续 ≥2 个表头词行确定列数 k，后续按 k 行一组解析，score 位可解析才接受。
- **跨页续表**：活动表头跨页保持，页眉页脚短行不中断；连续 ≥2 行长度 >30 的非表格正文或结构标题结束表格。
- **商务排除**：部分上下文（技术部分/商务部分/价格部分总分格）逐格追踪，商务/价格部分行与客观分（报价/资质/业绩）不计入技术评分。

### 3. extract_scoring_rows 合并纪律

列解析行先入，状态机行按评分项身份合并补漏。身份判定不用子串包含（父子层级中「服务质量保证措施」与「服务质量保证措施-服务规范措施」是两个独立评分行），改为精确相等或父前缀变体尾段相等。命中时状态机行的父前缀 score_item 与空缺元数据（criteria/star/scoring_group/score）并入列解析行。

### 4. 零命中兜底链路与 409 门禁

- `tender_orchestrator`：模型抽取（事务外）完成后，逐文件检查 `scoring_signal`——有信号页但 `parse_scoring_tables` 与模型 `scoring_count` 均为 0 时调 `extract_scoring_with_model`；无本地模型也显式调用以获得 `error="no local model"` 记录。结果按文件 identity 存入 `scoring_fallbacks`，事务内传给 `apply_technical_extract`。
- `verify_llm_scoring_items`：quote 紧凑后必须回原文命中（或前 16 字命中），score 数字必须出现在 quote 或该页原文；不过的进 rejected 审计。
- `apply_technical_extract`：兜底项以 `extract_source="scoring_llm_fallback"` 合并补漏（按评分项身份去重）；`scoring_extract_audit` 记录 signal_pages/table_rows/heuristic_rows/model_rows/llm_fallback 全链路审计；`scoring_extract_missing = bool(signal_pages and not final_scoring_rows)`。
- `confirm_directory`：`scoring_extract_missing` 且未确认时抛 409 `SCORING_EXTRACT_MISSING`（details 带 signal_pages 与审计），`acknowledge_scoring_missing=True` 放行。参数链：API PlanRequest → model_dump → workflow.plan payload → outline_orchestrator → confirm_directory。

### 5. 身份裁决写回与事实表优先级

`apply_technical_extract` 中身份裁决在 payload 解析之后执行（事务外预跑与直跑路径都能拿到 who 候选；旧 payload 只有 `who` 单值时兼容）。裁决结论写回 `technical_facts["客户名"]`——写回的是角色锚定裁决结果而非模型原值，digest/写作提示等下游消费方语义不变。多文件合并按 client_evidence.score 较高者胜出，候选清单累计。`technical_fact_sheet` 优先级：technical_identity > 模型候选（非强代理特征）> 旧缓存（非强代理）> 事实表查找；项目理解命中代理服务费特征时禁用；fact sheet 派生 `agency_name` 与 `identity_warnings` 只读字段。

### 6. digest 回补去硬编码

`recover_scoring_table_rows` 不再用「方案服务评分表/商务资质评分表」样本标题切片，改为：命中评标/评分章节词（SCORING_SECTION_HINT）的页内回补 `序号|内容|分值|满分` 管道行 + 列感知解析命中行，按 score_item 去重。

## 设计边界

本卡不改动条款清洗/挂载（T02）、知识库喂料（T03）、核验器（T04）与前端（T05）。冻结面（knowledge_base/kb_admin/kb_preprocess/ragflow_client/ragflow_pipelines/technical_rag 检索阶梯）零触碰。LLM 兜底严格在事务外，不进 `apply_technical_extract` 持锁区——传入的是预跑结果不是模型调用。
