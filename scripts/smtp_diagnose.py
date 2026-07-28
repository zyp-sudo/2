"""SMTP 连通性独立诊断 — 不需要启动服务器，直接测试。

用法：
  python scripts/smtp_diagnose.py yourname@qq.com 你的授权码

或者交互式输入：
  python scripts/smtp_diagnose.py
"""

import sys
import socket
import smtplib
import time

# ---- 内置预设表 ----
PRESETS = {
    "qq.com":       ("smtp.qq.com", 465, "ssl"),
    "foxmail.com":  ("smtp.qq.com", 465, "ssl"),
    "163.com":      ("smtp.163.com", 587, "starttls"),
    "126.com":      ("smtp.126.com", 465, "ssl"),
    "yeah.net":     ("smtp.yeah.net", 465, "ssl"),
    "gmail.com":    ("smtp.gmail.com", 465, "ssl"),
    "outlook.com":  ("smtp-mail.outlook.com", 587, "starttls"),
    "hotmail.com":  ("smtp-mail.outlook.com", 587, "starttls"),
    "live.com":     ("smtp-mail.outlook.com", 587, "starttls"),
    "aliyun.com":   ("smtp.aliyun.com", 465, "ssl"),
    "sina.com":     ("smtp.sina.com", 465, "ssl"),
    "sohu.com":     ("smtp.sohu.com", 465, "ssl"),
}


def main():
    if len(sys.argv) >= 3:
        email = sys.argv[1]
        auth_secret = sys.argv[2]
    else:
        email = input("发件邮箱: ").strip()
        auth_secret = input("授权码: ").strip()

    if "@" not in email:
        print("错误：请输入完整的邮箱地址")
        return

    domain = email.rsplit("@", 1)[-1].lower()
    preset = PRESETS.get(domain)

    if preset:
        host, port, security = preset
        print(f"\n自动识别: {domain} -> {host}:{port} ({security})")
    else:
        host = input("SMTP 服务器: ").strip()
        port = int(input("端口 (465/587): ").strip() or "465")
        security = input("安全方式 (ssl/starttls): ").strip() or "ssl"

    username = email

    print(f"""
{'='*55}
  诊断参数
{'='*55}
  SMTP 服务器 : {host}:{port}
  安全方式    : {security}
  用户名      : {username}
  授权码      : {auth_secret[:2]}{'*' * (len(auth_secret)-4)}{auth_secret[-2:] if len(auth_secret) > 4 else ''}
{'='*55}
""")

    all_ok = True

    # ---- Step 1: DNS ----
    print("[1/4] DNS 解析 ...", end=" ", flush=True)
    t0 = time.monotonic()
    try:
        ips = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
        ip = ips[0][4][0]
        dt = (time.monotonic() - t0) * 1000
        print(f"OK ({dt:.0f}ms)  {host} -> {ip}")
    except Exception as e:
        dt = (time.monotonic() - t0) * 1000
        print(f"FAIL ({dt:.0f}ms)  {e}")
        print("   → 原因: 无法解析 SMTP 服务器域名，检查 DNS / 网络连接")
        all_ok = False

    if not all_ok:
        return

    # ---- Step 2: TCP ----
    print(f"[2/4] TCP 连接 {host}:{port} ...", end=" ", flush=True)
    t0 = time.monotonic()
    try:
        sock = socket.create_connection((host, port), timeout=10)
        sock.close()
        dt = (time.monotonic() - t0) * 1000
        print(f"OK ({dt:.0f}ms)  端口可达")
    except socket.timeout:
        dt = (time.monotonic() - t0) * 1000
        print(f"TIMEOUT ({dt:.0f}ms)")
        print("   → 原因: 连接超时 — 很可能防火墙阻止了出站 SMTP 连接")
        # Try alternate port
        alt = 587 if port == 465 else 465
        print(f"   → 尝试备用端口 {host}:{alt} ...", end=" ", flush=True)
        t1 = time.monotonic()
        try:
            sock2 = socket.create_connection((host, alt), timeout=10)
            sock2.close()
            dt1 = (time.monotonic() - t1) * 1000
            print(f"OK ({dt1:.0f}ms)  请将端口改为 {alt}")
        except Exception:
            dt1 = (time.monotonic() - t1) * 1000
            print(f"也超时 ({dt1:.0f}ms)")
            print("   → 确认: 你的网络（防火墙/ISP）阻止了出站 SMTP 端口")
            print("   → 解决方案:")
            print("       1. 切换到 capture 模式（Admin Panel → 邮件管理 → 点 Capture 标签）")
            print("       2. 验证码在后台记录中查看，手动发送给用户")
            print("       3. 或使用 VPN/代理 后重试 SMTP")
        all_ok = False
    except ConnectionRefusedError:
        dt = (time.monotonic() - t0) * 1000
        print(f"REFUSED ({dt:.0f}ms)")
        print("   → 原因: 端口连接被拒绝，可能是端口号或安全方式不对")
        all_ok = False
    except OSError as e:
        dt = (time.monotonic() - t0) * 1000
        print(f"FAIL ({dt:.0f}ms)  {e}")
        print("   → 原因: 网络不可达")
        all_ok = False

    if not all_ok:
        return

    # ---- Step 3: SMTP Handshake ----
    print(f"[3/4] SMTP {security.upper()} 握手 ...", end=" ", flush=True)
    t0 = time.monotonic()
    try:
        if security == "ssl":
            conn = smtplib.SMTP_SSL(host, port, timeout=15)
        else:
            conn = smtplib.SMTP(host, port, timeout=15)
            conn.starttls()
        greeting = conn.ehlo_resp if hasattr(conn, 'ehlo_resp') else ""
        dt = (time.monotonic() - t0) * 1000
        print(f"OK ({dt:.0f}ms)  服务器响应正常")
        conn.quit()
    except smtplib.SMTPNotSupportedError:
        dt = (time.monotonic() - t0) * 1000
        alt_sec = "starttls" if security == "ssl" else "ssl"
        print(f"不兼容 ({dt:.0f}ms)")
        print(f"   → 尝试 {alt_sec.upper()} ...", end=" ", flush=True)
        t1 = time.monotonic()
        try:
            if alt_sec == "ssl":
                conn = smtplib.SMTP_SSL(host, port, timeout=15)
            else:
                conn = smtplib.SMTP(host, port, timeout=15)
                conn.starttls()
            conn.quit()
            dt1 = (time.monotonic() - t1) * 1000
            print(f"OK ({dt1:.0f}ms)  请将安全方式切换为 {alt_sec}")
        except Exception as e2:
            dt1 = (time.monotonic() - t1) * 1000
            print(f"也失败 ({dt1:.0f}ms): {e2}")
            all_ok = False
    except smtplib.SMTPConnectError:
        dt = (time.monotonic() - t0) * 1000
        print(f"CONNECT FAIL ({dt:.0f}ms)")
        all_ok = False
    except Exception as e:
        dt = (time.monotonic() - t0) * 1000
        print(f"FAIL ({dt:.0f}ms)  {e}")
        all_ok = False

    if not all_ok:
        return

    # ---- Step 4: Login ----
    print(f"[4/4] SMTP 登录认证 ...", end=" ", flush=True)
    t0 = time.monotonic()
    try:
        if security == "ssl":
            conn = smtplib.SMTP_SSL(host, port, timeout=15)
        else:
            conn = smtplib.SMTP(host, port, timeout=15)
            conn.starttls()
        conn.login(username, auth_secret)
        dt = (time.monotonic() - t0) * 1000
        print(f"OK ({dt:.0f}ms)  ✅")
        conn.quit()
    except smtplib.SMTPAuthenticationError as e:
        dt = (time.monotonic() - t0) * 1000
        print(f"认证失败 ({dt:.0f}ms)")
        print(f"   → 错误: {e}")
        print("   → 原因: 授权码或用户名不正确")
        print("   → 提示: 授权码不是邮箱登录密码！需要在邮箱设置中单独生成")
        all_ok = False
    except Exception as e:
        dt = (time.monotonic() - t0) * 1000
        print(f"FAIL ({dt:.0f}ms)  {e}")
        all_ok = False

    print()
    if all_ok:
        print("=" * 55)
        print("  ✅ 全部通过！SMTP 配置正确，可以正常发送邮件。")
        print("=" * 55)
    else:
        print("=" * 55)
        print("  ❌ 诊断未全部通过，请根据上面提示修复。")
        print("=" * 55)


if __name__ == "__main__":
    main()
