// 为什么有这个文件：集中管理访问令牌的持久化位置，刷新、重开标签页都能恢复会话。
// 它解决什么问题：令牌只放在标签页内存/sessionStorage 时，浏览器重启或换标签页就得重新登录；
// 这里统一读写，旧版本遗留在 sessionStorage 的令牌会自动迁移到 localStorage。

export const ACCESS_TOKEN_KEY = 'icg.access_token';

type TokenStorage = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>;

function browserStorage(kind: 'localStorage' | 'sessionStorage'): TokenStorage | null {
  try {
    if (typeof window === 'undefined') return null;
    return window[kind] ?? null;
  } catch {
    return null;
  }
}

function read(storage: TokenStorage | null | undefined): string | null {
  try {
    const value = storage?.getItem(ACCESS_TOKEN_KEY) ?? null;
    return value && value.trim() ? value : null;
  } catch {
    return null;
  }
}

export function readStoredToken(
  local: TokenStorage | null | undefined = browserStorage('localStorage'),
  session: TokenStorage | null | undefined = browserStorage('sessionStorage'),
): string | null {
  const persisted = read(local);
  if (persisted) return persisted;
  const legacy = read(session);
  if (!legacy) return null;
  try {
    local?.setItem(ACCESS_TOKEN_KEY, legacy);
    session?.removeItem(ACCESS_TOKEN_KEY);
  } catch {
    // 迁移失败不影响本次使用，旧令牌仍可用。
  }
  return legacy;
}

export function saveStoredToken(
  token: string,
  local: TokenStorage | null | undefined = browserStorage('localStorage'),
  session: TokenStorage | null | undefined = browserStorage('sessionStorage'),
): void {
  if (!token) return;
  try {
    local?.setItem(ACCESS_TOKEN_KEY, token);
  } catch {
    // 隐私模式下 localStorage 可能不可写，退回到标签页存储。
  }
  try {
    session?.setItem(ACCESS_TOKEN_KEY, token);
  } catch {
    // 两种存储都不可用时仍可凭内存中的令牌继续本次会话。
  }
}

export function clearStoredToken(
  local: TokenStorage | null | undefined = browserStorage('localStorage'),
  session: TokenStorage | null | undefined = browserStorage('sessionStorage'),
): void {
  try {
    local?.removeItem(ACCESS_TOKEN_KEY);
  } catch {
    // 忽略清理失败，登出流程不因存储异常中断。
  }
  try {
    session?.removeItem(ACCESS_TOKEN_KEY);
  } catch {
    // 同上。
  }
}
