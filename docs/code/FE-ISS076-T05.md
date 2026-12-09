# FE-ISS076-T05 代码说明

## 关键文件

- `frontend/web/src/shared/types.ts`：只扩展类型，不删除旧字段；`sla_slots` 使用宽松轻量结构，避免前端复制后端度量逻辑。
- `frontend/web/src/project/iss076-plan-confirm.ts`：新增纯逻辑辅助，识别评分抽取缺失 409、删章退回 id、确认重提载荷和未挂载池稳定排序。
- `frontend/web/src/editor/EditorPage.tsx`：确认目录改为先直连 POST，以便在全局错误提示前捕获两类 409；成功后才刷新工作区。评分缺失用模态框显式确认；用户取消不产生第二次请求。删章退回只呈现，不绕过确认门禁。
- `frontend/web/src/project/OutlineTreeView.tsx`：纯展示层消费 `pool_origin` 与 `auto_mounted_ids`。
- `frontend/web/src/project/CoverageView.tsx` / `coverage-live.ts`：`pending_review` 是独立响应态，不再落入「无偏离/默认绿」。

## 测试

新增：

- `frontend/web/tests/unit/iss076-plan-confirm.test.mjs`
- `frontend/web/tests/unit/iss076-coverage-pending.test.mjs`
- `frontend/web/tests/unit/iss076-outline-static.test.mjs`

这些文件使用 `.test.mjs` 扩展名，会被 `pnpm --dir frontend/web test` 的 `node --test tests/*.test.mjs tests/**/*.test.mjs` 实际执行并计入总数。
