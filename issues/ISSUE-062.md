为什么有这个文件：登记终审验证中历史服务承诺模板导致接口 500 的热修。

它解决什么问题：避免只删除本地脏数据掩盖兼容缺陷，并记录测试残留、扫描结果与真实 8710 验证证据。

# ISSUE-062：历史 SLA 模板与附件缺字段导致列表接口 500 及测试残留热修

| 项目 | 内容 |
|---|---|
| Issue ID | ISSUE-062 |
| 类型 | bug |
| 优先级 | P0 |
| 状态 | in-review |
| 登记日期 | 2026-11-29 |
| 最后更新日期 | 2026-11-30 |
| revision | pre-release-hotfix-r1 |
| 关联 Task | [P0-SLA-TEMPLATE-COMPAT-HOTFIX](../docs/tasks/P0-HOTFIX.md#p0-sla-template-compat-hotfix) |
| 关联 PR | [PR #59](https://github.com/Faith-Neil/if-children-have-been-grown/pull/59) 已合入 main |
| 本地验收 | 已执行，见 `docs/testing/2026-11-29-iss062-sla-template-compat.md` |
| 合入 | 已合入 main（merge commit `4bf1a568dc9b32ead7ed0673225a50ab0c527204`，2026-11-29） |
| 发布 | 未发布 |
| 交付说明 | `docs/delivery/P0-SLA-TEMPLATE-COMPAT-HOTFIX.md` |
| 代码 / 流程解释 | `docs/code/P0-SLA-TEMPLATE-COMPAT-HOTFIX.md` |
| 验证记录 | `docs/testing/2026-11-29-iss062-sla-template-compat.md` |

## 现象与证据

本地真实 MySQL 3407 的 `demo_state_entry` 中存在历史 `sla_template` 条目 `sla-hot`，仅有 `id, company_id, name, revision, status, variables`。当前 `GET /api/v1/sla/templates` 的 `SlaTemplate` 响应契约要求 `version_no, edition, service_hours, body_text, reason`，FastAPI 响应校验因此在追踪号 `82a46231c10f4be7b0ff260b97d13ee7` 下抛出 `ResponseValidationError`，前端显示“服务暂时失败”。

后续扫描又确认同一测试夹具的 `att-hot` 附件缺 `filename, kind, size_bytes, page_count, uploaded_by, uploaded_at, revision` 等契约字段，导致 `GET /api/v1/library/zz-order/attachments` 在追踪号 `cdde93e4f7494fb0b81f653354b41965` 下返回 500。

## 影响与分流

- 影响范围：`alpha-manager` 登录后服务承诺模板列表，以及同一 `DemoState.sla_templates` 真相源的读取、选择、项目服务承诺和承诺函链路。
- 处理范围：SLA 与附件读取/写入口统一做兼容归一化；补齐自动化回归；查明四条合成 ID 来源并补测试清理；真实 8710 验证后删除本地 `icg` 库中的授权残留。
- 不处理范围：不放宽正式模板确认校验；不虚构缺失的承诺正文或附件文件内容；不处理本轮用户明确要求保留的 `MATRIX_RESPONSE_MISSING` 主流程失败点。

## 实施任务与互链

| Task ID | 输入与目标 | 涉及路径 | 验收 | 当前状态 |
|---|---|---|---|---|
| [P0-SLA-TEMPLATE-COMPAT-HOTFIX](../docs/tasks/P0-HOTFIX.md#p0-sla-template-compat-hotfix) | 历史模板兼容读取、测试残留清理与 8710 实证 | `backend/bid-core/icg/domain/sla.py`、`tests/backend/test_sla.py`、`tests/backend/test_iss059_backend_hotfix.py` | AC-01～AC-05 | in-review |

## 验收条目

| 编号 | 可检查的完成条件 | 结果与证据 |
|---|---|---|
| AC-01 | 仅含旧字段的 SLA 模板经 GET 返回 200 且符合 `SlaTemplateList` | 通过；`tests/backend/test_sla.py` 44 passed |
| AC-02 | `version_no` 优先复用 `revision`，缺失字段补安全默认值且不虚构正文 | 通过；`revision=1` 归一化为 `version_no="1"`，正文与依据为空字符串 |
| AC-03 | 真实 8710 在未删除 `sla-hot` 时用 `alpha-manager` 实测 GET 200 | 通过；验证登记含实测字段 |
| AC-04 | 查明 `sla-hot` 来源并补测试清理；授权后删除本地 `icg` 残留并复验 | 通过；来源为 `test_mysql_hot_project_state_matches_full_fingerprint_with_legacy_json_and_entry_order` 合成夹具，删除后 `sla_template` 行数为 0，接口仍 200 |
| AC-05 | 扫描同类 `demo_state_entry` 列表接口并诚实登记其他残留 | 通过；发现同测试夹具 `zz-order / aa-order / att-hot` |
| AC-06 | 历史附件缺契约字段时附件列表返回 200，且真实 `zz-order` 未删除前实测 200 | 通过；`att-hot` 归一化为空文件名、`kind="unknown"`、空上传人/时间、`revision=1` |
| AC-07 | 用户授权后删除 `zz-order / aa-order / att-hot` 并复验资料库干净 | 通过；`/api/v1/library` 200，返回 9 条且不含测试 ID，四条合成残留均不存在 |

## 六份基线 impact 与同步表

| 基线 | impact：有影响 / 无影响 / 待评估及原因 | 更新路径 / 章节 | revision / Issue ID / 日期 | 同步状态 |
|---|---|---|---|---|
| PRD | 无影响：不改变服务承诺业务规则，只恢复旧数据按当前契约可读 | `docs/PRD.md` 无需变更 | pre-release-hotfix-r1 / ISSUE-062 / 2026-11-29 | 已核对 |
| ROADMAP | 无影响：上线前热修，不改变里程碑 | `docs/ROADMAP.md` 无需变更 | 同上 | 已核对 |
| ARCHITECTURE | 无新增架构变化：仍使用 `demo_state_entry` 与领域服务真相源，仅增加兼容归一化 | `docs/ARCHITECTURE.md` 无需变更 | 同上 | 已核对 |
| TASK_BOARD | 有影响：新增热修任务卡 | `docs/TASK_BOARD.md` | 同上 | 已登记 |
| PROJECT_STATUS | 有影响：登记当前终审热修状态 | `docs/PROJECT_STATUS.md` | 同上 | 已登记 |
| DOCUMENT_INDEX | 有影响：登记 Issue、交付、代码说明与验证记录 | `docs/DOCUMENT_INDEX.md` | 同上 | 已登记 |

## 处理与复核记录

| 日期 | revision / 状态 | 完成事实、问题与下一步 | 证据 / 复核人 |
|---|---|---|---|
| 2026-11-29 | pre-release-hotfix-r1 / in-review | 已在 `fix/pre-release-hotfix` 完成 SLA 与附件兼容归一化、单测、真实 8710 验证与四条授权残留删除；当时未创建 PR、未合并；等待用户全功能核对 | `docs/testing/2026-11-29-iss062-sla-template-compat.md` |
| 2026-11-30 | pre-release-hotfix-r1 / in-review | PR #59 已合入 main（merge commit `4bf1a568dc9b32ead7ed0673225a50ab0c527204`）；本行仅同步合入事实，任务与 Issue 仍保持 in-review，等待 QA/PD/PM 复核，不标 done/closed | PR #59 合入事实 |

## 本地验收与后续合入发布

- 本地验收结论与日期：2026-11-29 本地通过，限制见验证登记。
- 验证方式、通过及失败项、未覆盖范围：见 `docs/testing/2026-11-29-iss062-sla-template-compat.md`。
- 六份基线同步与互链复核：已同步。
- PR 状态：[PR #59](https://github.com/Faith-Neil/if-children-have-been-grown/pull/59) 已合入 main。
- 合入提交与日期：merge commit `4bf1a568dc9b32ead7ed0673225a50ab0c527204`，2026-11-29。
- 发布版本与日期：未发布。
