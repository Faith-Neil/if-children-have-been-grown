为什么有这个文件：解释 FE-INT-ISS084-T05 的实现要点、关键数据流与跨卡集成修复，供复核者对照源码而不是只看测试绿灯。

它解决什么问题：说明前端契约、镜像大纲元数据、形式要求展示、红线台根因、评标索引与导出锚点如何在同一条生产链路中衔接，避免把多套旁路逻辑误认为端到端合龙。

# FE-INT-ISS084-T05 代码说明

| 项目 | 内容 |
|---|---|
| Task ID | FE-INT-ISS084-T05 |
| 状态 | in-review |
| 关联 Issue | [ISSUE-084](../../issues/ISSUE-084.md) |
| 任务卡 | [ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE](../tasks/ISS084-SCORING-MIRROR-AND-FORM-COMPLIANCE.md#fe-int-iss084-t05) |
| 设计真源 | [2026-12-21 ISSUE-084 架构设计与多智能体并行实施计划（定稿）](../superpowers/specs/2026-12-21-iss084-architecture-design.md) |
| 分支 | `feat/iss-084-pr5-frontend-and-e2e-convergence` |
| 基线 | `origin/main @ de03f59` |

## 1. 总体数据流

本卡没有把端到端测试写成一套绕过生产逻辑的假流水线。真实链路按以下单向数据流合龙：

1. 招标文件页经 `extract_form_requirements` / `apply_technical_extract` 分流评分行、偏离表模板、承诺函模板、签章封装与电子版要求；
2. `build_digest` 只把 `scoring_volume == "technical"` 的评分行纳入技术 digest，同时保留五件套、子项、目视短语与评分量规；
3. `plan_technical_outline` 在 `scoring_mirror` 模式下生成评分镜像树，叶子节携带 `rendering_genre`、`form_template_id`、`scoring_item_id`、分值与篇幅预算；
4. L2 生成按体裁选择 Prompt：叙述节强调评分目视锚点，承诺函按称呼、正文承诺、结束语、签章栏生成，应答表按确定性表格渲染；
5. 红线台读同一确认目录和正文，分别产出评分目视、形式合规、签章封装与内部断链根因；
6. 导出层先净化内部标记但保留 `[[ref:task_id]]` 动态锚点，`docx_render_options` 再提供确认节号映射，最终由 docx 渲染为 `_Sec_*` 书签、Word 原生 hyperlink 与 `PAGEREF`；
7. 卷首《评标索引表》把技术评分行链接到技术正文锚点，把商务/价格评分行指引到对应分册。

## 2. Commit 1：Wave 1 跨卡集成修复

提交 `26738be` 的重点不是新增第三轨，而是把四个后端 PR 之间的接缝补齐：

- `tender_orchestrator._refresh_technical_outline_unlocked`：锁外草稿拷贝现在携带 `form_requirements` 与 `outline_mode_preference`；写回草稿时保留 `outline_mode` / `outline_mode_reason`。否则生产模型环境下一次普通刷新就会丢镜像体裁节。
- `technical_digest.recover_scoring_table_rows` 与评分法检测排除 `superseded_by` 文件页，防止旧版招标文件的废止评分行复活。
- 评分五件套从 digest 到镜像大纲再到 L2 Prompt 透传，不在中间层被扁平化。
- `scoring_table` / `scoring_mirror_outline` 对纯权重汇总表保守处理：没有评审细则时不能仅凭 `60 / 10 / 30` 触发镜像。
- `technical_volume._inline_table_already_rendered` 用确认目录 `outline_heading_markers` 判定真实节边界，避免嵌套二级偏离表被内部 markdown 标题截断后重复导出。
- `form_template_extract` 对模板桶深拷贝、共享模板评分链取并集、相邻信函只回退未认领碎片，防止跨文件污染与幽灵模板。
- `export_sanitizer` / `export_service` 把「需要核对」清理限定为独立标记行或显式括号注记；商务章显式无编号标题仍转为原生 Word 标题。
- `evidence_gate` 放行介词开头的租户完整工商主体持证句式，同时不改变合作方持证主体核验。

## 3. Commit 2：共享契约与前端集成

### 3.1 `paragraph_index: int | None`

卷级人工问题在存储层本来就没有段落位置。PR-4 临时用 `-1` 序列化只是兼容哨兵，会让前端显示「第 0 段」并把不同卷级问题错并为同段。本卡把 `workflow_schemas.py`、`human_queue.py` 与前端渲染统一升级为 nullable：

- 后端 API 明确输出 `null`；
- 前端 `paragraphScopeLabel(null/undefined)` 显示「整卷范围」；
- `sameParagraphIssues` 不再把两个 `null` 当作同一段落合并；
- OpenAPI 与 `shared/types.ts` 同步。

### 3.2 一级章无点号引用与导语定位

`section_refs.scan_internal_section_refs` 新增单数字顶层章引用扫描，能识别「详细流程见第 4 节。」；外部文献白名单仍豁免，避免把参考文献年份或标准号误判为内部断链。

红线台对首章标题之前的导语区断链返回 `document:preamble` 定位目标。前端 Coverage/写作助手按这个目标跳转或预填，不再因为拿不到章节锚点而禁用修复按钮。

### 3.3 目录模式与体裁元数据

`outline-mode-core.ts` 把模式切换、回退原因和请求载荷抽成纯函数；`EditorPage.tsx` 只负责渲染与调用 `/plan`：

- Segmented 仅两项：`评分镜像 | 主题编排`；
- `saveDirectory` 显式携带 `rendering_genre`、`form_template_id`、`scoring_item_id`，防止确认目录时体裁元数据被白名单剥掉；
- `outline-tree.ts` 的 `outlineGenreBadge` 只给 `commitment_letter`、`deviation_table`、`structured_table` 输出轻量标签；`outlineScoreBadge` 仅在有效分值存在时显示百分比，符合 Layout First，不堆说明文字。

### 3.4 形式与格式要求折叠组

`form-requirements-core.ts` 将原始 form requirements 转成只读视图模型：

- 应答表列结构保留 raw header，同时解释语义角色；
- 承诺函提取称呼、正文强制要素、结束语和签章栏；
- 签章/封装规则压缩为每页盖章、骑缝章、公章/鲜章、签署、份数、封装、电子介质等少量可扫读项。

`ParseTab.tsx` 只消费这个视图模型并放进折叠组，不在页面组件中堆解析规则。

## 4. Commit 3：端到端合龙发现的 5 个生产缺口

### 4.1 `[[ref:task-<32hex>]]` 锚点保护

生产 task_id 本身就是 32 位 hex。`export_sanitizer` 的通用 `_HEX_ID` 清理原本会把锚点内部 hex 删掉，导出后残留 `[[ref:task-]]`，docx 层无法生成正确书签。

修复方式是在 `strip_internal_markers` 中先用 `_SECTION_REF_ANCHOR` 把完整锚点暂存为控制占位，完成引用、风险标签、hex ID 等通用清理后再恢复。这样既不放松对裸 hex chunk/document ID 的净化，也不破坏 docx 动态锚点契约。

### 4.2 信函/偏离表不参与评分目视缺失判定

`_collect_scoring_visual` 原来只按 `scoring_item_id` 找上下文。绑定 S-01 的承诺函节虽然 `rendering_genre == "commitment_letter"`，仍被按叙述评分节检查 `required_phrases`，造成 `scoring_phrase_missing` 误报。

现在该检查只跳过 `commitment_letter` 与 `deviation_table`；`narrative` 和 `structured_table` 仍按设计检查标题、编号子标题、首段前 160 字与顶置表首列。承诺函四要素、应答表列结构仍由 `form_compliance_invalid` 负责，职责边界清晰。

### 4.3 镜像结构承接不算未挂载

镜像大纲中有些评分组/子项没有以普通 requirement mount 的形式挂到叶子，而是已经由叶子结构本身承接。`build_scoring_mirror_tree` 的 validation 现在把这些 structurally covered digest refs 从 `unmounted_digest_refs` 中排除；真正没有结构承接也没有挂载的 ref 仍保留给人工池。

### 4.4 卷首索引补齐商务/价格行

`scoring_index_docx.scoring_items` 原先基本只读 digest。digest 为技术大纲服务，非技术评分行会被拦截，导致商务/价格评分行不会进入卷首索引。

现在技术叙述项仍优先取 digest（保留 S 编号与锚点映射），商务/价格项再从有效 `requirements` 补充：

- 跳过 `rejected`、`merged_into` 与已废止文件来源；
- 技术项不用矩阵行替代 digest，防止丢 S 编号；
- 按 `(volume, 去空白名称, score)` 去重；
- `response_mode` 读时按 `infer_response_mode` 推断；
- 商务行输出《商务分册》指引，价格行输出《报价文件 / 开标一览表》指引。

### 4.5 商务/价格评分事实保留但禁止技术挂载

`normalize_scoring_rows` 仍过滤技术卷客观业绩/人员量化项，避免它们进入技术写作矩阵；明确商务/价格分区的评分行携带 volume 完整保留，因为卷首索引必须能看到全量评分清单。`_filter_model_rejected_objective` 同步收窄：模型「客观/报价项」拒收只拦截技术卷客观项被规则侧补回，不再删除 business/price 索引事实。`build_response_tasks` 与 `technical_scope.scoring_volume_allows_mount` 仍会跳过商务/价格行，不会给技术正文生成假任务。

## 5. 端到端测试结构

`tests/backend/test_iss084_e2e_pipeline.py` 只有两个聚焦测试：

1. `test_iss084_cross_industry_pipeline_end_to_end`：完整合成链路，断言废止文件评分行排除、技术/商务同名评分按卷保留、评分备注承诺函回填 S 编号、镜像树顺序与子项、独立承诺函挂载、体裁 Prompt、偏离表、红线台四类根因、卷首索引、`_Sec_*` 书签、`PAGEREF`、`[[ref:...]]` 0 残留与结构 QA 0 报错。
2. `test_export_sanitizer_preserves_realistic_hex_task_anchor`：锚点保护的最小精准回归，防止未来有人把通用 hex 清理再次放到锚点恢复之前。

合成模型只替代 LLM 文本生成；解析、digest、目录、蓝图、偏离表、红线台、导出净化和 docx 渲染都走真实生产函数。

## 6. 状态与兼容性

- 不新增数据库迁移；所有新增字段继续读时兼容默认值。
- 不修改 `workflow_orchestrator.py`、`frozen_error_codes.py`、`infra/ragflow_client.py`。
- 不把 price 作为可写分册；`requirements.volume` 仍按投标分册路由归入 business，`scoring_volume == "price"` 只表示评分来源分类。
- 镜像模式失败时按 `outline_mode_reason` 回退主题编排，不用静默空目录冒充成功。

## 7. 限制

- 本地验证使用合成数据与内存/测试仓储；未连接真实 RAGFlow、内网 Qwen、生产 MySQL。
- 浏览器 E2E 只跑核心 `iss064-workflow-qc.spec.ts`；并未跑全部 Playwright spec。
- 三行业真机终验必须在合并发版后进行，本卡不提前声称生产达标。

## rc3 Part 2 补充记录（2026-12-28）

恢复深链接期间项目骨架、技术单卷形式要求共用展示。实现及定向、集成门禁详见 [rc3 Part 2 验证记录](../testing/iss084-rc3-part2-verification.md)；状态保持 in-review，不代表正式上线验收。
