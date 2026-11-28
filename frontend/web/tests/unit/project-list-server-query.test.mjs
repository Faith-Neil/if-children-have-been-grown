// 为什么有这个文件：锁定 ISSUE-061 项目列表服务端筛选/删除刷新契约，避免分页下漏掉涉密项目。
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const page = readFileSync(new URL('../../src/project/ProjectListPage.tsx', import.meta.url), 'utf8');
const app = readFileSync(new URL('../../src/app/App.tsx', import.meta.url), 'utf8');

test('涉密筛选作为服务端查询参数发出，不在当前分页内客户端过滤', () => {
  assert.ok(page.includes('sensitive: sensitive === \'all\' ? \'\' : sensitive'));
  assert.ok(app.includes("sensitive: query.sensitive || ''"));
  assert.ok(!page.includes('if (serverMode) {\n      return filterProjectList(serverProjects, { sensitive'));
});

test('删除成功后推进服务端刷新索引，重新查询当前分页', () => {
  assert.ok(page.includes('setServerRefreshIndex(value => value + 1)'));
  assert.ok(page.includes('serverRefreshIndex]'));
});

test('最近更新排序字段直通后端，基本信息修改可参与排序', () => {
  assert.ok(page.includes("{ value: 'updated_at', label: '最近更新' }"));
  assert.ok(app.includes("sort: query.sort || 'last_accessed_at'"));
});
