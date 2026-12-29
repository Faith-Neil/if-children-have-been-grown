为什么有这个文件：登记评分细则扁平化丢失层级要素、评委纸质翻评目视不可达、招标形式要求（偏离表/承诺函/签署盖章/电子版）与技术正文混轨等系统性缺陷，以及经拍板的三段管线升级设计。

它解决什么问题：避免单格内嵌层级子项在解析时被压平丢失、评委在几百页纸质标书中 3 秒扫读找不到得分要素、承诺函缺信函四要素被扣 0 分、偏离表漏检或错填，以及多智能体并行开发在共享契约与治理索引上的合并冲突。

# ISSUE-084：评分镜像结构、评委纸质翻阅目视可达性与招标形式要求三段管线

| 项目 | 内容 |
|---|---|
| Issue ID | ISSUE-084 |
| 类型 | change |
| 优先级 | P0 |
| 状态 | in-review |
| 登记日期 | 2026-12-21 |
| 最后更新日期 | 2026-12-29 |
| revision | rc4-convergence |
| 关联 Task | [CONTRACT-ISS084-T00](../docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#contract-iss084-t00)、[BE-ISS084-T01](../docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#be-iss084-t01)、[BE-ISS084-T02](../docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#be-iss084-t02)、[BE-ISS084-T03](../docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#be-iss084-t03)、[BE-ISS084-T04](../docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#be-iss084-t04)、[FE-INT-ISS084-T05](../docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#fe-int-iss084-t05) |
| 关联 PR | PR #81（T00，已合入 main@f12126a）；PR #82（T04，已合入 main@b7e6fb5）；PR #83（T01，已合入 main@b825573）；PR #84（T02，已合入 main@0cfba5c）；PR #85（T03，已合入 main@de03f59）；PR-5（T05，分支 feat/iss-084-pr5-frontend-and-e2e-convergence，本地收口完成） |
| 本地验收 | PR-0～PR-5 本地门禁实跑通过（详见各验证记录） |
| 合入 | T00～T04 已分别经 PR #81～#85 合入 main；T05 未合入 |
| 发布 | 未发布 |
| 设计真源 | [2026-12-21 ISSUE-084 架构设计与多智能体并行实施计划（定稿）](../docs/superpowers/specs/2026-12-21-iss084-architecture-design.md) |
| 交付说明 | [CONTRACT-ISS084-T00](../docs/delivery/CONTRACT-ISS084-T00.md)、[BE-ISS084-T01](../docs/delivery/BE-ISS084-T01.md)、[BE-ISS084-T02](../docs/delivery/BE-ISS084-T02.md)、[BE-ISS084-T03](../docs/delivery/BE-ISS084-T03.md)、[BE-ISS084-T04](../docs/delivery/BE-ISS084-T04.md)、[FE-INT-ISS084-T05](../docs/delivery/FE-INT-ISS084-T05.md) |
| 代码 / 流程解释 | [CONTRACT-ISS084-T00](../docs/code/CONTRACT-ISS084-T00.md)、[BE-ISS084-T01](../docs/code/BE-ISS084-T01.md)、[BE-ISS084-T02](../docs/code/BE-ISS084-T02.md)、[BE-ISS084-T03](../docs/code/BE-ISS084-T03.md)、[BE-ISS084-T04](../docs/code/BE-ISS084-T04.md)、[FE-INT-ISS084-T05](../docs/code/FE-INT-ISS084-T05.md) |
| 验证记录 | [PR-0 验证记录](../docs/testing/iss084-t00-verification.md)、[PR-1 验证记录](../docs/testing/iss084-t01-verification.md)、[PR-2 验证记录](../docs/testing/iss084-t02-verification.md)、[PR-3 验证记录](../docs/testing/iss084-t03-verification.md)、[PR-4 验证记录](../docs/testing/iss084-t04-verification.md)、[PR-5 验证记录](../docs/testing/iss084-t05-verification.md) |

## 现象与证据（只读源码核查，基线 `origin/main` = `af121f8` / PR #80 mergeCommit `4501d26`）

经 ISSUE-083 四阶段（PR #77～#80）收敛后，系统在评委纸质翻评与招标形式合规场景仍暴露四类断点（逐项源码锚点见设计文档 §1.1）：

1. **上游评分解析扁平化（P0）**：`ScoringRow` 仅存扁平 `criteria[:400]`，单格内嵌 `(1)/(2)/(3)`、`（一）/（二）` 层级子项未结构化；评分备注中"须提供承诺函否则不得分"等硬形式约束未与形式管线打通；缺四档/扣分阶梯与举证形式。
2. **格式区只遮罩未分流（P0）**：格式附录遮罩防止了样表污染，但《需求点对点应答表》《技术规格响应一览表》（不含"偏离"二字）、专项承诺函范本、逐页盖章/骑缝章规则、电子版要求全部被丢弃或漏检。
3. **目录与评委扫读脱节（P0）**：主题模式自创章名与评分表顺序脱节；得分关键词埋在长段中部；`cross_dedupe` 写死静态节号，目录重排后变死链；卷首无带 `PAGEREF` 动态页码的《评标索引表》。
4. **PR #80 遗留 7 处边界尾项（P1）**：双分部同名同分去重互吞、细分类别商务评分行丢分部、`recheck_chapter` 洗白整卷红线、工商全称持证误报缺口、单合作方多证书泛指误拦、事实表保存不失效核验缓存、跨节等价单位误报冲突。

## 拍板决策（2026-12-21，仓库所有者）

1. 拆分与顺序固定：`PR-0（契约冻结 + 锚点底座 + 治理预注册）` → Wave 1 四智能体并行 `PR-1（评分解析+形式分流）/ PR-2（镜像大纲+蓝图体裁+分体裁 Prompt）/ PR-3（偏离表+评标索引+导出 QA）/ PR-4（红线台扩展+5 尾项收口）` → `PR-5（前端与全链路合龙）`；全部合入 main 后统一发版 `.17`。
2. 共享热点（`workflow_schemas.py` / `demo-v1.json` / `types.ts` / `DOCUMENT_INDEX.md` / `TASK_BOARD.md`）全部在 PR-0 一次性冻结与预注册，Wave 1 四分支严禁修改。
3. `workflow_orchestrator.py` 全波次零行修改（守 350 行门禁）；不改 `frozen_error_codes.py`；不新增数据库迁移。

## 最高设计红线

1. 100% 跨行业通用、零样本/名称硬编码；形式模板识别严禁按固定标题名硬匹配，必须按列结构语义 + 信函拓扑 + LLM 语义通用识别。
2. 严守单轨 SSOT：复用 `scoring_table`、`commitment_ledger`、`evidence_gate`、`redline_board`、`section_body_for`，严禁第三轨；不做数据库批量迁移，新字段读时补默认。
3. 不触碰 `infra/ragflow_client.py`、本标 tender 临时库与 `${company_id}::` 租户隔离；导出 QA 孤立拉丁词检查必须放行全大写技术标识符、产品工具词表与常见缩写。
4. 严禁触碰或部署 `192.168.35.17` / `192.168.35.19`；逐文件暂存；各卡最高 `in-review`；不动 ISSUE-073～083 状态；不提交 `.audit/`、`nul`、`probe_state.json`、`frontend/web/test-results/`。

## 实施任务与互链

| Task ID | 输入与目标 | 涉及路径 | 验收 | 当前状态 |
|---|---|---|---|---|
| [CONTRACT-ISS084-T00](../docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#contract-iss084-t00) | PR-0 契约冻结、共享锚点底座与治理预注册 | `workflow_schemas.py`、`demo-v1.json`、`types.ts`、`section_refs.py`（新）、`tech_vocab.json`、spec/Issue/任务卡/索引 | AC-01～AC-08 | in-review |
| [BE-ISS084-T01](../docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#be-iss084-t01) | PR-1 评分五件套层级树 + 形式模板语义分流 + 评分 2 尾项 | `scoring_table.py`、`form_template_extract.py`（新）、`technical_clause_extract.py`、`technical_model_extract.py`、`technical_digest.py`、`tender_orchestrator.py` | 设计 §7.3 | in-review |
| [BE-ISS084-T02](../docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#be-iss084-t02) | PR-2 评分镜像大纲 + 蓝图体裁/15% 余量预算 + L2 分体裁目视锚定 Prompt | `scoring_mirror_outline.py`（新）、`technical_outline.py`、`technical_digest_outline.py`、`outline_orchestrator.py`、`technical_blueprint.py`、`technical_section_prompt.py`、`technical_volume.py`、`generation_orchestrator.py` | 设计 §7.3 | in-review |
| [BE-ISS084-T03](../docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#be-iss084-t03) | PR-3 确定性偏离表 + Word《评标索引表》PAGEREF + 导出结构 QA 与原子落盘 | `deviation_renderer.py`/`scoring_index_docx.py`/`export_qa.py`（新）、`cross_dedupe.py`、`export_service.py`、`export_batch.py`、`export_sanitizer.py`、`docx_style.py`、`docx_markdown.py`、`blob_store.py` | 设计 §7.3 | in-review |
| [BE-ISS084-T04](../docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#be-iss084-t04) | PR-4 红线台目视/形式/断链扩展 + PR #80 其余 5 尾项收口 | `redline_board.py`、`evidence_gate.py`、`human_queue.py`、`technical_fact_sheet.py`、`technical_verifier.py` | 设计 §7.3 | in-review |
| [FE-INT-ISS084-T05](../docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#fe-int-iss084-t05) | PR-5 前端镜像/主题切换、体裁徽标、红线台新标签与全链路合龙 | `EditorPage.tsx`、`ParseTab.tsx`、`coverage-quality-core.ts` + 集成测试 + 看板收口 | 设计 §7.3 | in-review |

## 验收条目（CONTRACT-ISS084-T00 / PR-0）

| 编号 | 可检查的完成条件 | 结果与证据 |
|---|---|---|
| AC-01 | 定稿设计文档落盘 `docs/superpowers/specs/`，含 7 节架构、SSOT 收口说明、DAG 与文件互斥矩阵 | 通过；`docs/superpowers/specs/2026-12-21-iss084-architecture-design.md` |
| AC-02 | Issue、任务卡、看板、项目进度、文档索引、T00～T05 交付/代码/验证文档桩同步；治理检查 exit 0、零死链 | 通过；见验证记录 |
| AC-03 | `workflow_schemas.py` 冻结全部新增可选字段；`export_openapi.py --check` exit 0；`types.ts` 同步 | 通过；见验证记录 |
| AC-04 | `section_refs.py` 实现 `format_section_ref` / `resolve_section_refs` / `scan_internal_section_refs` | 通过；20 例单测全绿 |
| AC-05 | `tech_vocab.json` 新增 `allowed_latin_abbreviations` 数据数组 | 通过；version=2 |
| AC-06 | `tests/backend/test_iss084_section_refs.py` 落盘并全绿（正常解析、重排动态更新、删节回退、断链审计、外部文献豁免） | 通过；20 passed |
| AC-07 | 未改 `workflow_orchestrator.py`、`frozen_error_codes.py`、`infra/ragflow_client.py`；未抢跑 Wave 1 业务代码 | 通过；diff 审查仅含契约/底座/文档/测试 |
| AC-08 | 全套极速门禁实跑 exit 0（pytest、OpenAPI check、frontend lint、治理检查、治理测试、git diff --check） | 通过；见验证记录 |

## 后续

T00～T05 已统一收口至 in-review。T00～T04 已分别经 PR #81～#85 合入 main；T05 已完成 Wave 1 跨卡集成、共享契约与前端集成、端到端真实链路合龙及本地门禁验证。仍待 PR-5 CI、QA 签署、PD 产品验收与人类 PM 确认；不建议当前标 done。全部合入 main 后统一发版 `.17` 执行三行业真机终验（量化指标见设计文档 §7.4）。

## 真机终验 hotfix 记录（2026-12-22 追加登记）

`.17` 三行业真机终验（`.audit/iss084-live-20261222/`，证据未入库）暴露 P0/P1/P2 缺陷一批，已按拍板红线在 `fix/iss-084-live-hotfix` 分支（基线 `origin/main @ b61f256`）以 4 笔修复提交收口，PR #87 已创建（open，未合并、未启用 auto-merge）：

| 缺陷 | 提交 | 根因与修复摘要 |
|---|---|---|
| P0-4 解析确认死锁、P2-3 重解析半迁移矛盾态 | `6204db7` | 近似重复合并补齐完整元数据并推进 rejected 终态；reconcile 移到清洗之后；统一 pending 口径；跨重解析迁移事务化 |
| P0-1 Evidence Gate 三层 SLA 误判 | `2580965` | 冻结保留显式 severity 元数据；响应阶段交付措辞不再误归 recovery；表格时长绑定严禁跨单元格边界 |
| P0-2 商务错分流与合并表/OCR 漏行、P0-3 双源重复、P1-3 加分制子项 | `4465d68` | 拼接格确定性拆分与四来源统一身份键；商务行 volume 保留覆盖解析盲区；OCR 分值上下文归一；新增加分制流水句构型 |
| P1-2 工作区序列化、P1-1 形式模板识别、P1-4 正文零加粗、P1-5 内嵌小节号互换、P2-1 卷首导语丢失 | `8864755` | workspace 数据填充；偏离表标题回溯与 placement 按卷判定；确定性最小加粗兜底；`renumber_embedded_subheadings` 纵深防御；导语迁移保留 |
| 验证文档 | `fc855b8` | D-1317 `docs/testing/iss084-live-hotfix-verification.md` 如实记录门禁实跑与未复演边界 |

如实边界：未在 `.17` 真机复测（严禁触碰两台机器）；P1-5 模型错号完整触发链离线未能复现，残余未知如实标注、纵深防御保证输出正确。本登记不改变本 Issue 的 in-review 状态；是否标 done 仍按 QA/PD/PM 签署链由人类 PM 决定。

## 治理同步缺口登记（如实记录，不在本卡修复）

`issues/ISSUE-083.md`、`issues/index.md` 与 `docs/PROJECT_STATUS.md` 中 ISSUE-083 的合入状态仍记为"PR #80 open/in-review"，而权威查询确认 PR #80 已于 2026-12-21 合入 main（mergeCommit `4501d26`）。按本 Issue 红线"不动 ISSUE-073～083 状态"，该差异不在本卡修改，留待仓库所有者或 ISSUE-083 后续收口时同步。

## rc3 Part 2 收口记录（2026-12-28）

Part 1 已经 PR #89 合入 main（`4dc4086`）。Part 2 基于该基线在 `fix/iss-084-rc3-generation-and-gate` 独立推进，包含三处上游评审残余、A3 生成素材及事实准入、A4 偏离表精准提炼、A6/B 评分目视、证据门禁、导出与前端收口。范围不改 PRD、ROADMAP 的业务基线与排期，不引入新架构、持久化迁移或接口契约。关联任务保持 in-review，正式发布与真实四样本验收仍待 PM、QA、PD。详见 [rc3 Part 2 验证记录](../docs/testing/iss084-rc3-part2-verification.md)。


## PR #90 Devin Review 封板修复（2026-12-28）

以 `5812afc` 为基线；[首次 CI](https://github.com/Faith-Neil/if-children-have-been-grown/actions/runs/52287872451) 四项通过、E2E 单例失败。新增七项评审回归：无标点独立 PDF 条款、OCR 备注列/拼接评分项、已关联且有效的企业证据、恢复前后时限、默认 SLA 与分级例外、偏离表动作-数值绑定、等价 SLA 单位与中文数字。E2E 独立验证生成准入与人工录入冲突，保留红线台消警、跳转和正式提交门禁。修复和实跑证据统一追加至 [rc3 Part 2 验证记录](../docs/testing/iss084-rc3-part2-verification.md)，既有任务和 Issue 状态保持 in-review；不合并、不发布。

## PR #90 第二轮 Devin Review 回归（2026-12-28）

基线 `b69e9f3` 的 [CI 52296842499](https://github.com/Faith-Neil/if-children-have-been-grown/actions/runs/52296842499) 五项全绿（backend 2724 passed / 58 skipped，MySQL 47 passed，E2E 56 passed / 1 skipped）。仍收到第二轮审查：评分末格缺失、阿拉伯数字紧贴汉字边界漏检、混合来源质保误准入、恢复后定语错绑 SLA、偏离表工作日与自然时长混淆、期限折行丢失动作，以及两项已修复意见复核（备注列跨度、等价 SLA）。关联 T01～T04，记录复现、修复与验收于 [验证记录](../docs/testing/iss084-rc3-part2-verification.md)。保持 in-review，禁止自动合并、部署或改动正式环境；业务范围、排期、架构和接口契约不变。

## rc4：四样本真机不放行后的根因收敛（2026-12-29）

rc3 PR #89/#90 均已合入 main@76bb6fd；用户提供的终验记录：三个样本完成生成、仅一个内部稿导出、一个目录阻断，未有可直接递交稿。问题包括评分漏项、目录容量、选库越界、事实授权、导出与 UI 状态/性能。用户已确认两份后续优化方案，先登记如下独立任务；未访问真实环境、不标 done。

| Task | 范围 | 状态 |
|---|---|---|
| [FE-ISS084-RC4-T01](../docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#fe-iss084-rc4-t01) | 前端质检锚点、防呆、请求协调与性能基线 | in-review |
| [BE-ISS084-RC4-T02](../docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#be-iss084-rc4-t02) | 状态契约、事实变更失效与导出门禁 | in-review |
| [BE-ISS084-RC4-T03](../docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#be-iss084-rc4-t03) | 来源清册、全卷评分三分流与形式解析 | in-review |
| [BE-ISS084-RC4-T04](../docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#be-iss084-rc4-t04) | 可行容量规划及模式状态 | in-review |
| [AI-ISS084-RC4-T05](../docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#ai-iss084-rc4-t05) | 产品适用性、生成事实授权与 R30 | in-review |
| [BE-ISS084-RC4-T06](../docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#be-iss084-rc4-t06) | 偏离追溯、目视信函与 Word 保真 | in-review |
| [QA-ISS084-RC4-T07](../docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#qa-iss084-rc4-t07) | 离线集成独立验证与产品验收 | in-review |

PRD 业务范围不扩张；正式提交门禁和权限保持；ROADMAP 与 ARCHITECTURE 经本轮逐卡复核，阶段交付记录描述具体影响。

设计补充：[rc4 收敛设计](../docs/superpowers/specs/2026-12-29-iss084-rc4-convergence.md)。

本地六个开发任务主要收敛已为 in-review。QA 受影响复跑 791/791，PD 阶段性部分通过（均 in-review）：[阶段 QA](../docs/testing/iss084-rc4-qa-verification.md)；[PD](../docs/testing/iss084-rc4-pd-review.md)。尚不可放行真实递交。

## rc4 PR #91 / #92 二轮评审修复（2026-12-29）

原 #91 CI 5/5 后收到四项审查；原 #92 后端 15 项、MySQL 1 项失败并收到三项审查。按对应 T01～T07 原任务完成离线修复和回归，重点保护续写范围、当前租约/定位、物理评分行、正文版本及逐位置放行；不扩张业务范围、不降低正式门禁。详见[二轮验证](../docs/testing/iss084-rc4-review-repair-verification.md)。新 CI 未验证、真机未复验，保持 in-review。

### 第三轮审查

#91 新审查为重复标题定位；#92 原修后后台完整 CI 20 项失败（19 项历史快照兼容、1 项目录确认空身份），另评分表上下文边界及重复报告已放行警告的复核。按原任务范围修复并跑完整离线回归，不降低授权、来源证明、写入版本或正式门禁。[三轮验证记录](../docs/testing/iss084-rc4-review-repair-verification.md)；维持 in-review。

## RC5：现场质量收敛、双锚点与事实证据（2026-12-29）

PM 批准实施。基线 main@88c0a08，PR #91/#92 已合入；RC4 单样本用户报告仍不放行；真实原始证据/部署 SHA 待核查。分阶段开发，正式门禁不降低，不访问或修改现场服务器。多租户合法独立隔离另立需求，不实施协同投标规避检查。

| Task | 范围 | 状态 |
|---|---|---|
| [FE-ISS084-RC5-T01](../docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#fe-iss084-rc5-t01) | 编辑器加载与草稿状态隔离 | in-review |
| [BE-ISS084-RC5-T02](../docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#be-iss084-rc5-t02) | 敏感日志与安全诊断 | in-review |
| [BE-ISS084-RC5-T03](../docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#be-iss084-rc5-t03) | 来源义务清册与分流 | in-review |
| [AI-ISS084-RC5-T04](../docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#ai-iss084-rc5-t04) | 结构化事实承诺判定与 R30 | in-review |
| [BE-ISS084-RC5-T05](../docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#be-iss084-rc5-t05) | 全文件理解与双锚点目录 | in-review |
| [AI-ISS084-RC5-T06](../docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#ai-iss084-rc5-t06) | RAG 数据完整性、状态与适用性 | in-review |
| [BE-ISS084-RC5-T07](../docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#be-iss084-rc5-t07) | 同源偏离、追溯、目视及输出 | in-review |
| [INT-ISS084-RC5-T08](../docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#int-iss084-rc5-t08) | 性能与请求投影 | in-review |
| [QA-ISS084-RC5-T09](../docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#qa-iss084-rc5-t09) | 集成验收及四样本终验 | in-review |

PRD/ROADMAP/ARCHITECTURE 影响：对既有生成、检验、编辑与输出主链路做质量与可靠性收敛，暂不扩大产品范围。

设计依据：[RC5 现场质量与双锚点实施设计](../docs/superpowers/specs/2026-12-29-iss084-rc5-field-convergence.md)。

阶段质量：八张开发卡 in-review。原 main 浏览器自动 dirty/草稿问题已有红绿对照，本章问题读取本地合成五次暖 GET 中位约 1189→91 ms；源、承诺、双锚点、检索、输出经过合成定向。独立 [QA](../docs/testing/iss084-rc5-qa-stage.md) 与 [PD](../docs/testing/iss084-rc5-pd-review.md) 不建议 PM done。完整 CI/MySQL、模型、四样本和 Word 真机尚不可放行。

## RC5 PR #93 Devin Review 边界回归（2026-12-30）

旧候选 `d46892e` 的远端 CI 5/5 完成（后端 2913 passed / 58 skipped、MySQL 47/47、前端 857/857、E2E 65 passed / 1 skipped）。同一候选随后收到三项审查：已按标段条件豁免的驻场义务因物理锚未同步豁免而阻断、无子项的短显性服务清单误认结构标题、合法二/三季度完整付款计划因固定四季度假设被正式门禁拒绝。登记在原 T03/T05 与 T04/T07；继续 in-review，修复后重新完整 CI。不得降低未豁免义务、来源歧义、付款一致性与正式导出门禁；没有现场部署授权。

三项已在原任务内修复，来源独立组合 143/143、最终 Claim/正式门禁专项 50/50、完整 CI 待复跑；验收详见 [RC5 验证记录](../docs/testing/iss084-rc5-field-verification.md)。

## RC5 PR #93 第二批 Devin Review 与 CI 路由回归（2026-12-30）

基线 PR head `97361359`，用户提供六项新增审查并授权修复 CI。来源 T03/T05：驻场豁免不得跨越独立质保义务；具有“需”动作约束的父级不得因子项存在而消失。付款 T04/T07：同一表重复支付行须阻断，仅结构化边界才能重启计划；正文内付款引用不应拆分或冒充完整计划；空格隔开的列表短横线应与明确负号区分；结算准确率等质量指标不应进入付款向量。T01/T09：完整离线 CI run 52562428750 三项通过、E2E 路由失败、Backend 被取消；CI 错误快照显示浏览器 URL 已回到覆盖视图但页面仍是工作台。须定位历史导航路由状态不一致，保留选中标签与端到端断言。所有修复沿用原任务与权限、当前来源、正式门禁；不改业务范围、里程碑、持久化或接口契约，保持 in-review，不部署。

Backend 取消的日志核验：本次 pytest 已到 95%，尚无失败断言，作业在 30 分钟硬上限处被取消；原首轮 pytest 21:38 完成。CI 保留全部测试、HTTP、T06 及 OpenAPI，不更改任何测试超时/断言；作业总预算适当提高并输出最慢用例，便于量化后续优化。

## RC5 合并后 CI 目录确认竞态修复（2026-12-30）

main@6618766 的 push offline-check 52579485181：Backend、MySQL、前端、治理均成功；ISS064 串行 E2E 在实际编辑台确认目录处超时（63 passed、1 skipped，后续5项未执行）。失败现场仍为可操作的「确认目录」，服务端日志未收到 POST /plan；需排查编辑器正文读取、静默首次取锁以及目录准备动作互斥时的短暂可点击状态，保证用户点击不被默默丢弃。沿用 FE-ISS084-RC5-T01 / QA-ISS084-RC5-T09，不降低目录确认、权限、租约或正式门禁，保持 in-review。仅合成离线修复。
重复定向时另发现解析目录草稿已持久化而解析任务尚在最后收尾的瞬态，E2E 人工矩阵确认先于任务终态，If-Match 返回 409 VERSION_CONFLICT（current_revision=6）；保留后端版本冲突保护，界面草稿就绪提示与确认动作等待本地进度及工作区任务终态，E2E 必须确认真实成功终态并读取最新版本后再逐条确认，禁止盲目重试或绕过 CAS。

最终本地候选前端861/861、完整ISS064两轮14/14，构建/治理/diff通过。详见[RC5验证](../docs/testing/iss084-rc5-field-verification.md)。等待独立热修PR完整CI。
