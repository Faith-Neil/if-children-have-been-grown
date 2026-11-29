为什么有这个文件：记录 P0-SLA-TEMPLATE-COMPAT-HOTFIX 的实际修改、验证证据、边界和后续确认项。

它解决什么问题：防止把删除本地脏数据误认为代码根治，或遗漏 SLA 与附件同类历史记录兼容风险。

# P0-SLA-TEMPLATE-COMPAT-HOTFIX 交付说明

| 项 | 内容 |
|---|---|
| 状态 | in-review；建议 PM 复核后决定是否标 done |
| Issue | [ISSUE-062](../../issues/ISSUE-062.md) |
| 任务卡 | [P0-HOTFIX](../tasks/P0-HOTFIX.md#p0-sla-template-compat-hotfix) |
| 代码说明 | [P0-SLA-TEMPLATE-COMPAT-HOTFIX](../code/P0-SLA-TEMPLATE-COMPAT-HOTFIX.md) |
| 验证登记 | [2026-11-29 ISSUE-062 验证](../testing/2026-11-29-iss062-sla-template-compat.md) |

<!-- task-delivery:start -->
| 项目 | 记录 |
|---|---|
| 任务ID | P0-SLA-TEMPLATE-COMPAT-HOTFIX |
| 代码解释 | [代码说明](../code/P0-SLA-TEMPLATE-COMPAT-HOTFIX.md) |
| 验收 | `tests/backend/test_sla.py` 44 passed；`test_iss059_backend_hotfix.py` 非 MySQL 用例 9 passed；附件旧记录聚焦回归 1 passed；8710 真实 `sla-hot` 与 `att-hot` 未删除时对应列表均 200；授权删除四条合成残留后接口仍 200。`test_iss059_backend_hotfix.py` 与附件导出测试中的既有 `MATRIX_RESPONSE_MISSING` 主流程失败点按用户要求未处理，见验证登记。 |
| 项目进度 | in-review。代码与本地实证完成；未创建 PR、未合并、未发布。建议 PM 复核后决定是否标 done。 |
<!-- task-delivery:end -->

## 关联与状态

- 日期、里程碑、Issue、任务卡：2026-11-29；上线前终审热修；[ISSUE-062](../../issues/ISSUE-062.md)；[P0-SLA-TEMPLATE-COMPAT-HOTFIX](../tasks/P0-HOTFIX.md#p0-sla-template-compat-hotfix)。
- 分支、提交、PR：分支 `fix/pre-release-hotfix`；PR 未创建，未合并。
- 本地验收状态：8710 已重启并通过真实账号实测；`alpha-manager / <本地验证测试口令，已脱敏>` 可继续全功能核对。
- 合入 / 发布状态：未合入，未发布。

## 完成内容与变更文件

1. `backend/bid-core/icg/domain/sla.py`：新增统一的历史服务承诺模板归一化，覆盖模板列表、写入合并、项目选择、项目服务承诺读取与承诺函链路。缺少 `version_no` 时优先用 `revision`；`edition` 与 `service_hours` 使用当前契约默认值；`body_text`、`reason` 只补空字符串，不虚构承诺内容；非法 `variables` 容器回退为空数组。
2. `backend/bid-core/icg/domain/attachments.py`：新增附件读取归一化，历史附件缺少展示/元数据字段时补安全默认值；敏感与带公司标识缺失时按更安全的 `True` 处理，明确保存的 `False` 不覆盖。
3. `tests/backend/test_sla.py`：新增旧模板回归，构造仅含 `id, company_id, name, revision, status, variables` 的记录，断言 GET 200 且字段符合契约。
4. `tests/backend/test_export_template_attachments.py`：新增缺契约字段附件的 GET 200 回归。
5. `tests/backend/test_iss059_backend_hotfix.py`：给 MySQL 热路径测试补 `finally` 清理，避免 `zz-order / aa-order / sla-hot / att-hot` 再次遗留。

## 验收结果

| 验收条目 | 执行方式 | 结果与证据 |
|---|---|---|
| 旧模板读取兼容 | `python -m pytest tests/backend/test_sla.py -q` | 44 passed |
| 真实残留未删除时接口恢复 | `alpha-manager` 调 8710 `/api/v1/sla/templates` | 200；`sla-hot` 归一化为 `version_no="1"`、`edition="standard"`、`service_hours="h7x24"`、空正文、空依据 |
| 授权删除后复验 | 删除 `scope='sla_template', entry_id='sla-hot'` 后再次请求 | `sla_template` 行数 0；GET 仍 200 |
| 同类列表接口 | `/api/v1/library`、`/api/v1/jobs`、`/api/v1/projects` | 均 200 |
| 附件残留未删除时接口恢复 | `alpha-manager` 调 8710 `/api/v1/library/zz-order/attachments` | 200；`att-hot` 返回安全默认值 |
| 授权清理四条合成残留 | 删除 `zz-order / aa-order / att-hot` 后复验 | `/api/v1/library` 200，返回 9 条且不含测试 ID；`service_store.attachments` 空条目已移除 |

## 文档与 Issue 同步

| 对象 | 更新或无影响的理由 |
|---|---|
| PRD | 无影响：业务规则未变，只是旧数据按当前契约可读 |
| ROADMAP | 无影响：上线前热修，不改变里程碑 |
| ARCHITECTURE | 无新增架构变化：仍使用 `demo_state_entry` 与领域服务真相源，仅增加读取兼容 |
| Issue 看板/详情 | 已登记 ISSUE-062，状态 in-review |
| TASK_BOARD / PROJECT_STATUS | 已同步热修卡与当前状态 |
| DOCUMENT_INDEX | 已登记交付、代码说明与验证记录 |

## 风险与后续

- 空字符串正文只是避免接口 500 的安全占位，不代表该历史模板具备可承诺内容；正式确认/修改仍受 `validate_template` 非空与变量校验约束。
- MySQL 标记用例已补清理并在失败路径也实际清掉四个合成条目；用例自身仍因既有 `MATRIX_RESPONSE_MISSING` 失败，不能写成全绿。附件导出测试文件同样有 3 个既有主流程失败，按用户要求本轮不改。
