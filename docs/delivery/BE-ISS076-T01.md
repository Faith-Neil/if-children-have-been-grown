# BE-ISS076-T01 交付说明

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS076-T01 |
| 状态建议 | in-review；建议 PM 复核后标 done |
| 关联 Issue | [ISSUE-076](../../issues/ISSUE-076.md) |
| 代码说明 | [../code/BE-ISS076-T01.md](../code/BE-ISS076-T01.md) |
| 验证记录 | [../testing/iss076-generic-parse-mount-kb-verify-2026-12-08.md](../testing/iss076-generic-parse-mount-kb-verify-2026-12-08.md) |

## 实际完成

修复招标主体身份抽取错误与评分表 0 抽取静默退化（ISSUE-076 缺陷 1，P0），全部规则通用化、面向任意行业与招标文件结构：

1. **角色锚定身份抽取**（新模块 `tender_identity.py`）：按业主/代理/项目三类角色标签锚定 + 句式锚定（受委托句式、括号角色标注、公告标题兜底）+ 多候选打分。覆盖四种表单形态：表格相邻单元格、单元格内「标签：值」、纯文本「标签：值」、一格一行逐格渲染（穿透条款号/条款名称/编列内容等结构性填充行）。代理机构先识别、业主候选排除同值代理；合法咨询类业主（项目管理公司等）不误杀——保留为 client_name 并由 identity_warnings 提醒人工复核（边界约束 1）。模型 who 降级为加权候选，命中强代理特征或等于已识别代理时排除。
2. **列感知评分表解析**（新模块 `scoring_table.py`）：按表头列同义词映射（评分因素/评审因素/评分项目…×评分标准/评审标准…×分值/分数/满分…）解析任意列序变体；支持裸数字分值列、跨页合并单元格续表（左缺格继承上行）、一格一行逐格渲染变体、行尾位置分值列。分工红线：表头无分值列、分值只能从内嵌形态抠出的 CQ 式父子层级表整体让位原状态机（权威解析器），列解析只认领带分值列语义的表；商务/价格部分行不进技术评分。
3. **零命中兜底与确认门禁**：原文存在评标/评分章节信号但列解析与模型主抽取均为 0 行时，事务外预跑定向 LLM 评分表兜底抽取（信号页 ±1 页窗口），逐条 quote 回原文校验——编造的项进 rejected 审计绝不入矩阵；无本地模型显式记录 `error="no local model"`。仍为 0 行时 `confirm_directory` 抛 409 `SCORING_EXTRACT_MISSING`（details 带 signal_pages 与完整审计），`acknowledge_scoring_missing=True` 显式确认后放行。LLM 兜底严格在事务外预跑，不进入持锁区。
4. **同批清理**：`technical_digest.recover_scoring_table_rows` 去除「方案服务评分表/商务资质评分表」硬编码样本标题，改为通用信号页内回补 + 列感知解析命中行；解析完成文案如实说明已尝试模型兜底。
5. **契约同步**：`PlanRequest` 新增 `acknowledge_scoring_missing`；`GlobalFactSheet` 新增只读派生 `agency_name`/`identity_warnings`；错误码注册 `SCORING_EXTRACT_MISSING`（409）；OpenAPI 重新导出零漂移。

## 验收证据

- 本卡新增测试 `test_iss076_identity_scoring.py`：21 passed（跨行业合成场景 A 医疗/B 政务金融/C 制造运维/D 能源对照 + 反过拟合探针）。
- 受影响存量套件：132 passed（scoring/digest/fact_prefill/parse_jobs/outline 批）+ 113 passed（technical_only/tender_extraction/tender_ground/parse 批）+ 45 passed 4 skipped（history_bid/tender_retrieval/parse_model 批）+ parse_review 等批除 baseline 失败外全绿，均 0 failed。
- `python backend/bid-core/export_openapi.py --check`：零漂移。
- 未修改任何存量测试断言。
- 基线既有失败（非本卡引入，main@96bb055 pristine worktree 对照取证）：`test_workflow_orchestrator_line_count`（main 上文件已 366 行超 350 硬上限）与 `test_technical_sources.py` 同 11 项失败，详见验证记录。

## 限制与风险

- LLM 兜底的真实模型端到端效果需生产服务器真实招标文件验收（离线不可断言项）；本卡保证机制正确：信号→兜底→quote 校验→拒绝编造→409 门禁。
- `auto_mount_unassigned` 的契约描述已更新为目标语义（自动归入最匹配章节），实际确定性自动挂载逻辑在 BE-ISS076-T02 落地，同 PR 内闭环。

## 基线与文档同步

- PRD：无影响，不改变产品范围与业务流程，修复的是既有流程的解析正确性。
- ROADMAP：无影响。
- ARCHITECTURE：有影响——新增 `tender_identity`/`scoring_table` 两个领域模块与评分零命中兜底链路，收尾卡统一更新。
- TASK_BOARD / PROJECT_STATUS / DOCUMENT_INDEX / Issue：本卡提交时同步至 in-review。

建议 PM 复核验证记录与基线失败对照证据后决定是否标 done；复核前保持 in-review。
