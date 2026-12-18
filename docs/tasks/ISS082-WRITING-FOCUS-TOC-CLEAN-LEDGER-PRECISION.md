为什么有这个文件：把 ISSUE-082 的生产实证共性缺陷集中成一张可验收的后端任务卡，明确三笔干净提交、冻结面、跨行业通用红线、输入、验收与禁止事项。

它解决什么问题：避免承诺账本噪声、机器键泄露、伪标题跳号、非技术废标误审、覆盖视图空值与合并态死锁继续破坏跨行业标书主链路。

# ISS082-WRITING-FOCUS-TOC-CLEAN-LEDGER-PRECISION：账本提纯、标题净化与核验精准化任务卡

| 项目 | 内容 |
|---|---|
| 关联 Issue | [ISSUE-082](../../issues/ISSUE-082.md) |
| 登记日期 | 2026-12-16 |
| 版本 | writing-focus-toc-clean-ledger-precision-r1 |
| 基线 | origin/main @ fddaa03 |
| 分支 | `feat/iss-082-writing-focus-toc-clean-and-ledger-precision` |

通用约束：100% 跨行业通用；严守冻结面（不动知识库 API、RAGFlow 客户端/管道、`technical_rag.py` 检索阶梯）；保持前端与 OpenAPI 兼容；逐文件暂存；状态最高 `in-review`；不提交 `.audit/`、`nul`、`probe_state.json`、`frontend/web/test-results/`；系统永不自动产出 `deviate`。

<a id="be-iss082-t01"></a>
## BE-ISS082-T01：承诺账本提纯、整句标题根治与核验蒸馏精准化（三笔提交）

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS082-T01 |
| 状态 | in-review |
| 输入 | origin/main @ fddaa03；四川农商生产运行标真实验收缺陷清单 |
| 目标 | 账本分类/归属/证据精准化，行业指南按节切片，机器键屏蔽，伪标题降级与同级连续重排，技术 L0 过滤，跨行业词误报清零，覆盖视图回填，跨分块拒收记忆，合并态死锁修复 |
| 涉及路径 | `commitment_ledger.py`、`technical_section_prompt.py`、`industry_writing_guide.py`、`text_humanizer.py`、`export_sanitizer.py`、`docx_markdown.py`、`technical_constraint_check.py`、`industry_profile.py`、`technical_response_distill.py`、`technical_clause_extract.py`、`parse_decisions.py`、`tests/backend/test_iss082_*.py` |
| 验收 | AC-01～AC-10；新增与受影响套件 0 failed；冒烟、OpenAPI、治理门禁实跑 |
| 依赖 | ISSUE-081（已合入 main@fddaa03 的写作引擎基线） |
| 对应提交 | Commit 1 账本提纯与机器键屏蔽（29957e3）；Commit 2 伪标题降级与重排（8fbe62e）；Commit 3 核验/蒸馏/拒收/合并态收口（cc22528） |

## 交付与门禁

1. 新增 `tests/backend/test_iss082_*.py`（跨行业合成用例），并实跑 ISS076～081 受影响回归。
2. 实跑 `smoke_t06.py`、OpenAPI check、治理检查、治理测试、`git diff --check`。
3. 补齐 delivery/code/testing、看板/状态/索引，最高 `in-review`。
4. 普通推送并创建 PR，不自动合并。
