为什么有这个文件：汇总项目目前已有的成果、未完成事项和下一步。

它解决什么问题：避免把计划、静态演示或文档完成误认为真实功能已经可用。

# 项目状态

维护日期：2026-12-21（UTC+8）。



## ISSUE-084 rc4 根因收敛（2026-12-29，开发中）

依据已批准的四样本深层诊断与前端补充方案推进，基线 main@76bb6fd；三份生成、一个内部稿导出、一个制造大纲未确认，均未放行正式稿。新增六个并行开发任务和独立 QA/PD 验收任务，详见 [ISSUE-084](../issues/ISSUE-084.md) 与 [任务卡](tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md)。仅进行离线合成验证，禁止内网访问与部署。

第一阶段 FE T01 已由 [PR #91](https://github.com/Faith-Neil/if-children-have-been-grown/pull/91) 提交评审（未合入）：840 前端测试、lint、build、5 浏览器 E2E、独立 30,930 字长文真实标记和读请求验证通过（见 [验证记录](testing/iss084-rc4-t01-verification.md)）。真实环境性能与其余模块合龙仍待验证。

rc4 T02～T06 已完成本地主要收敛并进入 in-review：确认有效状态、并发事实 CAS 与正式表单，源评分清册/分流，容量重平衡，产品资格与生成事实，偏离追溯和 Word 保真。独立 QA 首次 787 项中 13 失败；定向修复后 67/67、完整受影响后端 791/791、浏览器 delta 18/18、前端 846/846。真机、MySQL 与生产性能仍未验收；见 [QA](testing/iss084-rc4-qa-verification.md)、[PD](testing/iss084-rc4-pd-review.md)。

## ISSUE-084 评分镜像结构、评委纸质翻阅目视可达性与招标形式要求三段管线（2026-12-22，in-review）

[ISSUE-084](../issues/ISSUE-084.md) 已登记，T00～T05 六张任务卡全部统一收口至 in-review。PR #81（T00）、PR #82（T04）、PR #83（T01）、PR #84（T02）、PR #85（T03）已合入 `main`；收官 PR-5 分支 `feat/iss-084-pr5-frontend-and-e2e-convergence` 基于 `origin/main @ de03f59` 完成三笔本地提交：第一笔清零 Wave 1 跨卡集成与 16 项后端边界尾项，第二笔完成 `paragraph_index` 可空契约、一级章引用、导语断链定位、OpenAPI/前端类型同步与编辑台/解析页/红线台前端集成，第三笔补齐跨行业端到端全链路测试并修复真实合龙缺口（导出锚点保护、信函/偏离表红线边界、镜像 validation 误报、商务/价格评标索引与评分事实保留）。本地实录：ISSUE-084 后端 209 passed / 0 failed，ISSUE-083/076/068/079 指定回归 248 passed / 0 failed，前端 827/827 与 lint、生产构建、核心 Playwright 7/7、`smoke_t06.py`、OpenAPI `--check` 全部通过；`workflow_orchestrator.py` 保持 349 行且未修改。最高保持 in-review，不建议 PM 标 done；PR CI、QA 签署、PD 产品验收与人类 PM 确认完成后，仍须按既定决策统一发版 `.17` 执行三行业真机终验。

rc3 Part 1 已经 PR #89 合入 main（`4dc4086`）；rc3 Part 2 四笔提交覆盖 Part 1 三处残余回归、A3、A4、A6/B 和两项前端问题，详见 [独立开发与验证记录](testing/iss084-rc3-part2-verification.md)。所有关联任务和 ISSUE-083/084 保持 in-review；未部署，真实四样本及 QA/PD/PM 验收待后续。 PR #90 首轮 CI 后追加七项 Devin Review 与 E2E 封板复测，详见同一验证记录。 封板提交 `b69e9f3` 的 CI 五项全绿；第二轮 Devin Review 六项新缺陷、两项重复意见复核，本地最终后端 908+76、核心 E2E 7/7，仍使用同一 [验证记录](testing/iss084-rc3-part2-verification.md)。

## ISSUE-083 RAG 精准选库、四层写作约束、Evidence Gate 与覆盖视图收口（2026-12-21，in-review）

[ISSUE-083](../issues/ISSUE-083.md) 当前保持 in-review。PR-0/PR-1/PR-2 已分别经 PR #77/#78/#79 合入 `origin/main`（`e300397`/`ed55119`/`6098b1c`）：PR-0 完成定稿方案落盘与切节修复；PR-1 完成 taxonomy 数据驱动 RAG 精准选库、四维元数据标签、query 净化、章节路由与库内排序/预算配比；PR-2 完成事实表纠偏、四层写作约束、Evidence Gate、承诺分级拍板与跨章去重。各阶段实现细节与历史门禁分别以 [T00](delivery/BE-ISS083-T00.md)、[T01](delivery/BE-ISS083-T01.md)、[T02](delivery/BE-ISS083-T02.md) 交付说明为准。

PR-3 任务卡 [BE-ISS083-T03](tasks/ISS083-SYSTEM-CONVERGENCE.md#be-iss083-t03) 已推进至 in-review：分支 `feat/iss-083-pr3-state-machine-ssot-and-redline-board` 基于 `origin/main`（`6098b1c`），PR #80 open/in-review；收口 PR-0/PR-1/PR-2 遗留 8 处尾项，落地 `require_parse_confirmed` 统一状态机守卫、整卷 `technical_volume` 循环记录与 `generated_unchecked`、矩阵 `routing_state`/`effective_response_type` SSOT、`sla_slots` 节级记忆化、评分行三分流与废标项五类 triage、三栏红线台，并退役质量 8 条用户面。最终封板补丁追加清零 Devin Review 8 项缺陷：分句级证书持有人、红线台接管任务级警示与人工消警、统一企业资料视图/放行身份、约束缺口循环状态、重生成问题重定位、普通警告放行键兼容、非技术评分行统一排除、评分行分部/响应模式透传。门禁实录：`test_iss083_*.py` 154 passed / 0 failed，受影响后端套件 302 passed / 0 failed，前端 813/813 与 lint，Playwright 56 passed / 1 skipped（目标 `iss064-workflow-qc.spec.ts` 7/7），OpenAPI `--check`、`smoke_t06.py`、治理检查、治理测试、`git diff --check` 全部通过；详见 [PR-3 验证记录](testing/iss083-pr3-state-machine-ssot-redline-board-2026-12-21.md)。最高保持 in-review，不建议 PM 标 done；全部合入 main 后统一发版 `.17`。
## ISSUE-082 承诺账本提纯、整句标题根治与核验蒸馏精准化（2026-12-16，in-review）

[ISSUE-082](../issues/ISSUE-082.md) 已登记，任务卡 [BE-ISS082-T01](tasks/ISS082-WRITING-FOCUS-TOC-CLEAN-LEDGER-PRECISION.md#be-iss082-t01) 为 in-review；分支 `feat/iss-082-writing-focus-toc-clean-and-ledger-precision` 基于 `origin/main`（`fddaa03`）。本阶段收口四川农商生产运行标真实验收暴露的共性缺陷：承诺账本量化门禁与叶子节归属、留空指标 missing_evidence、机器键屏蔽与行业指南按节切片、tech_route 限定注入、整句式伪标题降级与同级连续重排、非技术废标过滤、`工单`/`调度` 误报清零、覆盖视图 pending_review 回填、跨分块拒收记忆与合并元数据死锁修复；三笔实现提交与本地验证已完成；待 PR CI 与人工复核，最高保持 in-review，不建议 PM 标 done。

## ISSUE-081 写作引擎、导出修复与全局去硬适配（2026-12-14，in-review）

[ISSUE-081](../issues/ISSUE-081.md) 已登记，任务卡 [BE-ISS081-T01](tasks/ISS081-WRITING-ENGINE-EXPORT-DE-HARDCODE.md#be-iss081-t01) 为 in-review；分支 `feat/iss-081-writing-engine-export-and-de-hardcode` 基于 PR #73 合入后的 `origin/main`（`b0873dd`）。本阶段收口写作 Prompt 的 other_outline 与承诺账本接线、结构表/占位符边界、动态章号、Word 星号/串号/超长标题导出缺陷、假人名通用形态检测、空洞开场白泛化、核验误报与 PR #73 遗留覆盖缺陷；三笔实现提交与本地验证已完成；待 PR CI 与人工复核。


## ISSUE-080 解析单轨化、废标真闭环与写前承诺对照表（2026-12-14，in-review）

[ISSUE-080](../issues/ISSUE-080.md) 已完成本地实现、PR #73 创建与本轮 Devin Review 4 项 P0 封板修复，最高仍保持 in-review：分支 `feat/iss-080-parse-unification-commitment-ledger` 基于 `origin/main`（`b2aa86b`），任务卡 [BE-ISS080-T01](tasks/ISS080-PARSE-UNIFICATION-COMMITMENT-LEDGER.md#be-iss080-t01) 为 in-review。三笔实现提交已完成解析去硬适配与评分单轨仲裁、`supersede` 挂载解耦、废标项 L0/L1 全卷真闭环，以及后台自动冻结写前承诺对照表；封板修复进一步保证 Prompt 读取 live `commitment_ledger`、新版重解析不复用 rejected/superseded 旧行、废标红线按主体 + 动作 + 英文指标/型号 + 量化门槛做实质覆盖判定、写后蒸馏必须先核验正文兑现冻结值再投影 `comply`/`exceed`。门禁实录：418 项定向回归 0 failed，`smoke_t06.py`、OpenAPI `--check`、治理检查、12 项治理测试与 `git diff --check` 全部 exit 0。写作 Prompt 改写、`other_outline` 接线、假人名形态合并、`text_humanizer` 与 Word 导出修复仍明确留到 ISSUE-081；未覆盖真实 RAGFlow、真实内网模型、生产 MySQL 或生产重部署，不建议 PM 标 done。



## ISSUE-079 解析净化、去 AI 味写作架构升级与导出质检加固（2026-12-11，in-review）

[ISSUE-079](../issues/ISSUE-079.md) 已完成本地实现与门禁验证并保持 in-review：基于 `327728a` 真机验收快照完成四项只读溯源，结论见 [验证记录](testing/iss079-writing-quality-deai-sanitization-2026-12-11.md)。任务卡 [BE-ISS079-T01](tasks/ISS079-WRITING-QUALITY-DEAI-SANITIZATION.md#be-iss079-t01) 已落地三笔功能提交（解析净化/客观项过滤/外单位防穿透；写作引擎升级；Word 导出清星号与核验器纠偏），并在封板轮清零 Devin Review 5 个真实 Bug：目录行不再触发格式样表区、样表区改为逐页精确字符区间、混合技术/程序条款不被误吞、真实合规承诺不被 humanizer 删除、主观人员评分项不被客观项误杀；同步新增轻量假人名/无佐证年份战绩核验 warning。门禁实录：ISS076～079/digest 定向套件 255 passed，清洗/评分/写作/核验/导出受影响套件 144 passed / 8 skipped，`smoke_t06.py`、OpenAPI、治理检查、治理测试通过。最高仅 in-review，不建议 PM 标 done；未覆盖真实全量重生成与生产重部署。



## ISSUE-077 抽取韧性、跨形态通用评分解析与重解析状态一致性（2026-12-09，in-review）

[ISSUE-077](../issues/ISSUE-077.md) 已完成本地实现与验证并保持 in-review：PR #70 未合并，包含两笔原始根治提交与两笔封板提交。已清零首轮 4 个 Review Bug，并在最后精准封板中修复 backend CI 两条旧测试夹具、混排标题偏移截空、评分表跨页续评漏抽、`分值为/本项为/计N分` 漏认，同时复核技术标降质人工确认实通。任务卡 [BE-ISS077-T01](tasks/ISS077-EXTRACT-RESILIENCE-GENERIC-SCORING.md#be-iss077-t01) 与 [BE-ISS077-T02](tasks/ISS077-EXTRACT-RESILIENCE-GENERIC-SCORING.md#be-iss077-t02) 最高均为 in-review，不建议 PM 标 done。门禁实录见 [验证记录](testing/iss077-extract-resilience-generic-scoring-2026-12-09.md)；未执行真实招标文件与真实内网模型验证。

## ISSUE-072 main 764f8f1 三机内网应用机 Docker 部署（2026-12-04，in-review）

[ISSUE-072](../issues/ISSUE-072.md) 已完成真实部署运维验证：应用机 `192.168.35.17` 当前运行 `icg-app:764f8f1`，Alembic 已升至 `0015_project_hotpath_indexes`，`/health` 为 production/mysql/persistent=true/single_process=true/healthy=true，前端资产、MySQL 探活、RAGFlow 已保存配置连通和 LibreOffice 中文转换探针通过。旧容器 `icg-app-pre-764f8f1-20261204080451` 与旧镜像 `icg-app:b5debf2` 保留回滚；3 个旧容器 blob 文件已迁入 `/var/lib/icg/blobs` 并挂入新容器。任务卡 [OPS-M0-T05](tasks/OPS-M0.md#ops-m0-t05) 最高仅 in-review，建议 PM 复核后标 done；本轮不是 QA/PD 全业务验收，未覆盖登录后完整主链路、知识库检索召回或真实模型生成。

2026-12-07 追加运行态收口：已清理 4 个临时排查文件，并把上线后漂移固化进 `deploy/`——RAGFlow rc2 `--ingestors=3` Compose 覆盖、前端标准压缩构建的 `NODE_OPTIONS=--max-old-space-size=4096`、存量知识库 `parser_config` 一次性同步指引、标准镜像重建和禁止继续叠加补丁镜像纪律。该追加只更新仓库配置与运维文档，不重新部署生产应用或 RAGFlow；OPS-M0-T05 继续保持 in-review。

2026-12-07 PR #67 手册修正：已按 Devin Review 补齐首次启用宿主 blob 挂载迁移、禁止直接重启未挂载旧容器的回滚边界，以及独立容器一次性交接 Compose 的流程；这是纯文档修正，未重新执行生产迁移、回滚或 Compose 交接。

## ISSUE-075 摄入参数快照漂移与抽取模型超时根治（2026-12-06，in-review）

[ISSUE-075](../issues/ISSUE-075.md) 已登记：RAGFlow rc2 的 pipeline 画布、数据集 parser_config、文档 parser_config 是三份配置，导致只升级 pipeline 后新上传文档仍调用旧抽取模型。任务卡 [BE-ISS075-T01](tasks/ISS075-PARSER-SNAPSHOT-EXTRACT-MODEL.md#be-iss075-t01) 为 in-review：代码已修复重绑定时的数据集/文档快照回写，42 项定向回归通过；生产摄入抽取模型按用户决定切到 `qwen3:30b-a3b-instruct-2507-q4_K_M`，5 个数据集快照已核验一致。合成 DOCX 真机验证 14 chunks、`process_duration=37.67s`、wall 42.56s，对照 qwen3:8b 244s 且抽取为空；两轮样本 keywords 非空但 metadata 为空，真实 10MB/5～10 文件仍未实测，不得虚标达标。代码修复已发布：`icg-app` 运行 `icg-app:d528ad0`，`/health` 与 `/` 均为 200，回滚容器 `icg-app-pre-d528ad0-20261206160147` 保留。 后续用户实测发现上传大文件期间列表无占位反馈，已追加 [FE-ISS075-T02](tasks/ISS075-PARSER-SNAPSHOT-EXTRACT-MODEL.md#fe-iss075-t02)：本地“上传中”占位行已实现，前端 800/800 与生产构建通过，提交 `210af01`；前端补丁镜像已发布为 `icg-app:210af01`，健康检查通过。

## ISSUE-074 历史标书 Word 原生快速解析与摄入并发（2026-12-04，in-review）

[ISSUE-074](../issues/ISSUE-074.md) 已登记并热修上线：用户确认 `.doc/.docx` 不再先转 PDF，链路固定为“原始 Word → 历史标书脱敏/预处理 → 原生 Word 上传 RAGFlow”。任务卡 [BE-ISS074-T01](tasks/ISS074-NATIVE-WORD-FASTPARSE.md#be-iss074-t01) 为 in-review：`icg-app:word-native`（源提交 `ada6bc7`）已在 192.168.35.17 运行，健康检查与前端入口通过；RAGFlow 已运行 3 个 ingestor，用户授权删除的旧 PDF 解析任务已终止并清理。生产合成小 DOCX 证明原生 DOCX MIME、脱敏前置与 pipeline 完成链路生效；但真实 10MB/5～10 文件总吞吐未实测，且小文件 pipeline 仍耗时 112.42s，后续 LLM 抽取/embedding 不得被虚假宣称已提速。

## ISSUE-073 RAGFlow rc2 摄入流程重绑定兼容热修（2026-12-04，in-review）

[ISSUE-073](../issues/ISSUE-073.md) 已登记：知识库上传慢的同时持续出现“数据集重新绑定摄入流程失败：RagflowHttpError”。真实 RAGFlow `v1.0.0-rc2` 取证显示，5 个公司知识库数据集的 `pipeline_id` 已在 RAGFlow 元数据库正确落库，上传文档也携带正确 `pipeline_id`；误报来源是应用额外调用 rc2 不存在的 `POST /documents/apply-parser-config` 批量接口。任务卡 [BE-ISS073-T01](tasks/ISS073-RAGFLOW-RC2-REBIND.md#be-iss073-t01) 已推进到 in-review：补丁已以 `icg-app:be24129` 发布到 192.168.35.17，5 个公司知识库数据集重新 ensure 后 warning 数为 0。当时的上传文档仍在 DeepDOC 解析中，解析性能不属于本卡完成范围；该文档后来在 ISSUE-074 中按用户授权强制终止并删除。

## PR #68 封板补充（2026-12-07，in-review）

ISSUE-073/074/075 仍保持 in-review。已按 Devin Review 补齐：历史 `.doc` 脱敏 Fail-Closed、显式部署存量 parser_config 快照核验/回填、重建存量 DOCX 预检，以及上传占位受控分页。真实 10MB/5～10 文件吞吐与 metadata 为空限制仍未消除。

## PR #68 最终收口补充（2026-12-07，in-review）

修复 Devin Review 最后两项确定性缺陷：历史 `.doc` 转换件按 ZIP-DOCX 真实字节格式重建；重建流程读取失败时保留旧绑定并清理未启用孤儿新库。

## ISSUE-071 熔断事件 SSE 白名单与前端失败态重试闭环（2026-12-04，in-review）

[ISSUE-071](../issues/ISSUE-071.md) 已登记并开工：真机项目目录/正文生成失败根因分析实证——主因为内网 Ollama 模型服务硬故障（三阶段同一 RemoteProtocolError 签名，现场探测端点持续 Empty reply），放大缺陷为 `volume.circuit_open` 未登记 SSE 白名单致 `format_section_sse` raise 流 500、用户看不到诚实失败原因与重试引导。任务卡 [BE-ISS071-T01](tasks/ISS071-CIRCUIT-SSE-RETRY.md#be-iss071-t01)、[FE-ISS071-T02](tasks/ISS071-CIRCUIT-SSE-RETRY.md#fe-iss071-t02) 均为 in-review：后端白名单补登+全量盘点对齐+4 项回归（红绿实证），前端 circuit_open 终结加载态/失败路径回读重试闭环+3 项单测（目录失败态核验既有实现已完整）。门禁：后端定向除存量 test_generation_session 陈旧失败（stash 实证与本分支无关）外全绿，前端 798/798+tsc+build 全绿。分支 feat/iss-071-circuit-open-sse-retry，未合并未发布；最高仅 in-review，严禁擅自标 done 或 closed。

## ISSUE-069 重庆中烟主链路生成稿缺陷合并治理（2026-12-04，已收口）

[ISSUE-069](../issues/ISSUE-069.md) 已按用户/PM 合后收口指示关闭：范围为解析层评分表/业务系统回收、条件驻场整条级豁免、蓝图/记忆机器记号与回声封死、矩阵停自动填充+跨章一致性/条款号错配收口，以及四轮 Devin Review 缺陷修复（双分册死锁/共享响应判定/评分合并元数据/digest 豁免过滤/sanitizer 误删/跨页豁免、跨章边界/manual 刷新/合并严格化/星号实质匹配、待补小节诚实回填/R28 实质匹配与片段级负偏离/结构边界收窄、R28 时限 action 分桶与否定保护/目录标题行透传）。PR #65 已合入 main（merge commit `bb91903`）；任务卡 [BE-ISS069-T01](tasks/ISS069-CQ-MAINCHAIN-FIXES.md#be-iss069-t01)、[BE-ISS069-T02](tasks/ISS069-CQ-MAINCHAIN-FIXES.md#be-iss069-t02)、[BE-ISS069-T03](tasks/ISS069-CQ-MAINCHAIN-FIXES.md#be-iss069-t03)、[BE-ISS069-T04](tasks/ISS069-CQ-MAINCHAIN-FIXES.md#be-iss069-t04) 均为 done，Issue closed；未发布。

- 验证：终板定向门禁 66 passed / 0 failed；合并聚焦测试 162 项 0 failed；OpenAPI 零漂移；治理检查通过，见 [验证记录](testing/iss069-cq-mainchain-fixes-2026-12-04.md)。
- 契约演进：矩阵响应真源改为本标已生成正文单向提炼（SSOT）；生成后逐行回填 row.response 机制（含关键条款等价改述识别）登记为后续开放项；ISSUE-070（二级子标题）占位另立，保持 new。

## ISSUE-068 整卷贯通写作、RAG 消费重构、事实表预填与 Word/格式根治（2026-12-03，已收口）

[ISSUE-068](../issues/ISSUE-068.md) 已按用户/PM 合后收口指示关闭：范围为格式根治与双份封堵、编辑台 `<br>` 往返、事实表预填与技术栈核验、RAG 消费契约、全书蓝图与顺序滚动写作。PR #64 已合入 main（merge commit `ed7dcd3`）；任务卡 [BE-ISS068-T01](tasks/ISS068-VOLUME-COHERENCE-RAG-DOCX.md#be-iss068-t01)、[FE-ISS068-T02](tasks/ISS068-VOLUME-COHERENCE-RAG-DOCX.md#fe-iss068-t02)、[BE-ISS068-T03](tasks/ISS068-VOLUME-COHERENCE-RAG-DOCX.md#be-iss068-t03)、[BE-ISS068-T05](tasks/ISS068-VOLUME-COHERENCE-RAG-DOCX.md#be-iss068-t05)、[BE-ISS068-T04](tasks/ISS068-VOLUME-COHERENCE-RAG-DOCX.md#be-iss068-t04) 均为 done，Issue closed；未发布。

PR #63（ISSUE-067）已合入 main（merge commit `a46128d`），本 Issue 分支 `feat/iss-068-volume-coherence-rag-docx` 基于该 main。严禁触碰或提交 `.audit/`，严禁裸 `git add -A`，不得提交工作区未跟踪文件 `nul` / `probe_state.json`。

## ISSUE-066 导出清洗回归、事实防伪造红线与编辑台 Word 纸张升级（2026-11-30，当前焦点）

[ISSUE-066](../issues/ISSUE-066.md) 已登记为 in-review，范围为 PR #61 真机导出样本暴露的编号污染、断表合并、单节双份拼接根治，全局事实表防伪造红线，materials 工具简介引用边界收紧，日志留存/假人名/疑似伪造合同编号质检增强，以及 PaperEditor Word A4 纸张样式升级。任务为 [BE-ISS066-T01](tasks/ISS066-SANITIZER-WORD-EDITOR-FACT-GUARD.md#be-iss066-t01)、[BE-ISS066-T02](tasks/ISS066-SANITIZER-WORD-EDITOR-FACT-GUARD.md#be-iss066-t02) 与 [FE-ISS066-T03](tasks/ISS066-SANITIZER-WORD-EDITOR-FACT-GUARD.md#fe-iss066-t03)，当前均为 in-review；完成后最高 only in-review，严禁自行标 done 或 closed。

PR #61 已合入 main（merge commit `7895b89c5d8eda0bc7a6c5bd7f1751f6b6533c2f`），本 Issue 分支 `feat/iss-066-sanitizer-word-editor-and-fact-guard` 基于该 main 创建，关联 [PR #62](https://github.com/Faith-Neil/if-children-have-been-grown/pull/62)（已创建未合并）。严禁触碰或提交 `.audit/`，严禁裸 `git add -A`，不得提交工作区未跟踪文件 `nul` / `probe_state.json`。

## ISSUE-065 写作质量与 DOCX 导出清洗（2026-11-30，当前焦点）

[ISSUE-065](../issues/ISSUE-065.md) 已登记并开工：范围为技术卷正文后处理与 DOCX 导出确定性清洗、上游条款清洗与质检口径修补、Volume Writing Ledger 跨章口径一致、千问 30B 企业级服务方案 Prompt 升级，以及质量 8 条新检出规则与离线实样本回归。任务卡为 [BE-ISS065-T01](tasks/ISS065-WRITING-QUALITY-DOCX-POLISH.md#be-iss065-t01)～[BE-ISS065-T05](tasks/ISS065-WRITING-QUALITY-DOCX-POLISH.md#be-iss065-t05)，当前均为 in-review；完成后最高仅 in-review，严禁擅自标 done 或 closed。

PR #60 已合入 main（merge commit `9e8d440455e3dc96904372e51b9e6216f155ae11`），ISSUE-065 分支 `feat/iss-065-writing-quality-and-docx-polish` 基于该 main。关联 [PR #61](https://github.com/Faith-Neil/if-children-have-been-grown/pull/61)（已创建未合并）；本轮验证以单元测试、集成测试与已有真实文本样本离线回归为主，不等待 30B 重跑整卷，不触碰或提交 `.audit/`。

## 写标主流程、动态质检、写作助手与 RAGFlow 调优（2026-11-30，当前焦点）

[ISSUE-064](../issues/ISSUE-064.md) 已登记为 in-review：范围为写标主流程重构、覆盖视图动态质检、写作助手逐节落库融合与 RAGFlow 检索调优，任务卡为 [BE-ISS064-T01](tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#be-iss064-t01)～[QA-ISS064-T08](tasks/ISS064-WORKFLOW-QC-RAG-WRITING.md#qa-iss064-t08)，全部最高仅 in-review。关联 [PR #60](https://github.com/Faith-Neil/if-children-have-been-grown/pull/60) 已合入 main（`9e8d440`），分支为 `feat/iss-064-workflow-qc-rag-writing`。交付文档、QA 签署、PD 产品验收与人类 PM 核准未完成前，严禁标 done 或 closed。

PR #59 已合入 main（merge commit `4bf1a568dc9b32ead7ed0673225a50ab0c527204`），main 从 `aaad478` 快进到 `4bf1a56`；其覆盖 ISSUE-062 的 SLA/附件兼容热修、ISSUE-063 的预发布热修，以及 ISSUE-061 密码修改审计分类后续修复。合入事实不改变 ISSUE-061/062/063 及相关热修卡的 in-review 状态。

PR #60 合入不改变 ISSUE-064 的 in-review 状态。QA-ISS064-T08 已登记前后端单测、Playwright 主流程、`export_openapi.py --check`、tsc、build、治理检查、8710 重启真机验证与 RAGFlow 优化前后对比报告，并如实记录失败、跳过和受限项。

[ISSUE-056](../issues/ISSUE-056.md) 已按用户验收收口：PR #53 已合入 main（3280708），四张后台收口任务卡 done，Issue closed；未发布。

[ISSUE-057](../issues/ISSUE-057.md) 已按用户验收收口：PR #54 已合入 main（e978638），四张 FE-UX 任务卡 done，Issue closed；未发布。全量前端单测的既有失败已在 PR #54 如实记录，不冒充通过。

[ISSUE-058](../issues/ISSUE-058.md) 已按用户验收收口：PR #55 已合入 main（03df316），四张 FE-UX-STREAMING 任务卡 done，Issue closed；未发布。前端全量单测 647 passed / 14 failed 为既有陈旧契约失败，已在 PR #55 如实记录，未冒充通过。

## 招标条款清洗与强制模型目录（2026-11-28，当前焦点）

[ISSUE-060](../issues/ISSUE-060.md) 已按用户验收收口：PR #57 已合入 main（`72cc309`），TV-M0-T31～T33 均为 done，Issue closed；未发布。重庆中烟实证为 161 条输入 → 115 technical / 29 non_technical / 17 fragment_filtered / 35 completed；真实 `qwen3:30b-a3b-instruct-2507-q4_K_M` 生成模型目录，114/114 digest 编号挂载，无 9 条截断、无「其他服务承诺」兜底。确定性 validation 仍如实暴露行级覆盖/标题启发式警告，验证局限见 [ISSUE-060 重庆中烟真实环境验证](testing/2026-11-28-iss060-cq-real-validation.md)。真实 MySQL 端口 3407 只读实证，`.audit/` 真实客户材料未入库。

## 终审 SLA 兼容热修（2026-11-29，当前焦点）

[ISSUE-062](../issues/ISSUE-062.md) 处于 in-review：`fix/pre-release-hotfix` 已修复历史 `sla_template` 与附件记录缺字段导致列表接口 500 的问题，PR #59 已合入 main（merge commit `4bf1a568dc9b32ead7ed0673225a50ab0c527204`）。8710 已用真实 MySQL 3407 重启，`alpha-manager` 在真实 `sla-hot` 未删除时实测 SLA 列表 200，在真实 `att-hot` 未删除时实测 `zz-order` 附件列表 200；确认四条 ID 均为 MySQL 热路径测试合成残留并补测试清理后，已按用户授权删除 `sla-hot / zz-order / aa-order / att-hot` 并复验资料库干净返回 200。验证见 [ISSUE-062 验证登记](testing/2026-11-29-iss062-sla-template-compat.md)。任务与 Issue 仍保持 in-review，未发布，不标 done/closed。

## 上线前前端体验与收官（2026-11-28，当前焦点）

[ISSUE-061](../issues/ISSUE-061.md) 处于 in-review：PR #58 已合入 main（`aaad478`），密码修改审计分类后续修复随 PR #59 已合入 main（`4bf1a56`），覆盖视图已重构为导出前质检台，编辑台工具栏、PR #52～#56 遗留前端缺陷、main 基线测试与 Devin Review 收尾问题已按任务卡修复。FE-UX-COVERAGE-QC-DOCK、FE-UX-EXPORT-QC-LOOP、FE-UX-EDITOR-TOOLBAR-FIX、FE-UX-LEGACY-BUG-CLEARANCE、FE-UX-RELEASE-QUALITY-GATE 五张卡均保持 in-review，不擅自标 done。本地真实 MySQL 端口为 3407；`.audit/` 真实客户导出文件严禁入库，Git 暂存必须逐文件执行。

## P0 安全/导出/配置/部署止血（2026-11-27，当前焦点）

[ISSUE-059](../issues/ISSUE-059.md) 已按用户（人类 PM）验收收口：PR #56 已合入 main（f18708c），四张 P0-HOTFIX 任务卡 done，Issue closed；未发布。范围覆盖平台模型安全红线与审计授权、保存导出阻断、平台配置知识库与部署安全默认。验证登记见 [iss-059-p0-hotfix-verification](testing/iss-059-p0-hotfix-verification.md)：开发自测与聚焦回归通过；真实 RAGFlow/真实模型/真实浏览器/真实容器编排未验证，QA/PD 独立签署未执行，按 PM 明确指示作为例外收口，局限不消除。

## 全站性能根治、隔离与部署底座（2026-11-26）

[ISSUE-055](../issues/ISSUE-055.md) 已登记并开工：BE-PERF-HOTPATH-MYSQL、BE-PROJECT-LIST-PAGING、AI-TENDER-ISOLATION-DOC、OPS-M0-T04 均为 in-review。本轮必须先采集真实 MySQL 改前基线，再实施会话/仓储/索引、项目列表分页排序、招标检索隔离、四库 `.doc` 转换与三机部署底座；不引入 Redis，不合并 PR，不标 done。

## 技术服务方案精简主路径（2026-11-20）

[ISSUE-053](../issues/ISSUE-053.md) / TV-M0-T17 为 in-review：读标出三张清单（技术需求 / 评分规则 / 废标），模型一次拟目录并挂要点，正文提示带评分标准与全部废标清单，两库都检索。只用假模型验证；覆盖视图（B）与写作助手（C）待设计确认。不标 done。

TV-M0-T20 为 in-review：登录角色只认平台管理员、公司管理员、普通用户，旧角色名只在归一化入口兼容；只读只看项目角色 `readonly`，`/api/v1` 项目写接口逐个核查项目只读成员均被后端拒绝；演示账号改三角色命名。只用合成数据与模型替身验证。

TV-M0-T21 为 in-review：按节修改候选写入前查数字，找不到依据的承诺数字须人工勾选已核对才能写入；自由提问按小节分会话，续问不跨小节。只用模型替身验证。

## 技术卷全链路质量升级（2026-11-25）

[ISSUE-054](../issues/ISSUE-054.md) 已由 PM 复核签收并关闭：TV-M0-T22～T30 全部 done。最终 T29/T30 复核显示，导出层单项目硬编码已移除并改为 Global Fact Sheet + Verifier 动态校验；`.audit/final-round-t30/` 偏离表 49/49 唯一条款、通用兜底清零、0 负偏离、0 串标，兜底池 3 条按 2 章并发提炼全部通过，新鲜导出 13.548 秒、缓存复导 3.898 秒。

## ISSUE-061 上线前前端收官（2026-11-28）

[ISSUE-061](../issues/ISSUE-061.md) 与 FE-UX-COVERAGE-QC-DOCK～FE-UX-RELEASE-QUALITY-GATE 五卡已进入 in-review。覆盖视图改为导出前质检台；编辑台工具栏、窄屏助手、导出阻断引导、项目列表、审计检索、后台设置与 RAGFlow 密钥遗留问题已修复。前端类型检查、生产构建、全量单测、受影响后端测试、OpenAPI 契约与 4 条 Playwright 关键巡检通过，证据见 [验证登记](testing/2026-11-28-iss061-final-ux-verification.md)。PR #58 已合入 main（`aaad478`），密码修改审计分类后续修复随 PR #59 已合入 main（`4bf1a56`），Issue 与五卡仍按用户要求保持 in-review，未发布；真实客户项目仍需现场复核，不声称完整两卷导出已上线。

## 公司开通与账号归属（2026-11-09）

[ISSUE-052](../issues/ISSUE-052.md) / ADMIN-PROVISION-T01～T04 均为 in-review：平台管理员可 `POST /api/v1/companies` 开通公司并建首个管理员；顶栏隐藏公司名；`/admin/companies/:id` 管人；项目与双库 `${company_id}::` 隔离有回归测试。浏览器与真实 MySQL/RAGFlow 未跑。不标 done。不合并 PR #8。

## 历史标书 Recall@5 / MRR@10 大盘（2026-11-06）

[ISSUE-050](../issues/ISSUE-050.md) / [AI-HISTORY-BID-RAG-EVAL](tasks/AI-M0.md#ai-history-bid-rag-eval) in-review：五份脱敏金标经 `history_bid` 真机评测，5/5 解析成功；报告 [rag-eval-history-bid-v1.md](testing/rag-eval-history-bid-v1.md)。0.45/0.3 召回高、负例误召 0.8；0.45/0.5 负例误召 0、同义召回下降。不改默认阈值，不标 done。

## 历史标书解析四类优化与真实验收（2026-11-06）

[ISSUE-050](../issues/ISSUE-050.md) / [AI-HISTORY-BID-PARSE-OPT](tasks/AI-M0.md#ai-history-bid-parse-opt) 已 in-review：标题规则、部署后关问法、试查前 refresh_status；金标脱敏 docx；真机四测 4 passed。假 RAGFlow 不算验收。不标 done。设计补充见 [历史标书与资料库解析设计](superpowers/specs/2026-11-05-history-bid-ingestion-design.md) 文末。

## 历史标书与资料库解析设计（2026-11-05）

[ISSUE-050](../issues/ISSUE-050.md) 记下已确认的解析设计，说明在 [历史标书与资料库解析设计](superpowers/specs/2026-11-05-history-bid-ingestion-design.md)。方案是主规格，对话里的决定只作补充。后续实现与真机验收见上节。

维护日期原为 2026-10-30 的下文仍是当时的看板叙述。分支 `feat/opencode-ICG` 位于 tip `4985a9d`（相对 `main` 超前 71 个提交）；Wave 11 在分支 `feat/wave-11-main-path` 开发，经 [PR #6](https://github.com/Faith-Neil/if-children-have-been-grown/pull/6) 并回；初次接手从 `main` 的 `ce064f6` 开始维护；main/xqr分支情况保留2026-10-09核对快照。已补齐 WP-1 独立交付文档（D-696），对齐 RoleMode 枚举，登记整改后结构债务收敛 ISSUE-038（D-697），完成 DOC-SYNC-1（D-698）与 DOC-SYNC-1.1（D-699）活文档实树校准。完成 CI 工作流触发分支修复（D-721）、已签等 PM 清单汇总（D-722）与关演示主链路冒烟留证（D-723）、大模型与 RAGFlow 弹窗配置及实测（D-724/D-725）、规则最小可递交集与分册定稿闸门端到端闭环（D-726/D-727）、以及 2026-10-26 规划未落地债审计与看板状态校准（D-728/D-729）。新增 R01/R02/R35 规则扩写落地与 7 大核心规则闭环、MySQL 章节/草稿/检查双向持久化、真实内网 RAGFlow 连通性网络探针证据归档与关演示全业务链路新冒烟留证（D-740/D-741）。Wave 2 批次（D-746～D-753）、Wave 3 批次（D-756～D-763）与 Wave 4 批次（FE-TECH-DEBT-02 App.tsx 瘦身至 394 行、APP-M2-T022 平台管理员脱敏长任务、BE-COMPLIANCE-RULES-P3 P3 规则扩充至 21 项与导出门禁、AI-DYNAMIC-PROMPT-CONTEXT 自适应 Prompt 预算与指纹、INT-APP-SLIM-ROUTING 路由分层与脱敏联调）（D-766～D-775）经 QA 独立终验签署（D-754/D-764/D-776 PASS）与 PD 产品验收（D-755/D-765/D-777 认可），已获人类 PM 正式批准标为 done。当前共 444 项中 96 done、65 in-review、7 in-review、228 planned、41 blocked、7 cancelled、0 ready，2026-10-28 逐行统计）。Wave 9 批次（APP-M2-T027、INT-USER-TRANSFER-RBAC-GLUE、BE-USER-MANAGEMENT-TRANSFER、AI-CHAPTER-AUTO-VALIDATION-GATE）与 Wave 10 核心批次（APP-M2-T028 用户角色分配与账号解锁 D-828/D-829、BE-USER-SECURITY-OPS 用户安全运维服务 D-830/D-831、INT-USER-SECURITY-OPS-GLUE 账号安全契约联调 D-832/D-833、AI-OUTLINE-AUTO-REMEDIATION 质检缺陷自动整改建议与局部智能重写引擎 D-834/D-835）经 QA 独立复测终验（D-836 PASS）与 PD 产品验收（D-837 认可），已获人类 PM 正式批准标为 done。

## 产品启动改为 MySQL（2026-11-04）

[ISSUE-049](../issues/ISSUE-049.md) / OPS-M0-T03 把本机产品入口改成 `Start-Product.ps1`。连不上 MySQL 就退出。公司虚拟机的步骤在 [Docker 部署说明](operations/docker-vm-deployment.md)：MySQL 8 与一个应用容器，应用只绑定环回地址。说明已入库，虚拟机没有执行。RAGFlow 和本地模型不在这套编排里。任务为 in-review，不标 done。

## 三角色与四段主路径（2026-11-04）

[ISSUE-048](../issues/ISSUE-048.md) 把登录角色收成平台管理员、公司管理员、普通用户，项目页签收成概览、招标文件、分析、编辑台、检查与导出、项目设置。响应正文改由知识库检索生成，没有依据不再写成无偏离。项目事实留在分析页和编辑台。项目规则覆盖里的社保月数、本单位人员、服务期和证明材料有效天数会进入检查。废标红线目录仍不可关闭。普通用户可以查看本公司知识库，不能上传或修改。任务 FLOW-3ROLE 为 in-review，不标 done。关演示且要求 MySQL 的全链路本轮没有在真实库上重跑。

## 技术分册开工（2026-11-03；2026-11-05 最短路径修订）

[ISSUE-047](../issues/ISSUE-047.md) 下午拍板见 [最短主路径](decisions/2026-11-05-technical-volume-shortest-path.md)。集成目标仍是 `feat/iss-047-technical-volume-mvp`，不合 main。PR #8 DO NOT MERGE。

- **工单 0（TV-M0-T00）in-review**：招标临时库强制内网嵌入；真 `.doc` 经本机 RAGFlow DeepDOC 解析成功（16 页 / 61 条款）。未通时不得宣称 MVP 可用——本轮解析主路径已冒烟。
- **工单 1（TV-M0-T08）in-review**：上传后自动解析→抽取→拟目录；自动 `parse_confirmed`；去掉抽取确认 / 进矩阵主闸门。
- **工单 2（TV-M0-T09）in-review**：动态 1～4 级目录；删六段/教程六块硬编码；确认目录为生成唯一闸门；矩阵确认不挡。
- **工单 3（TV-M0-T10）in-review**：覆盖视图；去掉整表确认主路径；页签改称。
- **工单 4（TV-M0-T11）in-review**：双库 `icg-history` / `icg-material`；节生成强制检索审计；缺库提示。
- **工单 5（TV-M0-T12）in-review**：质量八条抽检；需核对可见警告；允许导出、不恢复矩阵闸门。
- **工单 6（TV-M0-T13）in-review**：编辑台主路径条与工具栏白名单；目录搜索与节状态；软锁。
- **工单 7（TV-M0-T14）in-review**：写作助手问答写作 / 标书修改；初稿后门控。§15 工单 0～7 均已实现待签，不标 done。
- **ISSUE-051（TV-M0-T15/T16）in-review**：Requirement/ResponseTask 两层；主题目录短标题；覆盖视图五列；去掉事实/冲突主路径；壳层紧凑。需重启 8710 后对旧项目重新解析才能看到新目录结构。
- T01～T07 仍 in-review：其中「矩阵确认闸门 / 六段硬模板」口径已作废，不标 done。

## Wave 11 续与看板整治（2026-10-29～10-30）

- 已交付并 in-review：公司 Word 模板、附件扫描件按页插入与敏感水印、解析质量（置信度与原文不可读）；对话助手流式输出、首选失败转备用模型、停止生成；自由问答与敏感项目本地模型排队；粘贴识别；R33/R38 与拟派人员；公司设置保存；导出命名、招标格式要求覆盖模板、一至八级标题与 Markdown 表格；任务与模型对应表。真实 RAGFlow 上验证了 Gemini 与 GLM，修了两类真实模型的输出问题与 MySQL 模型配置不落库的缺陷。DeepSeek v4 在 RAGFlow 中登记的模型名不对，Jiekou 返回 model not found，需用户在 RAGFlow 改名。
- 看板整治（[ISSUE-045](../issues/ISSUE-045.md) revision 2）：142 张任务卡状态与看板对齐；8 张改 in-review 并补交付；9 张 cancelled（含 T226/T227 二期延后）；剩余工作分为工作包 WP-1～WP-7，编辑台段落键（T161）排第一。去掉资料库与项目页的假默认值，资料库批量确认改为逐条展示关键字段并写核对依据。
- 编辑台段落键、段落锁定、版本对比与回退（T161、T163、T174、T175）、变量节点（T164）已 in-review。变量按当前数据源显示取值或掩码，提交与回退时后台拒绝新写入的失效变量。
- PM 2026-10-30 决定（[一期范围的三项决定](decisions/2026-10-30-phase-one-pm-decisions.md)）：取消 OIDC/Keycloak，内网只用口令登录，首次登录强制改密等仍有效的验收拆为 T260；FE-M6/FE-M7 标二期延后；T139 用 AntV G2。要求尽快完成一期。
- 口令登录补齐（T260，2026-10-31）已 in-review：首次登录与被重置后须先改密（后端拦截），新密码按本公司规则，失败提示不再暴露账号是否存在，锁定 15 分钟自动解锁，停用公司不能登录且会话立即失效，退出即作废令牌。顺带修复：A-01 公司管理页原为写死的示例公司、停用不落库；平台超级管理员网页登录不进去；修改用户资料会解除锁定；账号安全审计在 MySQL 下重启即丢。
- 编辑台问题标注与侧栏联动（T166）、招标解析后台任务与进度订阅（T020）、R19 关联投标冲突（T096）已 in-review。
- **规则编号对齐**（[ISSUE-046](../issues/ISSUE-046.md)，2026-11-02 已关闭）：19 条错位规则已按 [矩阵](decisions/2026-11-02-issue-046-realignment-matrix.md) 重挂 PRD `check_rXX`，旧逻辑在 `EXT-*`；规则单卡 in-review 待 QA 签署。R05/R20/R28 等有 MVP/二期 stub，见 BE-ISSUE-046-RULE-REALIGN 交付诚实缺口。
- 解析后处理前端（T101、T102、T107、T109、T110）已 in-review：文件类型与版本链、补遗差异、条目合并拆分、冲突并列取值与理由必填；真实 RAGFlow、pytest、tsc、e2e 本机均未运行，以 CI 为准。
- 章节循环异常中断与重试（T136）、挂证据候选三路显示（T118）已 in-review：循环异常记为“异常中断”，正文与既有问题不动，进度页可重试；条款候选按资料库规则匹配、知识库片段、历史标书三路返回，片段与历史不可挂接。真实模型故障、真实 RAGFlow 未验证，pytest、tsc、e2e 本机均未运行，以 CI 为准。
- 人工队列单段编辑（T134）、服务承诺“需复核”传播与判定汇总（T122）已 in-review：队列内只改写问题所在一段并留痕，矩阵页显示复核原因与引用章节；T119 仍 in-review（缺故障等级/服务时段三方值），T120 导出、T211～T213 未动。pytest、tsc、e2e 本机均未运行，以 CI 为准；openapi 需同步（新增 editHumanIssueParagraph、getSlaPropagation）。
- 项目状态、倒计时与设置（T097～T100）已 in-review：递交/开标/结果/取消流转与取消后只读、倒计时≤3天标红、基本信息“已人工修改”、合作方缺协议标记、拟派人员占用提示、规则覆盖/分册格式/完整值类别保存读回。规则覆盖中的社保月数、本单位人员、服务期和证明材料有效天数已进入检查；分册格式（除递交文件名）和完整值类别仍只保存；后端用例、tsc、e2e 本机未运行，以 CI 为准。
- 看板 455 项：96 done、189 in-review、32 in-review、64 planned、74 cancelled。

## 看板重定与真实招标文件校准（2026-10-28）

- 看板按代码实况重定（[ISSUE-045](../issues/ISSUE-045.md)）：451 项中 96 done、109 in-review、48 in-review、143 planned、0 blocked、55 cancelled。已实现的 31 条规则检查与 8 张页面卡改 in-review，部分实现的 46 卡改 in-review，旧前端轨道 41 卡与示例外壳 7 卡 cancelled（superseded-by-APP-M2）。能力实况与缺口表见 [任务看板](TASK_BOARD.md) 顶部。
- 按用户提供的真实招标文件（贵阳银行基础软件平台维保，76 页）校准条款抽取：PDF 展平的前附表与评分表按行重组（评分项带分值、前附表进事实），段内“（1）…（8）”资格条件逐条拆开，“将被否决/视为无效投标/做废标处理”判为实质性条款，最高限价与预算分开记。版式样本 `tests/backend/fixtures/tender_guiyang_2025_excerpt.txt`，5 项测试。

## Wave 12 续：去掉演示环境、知识库进入业务页面（2026-10-28）

- 按用户决定去掉演示环境：免密演示登录、三角色兼容、演示横幅与示例数据回填全部删除；生产模式（`ICG_ENV=production`）拒绝合成种子账号、不加载种子数据，管理员初始密码只能由部署方设定。之后的测试一律走正式账号密码登录。
- 发现并修复生产缺陷：资料库表单的“财务审计/业绩案例/通用模板”类别后端不认，保存即 422；方案片段在页面上无法新建与发布；招标条款每一行都成为一条条款。
- 知识库进入日常页面：资料逐条入库状态、证书附件识别生成待核验资料、片段发布与真实同步、写作输入里的知识库候选。检索默认参数按真实评测改为阈值 0.45、关键词权重 0.3。
- 仍缺：招标扫描件/.doc/.xls 解析（拟用 RAGFlow DeepDOC）、ICG 流程模式检索对比、前端 28 个从未执行的测试（ISSUE-044）。自测见 [Wave 12 续](testing/2026-10-28-wave-12b-verification.md)。产品完备度粗估约 58%。

## Wave 12 持久化与知识库（2026-10-28）

- 业务状态写入 MySQL（[ISSUE-041](../issues/ISSUE-041.md) / BE-WORKFLOW-DURABILITY，in-review）：项目工作流全部键、账号、资料库、SLA 模板、作业、合作方、RAGFlow 配置、企业设置、字典、方案片段、知识库索引存入通用条目表 `demo_state_entry`，每条目乐观锁；沙箱 MySQL 8.4.13 上 `-m mysql` 40 passed。文件原件仍存在 JSON 字段，未改对象存储。
- 公司知识库（[ISSUE-043](../issues/ISSUE-043.md) / AI-KB-RAG-PIPELINE，in-review）：此前生产写作从未检索公司资料、片段“同步成功”是伪造的；现在只有已确认未过期资料与已发布片段入库，改版/撤销/过期自动删除旧文档，检索只认索引内当前文档并实时复核，命中以 [片:id] 作为候选、不自动成为 [证]。
- 未完成：真实 RAGFlow 上的检索质量评测（AI-KB-RAG-EVAL，in-review），用户侧隧道当前不可达；默认阈值与权重尚未经实测确定。生产嵌入模型须换内网模型并重建数据集。
- 自测见 [Wave 12 开发自测](testing/2026-10-28-wave-12-verification.md)。产品完备度粗估由约 40%～45% 升至约 50%，仍非 MVP 可上线。

## Wave 11 主路径补环（2026-10-28）

- 已交付并 in-review：人工处理队列（APP-M2-T133，替换最后一个主导航占位页）、分册交叉复核与定稿门禁（APP-M2-T144）、星号/废标兜底扫描与疑似遗漏（APP-M2-T111）、整改引擎不编造（AI-REMEDIATION-NO-FABRICATION）、新聚合 MySQL 持久化（BE-WORKFLOW-STATE-PERSIST）。交付见各卡 `docs/delivery/`，验证见 [Wave 11 验证](testing/2026-10-28-wave-11-verification.md)。
- `UNIMPLEMENTED_RULES` 移除“交叉复核和完整分册定稿”，余 4 组；递交版仍可能被 `RULES_INCOMPLETE` / `CHECK_BLOCKER_EXISTS` 拦截，不宣称可递交。
- 新发现：[ISSUE-039](../issues/ISSUE-039.md) Wave 10 整改引擎会把“无法满足”改成“完全满足”、把【待补】改成空泛承诺，已撤回；[ISSUE-041](../issues/ISSUE-041.md) MySQL 模式下工作流主体仍只在进程内存，生产路径重启会丢解析与矩阵数据；[ISSUE-042](../issues/ISSUE-042.md) offline-check 的 e2e 必需作业自 `e56d225` 起每次失败，tip `4985a9d` 的 backend 作业也失败（`auto_remediate` 未透传，已在 `1758920` 修复）。
- 产品完备度按 [缺口增量](delivery/2026-10-28-prd-gap-delta.md) 粗估约 40%～45%，不是 MVP 可上线。

## 现行工程结构现状与规划未落地债审计（2026-10-26 纠偏）

分支 `feat/opencode-ICG` 前端八域物理分层已切实落地；但经 2026-10-26 深度审计确认，原“WP-1～7 完全收官”口径存在虚高，后端 `icg_demo` 根目录仍有 35 个业务 py 平铺承载主流量，Memory 旁路与 MySQL 双路径仍存，`/api/demo` 兼容窗口至 2026-11-15。根据用户 2026-10-26 官方拍板决定（B1~B6），正式启动 D1～D5 规划未落地债收口：
1. **前端 8 域物理分层**：`frontend/web/src/` 根目录仅保留 `main.tsx`，所有代码按 `app/`、`shell/`、`project/`、`editor/`、`library/`、`admin/`、`status/`、`shared/` 组织，巨石组件拆解完成，全界面严格落实 **Layout First** 原则。
2. **后端模块解耦与分包**：`backend/bid-core/icg/` 建立 `infra/`（含 `memory_repository.py`、`mysql_gate.py` 及 `repositories/` 下 8 大持久化仓储）与 `domain/`（`workflow_orchestrator`、`export_service`、`generation_service`、`outline_service` 4 大服务）；`icg_demo/` 下的 `database.py`（76行）与 `workflow.py`（29行）为向后兼容转接壳（façade），`adapters.py` 保留 `DemoModelProvider` 替身实现。
3. **接口与角色收口**：主流程收敛至 `/api/v1` 路径；旧 `/api/demo` 端点标记为 Deprecated；前端由 `roles.ts`（8 大标准角色）与 `codes.ts` 单源驱动；支持凭据登录与 `VITE_DEMO=0` 演示关闸；生产环境配置（`ICG_REQUIRE_MYSQL=1`）强行阻断演示账号。
4. **门禁与测试权威收口**：前端唯一权威测试套件位于 `frontend/web/tests/`（370 项全绿）；后端全量通过（630 passed / 42 skipped）；CI 接入 OpenAPI 一致性校验（`--check`）与前端 lint 门禁；治理检查 100% 合规。
现行仓库骨架详见 [工程目录方案](architecture/repository-layout.md) 与 [AGENTS.md](../AGENTS.md)。

## 模型与数据库待决

ISSUE-010 已 closed。2026-10-12 用户决定业务库为 MySQL 8，对话模型由配置页提供，嵌入与向量库用 RAGFlow 自带能力，生产生成只在内网（user decision, relayed by PM）。pgvector 不再作为同库选项。重排使用 RAGFlow 自带的重排器，重排模型在 RAGFlow 内配置（用户 10-12 14:34 确认）。AI-01 为 in-review，真实端点未验收。ISSUE-028 对话模型运行时动态路由、启动快照、流式/JSON透传与 AC-04 敏感门禁（403 SENSITIVE_PROJECT_REQUIRES_LOCAL_MODEL）已实现并通过测试（test_model_config_provider.py 11 passed 1 skipped），状态为 in-review，不标 closed。CI 使用记录请求头的假对话服务，连真实地址须 `ICG_RUN_REAL_MODEL_TESTS=1`，默认跳过。连接配置和空基线迁移已由项目经理在 QA 签署 `98c5129` 后确认。回执和登录会话由 [BE-M0-T11](delivery/BE-M0-T11.md) 依据 QA 5e4a627，PM 确认 REV-M0-T28 标为 done。编辑租约由 [BE-M0-T12](delivery/BE-M0-T12.md) 依据 QA ae6fd10，PM 15:32 确认 done。业务聚合仍未入库。未设置 `ICG_DATABASE_URL` 时单元测试继续使用内存实现。托管 CI 不能访问公司内网。原 `backend` 作业仍不跑 MySQL；ISSUE-025 的 `backend-mysql` 作业在运行器上启动 `mysql:8.4`，密码运行时生成，不进仓库。ISSUE-023 已由项目经理在 QA 签署 16cf971 后确认，状态为 closed。

ISSUE-011 已 closed，AI-02 为 done：项目经理于 10-12 12:10 在 QA 签署后确认。OpenAI 兼容适配器默认仍是演示替身，只有显式配置才启用；失败返回现有 502，敏感项目门禁保持不变。契约测试使用假 HTTP，没有调用真实端点。ISSUE-010 已 closed，真实端点仍未验收。详见[验证](testing/2026-10-12-openai-compatible-model.md)。

ISSUE-016 已依据 QA 签署 2fe6198（REV-M0-T16）标为 closed，AI-03 为 done。嵌入、重排和向量检索只有内存实现。证据候选分已确认资料、按公司检索的片段，以及不可附着的历史投标。知识库关闭或后两条失败时保留第一条并记录原因。该服务不连接 MySQL，也不连接 RAGFlow。详见[验证](testing/2026-10-12-evidence-candidates.md)与[签署](testing/2026-10-12-issue-016-retrieval-signoff.md)。

ISSUE-037 为 in-review，ISSUE-029 保持 closed。AI-04、AI-05 与 AI-06 均为 in-review：AI-04 提供 CI 假 RAGFlow 服务并覆盖多种模式；AI-05 提供只读检索客户端并严格封装异常与零命中；AI-06 将 EvidenceCandidateService 的路径 B/C 切换为调用 RAGFlow，实现跨公司注入 dataset 隔离、路径 C 查询词过滤与不可附着、零命中/异常安全回退降级，离线单测 14 passed 1 skipped，全套回归 55 passed 3 skipped；并且打通章节 AI 生成与建议端到端闭环（test_chapter_generation_rag_flow.py 7 passed，全链路回归 75 passed 2 skipped），详见 [AI 流水线交付](delivery/AI-GENERATION-PIPELINE.md)。数据集生命周期和 `kb_sync` 不在本 Issue。重排使用 RAGFlow 的 `rerank_id`，不新增依赖。详见[AI-06 交付](delivery/AI-06.md)。

## 当前共同底座阶段

ISSUE-009 / APP-M2-T001已接可信会话和页面守卫：后台当前身份、导航/动作及最小项目权限真实读取，页面先核对再取业务数据；独立发现的撤权/迟到读取/连续切页问题已修复。262后台、72前端、真实会话HTTP16项、最终类型/构建及GUI通过，真实两册文件不含个人私稿，见[阶段交付](delivery/APP-M2-T001.md)。ProLayout、浏览器地址和编辑台未保存离开已由 QA 在 REV-M0-T11 签署通过。项目经理在群里确认后，APP-M2-T001 标为 done。ISSUE-009 已由项目经理在 QA 签署 d55d507（REV-M0-T11）后确认 closed。ISSUE-014 已由项目经理在 QA 签署 173c39f（REV-M0-T14）后确认 closed。资料列表/详情T046/047依赖的元数据表格/表单与敏感展示仍未验收，继续planned。业务库已决定为 MySQL 8，对话模型与 RAGFlow 的决定已登记，运行仍用内存和演示模型。未设置 `ICG_DATABASE_URL` 时同样如此，OIDC另在T010验收。证据见[布局复核](testing/2026-10-12-prolayout-routes.md)。QA 在 `200a105` 签署该切片不通过。浅色内容、顶栏和前进/后退已修复并再次提交 in-review。E2E-D7：侧栏默认仍收起，展开按钮已移到 logo 右侧，1280/1440/1680 浅色和深色可点开菜单。E2E-D8：次要文字对比度至少 4.5:1。见[修复复核](testing/2026-10-12-t001-layout-history.md)。ISSUE-020 已把外壳和项目页改为按路由加载，首屏主块 315.94 kB，低于引入 ProLayout 前的 1334.42 kB；项目经理在 QA 签署 dcca509（REV-M0-T15）后确认该 Issue closed。关联卡 APP-M2-T001 已为 done。见[分包复核](testing/2026-10-12-route-chunks.md)。

## 内网部署草案

ISSUE-017 / OPS-M0-T02 写了内网部署草案：现有单进程 uvicorn 提供接口和 `frontend/web/dist`，深链接由同一进程回到 `index.html`。业务库按 ISSUE-010 已登记的 MySQL 8、`utf8mb4` 书写备份与迁移回滚。向量库与对话模型的决定已写入已关闭的 ISSUE-010，适配器仍未实现。AI-03 的内存检索不因此改成 RAGFlow 客户端。重排定为 RAGFlow 自带，在 RAGFlow 内配置。没有环境、容器或新的 CI 步骤。BE-M0-T11 已依据 QA 5e4a627，PM 确认 REV-M0-T28 标为 done，多个进程可以共享这两类数据。编辑租约已提交复查。业务聚合仍未入库。ISSUE-017 已由用户 10-12 14:34 确认并 closed，OPS-M0-T02 为 done，不是已部署。见[草案](operations/intranet-deployment-plan.md)。

## 离线 CI 门禁

ISSUE-012 / APP-M2-T008 已把现有离线检查放进 GitHub Actions，并在提交 `cf2c2a1` 上跑通：pytest 262、会话 HTTP 15、`smoke_t06.py` 12、前端函数 72、构建、`.cjs` 35 与治理检查。Python 3.13.5，Node 24.9.0，pnpm 11.25.0。工作流不使用密钥或外网模型，也不调用 soffice。项目经理于 10-12 12:10 在 QA 签署后确认，卡片为 done，ISSUE-012 为 closed。这不是已部署，也不是已合入。`buildTheme` 仍未实现。见[验证](testing/2026-10-12-offline-ci.md)。ISSUE-025 / BE-M0-T14 另加 `backend-mysql`，已依据 QA 签署 `b20b844` 标为 done：运行器上的 `mysql:8.4` 只跑空迁移和 mysql 标记测试，密码不进仓库。junit 有任一跳过即失败。见[核对](testing/2026-10-12-backend-mysql-ci.md)。

## QA独立复跑

ISSUE-013 / REV-M0-T02于2026-10-12在独立Linux环境复跑：后台262、前端72、构建、治理/原型/同步/旧页及5个真实HTTP冒烟通过；会话实时HTTP按原描述重建15项并入库为[可重跑脚本](../tests/backend/session_live_http.py)，原16项为间接复核。前端测试需Node 24。见[复跑记录](testing/2026-10-12-qa-rerun.md)。

ISSUE-015 / REV-M0-T03已编制[APP-M1-T06验收计划](testing/2026-10-12-app-m1-t06-acceptance-plan.md)并评审通过；REV-M0-T04新增自启服务的`smoke_t06.py`（12/12）并首次在Linux渲染Word留证，发现无标题/编号/目录/页眉页脚等W1～W4，见[记录](testing/2026-10-12-t06-smoke-word-render.md)；T06本身仍in-review。W1～W4 由 [BE-M0-T15](delivery/BE-M0-T15.md) 提交默认版式，用户已在 Word/WPS 目视 OK，PM 18:01 确认 done，ISSUE-027 已 closed。贯通脚本及其他缺口仍在。

## 当前契约阶段（2026-10-12）

ISSUE-005的DG-05拆成六张后端卡。错误体与单一状态码表[BE-M0-T02](delivery/BE-M0-T02.md)、24小时幂等回执[BE-M0-T03](delivery/BE-M0-T03.md)已由项目经理于 10-12 12:28 在 QA 签署后确认，标为 done。ISSUE-005 保持 in-review：编辑租约迁到`/api/v1` 的 BE-M0-T04 为 in-review，导出快照 BE-M0-T05 为 in-review，202与SSE 的 BE-M0-T06 为 in-review，operationId 检查 BE-M0-T07 为 in-review，该 Issue 不关闭。`MODEL_UNAVAILABLE`固定502；`/api/v1`返回`{code, message, details, traceId}`，旧`/api`章节建议仍用`error`加`request_id`。前端请求层 APP-M2-T002 已由项目经理在群里确认、QA 签署后标为 done：追踪号优先读 `X-Request-ID`，章节版本提交的请求头与正文 `idempotency_key` 相同。带统一错误体且 code 为 MODEL_UNAVAILABLE 的 502，以及 code 为 SECRET_KEY_UNAVAILABLE 的 503，不自动重试，页面立刻用追踪号提示。只有 GET 和已经带 Idempotency-Key 的写入，才对网络错误、没有统一错误体的 502 和其他 503 重试。ISSUE-030 为 in-review，T002 仍为 done。没有键的旧写入第一次失败就停止；ISSUE-021 给这些接口补键之后这条限制解除。见[交付](delivery/APP-M2-T002.md)。业务库已决定为MySQL 8。[持久化方案](architecture/mysql-8-persistence-plan.md)已由项目经理批准，ISSUE-018 为 in-review。[连接与空迁移](delivery/BE-M0-T10.md)与方案卡 BE-M0-T08 已由项目经理在 QA 签署 98c5129 后确认，标为 done。设置 `ICG_DATABASE_URL` 即可连接，未设置时测试仍用内存仓库。回执和登录会话由 [BE-M0-T11](delivery/BE-M0-T11.md) 依据 QA 5e4a627，PM 确认 REV-M0-T28 标为 done。编辑租约由 BE-M0-T12 依据 QA ae6fd10，PM 15:32 确认 done。聚合表仍未做。旧 `/api` 统一错误体登记为 ISSUE-021，任务 planned，排在该方案之后；其中 E2E-D5（`/API/...` 返回页面壳）也只登记，本轮不改兜底路由。向量库已定为 RAGFlow 自带，客户端未实现。PR #3 已合入。

ISSUE-019 / REV-M0-T06新增Playwright端到端检查（`pnpm --dir frontend/web e2e`，约40秒）；ISSUE-013 / REV-M0-T08对APP-M2-T001本切片签署**不通过**，见[记录](testing/2026-10-12-e2e-t001-signoff.md)。该签署结论保留。前端随后修复 D1–D4 并写明 D6。QA 重签新增 E2E-D7 后，展开按钮已可点，端到端 12 项通过。随后 REV-M0-T11 签署通过，项目经理在群里确认后 T001 标为 done，见[修复复核](testing/2026-10-12-t001-layout-history.md)。用户与项目经理确认 D3/D4 修复后，offline-check 的 `e2e` 作业改为必需，失败会阻断工作流。REV-M0-T06 与 REV-M0-T08 仍为 in-review。

## 用户指定的最新分支复核

2026-10-12以73fde1e隔离审查，复核快照9c178782，随后并入 foundation 9e3fcdd，保留后来新增的租约/项目持久化、证据抽屉、错误码、T114 冲突刷新、ISSUE-036 对比修正和 QA 交付。ISSUE-034 / REV-M0-T27 修复八项身份、导航、回执、租约和证据权限缺陷；密钥503重试由上游0a5b655修复，本轮保留验证。ISSUE-033 仍是挂证据规则，REV-M0-T22 仍是 T114 QA 且 done。部署旧说明已纠正，正文等仍在内存，继续单进程/单副本。本轮只复核与纠错，独立PR待审核，不改原里程碑签署事实，不把本卡标 done。实际证据见[复核](reviews/2026-10-12-foundation-review.md)与[验证](testing/2026-10-12-foundation-review.md)。

## 任务进度口径

治理版本g1.1，当前实际开发关联ISSUE-007及资料保护ISSUE-008；契约门禁关联ISSUE-005；模型与向量库决定已记入已关闭的 ISSUE-010，业务库已决定为 MySQL 8。项目412项中61done、13in-review、7in-review、273planned、45blocked、13cancelled、0ready。OPS-M0-T02 已由用户 10-12 14:34 确认并标为 done。PRD、ROADMAP、PROJECT_BRIEF 改为里程碑快照 as of commit 3bb311ad3ab86c0de2f871876a50c7d50f9bb985，并计入 T001 与 T002 标为 done：389项52done、14in-review、7in-review、265planned、48blocked、3ready。活计数以看板为准，现为 397 项、24 in-review（含 REV-M0-T32～T36、BE-M0-T06、BE-M0-T07、AI-04、AI-05 与 AI-06）。任务看板是准绳，三份基线只在里程碑更新。ISSUE-026 已把三份基线写成 8in-review、49blocked；本卡新增 BE-M0-T15 后 in-review 为 9。APP-M1的16项中9项本地done：T07范围拆分及T09～16限定子任务；T01～06完整父任务继续，T08最终审计planned，T16资料及模板旧表单保护本地done。[APP-M2的259项](tasks/APP-M2.md)中T001布局、路由和离开保护为 done，T002请求层为 done，T008离线CI为 done，T078 内存发布为 done（QA 19c4862，PM 17:20 确认）。页面未做，不挡住本卡。T114 挂证据抽屉为 done（QA f521950，PM 17:13 确认）。T124 仍为 ready，页面本轮不实现。ISSUE-022 已依据 QA 0254102（REV-M0-T20），PM 15:36 确认 closed。大纲 getOutlinePlan 与 confirmOutlinePlan 仍未接通。startGeneration 由 BE-M0-T06 提交 in-review。其余253项planned，覆盖47组页面和44规则，不代表软件已实现。BE-M0现为19项，其中T01～T03、T08、T10、T11、T12、T13、T14、T15为done，T15 Word 默认版式已由项目经理于 18:01 确认 done。用户已在 Word/WPS 目视确认。ISSUE-027 已 closed。T16 错误码名字为 in-review（QA REV-M0-T34 已签，等 PM），T04 编辑租约与 T05 导出快照为 in-review（QA REV-M0-T32/T33 已签，等 PM），T06 为 in-review（QA REV-M0-T36 tip `0cb6c38` 已签，等 PM），T07 为 in-review，T11 回执与会话已依据 QA 5e4a627，PM 确认 REV-M0-T28 标为 done，T12 编辑租约已依据 QA ae6fd10，PM 15:32 确认 done，T13 项目聚合已依据 QA ae38ec3，PM 17:16 确认 done，T17 编辑锁对齐字典为 planned，T18 证据挂接规则为 in-review（QA REV-M0-T35 已签，等 PM），T19 项目表对齐字典为 planned，T09 planned。T14 依据 QA 签署 `b20b844`。ISSUE-025 已 closed。ISSUE-023 已由项目经理在 QA 签署 16cf971 后确认，状态为 closed。T02与T03由项目经理于 10-12 12:28 在 QA 签署后确认。T08与T10由项目经理在 QA 签署 98c5129 后确认。ISSUE-005 保持 in-review，不关闭。AI-01为in-review，AI-02为done，AI-03为done且不连接 MySQL 或 RAGFlow，AI-04、AI-05与AI-06为in-review，OPS-M0-T02内网部署草案已由用户 10-12 14:34 确认并标为 done，不是已部署。REV-M0-T05已记录QA签署；项目经理于 10-12 12:10 在 QA 签署后确认 AI-02 与 T008。REV-M0-T07已记录QA对BE-M0-T02/T03的签署。e2e 作业已改为必需。REV-M0-T06 与 REV-M0-T08 仍为 in-review。REV-M0-T11 已记录 QA 对 T001、T002 的复验签署通过。项目经理在群里确认后，这两张卡标为 done。REV-M0-T12 已记录 QA 对 BE-M0-T14 的签署通过，T14 已标为 done。REV-M0-T13 已记录 QA ISSUE-026快照规则签署，通过。项目经理在 QA 签署 9bcde17 后确认 ISSUE-026 closed，不新增任务卡。REV-M0-T14 已记录 QA ISSUE-014 ProLayout签署，通过。项目经理在 QA 签署 173c39f 后确认 ISSUE-014 closed，关联卡 APP-M2-T001 已为 done。REV-M0-T15 已记录 QA ISSUE-020路由分包签署，通过。项目经理在 QA 签署 dcca509 后确认 ISSUE-020 closed，关联卡 APP-M2-T001 已为 done。REV-M0-T16 已记录 QA ISSUE-016检索骨架签署，通过（被验对象状态待项目经理确认）。REV-M0-T17 已记录 QA ISSUE-028模型配置设计签署，通过（附P2）（被验对象状态待项目经理确认）。REV-M0-T18 已记录 QA ISSUE-031错误码名单冻结签署，通过。ISSUE-031 已依据 QA ae6fd10，PM 15:32 确认 closed。BE-M0-T16 仍 in-review（QA REV-M0-T34 已签 tip deca9de，等 PM）。REV-M0-T19 已记录 QA BE-M0-T12编辑租约入库签署，通过。BE-M0-T12 已依据 QA ae6fd10，PM 15:32 确认 done。REV-M0-T20 已记录 QA ISSUE-022契约冻结复签，通过（被验对象状态待项目经理确认）。REV-M0-T21 已依据 QA 3e91aee，PM 恢复确认 done。REV-M0-T22 已依据 QA f521950，PM 17:13 确认 done。缺协议、受限、智能匹配和规则 2 端到端仍挂 ISSUE-033，不关闭。REV-M0-T23 已依据 QA ae38ec3，PM 17:16 确认 done。BE-M0-T13 同步为 done。演示表对齐仍见 ISSUE-035。ISSUE-018 仍为 in-review。REV-M0-T24 已依据 QA 19c4862，PM 17:20 确认 done。页面未做，不挡住 APP-M2-T078。REV-M0-T25 已记录 QA ISSUE-036 橙色标签对比签署，通过（被验 Issue 不标 done）。REV-M0-T26 已记录 QA ISSUE-033 规格增量契约复签，通过（当时运行时待后端；本提交已接通，ISSUE-033 改为 in-review，不标 closed）。REV-M0-T35 已记录 QA 对 tip `90b2334` 运行时重签，通过；ISSUE-033 / BE-M0-T18 仍 in-review，不标 closed。REV-M0-T27 / ISSUE-034：QA 已对 tip `5eced4f` 正式签署 R1～R9 通过（含真实 MySQL R4/R6/R7），状态仍 in-review，不标 done。REV-M0-T28 已记录 QA 对 BE-M0-T11（631d4c9）回执与会话入库签署，通过。BE-M0-T11 已依据 QA 5e4a627，PM 确认 REV-M0-T28 标为 done。ISSUE-018 仍为 in-review。REV-M0-T28 仍为 in-review。REV-M0-T29 已记录 QA 对 ISSUE-028 AC-02 假端点夹具（9e3fcdd）签署，通过（ISSUE-028 / AI-01 不标 done；路径规范化 hold）。REV-M0-T30 已记录 QA 对 ISSUE-028 AC-03（证据 tip be3ce98 / 夹具 9e3fcdd）签署，通过（ISSUE-028 / AI-01 不标 done；AC-04 仍等 ISSUE-024）。ISSUE-030 仍为 in-review。PR待合入、未发布；BE-M0-T01只证明局部后台基础，FE-M0-T03继续来源评审，生产一期尚未验收。344项、20done、2in-review、7in-review 是加入契约六张卡之前的计数。

资料库专项审查确认：当前只支持基础文字资料，确认声明、审核、受限名单、真实附件槽位、历史和引用版本仍缺。T16已修复资料及公司模板旧表单借刷新版本覆盖新内容的问题；完整C01/C06各卡继续planned，不能以修复代替其验收。

已完成首轮目录/原型修复FE-M0-T01和任务交付治理FE-M0-T02。前端59项中2项本地done、1项in-review、8项planned、48项blocked；FE-M0完成2/10。两项交付均已在 PR #3 合入。任务计数不代表按工时加权的产品完成率。

每个done任务必须有交付、验收、代码解释和文档同步记录；PR合入/发布独立记录。逐任务证据见 [T01交付](delivery/FE-M0-T01.md)、[T02交付](delivery/FE-M0-T02.md)，规则见 [WORKFLOW](governance/WORKFLOW.md)。

T12/T13限定范围已本地验收：本章事实选择、要点与字数目标进入生成/整章建议共享输入，页面展示真实当次来源，变量写入、源改失效和两册内容实际验证通过。完整父任务继续，PR未合入。

## 已有实现

- 前端产品、架构、路线图和 UX 文档。
- 工作台、项目概览、响应矩阵、章节编辑四个静态视图。
- 矩阵筛选、抽屉、AI 建议与 Diff 确认、模拟保存、编辑锁与填写理由接管演示。

首个[后端demo](delivery/BE-M0-T01.md)已本地验收：真实公司权限、编辑权、草稿、版本、操作记录、基础检查和单章Word下载；模型/数据库有独立替换接口，当前为演示实现。该次31项后台测试、7项页面回归、12项记录检查测试、独立HTTP与页面下载通过，是旧交付证据。

当前[ICG接口约定](architecture/icg-reference-contract.md)对应正式构建的同源页面和后台。主流程已实际接通：上传、文字提取、人工确认、矩阵、候选、检查和两册下载；后台77项、前端9项、旧页7项及治理12项回归、实际HTTP和GUI均有[阶段验证](testing/2026-10-10-icg-reference.md)。新增旧草稿安全恢复、坏上传移除、北京时间边界和候选/资料重新核对保护。T06进入验收，各完整任务尚不计done。

其他47个来源页面/能力分组、完整规则、结构化编辑、正式定稿及版式仍须逐项交付，见[覆盖清单](testing/icg-coverage.md)。两册是内部稿，内容正确已核对，Word渲染失败导致视觉版式尚未验收。模型和数据库继续保留接口，内存数据重启清空。

## 本次数值服务承诺交付

模板、三方数值比较、保护式按招标取值、负责人核对、只读派生事实、正文变量及内部承诺函表格已经接通。后台119项（含42项独立SLA）、前端13项、最终服务实际HTTP及页面/Word内容验证通过，见[验收记录](testing/2026-10-10-sla.md)和[T09](delivery/APP-M1-T09.md)、[T10](delivery/APP-M1-T10.md)、[T11](delivery/APP-M1-T11.md)。概览现在计入需重新核对事实；旧单章出口不能绕过项目门禁。

完整故障等级、服务时段、独立承诺事实、完整R09/R10/R30及其他规则、结构化编辑和Word视觉仍未完成，原父任务不关闭。旧77/9是此前主流程阶段证据，当前测试数不能当产品完成比例。

## 本次写作输入交付

本章选定可选事实及全部必备事实、当前服务承诺、合格证据版本与内容已经进入模型接口实际输入；生成和整章修改建议共用一套组装逻辑。页面可以确认要点/字数、查看当次快照并插入事实变量。来源或方案变化后旧候选不可采用，旧检查/下载失效。后台168项、前端22项、构建、真实HTTP、页面操作与两册Word内容通过，见[验收记录](testing/2026-10-10-writing-input.md)及[T12](delivery/APP-M1-T12.md)、[T13](delivery/APP-M1-T13.md)。

上述168/22是T12/T13历史证据；当时manager统一确认的限制现由T14/T15补齐。输入快照仍为整章清单，完整知识片段、段落来源、选区助手与全文事实语义规则仍未完成；人工事实与原文语义矛盾不能靠当前来源页校验自动发现。模型为替身、数据库为内存，正式Word视觉和递交未验收。

## 本次多人协作交付

项目成员、参与分册、两册负责人、合标人和本节编写人已接通。项目负责人管全项目、分册负责人管本册、编写人办理本节；同公司未加入也不可读取。交接撤销旧编辑权，正文、历史及本人草稿保留，接手人看不到别人的私人草稿。各章独立保存/确认，不让未确认的商务章拖住已确认技术章。

后台210项、前端36项及构建通过；真实HTTP与多账号页面验证范围、冲突、撤权保留文字和两个Word下载。旧团队/基本信息/方案表单均保护已读依据；真实650→900并发反例通过。最终由合标人下载的技术1940字节、商务1943字节，已读文件内容确认只含各自已提交正文，不含私人草稿。见[验收记录](testing/2026-10-10-project-assignments.md)、[T14](delivery/APP-M1-T14.md)、[T15](delivery/APP-M1-T15.md)。规则和Word版式未因此计完成。

[T07范围交付](delivery/APP-M1-T07.md)保留190原WBS细项，补13独立资料/章节/文件产物及56规则实施验收单位；其中公司年度划型原WBS漏列，新增独立卡。原44规则的一期完整/简化/二期36/3/5范围保留。下一步按依赖接完整资料列表/详情、确认版本，再补各类别、片段、结构化编辑、循环任务和正式输出。

## 本次资料及模板旧表单保护

T16保留表单真正读到的公司、内容和版本；冲突保留填写，新旧并列核对；确认载入真实重新读取，二次变更仍拒绝。普通资料和模板各自保存同一次GET的集合及版本，切公司清除旧数据并防止迟到读取回填。全后台229、前端58项、类型/构建与独立复核通过；实际多人资料及模板反例和切乙公司空集合通过，6张截图见[验证](testing/2026-10-11-library-basis.md)及[交付](delivery/APP-M1-T16.md)。网络故障只做函数回归，没有在页面注入；完整审核、受限资料、附件和模板能力仍未完成。ISSUE-008本地closed，产品ISSUE-007继续，PR待合入、未发布。

## 首轮维护

将 UX 文档归入 `docs/design/`，将完整静态原型归入 `prototypes/bidding-ux/`；保留三个已有前端文档入口。新增目录方案、文档索引、已脱敏产品参考与差异清单。修复编辑锁期间 AI Diff 确认仍可写入的缺陷，验收见 [ISSUE-002](../issues/ISSUE-002.md)。

## 合作分支

[PR #1](https://github.com/Faith-Neil/if-children-have-been-grown/pull/1) 的 `xqr` 分支以系统三件套和技术选型为主，`main` 后续把同名三件套替换成了前端文档。PR 截至本轮读取仍未合并。需要先分别保存系统设计和前端实施视图，再核对技术决策与治理规则；评审见 [整合记录](reviews/pr-1-integration.md)。

本轮新增文档索引与 `xqr` 新增的同名索引整合时可能产生 add/add 冲突，按当前目录合并条目，保留其有效历史交付记录。

## 下一轮任务顺序

已确认一期交技术、商务两册，[一期交付建议](decisions/phase-one-scope.md)提供主流程与实施顺序。首个后端demo先验证账号、公司隔离、编辑权、草稿、版本、基础检查和Word；外部业务服务及生产环境在真正接入前另行明确。

1. 保留ICG示例布局，贯通项目、解析确认、响应矩阵、编辑、检查和技术/商务两册Word。
2. 对真实页面操作、权限、版本冲突、失效检查和导出文件做独立验收，逐任务形成交付与代码解释。
3. 按原始交接清单补齐其他页面、结构化编辑、一期完整/简化规则及分册定稿，未完成部分保留真实状态。
4. 示例不合理之处登记[差异记录](decisions/icg-reference-deviations.md)，完成对应流程后再修正；生产身份与部署另有明确验收门禁，模型和数据库本轮只保留接口。

具体目录和阶段验收见 [目录方案](architecture/repository-layout.md)。截至 2026-10-16，业务库已决定为 MySQL 8，嵌入与向量库定为 RAGFlow 自带。CI 假服务（AI-04）与只读检索客户端（AI-05）已提交 in-review，接线留待 AI-06。也未合并合作分支。AI-02 为 done：项目经理于 10-12 12:10 在 QA 签署后确认。它只增加可显式关闭的兼容适配器，默认模型仍是替身。AI-03 为 done，ISSUE-016 已依据 QA 签署 2fe6198（REV-M0-T16）标为 closed。检索口只在内存中运行，不连接 MySQL。运行数据仍在内存中。

## 全工作区与接手审查

本地Git根已提升到X:\ICG CO，原远端相对路径和历史保持；ICG34份项目资料原指纹34/34一致，两个银行合同根由用户明确排除，令牌/runtime在工作区外。同步工具已通过10项真实bare remote回归，治理回归现为12项通过；真实GitHub自动推送、远端修改快进获取及删除同步已验证，隐藏持续进程和Windows登录启动已配置，实际运行状态见 [操作说明](operations/workspace-sync.md)。

[接手brief](PROJECT_BRIEF.md)和业务/技术报告已形成：主要待定点是范围/生成单位、漏抽及关键引用门禁、SLA/敏感显示、依赖变更失效、API/租约/幂等/任务和导出快照。它们登记在 [ISSUE-005](../issues/ISSUE-005.md)，仍需共同确认与真实验证；完成审查不意味着产品或接口已经冻结。

2026-10-13增量复核固定b7b3191，REV-M0-T31 / ISSUE-034；11项必要后端专项通过，无新增确认阻断。复用原QA，不重复全套构建/浏览器/数据库/模型验收，标记见[本轮复核](reviews/2026-10-13-incremental-review.md)。PR #4已合入 foundation（merge `90b2334`）。QA 已对 tip `90b2334` 签署 BE-M0-T04/T05/T16/T18（REV-M0-T32～T35），均不标 done，等项目经理设置。QA 已对 tip `0cb6c38` 签署 BE-M0-T06（REV-M0-T36），不标 done，等项目经理设置。

2026-12-01：ISSUE-067 登记（会话滑动续期、编辑锁同账号容错、检索来源纠偏、知识库 DOCX 降级），三卡 in-review，PR 待创建；ISSUE-066 PR #62 已合入 main（605acc1）。


## 2026-12-08 ISSUE-076 通用化升级

ISSUE-076 五张任务卡已完成实现与合成验证并推进至 in-review：招标主体身份/评分表抽取、条款清洗与自动挂载、知识库匿名消费、度量槽位核验刷新、前端身份警示与待核展示。当前证据为合成样本、单元测试、契约检查与前端构建门禁；多份真实招标文件的生产真机验收尚未执行，不得视为上线完成。


## 2026-12-10 ISSUE-078 解析质量根治

ISSUE-078 / BE-ISS078-T01 已推进至 in-review：覆盖目录残片、规则兜底目录碎片化、身份标签误值、评分行重复计分、截断块对半拆分重试与分贝单位排除。证据为合成回归、受影响套件、冒烟/OpenAPI 与快照离线对照；未写生产库、未重新部署、未重启重庆中烟全量生成。

## rc4 审查二轮修复

PR #91 / #92 新审查及全量 CI 失败已登记于 [ISSUE-084](../issues/ISSUE-084.md)。离线修复范围、失败原因、阶段回归及仍未验证真实环境的边界见 [二轮验证](testing/iss084-rc4-review-repair-verification.md)。禁止将待复跑 CI 当作正式放行。

RC4 第三轮：原 #91 全绿，#92 MySQL/前端/E2E/治理全绿、后台 20 项失败。修复历史快照兼容、目录空身份、重复标题局部写回、非评分标题边界和警告格式映射复核。依据[三轮验证](testing/iss084-rc4-review-repair-verification.md)，新完整 CI 待复跑，不代表放行。

第三轮补充：整卷流式预览明确授权例外与局部/重连不猜位置区分；原 E2E 失败断言复跑通过，联合 10/10。后端树不变，继续等待新 head 完整 CI。


## RC5（2026-12-29）

PR #91/#92 已合入 main@88c0a08。PM 批准 [ISSUE-084](../issues/ISSUE-084.md) 的新轮实施；W0 已核对源基线，原始 RC4 审计未获取，W1/P0 与来源/事实任务启动；后续依赖、现场验收与发布仍待。

RC5 八张开发卡已有阶段代码及真实本地合成定向证据，状态 in-review；独立 QA/PD 阶段有记录，但完整 CI、MySQL、四样本及真实服务、Word 仍待。阶段发现旧版全局期限事实被误作未分配需求，按原文事实精确核验上下文并恢复旧目录确认；真实独立义务仍须阻断。未发布。

RC5 独立 QA 阶段封存：最终受影响 backend 171/171，frontend 857/857，ISS064 浏览器 7/7，HTTP 15/15、50/50、T06、OpenAPI/治理通过；早期分片与正式最终 CI 区分。所有新增卡最高 in-review，PD 部分通过不建议 PM done；仍需远端完整 CI、MySQL、真实四样本及实际 Word 校验。

RC5 PR #93 首轮离线 CI 5/5 通过，Devin Review 三项边界问题定向修复完成（显性服务叶子/豁免锚及付款事件向量长度），来源侧独立组合 143/143、Claim 最终专项 50/50，远端完整 CI 待复跑。原任务维持 in-review，正式现场验证仍未完成。

RC5 PR #93 第二批六项 Devin 审查：源清册防止独立质保被驻场豁免、显性父义务不丢；付款重复表行、结构边界、符号及质量指标语义修复。冻结后独立后端组合 197/197；上一轮 CI Backend 到 95% 超作业总预算取消，合规测试不删减；E2E 历史导航竞态单独复验。任务仍 in-review，现场终验未做。

历史导航 FE 原基线真浏览器定向红灯；最终四例三轮 12/12，通过对旧授权成功/拒绝请求的隔离并保持单次持久化刷新。完整新 CI 待验证，不能据此放行。
全量前端本地同组串行单测 860/860，OpenAPI、治理通过；PR #93 后续候选待完整 GitHub CI、Devin 复核和 PM 决策，ISSUE 保持 in-review。

RC5 PR #93 已合入 main@6618766；合并后 CI 四项绿、ISS064 E2E 目录确认失败，旧版浏览器实测首次取锁前出现可点击瞬态。已修复连续准备门禁与动作互斥，前端本地全量 861/861，原业务与正式门禁不变；等待热修候选完整 CI，未访问现场。
重跑确认另有解析后台收尾期间提前矩阵写入的版本保护409；修复就绪提示及测试时序，后端 CAS 保持。
最终本地冻结热修：前端861/861，ISS064全部7步两轮14/14，类型构建/治理通过。独立PR等待完整CI，未部署。
