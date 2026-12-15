为什么有这个文件：把 ISSUE-081 第二阶段架构收口集中成一张可验收的后端任务卡，明确三笔干净提交、冻结面、跨行业通用红线、输入、验收与禁止事项。

它解决什么问题：避免写作 Prompt 断线、模型自编承诺、占位符误用、Word 导出缺陷与样本化质量规则继续破坏跨行业标书主链路。

# ISS081-WRITING-ENGINE-EXPORT-DE-HARDCODE：写作引擎、导出修复与去硬适配任务卡

| 项目 | 内容 |
|---|---|
| 关联 Issue | [ISSUE-081](../../issues/ISSUE-081.md) |
| 登记日期 | 2026-12-14 |
| 版本 | writing-engine-export-de-hardcode-r1 |
| 基线 | origin/main @ b0873dd |
| 分支 | `feat/iss-081-writing-engine-export-and-de-hardcode` |

通用约束：100% 跨行业通用；严守冻结面；保持前端与 OpenAPI 兼容；逐文件暂存；状态最高 `in-review`；不提交 `.audit/`、`nul`、`probe_state.json`、`frontend/web/test-results/`。

<a id="be-iss081-t01"></a>
## BE-ISS081-T01：写作引擎、导出修复与全局去硬适配（三笔提交）

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS081-T01 |
| 状态 | in-review |
| 输入 | origin/main @ b0873dd；ISSUE-080 已合入后的承诺账本与覆盖判定基线 |
| 目标 | 接通 other_outline 与承诺账本写作约束，修复 Word 导出星号/串号/超长标题，合并假人名通用检测，泛化套话清理，纠正核验误报并收口 PR #73 两处覆盖缺陷 |
| 涉及路径 | `technical_section_prompt.py`、`technical_volume.py`、`docx_markdown.py`、`export_sanitizer.py`、`docx_style.py`、`technical_verifier.py`、`technical_quality.py`、`text_humanizer.py`、`industry_lexicon.json`、`metric_slots.py`、`technical_constraint_coverage.py`、`tests/backend/test_iss081_*.py` |
| 验收 | AC-01～AC-12；新增与受影响套件 0 failed；冒烟、OpenAPI、治理门禁实跑 |
| 依赖 | ISSUE-080 |
| 对应提交 | Commit 1 写作 Prompt 接线；Commit 2 Word 导出修复；Commit 3 去硬适配与核验/覆盖收口 |

## 交付与门禁

1. 新增 `tests/backend/test_iss081_*.py`，并实跑 ISS076～080、写作、Prompt、蓝图、导出、humanizer、核验、质量、覆盖、metric_slots 受影响套件。
2. 实跑 `smoke_t06.py`、OpenAPI check、治理检查、治理测试、`git diff --check`。
3. 补齐 delivery/code/testing、看板/状态/索引，最高 `in-review`。
4. 普通推送并创建 PR，不自动合并。
