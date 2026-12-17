为什么有这个文件：记录 ISSUE-082 / BE-ISS082-T01 的验证方式、结果与局限。

它解决什么问题：让 QA/PD/PM 复核时能核对实际跑过什么、没跑过什么。

# ISSUE-082 验证记录（2026-12-16）

| 项目 | 内容 |
|---|---|
| 关联 | [ISSUE-082](../../issues/ISSUE-082.md) / [BE-ISS082-T01](../delivery/BE-ISS082-T01.md) |
| 分支 | `feat/iss-082-writing-focus-toc-clean-and-ledger-precision`（基线 origin/main @ fddaa03） |

## 新增测试

- `tests/backend/test_iss082_ledger_precision.py`：11 例——账本分类不误归功能/培训/报告、量化条款仍归类、owner 落叶子节、留空指标 missing_evidence、Prompt 零机器键、行业指南切片、humanizer/sanitizer 安全网。全部通过。
- `tests/backend/test_iss082_heading_cleanup.py`：5 例——python-docx 端到端伪标题降级（逗号/超 40 字/「如下：」）、同级编号连续、合法短标题不受影响、系统 Prompt 规范就位。全部通过。
- `tests/backend/test_iss082_verify_and_distill.py`：10 例——非技术 L0 与残缺引导句排除、fragment 卷级通过、`工单`/`调度` 在 it_ops 与异行业本标下 0 误报、真外来词仍告警、无正文挂载行 `pending_review`、人工值优先、合并态修复与孤儿释放、跨分块拒收记忆。全部通过。

## 回归与门禁

| 项目 | 结果 |
|---|---|
| ISS080/081 账本/Prompt/导出定向套件 | 0 failed（其中 test_iss080 owner_chapter 断言按新语义更新为叶子任务 ID；test_iss081 承诺块断言更新为中文标签形态） |
| docx/markdown/sanitizer 相关套件（-k） | 119 passed |
| constraint/verifier/distill/extract/parse/merge/coverage/scoring 套件（-k） | 453 passed, 7 skipped |
| `smoke_t06.py` / `export_openapi.py --check` / 治理检查 / 治理测试 / `git diff --check` | 见下节实跑记录 |

## 封板修补（PR #75 CI/Devin Review 反馈，封板提交）

| # | 缺陷 | 修复 | 回归 |
|---|---|---|---|
| 1 | `effective_response_type` 破坏「无正文不投影」契约（CI 2 failed） | 恢复空正文/`待补` 返回 `None`；非空正文下 matched→comply/exceed、未覆盖→pending_review | `test_session_patches_each_task_from_generating_to_responded`、`test_no_body_no_projection` 复跑通过；三态回归新增 |
| 2 | `_renumber_headings` 误重排正式目录标题致偏离表引用错位 | `#`/`##` 且 ≤2 段编号的确认目录标题免降级免重排；仅 `###` 以下/≥3 段内部子标题重排并级联迁移下级父前缀 | e2e：3.1/3.2/3.3 不变 + 「详见第 3.2 节」一致 + `3.2.2.3`→`3.2.1.1` |
| 3 | L0 过滤误删混合商技废标红线 | `non_tech_category` 命中后，含投标人侧独立可执行技术义务（`_has_executable_technical_obligation`+`_BIDDER_OBLIGATION`）者保留 | 混合红线漏写时限报 `failed`+`missing`；纯程序/资格仍排除 |
| 4 | `reconcile_merge_metadata` 缺 `sources` 致 split KeyError | 幂等补齐主条目 `sources`（自身来源+成员来源，契约同 `_attach`） | 孤儿态→调和→拆分全流程回归通过 |
| 5 | 跨分块拒收凭名称子串误删主观评分项 | 传播条件收紧：明确客观量化计分，或同页/相邻页且无独立主观细则才传播 | 「人员配置」拒收（商务页）不误删「人员配置方案」5 分主观项（技术页） |

封板门禁实跑：两条 CI 失败用例通过；`test_iss082_*` 三组 32 例；受影响套件 530 passed, 3 skipped；`smoke_t06.py`、OpenAPI `--check`、治理检查、12 项治理测试、`git diff --check` 全部 exit 0。

## 极简修补（PR #75 Devin Review 第二轮反馈）

| # | 缺陷 | 修复 | 回归 |
|---|---|---|---|
| 1 | 父标题改号后，仅父前缀变化而末位不变的子标题未写回（`3.2.2.1` 残留） | 跳过判断改为与原始编号 `match.group(1)` 比较，级联后的临时编号不再吞掉写回 | `test_iss082_heading_cleanup.py` python-docx 端到端覆盖 `3.2.2.1`→`3.2.1.1`，目录与正文均无 `3.2.2.1`/`3.2.2.3` 残留 |
| 2 | 同页同原文客观拒收被“细则非空”绕过，规则侧可能补回客观评分行 | 拒收作用域保留规范化 `quote`；同页/相邻页且原文高度重合时优先确认同一评分行并严格拒收；不同原文的独立主观项仍保护 | `test_iss082_verify_and_distill.py` 新增正反回归：同原文「人员配置」客观行不补回；相近名称「人员配置方案」5 分主观项保留 |

极简修补门禁实跑：`tests/backend/test_iss082_*.py` + `tests/backend/test_iss080_*.py` 76 passed；评分/导出受影响套件 145 passed；ISSUE-076～082 相关套件 355 passed；`smoke_t06.py`、OpenAPI `--check`、治理检查、12 项治理测试、`git diff --check` 全部 exit 0。

## 最终止损修补（PR #75 Devin Review 第三轮反馈）

| 缺陷 | 修复 | 回归 |
|---|---|---|
| 同页不同评分行共用「评标委员会依据投标文件中提供的相关材料进行评审，未提供材料的不得分」等短引文时，同源 `quote` 匹配会压过主观细则保护，误删独立主观评分项 | `quote` 匹配覆盖主观保护前增加身份校验：评分项名称须一致/核心词主导重合/拒收原文包含候选评分项名称，且双方明确分值不得冲突；短通用词不作为名称证据 | 三组对照回归通过：共用套话下仅排除「人员证书（2分）」并完整保留「应急响应方案（5分）」；同页同行「人员配置｜5｜每提供一份人员证书加1分」仍不补回；商务「人员配置（2分）」不误删技术「人员配置方案（5分，主观细则）」 |

最终止损门禁实跑：`tests/backend/test_iss082_*.py`、`tests/backend/test_iss080_*.py` 及评分/导出受影响套件 124 passed；ISSUE-076～082 相关套件 356 passed；`smoke_t06.py`、OpenAPI `--check`、治理检查、12 项治理测试、`git diff --check` 全部 exit 0。

## 边界与局限

- 全部为合成样本与单元/组件级验证；未连真实 RAGFlow、真实内网模型或生产 MySQL。
- 生产实例（192.168.35.17, fddaa03）未重启未重部署；线上孤儿子条款仍按既有数据保留，本修复只对后续解析与导出路径生效。
- 系统不自动产出 `deviate` 的红线保持。
