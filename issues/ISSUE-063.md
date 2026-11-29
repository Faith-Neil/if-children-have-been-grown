# ISSUE-063：预发布热修——后台任务会话解耦、逐节落库、目录挂载治理、清单净化与公司默认项目模型

- 类型：bug
- 优先级：P0
- 状态：in-review
- 负责人：backend / frontend
- 关联任务：[BE-PRERELEASE-HOTFIX](../docs/tasks/P0-HOTFIX.md#be-prerelease-hotfix)、[FE-PRERELEASE-HOTFIX](../docs/tasks/P0-HOTFIX.md#fe-prerelease-hotfix)
- 登记日期：2026-11-29
- 最后更新日期：2026-11-30
- revision：pre-release-hotfix-r1
- 关联 PR：[PR #59](https://github.com/Faith-Neil/if-children-have-been-grown/pull/59) 已合入 main
- 合入：已合入 main（merge commit `4bf1a568dc9b32ead7ed0673225a50ab0c527204`，2026-11-29）
- 发布：未发布

## 背景与事故证据

重庆中烟项目两次真机取证（`.audit/覆盖视图-招标要求-重庆中烟-2026-11-29-project-538117.md`、`.audit/覆盖视图-生成中断诊断-重庆中烟-2026-11-29-project-47031dab.md`，取证目录不入库）暴露同一根因与四组缺陷：

1. **P0 丢产出**：后台长任务（解析/目录写回、正文 `commit_volume`）复用发起时的登录会话做写回鉴权；会话按 30 分钟策略过期清理后返回 `NOT_FOUND / 未找到有权访问的项目`，project-47031dab 已生成完全部 14 节正文仍整卷回滚丢弃。
2. **P0 中间态陈旧**：目录编排失败后 `tree_model_failed` 未随失败写回，界面停留在「模型正在编排目录，当前是规则草稿」。
3. **P1 目录结构失衡**：父节点 `1 技术方案设计` 兼作叶子任务（T-121 已挂载却报未挂载）；1.2「可行性分析」堆叠 66 条（恰占 50% 上限）；提示词省略号/S-xx 示例诱发小模型复写。
4. **P1 清单噪声**：残句/断句对/表头脚注漏网；廉洁、甲方义务、承诺函误分 technical；废标抽取混入目录页文本且 text/quote 正反义颠倒。
5. **P1 模型口径割裂**：`/admin/rules` 全切 30B 后未绑定项目仍显示/命中 `qwen3.5:9b`，缺少公司默认项目模型统一继承链。

## 修复范围（原分支 `fix/pre-release-hotfix`；PR #59 已合入 main）

- 后台任务写回身份解耦：`Principal.task_execution`；HTTP 入口完成完整鉴权，后台执行与写回不再复查会话存活，仍校验账号状态、项目存在与归属。
- 正文逐节落库：`section.done` 独立短事务原位拼接落库，中断不丢已完成节。
- 目录失败必达 + 工作区自愈对账 + 规则草稿标题去重。
- 父节点不兼叶子：挂载自动下推、`enforce_leaf_mounts` 落库归一、`plan_validation` 一致。
- 单叶集中度：叶子 ≥8 收紧到 25%；阶段二 >22 条分批挂载。
- 结构化提示词清理省略号与 S-xx 示例。
- 清单净化：残句信号收紧、近重复合并、廉洁/甲方义务/承诺分流；废标目录页噪声过滤与 text/quote 反正义归一。
- 公司默认项目模型：`task-model-routes` 同区配置 `default_model_config_id`；运行时与展示统一继承链（项目绑定 → 任务路由 → 公司默认 → 章节写作路由首选 → 平台兜底）。

## 第二轮修复（2026-11-29 终审反馈，project-e666473 取证后）

1. **公司默认模型入口与继承链**：`/admin/rules` 任务与模型卡片顶部新增「公司默认模型」下拉；4 行任务路由首选增加「跟随公司默认」选项；运行时解析链简化为 3 层——项目显式覆盖恒优先 → 任务路由覆盖 → 公司默认模型 → 平台兜底（删去章节写作路由首选兜底层）；`GET /projects/{id}/model-config` 返回 `bound`/`source` 区分项目绑定与继承来源；绑定接口接受空 `model_config_id` 解绑恢复跟随公司默认，前端配置弹窗提供「恢复跟随公司默认」按钮。
2. **招标文件页交互死锁**：橙色告警条就地渲染「重新生成目录」按钮（OutlineRebuildNotice）；任务运行中不提前展示编排失败条；「重新解析」解除终态误置灰（去掉已提取误判禁用）。
3. **模型断连熔断与失败章节重试**：技术卷流式生成连续 3 次传输层错误（ReadError/ConnectError/连接重置）即熔断终止剩余章节，失败原因明示「模型服务连接中断或不可用」；`GenerateRequest.retry_failed` 支持只重试失败章节，编辑台提供「重试失败章节（N）」入口，schema/编排层/会话层全链路透传。
4. **质量细节**：RAG 历史切片负分（score ≤ 0）过滤；残句硬规则（连接词开头+分号结尾、孤立章节标题不受动作词豁免）；废标 `rejection_lines` 管道符多列碎片过滤；`normalize_rejection_pair` 完整句 quote 否定合并（「接受联合体投标」+「本招标项目不接受联合体投标」→「不接受联合体投标」）；`tree_issues` 评分点口径对齐——评分点作为要求挂载即视为已索引，消除 digest scoring=0 与「评分点未索引 65 条」的矛盾。

## 验收

见 `docs/delivery/BE-PRERELEASE-HOTFIX.md` 与聚焦回归 `tests/backend/test_prerelease_hotfix.py`（15 项）。

## 合入事实与不关闭理由

PR #59 已于 2026-11-29 合入 main，merge commit 为 `4bf1a568dc9b32ead7ed0673225a50ab0c527204`。本 Issue 与 BE-PRERELEASE-HOTFIX、FE-PRERELEASE-HOTFIX 仍保持 in-review；等待用户在重庆中烟项目端到端复测、QA/PD 复核后由 PM 确认，不标 done/closed。
