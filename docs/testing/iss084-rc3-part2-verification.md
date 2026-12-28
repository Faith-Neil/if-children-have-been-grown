# ISSUE-084 rc3 Part 2 验证记录

- 状态：in-review；基线：`origin/main @ 4dc4086`（PR #89 合入后）。
- 分支：`fix/iss-084-rc3-generation-and-gate`。本次不合并、不部署、不启用 auto-merge。
- 设计依据：[ISSUE-084 架构设计](../superpowers/specs/2026-12-21-iss084-architecture-design.md)、[ISSUE-084](../../issues/ISSUE-084.md)、[Part 1](iss084-rc3-part1-verification.md)。

## 四笔提交及实现

| 提交 | 变更与约束 |
|---|---|
| 1（Part 1 评审残余） | `technical_clause_extract.py` 显式卷别和 OCR 按列角色/重复结构归属评分；`technical_clause_cleaning.py` 区分硬换行边界与 PDF 软折行，数字末尾参与截断补全。 |
| 2（A3） | `technical_rag_consume.py` 同产品候选优先；`technical_section_prompt.py` 消除加粗冲突、保留评分锚点和冻结账本硬约束、显式记录预裁剪及全局裁剪；`commitment_ledger.py` 与 `technical_volume.py` 区分招标要求和已确认自有证据，生成时未证实资质/履约数值留待人工；`scope_rules.py` 区分外部合同承诺和工程参考参数。 |
| 3（A4） | `technical_response_distill.py`、`technical_volume.py` 与 `deviation_renderer.py` 精准匹配本标正文并保留人工状态、冻结事实及对应节引用；无有效匹配不补造正文；`technical_deviation_llm.py` 约束兜底证据及缓存。 |
| 4（A6 + B） | `scoring_table.py`、`scoring_mirror_outline.py` 子项短语专属归属；`technical_volume.py` 与 `redline_board.py` 首段/标题/顶置表核验及编号承诺函；`metric_slots.py` 与 `evidence_gate.py` 来源列、时长动作、覆盖窗口、动作范围、未知等级及原句诊断；`export_service.py` 内审稿回执真实 blocker；`check_orchestrator.py` 归并矩阵问题并保留明细；前端锁定深链接加载并复用技术单卷形式组。 |

## 定向验证

- Commit 1：独立定向 262 passed；恢复后 24 passed。
- Commit 2：独立定向 175 passed；企业能力来源补强 38 passed。
- Commit 3：恢复后定向 201 passed。
- Commit 4：后端 102 passed；前端恢复后完成 835 项单测、类型检查与生产构建。
- 各定向批次存在交集，不累加为总测试数。

## 集成门禁

首轮完整指定后端回归 829 passed / 3 failed：停用词兼容入口、完整通用招标 SLA 来源句的等级、质保期与质保的业务对象识别。修复后，未放宽核心词交集或真实越权承诺门禁，所有原失败用例与新增反例均通过。

| 检查 | 实跑结果 |
|---|---|
| `python -m pytest -q tests/backend/test_iss084_*.py tests/backend/test_iss083_*.py tests/backend/test_iss076_*.py tests/backend/test_iss078_*.py tests/backend/test_iss079_*.py tests/backend/test_iss080_*.py tests/backend/test_iss069_review_fixes.py tests/backend/test_iss077_extract_resilience.py tests/backend/test_technical_only.py tests/backend/test_technical_tender_ground.py` | **834 passed / 0 failed，exit 0**（85.74 秒，1 条依赖弃用警告） |
| `pnpm --dir frontend/web lint` | exit 0 |
| `pnpm --dir frontend/web test` | **835 passed / 0 failed，exit 0** |
| `pnpm --dir frontend/web build` | exit 0（打包体积警告） |
| `python backend/bid-core/smoke_t06.py` | exit 0，合成 HTTP 业务路径及导出验证；真实模型未调用 |
| `python backend/bid-core/export_openapi.py --check` | exit 0，契约一致 |
| `node scripts/check-project-governance.cjs` | exit 0，1099 份 Markdown、582 项任务、84 项 Issue |
| `node --test tests/governance/*.test.cjs` | 12 passed / 0 failed |
| `git diff --check` / 基线差异空白检查 | exit 0 |
| 文件红线 | `workflow_orchestrator.py` 349 行不变；另两处保护文件不变；无 .audit 或未跟踪临时文件入库 |

以上为规定离线门禁，不是完整仓库 CI 的最终结论。

## 基线与交付同步

| 对象 | 同步结论 |
|---|---|
| PRD / ROADMAP | 原需求和发布顺序不变，修补既有质量门禁，不改业务原文。 |
| ARCHITECTURE | 继续现有 SSOT，不新增迁移、外部服务或接口。 |
| Issue / TASK_BOARD / PROJECT_STATUS | 已同步 rc3 补充修复和验证链接；ISSUE-083/084 与原任务状态保持 in-review。 |
| DOCUMENT_INDEX / delivery / code | D-1319 登记本验证记录，相关 T01～T05 原交付及代码说明增加补充链接，不改历史证据。 |

## 真实环境边界

未触碰两台内网机器；未连接真实模型或 RAGFlow、未执行生产 MySQL 验收、真实四样本及 Word 动态页码验收留待后续。在云端开发机 Chromium 程序缺失、浏览器下载被拒的情况下，浏览器运行时补充测试未执行；此次以前端单测、类型检查、生产构建提供离线证据。合成测试不等于生产可用；不建议 PM 标 done。


## PR #90 Devin Review 封板修复

- 基线为已发布 PR #90 的 `5812afc`，状态 in-review，不自动合并。
- 首轮 GitHub CI：backend 2697 passed／58 skipped；frontend、backend-mysql、governance 通过；E2E 52 passed／1 failed／1 skipped／3 did not run。失败用例 `iss064-workflow-qc.spec.ts` 在生成后要求跨章数值冲突，而新准入先拦截假模型无依据的 60 分钟。

| 回归 | 修复验收 |
|---|---|
| PDF 相邻完整条款误合并 | 原物理换行默认保留，仅明确续接语法或拆分数值/单位时软拼接。 |
| 含备注列 OCR 后续评分项丢失 | 从活动表头列角色推断跨度，保留独立评分项/标准及评分条件保护。 |
| 已关联的有效资质仍待补 | 需由生产调用链传递校验后的企业证据，与当前条款及证书匹配，禁止任意证据 ID 充当佐证。 |
| 恢复后动作吞掉真实恢复时限 | 将“后”视为方向边界，保留动作前的期限，不错绑事后步骤。 |
| 无关分级例外覆盖默认 SLA | 仅同等级及同适用范围的例外优先，其他等级保持默认约束。 |
| 偏离表兜底交换响应/恢复值 | 同源动作—数值配对，并核查等级及范围；不明确则保留待核验。 |
| 等价 SLA 表述被替换 | 共用时长区间与单位规范化，中文数字等价、自然时长等价，工作日与自然时长不混同；无据数值仍拦截。 |
| E2E | 先断言真实生成写回保留 30 分钟并拦截 60 分钟，再按正常编辑锁、revision、输入指纹和版本提交造成人工编辑冲突，验证原红线台、消警、跳转和后续助手闭环。 |

### 验证实录

- 解析/评分审查：修复前新回归 3 failed / 1 passed；修复后定向 30 passed、扩展 306 passed。
- SLA 门禁审查：新增 6 项在原 head 全失败；修复后关联 76 passed，含两例真实内部稿导出接口由错误 200 转为正确 409。
- 证据与偏离表审查：定向 20 passed，扩展 84 passed，覆盖生产确认目录、写入前重冻结、证据撤销、失效/异租户/不相关证据及量值/动作/等级/范围互换。整合语法补强后相关 24 passed。
- SLA 准入审查：实际生成及 R30 等相关 52 passed。
- E2E：用本地 Chromium 158 和真实后端复现旧断言失败；首次修复后 ISS064 串行 7/7。其余五项审查集成期间，浏览器全套 56 passed / 1 既有 skipped / 0 failed；完整七项主体修复集成后 ISS064 再测 7/7。使用临时浏览器配置，未提交本地配置；远端 CI 将复核最终提交。
- 后端完整原指定套件加偏离表兜底与 R30 两个额外套件：首次集成 **877 passed / 0 failed**；最终等价语法补强后整套复跑 **877 passed / 0 failed**（127.48 秒，1 条既有依赖弃用警告）。
- 前端 835 passed / 0 failed，lint、生产构建、合成 smoke、OpenAPI、治理检查、治理单测 12/12、差异空白检查通过。边界：未连接真实内网服务、未用真实公司数据或进行生产部署。

原 PRD、ROADMAP、ARCHITECTURE、既定任务状态与 API 契约不变。Issue、PROJECT_STATUS 及 D-1319 已同步，TASK_BOARD/任务卡及交付、代码说明仍链接此验证记录；不虚构真实环境验收，不建议 PM 标 done。

## PR #90 第二轮 Devin Review 回归

- 上轮封板 `b69e9f3` 的 [GitHub Actions 52296842499](https://github.com/Faith-Neil/if-children-have-been-grown/actions/runs/52296842499) 已完成，五项通过：frontend、backend（2724 passed / 58 skipped）、backend-mysql（47 passed）、governance、e2e（56 passed / 1 skipped）。这不代表审查发现的下一批边界缺陷不存在。
- 本轮在同一 PR head 上修复六项新边界并复核两项重复意见，不变更公共 API、架构、生产依赖或项目状态。

| 审查发现 | 回归目标 |
|---|---|
| 评分 OCR 缺失标准列 | 保留有明确分数的评分因素；缺标准时保留空值，不读取不存在的单元格、不将备注伪造成标准；后续评分继续提取。 |
| 紧贴中文数字字形的阿拉伯数量漏检 | 区分阿拉伯和中文数字边界；已明确授权的时限、人员数量可保留，未授权数值换为待商务确认。 |
| 质保期与服务期共用引文 | 非 SLA 取条款本身的基线和合法冻结值，SLA 以自身动作与等级绑定，不由宽引文或账本派生的无维度汇总值强行归类。无标点相邻义务与复合质保标签按所属期限区分；报告、补丁、修复方案亦进入 SLA 准入。 |
| 恢复后的系统所修饰的报告时限 | 定语不作动作边界；报告时限绑定报告；真实恢复时限仍可触发导出阻断。 |
| 偏离表工作日与自然时长 | 按动作、等级、方向、范围及日历域做证据核验；同分钟但不同日历域的槽位去重不互相覆盖，旧模型兜底缓存失效。 |
| 期限构式在 PDF 中折行 | 明确未完成的时间修饰语续接真正动作与交付物，支持中、阿拉伯数字，完整时间谓语不与下一独立条款合并。 |
| 含备注列 OCR 后续评分项（复核） | 沿用活动表头列角色与跨度；备注或标准内得分条件不作新评分项。 |
| 等价 SLA 自然时长与中文字形（复核） | 保留等价的自然时长和中文数字表达、拒绝不同日历域换算，保留无依据数字拦截。 |

本轮仅使用合成测试及本地模型替身；未连接内网主机、真实模型和 RAGFlow，未部署或执行生产 MySQL 验收，既有 Issue/任务保持 in-review。

### 实际验证（第二轮）

- 上游：新增反例在原 head 重现；补齐 OCR 主格/末格缺失、长短拼行、中文期限、完整时间谓语以及独立条款后，隔离回归 315 passed，集成定向 41 passed。
- 生成：隔离七套回归 110 passed；新增无标点期限串归、复合质保词和报告/补丁/修复方案准入，最终 A3 18 passed；不改变 R30 原有分类入口。
- SLA 门禁：隔离回归 87 passed，实际内审稿导出 API 200（正确报告）、409（违反恢复）；不同日历域同量级不被去重吞掉。
- 偏离表：隔离回归 26 passed，实际兜底入口拒绝工作日替换并不污染缓存，接受 1440 分钟等价。
- 集成初测 904 passed / 0 failed（补齐上述最后一小批反例前）；前端 835 passed，类型检查/生产构建通过；本地 Chromium 全套 56 passed / 1 既有 skipped（整合主要修复后、最后期限标签和动作准入补强前启动）。
- 最终代码集成：完整原指定后端套件及偏离兜底/R30、第二轮新增回归 **908 passed / 0 failed**（117.97 秒）；额外 `test_sla.py`、`test_chapter_issues.py`、`test_paste_detection.py`、`test_tv_m0_t28_export_deviation.py` **76 passed / 0 failed**（97.61 秒）。两批均仅既有 Starlette 依赖弃用警告。所有补强整合后核心浏览器 ISS064 7/7（36.1 秒）。
- 最终合成 `smoke_t06.py`、OpenAPI `--check`、治理检查（1099 Markdown / 582 任务 / 84 Issue）、治理单测 12/12、差异空白检查通过。未改前端代码与三个受保护文件，`workflow_orchestrator.py` 仍为 349 行；临时 Chromium 配置和运行输出未入库。
- PRD / ROADMAP / ARCHITECTURE 的业务约定及契约不变；Issue 看板、任务卡、项目状态、D-1319 与原交付/代码说明共同引用本验证记录；所有状态保持 in-review。远端 CI 将复核本轮完整提交，不以离线绿灯声称正式生产验收。
