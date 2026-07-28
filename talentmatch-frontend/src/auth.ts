/**
 * Auth helpers — token storage + authenticated fetch wrapper.
 *
 * Token is stored in localStorage so it survives page reloads.
 * On every API call the token is attached as ``Authorization: Bearer <token>``.
 *
 * Session is automatically invalidated when:
 * - The user explicitly logs out
 * - Another device logs in with the same account (server returns 401)
 * - The token expires (server returns 401)
 */

const TOKEN_KEY = "talentmatch_token";
const USER_KEY = "talentmatch_user";

export interface AuthUser {
  id: number;
  name: string;
  email: string;
  role: string;
}

// ---------------------------------------------------------------------------
// Token persistence
// ---------------------------------------------------------------------------

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token);
}

function clearToken(): void {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}

// ---------------------------------------------------------------------------
// User persistence
// ---------------------------------------------------------------------------

export function getSavedUser(): AuthUser | null {
  try {
    const raw = localStorage.getItem(USER_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

function saveUser(user: AuthUser): void {
  localStorage.setItem(USER_KEY, JSON.stringify(user));
}

// ---------------------------------------------------------------------------
// Auth state
// ---------------------------------------------------------------------------

export function isLoggedIn(): boolean {
  return getToken() !== null;
}

// ---------------------------------------------------------------------------
// Auth actions
// ---------------------------------------------------------------------------

export async function login(
  email: string,
  password: string,
): Promise<{ token: string; user: AuthUser }> {
  const res = await fetch("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });

  let data: any;
  try {
    data = await res.json();
  } catch {
    throw new Error("服务暂不可用，请稍后重试");
  }

  if (!res.ok) {
    throw new Error(data.detail || data.error || "登录失败");
  }

  setToken(data.token);
  saveUser(data.user);
  return data;
}

export async function logout(): Promise<void> {
  const token = getToken();
  // Always attempt server-side logout — even without localStorage token,
  // the HttpOnly Cookie may still contain a valid session.
  try {
    const headers: Record<string, string> = { "Content-Type": "application/json" };
    if (token) { headers["Authorization"] = `Bearer ${token}`; }
    await fetch("/api/auth/logout", { method: "POST", headers });
  } catch {
    // Network errors are non-critical — local state is cleared regardless
  }
  clearToken();
}

// ---------------------------------------------------------------------------
// Registration
// ---------------------------------------------------------------------------

export async function sendRegisterCode(
  email: string,
): Promise<{ message: string; expires_in: number; resend_after: number }> {
  const res = await fetch("/api/auth/register/send-code", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email }),
  });

  let data: any;
  try {
    data = await res.json();
  } catch {
    throw new Error("服务暂不可用，请稍后重试");
  }

  if (!res.ok) {
    if (res.status === 409) {
      throw new Error(data.detail || "该邮箱已注册，请直接登录");
    }
    if (res.status === 429) {
      throw new Error(data.detail || "请求过于频繁，请稍后再试");
    }
    throw new Error(data.detail || data.error || "验证码发送失败");
  }

  return data;
}

export async function register(
  name: string,
  email: string,
  password: string,
  code: string,
): Promise<{ message: string; user: AuthUser }> {
  const res = await fetch("/api/auth/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, email, password, code }),
  });

  let data: any;
  try {
    data = await res.json();
  } catch {
    throw new Error("服务暂不可用，请稍后重试");
  }

  if (!res.ok) {
    if (res.status === 409) {
      throw new Error(data.detail || "该邮箱已注册");
    }
    if (res.status === 422) {
      const detail = data.detail;
      if (Array.isArray(data.errors)) {
        throw new Error(data.errors.map((e: any) => e.msg || JSON.stringify(e)).join("; ") || "输入格式有误");
      }
      throw new Error(detail || "输入格式有误");
    }
    throw new Error(data.detail || data.error || "注册失败");
  }

  return data;
}

// ---------------------------------------------------------------------------
// Forgot / Reset Password
// ---------------------------------------------------------------------------

export async function sendPasswordResetCode(
  email: string,
): Promise<{ message: string }> {
  const res = await fetch("/api/auth/password/forgot/send-code", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email }),
  });

  let data: any;
  try {
    data = await res.json();
  } catch {
    throw new Error("服务暂不可用，请稍后重试");
  }

  if (!res.ok) {
    if (res.status === 429) {
      throw new Error(data.detail || "请求过于频繁，请稍后再试");
    }
    throw new Error(data.detail || data.error || "验证码发送失败");
  }

  return data;
}

export async function resetPassword(
  email: string,
  code: string,
  newPassword: string,
): Promise<{ message: string }> {
  const res = await fetch("/api/auth/password/reset", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, code, new_password: newPassword }),
  });

  let data: any;
  try {
    data = await res.json();
  } catch {
    throw new Error("服务暂不可用，请稍后重试");
  }

  if (!res.ok) {
    throw new Error(data.detail || data.error || "密码重置失败");
  }

  return data;
}

/**
 * Fetch with automatic Authorization header injection.
 * If the server returns 401, the token is cleared (session expired / kicked out).
 *
 * Content-Type is set to ``application/json`` by default, but skipped when
 * the body is a ``FormData`` instance (multipart file uploads).
 */
export async function authFetch(
  url: string,
  options: RequestInit = {},
): Promise<Response> {
  const token = getToken();
  const isFormData = options.body instanceof FormData;
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string> || {}),
  };
  if (!isFormData && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(url, { ...options, headers });

  if (res.status === 401) {
    clearToken();
    // Dispatch a custom event so the UI can react
    window.dispatchEvent(new CustomEvent("auth:session-expired"));
  }

  return res;
}

/**
 * Fetch that goes through the Express platform proxy to FastAPI.
 * Uses the proxy path pattern: POST /api/platform/storage with {url, method, body}.
 */
export async function proxyAuthFetch(
  fastApiPath: string,
  options: { method?: string; body?: any } = {},
): Promise<Response> {
  const token = getToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch("/api/platform/storage", {
    method: "POST",
    headers,
    body: JSON.stringify({
      url: fastApiPath,
      method: options.method || "GET",
      body: options.body,
    }),
  });

  if (res.status === 401) {
    clearToken();
    window.dispatchEvent(new CustomEvent("auth:session-expired"));
  }

  return res;
}

// ---------------------------------------------------------------------------
// Convenience: authJson() — authFetch + JSON parse + error handling
// ---------------------------------------------------------------------------

/**
 * Authenticated JSON request helper.
 *
 * - Local Express API calls use authFetch() directly.
 * - FastAPI proxy calls go through proxyAuthFetch() (POST /api/platform/storage).
 * - Automatically injects Authorization header from stored token.
 * - On 401: clears token, dispatches auth:session-expired, throws.
 * - On non-ok: throws with server error message.
 * - Supports GET/POST/PATCH/PUT/DELETE and FormData bodies.
 *
 * @param url      Request URL. If it starts with "/api/platform/storage" or
 *                 "/api/platform/java", the request goes through the Express
 *                 platform proxy (which handles auth header forwarding).
 *                 Otherwise authFetch() is used directly.
 * @param options  fetch options (method, body, headers, etc.)
 * @returns        Parsed JSON response body.
 */
export async function authJson(
  url: string,
  options: RequestInit = {},
): Promise<any> {
  const isProxyPath =
    url.startsWith("/api/platform/storage") ||
    url.startsWith("/api/platform/java");

  let response: Response;

  if (isProxyPath) {
    // Proxy paths: the Express server.ts handles forwarding.
    // Token is injected via authFetch which adds Authorization header.
    response = await authFetch(url, options);
  } else if (url.startsWith("/api/")) {
    // Local Express API: authFetch adds token, server validates.
    response = await authFetch(url, options);
  } else {
    // External or public URL: use as-is (no token injection).
    response = await fetch(url, options);
  }

  // Parse JSON (even for error responses — we need the detail/error field).
  let data: any;
  try {
    data = await response.json();
  } catch {
    throw new Error(`服务响应异常 (HTTP ${response.status})`);
  }

  if (!response.ok) {
    // 401 already handled by authFetch / proxyAuthFetch (token cleared, event dispatched).
    // For other errors, throw with server message.
    throw new Error(
      data.error || data.detail || `请求失败 (HTTP ${response.status})`,
    );
  }

  return data;
}

/**
 * Public (unauthenticated) JSON request — for demo/preview/homepage endpoints.
 * Does NOT inject Authorization.  Does NOT trigger session-expired on 401.
 */
export async function publicJson(
  url: string,
  options: RequestInit = {},
): Promise<any> {
  const response = await fetch(url, options);
  let data: any;
  try {
    data = await response.json();
  } catch {
    throw new Error(`服务响应异常 (HTTP ${response.status})`);
  }
  if (!response.ok) {
    throw new Error(data.error || data.detail || `请求失败 (HTTP ${response.status})`);
  }
  return data;
}
