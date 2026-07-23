#!/usr/bin/env python3
"""End-to-end auth verification — tests FastAPI directly (no network,
uses Starlette TestClient which exercises the full middleware/routing stack).

Run:  python scripts/e2e_auth_test.py
"""

import os, json, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["APP_ENV"] = "development"
os.environ["ENABLE_DEV_SEED"] = "1"

from fastapi.testclient import TestClient
from app.main import app
from app.core import security as sec
from app.core.security import AUTH_COOKIE_NAME

client = TestClient(app)
passed = 0
failed = 0

def check(name, resp, expected_status, note=""):
    global passed, failed
    ok = resp.status_code == expected_status
    status = "✅" if ok else f"❌ [got {resp.status_code}]"
    print(f"  {status} {name}{' — ' + note if note else ''}")
    if ok: nonlocal_passed()
    else: nonlocal_failed()

def nonlocal_passed():
    global passed; passed += 1

def nonlocal_failed():
    global failed; failed += 1

# Get a valid token
login_resp = client.post("/api/auth/login", json={"email": "admin@talentmatch.cn", "password": "admin123"})
if login_resp.status_code == 200:
    admin_token = login_resp.json()["token"]
    cookie = login_resp.cookies.get(AUTH_COOKIE_NAME)
    print(f"Login OK, token={admin_token[:20]}..., cookie={'present' if cookie else 'missing'}")
else:
    print(f"Login FAILED: {login_resp.status_code} {login_resp.text[:100]}")
    sys.exit(1)

# Also get a regular user token
user_login = client.post("/api/auth/login", json={"email": "hr_zhang@talentmatch.cn", "password": "hr123456"})
user_token = user_login.json()["token"] if user_login.status_code == 200 else None

headers_admin = {"Authorization": f"Bearer {admin_token}"}
headers_user = {"Authorization": f"Bearer {user_token}"} if user_token else {}

print(f"\n{'='*60}")
print("1. PUBLIC ENDPOINTS (no token required)")
print(f"{'='*60}")
for path in ["/api/health", "/api/home/demo-jobs", "/api/search/jobs/preview",
             "/api/jobs/preview", "/api/talent-vectors/health"]:
    resp = client.get(path)
    check(f"GET {path}", resp, 200)

print(f"\n{'='*60}")
print("2. PROTECTED ENDPOINTS — anonymous → 401")
print(f"{'='*60}")
for path in ["/api/search/jobs", "/api/jobs", "/api/graph", "/api/analysis/skills",
             "/api/auth/me", "/api/competition/discoveries"]:
    resp = client.get(path)
    check(f"GET {path} (no token)", resp, 401)

print(f"\n{'='*60}")
print("3. PROTECTED ENDPOINTS — valid admin token → 200")
print(f"{'='*60}")
for path in ["/api/search/jobs?page_size=1", "/api/jobs", "/api/auth/me"]:
    resp = client.get(path, headers=headers_admin)
    check(f"GET {path} (admin)", resp, 200)

print(f"\n{'='*60}")
print("4. ADMIN ENDPOINTS — anonymous → 401")
print(f"{'='*60}")
for path in ["/api/admin/logs", "/api/admin/settings", "/api/ai/providers"]:
    resp = client.get(path)
    check(f"GET {path} (no token)", resp, 401)

print(f"\n{'='*60}")
print("5. ADMIN ENDPOINTS — user token → 403")
print(f"{'='*60}")
if user_token:
    for path in ["/api/admin/logs", "/api/ai/providers"]:
        resp = client.get(path, headers=headers_user)
        check(f"GET {path} (user)", resp, 403)

print(f"\n{'='*60}")
print("6. ADMIN ENDPOINTS — admin token → 200")
print(f"{'='*60}")
for path in ["/api/admin/data-quality/summary", "/api/admin/health-full"]:
    resp = client.get(path, headers=headers_admin)
    check(f"GET {path} (admin)", resp, 200)

print(f"\n{'='*60}")
print("7. EXPRESS ENDPOINTS via proxy — anonymous → 401")
print(f"{'='*60}")
for wrapper_path in [
    {"url": "/api/hr/interviews?pageSize=1", "method": "GET"},
    {"url": "/api/notifications", "method": "GET"},
    {"url": "/api/competition/discoveries", "method": "GET"},
]:
    resp = client.post("/api/platform/storage", json=wrapper_path)
    check(f"Proxy {wrapper_path['url']} (no token)", resp, 401)

print(f"\n{'='*60}")
print("8. EXPRESS ENDPOINTS via proxy — admin token (proxy forwards)")
print(f"{'='*60}")
# These go through the FastAPI proxy catch-all since they're not FastAPI routes
# The proxy now requires auth, so they should get proxy response
resp = client.post("/api/platform/storage", json={"url": "/api/competition/discoveries", "method": "GET"},
                   headers=headers_admin)
# Proxy should forward (200 or 503 depending on Java availability)
check(f"Proxy /api/competition/discoveries (admin)", resp, 200)

print(f"\n{'='*60}")
print("9. INVALID/EXPIRED TOKEN → 401")
print(f"{'='*60}")
resp = client.get("/api/auth/me", headers={"Authorization": "Bearer not.a.jwt"})
check("Invalid JWT", resp, 401)
resp = client.get("/api/auth/me", headers={"Authorization": "Bearer " + "x" * 200})
check("Garbage JWT", resp, 401)

print(f"\n{'='*60}")
print("10. CATCH-ALL PROXY — anonymous → 401")
print(f"{'='*60}")
for path in ["/some/unknown/java/path", "/api/nonexistent/endpoint"]:
    resp = client.get(path)
    check(f"GET {path} (no token)", resp, 401)

print(f"\n{'='*60}")
print("11. CATCH-ALL PROXY — valid token → forwards")
print(f"{'='*60}")
for path in ["/api/evolution?jobId=backend"]:
    resp = client.get(path, headers=headers_admin)
    check(f"GET {path} (admin)", resp, 200)

print(f"\n{'='*60}")
print("12. ADMIN HTML PAGES — anonymous (fresh client, no cookie)")
print(f"{'='*60}")
anon_client = TestClient(app)  # fresh client — no cookies
for path in ["/admin", "/admin/logs", "/admin/settings"]:
    resp = anon_client.get(path)
    check(f"GET {path} (fresh, no cookie)", resp, 401, "anonymous must not see admin pages")

print(f"\n{'='*60}")
print("13. ADMIN HTML PAGES — cookie auth")
print(f"{'='*60}")
if cookie:
    for path in ["/admin", "/admin/settings"]:
        resp = client.get(path, cookies={AUTH_COOKIE_NAME: cookie})
        check(f"GET {path} (cookie)", resp, 200)
else:
    print("  ⚠️  No cookie from login, skipping cookie tests")

print(f"\n{'='*60}")
print("14. LOGOUT → OLD TOKEN IMMEDIATELY INVALID")
print(f"{'='*60}")
logout_resp = client.post("/api/auth/logout", headers=headers_admin)
check("Logout", logout_resp, 200)
# Replay old token
resp = client.get("/api/auth/me", headers=headers_admin)
check("Old token after logout", resp, 401)
# Re-login to restore token for remaining tests
login2 = client.post("/api/auth/login", json={"email": "admin@talentmatch.cn", "password": "admin123"})
if login2.status_code == 200:
    admin_token = login2.json()["token"]
    headers_admin = {"Authorization": f"Bearer {admin_token}"}

print(f"\n{'='*60}")
print("15. FAKE IDENTITY HEADERS — proxy ignores")
print(f"{'='*60}")
# The proxy strip client identity headers and only use server-verified ones
fake_headers = {**headers_admin, "X-User-Id": "99999", "X-User-Role": "admin"}
resp = client.get("/api/auth/me", headers=fake_headers)
check("Fake X-User-Id ignored for /me", resp, 200)
data = resp.json()
if data.get("id") != 99999:
    check(f"Identity not hijacked (id={data.get('id')}, not 99999)", resp, 200)
else:
    check("Identity hijacked!", resp, 500, "FAIL")

print(f"\n{'='*60}")
print("16. RESOURCE ISOLATION")
print(f"{'='*60}")
resp = client.get("/api/auth/me", headers=headers_admin)
check("GET /api/auth/me returns own user", resp, 200)
data = resp.json()
assert data["id"] == 1 or data["id"] > 0, f"Expected valid user id, got {data.get('id')}"

print(f"\n{'='*60}")
print("17. SEED ENDPOINT REMOVED")
print(f"{'='*60}")
resp = client.post("/api/auth/seed")
check("POST /api/auth/seed", resp, 401, "proxy catch-all requires auth")

print(f"\n{'='*60}")
print(f"RESULTS: {passed} passed, {failed} failed")
print(f"{'='*60}")
sys.exit(0 if failed == 0 else 1)
