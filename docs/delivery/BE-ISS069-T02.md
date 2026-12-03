为什么有这个文件：记录 BE-ISS069-T02 实际完成内容、验收证据与限制。

它解决什么问题：交付可追溯；状态最高推至 in-review，由 QA/PD/PM 验收后收口。

# BE-ISS069-T02 交付：条件性驻场条款整条级豁免堵漏

| 项目 | 内容 |
|---|---|
| 状态 | done；PR #65 已合入 main（`bb91903`），按用户/PM 本轮明确指示收口；未发布 |
| 关联 Issue | [ISSUE-069](../../issues/ISSUE-069.md) |
| 任务卡 | [ISS069-CQ-MAINCHAIN-FIXES](../tasks/ISS069-CQ-MAINCHAIN-FIXES.md) |

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS069-T02 |
| 代码解释 | [代码说明](../code/BE-ISS069-T02.md) |
| 验收 | `test_iss069_conditional_prefill.py` 8/8（含 6.2 多段条款整条豁免、第五章 7×24 远程运维/2 小时到场/SLA 不误伤、挂载排除）；iss068_fact_prefill 8/8 无回归；套件 89+22 passed, 0 failed。 |
| 项目进度 | done。合并聚焦测试（4 定向 + 全部受影响存量套件）实跑 0 failed；终板定向门禁 66 passed / 0 failed；OpenAPI 零漂移；治理检查通过；PR #65 已合入 main（`bb91903`），按用户/PM 合后指示收口。 |
<!-- task-delivery:end -->

## 实际修改

1. `technical_fact_prefill.py`：新增 `split_numbered_clauses`（行首编号条款切段）与 `_WHOLE_CLAUSE_EXEMPTION`（`不含本条|不适用本条|未要求驻场`）——编号条款段内任何位置命中即整条排除；无编号文本退化为逐句扫描+括号尾注回溯豁免前一主干句，不整页连坐；取消 80/160 字硬截断，超 240 字长句整体放弃。
2. `technical_clause_extract.py`：豁免段派生的条款行打标 `service_conditional_exempted`。
3. `technical_clause_cleaning.py`：`row_excluded_from_technical` 排除豁免行，目录挂载与偏离表同步排除。
4. `technical_digest_outline.py`：MOUNT prompt 增引导——服务模式类要点挂服务模式/总体架构节，不挂巡检/故障应急等实施工序节。

## 有意修改的存量断言对照

| 旧断言 | 新断言 | 理由 |
|---|---|---|
| 尾注只豁免紧邻前一句 | 编号条款命中豁免标注即整条排除（6.2 跨两段三句回溯覆盖第一段 5*8 现场值守） | 重庆中烟实证：尾注在第二段末尾，逐句判定漏掉第一段 |



## 验收证据

`test_iss069_conditional_prefill.py` 8/8（含 6.2 多段条款整条豁免、第五章 7×24 远程运维/2 小时到场/SLA 不误伤、挂载排除）；iss068_fact_prefill 8/8 无回归；套件 89+22 passed, 0 failed。真实样板（重庆中烟五标段清缓存重解析+重生成）为全链路总验收，随 PR 汇报。

## 限制

- 真实样板全链路重生成需内网模型环境，本地以合成 fixture + 真实招标文件样例行验证。
