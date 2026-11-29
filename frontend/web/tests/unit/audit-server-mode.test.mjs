// 为什么有这个文件：锁定 ISSUE-061 收尾的审计日志服务端分页语义，防止再次本地二次过滤吞掉搜索结果。
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { filterAuditLogs, getAuditActionMeta, mapServerAuditLog } from '../../src/admin/audit-log-core.ts';

const page = readFileSync(new URL('../../src/admin/AuditLogPage.tsx', import.meta.url), 'utf8');
const names = new Map([['alpha-editor', '甲公司编写人'], ['system', '系统']]);
const companies = new Map([['alpha', '甲公司']]);

test('服务端模式直接渲染后端分页结果，不再对返回页做本地二次过滤', () => {
  assert.match(page, /dataSource=\{serverMode \? allLogs : filteredLogs\}/);
});

test('user.login 关键词命中的服务端行保留真实操作人并可原样渲染', () => {
  const row = mapServerAuditLog({
    id: 'sec-login', action: 'user.login', operator: 'alpha-editor', user_id: 'alpha-editor',
    company_id: 'alpha', at: '2026-01-02T10:00:00+00:00', details: {},
  }, names, companies);
  assert.equal(row.user_id, 'alpha-editor');
  assert.equal(row.user_name, '甲公司编写人');
  assert.equal(row.affected_user_id, 'alpha-editor');
  assert.equal(row.action, 'user.login');
});

test('system 自动锁定记录不会被受影响账号覆盖操作人', () => {
  const row = mapServerAuditLog({
    id: 'sec-lock', action: 'user.locked', operator: 'system', user_id: 'alpha-editor',
    company_id: 'alpha', at: '2026-01-02T10:05:00+00:00', details: { attempts: 5 },
  }, names, companies);
  assert.equal(row.user_id, 'system');
  assert.equal(row.user_name, '系统');
  assert.equal(row.affected_user_id, 'alpha-editor');
  assert.equal(row.affected_user_name, '甲公司编写人');
});

test('日期范围以浏览器本地 ISO 边界提交且切换后回到第一页', () => {
  assert.match(page, /params\.set\('date_start', dateRange\[0\]\)/);
  assert.match(page, /params\.set\('date_end', dateRange\[1\]\)/);
  assert.match(page, /dates\[0\]\.startOf\('day'\)\.format\('YYYY-MM-DDTHH:mm:ssZ'\)/);
  assert.match(page, /dates\[1\]\.add\(1, 'day'\)\.startOf\('day'\)\.format\('YYYY-MM-DDTHH:mm:ssZ'\)/);
  assert.match(page, /setPage\(1\);/);
});

test('审计分类透传服务端，敏感数据调阅不混入普通登录记录', () => {
  assert.match(page, /params\.set\('category', categoryFilter\)/);
  const sensitive = mapServerAuditLog({
    id: 'sec-sensitive', action: 'sensitive.reveal', operator: 'alpha-editor', user_id: 'alpha-editor',
    company_id: 'alpha', at: '2026-01-02T10:00:00+00:00', details: {},
  }, names, companies);
  const login = mapServerAuditLog({
    id: 'sec-login-category', action: 'user.login', operator: 'alpha-editor', user_id: 'alpha-editor',
    company_id: 'alpha', at: '2026-01-02T10:01:00+00:00', details: {},
  }, names, companies);
  assert.equal(sensitive.category, 'sensitive');
  assert.equal(login.category, 'project');
  assert.deepEqual(filterAuditLogs([sensitive, login], { category: 'sensitive' }).map(row => row.id), ['sec-sensitive']);
});

test('真实改密事件 user.change_password 归入敏感分类', () => {
  const changed = mapServerAuditLog({
    id: 'sec-change-password', action: 'user.change_password', operator: 'alpha-editor', user_id: 'alpha-editor',
    company_id: 'alpha', at: '2026-01-02T10:02:00+00:00', details: { forced: true },
  }, names, companies);
  assert.equal(changed.category, 'sensitive');
  assert.equal(getAuditActionMeta('user.change_password').label, '修改密码');
});
