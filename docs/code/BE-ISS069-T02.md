为什么有这个文件：BE-ISS069-T02 代码级修改说明。

# BE-ISS069-T02 代码说明：条件性驻场条款整条级豁免堵漏

## 修改文件与逻辑

1. `technical_fact_prefill.py`：新增 `split_numbered_clauses`（行首编号条款切段）与 `_WHOLE_CLAUSE_EXEMPTION`（`不含本条|不适用本条|未要求驻场`）——编号条款段内任何位置命中即整条排除；无编号文本退化为逐句扫描+括号尾注回溯豁免前一主干句，不整页连坐；取消 80/160 字硬截断，超 240 字长句整体放弃。
2. `technical_clause_extract.py`：豁免段派生的条款行打标 `service_conditional_exempted`。
3. `technical_clause_cleaning.py`：`row_excluded_from_technical` 排除豁免行，目录挂载与偏离表同步排除。
4. `technical_digest_outline.py`：MOUNT prompt 增引导——服务模式类要点挂服务模式/总体架构节，不挂巡检/故障应急等实施工序节。

## 回归风险与防回归断言

`test_iss069_conditional_prefill.py` 8/8（含 6.2 多段条款整条豁免、第五章 7×24 远程运维/2 小时到场/SLA 不误伤、挂载排除）；iss068_fact_prefill 8/8 无回归；套件 89+22 passed, 0 failed。
