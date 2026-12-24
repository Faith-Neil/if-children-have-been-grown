// 为什么有这个文件：验证登录令牌的持久化与迁移，保证刷新/重开后能恢复会话。
// 它解决什么问题：令牌只在 sessionStorage 时会丢会话；迁移、清理和存储异常都必须可预期。
import test from 'node:test';
import assert from 'node:assert/strict';
import { ACCESS_TOKEN_KEY, clearStoredToken, readStoredToken, saveStoredToken } from '../src/shared/auth-token.ts';

function memoryStorage(initial = {}) {
  const data = new Map(Object.entries(initial));
  return {
    data,
    getItem: key => (data.has(key) ? data.get(key) : null),
    setItem: (key, value) => { data.set(key, String(value)); },
    removeItem: key => { data.delete(key); },
  };
}

test('reads a persisted token from localStorage first', () => {
  const local = memoryStorage({ [ACCESS_TOKEN_KEY]: 'persisted' });
  const session = memoryStorage({ [ACCESS_TOKEN_KEY]: 'tab' });
  assert.equal(readStoredToken(local, session), 'persisted');
});

test('migrates a legacy sessionStorage token into localStorage', () => {
  const local = memoryStorage();
  const session = memoryStorage({ [ACCESS_TOKEN_KEY]: 'legacy' });
  assert.equal(readStoredToken(local, session), 'legacy');
  assert.equal(local.getItem(ACCESS_TOKEN_KEY), 'legacy');
  assert.equal(session.getItem(ACCESS_TOKEN_KEY), null);
});

test('returns null when no token exists or the value is blank', () => {
  assert.equal(readStoredToken(memoryStorage(), memoryStorage()), null);
  assert.equal(readStoredToken(memoryStorage({ [ACCESS_TOKEN_KEY]: '   ' }), memoryStorage()), null);
});

test('saves and clears the token in both storages', () => {
  const local = memoryStorage();
  const session = memoryStorage();
  saveStoredToken('fresh', local, session);
  assert.equal(local.getItem(ACCESS_TOKEN_KEY), 'fresh');
  assert.equal(session.getItem(ACCESS_TOKEN_KEY), 'fresh');
  clearStoredToken(local, session);
  assert.equal(local.getItem(ACCESS_TOKEN_KEY), null);
  assert.equal(session.getItem(ACCESS_TOKEN_KEY), null);
});

test('survives storage that throws (private mode / quota)', () => {
  const broken = { getItem() { throw new Error('blocked'); }, setItem() { throw new Error('blocked'); }, removeItem() { throw new Error('blocked'); } };
  assert.equal(readStoredToken(broken, broken), null);
  assert.doesNotThrow(() => saveStoredToken('token', broken, broken));
  assert.doesNotThrow(() => clearStoredToken(broken, broken));
});
