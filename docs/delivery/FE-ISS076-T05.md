# FE-ISS076-T05 前端感知与契约同步交付说明

## 完成内容

- 同步 `frontend/web/src/shared/types.ts`：`GlobalFactSheet` 增加 `agency_name`、`identity_warnings`、轻量 `sla_slots`；`TechnicalHeading` 增加 `auto_mounted_ids`；未挂载项增加 `pool_origin`；覆盖行 `response_type` 增加 `pending_review`。
- 编辑台全局事实表抽屉顶部展示身份警示 warning Alert，招标代理机构只读展示；保存请求不回传这些只读派生字段。
- 确认目录捕获 `409 SCORING_EXTRACT_MISSING` 后使用 `App.useApp().modal.confirm` 二次确认，只有用户点「已核对，继续确认」才带 `acknowledge_scoring_missing: true` 重提。
- 删章退回 409 读取 `user_removed_requirement_ids`，置顶打开未挂载提醒并显示「已删章节」Tag；自动挂载按钮文案改为「自动归入最匹配章节并确认」，仍走后端门禁。
- 未挂载池按 `pool_origin === 'user_removed'` 稳定置顶，目录节点有 `auto_mounted_ids` 时展示紧凑「自动挂载」Tag。
- 覆盖视图 `pending_review` 显示「待核」并使用 gold；`null/undefined` 不再默认绿色。

## 验收证据

- `pnpm --dir frontend/web exec tsc -b --noEmit`：通过。
- `pnpm --dir frontend/web build`：通过。
- `pnpm --dir frontend/web test`：807 passed / 0 failed。
- `pnpm --dir frontend/web lint`：通过，无新增 Antd 废弃 API 告警。

## 项目进度

ISSUE-076 前端契约与感知同步已完成代码与合成单测验证，建议推进至 `in-review`；真实浏览器端到端验收仍待生产/联机环境执行。

## 同步记录

影响 ARCHITECTURE/PROJECT_STATUS/DOCUMENT_INDEX/TASK_BOARD/issues：本卡补前端只读派生契约与两目录确认 409 交互，不改后端路由形状；治理收尾统一登记。
