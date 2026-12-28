为什么有这个文件：说明 BE-ISS084-T04 的实际代码路径、调用顺序、关键判断与限制。

它解决什么问题：让复核者能核对红线台 4 类根因聚合与 PR #80 五处边界尾项是否按定稿设计落地，而不是只看文件名猜测行为。

# BE-ISS084-T04：代码解释

- 对应任务、Issue、交付文档：[BE-ISS084-T04](../tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#be-iss084-t04)、[ISSUE-084](../../issues/ISSUE-084.md)、[交付说明](../delivery/BE-ISS084-T04.md)
- 日期：2026-12-21；分支 `feat/iss-084-pr4-redline-and-pr80-leftovers`；基线 `origin/main @ f12126a`
- 实际代码路径：`backend/bid-core/icg/domain/redline_board.py`、`evidence_gate.py`、`human_queue.py`、`technical_fact_sheet.py`、`technical_verifier.py`，以及 `tests/backend/test_iss084_redline_visual_and_form.py`、`tests/backend/test_iss084_pr80_leftovers.py`

## 1. 红线台 4 类根因聚合

`build_redline_board` 的三栏结构、分组键与只读语义不变，新增逻辑全部在既有分组器内落地：

1. `_sections` 在保留原「任务/条款挂载叶」口径的基础上，兼容带有 `scoring_item_id`、`form_template_id` 或非 `narrative` 体裁元数据的目录叶。父级章仍不因元数据被误当叶子；无元数据的普通空骨架不进入扫描。
2. `_collect_scoring_visual` 按小节读取评分项 `required_phrases`：
   - 全文（含本节标题）完全未出现 → `technical_redline / scoring_phrase_missing`；
   - 正文后部出现，但未出现在本节标题、编号子标题、首段前 160 字或节首顶置表首列 → `manual_completion / scoring_visual_buried`；
   - 只处理 `narrative/hybrid` 且 `volume=technical` 的评分项。标题上复制的 `required_phrases` 优先，缺失时回退 digest 行、子项标题，最后才对旧数据做保守的规则派生；派生会剔除分值、打分套话，避免把「得满分」当评分要素。
   - 聚合键仍含 `fact_key=scoring.<S-id>` 与 section key，因此同一小节多个缺失/埋没要素合并为一组，不逐行刷屏。
3. `_collect_form_compliance` 生成 `technical_redline / form_compliance_invalid`：
   - `commitment_letter` 检查称呼、承诺正文、`特此承诺` 结语、签署盖章栏四要素，缺一算一项但同节只聚一组；
   - `deviation_table` 检查模板必需语义列、行/表头列数、偏离状态枚举与负偏离登记；空模板回退到 `tender_req/bid_response/deviation_status` 三个基本角色；
   - 调 `section_refs.scan_internal_section_refs` 扫自由正文内部节号断链，外部文献白名单仍由共享扫描器豁免。断链 quote 固定为标准引用形式，detail 只截取所在行上下文，避免把下一行的外部引用卷进同一项。
4. `_collect_form_seal_packaging` 对全书 `form_requirements` 只追加一条 `manual_completion / form_seal_packaging`：覆盖逐页盖章、骑缝章、公章/鲜章、法代或授权代表签署、正副本份数、公证/原件/第三方书面交付、商务卷或线下递交文件、电子介质与格式。多条形式要求合并进同一 detail，绝不一要求一组。

## 2. 尾项 #3：重检不洗白整卷约束缺口

`human_queue.recheck_chapter` 的原段落级循环保持不变。只有当目标章等于 `technical_outline.chapter_id` 时，新增 `_refresh_volume_constraint_findings`：

1. 用循环后的最新正文切出 `_verification_sections`；
2. 重跑 `evaluate_volume` 并回写 `workflow["constraint_check"]` 与各 task 的 `constraint_check`；
3. 复用 `technical_volume._constraint_loop_findings` 生成 `R31|TECH_CONSTRAINT_*` 指纹事实；
4. 将这些事实并入 `outcome["issues"]` 后再交给 `record_loop`。这样未修复指纹会再次出现，不会被 `fp not in seen` 逻辑标成 resolved；修复后自然不再出现，旧问题才会关闭；
5. 若原结果是 `ALL_RESOLVED` 且仍有约束缺口，改为 `NEED_HUMAN`。

卷级事实在存储层仍保持 `paragraph_index=None`，不伪造正文位置。当前 `HumanIssue` API 契约要求 `int`，而本任务禁止修改共享 schema；因此 `_public_issue` 只在读取序列化层把「无段落」转换为 `-1` 哨兵，且编辑权限仍因无段落位置关闭。这不是正文行号，也不参与段落键定位。

## 3. 尾项 #4/#5：证据持有人与唯一合作实体

`EvidenceMaterials` 仍是 `str` 子类，新增两个不影响字符串拼接的元数据属性：`material_items` 与 `company_aliases`。

- `enterprise_materials_view` 从 `company_display_name(state, company_id)` 注入租户工商/显示全称。资料条目继续输出 `source_tier/partner_entity_id/holder/text`。
- `certification_hits` 合并 `company_aliases` 到 `own_aliases`，所以正文写「<租户全称>持有 ISO27001」时能被认定为本公司持证声明。调用方直接构造 `EvidenceMaterials` 且未提供租户别名时，own 层条目自身 holder 作为兼容别名；一旦调用方提供租户别名，仍以租户别名为准。
- `own` 层级条目若显式 `holder` 是外单位组织，不进入 `own_materials`。匹配只允许 exact 或前后缀式同一主体/分支关系；「北京甲辰科技有限公司」不能因为包含别名「甲辰科技」而冒充本租户。人员姓名不会因缺少组织后缀被误拦。
- 证书声明先定位当前命中动词，再取紧邻支配该动词的主体：前置「甲辰科技有限公司的合作方…」只是定语，不覆盖后面的显式合作方持有人；同句多个证书声称不会共用第一处主体。
- `_partner_materials_for` 按 `strip()` 后的精确 `partner_entity_id` 分组，`AB-1` 与 `AB1` 不合并；无 entity id 时才回退到归一化 holder/item id。正文匹配可使用归一化名称，但同一归一化名称命中多个实体时视为歧义，不得合并证据。泛指「合作方持有…」仍只在唯一实体且无显式其他主体时回退。

## 4. 尾项 #6：事实表保存后的核验缓存失效

`update_global_fact_sheet` 在更新 live sheet 与冻结 snapshot 后，立即：

- `workflow.pop("technical_verify", None)`；
- 清除每个 response task 的 `verify_body_hash`；
- `workflow.pop("technical_deviation_llm_cache", None)`。

`technical_verifier` 同时把写时/读时哈希升级为 `_verify_cache_hash(body, sheet)`：正文原文加上 `prompt_fact_sheet_json(workflow)` 的排序 JSON 摘要后再做 SHA-256。即使调用方绕开保存钩子直接改 snapshot，读侧 `effective_verify_warnings` 也会因哈希不一致重算，形成双保险。事实表键序变化不会产生不同哈希。

## 5. 尾项 #7：跨节 SLA/频次真冲突判定

`verify_sections` 的 SLA 与 cadence 跨节 map 现在保留 `Slot` 代表对象，而不是只比较 `(low, high, unit)` 裸元组。

- 同维度、同严重度才比较；人数仍保留原有独立口径；
- SLA 点值进入跨节 map 前统一按截止时限上界表示，因此 `30分钟`、`30分钟内`、`不超过30分钟` 同形；`至少30分钟` 等显式下界不改成上界，仍以 `不少于30minute` 参与告警；
- 每个本地值与他节值执行 `compare(local, other)` 与 `compare(other, local)`，任一方向非 `ok` 才报警，与 `redline_board._collect_numeric_conflicts` 的判定口径一致；
- 因此「不超过 30 分钟」与「30 分钟」可兼容、「1 小时」与「60 分钟」在 canonical minute 单位下等价、「每月 1 次」与「每年 12 次」等价；而「30 分钟内」与「不超过 60 分钟」、「30 分钟」与「60 分钟」、季度 1 次与年度 12 次仍会双向告警。

## 6. 测试入口

- `tests/backend/test_iss084_redline_visual_and_form.py`：10 例，覆盖缺失/埋没聚合、四类目视锚点、旧 criteria 派生、子项/标题短语兼容、承诺函四要素、偏离表列/枚举/负偏离、内部断链外部豁免、全书唯一签章封装提醒。
- `tests/backend/test_iss084_pr80_leftovers.py`：11 例，覆盖 recheck HTTP 级不洗白且修复后关闭、企业全称放行、外单位 holder 拦截、别名 infix 防冒认、无租户别名兼容、紧邻主体归属、精确合作实体隔离、单合作实体多证书、事实表缓存失效、读侧哈希双保险、跨节 SLA/频次兼容与真冲突。

## 数据与状态

- 不修改数据库 schema，不做批量迁移；新增元数据均为读时兼容结构。
- 红线台仍是读时派生，不持久化，不修改正文、不放行问题、不自动拍板。
- 未修改 `workflow_schemas.py`、OpenAPI spec、前端 shared types、TASK_BOARD、PROJECT_STATUS、DOCUMENT_INDEX、Issue 文件、`workflow_orchestrator.py` 或其他共享热点。

## 限制

- 前端四个新根因码的中文标签由 FE-INT-ISS084-T05 统一收口，本卡不新增前端映射。
- 当前验证使用合成数据与测试仓储；未连接真实 RAGFlow、内网 Qwen、生产 MySQL，也未连接或部署 `192.168.35.17` / `192.168.35.19`。

## rc3 Part 2 补充记录（2026-12-28）

目视可达性、形式校验、SLA 语义与阻断诊断、矩阵告警聚合。实现及定向、集成门禁详见 [rc3 Part 2 验证记录](../testing/iss084-rc3-part2-verification.md)；状态保持 in-review，不代表正式上线验收。
