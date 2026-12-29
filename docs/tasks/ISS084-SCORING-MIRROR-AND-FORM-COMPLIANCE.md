为什么有这个文件：把 ISSUE-084 已拍板定稿的架构设计拆成 PR-0～PR-5 六张可验收任务卡，明确各卡范围、依赖、文件互斥边界与禁止事项。

它解决什么问题：避免实施时偏离定稿设计、Wave 1 四个并行智能体在共享契约与治理索引上产生合并冲突、或提前写后续 PR 的业务代码。

# ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE：评分镜像结构、评委纸质翻阅目视可达性与招标形式要求三段管线任务卡

| 项目 | 内容 |
|---|---|
| 关联 Issue | [ISSUE-084](../../issues/ISSUE-084.md) |
| 登记日期 | 2026-12-21 |
| 版本 | contracts-and-stubs-r1 |
| 基线 | origin/main @ af121f8（PR #80 合入后，mergeCommit 4501d26，树与 af121f8 完全一致） |
| 分支 | `feat/iss-084-pr0-contracts-and-stubs`（PR-0） |
| 设计真源 | [2026-12-21 ISSUE-084 架构设计与多智能体并行实施计划（定稿）](../superpowers/specs/2026-12-21-iss084-architecture-design.md) |

通用约束：100% 跨行业通用，严禁真实客户/项目专名、行业分支硬编码进代码；形式模板识别严禁按固定标题名硬匹配；不改 `ragflow_client.py` 连接/鉴权/请求方式与 `${company_id}::` 租户前缀；接口只增不删一个版本，`export_openapi.py --check` 零漂移；`workflow_orchestrator.py` 全波次零行修改（守 350 行门禁）；不改 `frozen_error_codes.py`；逐文件暂存；各卡状态最高 `in-review`，`done` 须 QA 签署 + PD 验收 + PM 确认；不提交 `.audit/`、`nul`、`probe_state.json`、`frontend/web/test-results/`；严禁触碰或部署 `192.168.35.17` / `192.168.35.19`；全部 PR 合入 main 后统一发版 `.17`；系统永不自动产出 `deviate`；不做数据库批量迁移，新字段读时补默认。

<a id="contract-iss084-t00"></a>
## CONTRACT-ISS084-T00：PR-0 契约冻结、共享锚点底座与治理预注册

| 项目 | 内容 |
|---|---|
| Task ID | CONTRACT-ISS084-T00 |
| 状态 | in-review |
| 输入 | origin/main @ af121f8（PR #80 合入后）；定稿设计 §1.3、§2、§6、§7.1 |
| 目标 | 冻结 `workflow_schemas.py` / `demo-v1.json` / `types.ts` 全部新增可选契约字段；落盘 `section_refs.py` 共享锚点底座；扩充 `tech_vocab.json` 缩写词表；spec/Issue/任务卡/治理索引与 T00～T05 文档桩一次性预注册，消除 Wave 1 合并冲突 |
| 涉及路径 | `docs/superpowers/specs/2026-12-21-iss084-architecture-design.md`、`issues/ISSUE-084.md`、`docs/tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md`、`backend/bid-core/icg/domain/workflow_schemas.py`、`spec/openapi/demo-v1.json`、`frontend/web/src/shared/types.ts`、`backend/bid-core/icg/domain/section_refs.py`（新）、`backend/bid-core/icg/taxonomy/tech_vocab.json`、`tests/backend/test_iss084_section_refs.py`（新）、`docs/delivery/CONTRACT-ISS084-T00.md`、`docs/code/CONTRACT-ISS084-T00.md`、`docs/testing/iss084-t00-verification.md`、T01～T05 delivery/code/testing 文档桩、`docs/DOCUMENT_INDEX.md`、`docs/TASK_BOARD.md`、`docs/PROJECT_STATUS.md`、`issues/index.md` |
| 验收 | AC-01～AC-08（见 Issue）；20 例锚点单测全绿；OpenAPI/治理/前端 lint 门禁实跑 |
| 依赖 | ISSUE-083 PR-3（PR #80，已合入 main@4501d26） |
| 对应提交 | 契约冻结与锚点底座 + 治理预注册 |

边界与禁令（本卡专属）：
- 严禁修改 `domain/workflow_orchestrator.py`、`frozen_error_codes.py`、`infra/ragflow_client.py` 与本标 tender 临时库。
- 严禁抢跑 Wave 1 业务代码：不改 `scoring_table.py`、`technical_outline.py`、`redline_board.py`、`export_service.py` 等 Wave 1 独占文件。
- 严禁修改 ISSUE-073～083 状态；本卡最高 `in-review`。
- `workflow_schemas.py` 全部新字段必须带安全默认值，读时向后兼容旧快照，零数据库迁移。

<a id="be-iss084-t01"></a>
## BE-ISS084-T01：PR-1 评分五件套层级树 + 形式模板语义分流 + 评分 2 尾项

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS084-T01 |
| 状态 | in-review |
| 输入 | 定稿设计 §2.1、§2.2、§3 全部；CONTRACT-ISS084-T00 合入 main |
| 目标 | `parse_criteria_hierarchy` 单格内嵌层级子项解析（四族序号 + 防误拆守卫）；五件套抽取（required_phrases/remarks_constraints/cross_references/evidence_format/grading_rubric）；`form_template_extract.py` 格式区语义分流（列角色语义识别，零表名硬编码）；评分备注硬约束自动桥接 `form_requirements`；收口评分 2 尾项（双分部去重保留 volume、细分类别商务行不丢分部） |
| 涉及路径 | `domain/scoring_table.py`、`domain/form_template_extract.py`（新）、`domain/technical_clause_extract.py`、`domain/technical_model_extract.py`、`domain/technical_digest.py`、`domain/tender_orchestrator.py`、`tests/backend/test_iss084_scoring_five_pack.py`（新）、`tests/backend/test_iss084_form_template_extract.py`（新） |
| 验收 | 设计 §7.3 定向套件 + §7.4 指标 1/2；受影响回归 0 failed |
| 依赖 | CONTRACT-ISS084-T00 |

边界与禁令（本卡专属）：
- 严禁修改 `workflow_schemas.py`、`spec/openapi/demo-v1.json`、`frontend/web/src/shared/types.ts`、`docs/DOCUMENT_INDEX.md`、`docs/TASK_BOARD.md`（PR-0 已冻结/预注册）。
- 与 T02/T03/T04 生产文件零交集；文档只覆写本卡专属 `docs/delivery/BE-ISS084-T01.md`、`docs/code/BE-ISS084-T01.md`、`docs/testing/iss084-t01-verification.md`。
- 格式区提取必须复用 `technical_clause_extract.format_zone_offsets`，不维护第二套格式区起止正则。

<a id="be-iss084-t02"></a>
## BE-ISS084-T02：PR-2 评分镜像大纲 + 蓝图体裁/篇幅预算 + L2 分体裁目视锚定 Prompt

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS084-T02 |
| 状态 | in-review |
| 输入 | 定稿设计 §2.3、§4.1、§4.2、§4.3；CONTRACT-ISS084-T00 合入 main |
| 目标 | `scoring_mirror_outline.py` 评分镜像大纲（默认 scoring_mirror，无细分表优雅回退 topic 并写透明原因）；蓝图体裁调度（rendering_genre/form_template_id）与 15% 结构余量篇幅预算（65% 分值权重 + 35% 条款密度平方根阻尼）；L2 分体裁 Prompt（narrative 目视锚点 P1 块、commitment_letter 信函四段结构）；`replace_outline` 按 task_id 继承体裁元数据防保存冲空 |
| 涉及路径 | `domain/scoring_mirror_outline.py`（新）、`domain/technical_outline.py`、`domain/technical_digest_outline.py`、`domain/outline_orchestrator.py`、`domain/technical_blueprint.py`、`domain/technical_section_prompt.py`、`domain/technical_volume.py`、`domain/generation_orchestrator.py`、`tests/backend/test_iss084_scoring_mirror_outline.py`（新）、`tests/backend/test_iss084_genre_prompt_and_budget.py`（新） |
| 验收 | 设计 §7.3 定向套件 + §7.4 指标 3/4；受影响回归 0 failed |
| 依赖 | CONTRACT-ISS084-T00 |

边界与禁令（本卡专属）：
- 同 T01 共享热点禁令；`technical_volume.py` 中偏离表渲染调用采用鸭子类型软解耦（deviation_renderer 不存在时回退既有 markdown_table），不与 T03 产生合入顺序依赖。
- 严格保持 `enforce_leaf_mounts`「父章不直接挂任务」不变量；存量已确认项目读时推断 `outline_mode="topic"`，绝不强行重排覆盖用户已确认旧目录。

<a id="be-iss084-t03"></a>
## BE-ISS084-T03：PR-3 确定性偏离表 + Word《评标索引表》PAGEREF + 导出结构 QA 与原子落盘

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS084-T03 |
| 状态 | in-review |
| 输入 | 定稿设计 §4.4、§4.5、§5.2；CONTRACT-ISS084-T00 合入 main |
| 目标 | `deviation_renderer.py` 偏离表确定性装配（列语义角色精确路由 + SSOT 单向提炼 + 零自动负偏离 + `[[ref:task_id]]` 锚点）；`scoring_index_docx.py` 卷首《评标索引表》（`_Sec_*` 稳定书签 + PAGEREF 动态页码 + 混合项双链 + 商务/价格分册指引）；`cross_dedupe` 静态节号升级动态锚点；`export_qa.py` 结构 QA（标题连续性/防跳号/表格占位符/孤立拉丁词四层白名单豁免）；`blob_store` `.tmp`→QA→`os.replace` 原子落盘；`export_sanitizer` 成对闭合粗体保留修复；`inject_scoring_scorecard` 局部补丁退役收口 |
| 涉及路径 | `domain/deviation_renderer.py`（新）、`domain/scoring_index_docx.py`（新）、`domain/export_qa.py`（新）、`domain/cross_dedupe.py`、`domain/export_service.py`、`domain/export_batch.py`、`domain/export_sanitizer.py`、`infra/docx_style.py`、`infra/docx_markdown.py`、`infra/blob_store.py`、`tests/backend/test_iss084_deviation_and_index_docx.py`（新）、`tests/backend/test_iss084_export_qa_atomic.py`（新） |
| 验收 | 设计 §7.3 定向套件 + §7.4 指标 5/6/7；受影响回归 0 failed |
| 依赖 | CONTRACT-ISS084-T00 |

边界与禁令（本卡专属）：
- 同 T01 共享热点禁令；孤立拉丁词检查定级为 QA 审计提示而非导出硬阻断；四层白名单（全大写工程标识符/product_family/tech_vocab 缩写表/本标原文动态词表）单测强制覆盖 `MON_GET_DATABASE`/`SQL0964C`/`APT_CONFIG_FILE`/`SLA`/`CMDB`/`RTO`/`RPO` 零误报。
- 偏离表核心实质性条款禁止模型擅自判定负偏离（继承 AGENTS.md SSOT 红线）。

<a id="be-iss084-t04"></a>
## BE-ISS084-T04：PR-4 红线台目视/形式/断链扩展 + PR #80 其余 5 尾项收口

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS084-T04 |
| 状态 | in-review |
| 输入 | 定稿设计 §5.1、§5.3；CONTRACT-ISS084-T00 合入 main |
| 目标 | 红线台新增 `scoring_phrase_missing`/`scoring_visual_buried`/`form_compliance_invalid`/`form_seal_packaging` 四类根因聚合（按小节/全书聚合绝不刷屏）；收口 5 尾项：`recheck_chapter` 保留整卷约束缺口、evidence_gate 绑定租户工商全称与自有证书、partner_entity_id 按实体分组佐证、保存事实表失效核验缓存、跨节响应时间复用 metric_slots 兼容判定 |
| 涉及路径 | `domain/redline_board.py`、`domain/evidence_gate.py`、`domain/human_queue.py`、`domain/technical_fact_sheet.py`、`domain/technical_verifier.py`、`tests/backend/test_iss084_redline_visual_and_form.py`（新）、`tests/backend/test_iss084_pr80_leftovers.py`（新） |
| 验收 | 设计 §7.3 定向套件 + §7.4 指标 8；受影响回归 0 failed |
| 依赖 | CONTRACT-ISS084-T00 |

边界与禁令（本卡专属）：
- 同 T01 共享热点禁令；红线台三栏结构不变，只新增根因码；前端标签映射由 T05 统一收口。
- metric_slots 兼容判定必须与 `redline_board._collect_numeric_conflicts` 100% 同口径。

<a id="fe-int-iss084-t05"></a>
## FE-INT-ISS084-T05：PR-5 前端镜像/主题切换、体裁徽标、红线台新标签与全链路合龙

| 项目 | 内容 |
|---|---|
| Task ID | FE-INT-ISS084-T05 |
| 状态 | in-review |
| 输入 | 定稿设计 §7.1；BE-ISS084-T01～T04 全部合入 main |
| 目标 | 编辑台目录编排增加「评分镜像 \| 主题编排」切换与体裁/分值轻量徽标（Layout First 克制表达）；`saveDirectory` 透传 `rendering_genre`/`form_template_id`/`scoring_item_id`；解析页只读分类树增加「形式与格式要求」折叠组；红线台四个新根因中文标签映射；全链路端到端集成测试（解析 → 镜像大纲 → 分体裁生成 → 红线台 → 导出《评标索引表》结构 QA）；统一刷新看板/状态/Issue 至 in-review |
| 涉及路径 | `frontend/web/src/editor/EditorPage.tsx`、`frontend/web/src/project/ParseTab.tsx`、`frontend/web/src/project/coverage-quality-core.ts`、集成测试、`docs/TASK_BOARD.md`、`docs/PROJECT_STATUS.md`、`issues/ISSUE-084.md` |
| 验收 | 设计 §7.3 定向套件 + §7.4 全部 8 项指标；`pnpm --dir frontend/web lint` 与 `pnpm --dir frontend/web test` 通过 |
| 依赖 | BE-ISS084-T01、BE-ISS084-T02、BE-ISS084-T03、BE-ISS084-T04 |

边界与禁令（本卡专属）：
- 严格践行 Layout First：不堆砌次级标签与说明文字；仅在确认 T01～T04 全部合入 main 后开工，避免半链路接通。

## 交付与门禁（各卡通用）

1. 新增 `tests/backend/test_iss084_*.py`（跨行业合成用例），并实跑 ISS076～083 受影响回归。
2. 实跑 OpenAPI check、治理检查、治理测试、`git diff --check`；前端受影响时实跑 `pnpm --dir frontend/web test` 与 lint；本地定向单轮严格 5 分钟内，全量回归交 GitHub CI。
3. 补齐 delivery/code/testing（覆写 PR-0 预建桩），最高 `in-review`。
4. 普通推送并创建 PR，不自动合并；严禁触碰或部署 `192.168.35.17` / `192.168.35.19`。

## rc3 Part 2 补充收口（2026-12-28）

T01 上游回归；T02 生成素材/Prompt/承诺准入与子项锚点；T03 偏离表和内审稿回执；T04 红线台及 SLA 诊断；T05 深链接骨架与技术单卷形式要求。共用 [rc3 Part 2 验证记录](../testing/iss084-rc3-part2-verification.md)，保留原任务卡及交付状态 in-review。

PR #90 第二轮 Devin Review：T01 评分缺格与期限折行、T02 数值及来源准入、T03 偏离日历域、T04 报告 SLA 动作绑定；两项旧意见复核。状态与原任务验收边界不变，证据见同一验证记录。

## rc4 四样本终验根因收敛（2026-12-29，PM 确认）

基线 main@76bb6fd，rc3 已合入。本地合成开发与离线验证；禁止实际测试环境连接、部署、自动合并、强推；不得提交任何真实客户原件、正文、日志及现场产物。共享热点由主 Agent 协调。ISSUE-083/084 不关闭。

<a id="fe-iss084-rc4-t01"></a>
### FE-ISS084-RC4-T01：前端质检锚点、防呆、请求协调与性能基线

| 项目 | 内容 |
|---|---|
| Task ID | FE-ISS084-RC4-T01 |
| 状态 | in-review |
| 输入/依赖 | rc3 main / FE-INT-ISS084-T05 |
| 目标与验收 | 真实段落标记与双向定位；版本/权限/草稿防误操作；减重复读取、受控长文渲染；E2E/性能记录 |
| 验收限制 | 合成与离线证据独立记录，真实四样本与 QA/PD/PM 验收未通过前最高 in-review |

<a id="be-iss084-rc4-t02"></a>
### BE-ISS084-RC4-T02：状态契约、事实变更失效与导出门禁

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS084-RC4-T02 |
| 状态 | in-review |
| 输入/依赖 | rc3 main / BE-ISS084-T04 |
| 目标与验收 | 统一当前有效确认、检查快照与核验失效；409 原句与 fail-closed；R31 交付物误报回归 |
| 验收限制 | 合成与离线证据独立记录，真实四样本与 QA/PD/PM 验收未通过前最高 in-review |

<a id="be-iss084-rc4-t03"></a>
### BE-ISS084-RC4-T03：来源清册、全卷评分三分流与形式解析

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS084-RC4-T03 |
| 状态 | in-review |
| 输入/依赖 | rc3 main / BE-ISS084-T01 |
| 目标与验收 | 原表物理行来源、商务/价格计分、去重、失败亦保留 digest；形式标题/非强制句回归 |
| 验收限制 | 合成与离线证据独立记录，真实四样本与 QA/PD/PM 验收未通过前最高 in-review |

<a id="be-iss084-rc4-t04"></a>
### BE-ISS084-RC4-T04：可行容量规划及模式状态

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS084-RC4-T04 |
| 状态 | in-review |
| 输入/依赖 | rc3 main / BE-ISS084-T02 |
| 目标与验收 | 镜像原评分结构保留；确定性扩叶/分配、覆盖与负载约束、失败不假成功、正文迁移 |
| 验收限制 | 合成与离线证据独立记录，真实四样本与 QA/PD/PM 验收未通过前最高 in-review |

<a id="ai-iss084-rc4-t05"></a>
### AI-ISS084-RC4-T05：产品适用性、生成事实授权与 R30

| 项目 | 内容 |
|---|---|
| Task ID | AI-ISS084-RC4-T05 |
| 状态 | in-review |
| 输入/依赖 | rc3 main / BE-ISS084-T02 |
| 目标与验收 | 适用性硬过滤在消费前；按动作/对象/范围/evidence 限制事实与承诺；合法培训数值保真；工程参考分级 |
| 验收限制 | 合成与离线证据独立记录，真实四样本与 QA/PD/PM 验收未通过前最高 in-review |

<a id="be-iss084-rc4-t06"></a>
### BE-ISS084-RC4-T06：偏离追溯、目视信函与 Word 保真

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS084-RC4-T06 |
| 状态 | in-review |
| 输入/依赖 | rc3 main / BE-ISS084-T03 |
| 目标与验收 | 从本标正文和有效事实提炼；缺口不得冒充响应；评分锚点与承诺函体裁；上下游净化不破坏技术符号 |
| 验收限制 | 合成与离线证据独立记录，真实四样本与 QA/PD/PM 验收未通过前最高 in-review |

<a id="qa-iss084-rc4-t07"></a>
### QA-ISS084-RC4-T07：离线集成独立验证与产品验收

| 项目 | 内容 |
|---|---|
| Task ID | QA-ISS084-RC4-T07 |
| 状态 | in-review |
| 输入/依赖 | T01～T06 变更集成 |
| 目标与验收 | 全量 CI、OpenAPI、治理；QA/PD 独立记录；真实环境须 PM 单独授权 |
| 验收限制 | 合成与离线证据独立记录，真实四样本与 QA/PD/PM 验收未通过前最高 in-review |

### rc4 二轮审查（对应已有 T01～T07）

按原任务卡修复 PR #91/#92 审查及 CI 失败，验收和限制见 [二轮验证](../testing/iss084-rc4-review-repair-verification.md)。各任务保持 in-review，待新远端 CI 及真实环境验收。

### 第三轮审查与 CI 复跑

沿用原 T01～T07 任务，履行重复标题写入边界、历史输入兼容与真实评分来源的修复，保留警告精确放行和版本保护。[三轮验证](../testing/iss084-rc4-review-repair-verification.md)，状态 in-review。

## RC5 现场质量收敛（2026-12-29，PM 批准实施）

基线 main@88c0a08，#91/#92 已合入。现场 RC4 现象来自用户报告，完整原始审计与实际部署版本尚未复核。仅合成数据开发；现场诊断须另行授权，禁止部署、自动合并及强推。

<a id="fe-iss084-rc5-t01"></a>
### FE-ISS084-RC5-T01：编辑器加载与草稿状态隔离

| 项目 | 内容 |
|---|---|
| Task ID | FE-ISS084-RC5-T01 |
| 状态 | in-review |
| 输入/依赖 | main@88c0a08 |
| 目标与验收 | 不写入原稿的 hydration；真编辑、撤销、草稿恢复、定位及租约正反例；历史导航并发时 URL、权限及页面状态一致；首次加载和自动取锁期间目录操作不发生短暂可点击及静默丢失 |
| 验收限制 | 合成验证不等于生产；最高 in-review |

<a id="be-iss084-rc5-t02"></a>
### BE-ISS084-RC5-T02：敏感日志与安全诊断

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS084-RC5-T02 |
| 状态 | in-review |
| 输入/依赖 | main@88c0a08 |
| 目标与验收 | HTTP/SSE/模型异常日志和结构化诊断：无身份令牌或客户正文；保留可排障信息 |
| 验收限制 | 合成验证不等于生产；最高 in-review |

<a id="be-iss084-rc5-t03"></a>
### BE-ISS084-RC5-T03：来源义务清册与分流

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS084-RC5-T03 |
| 状态 | in-review |
| 输入/依赖 | main@88c0a08 |
| 目标与验收 | 显性清单、付款质保频次及范围、评分清册与表单来源；合成原文覆盖与去重；独立质保不继承驻场豁免，有强制动作的父义务不丢失 |
| 验收限制 | 合成验证不等于生产；最高 in-review |

<a id="ai-iss084-rc5-t04"></a>
### AI-ISS084-RC5-T04：结构化事实承诺判定与 R30

| 项目 | 内容 |
|---|---|
| Task ID | AI-ISS084-RC5-T04 |
| 状态 | in-review |
| 输入/依赖 | main@88c0a08 |
| 目标与验收 | 数值动作对象日历条件绑定、付款向量与质保、未授权承诺警示、R30执行覆盖；付款计划结构边界、付款语义及符号正反例 |
| 验收限制 | 合成验证不等于生产；最高 in-review |

<a id="be-iss084-rc5-t05"></a>
### BE-ISS084-RC5-T05：全文件理解与双锚点目录

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS084-RC5-T05 |
| 状态 | in-review |
| 输入/依赖 | BE-ISS084-RC5-T03 |
| 目标与验收 | 评分第一、清单第二，容量可行、完整覆盖、保留旧稿和版本，失败有诊断；父义务与豁免边界按原文来源核验 |
| 验收限制 | 合成验证不等于生产；最高 in-review |

<a id="ai-iss084-rc5-t06"></a>
### AI-ISS084-RC5-T06：RAG 数据完整性、状态与适用性

| 项目 | 内容 |
|---|---|
| Task ID | AI-ISS084-RC5-T06 |
| 状态 | in-review |
| 输入/依赖 | W0 独立现场诊断待授权 |
| 目标与验收 | 本地登记与实际远端数据区分；超时/404/过滤原因明确，不越租户、产品 |
| 验收限制 | 合成验证不等于生产；最高 in-review |

<a id="be-iss084-rc5-t07"></a>
### BE-ISS084-RC5-T07：同源偏离、追溯、目视及输出

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS084-RC5-T07 |
| 状态 | in-review |
| 输入/依赖 | T03/T04/T05 |
| 目标与验收 | 逐义务共享响应判断、正式门禁、原句、Word 保真与真实评分锚点；重复付款行及不合法支付仍硬阻断 |
| 验收限制 | 合成验证不等于生产；最高 in-review |

<a id="int-iss084-rc5-t08"></a>
### INT-ISS084-RC5-T08：性能与请求投影

| 项目 | 内容 |
|---|---|
| Task ID | INT-ISS084-RC5-T08 |
| 状态 | in-review |
| 输入/依赖 | T01/W0 真实基准待取证 |
| 目标与验收 | 分阶段定位开销；保存/质量状态/授权一致；正式 SLO 待实测 |
| 验收限制 | 合成验证不等于生产；最高 in-review |

<a id="qa-iss084-rc5-t09"></a>
### QA-ISS084-RC5-T09：集成验收及四样本终验

| 项目 | 内容 |
|---|---|
| Task ID | QA-ISS084-RC5-T09 |
| 状态 | in-review |
| 输入/依赖 | T01～T08 |
| 目标与验收 | 离线全门禁；完整后端用例运行、前进/后退真实浏览器路由回归；实际模型、MySQL、Word、四样本及 QA/PD，现场另行授权 |
| 验收限制 | 合成验证不等于生产；最高 in-review |
