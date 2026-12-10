# BE-ISS077-T01 交付说明

## 完成内容
抽取 token 预算提升、截断 JSON 安全挽救与逐块审计、主抽取评分原文核验、防降质误确认与旧版 sidecar 清理。

## 验收证据
- `tests/backend/test_iss077_extract_resilience.py`：13 passed。
- 受影响存量评分/解析/挂载/清洗/抽取套件：138 passed。
- 扩展回归：`test_openai_compatible_model.py`、`test_iss064_workflow_qc_rag_writing.py`、`test_iss076_review_closeout.py`、`test_iss060_judgment_cleanup.py`：151 passed, 1 skipped。
- `python backend/bid-core/smoke_t06.py`：passed=true。
- `python backend/bid-core/export_openapi.py --check`：100% consistent。

## 项目进度与状态建议
实现与本地验证已完成，建议最高仅推进 in-review；不建议 PM 标 done，待 QA/PD/人类 PM 复核。


## 封板追加（2026-12-09）
降质人工复核、同源重试、评分兜底截断降质和端到端 `parse_confirmed=False` 编排闭环。

封板门禁：`test_iss076_*.py` + `test_iss077_*.py` 160 passed；受影响套件 238 passed；`smoke_t06.py` passed=true；OpenAPI 100% consistent；前端 tsc/lint/test/build 通过，前端测试 810 passed。任务仍仅建议保持 in-review，不建议 PM 标 done。

## 最后精准封板追加（2026-12-09）
复核旧 Review 线程「技术标降质后无法在页面完成解析确认」：当前端到端测试已确认降质解析保持 `parse_confirmed=False`，parse review 透出降质/截断信号，人工逐条确认后 `can_confirm=True`，调用 `confirm_parse` 成功且合规检查不再报 `PARSE_NOT_CONFIRMED`；前端已有降质原因、「重新解析」与「我已核对，确认解析结果」入口。同步修正 `test_technical_digest.py` 两条旧夹具，只补真实合成原文与 quote，不放宽生产核验、不改变原业务断言。

最后封板门禁：`python -m pytest tests/backend -q` 2005 passed, 58 skipped, 0 failed；`session_live_http.py` TOTAL 15 PASS 15；`qa_error_idempotency_live_http.py` 50/50 passed；`smoke_t06.py` passed=true；OpenAPI 100% consistent；前端 tsc/lint/test/build 通过，前端测试 810 passed。
