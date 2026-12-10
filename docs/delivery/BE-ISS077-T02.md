# BE-ISS077-T02 交付说明

## 完成内容
三类跨行业评分表形态、非综合评分假门禁消除、服务窗口 SLA 纠偏、多遍自动挂载、残片清洗与驻场条件豁免精度。

## 验收证据
- `tests/backend/test_iss077_extract_resilience.py`：13 passed。
- 受影响存量评分/解析/挂载/清洗/抽取套件：138 passed。
- 扩展回归：`test_openai_compatible_model.py`、`test_iss064_workflow_qc_rag_writing.py`、`test_iss076_review_closeout.py`、`test_iss060_judgment_cleanup.py`：151 passed, 1 skipped。
- `python backend/bid-core/smoke_t06.py`：passed=true。
- `python backend/bid-core/export_openapi.py --check`：100% consistent。

## 项目进度与状态建议
实现与本地验证已完成，建议最高仅推进 in-review；不建议 PM 标 done，待 QA/PD/人类 PM 复核。


## 封板追加（2026-12-09）
分值证据归属、混排档位过滤与评分区域限制、混排 `criteria` 边界，以及多处原文互证条款来源保留。

封板门禁：`test_iss076_*.py` + `test_iss077_*.py` 160 passed；受影响套件 238 passed；`smoke_t06.py` passed=true；OpenAPI 100% consistent；前端 tsc/lint/test/build 通过，前端测试 810 passed。任务仍仅建议保持 in-review，不建议 PM 标 done。

## 最后精准封板追加（2026-12-09）
清零 3 个新 Review 边界：混排评分项按清洗后标题真实起始偏移切分，前项 `criteria` 不再被截空；评分区域可跨物理页延续，遇明确非评分章节结构标题退出；`分值为N分`、`本项为N分`、`计N分` 等连接词给分表达同时接入模型核验与规则抽取。`2小时`、天数、人数/台数/MB、条款序号、`预计8分钟` 与百分比权重仍不得冒充评分。

最后封板门禁：`python -m pytest tests/backend -q` 2005 passed, 58 skipped, 0 failed；`test_technical_digest.py` 9 passed、`test_iss077_review_fixes.py` 定向 17 passed；`smoke_t06.py` passed=true；OpenAPI 100% consistent；前端 tsc/lint/test/build 通过，前端测试 810 passed。
