// 为什么有这个文件：锁定公司管理员任务路由只读候选接口契约，避免再次误调平台管理员模型管理接口造成 403。
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const card = readFileSync(new URL('../../src/admin/TaskModelRoutesCard.tsx', import.meta.url), 'utf8');

test('任务路由卡片调用租户授权的只读候选接口而非模型管理接口', () => {
  assert.match(card, /\/api\/v1\/task-model-routes\/options/);
  assert.doesNotMatch(card, /\/api\/v1\/model-configs/);
});
