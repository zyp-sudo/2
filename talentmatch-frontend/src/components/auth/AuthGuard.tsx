import { type ReactNode, useEffect, useState } from "react";
import { ShieldAlert, Loader2 } from "lucide-react";
import { getToken, getSavedUser, proxyAuthFetch, type AuthUser } from "../../auth";

/**
 * Access level for a page or feature.
 *
 * - ``public``     — no login required (homepage, about, login)
 * - ``user``       — any authenticated user
 * - ``admin``      — admin role only
 */
export type AccessLevel = "public" | "user" | "admin";

interface AuthGuardProps {
  /** Minimum access level required to render children. */
  required: AccessLevel;
  /** Rendered while the auth check is in progress. */
  fallback?: ReactNode;
  /** Called when the user is not authenticated — open login modal, redirect, etc. */
  onLoginRequired?: () => void;
  children: ReactNode;
}

/**
 * Unified route guard.
 *
 * On mount it verifies the stored token against ``GET /api/auth/me``.
 * While verifying it shows a branded loading spinner so sensitive content
 * is never briefly visible before the auth check completes.
 *
 * - Not authenticated → fires ``onLoginRequired``, shows login prompt
 * - Authenticated but wrong role → shows 403 forbidden page
 * - Authenticated + sufficient role → renders children
 */
export default function AuthGuard({
  required,
  fallback,
  onLoginRequired,
  children,
}: AuthGuardProps) {
  const [state, setState] = useState<"loading" | "allowed" | "login-required" | "forbidden">(
    "loading",
  );
  const [verifiedUser, setVerifiedUser] = useState<AuthUser | null>(getSavedUser());

  useEffect(() => {
    let cancelled = false;

    async function verify() {
      // No token at all — immediate login-required
      const token = getToken();
      if (!token) {
        if (!cancelled) setState(required === "public" ? "allowed" : "login-required");
        return;
      }

      // Public pages don't need verification — let them through immediately
      if (required === "public") {
        if (!cancelled) setState("allowed");
        return;
      }

      // Verify token against /api/auth/me
      try {
        const res = await proxyAuthFetch("/api/auth/me", { method: "GET" });
        if (!cancelled) {
          if (res.ok) {
            const user: AuthUser = await res.json();
            setVerifiedUser(user);
            // Check role
            if (required === "admin" && user.role !== "admin") {
              setState("forbidden");
            } else {
              setState("allowed");
            }
          } else if (res.status === 401) {
            setState("login-required");
          } else {
            // Unexpected error — allow through but don't crash
            setState("allowed");
          }
        }
      } catch {
        // Network error — allow through (backend protects data anyway)
        if (!cancelled) setState("allowed");
      }
    }

    verify();
    return () => { cancelled = true; };
  }, [required]);

  // Public pages — render immediately
  if (required === "public") return <>{children}</>;

  // Loading
  if (state === "loading") {
    if (fallback) return <>{fallback}</>;
    return <AuthLoading />;
  }

  // Login required
  if (state === "login-required") {
    if (onLoginRequired) {
      // Let the parent handle it (opens login modal)
      onLoginRequired();
    }
    return <LoginRequired />;
  }

  // Forbidden (wrong role)
  if (state === "forbidden") {
    return <ForbiddenPage userRole={verifiedUser?.role || "user"} />;
  }

  // Allowed
  return <>{children}</>;
}

// ── Sub-components ──────────────────────────────────────────────────────────

function AuthLoading() {
  return (
    <main className="platform-main" style={{ display: "flex", alignItems: "center", justifyContent: "center", minHeight: "60vh" }}>
      <div style={{ textAlign: "center", color: "#938ea1" }}>
        <Loader2 size={32} style={{ animation: "spin 1s linear infinite", marginBottom: 16 }} />
        <p style={{ fontSize: 14 }}>验证登录状态…</p>
      </div>
    </main>
  );
}

function LoginRequired() {
  return (
    <main className="platform-main" style={{ display: "flex", alignItems: "center", justifyContent: "center", minHeight: "60vh" }}>
      <div style={{ textAlign: "center", maxWidth: 400 }}>
        <div style={{ width: 56, height: 56, borderRadius: 14, background: "rgba(124,92,255,.12)", display: "flex", alignItems: "center", justifyContent: "center", margin: "0 auto 16px" }}>
          <ShieldAlert size={28} style={{ color: "#cabeff" }} />
        </div>
        <h2 style={{ color: "#e4e1e8", marginBottom: 8, fontSize: 20 }}>请先登录</h2>
        <p style={{ color: "#938ea1", fontSize: 14, lineHeight: 1.6 }}>
          此页面需要登录后才能访问。请点击右上角的「登录」按钮，或返回主页浏览公开内容。
        </p>
      </div>
    </main>
  );
}

function ForbiddenPage({ userRole }: { userRole: string }) {
  return (
    <main className="platform-main" style={{ display: "flex", alignItems: "center", justifyContent: "center", minHeight: "60vh" }}>
      <div style={{ textAlign: "center", maxWidth: 420 }}>
        <div style={{ width: 56, height: 56, borderRadius: 14, background: "rgba(245,158,11,.12)", display: "flex", alignItems: "center", justifyContent: "center", margin: "0 auto 16px" }}>
          <ShieldAlert size={28} style={{ color: "#f59e0b" }} />
        </div>
        <h2 style={{ color: "#e4e1e8", marginBottom: 8, fontSize: 20 }}>无权限访问</h2>
        <p style={{ color: "#938ea1", fontSize: 14, lineHeight: 1.6 }}>
          您的账号角色为 <strong style={{ color: "#cabeff" }}>{userRole}</strong>，没有访问此页面的权限。如需提升权限，请联系系统管理员。
        </p>
      </div>
    </main>
  );
}
