为什么有这个文件：解释 BE-ISS084-T01（PR-1 评分五件套层级树 + 形式模板语义分流 + 评分 2 尾项）的实现要点与关键路径，供复核对照。

它解决什么问题：五件套层级树、分卷同源去重与形式模板拓扑识别涉及多条隐蔽的数据流与判定顺序，复核者需要一份按执行顺序排列的地图。

# BE-ISS084-T01 代码说明

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS084-T01 |
| 状态 | in-review |
| 关联 Issue | [ISSUE-084](../../issues/ISSUE-084.md) |
| 任务卡 | [ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE](../tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#be-iss084-t01) |
| 设计真源 | [2026-12-21 ISSUE-084 架构设计与多智能体并行实施计划（定稿）](../superpowers/specs/2026-12-21-iss084-architecture-design.md) |

## 数据流总览

```
招标文件 pages
 ├─ parse_scoring_tables（scoring_table.py）
 │    ├─ part_name 分区标签落行 + category 拼合 → scoring_volume 置顶裁决（尾项 #2）
 │    ├─ 商务/价格行携带 volume 保留（尾项 #1，不再解析即丢）
 │    └─ annotate_scoring_row → build_scoring_five_pack（五件套自动补齐）
 ├─ extract_scoring_rows（technical_clause_extract.py）
 │    ├─ ScoringRow → TechnicalClause（五件套 + part_name 入 extra）
 │    └─ 状态机行合并：volume 同源守卫（同名不同卷不互吞）
 ├─ apply_technical_extract
 │    ├─ 评分行合入矩阵：精确匹配 + volume 冲突跳过；落库去重一键多行索引
 │    ├─ ensure_five_pack_extra：状态机/模型兜底行同源补齐五件套
 │    └─ sync_scoring_remark_forms：remarks_constraints → form_requirements（源 C）
 ├─ extract_form_requirements（form_template_extract.py，orchestrator 事务外）
 │    ├─ 源 A：format_zone_offsets 格式区分流（表格/信函/签署/电子）
 │    ├─ 源 B：mask_format_zones 后的区外指令（签署/份数/电子/第三方交付）
 │    └─ 可选 LLM 单次轻量 JSON 精修 → merge_form_requirements 幂等落库
 └─ build_digest（technical_digest.py）
      ├─ S 组携带五件套；结构证据优先于关键词清洗
      └─ link_scoring_form_ids：S 编号回填 linked_scoring_ids（闭环）
```

## 1. `domain/scoring_table.py`（+484 行）

### 层级树 `parse_criteria_hierarchy(criteria, total_score)`

- 四族序号正则：A`（一）`、B`（1）`、C`①②`、D`1、`/`1. `（含点后空格变体，行首/换行/分号/冒号/句号后 anchored）。
- **连续递增守卫**（`_ascending_run`）：候选序号必须自成环——从 1 起连续 +1。`1.5倍`（点后是数字，lookahead 直接拒绝）、`2.2.4条`、`7×24`、跳号`(1)(3)(5)`均无法成环，零误拆。D 族额外要求序号后紧跟非数字非空白字符（防版本号/小数）。
- 子项切片取两序号之间文本；内嵌小分按`（N分）`→`N-M分`→`得N分`优先级取切片前 80 字，防止把后续子项或档位分错挂本项。
- `parent_summary` = 首个序号前总述；无层级时 sub_items 为空，调用方回退完整 criteria。

### 五件套 `build_scoring_five_pack(row)`

幂等（显式非空值保留，空缺确定性补齐）：

- `required_phrases`：并列宾语引导词（围绕/包含/涵盖/针对/包括）+ 子项标题，`_clean_phrase` 剥内嵌分值与「评审/评价/考核」动作词尾，`_GRADING_CLICHE` 剔除打分套话（方案合理/得满分/酌情扣分等）——这些是评委目视锚点，必须是评标对象本体。
- `remarks_constraints`：按句扫描`_PROVIDE_VERB`/`_SEAL_RULE`；承诺函→commitment_letter、检测报告/公证书/原厂授权→formal_deliverable、纯盖章→seal；`zero_score_if_missing` 由「不得分/计0分」判定。
- `grading_rubric`：tiered（档位+区间/单分）/deduction（每缺/少…扣N分）/zero_redlines（未提供/缺少/缺项/漏项/否则…不得分）/mixed/flat。
- `cross_references`：`详见/参见/参照 第X章（第Y节）/附件N`。
- `evidence_format`：scheme_narrative/commitment_letter/certificate_scan/contract_invoice/test_report/screenshot_architecture。

### 尾项 #1/#2

- `scoring_volume(item, criteria, category, quote, part_name)`：part_name 置顶——`商务部分/商务评审/商务评分/商务标`→business，`价格部分/报价部分/价格评审`→price，压过一切细分类别中性词。
- `parse_scoring_tables`：`row.part_name = part_context` 落行、`part_context·category` 拼合后再 `annotate_scoring_row`；volume ∈ {business, price} 的行计数 `non_technical_rows` 并保留输出；`skipped_business` 兼容别名同值。
- `normalize_scoring_rows` 去重键 `(row.volume, _scoring_item_key(row.item), row.score)`：双分部同名同分各留一行。客观/价格公式行仍由 `objective_or_price_item` 过滤（既有行为不变）。

## 2. `domain/form_template_extract.py`（新增 755 行）

### 判定顺序的设计理由

列角色分类器按**特异性优先**排序：seq → deviation_status → section_page_ref → clause_no → bid_response → tender_req → remark。复合词因此归位正确：「偏离说明」偏离压过说明、「投标参数」投标压过参数、「招标条款号」条款号压过招标、「响应情况」是偏离枚举列而非应答内容列。

### 关键函数

- `table_is_deviation(columns, nearby_notes)`：tender_req（或 clause_no）+ bid_response + deviation_status（或表注含正偏离/负偏离/逐条响应）——与表名完全无关。
- `split_candidate_units`：连续管道行聚为表单元、行间文字聚为文本单元，表前 ≤40 字非句子短行并入作标题（样表标题拓扑而非表名匹配）。
- `_notes_around`：表前后文本块的填写说明（填表规则常写在表外），供 deviation 补判与 `fill_rules` 抽取（`scope_mode` all/deviations_only、comply/exceed/deviate 字面值）。
- `detect_letter_structure`：四要素命中 ≥2 判 letter；`delegation_letter`（授权委托书）剔除、`bid_letter`（投标函/报价函）归 business 卷。
- `extract_seal_rule`/`extract_electronic_spec`/`extract_formal_deliverables`：每页盖章/骑缝章/公章/法代签字/正副本份数；U盘介质+格式+纸质一致性；检测报告/公证书/原厂授权指令句。
- `infer_target_volume`：封装词独中→packaging；技术词/商务词组合裁决；商务词表刻意不含裸「投标」（格式区满篇皆是，会毒化判定）。
- `template_id`：`genre+标题+列头+额外特征`sha1 前 10 位内容寻址——同模板跨文件/跨重解析幂等合并（`_merge_one` 空缺互补、列表去重、绝不覆盖显式值）。
- `refine_forms_with_model`：单次批量调用；只覆盖合法枚举（VALID_GENRES/VALID_VOLUMES/VALID_ROLES）；`template_id` 对不上的 patch 直接丢弃（模型严禁发明新模板）；超时/解析失败显式落 `audit["model_error"]`。
- `sync_scoring_remark_forms`：评分行 `remarks_constraints` → commitment_letter/formal_deliverable/signature_seal 形式项（`origin="scoring_remark"`），`_linked_scoring_keys` 暂存评分项名。
- `link_scoring_form_ids`：digest 建成后把评分项名归一化匹配 S 编号回填 `linked_scoring_ids`。

## 3. `domain/technical_clause_extract.py`（+129/-51 行）

- `extract_scoring_rows`：ScoringRow→TechnicalClause 转化携带五件套+part_name；状态机合并 `volume_conflicts` 守卫（双方都有有效 volume 且不同才拦截，缺省不拦——存量状态机行无 volume）。
- `apply_technical_extract` 评分行合并：`_exact_hit` 候选先过 `_volume_conflicts`；`_merge_scoring_metadata` 容器字段空缺互补（空 list/dict 不算有效值，绝不反向覆盖）。
- 落库去重：`index` 升级为 `matter_key → list[row]` 一键多行；`_dedupe_hit` 精确命中时评分行双方 volume 冲突即跳过→各自独立成行；无 scoring_volume 的存量行/无 volume 的条款不拦截（读时兼容）。
- `_remember_scoring`：五件套+part_name 上行 requirements 行；`scoring_volume` 推断补传 part_name。
- `final_scoring_rows` 确定后：`ensure_five_pack_extra` 统一兜底 → `sync_scoring_remark_forms` 桥接 → 审计落 `form_extract_audit.scoring_remark_forms`。

## 4. `domain/technical_digest.py`（+37/-8 行）

- `_rows` 结构证据优先：`scoring_structural_technical`（评分行且 volume 裁决为 technical）豁免 `SCOPE_NON_TECHNICAL` 与 `row_is_non_tech` 拦截——评分标准提及「承诺函」的技术评分行不再丢 S 编号；`SCOPE_FRAGMENT` 残句拦截不受影响。
- S 组五件套空缺互补（同组多行合并）；`recover_scoring_table_rows` 回补行同样携带。
- `build_digest` 末尾 `link_scoring_form_ids` 回填闭环；异常落 `form_extract_audit.link_scoring_error` 显式审计，不阻塞主链路。
- `scoring_volume_for_row` 推断补传 part_name。

## 5. `domain/tender_orchestrator.py`（+18 行）

- 事务外（`usable_local_model` 块外、scoring 兜底循环后）：逐文件 `extract_form_requirements(result.pages, identity, model=provider)`——provider 为 None 时纯确定性兜底，不占事务时长。
- 事务内：首轮为 `apply_technical_extract` 后 `merge_form_requirements` 幂等落库；**封板轮更正为 `store_file_form_items` 先于 `apply_technical_extract`**（整桶替换时序约束，见 §6.4）；逐文件审计入 `form_extract_files`，汇总入 `form_extract_audit`（files/items 计数）。

## 反过拟合自查

- 生产代码零样本专名（`test_no_synthetic_proper_nouns_in_production_code` 通过）；零固定表名匹配（deviation 判定只看列拓扑）；零行业分支。
- 测试样本全合成虚构（医疗/工程/制造形态对照只取结构特征：汉字序号族/扣分制/逐项赋分）。

## 6. 封板轮代码变更（2026-12-22，PR #83 审查闭环）

### 6.1 `domain/scoring_table.py`：备注列角色 + 分区预绑定

- `REMARK_HEADS`（备注/评审备注/评分备注/备注说明）与 `_head_role` 的 `remark` 角色：表头无论 `评审因素|评分标准|备注|分值` 还是 `…|分值|备注` 形态都显式映射备注列；复合词优先级不变（评分说明仍归 criteria）。
- `ScoringRow.remarks` 独立字段：`_row_from_cells` 只读本行显式格（rowspan 左缺对齐后仍属本行），**不进 `values` 跨行继承缓存**——空白备注即无备注，绝不沿用上一行；备注不再经 `extra_cells` 并入 criteria，分值解析语料彻底无备注污染。
- `build_scoring_five_pack` 提取语料 = `criteria`（空则 `quote`）+ `；` + 备注原文：承诺函/第三方报告/否则不得分等硬约束照常进 `remarks_constraints`/`grading_rubric` 提取。
- `_row_from_cells` 新增 `part_context` 参数：行构造时先落 `part_name` 再首次 `annotate_scoring_row`——`scoring_volume` 分区锁定先于公式语义生效，商务部分下提及基准价/偏差率的行（如「价格评估」）直接锁定 `business`，不再被首次推断粘成 `price` 后无法纠正。

### 6.2 `domain/parse_postprocess.py`：分卷分组（授权文件）

- `plan_merges` 候选对循环前置拦截：两条均带 `scoring_volume` ∈ {technical,business,price} 且不同 → 跳过（不 union、不出建议）；任一方缺省（非评分行或存量行）不拦截，同卷重复去重语义零变化。评分行 `scoring_volume` 字段由 `technical_clause_extract` 落库时写入（PR-1 首轮已有），本修复补齐后处理消费端。

### 6.3 `domain/technical_clause_extract.py`：技术/全量计数拆分 + 重建挂钩

- 文件审计新增 `technical_scoring_rows`：逐子句按 `extra.volume`（缺省按 `scoring_volume()` 规则推断，与落库推断链同源）裁决后计数。
- `refresh_scoring_extract_gate`：聚合 `technical_scoring_rows`（存量审计缺键回退 `scoring_rows`——彼时商务行未入库，口径等价），`scoring_extract_missing` 改用技术计数判定；全量 `scoring_rows` 保留审计可见性。
- 同函数末尾挂钩 `rebuild_form_requirements`：文件替代/删除刷新门禁的同一时机活跃形式库重建；异常显式落 `form_extract_audit.rebuild_error`，不阻断门禁刷新、绝不静默吞错。

### 6.4 `domain/tender_orchestrator.py`：兜底口径 + 落库时序

- 技术评分兜底跳过判定：`technical_table_rows = [r for r in table_rows if r.volume == "technical"]`——商务/价格评分表存在不再顶替技术兜底（模型 `scoring` 提示词本就只收技术评分，两处口径一致）。
- 形式库落库时序：`store_file_form_items`（整桶替换）**先于** `apply_technical_extract` 执行——后者内部的 `sync_scoring_remark_forms`（源 C）并入同一文件桶；若顺序颠倒，整桶替换会冲掉刚生成的备注条目。

### 6.5 `domain/form_template_extract.py`：逐文件存储、交付物身份、多信函扫描

- **逐文件存储层**：`form_requirement_files[file_id] = [items]`；`store_file_form_items` 整桶替换（重解析语义）、`add_file_form_items` 追加并入（template_id 去重）、`rebuild_form_requirements` 修剪 superseded/已删除文件桶后重建活跃 `form_requirements`——按 `tender_files.order` 倒序（补遗/新版先合并）配合 `_merge_one` 空缺互补语义，同模板新版显式规则自然优先。`merge_form_requirements` 收编为按 `source_ref.file_id` 路由的兼容包装并如实汇总 added/merged 计数。
- **交付物身份**：`_deliverable_subject` 取类型词前 ≤10 字名词段，从左起连续剥除主语/动作词（投标人/供应商/须/提供/出具/复印件……）得归一化限定语——「性能测试报告」「可靠性测试报告」身份各异；同主题不同措辞因 `template_id` 只含主题不含整句而自然去重。
- **多信函扫描**：遍历全部文本单元 + 整块回退，无提前 break；授权书类（词族补「法定代表人授权/授权书」）仅 `continue`；`_letter_key`（称呼+首条义务+结语归一化）登记已识别信函，整块回退命中同键即跳过，不重复合并。

### 6.6 `tests/backend/test_iss076_review_closeout.py`：5 例断言 volume 语义升级（授权文件）

- 分区继承行为本身不变，断言表示层从「行被丢弃」升级为「行保留且 `volume` 归属正确」；新增离开分区后恢复内容推断（`质量保障方案` 回到 `technical`）的补强断言。

## rc3 Part 2 补充记录（2026-12-28）

清零评分卷别、OCR 评分项与截断折行三处上游回归。实现及定向、集成门禁详见 [rc3 Part 2 验证记录](../testing/iss084-rc3-part2-verification.md)；状态保持 in-review，不代表正式上线验收。
