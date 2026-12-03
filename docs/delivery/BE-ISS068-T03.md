为什么有这个文件：记录 BE-ISS068-T03 实际完成内容、验收证据与限制。

# BE-ISS068-T03 交付：事实表预填与技术栈核验

| 项目 | 内容 |
|---|---|
| 状态 | done；PR #64 已合入 main（`ed7dcd3`），按用户/PM 本轮明确指示收口；未发布 |
| 关联 Issue | [ISSUE-068](../../issues/ISSUE-068.md) |
| 任务卡 | [ISS068-VOLUME-COHERENCE-RAG-DOCX](../tasks/ISS068-VOLUME-COHERENCE-RAG-DOCX.md) |
| 验证记录 | [iss068-volume-coherence-rag-docx-2026-12-03](../testing/iss068-volume-coherence-rag-docx-2026-12-03.md) |

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS068-T03 |
| 代码解释 | [代码说明](../code/BE-ISS068-T03.md) |
| 验收 | 事实表预填、SLA 占位回落、技术栈边界与 verifier 联动回归通过；最终封板受影响套件 168 passed, 0 failed。 |
| 项目进度 | done。PR #64 已合入 main（merge commit `ed7dcd3`），按用户/PM 本轮明确指示收口；未发布。 |
<!-- task-delivery:end -->

## 实际修改

1. 新增 `technical_fact_prefill.py`：通用技术栈词表、粘连版本号规范化、SLA/服务模式短句抽取、低信息句与条件排除句识别。
2. `technical_fact_sheet.py`：技术栈、SLA、服务模式参与事实表自动预填；人工非空值优先，空人工值回落自动值；占位句不得锁死真实值。
3. `technical_verifier.py`：正文出现本标未登记技术栈时给出越界告警，已登记技术栈不误报。
4. `technical_volume.py` / 质量检查：团队人数与服务模式进入跨章口径一致性检查。

## 验收证据

- `tests/backend/test_iss068_fact_prefill.py`、`test_tv_m0_t23_outline_pool_facts.py`、`test_technical_quality.py` 定向合计 11 passed。
- 合同模板句“未要求驻场/不含本条”不进入承诺，只进入 `fact_prefill_audit.skipped_conditional`。

## 基线同步结论

PRD/ROADMAP 无影响：本卡实现既有全局事实表与不编造红线。ARCHITECTURE 仅在 ISSUE-068 写作编排统一说明中间接受益，无独立接口变化。

## 限制

自动预填只面向通用运维技术栈与 SLA/服务模式短句；专有平台仍需人工确认，缺口保留 `[待人工补充]`。

## PR #64 合前 review 修复补充（2026-12-03）

1. 技术栈别名匹配增加 ASCII 右边界，`DMZ` 不再误识别为达梦；`DM8`、`DB210.1`、`Oracle11G` 等合法粘连版本仍识别。
2. SLA 自动候选逐个跳过“无明确……原文”类占位值，旧 `technical_facts` 或旧冻结快照不会再屏蔽后序真实响应时限；人工非空值优先级不变。
3. 新增回归覆盖 DMZ 边界、粘连版本、旧占位字段与冻结快照回落。

## PR #64 二次 review 修复补充（2026-12-03）

1. `Oracle19c`、`Oracle 19c`、`Oracle12c`、`Oracle11G` 均可预填并规范化进事实表；正文核验使用同一 `find_stack_terms`，未登记时能正向告警，已登记时不误报。
2. `DMZ` 仍不识别为达梦，`OracleLinux` 不误识别为 Oracle 数据库。

## PR #64 封板补丁补充（2026-12-03）

1. 修复历史参考净化把 `Linux\n1.` 识别成 `Linux 1` 的问题；换行和下一行编号完整保留，仅替换技术栈原文 span。
2. 同一行多空格 `Oracle  19c`、粘连版本 `Oracle19c` / `DM8` 保持识别。
