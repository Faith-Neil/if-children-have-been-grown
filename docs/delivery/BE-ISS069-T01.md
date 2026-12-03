为什么有这个文件：记录 BE-ISS069-T01 实际完成内容、验收证据与限制。

它解决什么问题：交付可追溯；状态最高推至 in-review，由 QA/PD/PM 验收后收口。

# BE-ISS069-T01 交付：解析层评分表抽取与业务系统介绍回收

| 项目 | 内容 |
|---|---|
| 状态 | done；PR #65 已合入 main（`bb91903`），按用户/PM 本轮明确指示收口；未发布 |
| 关联 Issue | [ISSUE-069](../../issues/ISSUE-069.md) |
| 任务卡 | [ISS069-CQ-MAINCHAIN-FIXES](../tasks/ISS069-CQ-MAINCHAIN-FIXES.md) |

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | BE-ISS069-T01 |
| 代码解释 | [代码说明](../code/BE-ISS069-T01.md) |
| 验收 | `test_iss069_scoring_extract.py` 9/9；受影响套件（iss068 两卡/tv_m0_t23/technical_coverage_view/technical_only/tv_m0_t31）81 passed, 0 failed。 |
| 项目进度 | done。合并聚焦测试（4 定向 + 全部受影响存量套件）实跑 0 failed；终板定向门禁 66 passed / 0 failed；OpenAPI 零漂移；治理检查通过；PR #65 已合入 main（`bb91903`），按用户/PM 合后指示收口。 |
<!-- task-delivery:end -->

## 实际修改

1. `technical_clause_extract.py`：新增 `extract_scoring_rows` 通用评分表状态机（表头态+技术/商务部分上下文，数据行命中 `_SCORE_VALUE` 或 `独立评审|横向对比|得N分` 即抽出；14 分服务方案 7 个 0-2 分子项与 7 分质保 5 个子项各自成行并带父上下文）；`_kept` 不再盲标 `scoring`；枚举拆分要点打 `list_point` 标记；`apply_technical_extract` 末尾对整条豁免段派生行打标。
2. `technical_fact_prefill.py`：新增 `extract_business_systems`——系统介绍按标题边界读取（上限 150 行覆盖跨页表格），流量/接口量化指标全技术需求章扫描，接口正则兼容 `5个以内接口开发` 修饰词。
3. `parse_jobs.py`/`parse_review.py`：完成态门禁（评分表头页存在但零抽取时降质明示）+ parse_review 表面化 + `EXTRACTOR_VERSION` 落盘。
4. `technical_clause_cleaning.py`：`list_point` 行在残句补全与近重复合并中按独立要点豁免。

## 有意修改的存量断言对照

| 旧断言 | 新断言 | 理由 |
|---|---|---|
| 删叶子退池测试假设拆分点被残句补全合并 | list_point 标记保持枚举要点独立 | 枚举要点是招标列举的独立响应事项，合并进长句会让目录叶子消失 |



## 验收证据

`test_iss069_scoring_extract.py` 9/9；受影响套件（iss068 两卡/tv_m0_t23/technical_coverage_view/technical_only/tv_m0_t31）81 passed, 0 failed。真实样板（重庆中烟五标段清缓存重解析+重生成）为全链路总验收，随 PR 汇报。

## 限制

- 真实样板全链路重生成需内网模型环境，本地以合成 fixture + 真实招标文件样例行验证。
