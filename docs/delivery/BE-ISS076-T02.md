# BE-ISS076-T02 交付说明

| 项目 | 内容 |
|---|---|
| Task ID | BE-ISS076-T02 |
| 状态建议 | in-review；建议 PM 复核后标 done |
| 关联 Issue | [ISSUE-076](../../issues/ISSUE-076.md) |
| 代码说明 | [../code/BE-ISS076-T02.md](../code/BE-ISS076-T02.md) |
| 验证记录 | [../testing/iss076-generic-parse-mount-kb-verify-2026-12-08.md](../testing/iss076-generic-parse-mount-kb-verify-2026-12-08.md) |

## 实际完成

根治上游垃圾条款混入与「不得不手动挂载要点」（ISSUE-076 缺陷 2，P0），全部机制通用化：

1. **清洗门禁三信号**（`technical_clause_cleaning.py`）：目录页码行 `toc_line`（点线引导符收尾页码 / 多章节名连排压缩行）、表头碎片 `table_header_fragment`（去 |/空白后全部由表头栏目词组成）、极短无动作残片升级 `short_no_action`（紧凑 ≤5 即 2～5 字纯名词短语、无强动作、无数字+单位量化特征、非★实质性条款；去除旧 SERVICE 弱词豁免）。保留残句补全优先、过滤留审计原因；评分点/list_point 独立完整性判定（硬信号白名单）不受影响——6 字及以上名词短语（如「备份恢复演练」）不误伤。
2. **统一挂载口径**（新模块 `technical_scope.py`）：`is_mount_candidate` 唯一判定（技术条款、未拒绝、未 merged_into、非商务/资格、非废标约束、未分流排除、非残句）。`validate_plan`、质量规则 1/7、`outline.missing`/未挂载池全部委托；merged 行由目标行代表不单独计数。`uncovered` 改为编号+标题行精确差集，消除条款原文匹配标题的宽松回退假阳性。
3. **确定性自动兜底挂载**（新模块 `outline_auto_mount.py`）：字符 bigram Dice 打分（0.35 邻居相似 + 0.25 标题要点 + 0.25 主题重叠 + 0.15 同源页/章节，评分点同组 +0.5），容量 `leaf_share_cap` 满则取次优，同分取编号字典序最小保证确定性。仅在初始编目路径 `build_from_mounts`/`apply_response_plan` 于 validate_plan 之前调用；`replace_outline` 不自动挂走。≥0.12 为 normal，0<total<0.12 仍挂最优叶子标 low，total=0 留池 reason=no_signal。行标 `mount_origin=auto` + `auto_mount_confidence`，叶子记 `auto_mounted_ids`，validation 透出 `auto_mounted`/`auto_unplaced`。
4. **删章退回安全门禁**：`replace_outline` 计算旧新目录挂载差集——被删/换节退回行标 `pool_origin=user_removed` 清 mount_origin；人工新挂/换节标 `mount_origin=manual`（不覆盖 auto）。`confirm_directory(auto_mount_unassigned=True)`：user_removed 项绝不自动挂走、保持 409 `MATRIX_MAPPING_MISSING` 且 details 含 `user_removed_requirement_ids`（端到端 API 实证）；其他普通池内条款用 `auto_mount_remaining(cap_share=1.0)` 强制挂最优叶子。**删除「其他服务承诺」倾倒逻辑**（常量保留供 BANNED 校验）。
5. **response_type 派生投影**（新模块 `technical_response_distill.py`）：人工/矩阵值优先 → 否则对挂载节正文跑 `_content_response_detail`：matched→`comply`，fallback/unavailable→`pending_review`；**系统永不自动产出 deviate**（核心实质性条款负偏离只能人工判定）；无正文/待补不投影。`write_volume` 收尾以最新正文全量重算 `distilled_response_types` + `distilled_body_hash`；覆盖视图 `coverage_rows` 读取时哈希一致用落盘投影、不一致以最新正文现算不回写。`CoverageRow.response_type` 契约增 `pending_review`。
6. **样本硬编码清理**：`_TOKEN_STOP` 去「昆明/航空」专名与「数据库/一体机」单一项目领域词；偏离表两句样本原文（项目建设目标…/目前公司…）改通用过渡句型正则（`以下…[:：]$`）；「方案服务得分/商务资质得分」与「方案服务评分表/商务资质评分表」特判泛化为通用「XX得分/XX评分(对照)表」句型；「加 0-10/10-20/5 分」内嵌样本分值泛化为通用 `加N(-M)分`；「烟草行业不良行为名单」泛化为任意行业前缀可选（`(?:XX行业)?不良行为(记录)?名单`）。
7. **契约同步**：`TechnicalHeading.auto_mounted_ids`、`UnassignedRequirementItem.pool_origin`、`CoverageRow.response_type` 增 `pending_review`；OpenAPI 重新导出零漂移（+16/-1 行）。

## 验收证据

- 本卡新增测试 `test_iss076_clause_mount.py`：**20 passed**（清洗三信号/统一口径/自动挂载确定性与 no_signal 留池/confirm user_removed 409 details/自动挂载组合清池/response_type 派生 comply-pending-never-deviate/硬编码清除回归/反过拟合探针）。
- 受影响存量套件全绿：136 passed（response_plan/identity_scoring/tender_ground/quality/t31_cleaning/outline×3）+ 65 passed（ai_outline×5/t29_precision）+ 84 passed（matrix/digest/deviation×2/volume×2/iss068/iss069/docx_cover）+ 42 passed（coverage_view/constraint×2/technical_only）+ T23 2 passed + volume_finalize 9 passed。
- `test_technical_sources.py` 11 failed/8 passed 与 pristine 96bb055 基线 worktree **失败名单逐项一致**（既有基线失败，非本卡回归）。
- `export_openapi.py --check`：零漂移。
- **存量测试断言对照**（规格变更项）：`test_tv_m0_t23_outline_pool_facts.py::test_deleting_chapter_moves_points_to_unassigned_pool_and_blocks_silent_confirm`——原断言「auto_mount_unassigned=True → 200 + 创建其他服务承诺章」按 T02 新规格改为「user_removed 仍 409 + details 含 user_removed_requirement_ids + 人工重挂后 200 + 无兜底章」，其余断言不变。
- 新发现基线既有失败（96bb055 worktree 对照取证，非本卡引入）：`test_volume_finalize_in_non_demo_eight_roles_environment` 与 `test_smoke_non_demo_pipeline` 2 项——同族非演示会话 401 鉴权问题。

## 限制与风险

- `short_no_action` 阈值按蓝图口径 ≤5（2～5 字）；首轮误用 ≤6 误伤 6 字合法评分点「备份恢复演练」已被 digest 存量测试捕获并修正——证明存量套件防护有效。
- `comply/pending_review` 派生精度依赖既有 `_content_response_detail` 松动匹配语义（如「提供灾备演练服务」与备份正文因通用动词命中），精细度量槽位比对属 T04 范围，本卡如实记录。
- 自动挂载 confidence=low 条目依赖用户可选微调 UI 提示（FE-ISS076-T05 范围）。
- 建议 PM 复核验证记录后决定是否标 done；复核前保持 in-review。
