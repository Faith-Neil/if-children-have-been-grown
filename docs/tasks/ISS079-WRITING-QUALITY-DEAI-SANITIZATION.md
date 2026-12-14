为什么有这个文件：把 ISSUE-079 的解析净化、去 AI 味写作架构升级与导出质检加固集中成一张可验收的后端任务卡，明确冻结面、输入、验收与禁止事项。

它解决什么问题：避免在「关演示正式可用」前，把廉政条款入卷、样表穿透、外单位泄露、AI 味写作、星号残留与核验误报继续当成单样本补丁处理。

# ISS079-WRITING-QUALITY-DEAI-SANITIZATION：解析净化、写作架构与导出质检任务卡

| 项目 | 内容 |
|---|---|
| 关联 Issue | [ISSUE-079](../../issues/ISSUE-079.md) |
| 登记日期 | 2026-12-11 |
| 版本 | writing-quality-deai-sanitization-r1 |
| 基线 | origin/main @ 327728a（PR #71 合入后） |
| 分支 | `feat/iss-079-writing-quality-de-ai-and-sanitization` |

通用约束：

1. 严禁样本硬编码：生产代码不得出现具体甲方/项目/厂商专名；所有脱敏、过滤、行业指南与去痕规则完全跨行业通用；测试使用合成跨行业样本。
2. 冻结面：不得修改 `knowledge_base.py`、`kb_admin.py`、`kb_preprocess.py`、`ragflow_client.py`、`ragflow_pipelines.py`，以及 `technical_rag.py` 核心检索阶梯与 history 排他底线；外单位泄露修复落在下游匿名喂料清洗/脱敏器、写作 Prompt 约束与后置净化层。
3. 全离线可用：行业写作指南为仓库内静态通用配置，严禁任何外网请求。
4. 逐文件 `git add`，严禁裸 `git add -A`、强推或自动合并 PR；状态最高 `in-review`。
5. 本地快照只作为只读根因与离线对照输入，不得写入生产库，也不得把真实样本专名纳入提交。

<a id="be-iss079-t01"></a>
## BE-ISS079-T01：解析净化、去 AI 味写作架构升级与导出质检加固（三笔提交）

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS079-T01 |
| 状态 | in-review |
| 输入 | origin/main @ 327728a；`C:\tmp\icg-validation-327728a\` 真机验收快照只读溯源结论；ISSUE-079 AC-01～AC-10 |
| 目标 | 一次性根治廉政/商务程序条款入卷、SLA 残句误杀、样表占位穿透、规则侧评分过滤缺口、外单位实体与历史日期穿透、AI 味模板化写作、导出星号残留与核验器过敏感误报 |
| 涉及路径 | `backend/bid-core/icg/domain/technical_clause_cleaning.py`、`technical_clause_extract.py`、`scoring_table.py`、`knowledge_anonymize.py`、`technical_blueprint.py`、`technical_volume.py`、`technical_section_prompt.py`、`industry_writing_guide.py`（新增）、`text_humanizer.py`（新增）、`export_sanitizer.py`、`backend/bid-core/icg/infra/docx_markdown.py`、`technical_verifier.py`、`metric_slots.py`、`tests/backend/test_iss079_*.py` 及受影响既有测试 |
| 验收 | AC-01～AC-10；新增单测与受影响存量套件 0 failed；冒烟、OpenAPI、治理门禁实跑 |
| 依赖 | 无 |
| 对应提交 | Commit 1 解析净化与防穿透；Commit 2 写作引擎升级；Commit 3 导出与质检加固 |

实施要点（Commit 1：解析净化、客观项过滤、外单位防穿透与事实一致性底线）：

1. `technical_clause_cleaning.py`：廉洁自律/反商业贿赂类（送礼、报销个人费用、宴请娱乐、婚丧嫁娶、亲属参与、利益输送、回扣、廉政合同、移交纪检/报案等）与纯商务/资格程序条款（经营范围匹配、行政处罚查询、总价包干结算、委托代理人授权、澄清文件下载、投标文件瑕疵处理等）稳定归入 `non_technical`（integrity/qualification/pricing/procedure）；修复 `trailing_incomplete_word` 误杀以「X小时/X分钟」收尾的完整 SLA 条款；识别招标文件末尾格式/示例填写样表区的示例占位数值，防止覆盖正式 SLA 与人员事实。
2. `technical_clause_extract.py`、`scoring_table.py`：`scoring_rule`/启发式评分路径同步接入 `objective_or_price_item` 过滤；跨列交错表首项被切碎时的模型提取与核验覆盖改进，补通用单测。
3. `knowledge_anonymize.py`：通用识别并剥离切片正文内非本标甲方的省市+机构/公司全称（保险/银行/医院/分公司/科技有限公司等机构后缀）与历史具体年月日，喂料前脱敏 + 后置净化双层拦截；对抗单测：含外单位分公司全称与旧故障日期的案例切片匿名喂料与最终正文均 0 命中。

实施要点（Commit 2：写作引擎全面升级）：

1. `technical_blueprint.py`、`technical_volume.py`：每节生成上下文显式注入 `other_outline`（全书其余章节编号与标题）与核心事实归属分工（技术栈总清单、人员名单与职责总表、故障分级与通用 SLA 矩阵、日志留存基线各有唯一归属节）；非归属章节严禁重复背诵，只用一句自然过渡衔接。
2. 分值加权字数预算：按本节挂载评分项分值占全卷技术总分权重（含合理上下限）差异化目标字数与子节深度；逐节写作说明（Section Brief）由代码基于挂载条款与评分细则生成结构化写作要点；新增 `industry_writing_guide.py` 离线静态通用行业指南（`it_ops`/`software_dev`/`medical`/`construction`/`manufacturing`/`logistics`/`general`），纯本地、零公网、零样本专名。
3. 去 AI 味：Prompt 废除 `*短语：*`/`**短语：**` 冒号引导模具，统一标准多级编号标题；禁用八股套话与车轱辘话，压低高频空词密度；严禁编造假人名/假业绩，改用三类结构化占位符（`[图片占位符：…]`/`[表格占位符：…]`/`[资质占位符：…]`）并保持「缺证据/待补」状态可见。
4. 新增 `text_humanizer.py` 独立后置去痕器并接入生成后处理链路：确定性清洗重复拼贴片段、叠词病句、悬空占位、多余起收套话、星号冒号小标题规范化；绝不篡改真实 SLA 数值、技术栈版本号与表格结构。

实施要点（Commit 3：Word 导出清星号 + 质检与核验纠偏）：

1. `export_sanitizer.py`、`docx_markdown.py`：正确解析行内 `*...*`/`**...**`，独立成行或段首星号小标题转 Word 加粗/小节样式；导出 `.docx` 字面 `*`（不含 `7*24`/`5*8` 乘号）、`#`、`|---` 残留为 0；目录为标准 Word TOC 域、标题编号无重复、正文首行缩进与表格样式清晰。
2. `technical_verifier.py`、`metric_slots.py`：修复团队总人数 vs 驻场人数子集误归、不同故障等级/维度 SLA 混比、年度健康巡检 vs 日常巡检混比、`统信` 子串误报、内部标签/跨行业词过敏感误报；新增疑似 AI 编造占位假人名与未登记过往客户名检测；导出质检测试把「字面 `*...*` 残留 = 0」列为硬断言。
3. 全套门禁：新增 `tests/backend/test_iss079_*.py` + `test_iss076_*.py` + `test_iss077_*.py` + `test_iss078_*.py` + 受影响套件 0 failed；`python backend/bid-core/smoke_t06.py`、`python backend/bid-core/export_openapi.py --check`（契约变则同步前端类型并跑前端门禁）；治理检查、治理测试、`git diff --check` 全过；普通 push 后创建 PR，不自动合并。

## 交付与门禁

1. 新增 `tests/backend/test_iss079_*.py`；实跑该批、`test_iss076/077/078` 回归与写作/导出/核验/清洗/评分受影响套件。
2. 使用真机快照做本地离线对照验证，不写生产库、不提交样本专名；记录前后指标。
3. 实跑 `python backend/bid-core/smoke_t06.py`、`python backend/bid-core/export_openapi.py --check`、`node scripts/check-project-governance.cjs`、`node --test tests/governance/*.test.cjs`、`git diff --check`。
4. 补齐 `docs/delivery/BE-ISS079-T01.md`、`docs/code/BE-ISS079-T01.md`、`docs/testing/iss079-...md`、看板/状态/索引，最高 `in-review`。
5. 普通 `git push` 后创建 PR，不自动合并。
