// 为什么有这个文件：让页面操作实际发到同一后台并统一处理失败。
// 它解决什么问题：保留公司登录、旧版本保护、重复请求标记与真实文件下载。
export class ApiError extends Error {
  status: number; code: string; requestId?: string; details?: Record<string, unknown>;
  constructor(status: number, code: string, message: string, requestId?: string, details?: Record<string, unknown>) {
    super(message); this.status = status; this.code = code; this.requestId = requestId; this.details = details;
  }
}

export const retryLimit = 3;

// 错误来源只留在私有映射，不把令牌放进可序列化错误或用户提示。
const failureSession = new WeakMap<object, string | null>();

export function isRequestFailureCurrent(error: unknown, currentToken: string | null): boolean {
  return !error || typeof error !== 'object' || !failureSession.has(error)
    || failureSession.get(error) === currentToken;
}

const credentialKey = /^(?:authorization|proxy[_-]?authorization|access[_-]?token|refresh[_-]?token|session[_-]?token|lease[_-]?token|api[_-]?key|secret[_-]?key|password|cookie|set[_-]?cookie)$/i;
export function redactFailureText(text: string, token: string | null = null): string {
  if (token && token.length >= 8) text = text.split(token).join('[redacted]');
  return text
    .replace(/(\bbearer\s+)[A-Za-z0-9_.~+/=-]+/gi, '$1[redacted]')
    .replace(/(\b(?:authorization|access[_-]?token|refresh[_-]?token|session[_-]?token|lease[_-]?token|api[_-]?key|secret[_-]?key|password)\b["']?\s*[:=]\s*["']?)([^\s,"';&}\[\]]+)/gi, '$1[redacted]');
}
export function redactFailureData(value: unknown, token: string | null = null): unknown {
  if (typeof value === 'string') return redactFailureText(value, token);
  if (Array.isArray(value)) return value.map(item => redactFailureData(item, token));
  if (value && typeof value === 'object') {
    return Object.fromEntries(Object.entries(value).map(([key, item]) => [
      redactFailureText(key, token), credentialKey.test(key) ? '[redacted]' : redactFailureData(item, token),
    ]));
  }
  return value;
}
function rememberFailureSession(error: unknown, token: string | null): never {
  // Copy known type and safe fields only. Some HTTP client errors attach
  // request/config/cause objects containing the raw Authorization header.
  const safe = error instanceof ApiError ? new ApiError(
    error.status, redactFailureText(error.code, token), redactFailureText(error.message, token),
    error.requestId && redactFailureText(error.requestId, token),
    redactFailureData(error.details, token) as Record<string, unknown> | undefined,
  ) : error instanceof TypeError ? new TypeError(redactFailureText(error.message, token))
    : new Error(error instanceof Error ? redactFailureText(error.message, token) : '操作失败，请稍后重试。');
  if (!(error instanceof ApiError) && error instanceof Error) safe.name = redactFailureText(error.name, token);
  failureSession.set(safe, token);
  throw safe;
}

export function canRetryStatus(status: number, code?: string) {
  if (status === 503) return code !== 'SECRET_KEY_UNAVAILABLE';
  if (status !== 502) return false;
  return !code || code === 'REQUEST_FAILED';
}

export function userFacingMessage(error: unknown) {
  if (error instanceof ApiError) return error.requestId ? `${error.message}（追踪号 ${error.requestId}）` : error.message;
  return error instanceof Error && error.message ? redactFailureText(error.message) : '操作失败，请稍后重试。';
}

function textField(source: Record<string, unknown> | null, key: string) {
  const value = source?.[key];
  return typeof value === 'string' && value ? value : undefined;
}

export function apiFailure(status: number, data: unknown, headerId?: string) {
  const body = data && typeof data === 'object' ? data as Record<string, unknown> : {};
  const nested = body.error && typeof body.error === 'object' ? body.error as Record<string, unknown> : null;
  // 严格优先解构规范体 {code, message, details, traceId}，旧结构 {error, request_id} 仅作兼容兜底
  const code = textField(body, 'code') ?? textField(nested, 'code') ?? 'REQUEST_FAILED';
  const message = textField(body, 'message') ?? textField(nested, 'message') ?? '操作失败，请稍后重试。';
  const requestId = headerId || textField(body, 'traceId') || textField(body, 'request_id');
  const details = body.details && typeof body.details === 'object'
    ? body.details as Record<string, unknown>
    : nested?.details && typeof nested.details === 'object' ? nested.details as Record<string, unknown> : undefined;
  return new ApiError(status, redactFailureText(code), redactFailureText(message), requestId && redactFailureText(requestId), redactFailureData(details) as Record<string, unknown> | undefined);
}

function defaultWait(ms: number) {
  return new Promise<void>(resolve => { setTimeout(resolve, ms); });
}

async function runAttempts<T>(action: () => Promise<T>, wait: (ms: number) => Promise<void>, allowRetry = true) {
  let last: unknown;
  for (let attempt = 0; attempt < retryLimit; attempt += 1) {
    try {
      return await action();
    } catch (error) {
      last = error;
      const eligible = error instanceof ApiError ? canRetryStatus(error.status, error.code) : error instanceof TypeError;
      if (!allowRetry || !eligible || attempt === retryLimit - 1) throw error;
      await wait(200 * 2 ** attempt);
    }
  }
  throw last;
}

async function readJson(response: Response) {
  return response.json().catch(() => ({}));
}

function isChapterVersionWrite(path: string, method: string) {
  if (method === 'GET') return false;
  const bare = path.split(/[?#]/, 1)[0];
  return /^\/api\/chapters\/[^/]+\/versions$/.test(bare);
}

/** 幂等键。http://内网IP 不是安全上下文时 crypto.randomUUID 不可用，需回退，否则登录会变成「无法连接服务器」。 */
export function newIdempotencyKey(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    try {
      return crypto.randomUUID();
    } catch {
      // 非安全上下文会抛错，走下方回退
    }
  }
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    const v = c === 'x' ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

function chapterVersionPayload(body: unknown) {
  const source = body && typeof body === 'object' && !Array.isArray(body) ? { ...(body as Record<string, unknown>) } : {};
  const supplied = source.idempotency_key;
  const key = typeof supplied === 'string' && supplied ? supplied : newIdempotencyKey();
  source.idempotency_key = key;
  return { key, body: source };
}

export async function request<T>(path: string, token: string | null, method = 'GET', body?: unknown, revision?: number, wait: (ms: number) => Promise<void> = defaultWait, signal?: AbortSignal): Promise<T> {
  const version = isChapterVersionWrite(path, method) ? chapterVersionPayload(body) : undefined;
  const outbound = version ? version.body : body;
  const idempotencyKey = version?.key ?? (method !== 'GET' && path.startsWith('/api/v1/') ? newIdempotencyKey() : undefined);
  const allowRetry = method === 'GET' || idempotencyKey !== undefined;
  return runAttempts(async () => {
    const headers: Record<string, string> = {};
    if (token) headers.Authorization = `Bearer ${token}`;
    if (outbound !== undefined) headers['Content-Type'] = 'application/json';
    if (idempotencyKey) headers['Idempotency-Key'] = idempotencyKey;
    if (method !== 'GET' && path.startsWith('/api/v1/') && revision !== undefined) headers['If-Match'] = String(revision);
    const response = await fetch(path, { method, headers, body: outbound !== undefined ? JSON.stringify(outbound) : undefined, cache: 'no-store', ...(signal ? { signal } : {}) });
    const data = await readJson(response);
    if (!response.ok) throw apiFailure(response.status, data, response.headers.get('X-Request-ID') ?? undefined);
    return data as T;
  }, wait, allowRetry).catch(error => rememberFailureSession(error, token));
}

export async function download(path: string, token: string, filename: string, wait: (ms: number) => Promise<void> = defaultWait) {
  const response = await runAttempts(async () => {
    const result = await fetch(path, { headers: { Authorization: `Bearer ${token}` }, cache: 'no-store' });
    if (!result.ok) throw apiFailure(result.status, await readJson(result), result.headers.get('X-Request-ID') ?? undefined);
    return result;
  }, wait).catch(error => rememberFailureSession(error, token));
  const objectUrl = URL.createObjectURL(await response.blob());
  const link = document.createElement('a'); link.href = objectUrl; link.download = filename; document.body.append(link); link.click(); link.remove();
  setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
}

/** 读取服务端事件流（text/event-stream）：每条事件交给 onEvent；开始前失败按统一错误抛出。不自动重试（生成会重复调用模型）。
 * 用 fetch 带 Authorization，不用浏览器 EventSource（它不能加登录头）。
 * signal 中止即断开连接，服务端随之停止生成、不保存（“停止”按钮）；中止时抛出 name 为 AbortError 的错误。
 * extraHeaders 留给 If-Match、Idempotency-Key；Authorization 与 Content-Type 仍由这里写上。
 * body 为 undefined 时用 GET 订阅已有的事件流（如重新订阅生成会话）。 */
export async function streamEvents(path: string, token: string, body: unknown, onEvent: (event: Record<string, unknown>) => void,
  signal?: AbortSignal, extraHeaders?: Record<string, string>): Promise<void> {
  const subscribe = body === undefined;
  const headers: Record<string, string> = {
    Accept: 'text/event-stream',
    ...extraHeaders,
  };
  if (!subscribe) headers['Content-Type'] = 'application/json';
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(path, {
    method: subscribe ? 'GET' : 'POST', cache: 'no-store', signal,
    headers,
    body: subscribe ? undefined : JSON.stringify(body),
  }).catch(error => rememberFailureSession(error, token));
  if (!response.ok) throw rememberFailureSession(apiFailure(response.status, await readJson(response), response.headers.get('X-Request-ID') ?? undefined), token);
  const reader = response.body?.getReader();
  if (!reader) return;
  const decoder = new TextDecoder();
  let buffer = '';
  for (;;) {
    const { value, done } = await reader.read().catch(error => rememberFailureSession(error, token));
    buffer += decoder.decode(value ?? new Uint8Array(), { stream: !done });
    let cut = buffer.indexOf('\n\n');
    while (cut >= 0) {
      const block = buffer.slice(0, cut);
      buffer = buffer.slice(cut + 2);
      const data = block.split('\n').filter(line => line.startsWith('data: ')).map(line => line.slice(6)).join('\n');
      if (data) {
        let event: Record<string, unknown>;
        try { event = JSON.parse(data) as Record<string, unknown>; }
        catch { rememberFailureSession(new Error('服务端事件格式无效，请重新读取状态。'), token); }
        // Error event payloads are diagnostics; successful generated text and
        // committed business evidence must not be arbitrarily transformed.
        const kind = String(event.event ?? event.type ?? '');
        onEvent(/(?:^|[.])(?:error|failed|fallback|dropped)$/.test(kind)
          ? redactFailureData(event, token) as Record<string, unknown> : event);
      }
      cut = buffer.indexOf('\n\n');
    }
    if (done) break;
  }
}

/** 带身份读取原件字节（如在页面内用 PDF.js 显示招标原件），失败按统一错误处理。 */
export async function fetchBytes(path: string, token: string, wait: (ms: number) => Promise<void> = defaultWait): Promise<Uint8Array> {
  const response = await runAttempts(async () => {
    const result = await fetch(path, { headers: { Authorization: `Bearer ${token}` }, cache: 'no-store' });
    if (!result.ok) throw apiFailure(result.status, await readJson(result), result.headers.get('X-Request-ID') ?? undefined);
    return result;
  }, wait).catch(error => rememberFailureSession(error, token));
  return new Uint8Array(await response.arrayBuffer());
}

export async function encodeFile(file: File) {
  const bytes = new Uint8Array(await file.arrayBuffer());
  let binary = '';
  for (let start = 0; start < bytes.length; start += 8192) binary += String.fromCharCode(...bytes.subarray(start, start + 8192));
  return btoa(binary);
}

// 全应用统一上传上限（与后台 ICG_MAX_UPLOAD_MB 默认值一致，后台仍会再核一次）。
export const MAX_UPLOAD_MB = 100;
export const MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024;

export function uploadTooLarge(file: { size: number }): string | null {
  return file.size > MAX_UPLOAD_BYTES ? `单个文件不能超过 ${MAX_UPLOAD_MB}MB（当前 ${(file.size / 1024 / 1024).toFixed(1)}MB）。` : null;
}

export function rawUploadPath(path: string, params: Record<string, string>): string {
  const query = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined && v !== ''));
  return `${path}?${query.toString()}`;
}

// 大文件二进制直传：请求体就是文件本身，不先转 base64（100MB 文件不再在浏览器里拼出 134MB 字符串）。
export async function uploadRaw<T>(path: string, token: string | null, file: Blob, revision?: number, method: 'POST' | 'PUT' = 'POST'): Promise<T> {
  const headers: Record<string, string> = { 'Content-Type': 'application/octet-stream', 'Idempotency-Key': newIdempotencyKey() };
  if (token) headers.Authorization = `Bearer ${token}`;
  if (revision !== undefined) headers['If-Match'] = String(revision);
  const response = await fetch(path, { method, headers, body: file, cache: 'no-store' }).catch(error => rememberFailureSession(error, token));
  const data = await readJson(response);
  if (!response.ok) throw rememberFailureSession(apiFailure(response.status, data, response.headers.get('X-Request-ID') ?? undefined), token);
  return data as T;
}
