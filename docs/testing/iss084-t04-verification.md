为什么有这个文件：记录 BE-ISS084-T04 的真实验证命令、结果、覆盖范围与局限。

它解决什么问题：防止把局部单测或静态检查误写成全链路通过，并让复核者能重跑同一批本地极速门禁。

# ISSUE-084 T04 验证记录（2026-12-21）

| 项目 | 内容 |
|---|---|
| Issue | [ISSUE-084](../../issues/ISSUE-084.md) |
| 任务 | [BE-ISS084-T04](../tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#be-iss084-t04) |
| 分支 | `feat/iss-084-pr4-redline-and-pr80-leftovers` |
| 基线 | `origin/main @ f12126a`（PR #81 合入后） |
| 验证日期 | 2026-12-21 |
| 结论 | 本地极速门禁全部通过；最高 in-review，不代表已合入或已发布 |

## 验证环境

- 本机 Windows 工作区；后端 Python 3.12。
- 使用合成数据、内存/测试仓储与既有测试客户端；未连接真实 RAGFlow、真实内网 Qwen 或生产 MySQL。
- 未连接、未写入、未部署 `192.168.35.17` / `192.168.35.19`。
- 同一工作区存在其他 Wave 1 Agent 的未提交改动；本轮命令按用户要求实跑于该真实工作区，但提交时只逐文件纳入 T04 独占文件。

## 本地极速门禁实跑汇总

| 门禁 | 实际命令 | 真实结果 |
|---|---|---|
| T04 定向 + 受影响后端套件 | `python -m pytest -q tests/backend/test_iss084_redline_visual_and_form.py tests/backend/test_iss084_pr80_leftovers.py tests/backend/test_iss076_review_closeout.py tests/backend/test_iss083_pr80_seal.py tests/backend/test_iss083_redline_board.py tests/backend/test_iss083_evidence_gate.py tests/backend/test_human_queue.py` | **170 passed / 0 failed**，73.60s |
| 邻近核验器/证据门禁补充回归 | `python -m pytest -q tests/backend/test_iss076_metric_slots.py tests/backend/test_iss069_matrix_verifier.py tests/backend/test_iss082_verify_and_distill.py tests/backend/test_tv_m0_t26_verifier_schedule.py tests/backend/test_verify_warnings_dismiss.py` | **38 passed / 0 failed**，2.67s |
| OpenAPI 契约 | `python backend/bid-core/export_openapi.py --check` | exit 0；`[OK] OpenAPI contract (demo-v1.json) is 100% consistent with running FastAPI application.` |
| 治理检查 | `node scripts/check-project-governance.cjs` | exit 0；1107 份 Markdown、582 项任务、84 项 Issue |
| 治理测试 | `node --test tests/governance/*.test.cjs` | exit 0；12/12 pass |
| 补丁空白检查 | `git diff --check` | exit 0；仅既有 LF→CRLF 提示，无 whitespace error |

> 全量后端/前端回归按用户要求交由 GitHub CI；本表只记录本地极速门禁，不把局部结果写成全量回归结论。

## 新增测试覆盖

| 文件 | 数量 | 覆盖点 |
|---|---:|---|
| `tests/backend/test_iss084_redline_visual_and_form.py` | 10 | 评分要素缺失与埋没按节聚合；标题/编号子标题/首段前 160 字/节首顶置表首列四类锚点；子项连字符 ID 与 digest 组匹配；标题元数据 `required_phrases`；旧 criteria 保守派生；承诺函四要素；偏离表语义列/枚举/负偏离；合法偏离表不误报；内部节号断链聚合与外部文献豁免；签章封装全书唯一卷级提醒 |
| `tests/backend/test_iss084_pr80_leftovers.py` | 11 | HTTP 级 recheck 不洗白未修复整卷约束、重复 recheck 不重复造问题且修复后关闭；企业别名注入与完整企业名称持证放行；外单位 holder 不进 own 证据；别名 infix 不冒认外单位；无租户别名时 own holder 兼容；前置定语不覆盖显式合作方持证主体；`partner_entity_id` 精确隔离；唯一合作实体多证书支撑泛指声明；事实表保存失效核验/偏离缓存；事实表哈希写入与读侧双保险；跨节 SLA/频次兼容表达无假冲突、真冲突仍报警 |

## 关键行为抽查

### 红线台 4 类根因

- `scoring_phrase_missing`：正文及标题完全没有评分必要要素时出现，多个要素在同一小节聚成一组。
- `scoring_visual_buried`：要素只出现在正文后部时出现；位于节标题、编号子标题、首段前 160 字或节首顶置表首列任一锚点即不报。
- `form_compliance_invalid`：承诺函缺四要素、偏离表列/枚举/负偏离和内部节号断链进入同一根因码，但按 `(section, fact_key)` 分组，不逐行刷屏。
- `form_seal_packaging`：多个签章/封装/电子介质要求全书只产生一条 `__volume__` 组，`count=1` 表示一个卷级动作，不表示只扫描到一条原始要求。

### 尾项 #3：recheck 不洗白

合成章初始正文只写「本节描述项目组织与实施步骤」，评分/废标约束为「故障响应时间不超过30分钟，否则废标」：

1. 第一次 recheck 返回 `NEED_HUMAN`；`TECH_CONSTRAINT_UNADDRESSED` 问题为 `pending_human`；
2. 存储层该问题 `paragraph_index is None`，不伪造段落位置；API 读取层因现有 `int` 契约序列化为 `-1`；
3. 第二次未修复 recheck 仍只有同一编号问题，不新增重复项；
4. 写入「故障响应时间控制在30分钟以内，并纳入值守闭环。」后再次 recheck，`workflow["constraint_check"]["status"]` 变为 `passed`，旧约束问题变为 `resolved`。

### 尾项 #4/#5：证据持有人

- `holder_name` 等于租户 `company_display_name` 的 own 层材料可佐证「<企业全称>持有 ISO27001」；调用方直接构造 `EvidenceMaterials` 且未传租户别名时，own 层条目自身 holder 兼容纳入别名。
- `holder` 为「Beta 认证服务集团」等外单位组织且已知租户别名时，own 层条目被过滤，不会放行本公司持证声明。
- 「北京甲辰科技有限公司」不能仅因包含租户别名「甲辰科技」而被视作同一主体。
- 证书声明按紧邻支配动词的主体归属：「甲辰科技有限公司的合作方乙方有限公司持有 ISO27001」不会被前置定语中的甲辰借用自有证书；「甲辰科技有限公司持有 ISO27001」仍正常放行。
- `partner_entity_id` 只按 `strip()` 后的精确注册值分组，`AB-1` 与 `AB1` 不合并；归一化名称只用于正文匹配，多实体同归一化名时必须无歧义。
- 同一合作实体同时登记 ISO27001 与 ISO20000 两张证书时，泛指「合作方持有信息安全与 IT 服务管理体系认证」可合并该实体证据；不同合作实体仍不能混用。

### 尾项 #6/#7：事实核验

- 保存事实表后 `technical_verify`、任务 `verify_body_hash` 与 `technical_deviation_llm_cache` 均被清除。
- 即使绕开保存钩子直接改事实表快照，读侧哈希也因事实表摘要变化触发懒重算。
- 「不超过30分钟」/「30分钟」/「30分钟内」、「1小时」/「60分钟」、「每月1次巡检」/「每年12次巡检」不产生跨节假冲突；「30分钟内」/「不超过60分钟」、「30分钟」/「60分钟」、季度 1 次/年度 12 次仍产生冲突警示。
- 跨节 SLA 点值在比较前统一按截止时限上界表示；`至少30分钟` 保持下界语义，和 `60分钟` 对比时告警包含 `不少于30minute` 与 `60minute`，不再因无界区间排序/格式化丢失。

## PR #82 封板追加验证（2026-12-21）

| 封板项 | 精准回归结果 |
|---|---|
| CI `test_unbounded_sla_intervals_sort_and_format_without_typeerror` | 通过；`至少30分钟` 与 `60分钟` 的跨节告警同时包含 `不少于30minute` 与 `60minute` |
| CI `test_certification_holder_is_clause_bound_and_partner_entity_specific` | 通过；未传 `company_aliases` 的直接构造材料按 own holder 兼容放行企业全称持证 |
| Review：前置定语覆盖持证主体 | 通过；`甲辰科技有限公司的合作方乙方有限公司持有ISO27001认证。` 在乙方无 ISO27001 时报缺证，甲辰自有持证句仍放行 |
| Review：`partner_entity_id` 标点归一并组 | 通过；`AB-1`（北辰）持 ISO27001、`AB1`（明远）持 ISO9001 时，`北辰有限公司持有ISO9001认证。` 必报缺证 |
| 后缀/前缀截止时限配对 | 通过；`30分钟内` vs `不超过60分钟` 必报冲突，`不超过30分钟` vs `30分钟`、`1小时` vs `60分钟` 不报 |

## 接口与契约观察

- `python backend/bid-core/export_openapi.py --check` 通过，说明本卡未造成运行 FastAPI 应用与既有 `spec/openapi/demo-v1.json` 漂移。
- 本卡没有新增端点，也未修改共享 schema。红线台 4 个新 `root_cause_code` 是既有字符串字段的值扩展。
- 已知契约缺口：卷级人工问题存储层为 `paragraph_index=None`，但既有 `HumanIssue` schema 要求 `int`。本卡在 `human_queue._public_issue` 读取序列化层使用 `-1` 哨兵兼容，不伪造正文位置。该方案不是最终产品契约；前端可能把 `-1` 显示为「第 0 段」，且多个卷级问题会在按段落归并时落入同一组。后续必须由共享契约 owner 设计 nullable/volume-scope 表达并同步前端。

## 红线核查

- 未修改 `workflow_schemas.py`、`spec/openapi/demo-v1.json`、`frontend/web/src/shared/types.ts`、`docs/DOCUMENT_INDEX.md`、`docs/TASK_BOARD.md`、`docs/PROJECT_STATUS.md`、`issues/index.md`、`issues/ISSUE-084.md`、`workflow_orchestrator.py`、`frozen_error_codes.py`、`infra/ragflow_client.py`。
- 未提交 `.audit/`、`nul`、`probe_state.json`、`frontend/web/test-results/`。
- 合成测试零真实客户名；无公网模型/外部服务调用。
- 数据库无批量迁移；新增字段读时兼容默认值。

## 局限

- 全部验证为本地合成数据与测试仓储；未真实连接 RAGFlow/MySQL/内网 Qwen。
- 未做浏览器 E2E；前端根因码中文标签归 FE-INT-ISS084-T05。
- 全量后端与前端权威回归交由 PR GitHub CI；本地极速门禁通过不等于全量回归或人工 QA/PD 签署。
- 同一工作区有并行 Agent 未提交改动。若后续命令结果变化，需要首先区分 T04 自有文件与其他 Agent 半成品；本卡不通过修改共享/他人文件来凑绿。
- `gh pr checks` 结果需以 PR 创建后的 CI 为准。
