import { useState, useEffect, useRef, useCallback } from "react";
import { X, LogIn, Eye, EyeOff, ShieldAlert, CheckCircle, Mail, User, Lock } from "lucide-react";
import {
  login,
  sendRegisterCode,
  register,
  sendPasswordResetCode,
  resetPassword,
  type AuthUser,
} from "../../auth";

type AuthMode = "login" | "register" | "forgot-password";

interface LoginModalProps {
  open: boolean;
  onClose: () => void;
  onLoginSuccess: (user: AuthUser) => void;
}

export default function LoginModal({ open, onClose, onLoginSuccess }: LoginModalProps) {
  const [mode, setMode] = useState<AuthMode>("login");

  // Shared fields
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  // Register fields
  const [name, setName] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [registerCode, setRegisterCode] = useState("");

  // Forgot password fields
  const [newPassword, setNewPassword] = useState("");
  const [showNewPassword, setShowNewPassword] = useState(false);
  const [forgotCode, setForgotCode] = useState("");

  // UI state
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [loading, setLoading] = useState(false);
  const [sendingCode, setSendingCode] = useState(false);
  const [codeCooldown, setCodeCooldown] = useState(0);
  const [showAccounts, setShowAccounts] = useState(false);

  const emailRef = useRef<HTMLInputElement>(null);
  const codeTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // Reset state when mode changes
  const switchMode = useCallback((newMode: AuthMode) => {
    setMode(newMode);
    setError("");
    setSuccess("");
    setPassword("");
    setShowPassword(false);
    setConfirmPassword("");
    setShowConfirmPassword(false);
    setRegisterCode("");
    setNewPassword("");
    setShowNewPassword(false);
    setForgotCode("");
    setCodeCooldown(0);
    if (codeTimerRef.current) {
      clearInterval(codeTimerRef.current);
      codeTimerRef.current = null;
    }
    // Keep email across mode switches
  }, []);

  // Focus email on mode switch
  useEffect(() => {
    emailRef.current?.focus();
  }, [mode]);

  // Cleanup timer on unmount
  useEffect(() => {
    return () => {
      if (codeTimerRef.current) clearInterval(codeTimerRef.current);
    };
  }, []);

  // Handle Escape key
  useEffect(() => {
    if (!open) return;
    const handler = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [open, onClose]);

  // Start cooldown timer
  const startCooldown = useCallback((seconds: number) => {
    setCodeCooldown(seconds);
    if (codeTimerRef.current) clearInterval(codeTimerRef.current);
    codeTimerRef.current = setInterval(() => {
      setCodeCooldown((prev) => {
        if (prev <= 1) {
          if (codeTimerRef.current) clearInterval(codeTimerRef.current);
          return 0;
        }
        return prev - 1;
      });
    }, 1000);
  }, []);

  if (!open) return null;

  // ──── Send Code (register & forgot password) ────
  const handleSendRegisterCode = async () => {
    setError("");
    setSuccess("");
    if (!email.trim()) {
      setError("请先输入邮箱地址");
      return;
    }
    setSendingCode(true);
    try {
      const result = await sendRegisterCode(email.trim());
      startCooldown(result.resend_after || 60);
      setSuccess(`验证码已发送至 ${email.trim()}，${result.expires_in} 秒内有效`);
    } catch (err: any) {
      setError(err.message || "验证码发送失败");
    } finally {
      setSendingCode(false);
    }
  };

  const handleSendForgotCode = async () => {
    setError("");
    setSuccess("");
    if (!email.trim()) {
      setError("请先输入邮箱地址");
      return;
    }
    setSendingCode(true);
    try {
      const result = await sendPasswordResetCode(email.trim());
      startCooldown(60);
      setSuccess(result.message || "如果该邮箱已注册，验证码邮件将很快送达");
    } catch (err: any) {
      if (err.message?.includes("过于频繁")) {
        setError(err.message);
      } else {
        // For forgot password, don't reveal specific errors
        setSuccess("如果该邮箱已注册，验证码邮件将很快送达");
      }
    } finally {
      setSendingCode(false);
    }
  };

  // ──── Submit handlers ────
  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSuccess("");
    if (!email.trim() || !password) {
      setError("请填写邮箱和密码");
      return;
    }
    setLoading(true);
    try {
      const result = await login(email.trim(), password);
      onLoginSuccess(result.user);
      onClose();
    } catch (err: any) {
      setError(err.message || "登录失败，请稍后重试");
    } finally {
      setLoading(false);
    }
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSuccess("");

    if (!name.trim()) { setError("请填写姓名"); return; }
    if (name.trim().length < 2) { setError("姓名至少需要 2 个字符"); return; }
    if (!email.trim()) { setError("请填写邮箱"); return; }
    if (!registerCode.trim()) { setError("请填写验证码"); return; }
    if (!password) { setError("请填写密码"); return; }
    if (password.length < 8) { setError("密码长度至少 8 位"); return; }
    if (password !== confirmPassword) { setError("两次输入的密码不一致"); return; }

    setLoading(true);
    try {
      const result = await register(name.trim(), email.trim(), password, registerCode.trim());
      setSuccess("注册成功！请登录");
      // Switch to login and pre-fill email
      setMode("login");
      setPassword("");
      setConfirmPassword("");
      setRegisterCode("");
      setName("");
    } catch (err: any) {
      setError(err.message || "注册失败");
    } finally {
      setLoading(false);
    }
  };

  const handleResetPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSuccess("");

    if (!email.trim()) { setError("请填写邮箱"); return; }
    if (!forgotCode.trim()) { setError("请填写验证码"); return; }
    if (!newPassword) { setError("请填写新密码"); return; }
    if (newPassword.length < 8) { setError("密码长度至少 8 位"); return; }
    if (newPassword !== confirmPassword) { setError("两次输入的密码不一致"); return; }

    setLoading(true);
    try {
      const result = await resetPassword(email.trim(), forgotCode.trim(), newPassword);
      setSuccess(result.message || "密码已重置，请重新登录");
      // Clear any existing tokens
      localStorage.removeItem("talentmatch_token");
      localStorage.removeItem("talentmatch_user");
      // Switch to login and pre-fill email
      setTimeout(() => {
        setMode("login");
        setNewPassword("");
        setConfirmPassword("");
        setForgotCode("");
        setSuccess("");
      }, 2000);
    } catch (err: any) {
      setError(err.message || "密码重置失败");
    } finally {
      setLoading(false);
    }
  };

  // ──── Dev test accounts ────
  const fillAccount = (acct: { email: string; password: string }) => {
    setEmail(acct.email);
    setPassword(acct.password);
    setShowAccounts(false);
  };

  // ──── Render ────
  return (
    <div className="login-overlay" onClick={onClose}>
      <div className="login-modal" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="认证">
        {/* Close button */}
        <button className="login-close" onClick={onClose} aria-label="关闭">
          <X size={20} />
        </button>

        {/* Header */}
        <div className="login-header">
          <div className="login-icon-wrap">
            <LogIn size={22} />
          </div>
          <h2>
            {mode === "login" && "登录 TalentMatch"}
            {mode === "register" && "注册 TalentMatch"}
            {mode === "forgot-password" && "找回密码"}
          </h2>
          <p>
            {mode === "login" && "登录后可查看完整岗位数据与人岗匹配结果"}
            {mode === "register" && "创建您的 TalentMatch 账号"}
            {mode === "forgot-password" && "通过邮箱验证码重置密码"}
          </p>
        </div>

        {/* Error */}
        {error && (
          <div className="login-error" role="alert" aria-live="assertive">
            <ShieldAlert size={16} />
            <span>{error}</span>
          </div>
        )}

        {/* Success */}
        {success && (
          <div className="login-success" role="status" aria-live="polite">
            <CheckCircle size={16} />
            <span>{success}</span>
          </div>
        )}

        {/* === LOGIN FORM === */}
        {mode === "login" && (
          <form onSubmit={handleLogin} className="login-form">
            <label>
              <span>邮箱</span>
              <input
                type="email"
                placeholder="admin@talentmatch.cn"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                ref={emailRef}
                autoComplete="email"
              />
            </label>
            <label>
              <span>密码</span>
              <div className="login-password-wrap">
                <input
                  type={showPassword ? "text" : "password"}
                  placeholder="••••••••"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete="current-password"
                />
                <button
                  type="button"
                  className="login-password-toggle"
                  onClick={() => setShowPassword(!showPassword)}
                  tabIndex={-1}
                  aria-label={showPassword ? "隐藏密码" : "显示密码"}
                >
                  {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </label>
            <button type="submit" className="login-submit" disabled={loading}>
              {loading ? "登录中…" : "登 录"}
            </button>

            {/* Mode switches */}
            <div className="login-mode-switches">
              <button type="button" className="login-link" onClick={() => switchMode("forgot-password")}>
                忘记密码？
              </button>
              <button type="button" className="login-link" onClick={() => switchMode("register")}>
                没有账号？立即注册
              </button>
            </div>

            {/* Test accounts — dev only */}
            {import.meta.env.DEV && (
              <div className="login-accounts-hint">
                <button
                  className="login-accounts-toggle"
                  type="button"
                  onClick={() => setShowAccounts(!showAccounts)}
                >
                  {showAccounts ? "隐藏" : "查看"}测试账号 →
                </button>
                {showAccounts && (
                  <div className="login-accounts-list">
                    {[
                      { email: "admin@talentmatch.cn", password: "admin123", label: "管理员" },
                      { email: "hr_zhang@talentmatch.cn", password: "hr123456", label: "张HR" },
                      { email: "hr_li@talentmatch.cn", password: "hr123456", label: "李HR" },
                      { email: "iv_wang@talentmatch.cn", password: "iv123456", label: "王面试官" },
                      { email: "iv_chen@talentmatch.cn", password: "iv123456", label: "陈面试官" },
                    ].map((acct) => (
                      <button
                        key={acct.email}
                        className="login-account-chip"
                        type="button"
                        onClick={() => fillAccount(acct)}
                      >
                        <strong>{acct.label}</strong>
                        <code>{acct.email}</code>
                        <span className="chip-pw">{acct.password}</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}
          </form>
        )}

        {/* === REGISTER FORM === */}
        {mode === "register" && (
          <form onSubmit={handleRegister} className="login-form">
            <label>
              <span>姓名</span>
              <input
                type="text"
                placeholder="您的姓名"
                value={name}
                onChange={(e) => setName(e.target.value)}
                autoComplete="name"
              />
            </label>
            <label>
              <span>邮箱</span>
              <input
                type="email"
                placeholder="user@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                ref={emailRef}
                autoComplete="email"
              />
            </label>
            <label>
              <span>邮箱验证码</span>
              <div className="login-code-row">
                <input
                  type="text"
                  placeholder="6位数字"
                  value={registerCode}
                  onChange={(e) => setRegisterCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
                  maxLength={6}
                  autoComplete="one-time-code"
                  className="login-code-input"
                />
                <button
                  type="button"
                  className="login-code-btn"
                  onClick={handleSendRegisterCode}
                  disabled={sendingCode || codeCooldown > 0}
                >
                  {sendingCode ? "发送中…"
                    : codeCooldown > 0 ? `${codeCooldown}s 后重发`
                    : "发送验证码"}
                </button>
              </div>
            </label>
            <label>
              <span>密码</span>
              <div className="login-password-wrap">
                <input
                  type={showPassword ? "text" : "password"}
                  placeholder="至少8位，含字母、数字、符号中两类"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete="new-password"
                />
                <button
                  type="button"
                  className="login-password-toggle"
                  onClick={() => setShowPassword(!showPassword)}
                  tabIndex={-1}
                  aria-label={showPassword ? "隐藏密码" : "显示密码"}
                >
                  {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </label>
            <label>
              <span>确认密码</span>
              <div className="login-password-wrap">
                <input
                  type={showConfirmPassword ? "text" : "password"}
                  placeholder="再次输入密码"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  autoComplete="new-password"
                />
                <button
                  type="button"
                  className="login-password-toggle"
                  onClick={() => setShowConfirmPassword(!showConfirmPassword)}
                  tabIndex={-1}
                  aria-label={showConfirmPassword ? "隐藏密码" : "显示密码"}
                >
                  {showConfirmPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </label>
            <button type="submit" className="login-submit" disabled={loading}>
              {loading ? "注册中…" : "注 册"}
            </button>
            <div className="login-mode-switches">
              <button type="button" className="login-link" onClick={() => switchMode("login")}>
                已有账号？返回登录
              </button>
            </div>
          </form>
        )}

        {/* === FORGOT PASSWORD FORM === */}
        {mode === "forgot-password" && (
          <form onSubmit={handleResetPassword} className="login-form">
            <label>
              <span>邮箱</span>
              <input
                type="email"
                placeholder="user@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                ref={emailRef}
                autoComplete="email"
              />
            </label>
            <label>
              <span>验证码</span>
              <div className="login-code-row">
                <input
                  type="text"
                  placeholder="6位数字"
                  value={forgotCode}
                  onChange={(e) => setForgotCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
                  maxLength={6}
                  autoComplete="one-time-code"
                  className="login-code-input"
                />
                <button
                  type="button"
                  className="login-code-btn"
                  onClick={handleSendForgotCode}
                  disabled={sendingCode || codeCooldown > 0}
                >
                  {sendingCode ? "发送中…"
                    : codeCooldown > 0 ? `${codeCooldown}s 后重发`
                    : "发送验证码"}
                </button>
              </div>
            </label>
            <label>
              <span>新密码</span>
              <div className="login-password-wrap">
                <input
                  type={showNewPassword ? "text" : "password"}
                  placeholder="至少8位，含字母、数字、符号中两类"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  autoComplete="new-password"
                />
                <button
                  type="button"
                  className="login-password-toggle"
                  onClick={() => setShowNewPassword(!showNewPassword)}
                  tabIndex={-1}
                  aria-label={showNewPassword ? "隐藏密码" : "显示密码"}
                >
                  {showNewPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </label>
            <label>
              <span>确认新密码</span>
              <div className="login-password-wrap">
                <input
                  type={showConfirmPassword ? "text" : "password"}
                  placeholder="再次输入新密码"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  autoComplete="new-password"
                />
                <button
                  type="button"
                  className="login-password-toggle"
                  onClick={() => setShowConfirmPassword(!showConfirmPassword)}
                  tabIndex={-1}
                  aria-label={showConfirmPassword ? "隐藏密码" : "显示密码"}
                >
                  {showConfirmPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </label>
            <button type="submit" className="login-submit" disabled={loading}>
              {loading ? "重置中…" : "重置密码"}
            </button>
            <div className="login-mode-switches">
              <button type="button" className="login-link" onClick={() => switchMode("login")}>
                返回登录
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
