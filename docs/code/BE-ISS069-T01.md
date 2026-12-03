为什么有这个文件：BE-ISS069-T01 代码级修改说明。

# BE-ISS069-T01 代码说明：解析层评分表抽取与业务系统介绍回收

## 修改文件与逻辑

1. `technical_clause_extract.py`：新增 `extract_scoring_rows` 通用评分表状态机（表头态+技术/商务部分上下文，数据行命中 `_SCORE_VALUE` 或 `独立评审|横向对比|得N分` 即抽出；14 分服务方案 7 个 0-2 分子项与 7 分质保 5 个子项各自成行并带父上下文）；`_kept` 不再盲标 `scoring`；枚举拆分要点打 `list_point` 标记；`apply_technical_extract` 末尾对整条豁免段派生行打标。
2. `technical_fact_prefill.py`：新增 `extract_business_systems`——系统介绍按标题边界读取（上限 150 行覆盖跨页表格），流量/接口量化指标全技术需求章扫描，接口正则兼容 `5个以内接口开发` 修饰词。
3. `parse_jobs.py`/`parse_review.py`：完成态门禁（评分表头页存在但零抽取时降质明示）+ parse_review 表面化 + `EXTRACTOR_VERSION` 落盘。
4. `technical_clause_cleaning.py`：`list_point` 行在残句补全与近重复合并中按独立要点豁免。

## 回归风险与防回归断言

`test_iss069_scoring_extract.py` 9/9；受影响套件（iss068 两卡/tv_m0_t23/technical_coverage_view/technical_only/tv_m0_t31）81 passed, 0 failed。
