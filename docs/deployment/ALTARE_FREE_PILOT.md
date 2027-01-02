# Altare Always Free Pilot Deployment / نشر تجريبي مجاني على Altare

**Status / الحالة:** Prepared, not deployed. This is a synthetic-data pilot only.

## 1. Free plan resources / موارد الخطة المجانية

- App: one app, budgeted conservatively at 4 GiB RAM, 125% shared CPU and 10 GiB disk. Altare's pricing page and platform resource page currently publish different pool totals (4 GiB/125%/15 GiB versus 6 GB/150%/10 GB and four server slots); verify the actual allocation in the account console before deployment.
- PostgreSQL: one instance, 256 MiB RAM, 1 GiB disk, 25 concurrent connections, nightly backups retained for three days.
- Valkey: one 64 MiB Redis-compatible instance.
- U3 object storage: 10 GiB, five buckets, ten access keys, free downloads.
- KV: 1 GiB, 3 million reads and 300,000 writes per month.
- Edge Functions: ten functions and 3 million requests per month.
- No paid subscription is required. Invoice billing requires a billing profile and card; do not enable it. Usage above the free allowance consumes bolts, and writes pause when the spend cap or available balance is exhausted.

The free tier has no 99.9% SLA. The database capacity and three-day backup retention are not sufficient for real clinical production.

## 2. Account and resource setup / إعداد الحساب والموارد

1. Create an Altare account and select the Always Free plan. No paid upgrade or bolt purchase.
2. Select a European region (Frankfurt is the preferred first test location). Altare does not list an Iraq region.
3. Set the monthly spend cap to USD 0 before creating or writing any data. At the cap, writes pause. Do not buy bolts or enable invoice billing.
4. Create one PostgreSQL instance and one Valkey instance in the same region as the app.
5. Create U3/KV only if the pilot needs object files or non-clinical cache/configuration. Do not create MySQL; GULA uses PostgreSQL.
6. Create one app from the GitHub repository `samertts/gula-platform`, using repository-root build context and `backend/Dockerfile.altare`.

## 3. Container build / بناء الحاوية

From the repository root:

```bash
docker build --pull -f backend/Dockerfile.altare -t gula-backend:pilot .
```

The image uses Python 3.12, the pinned backend lock file, a non-root user, a health check on `/health`, and one Gunicorn worker. Its database pool is deliberately constrained to an estimated eight connections, below the free PostgreSQL ceiling of 25.

## 4. Runtime configuration / إعدادات التشغيل

Set these as Altare environment variables, not in Git:

| Variable | Value / rule |
|---|---|
| `ENV` | `staging` |
| `RUNTIME_MODE` | `api` |
| `BASE_URL` | `https://gula-platform-preview.pages.dev` |
| Cloudflare Pages `API_ORIGIN` | `https://[Altare app hostname]` (Pages preview variable; HTTPS origin only, no path) |
| `EDGE_PROXY_SECRET` | Same random value in Altare backend secret and Cloudflare Pages preview secret; minimum 32 characters |
| `CORS_ORIGINS` | `https://gula-platform-preview.pages.dev` (add the verified custom frontend origin later) |
| `TRUSTED_HOSTS` | The exact Altare app hostname; do not use `*` |
| `DATABASE_URL` | Attach the Altare PostgreSQL connection string; retain TLS requirement |
| `REDIS_URL` | Attach the Altare Valkey TLS URL (`rediss://`) |
| `WEB_CONCURRENCY` | `1` |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` | `3` / `2` |
| `NIAM_DB_POOL_SIZE` / `NIAM_DB_MAX_OVERFLOW` | `2` / `1` |
| `DB_CONNECTION_BUDGET` | `20` |
| `READ_REPLICA_ENABLED` | `false` |
| `FEATURE_BACKGROUND_TASKS` | `false` |

The Dockerfile supplies the pool defaults above. Altare's provider-injected `SERVER_PORT` is preferred; `PORT` remains a backward-compatible fallback. The Pages Function forwards `/api/niam/...` to `/niam/...` on this origin, so the backend routes remain mounted at their current root paths. It refuses to proxy unless both `API_ORIGIN` and `EDGE_PROXY_SECRET` are set. The backend uses the shared secret to validate the edge-provided client IP; do not expose that secret through any `VITE_*` variable.

### Required independent secrets / الأسرار المستقلة المطلوبة

Generate each value independently and store it only in the provider's secret manager:

- `SECRET_KEY`: `secrets.token_urlsafe(64)`
- `REFRESH_TOKEN_SECRET`: a separate `secrets.token_urlsafe(64)`
- `ENCRYPTION_KEY`: a Fernet key from `Fernet.generate_key().decode()`
- `NID_HMAC_KEY`: a separate stable `secrets.token_urlsafe(64)`
- `AUDIT_ANCHOR_KEY`: another separate stable `secrets.token_urlsafe(64)`
- `EDGE_PROXY_SECRET`: a separate `secrets.token_urlsafe(64)` value, copied only into Altare's secret manager and Cloudflare Pages' encrypted preview secret setting.

Do not paste generated secrets into GitHub issues, commits, source files or chat. Keep NID and audit keys stable; rotation requires a reviewed migration/re-index plan.

## 5. Database migration and smoke tests / الترحيل والفحوص

- Take a database backup before migration.
- Run `alembic upgrade head` as a one-off migration task with `RUNTIME_MODE=migration`; do not run migrations automatically on every API startup.
- Confirm `/health`, `/ready`, database read/write, Valkey ping, login/refresh/revocation, CSRF origin checks and tenant-isolation tests.
- Test restore from the provider backup before loading any persistent pilot data.
- Confirm the backend sees the Pages `Origin`, accepts it in `CORS_ORIGINS`/CSRF checks, and sets Secure host-only cookies. The proxy strips an upstream cookie `Domain`; do not disable CSRF to make the proxy work.
- Revisit IP-based rate limits: the API is reached through Cloudflare edge. Do not trust arbitrary forwarded-IP headers; use a verified Cloudflare proxy trust strategy before relying on client-IP throttling.
- Use only synthetic records. No national IDs, real patient data, real lab results or live clinical documents.

## 6. Rollback / التراجع

- Stop the app before changing the database URL or rotating keys.
- Keep the prior image tag and a pre-migration database backup.
- Roll back the app image first; do not reverse schema migrations automatically.
- If restore is needed, restore to a new database instance, validate it, then switch the app connection string.

## 7. Production exclusion / استبعاد الإنتاج

This plan is not approved for national or real clinical production because the provider has no Iraq region, the free database is 1 GiB/256 MiB with only 25 connections, backups retain only three days, and there is no 99.9% SLA. The Cloudflare Pages Function also processes API traffic at a global edge. Real Iraqi health data must remain in an approved Iraqi sovereign/self-hosted environment with independently tested backups and recovery objectives. Keep this Altare/Pages route limited to synthetic data.
