为什么有这个文件：把 ISSUE-078 的五类解析质量根治集中成一张可验收的后端任务卡，明确冻结面、输入、验收与禁止事项。

它解决什么问题：避免在重启生产全量生成前，把目录残片、目录碎片化、身份标签误值、评分行膨胀与截断降质继续当成单样本补丁处理。

# ISS078-PARSE-GRANULARITY-TRUNCATION-SPLIT：解析粒度、身份、评分与截断重试任务卡

| 项目 | 内容 |
|---|---|
| 关联 Issue | [ISSUE-078](../../issues/ISSUE-078.md) |
| 登记日期 | 2026-12-10 |
| 版本 | parse-granularity-truncation-split-r1 |
| 基线 | origin/main @ dd68d9e（PR #70 合入后） |
| 分支 | `feat/iss-078-parse-granularity-and-truncation-split` |

通用约束：

1. 严禁样本硬编码：生产代码不得出现具体机构、项目、客户、行业特例或真实样本名；测试使用合成跨行业样本。
2. 冻结面：不得修改 `knowledge_base.py`、`kb_admin.py`、`kb_preprocess.py`、`ragflow_client.py`、`ragflow_pipelines.py`，以及 `technical_rag.py` 核心检索阶梯与 history 排他底线。
3. 逐文件 `git add`，严禁裸 `git add -A`、强推或自动合并 PR；状态最高 `in-review`。
4. 本地快照只作为只读根因与离线对照输入，不得写入生产库，也不得把真实样本专名纳入提交。

<a id="be-iss078-t01"></a>
## BE-ISS078-T01：目录残片/编目粒度、身份标签、评分行归并、截断拆分重试与分值单位根治

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS078-T01 |
| 状态 | in-review |
| 输入 | origin/main @ dd68d9e；PR #70 真机验收三份快照；ISSUE-078 AC-01～AC-08 |
| 目标 | 一次性根治目录残片漏过滤与目录碎片化暴涨、表单标签误抽身份、评分项子点膨胀/客观业绩混入/断行残缺名、单页高密度截断降质与分贝单位误判 |
| 涉及路径 | `backend/bid-core/icg/domain/technical_clause_cleaning.py`、`backend/bid-core/icg/domain/technical_digest_outline.py`、`backend/bid-core/icg/domain/tender_identity.py`、`backend/bid-core/icg/domain/technical_model_extract.py`、`backend/bid-core/icg/domain/scoring_table.py`、`backend/bid-core/icg/domain/technical_clause_extract.py`、`backend/bid-core/icg/infra/openai_model.py`、`tests/backend/test_iss078_*.py` 及受影响既有测试 |
| 验收 | AC-01～AC-08；新增单测与受影响存量套件 0 failed；离线快照对照指标明确；冒烟、OpenAPI、治理门禁实跑 |
| 依赖 | 无 |
| 对应提交 | 本卡范围内按逻辑边界至少一笔干净提交 |

实施要点：

1. 目录残片：扩展通用 `toc_line` 识别，覆盖 ASCII 三点、全角省略号、点号与空格混排、有/无尾页码的短目录残行；无论来自 `regex_patch` 还是 `model` 都进入 `fragment_filtered`，同时用长度、动作语义与正文句式反例防止误杀。
2. 编目粒度：定位规则兜底目录把条款逐条碎裂的路径，增加叶子聚合、单条叶子合并、合理叶子上限与空父节压缩；补 200+ 条款合成场景收敛性测试。
3. 身份：建立通用表单字段标签黑名单，规范化后命中标签或为纯标签前缀即拒收；增强空值邻格与跨格标签结构下真实项目名、代理机构提取；补 `| 项目名称 | 项目编号 |` 回归。
4. 评分：纯打分规则/扣分说明/封顶说明/证明材料要求不得独立成评分行；同一 `score_item` 只由一个代表行承载总分，子要点不重复计分；纯报价、纯客观业绩/合同复印件加分不进入技术评分矩阵；断行残缺标题结合前文或同分值完整模型项补全归并。
5. 截断：透传 `finish_reason` 与 `completion_tokens`；抽取块因 length 或尾部 JSON 截断且原文足够长时，按页/行边界最多递归 1 层对半拆分重试并合并去重；两半仍截断才降质。
6. 百分比摘要：保留单一来源/权重摘要不误判评分缺失、不强行转分值、不 409 的行为。
7. 单位：共享分值边界排除 `分贝` 等非得分复合单位，保留原文数字与单位。

## 交付与门禁

1. 新增 `tests/backend/test_iss078_*.py`；实跑该批、`test_iss077_*.py`、`test_iss076_*.py` 与评分/身份/清洗/目录/抽取受影响套件。
2. 使用三份真机快照做本地离线对照验证，不写生产库、不提交样本专名；记录前后指标。
3. 实跑 `python backend/bid-core/smoke_t06.py`、`python backend/bid-core/export_openapi.py --check`、`node scripts/check-project-governance.cjs`、`node --test tests/governance/*.test.cjs`、`git diff --check`。
4. 补齐 `docs/delivery/BE-ISS078-T01.md`、`docs/code/BE-ISS078-T01.md`、`docs/testing/iss078-...md`、看板/状态/索引，最高 `in-review`。
5. 普通 `git push` 后创建 PR #71，不自动合并。
