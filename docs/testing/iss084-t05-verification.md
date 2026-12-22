为什么有这个文件：记录 FE-INT-ISS084-T05 的真实验证命令、结果、覆盖范围与局限，供 QA/PD/PM 复核同一批证据。

它解决什么问题：防止把静态接线检查、局部单测或合成模型替身误写成真实全链路上线验收；同时如实标注本机环境、浏览器 E2E 范围和未覆盖的生产依赖。

# FE-INT-ISS084-T05 验证记录（2026-12-22）

| 项目 | 内容 |
|---|---|
| Issue | [ISSUE-084](../../issues/ISSUE-084.md) |
| 任务 | [FE-INT-ISS084-T05](../tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#fe-int-iss084-t05) |
| 分支 | `feat/iss-084-pr5-frontend-and-e2e-convergence` |
| 基线 | `origin/main @ de03f59`（PR #85 合入后） |
| 验证日期 | 2026-12-22 |
| 状态 | in-review |
| 结论 | 本地指定门禁通过；不代表 PR CI、QA/PD 签署、生产发版或三行业真机终验已完成 |

## 验证环境

- 本机 Windows 工作区；后端 Python 3.12.9；前端 pnpm 11.20.0；Playwright Chromium。
- 使用跨行业合成数据、内存/测试仓储与合成模型替身；未使用真实客户名或真实客户原件。
- 未连接真实 RAGFlow、真实内网 Qwen、生产 MySQL；未连接、未写入、未部署 `192.168.35.17` / `192.168.35.19`。
- 本机曾两次因可用虚拟内存不足导致 Vite 构建在操作系统内存分配阶段失败；内存恢复后按原命令重跑构建通过。该过程不是代码编译错误，最终证据以本表通过结果为准。

## 本地门禁实跑汇总

| 门禁 | 实际命令 | 真实结果 |
|---|---|---|
| ISSUE-084 后端套件 | `python -m pytest -q tests/backend/test_iss084_*.py` | **215 passed / 0 failed**，13.70s |
| 封板指定后端回归 | `python -m pytest -q tests/backend/test_iss084_*.py tests/backend/test_iss076_kb_anonymize.py tests/backend/test_iss083_pr80_seal.py` | **237 passed / 0 failed**，27.35s |
| 封板邻近后端回归 | `python -m pytest -q tests/backend/test_iss083_*.py tests/backend/test_iss076_review_closeout.py tests/backend/test_iss068_format_and_continuation.py tests/backend/test_iss079_export_verify.py tests/backend/test_iss080_parse_unification.py tests/backend/test_iss076_identity_scoring.py tests/backend/test_iss069_scoring_extract.py tests/backend/test_iss078_parse_granularity.py tests/backend/test_iss079_parse_sanitization.py` | **341 passed / 0 failed**，28.12s |
| 指定邻近后端回归 | `python -m pytest -q tests/backend/test_iss083_*.py tests/backend/test_iss076_review_closeout.py tests/backend/test_iss068_format_and_continuation.py tests/backend/test_iss079_export_verify.py` | **248 passed / 0 failed**，40.36s |
| 评分分流补充回归 | `python -m pytest -q tests/backend/test_iss080_parse_unification.py tests/backend/test_iss084_e2e_pipeline.py tests/backend/test_iss076_identity_scoring.py tests/backend/test_iss069_scoring_extract.py tests/backend/test_iss076_review_closeout.py tests/backend/test_iss083_pr80_seal.py tests/backend/test_iss083_scoring_volume.py tests/backend/test_iss078_parse_granularity.py tests/backend/test_iss079_parse_sanitization.py` | **190 passed / 0 failed**，8.59s |
| 前端权威测试 | `pnpm --dir frontend/web test` | **828 passed / 0 failed** |
| 前端 TypeScript lint | `pnpm --dir frontend/web lint` | exit 0 |
| 前端生产构建 | `pnpm --dir frontend/web build` | exit 0；`vite v8.3.4` 构建成功，3624 modules |
| 核心 Playwright 与流式 E2E | `pnpm --dir frontend/web exec playwright test --config e2e/playwright.config.ts e2e/streaming-ux.spec.ts e2e/iss064-workflow-qc.spec.ts` | **9 passed / 0 failed**，1.2m |
| 端到端冒烟 | `python backend/bid-core/smoke_t06.py` | exit 0；`passed=true`，E1～E7 全部通过 |
| OpenAPI 契约 | `python backend/bid-core/export_openapi.py --check` | exit 0；`[OK] OpenAPI contract (demo-v1.json) is 100% consistent with running FastAPI application.` |
| 行数硬门禁 | `wc -l backend/bid-core/icg/domain/workflow_orchestrator.py` | 349 行；未修改且满足 ≤350 行 |
| 治理检查 | `node scripts/check-project-governance.cjs` | exit 0；治理检查通过：1096 份 Markdown、582 项任务、84 项 Issue |
| 治理测试 | `node --test tests/governance/*.test.cjs` | exit 0；12/12 pass |
| 补丁空白检查 | `git diff --check` | exit 0 |

## 端到端集成测试覆盖

新增 `tests/backend/test_iss084_e2e_pipeline.py` 共 2 个测试。主测试 `test_iss084_cross_industry_pipeline_end_to_end` 不是绕过生产逻辑的假流水线，而是按真实函数串联：

1. 合成招标文件包含技术/商务同名评分、带备注承诺函评分行、改名后的《规格点对点应答表》、签章/电子文件要求、客观商务评分行、价格评分行以及被新版替代的旧招标文件；
2. `extract_form_requirements` 与 `apply_technical_extract` 真实分流评分、形式模板与签章封装要求；
3. `build_digest` 排除旧版评分行，保留技术评分五件套、子项与目视短语；技术/商务同名「培训转移方案」按 volume 分开；
4. `plan_technical_outline` 在 `scoring_mirror` 模式生成一级评分镜像、二级子项、绑定承诺函与独立承诺函；
5. 合成模型只替代 LLM 文本生成；蓝图预算、体裁 Prompt、确定性偏离表、红线台、导出净化和 docx 渲染均走生产代码；
6. 断言卷首《评标索引表》、`_Sec_*` 书签、`PAGEREF`、商务分册/报价文件指引、`[[ref:task_id]]` 0 残留、导出结构 QA 0 报错。

该端到端测试在首轮探测中暴露了 5 个真实跨卡缺口，均已修复并锁进回归：

| 缺口 | 回归断言 |
|---|---|
| `[[ref:task-<32hex>]]` 被通用 hex 净化截断 | 导出 XML 与 markdown 中锚点 0 残留，docx 书签/超链接正常 |
| 承诺函体裁节被误判 `scoring_phrase_missing` | 承诺函不再进入叙述评分目视缺失检查，形式四要素仍由形式合规检查负责 |
| 镜像结构承接的评分 ref 误报未挂载 | `validation.passed=True` 且 `unmounted_digest_refs=[]` |
| 卷首索引漏商务/价格行 | 同名技术/商务行并存；价格行指向《报价文件 / 开标一览表》 |
| 商务/价格客观评分行被解析层或模型仲裁丢弃 | requirements 保留 `scoring_volume == "business" / "price"`，但不进入技术大纲任务 |

第二个测试 `test_export_sanitizer_preserves_realistic_hex_task_anchor` 是锚点保护的最小精准回归。

## 前端测试覆盖

前端权威测试 828/828 覆盖本卡新增或升级的用户面契约：

- 目录模式 Segmented 切换、`/plan` 请求载荷与回退原因轻量提示；
- `saveDirectory` 透传 `rendering_genre`、`form_template_id`、`scoring_item_id`；
- 目录行体裁标签与分值徽标只在有效元数据存在时显示；
- 解析页「形式与格式要求」折叠组的列结构、承诺函要求和签章/封装规则视图模型；
- 红线台四个新根因中文标签；
- `paragraph_index=null` 显示「整卷范围」且不同卷级问题不错并同组；
- 导语/卷首断链定位只滚动到卷首并给出导语编辑提示，写作助手不再把第一章绑成替换写回目标；
- 目录模式切换后未匹配的原正文以结构化孤本保留、可见可查，重建同名标题可自动回迁。

封板实跑 `streaming-ux.spec.ts` + `iss064-workflow-qc.spec.ts` 共 9/9 通过，覆盖页签顺序、解析后下一步、确认目录进入覆盖视图、三栏红线台、写作助手三种写回入口、撤销、前往检查导出，以及模拟 SSE 的阶段胶囊、安全 Markdown、表格中间态、智能滚动、最终交接和失败回滚。未运行全部 Playwright spec。

## PR #86 封板追加验证（CI 与 Devin Review 清零）

本轮只追加一笔封板提交，修复 CI 两处失败与 Devin Review 指出的 7 个真实缺陷，并为每项锁定配对回归；状态保持 `in-review`，未推进 `done`。

| 封板项 | 修复后的契约 | 锁定回归 |
|---|---|---|
| `test_iss076_kb_anonymize.py` 旧断言过期 | 显式注记或独立标记中的「需要核对」仍清除；普通正文动词用法完整保留 | `test_iss076_kb_anonymize.py` 更新断言 |
| `stream-table-placeholder` E2E 超时 | 慢速 Chromium 下等待正文逼近底部后再写表格行，并在最终交接后按原始滚动意图恢复；不再因用户向上查看历史而误判失败 | `streaming-ux.spec.ts` 2/2 通过 |
| 切目录模式/确认新目录丢正文 | 后端按 `task_id` 与标题回迁正文；未匹配的实质正文以结构化 `orphaned_content` 保留并在目录页可见，重建同名标题自动回迁；`technical_outline.text` 保持纯骨架，后续重建不会把已迁移正文误判成可覆盖骨架 | `test_iss084_outline_mode_switch.py`、目录页 Vitest |
| 明细权重评分表被误杀 | 只有真正只有「因素 + 权重」且行内无细则内容的汇总表被排除；`评审因素/权重/评分方法` 且行含实质评分方法的明细表完整保留 | `test_iss084_pr5_final_seal.py` 正反对照 |
| 空行分隔多段承诺函不入库 | 未认领碎片按信函结构边界分组；空行拆开的称呼/正文/结语/签章合成一封，两封相邻独立信函（含仅靠称呼起头的信函）不拼出第三份 | `test_iss084_pr5_final_seal.py` 正反对照 |
| 评分备注承诺函跨卷串链 | 商务/价格评分备注派生的承诺函归商务卷、不进入技术评分链；技术行仍进技术链，同名行回填 S 编号时只看技术卷，互不串链 | `test_iss084_pr5_final_seal.py` |
| 持证人名称误剥首字 | 先用原样候选匹配已登记公司/合作方；仅原样未命中时才尝试剥离句首介词 | `test_iss084_pr5_final_seal.py` 正反对照 |
| 行政授权书边界误伤业务承诺函 | 标题覆盖标准委托变体；正文只排除实质投标代理句式，「由授权代表签署验收记录」不再误杀交付承诺函 | `test_iss084_pr5_final_seal.py` 正反对照 |
| 导语断链误绑第一章写回 | `document:preamble` 只滚动至卷首并提示编辑导语，写作助手不提供第一节替换应用按钮 | `technical-assistant` 与前端接线 Vitest |

封板追加后的权威结果：指定后端组合 **237 passed / 0 failed**；前端 **828 passed / 0 failed**；前端 TypeScript lint exit 0；前端生产构建 exit 0；两份 Playwright spec 共 **9 passed / 0 failed**；`smoke_t06.py` 12/12 项检查通过；OpenAPI `--check` exit 0；治理检查与治理测试 exit 0；`workflow_orchestrator.py` 仍为 349 行且未修改。

## smoke 与契约观察

- `smoke_t06.py` 使用内存仓储和合成数据自启本机后台，E1～E6 项目/团队/上传解析/人工确认/矩阵/逐节生成/检查导出通过；E7 工作区读回、两册 Word 下载、正文一致性、私有草稿隔离、越权 404、旧导出 stale 标记全部通过。
- OpenAPI `--check` 通过，说明运行 FastAPI 应用与 `spec/openapi/demo-v1.json` 无漂移；`HumanIssue.paragraph_index` nullable 契约已同步到前端类型。
- `workflow_orchestrator.py` 为 349 行且未修改，满足 ≤350 行硬门禁。

## 红线核查

- 未修改 `workflow_orchestrator.py`、`frozen_error_codes.py`、`infra/ragflow_client.py` 或本标 tender 临时库。
- 未提交 `.audit/`、`nul`、`probe_state.json`、`frontend/web/test-results/`。
- 逐文件暂存，未使用裸 `git add -A`；未强推；未执行 `gh pr merge` 或 auto-merge。
- 合成测试零真实客户名；无公网模型/外部服务调用。

## 局限

- 本地验证均为合成数据与测试/内存仓储；未连接真实 RAGFlow、真实内网 Qwen 或生产 MySQL。
- 未跑全部后端测试与全部 Playwright spec；本表只声称列明命令的真实结果。
- 未执行 `.17` 三行业真机终验，未做生产发版，未获得 QA 签署、PD 产品验收或人类 PM done 确认。
- `gh pr checks` 结果需以 PR 创建后的 GitHub CI 为准。
