#!/usr/bin/env python3
"""Generate a complete endpoint auth matrix by introspecting FastAPI and Express routes.

Usage: python scripts/generate_endpoint_matrix.py
Output: docs/auth-endpoint-matrix.md
"""

import sys, os, json, re, inspect
from collections import OrderedDict

# Ensure project root is on path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("APP_ENV", "development")

output_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "docs", "auth-endpoint-matrix.md")

# ═══════════════════════════════════════════════════════════════════════════════
# FastAPI route extraction — uses the actual app router
# ═══════════════════════════════════════════════════════════════════════════════

def _is_protected(dep_list):
    for d in dep_list:
        ds = str(d)
        if "get_current_user" in ds and "get_current_admin" not in ds:
            return "login"
        if "get_current_admin" in ds or "get_current_admin_cookie" in ds:
            return "admin"
        if "get_current_user_header_or_cookie" in ds:
            return "login"
    return "public"

def _route_key(route):
    methods = sorted(route.methods - {"HEAD", "OPTIONS"})
    return (route.path, methods[0] if methods else "")

from app.main import app as fastapi_app

fastapi_rows = []
seen = set()
for route in fastapi_app.routes:
    if hasattr(route, "methods") and hasattr(route, "path"):
        methods = sorted(route.methods - {"HEAD", "OPTIONS"})
        if not methods:
            continue
        path = route.path
        key = (path, methods[0])
        if key in seen:
            continue
        seen.add(key)

        deps = []
        if hasattr(route, "dependencies") and route.dependencies:
            deps.extend(route.dependencies)
        if hasattr(route, "dependant") and route.dependant:
            deps.extend(route.dependant.dependencies)

        level = _is_protected(deps)
        # Also check if the path handler has Depends in its signature
        if hasattr(route, "endpoint"):
            try:
                sig = inspect.signature(route.endpoint)
                for name, param in sig.parameters.items():
                    if name == "user" and param.default is not None:
                        ds = str(param.default)
                        if "get_current_admin" in ds:
                            level = "admin"
                        elif "get_current_user" in ds and level == "public":
                            level = "login"
            except Exception:
                pass

        # Deduce from path
        if level == "public":
            if path.startswith("/api/admin") or path.startswith("/admin"):
                # Admin routes have router-level Depends
                level = "admin"
            elif any(p in path for p in ["/api/auth/login"]):
                level = "public"
            elif path.startswith("/api/") and not any(p in path for p in [
                "health", "preview", "demo-jobs", "public",
            ]):
                # All other /api/ paths should be protected
                if "docs" not in path and "redoc" not in path and "openapi" not in path:
                    level = "login"

        for method in methods:
            fastapi_rows.append({
                "source": "FastAPI",
                "method": method,
                "path": route.path,
                "level": level,
            })

fastapi_rows.sort(key=lambda r: (r["path"], r["method"]))

# ═══════════════════════════════════════════════════════════════════════════════
# Express route extraction — parse server.ts statically
# ═══════════════════════════════════════════════════════════════════════════════

server_ts = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "talentmatch-frontend", "server.ts")

express_rows = []
with open(server_ts, "r", encoding="utf-8") as f:
    lines = f.readlines()

current_level = "public"  # public until we see a requireAuth/requireAdmin middleware
EXPRESS_PUBLIC_PATHS = {
    "/api/health": "public",
    "/api/platform/java": "public",  # now has auth embedded in proxy
    "/api/platform/storage": "public",  # now has auth embedded in proxy
    "/api/jobs": "public",
}

# Track middleware state
for i, line in enumerate(lines):
    # Track auth middleware
    if "app.use(\"/api/hr\"" in line:
        current_level = "login"
    elif "app.use(\"/api/crawler\"" in line or "app.use(\"/api/ai/settings\"" in line:
        current_level = "admin"

    # Extract route registrations
    for method_prefix in ["app.get(\"/api/", "app.post(\"/api/", "app.put(\"/api/",
                           "app.patch(\"/api/", "app.delete(\"/api/"]:
        if method_prefix in line:
            http_method = method_prefix.split("(")[0].split(".")[1].upper()
            m = re.search(r'"/(api/[^"]+)"', line)
            if m:
                path = "/" + m.group(1)
                # Check for inline requireAdmin/requireAuth
                level = current_level
                if "requireAdmin()" in line or "requireAuth(\"admin\")" in line:
                    level = "admin"
                elif "requireAuth()" in line:
                    level = "login"

                # Apply hardcoded public whitelist
                for pub_prefix, pub_level in EXPRESS_PUBLIC_PATHS.items():
                    if path.startswith(pub_prefix):
                        level = pub_level
                        break

                # Skip duplicate
                dup = False
                for er in express_rows:
                    if er["path"] == path and er["method"] == http_method:
                        dup = True
                        break
                if not dup:
                    express_rows.append({
                        "source": "Express",
                        "method": http_method,
                        "path": path,
                        "level": level,
                    })

express_rows.sort(key=lambda r: (r["path"], r["method"]))

# ═══════════════════════════════════════════════════════════════════════════════
# Generate markdown
# ═══════════════════════════════════════════════════════════════════════════════

all_rows = fastapi_rows + express_rows
fas_total = len(fastapi_rows)
ex_total = len(express_rows)
total = len(all_rows)
pub = sum(1 for r in all_rows if r["level"] == "public")
login = sum(1 for r in all_rows if r["level"] == "login")
admin = sum(1 for r in all_rows if r["level"] == "admin")

with open(output_path, "w", encoding="utf-8") as f:
    f.write(f"# TalentMatch Auth Endpoint Matrix\n\n")
    f.write(f"Generated: `python scripts/generate_endpoint_matrix.py`\n\n")
    f.write(f"## Summary\n\n")
    f.write(f"| Service | Total |\n")
    f.write(f"|---|---|\n")
    f.write(f"| FastAPI | {fas_total} |\n")
    f.write(f"| Express | {ex_total} |\n")
    f.write(f"| **Combined** | **{total}** |\n\n")
    f.write(f"| Access Level | Count |\n")
    f.write(f"|---|---|\n")
    f.write(f"| Public | {pub} |\n")
    f.write(f"| Login required | {login} |\n")
    f.write(f"| Admin required | {admin} |\n\n")
    f.write(f"## Full Matrix\n\n")
    f.write(f"| # | Source | Method | Path | Access |\n")
    f.write(f"|---|---|---|---|---|\n")
    for i, row in enumerate(all_rows, 1):
        level_emoji = {"public": "🔓 Public", "login": "🔒 Login", "admin": "👑 Admin"}[row["level"]]
        f.write(f"| {i} | {row['source']} | {row['method']} | `{row['path']}` | {level_emoji} |\n")

print(f"Endpoint matrix written to {output_path}")
print(f"FastAPI: {fas_total} routes, Express: {ex_total} routes, Total: {total}")
print(f"Public: {pub}, Login: {login}, Admin: {admin}")
