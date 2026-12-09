# ISSUE-077 验证记录

## 封板追加验证（2026-12-09）

本轮在 PR #70 同分支追加清零 4 个 Review Bug：降质人工复核/同源重试闭环、分值证据归属核验、混排档位拆分边界、评分兜底截断降质。新增 `tests/backend/test_iss077_review_fixes.py` 与 `frontend/web/tests/unit/parse-degraded-review.test.mjs`。

| 门禁 | 结果 |
|---|---|
| `test_iss076_*.py` + `test_iss077_*.py` | 160 passed, 0 failed |
| 评分/解析/抽取/合规/锁受影响套件 | 238 passed, 0 failed |
| `python backend/bid-core/smoke_t06.py` | passed=true |
| `python backend/bid-core/export_openapi.py --check` | 100% consistent |
| `pnpm --dir frontend/web exec tsc -b --noEmit` | passed |
| `pnpm --dir frontend/web lint` | passed |
| `pnpm --dir frontend/web test` | 810 passed, 0 failed（含新增 3 项） |
| `pnpm --dir frontend/web build` | passed |
| `node scripts/check-project-governance.cjs` | 通过（1051 份 Markdown、567 项任务、77 项 Issue） |
| `node --test tests/governance/*.test.cjs` | 12 passed, 0 failed |
| `git diff --check` | clean |

端到端编排回归覆盖：评分兜底挽救一项但输出截断 → `extract_degraded=True`、`scoring_fallback_truncated=True`、`parse_confirmed=False` → 同源重试不被 `SAME_SOURCE_FILES` 拦截 → 人工确认条款并调用 `confirm_parse` → `parse_confirmed=True` → 合规检查不再报 `PARSE_NOT_CONFIRMED`。

分值核验反例覆盖 `2小时`、条款序号/天数、人数/台数/MB 与百分比权重冒充评分；正例覆盖 `（4分）`、`得5分`、`0-2分`、`2.50分` 和评分表裸数字分值列。混排测试确认 `优秀/良好/一般` 档位不独立成项，`服务方案` 细则止步于下一个合法评分项 `应急保障` 前，非评分区域不触发混排拆分。

## 前序两笔提交验证

| 门禁 | 结果 |
|---|---|
| 新增 test_iss077_extract_resilience.py | 13 passed |
| 存量评分/解析/挂载/清洗/抽取受影响套件 | 138 passed |
| 扩展回归 | 151 passed, 1 skipped |
| smoke_t06.py | passed=true |
| export_openapi.py --check | 100% consistent |

覆盖三类合成跨行业形态：标准四列表、单一来源百分比摘要、DeepDOC/OCR 混排长行表。未执行真实招标文件与真实内网模型验证。
