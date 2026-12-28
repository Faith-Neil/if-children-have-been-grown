为什么有这个文件：记录 BE-ISS084-T04（红线台目视/形式/断链扩展与 PR #80 其余 5 尾项收口）的实际交付、验收证据、项目进度与同步记录。

它解决什么问题：避免评分要素缺失/埋没、形式废标与签章封装要求被逐行刷屏或漏检；同时防止人工重检洗白整卷废标约束缺口、外单位材料冒充自有证据、事实表修改后旧核验告警滞留，以及等值 SLA/频次被误报跨节冲突。

# BE-ISS084-T04 交付说明

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS084-T04 |
| 代码解释 | [BE-ISS084-T04](../code/BE-ISS084-T04.md) |
| 验收 | 定稿 §5.1、§5.3、§7.3 落地；新增 2 套 21 例合成测试；指定 7 个后端套件 170 passed / 0 failed；OpenAPI、治理检查、治理测试与 `git diff --check` 实跑通过；详见[验证记录](../testing/iss084-t04-verification.md) |
| 项目进度 | PR-4 本地实现与验证完成，最高 in-review；待 PR CI、QA/PD 复核，不建议当前标 done |
<!-- task-delivery:end -->

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS084-T04 |
| 状态 | in-review |
| 关联 Issue | [ISSUE-084](../../issues/ISSUE-084.md) |
| 实际修改 | `domain/redline_board.py` 新增 `scoring_phrase_missing`、`scoring_visual_buried`、`form_compliance_invalid`、`form_seal_packaging` 聚合；`human_queue.py` 重检技术整卷时重跑 `evaluate_volume` 并保留未修复 R31 约束事实；`evidence_gate.py` 注入租户企业别名、拦截外单位 holder、按证书动词紧邻主体归属并精确分隔合作实体；`technical_fact_sheet.py` 保存事实表后失效核验与偏离缓存；`technical_verifier.py` 核验缓存纳入事实表摘要并将跨节 SLA/频次改为归一化 Slot 双向兼容判定 |
| 验收证据 | `pytest` 指定 7 个后端文件：170 passed / 0 failed，73.60s；邻近核验器/证据门禁补充回归 38 passed / 0 failed；`export_openapi.py --check` exit 0；`check-project-governance.cjs` exit 0；治理测试 12/12 pass；`git diff --check` exit 0 |
| 项目进度 | 本地实现与验证完成，最高 in-review；待 PR CI 与人工复核 |
| 代码解释 | [BE-ISS084-T04](../code/BE-ISS084-T04.md) |
| 验证记录 | [ISSUE-084 T04 验证记录](../testing/iss084-t04-verification.md) |

## 关联与状态

- 日期：2026-12-21；里程碑：ISSUE-084 Wave 1 · PR-4；任务卡：[BE-ISS084-T04](../tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#be-iss084-t04)
- 分支 `feat/iss-084-pr4-redline-and-pr80-leftovers`，基线 `origin/main @ f12126a`（PR #81 合入后）
- 本地验收状态：通过；合入/发布状态：未合入、未发布
- 并行约束：本卡只提交 5 个独占生产文件、2 个新增测试文件与 3 个预建文档；不提交其他 Agent 在同一工作区的未收尾改动，不回退、不覆盖、不代修。

## 完成内容与变更文件

### 1. 红线台 4 类新根因聚合（`backend/bid-core/icg/domain/redline_board.py`）

1. **评分要素缺失**：`scoring_phrase_missing` 按小节聚合 `narrative/hybrid` 技术评分项的必要要素。全文（含标题）完全未出现才报；同小节多要素合并为一组。
2. **评分要素埋没**：`scoring_visual_buried` 只在要素存在于正文后部但未出现在小节标题、编号子标题、首段前 160 字或节首顶置表首列时提示人工改善位置。表格锚点只认首列，避免表尾技术细节误判为开篇露出。
3. **形式合规无效**：`form_compliance_invalid` 聚合承诺函四要素缺失、偏离表必需语义列/列数不齐/非法枚举/负偏离，以及 `section_refs.scan_internal_section_refs` 检出的内部节号断链。外部文献引用继续由共享扫描器豁免。
4. **签章封装提醒**：`form_seal_packaging` 对逐页盖章、骑缝章、公章/鲜章、签署、公证/原件、商务/封装、电子介质等全书要求只聚合 1 条卷级提醒，不逐行刷屏。
5. `_sections` 兼容带 `scoring_item_id`、`form_template_id` 或非 `narrative` 体裁元数据的目录叶，但父级章仍不会因元数据被误当叶子；既有挂载叶行为不变。

### 2. PR #80 尾项 #3：人工重检不得洗白整卷约束缺口（`human_queue.py`）

- 技术整卷章重检时用循环后的最新正文重建核验节、重跑 `evaluate_volume`，更新 `workflow["constraint_check"]` 与 task 级 `constraint_check`。
- 未修复的 `R31|TECH_CONSTRAINT_*` 缺失/冲突事实并入 `outcome["issues"]` 后再 `record_loop`：未修复项继续 open，修复项才关闭；非空时 `ALL_RESOLVED` 转为 `NEED_HUMAN`。
- 存储层不伪造卷级问题段落，`paragraph_index` 保持 `None`。受既有 `HumanIssue` API `int` 契约与本任务共享文件互斥限制，读取序列化层暂以 `-1` 作「无段落」哨兵；该限制已列入风险，需在后续契约任务中用显式 nullable/volume scope 替代。

### 3. PR #80 尾项 #4/#5：企业与合作方持证边界（`evidence_gate.py`）

- `EvidenceMaterials` 增加 `company_aliases` 元数据，`enterprise_materials_view` 注入 `company_display_name(state, company_id)`；企业完整工商/显示名称持证声明可按自有材料放行。
- own 层显式外单位组织 holder 不再被当作本公司材料；只允许 exact 或前后缀式同一主体/分支关系，避免「北京甲辰科技有限公司」因包含「甲辰科技」而冒认。
- `_partner_materials_for` 按归一化 `partner_entity_id or holder` 实体分组；唯一合作实体登记多张证书时，泛指「合作方持有…」可合并该实体证据，多实体未指名仍禁止混用。

### 4. PR #80 尾项 #6：事实表缓存失效（`technical_fact_sheet.py`、`technical_verifier.py`）

- 保存事实表后立即清除 `technical_verify`、各 response task 的 `verify_body_hash` 与 `technical_deviation_llm_cache`。
- 核验缓存哈希从「仅正文」升级为「正文 + 排序事实表 JSON 摘要」；写时刷新与读时懒刷新共用 `_verify_cache_hash`，即使绕过保存钩子直接改快照也能触发重算。

### 5. PR #80 尾项 #7：跨节 SLA/频次真冲突（`technical_verifier.py`）

- 跨节 SLA/cadence map 保留 `Slot` 代表对象，并改用 `metric_slots.compare` 双向判定，与红线台数值冲突逻辑同口径。
- 等值表达不误报：「不超过 30 分钟」/「30 分钟」、「1 小时」/「60 分钟」、「每月 1 次」/「每年 12 次」；真实冲突如 30/60 分钟或季度 1 次/年度 12 次仍报警。

### 5A. PR #82 最后封板（CI 与 Review 4 项）

- 跨节 SLA 点值在比较前统一为截止时限上界：`30分钟`、`30分钟内`、`不超过30分钟` 同形；`30分钟内` 与 `不超过60分钟` 正确报冲突，`至少30分钟` 仍保留下界语义并参与无界区间告警。
- 未传 `company_aliases` 的直接构造材料兼容使用 own 层 holder；已知租户别名时仍拦截外单位伪自有材料。
- 证书持有人绑定紧邻支配动词的主体，前置「某公司的合作方…」定语不再覆盖显式合作方持有人。
- 合作方材料按 `strip()` 后的精确 `partner_entity_id` 分组，`AB-1`/`AB1` 严格隔离；归一化名称只作正文匹配且要求无歧义。

### 6. 测试与文档

- 新增 `tests/backend/test_iss084_redline_visual_and_form.py` 10 例。
- 新增 `tests/backend/test_iss084_pr80_leftovers.py` 11 例。
- 覆写本交付文档、`docs/code/BE-ISS084-T04.md` 与 `docs/testing/iss084-t04-verification.md`。

## 接口边界说明

- 本卡没有新增 API 路由，没有修改 `workflow_schemas.py`、`spec/openapi/demo-v1.json` 或 `frontend/web/src/shared/types.ts`；OpenAPI 契约实跑无漂移。
- 红线台仍由 `/workspace` 读时派生返回，`root_cause_code/detail/fact_key/action` 是既有红线台 schema 内的值扩展，不改变字段形状。
- 前端 4 个新根因码的中文标签属 FE-INT-ISS084-T05 收口范围；本卡只交付后端事实与动作，不在后端伪造前端展示枚举。
- `paragraph_index=-1` 是读取序列化兼容哨兵，不是正文段落位置；存储层仍是 `None`。它需要契约 owner 在共享 schema 可修改时设计正式 `nullable` 或 `volume_scope` 表达。

## 验收结果

逐项见[验证记录](../testing/iss084-t04-verification.md)；摘要：

- 红线台扩展：通过。四类根因均按小节/事实聚合；签章封装全书只出一条；内部断链与外部引用豁免边界有合成回归。
- 尾项 #3：通过。HTTP 级 recheck 对未修复约束保持 `NEED_HUMAN/pending_human`，重复重检不制造重复问题，修复正文后旧约束问题关闭。
- 尾项 #4/#5：通过。企业全称放行、外单位 holder 拦截、infix 防冒认、唯一合作实体多证书合并均有回归。
- 尾项 #6：通过。保存事实表立即失效写时/读时核验缓存与偏离 LLM 缓存。
- 尾项 #7：通过。等值 SLA/频次无假冲突，真实冲突仍双向出现。
- 工程门禁：通过。OpenAPI、治理检查、治理测试、补丁空白检查均 exit 0。

## 项目进度

- 本卡完成本地实现与验证，最高 in-review；待 PR CI、QA 签署、PD 产品验收与 PM 确认，不建议当前标 done。
- 本卡不触碰 `192.168.35.17` / `192.168.35.19`，不进行部署或真实内网服务调用。

## 文档与 Issue 同步

| 对象 | 更新或无影响的理由 |
|---|---|
| PRD | 无影响：本卡收敛既有红线台、人工队列、证据门禁与事实核验边界，不新增 PRD 范围外页面或业务承诺 |
| ROADMAP | 无影响：PR-4 属 ISSUE-084 既定 Wave 1 实施切片，不改变发版路线 |
| ARCHITECTURE | 有影响但无需改图：仍在既有 backend domain 层内扩展 `redline_board/evidence_gate/human_queue/technical_fact_sheet/technical_verifier`，未新增服务、模块边界或持久化表 |
| Issue 看板/详情 | 本卡受文件互斥约束不修改共享 `issues/index.md` / `issues/ISSUE-084.md`；状态以本交付文档与 PR 为准，等待主 Agent 汇总同步 |
| TASK_BOARD / PROJECT_STATUS | 本卡受文件互斥约束不修改共享看板；状态最高 in-review，待主 Agent/PM 汇总 |
| DOCUMENT_INDEX | T00 已预建并登记本卡三份文档；本轮只覆写既有占位文件，不新增/移动/归档文档，因此无新增登记项 |

## 风险与后续

1. **`paragraph_index=-1` 兼容哨兵风险**：前端当前若直接渲染 `paragraph_index + 1` 可能显示「第 0 段」，且多个卷级问题会在按段落归并时落入同一组。根本修复应由共享契约/API owner 提供显式 nullable/volume-scope 表达，并让前端按卷级范围渲染。本卡因互斥边界未改共享 schema/前端。
2. **并行工作区风险**：本轮 OpenAPI/治理门禁在其他 Wave 1 Agent 同时修改工作区的情况下实跑通过；本 PR 只提交本卡独占文件。若 CI 暴露其他并行 PR 的半成品交互，应由对应 owner 修复，不能在本卡代改共享文件。
3. **T01 数据供给边界**：评分短语优先消费 T01 的 `required_phrases`；本卡保留标题/digest/旧 criteria 兼容回退，是为了覆盖存量和未挂载语义叶，不替代 T01 的正式抽取责任。
4. 全部验证为本地合成数据、假模型与测试仓储；真实 RAGFlow/MySQL/内网 Qwen 链路未在本卡实跑。

## rc3 Part 2 补充记录（2026-12-28）

目视可达性、形式校验、SLA 语义与阻断诊断、矩阵告警聚合。实现及定向、集成门禁详见 [rc3 Part 2 验证记录](../testing/iss084-rc3-part2-verification.md)；状态保持 in-review，不代表正式上线验收。
