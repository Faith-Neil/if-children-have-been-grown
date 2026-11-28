为什么有这个文件：登记 ISSUE-057 前端体验、视觉与响应式收口任务卡。

它解决什么问题：把主链路体验修复、设计 Token、响应式重构和 Playwright 巡检拆成可验收任务，避免只做视觉表面改动。

# FE-UX：前端体验视觉响应式收口

<a id="fe-ux-mainflow-copy"></a>

## FE-UX-MAINFLOW-COPY · 主链路体验修复与大白话转译

| 字段 | 内容 |
|---|---|
| 状态 | done |
| 估算 | 5小时 |
| 关联 Issue | [ISSUE-057](../../issues/ISSUE-057.md) |
| 依赖 | PR #52 项目列表服务端排序筛选；PR #53 后台权限收口 |
| 完成时交付 | `docs/delivery/FE-UX-MAINFLOW-COPY.md` |
| 代码解释 | `docs/code/FE-UX-MAINFLOW-COPY.md` |

范围：编辑台加载骨架与真实 SSE 撰写状态解耦；项目列表服务端排序/搜索/状态筛选；状态码、409、digest_id、failure_reason 白话映射；门禁拦截补定位或修复入口。

验收：仅真实活跃撰写任务显示“AI 正在撰写”；列表参数进请求；用户界面不见原始技术码。

<a id="fe-ux-visual-tokens"></a>

## FE-UX-VISUAL-TOKENS · 统一视觉 Token 与轻量动效

| 字段 | 内容 |
|---|---|
| 状态 | done |
| 估算 | 4小时 |
| 关联 Issue | [ISSUE-057](../../issues/ISSUE-057.md) |
| 依赖 | FE-UX-MAINFLOW-COPY 可并行 |
| 完成时交付 | `docs/delivery/FE-UX-VISUAL-TOKENS.md` |
| 代码解释 | `docs/code/FE-UX-VISUAL-TOKENS.md` |

范围：CSS 变量与 Antd theme Token；12/8/6px 圆角体系；浅灰画布、白色卡片、细腻边框和柔和阴影；150～240ms 微动效与 `prefers-reduced-motion`。

验收：主要卡片/按钮/输入/标签呈现统一圆角层次；无 Antd v5 告警；减少散落硬编码。

<a id="fe-ux-responsive-layout"></a>

## FE-UX-RESPONSIVE-LAYOUT · 多分辨率布局错位重构

| 字段 | 内容 |
|---|---|
| 状态 | done |
| 估算 | 6小时 |
| 关联 Issue | [ISSUE-057](../../issues/ISSUE-057.md) |
| 依赖 | FE-UX-VISUAL-TOKENS |
| 完成时交付 | `docs/delivery/FE-UX-RESPONSIVE-LAYOUT.md` |
| 代码解释 | `docs/code/FE-UX-RESPONSIVE-LAYOUT.md` |

范围：项目列表统计卡片断点和抽屉响应宽度；编辑台三栏窄屏折叠/抽屉化与弹层宽度上限；覆盖视图表格列宽、省略和横向滚动；知识库与后台工具栏/表格自适应。

验收：1280×720 与 960×720 无中栏挤压、横向溢出或工具栏撑爆。

<a id="fe-ux-playwright-viewports"></a>

## FE-UX-PLAYWRIGHT-VIEWPORTS · 四视口 Playwright 巡检与截图自修

| 字段 | 内容 |
|---|---|
| 状态 | done |
| 估算 | 4小时 |
| 关联 Issue | [ISSUE-057](../../issues/ISSUE-057.md) |
| 依赖 | 前三张卡完成初版 |
| 完成时交付 | `docs/delivery/FE-UX-PLAYWRIGHT-VIEWPORTS.md` |
| 代码解释 | `docs/code/FE-UX-PLAYWRIGHT-VIEWPORTS.md` |

范围：headless Chromium 覆盖工作台、项目覆盖视图、编辑台、知识库、平台/公司后台；1920×1080、1440×900、1280×720、960×720；横向溢出、交互元素遮挡、Console 错误和 Antd deprecation 检测；截图自审迭代。

验收：四视口程序化检测全部通过，关键截图留档并在 PR 描述引用。

<a id="fe-ux-streaming-render"></a>

## FE-UX-STREAMING-RENDER · 流式阶段胶囊与专属渲染画布

| 字段 | 内容 |
|---|---|
| 状态 | done |
| 估算 | 4小时 |
| 关联 Issue | [ISSUE-058](../../issues/ISSUE-058.md) |
| 依赖 | ISSUE-057 已合入 main |
| 完成时交付 | `docs/delivery/FE-UX-STREAMING-RENDER.md` |
| 代码解释 | `docs/code/FE-UX-STREAMING-RENDER.md` |

范围：移除 `.paper-wait` 不透明遮罩；等待首字显示 AI 阶段呼吸胶囊与 shimmer 骨架；首字后切换 `StreamingPaperView`，与 TipTap 共用纸面排版；实现稳定 key 的柔和渐显 chunk 与呼吸光标。

验收：`retrieve` / `deviate` / `write_section` 文案正确；无遮罩盖字；旧片段不重挂载；兼容 `prefers-reduced-motion`。

<a id="fe-ux-streaming-markdown"></a>

## FE-UX-STREAMING-MARKDOWN · 流式安全 Markdown 中间态

| 字段 | 内容 |
|---|---|
| 状态 | done |
| 估算 | 3小时 |
| 关联 Issue | [ISSUE-058](../../issues/ISSUE-058.md) |
| 依赖 | FE-UX-STREAMING-RENDER |
| 完成时交付 | `docs/delivery/FE-UX-STREAMING-MARKDOWN.md` |
| 代码解释 | `docs/code/FE-UX-STREAMING-MARKDOWN.md` |

范围：新增 `frontend/web/src/editor/streaming-markdown.ts` 纯函数，处理尾部未闭合 `**`、`<u>`、孤立 `#` 与未成型表格；未成型表格以柔和微光占位过渡。

验收：未闭合加粗/下划线不裸露原始符号；表格分隔行到达前不整块跳动；孤立 `#` 暂缓渲染；单元测试覆盖中间态与正式态。

<a id="fe-ux-streaming-handoff"></a>

## FE-UX-STREAMING-HANDOFF · 智能跟随滚动与完成无缝交接

| 字段 | 内容 |
|---|---|
| 状态 | done |
| 估算 | 4小时 |
| 关联 Issue | [ISSUE-058](../../issues/ISSUE-058.md) |
| 依赖 | FE-UX-STREAMING-RENDER、FE-UX-STREAMING-MARKDOWN |
| 完成时交付 | `docs/delivery/FE-UX-STREAMING-HANDOFF.md` |
| 代码解释 | `docs/code/FE-UX-STREAMING-HANDOFF.md` |

范围：保留 24px 自动光标跟随与用户上翻不拉回；离开底部显示半透明“定位到正在撰写”；`volume.done` 且 reveal settled 后静默写入 TipTap 并恢复 scrollTop；取消/失败回滚过渡清晰。

验收：长文滚动不强行拉回；点击定位到正在撰写平滑回底；完成后无白屏闪烁、整页回弹或 scrollTop 跳动；取消/失败正文回滚且提示明确。

<a id="fe-ux-streaming-verification"></a>

## FE-UX-STREAMING-VERIFICATION · 流式单元测试与 Playwright SSE 验收

| 字段 | 内容 |
|---|---|
| 状态 | done |
| 估算 | 4小时 |
| 关联 Issue | [ISSUE-058](../../issues/ISSUE-058.md) |
| 依赖 | 前三张流式体验卡完成初版 |
| 完成时交付 | `docs/delivery/FE-UX-STREAMING-VERIFICATION.md` |
| 代码解释 | `docs/code/FE-UX-STREAMING-VERIFICATION.md` |

范围：补齐 streaming-markdown、chunk key、text-reveal 速率与阶段映射单测；新增 Playwright SSE 模拟流验证普通段落、加粗、表格、长文滚动、完成收口、取消/失败提示。

验收：前端权威测试、TypeScript、生产构建、Playwright 流式场景与治理检查按实际结果记录；不伪造真机模型验收。

<a id="fe-ux-coverage-qc-dock"></a>

## FE-UX-COVERAGE-QC-DOCK · 覆盖视图重构为导出前质检台

| 字段 | 内容 |
|---|---|
| 状态 | in-review |
| 估算 | 4小时 |
| 关联 Issue | [ISSUE-061](../../issues/ISSUE-061.md) |
| 依赖 | PR #57 已合入 main |
| 完成时交付 | `docs/delivery/FE-UX-COVERAGE-QC-DOCK.md` |
| 代码解释 | `docs/code/FE-UX-COVERAGE-QC-DOCK.md` |

范围：改造 `frontend/web/src/project/CoverageView.tsx` 与纯逻辑拆分。顶部提供「待处理问题」（默认）、「高分评分点核对」「全部技术要求」三视图；默认按章节聚合折叠为状态卡片，展示标题、覆盖条款数、响应/确认状态、核验警示条数；展开后查看逐条要求。章节卡片内原地展示核验警示原文，并提供「跳编辑台修改该段」「已核无误，消警」「确认本节」。保留哈希防篡改、消警留痕与 PR #57 底部默认折叠的已过滤非技术/残句条款只读区。

可验证验收：

- [ ] 三聚焦视图数据口径正确，待处理问题聚合负偏离、生成失败、废标待核与未消警核验警示。
- [ ] 章节卡片默认折叠，展开后可见逐条要求；不再有同章警示重复刷屏。
- [ ] 警示原文、跳转、消警与确认操作在单元测试/浏览器巡检中可见可用。
- [ ] 底部已过滤条款只读查阅区保持默认折叠且可查阅。

<a id="fe-ux-export-qc-loop"></a>

## FE-UX-EXPORT-QC-LOOP · 导出阻断与覆盖质检台闭环

| 字段 | 内容 |
|---|---|
| 状态 | in-review |
| 估算 | 3小时 |
| 关联 Issue | [ISSUE-061](../../issues/ISSUE-061.md) |
| 依赖 | [FE-UX-COVERAGE-QC-DOCK](FE-UX.md#fe-ux-coverage-qc-dock) |
| 完成时交付 | `docs/delivery/FE-UX-EXPORT-QC-LOOP.md` |
| 代码解释 | `docs/code/FE-UX-EXPORT-QC-LOOP.md` |

范围：打通 `EditorPage.tsx` 导出链路与覆盖质检台。导出存在覆盖质检提醒或未解决阻断检查时，弹窗同时提供「去覆盖质检台处理」与「仍前往导出页（可导出内部稿）」，数量口径明确区分；覆盖质检台顶部提供清晰导出入口，质检提醒不硬阻断内部稿，形成生成 → 质检消警 → 导出闭环。不得放宽后端 `RULES_INCOMPLETE` / `CHECK_BLOCKER_EXISTS` 门禁，正式递交版阻断语义不变。

可验证验收：

- [ ] 导出引导弹窗明确区分覆盖质检提醒与检查阻断数量，并能携带过滤状态跳转。
- [ ] 质检台导出入口不被质检提醒硬禁用；内部稿可进入导出页，正式递交版仍由服务端门禁拦截。
- [ ] 单测覆盖跳转参数、数量聚合与导出门禁不放行语义。

<a id="fe-ux-editor-toolbar-fix"></a>

## FE-UX-EDITOR-TOOLBAR-FIX · 编辑台工具栏与窄屏助手修复

| 字段 | 内容 |
|---|---|
| 状态 | in-review |
| 估算 | 4小时 |
| 关联 Issue | [ISSUE-061](../../issues/ISSUE-061.md) |
| 依赖 | PR #55/#57 已合入 main |
| 完成时交付 | `docs/delivery/FE-UX-EDITOR-TOOLBAR-FIX.md` |
| 代码解释 | `docs/code/FE-UX-EDITOR-TOOLBAR-FIX.md` |

范围：移除富文本格式工具栏中重复的第二个蓝色「开始生成」按钮；将右侧 `自动保存已暂停` 与 `未保存修改` 合并为紧凑状态徽章（悬停展示详情），确保 1280px/1440px 下左侧版本按钮与右侧保存草稿/提交本节单行对齐、不换行、不贴边溢出。修复窄屏编辑台无法打开写作助手的问题，并补齐「提交 409 → 点击恢复 → 继续编辑再保存」真实浏览器交互验证。

可验证验收：

- [ ] 页面中「开始生成」只保留顶栏流程操作区一个入口。
- [ ] 1280/1440 视口工具栏不换行、不溢出；状态详情仍可悬停查看。
- [ ] 960 或窄屏视口可打开写作助手抽屉/面板。
- [ ] Playwright 409 恢复链路通过。

<a id="fe-ux-legacy-bug-clearance"></a>

## FE-UX-LEGACY-BUG-CLEARANCE · PR #52～#56 遗留前端真实 Bug 清零

| 字段 | 内容 |
|---|---|
| 状态 | in-review |
| 估算 | 4小时 |
| 关联 Issue | [ISSUE-061](../../issues/ISSUE-061.md) |
| 依赖 | PR #52～#57 已合入 main |
| 完成时交付 | `docs/delivery/FE-UX-LEGACY-BUG-CLEARANCE.md` |
| 代码解释 | `docs/code/FE-UX-LEGACY-BUG-CLEARANCE.md` |

范围：逐项修复并补单测：项目列表「最近更新」排序纳入项目基本信息修改时间；涉密属性筛选走后端全量过滤；删除项目成功后自动重查刷新当前分页。解析核对按钮正确跳解析核对视图。审计日志支持分页、关键词/操作人/日期服务端检索，服务端模式下不做本地二次过滤，system 操作选项不跨租户泄露。模型管理权限严格限 `platform_admin`；公司管理员隐藏不可操作空管理卡片，并通过租户授权只读候选接口配置任务路由；核查并修复平台管理员助手输出上限/超时配置透传。RAGFlow 密钥为空时提供显式「不使用密钥」操作，允许平台管理员直接修改地址并保存且不再报 422。

可验证验收：

- [ ] 每个列明缺陷均有对应前端/后端聚焦测试或现有测试更新。
- [ ] 权限边界不扩大：模型管理仍仅限 `platform_admin`。
- [ ] 审计日志分页、服务端检索、跨页日期过滤、操作人映射与真实筛选项有测试证据。
- [ ] RAGFlow 空密钥保存路径不再返回 422。

<a id="fe-ux-release-quality-gate"></a>

## FE-UX-RELEASE-QUALITY-GATE · 上线前测试清零与收官验证登记

| 字段 | 内容 |
|---|---|
| 状态 | in-review |
| 估算 | 4小时 |
| 关联 Issue | [ISSUE-061](../../issues/ISSUE-061.md) |
| 依赖 | 前四张任务卡完成初版 |
| 完成时交付 | `docs/delivery/FE-UX-RELEASE-QUALITY-GATE.md` |
| 代码解释 | `docs/code/FE-UX-RELEASE-QUALITY-GATE.md` |

范围：修复/清理 main 基线既有破损的 14 条前端过时单测（集中于已下线 `dict-config-page`、`company-settings-sync` 与编辑器历史栈域）；修复 `tests/backend/test_compliance_rules_scope.py::test_r29_...` 因公司设置模型缺 `password_min_length` 字段导致的既有失败。跑通前端类型检查、生产构建、前端全量单元测试、Playwright 关键交互巡检、受影响后端测试、OpenAPI `--check` 与治理检查；在 `docs/testing/` 登记验证方式、证据与局限。

可验证验收：

- [ ] 前端全量单元测试 0 failed。
- [ ] 四视口无遮挡/工具栏不换行、窄屏助手、覆盖质检台折叠消警闭环、409 恢复链路 Playwright 巡检通过。
- [ ] 受影响后端测试与 OpenAPI 契约检查通过。
- [ ] `docs/testing/` 留档真实命令、结果与未覆盖范围；治理检查通过。
