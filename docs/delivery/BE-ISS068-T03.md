为什么有这个文件：记录 BE-ISS068-T03 实际完成内容、验收证据与限制。

# BE-ISS068-T03 交付：事实表预填与技术栈核验

| 项目 | 内容 |
|---|---|
| 状态 | in-review（建议 PM 标 done 前待 QA/PD 验收） |
| 关联 Issue | [ISSUE-068](../../issues/ISSUE-068.md) |
| 任务卡 | [ISS068-VOLUME-COHERENCE-RAG-DOCX](../tasks/ISS068-VOLUME-COHERENCE-RAG-DOCX.md) |
| 验证记录 | [iss068-volume-coherence-rag-docx-2026-12-03](../testing/iss068-volume-coherence-rag-docx-2026-12-03.md) |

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
