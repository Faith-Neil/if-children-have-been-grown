import test from 'node:test';
import assert from 'node:assert/strict';
import { ApiError, request, streamEvents, isRequestFailureCurrent, userFacingMessage } from '../../src/shared/api.ts';

const token = 'synthetic-browser-session-canary-29';
const secret = 'synthetic-model-key-canary-8';

test('reflecting API errors retain version and trace but not credentials', async context => {
  context.mock.method(globalThis, 'fetch', async () => new Response(JSON.stringify({
    code: 'VERSION_CONFLICT', message: '旧版本：' + token, traceId: 'trace-1',
    details: { revision: 4, quote: '按季度提交报告。', nested: { authorization: 'Bearer ' + token, reason: 'api_key=' + secret } },
  }), { status: 409 }));
  const err = await request('/api/v1/projects/synthetic', token).catch(error => error);
  assert.ok(err instanceof ApiError);
  assert.equal(err.code, 'VERSION_CONFLICT');
  assert.equal(err.details.revision, 4);
  assert.equal(err.details.quote, '按季度提交报告。');
  assert.equal(err.requestId, 'trace-1');
  assert.equal(isRequestFailureCurrent(err, token), true);
  assert.equal(isRequestFailureCurrent(err, 'another-session'), false);
  assert.ok(![JSON.stringify(err), err.stack, userFacingMessage(err)].join(' ').includes(token));
  assert.ok(!JSON.stringify(err).includes(secret));
});

test('transport errors drop custom request and causes; AbortError remains identifiable', async context => {
  context.mock.method(globalThis, 'fetch', async () => {
    const err = new Error('transport ' + token, { cause: new Error(secret) });
    err.name = 'AbortError';
    err.config = { headers: { Authorization: token } };
    throw err;
  });
  const err = await request('/api/v1/projects/synthetic', token).catch(error => error);
  assert.equal(err.name, 'AbortError');
  assert.equal(err.cause, undefined);
  assert.equal(err.config, undefined);
  assert.ok(!err.stack.includes(token));
});

test('SSE error events and malformed frame parse diagnostics are safe', async context => {
  const events = [];
  context.mock.method(globalThis, 'fetch', async () => new Response(
    'data: ' + JSON.stringify({ event: 'volume.failed', message: 'opaque ' + token, detail: { api_key: secret } }) + '\n\n' +
    'data: {' + token + '\n\n', { status: 200 }));
  const err = await streamEvents('/api/v1/projects/synthetic/stream', token, {}, event => events.push(event)).catch(error => error);
  assert.equal(events.length, 1);
  assert.equal(events[0].event, 'volume.failed');
  assert.ok(!JSON.stringify(events).includes(token));
  assert.ok(!JSON.stringify(events).includes(secret));
  assert.ok(!err.stack.includes(token));
  assert.equal(isRequestFailureCurrent(err, token), true);
});
