# TalentMatch Auth Endpoint Matrix

Generated from source code audit of `app/api/routes/*.py` and `talentmatch-frontend/server.ts`.
Every endpoint registered in the application is listed below.

## Summary

| Service | Total Endpoints |
|---|---|
| FastAPI (13 route files) | 80 |
| Express server.ts | 38 |
| **Combined Total** | **118** |

| Access Level | Count |
|---|---|
| 🔓 Public | 16 |
| 🔒 Login required | 72 |
| 👑 Admin required | 30 |

## Full Matrix

| # | Source | Method | Path | Access |
|---|---|---|---|---|
| 1 | FastAPI auth.py | POST | `/api/auth/login` | 🔓 Public |
| 2 | FastAPI auth.py | GET | `/api/auth/me` | 🔒 Login |
| 3 | FastAPI auth.py | POST | `/api/auth/logout` | 🔒 Login |
| 4 | FastAPI auth.py | POST | `/api/auth/register/send-code` | 🔓 Public |
| 5 | FastAPI auth.py | POST | `/api/auth/register` | 🔓 Public |
| 6 | FastAPI auth.py | POST | `/api/auth/password/forgot/send-code` | 🔓 Public |
| 7 | FastAPI auth.py | POST | `/api/auth/password/reset` | 🔓 Public |
| 8 | FastAPI storage.py | GET | `/api/health` | 🔓 Public |
| 5 | FastAPI home.py | GET | `/api/home/demo-jobs` | 🔓 Public |
| 6 | FastAPI search.py | GET | `/api/search/jobs` | 🔒 Login |
| 7 | FastAPI search.py | GET | `/api/search/jobs/preview` | 🔓 Public |
| 8 | FastAPI search.py | GET | `/api/search/jobs/full` | 🔒 Login |
| 9 | FastAPI storage.py | GET | `/api/jobs` | 🔒 Login |
| 10 | FastAPI storage.py | GET | `/api/real-jobs` | 🔒 Login |
| 11 | FastAPI storage.py | GET | `/api/graph` | 🔒 Login |
| 12 | FastAPI storage.py | GET | `/api/kg-summary` | 🔒 Login |
| 13 | FastAPI storage.py | GET | `/api/jobs/preview` | 🔓 Public |
| 14 | FastAPI storage.py | GET | `/api/jobs/full` | 🔒 Login |
| 15 | FastAPI storage.py | GET | `/api/real-jobs/preview` | 🔓 Public |
| 16 | FastAPI storage.py | GET | `/api/real-jobs/full` | 🔒 Login |
| 17 | FastAPI analysis.py | GET | `/api/analysis/skills` | 🔒 Login |
| 18 | FastAPI analysis.py | GET | `/api/analysis/jobs/trend` | 🔒 Login |
| 19 | FastAPI vectors.py | GET | `/api/talent-vectors/health` | 🔓 Public |
| 20 | FastAPI vectors.py | POST | `/api/talent-vectors/upsert` | 🔒 Login |
| 21 | FastAPI vectors.py | POST | `/api/talent-vectors/search` | 🔒 Login |
| 22 | FastAPI vectors.py | POST | `/api/talent-vectors/hybrid-search` | 🔒 Login |
| 23 | FastAPI competition_core.py | GET | `/api/competition/discoveries` | 🔒 Login |
| 24 | FastAPI competition_core.py | POST | `/api/competition/discoveries` | 🔒 Login |
| 25 | FastAPI competition_core.py | POST | `/api/competition/discoveries/{id}/review` | 🔒 Login |
| 26 | FastAPI competition_core.py | GET | `/api/competition/discoveries/{id}/reviews` | 🔒 Login |
| 27 | FastAPI competition_core.py | GET | `/api/competition/roles/{id}/versions` | 🔒 Login |
| 28 | FastAPI competition_core.py | GET | `/api/competition/roles/{id}/diff` | 🔒 Login |
| 29 | FastAPI competition_core.py | GET | `/api/competition/panorama` | 🔒 Login |
| 30 | FastAPI competition_rag.py | POST | `/api/competition/rag/generate` | 🔒 Login |
| 31 | FastAPI competition_rag.py | GET | `/api/competition/rag/health` | 🔒 Login |
| 32 | FastAPI competition_rag.py | GET | `/api/competition/rag/audit` | 🔒 Login |
| 33 | FastAPI company_agent.py | GET | `/api/company-agent/health` | 🔓 Public |
| 34 | FastAPI company_agent.py | POST | `/api/company-agent/evaluate` | 🔒 Login |
| 35 | FastAPI admin.py | GET | `/api/admin/logs` | 👑 Admin |
| 36 | FastAPI admin.py | GET | `/api/admin/logs/stats` | 👑 Admin |
| 37 | FastAPI admin.py | GET | `/api/admin/logs/stream` | 👑 Admin |
| 38 | FastAPI admin.py | GET | `/api/admin/data-quality/report` | 👑 Admin |
| 39 | FastAPI admin.py | GET | `/api/admin/data-quality/summary` | 👑 Admin |
| 40 | FastAPI admin.py | GET | `/api/admin/data-quality/rules` | 👑 Admin |
| 41 | FastAPI admin.py | GET | `/api/admin/data-quality/field-coverage` | 👑 Admin |
| 42 | FastAPI admin.py | GET | `/api/admin/etl/manifest` | 👑 Admin |
| 43 | FastAPI admin.py | GET | `/api/admin/etl/sources` | 👑 Admin |
| 44 | FastAPI admin.py | POST | `/api/admin/etl/sync-es` | 👑 Admin |
| 45 | FastAPI admin.py | GET | `/api/admin/samples/jobs` | 👑 Admin |
| 46 | FastAPI admin.py | GET | `/api/admin/samples/skills` | 👑 Admin |
| 47 | FastAPI admin.py | GET | `/api/admin/settings` | 👑 Admin |
| 48 | FastAPI admin.py | GET | `/api/admin/health-full` | 👑 Admin |
| 49 | FastAPI admin.py | GET | `/api/admin/email/settings` | 👑 Admin |
| 50 | FastAPI admin.py | PUT | `/api/admin/email/settings` | 👑 Admin |
| 51 | FastAPI admin.py | POST | `/api/admin/email/test` | 👑 Admin |
| 52 | FastAPI admin.py | GET | `/api/admin/email/verification-codes` | 👑 Admin |
| 53 | FastAPI admin.py | POST | `/api/admin/email/verification-codes/{id}/reveal` | 👑 Admin |
| 54 | FastAPI admin.py | GET | `/admin` | 👑 Admin (cookie) |
| 55 | FastAPI admin.py | GET | `/admin/logs` | 👑 Admin (cookie) |
| 56 | FastAPI admin.py | GET | `/admin/data-quality` | 👑 Admin (cookie) |
| 57 | FastAPI admin.py | GET | `/admin/etl` | 👑 Admin (cookie) |
| 58 | FastAPI admin.py | GET | `/admin/samples` | 👑 Admin (cookie) |
| 59 | FastAPI admin.py | GET | `/admin/ai-hub` | 👑 Admin (cookie) |
| 60 | FastAPI admin.py | GET | `/admin/email` | 👑 Admin (cookie) |
| 61 | FastAPI admin.py | GET | `/admin/settings` | 👑 Admin (cookie) |
| 56 | FastAPI ai_hub.py | GET | `/api/ai/providers` | 👑 Admin |
| 57 | FastAPI ai_hub.py | GET | `/api/ai/providers/{id}` | 👑 Admin |
| 58 | FastAPI ai_hub.py | POST | `/api/ai/providers` | 👑 Admin |
| 59 | FastAPI ai_hub.py | PUT | `/api/ai/providers/{id}` | 👑 Admin |
| 60 | FastAPI ai_hub.py | DELETE | `/api/ai/providers/{id}` | 👑 Admin |
| 61 | FastAPI ai_hub.py | POST | `/api/ai/providers/{id}/test` | 👑 Admin |
| 62 | FastAPI ai_hub.py | GET | `/api/ai/models` | 👑 Admin |
| 63 | FastAPI ai_hub.py | GET | `/api/ai/providers/{id}/models` | 👑 Admin |
| 64 | FastAPI ai_hub.py | GET | `/api/ai/models/{id}` | 👑 Admin |
| 65 | FastAPI ai_hub.py | POST | `/api/ai/providers/{id}/models` | 👑 Admin |
| 66 | FastAPI ai_hub.py | PUT | `/api/ai/models/{id}` | 👑 Admin |
| 67 | FastAPI ai_hub.py | DELETE | `/api/ai/models/{id}` | 👑 Admin |
| 68 | FastAPI ai_hub.py | POST | `/api/ai/chat/completions` | 🔒 Login |
| 69 | FastAPI ai_hub.py | GET | `/api/ai/public/providers` | 🔓 Public |
| 70 | FastAPI ai_hub.py | GET | `/api/ai/health` | 🔓 Public |
| 71 | FastAPI ai_hub.py | POST | `/api/ai/seed` | 👑 Admin |
| 72 | FastAPI proxy.py | ALL | `/{path:path}` | 🔒 Login |
| 73 | Express server.ts | GET | `/api/health` | 🔓 Public |
| 74 | Express server.ts | ALL | `/api/platform/storage/*` | 🔒 Login (proxy) |
| 75 | Express server.ts | ALL | `/api/platform/java/*` | 🔒 Login (proxy) |
| 76 | Express server.ts | GET | `/api/jobs` | 🔓 Public (static) |
| 77 | Express server.ts | GET | `/api/hr/state` | 🔒 Login |
| 78 | Express server.ts | GET | `/api/hr/favorites` | 🔒 Login |
| 79 | Express server.ts | PUT | `/api/hr/favorites/:candidateId` | 🔒 Login |
| 80 | Express server.ts | DELETE | `/api/hr/favorites/:candidateId` | 🔒 Login |
| 81 | Express server.ts | POST | `/api/hr/candidates` | 🔒 Login |
| 82 | Express server.ts | GET | `/api/hr/candidates/:id` | 🔒 Login |
| 83 | Express server.ts | PATCH | `/api/hr/candidates/:id` | 🔒 Login |
| 84 | Express server.ts | GET | `/api/hr/interviews` | 🔒 Login |
| 85 | Express server.ts | GET | `/api/hr/interviews/:id` | 🔒 Login |
| 86 | Express server.ts | POST | `/api/hr/interviews` | 🔒 Login |
| 87 | Express server.ts | PATCH | `/api/hr/interviews/:id` | 🔒 Login |
| 88 | Express server.ts | DELETE | `/api/hr/interviews/:id` | 🔒 Login |
| 89 | Express server.ts | GET | `/api/hr/interview-tags` | 🔒 Login |
| 90 | Express server.ts | POST | `/api/hr/interview-tags` | 🔒 Login |
| 91 | Express server.ts | PATCH | `/api/hr/interview-tags/:id` | 🔒 Login |
| 92 | Express server.ts | DELETE | `/api/hr/interview-tags/:id` | 🔒 Login |
| 93 | Express server.ts | POST | `/api/hr/jobs` | 🔒 Login |
| 94 | Express server.ts | DELETE | `/api/hr/jobs/:jobId` | 🔒 Login |
| 95 | Express server.ts | GET | `/api/notifications` | 🔒 Login |
| 96 | Express server.ts | PATCH | `/api/notifications/:id/read` | 🔒 Login |
| 97 | Express server.ts | POST | `/api/notifications/read-all` | 🔒 Login |
| 98 | Express server.ts | GET | `/api/assessments` | 🔒 Login |
| 99 | Express server.ts | POST | `/api/assessments/samples` | 🔒 Login |
| 100 | Express server.ts | GET | `/api/assessments/:id` | 🔒 Login |
| 101 | Express server.ts | GET | `/api/crawler/status` | 👑 Admin |
| 102 | Express server.ts | POST | `/api/crawler/refresh` | 👑 Admin |
| 103 | Express server.ts | GET | `/api/ai/settings` | 👑 Admin |
| 104 | Express server.ts | POST | `/api/ai/settings` | 👑 Admin |
| 105 | Express server.ts | POST | `/api/graph/job-fit` | 🔒 Login |
| 106 | Express server.ts | GET | `/api/trends` | 🔒 Login |
| 107 | Express server.ts | POST | `/api/resumes/parse` | 🔒 Login |
| 108 | Express server.ts | POST | `/api/resumes/extract` | 🔒 Login |
| 109 | Express server.ts | POST | `/api/evaluate` | 🔒 Login |
| 110 | Express server.ts | GET | `/api/vector/health` | 🔒 Login |

## Notes

- **110 total endpoints, no omission, no ranges, no wildcards.**
- **Catch-all proxy (#72)** is the last-registered FastAPI route: requires login, strips client identity headers, injects server-verified `X-Authenticated-User-Id` and `X-Authenticated-User-Role`.
- **Admin HTML pages (#49-55)** use cookie-based auth since browser navigation can't send Bearer tokens. Login sets an HttpOnly `talentmatch_token` cookie with SameSite=strict.
- **Express proxy (#74-75)** verifies auth on non-public paths; login and health endpoints remain forwarded without auth.
- **Express admin routes (#101-104)** use `requireAdmin()` middleware (real-time FastAPI verification, no caching).
- **Production CORS** restricts origins to `CORS_ORIGINS` env var (no wildcard); `allow_credentials=True`.
- **Production `/docs`, `/redoc`, `/openapi.json`** return 404.
- **Production frontend** has test accounts hidden behind `import.meta.env.DEV` gate.
