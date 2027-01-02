# GULA Free Hosting Strategy / استراتيجية الاستضافة المجانية لـ GULA

**Last reviewed / آخر مراجعة:** 2027-01-02

## 1. Current verified state / الحالة المتحققة

- A Cloudflare Pages project named `gula-platform-preview` has been created. Its Git source configuration points to `samertts/gula-platform`, but the first deployment has not occurred; the Cloudflare Workers & Pages GitHub App installation/authorization still needs verification in the GitHub account.
- Preview URL: https://gula-platform-preview.pages.dev
- The build root is `/frontend-v3`; command: `npm ci --prefer-offline --no-audit && npm run build`; output: `dist`.
- The Pages project is **preview-only**: automatic production deployments from `main` are disabled. Preview builds are restricted to `stabilization/*` and `fix/*` branches to conserve the free build quota.
- No Pages deployment has been confirmed yet. Project creation and repository source configuration are verified; Cloudflare requires the GitHub App to be both installed on the owning GitHub account and authorized by the connecting user before automatic builds work.
- A Cloudflare Pages Function now handles same-origin `/api/*` requests. It returns a non-cacheable 503 until both `API_ORIGIN` and the server-side `EDGE_PROXY_SECRET` are configured; after that it strips the frontend `/api` prefix and proxies to the HTTPS backend origin. Authentication and live API operations remain unavailable until Altare is deployed and CSRF/CORS/cookie settings are verified.
- No custom DNS zone is currently connected to this Cloudflare account. The `pages.dev` hostname works without moving a custom domain.
- No Cloudflare R2 bucket has been enabled for GULA. Existing account resources are not reused unless ownership and purpose are confirmed.

- تم إنشاء مشروع Cloudflare Pages باسم `gula-platform-preview` وربطه بمستودع GitHub العام.
- رابط المعاينة: https://gula-platform-preview.pages.dev
- مجلد البناء `/frontend-v3`، ومخرجاته `dist`.
- المشروع مخصص للمعاينة فقط؛ نشر فرع `main` الإنتاجي معطل.
- لم يثبت نشر أول نسخة بعد. إنشاء المشروع والربط مع GitHub مؤكدان، أما نجاح البناء وإتاحة المعاينة فما زالا قيد التحقق.
- لا توجد منطقة DNS مخصصة مرتبطة حالياً بحساب Cloudflare، لذلك نستخدم نطاق `pages.dev`.
- لم يتم تفعيل R2 أو إنشاء مخزن ملفات خاص بـ GULA.

## 1.1 One-time GitHub authorization / تفويض GitHub لمرة واحدة

Cloudflare's Git integration requires two separate GitHub permissions: the Cloudflare Workers & Pages app must be installed on the `samertts` account with access limited to `samertts/gula-platform`, and the user connecting the repository must authorize that app. API project creation does not replace these account-level steps. See the [official Cloudflare GitHub integration guide](https://developers.cloudflare.com/pages/configuration/git-integration/github-integration/).

To complete the first preview deployment:
1. Open GitHub Settings → Applications → Installed GitHub Apps → Cloudflare Workers & Pages → Configure; grant access to **only** `gula-platform`.
2. Open GitHub Settings → Applications → Authorized GitHub Apps and confirm Cloudflare Workers & Pages is authorized.
3. In Cloudflare Dashboard → Workers & Pages → Pages → `gula-platform-preview` → Settings → Builds, verify the Git repository connection and reconnect it if the GitHub installation is missing.
4. Push a change under `frontend-v3/**` on `stabilization/*` or `fix/*`. Cloudflare should then create a preview deployment and PR comment.

لا توجد صلاحية API يمكنها إكمال تثبيت تطبيق GitHub نيابةً عن مالك الحساب. يجب تنفيذ التفويض من حساب GitHub نفسه؛ بعدها يمكن التحقق من أول نشر تلقائي.

## 2. Free services and limits / الخدمات المجانية وحدودها

| Service | Free allowance | GULA use | Decision |
|---|---|---|---|
| GitHub Actions (public repo) | Standard hosted runners are free for public repositories | CI, tests, container builds, security checks | Use |
| Cloudflare Pages | 500 builds/month, one concurrent build, 20-minute build timeout; up to 20,000 files and 25 MiB per asset | Static PWA frontend and preview deployments | Use |
| Cloudflare Workers Free | 100,000 requests/day, 10 ms CPU per invocation, 128 MB memory | Lightweight edge routing, headers, small non-clinical endpoints | Use selectively; not a FastAPI replacement |
| Cloudflare Turnstile | Up to 20 widgets and unlimited challenges | Bot mitigation on login/registration after server-side Siteverify integration | Prepare; not enabled yet |
| Cloudflare R2 Standard | 10 GB-month, 1M Class A, 10M Class B operations/month; free internet egress | Encrypted documents and object backups after activation and quota controls | Not enabled; avoid overage |
| Cloudflare D1 | 5M rows read/day, 100K rows written/day, 5 GB total storage | Small edge metadata only if a separate use case is proven | Do not use as the clinical source of truth |
| Neon Free PostgreSQL | 1 GB storage/project, 100 CU-hours/month, 5 GB egress; compute scales to zero after 5 minutes | Optional disposable integration-test database | Not for clinical production |
| Supabase Free PostgreSQL | 500 MB/project; free projects can pause after a week of low activity | Prototype only | Not selected for critical services |
| Altare Always Free | 1 app; conservatively budget 4 GiB RAM, 125% CPU, 10 GiB disk until console confirms (official pool docs conflict); 1 PostgreSQL (256 MiB RAM, 1 GiB disk, 25 connections, 3-day backups); 1 Valkey (64 MiB); 10 GiB U3; 1 GiB KV (3M reads/300K writes/month); 10 Edge Functions/3M requests/month; 5 HTTP cron jobs | FastAPI + PostgreSQL + Valkey synthetic-data pilot; U3/KV for non-clinical objects/config | Prepare only; account/deployment not yet connected |
| Altare Queues | 3 queues, 1M operations/month | Non-clinical asynchronous tasks after adapter and retry semantics are tested | Candidate; not integrated |
| Altare Edge Functions | 10 functions, 3M requests/month, 50 ms/request and 10M ms CPU/month | Small webhooks or stateless scheduled tasks, not the FastAPI service | Candidate; not deployed |

Limits are subject to provider policy changes. Usage above free allowances can be billed or suspended depending on provider. Altare Always Free requires no payment details and has no expiry, but the spend cap must be set to USD 0. A free tier is not an SLA.

## 3. Target architecture / البنية المستهدفة

### Frontend
- Cloudflare Pages hosts the built React/Vite PWA and a lightweight Pages Function API proxy. The proxy is an edge gateway only; it does not run FastAPI or hold clinical data.
- Cloudflare Git integration builds preview deployments from branches and posts preview links to pull requests.
- Production deployment stays disabled until API routing, authentication cookies, CORS, CSP, domain ownership and smoke tests pass.
- `API_ORIGIN` must be set as a Pages preview environment variable to the HTTPS Altare app origin (no path). `EDGE_PROXY_SECRET` must be set as a Pages secret and as an Altare backend secret with the same random value. Until both are set, `/api/*` intentionally returns 503. The backend must allow the Pages hostname in `CORS_ORIGINS` and its own hostname in `TRUSTED_HOSTS`.
- The proxy preserves the browser `Origin` and cookies, strips any upstream cookie `Domain` so cookies become host-only on Pages, disables API caching, and overwrites client-supplied edge headers. The backend trusts `X-GULA-Client-IP` only when `X-GULA-Edge-Token` matches the shared secret using constant-time comparison; invalid IPs and tokens fall back to the direct peer address.

### Backend
- The FastAPI backend remains a conventional Python container. Cloudflare Workers' 10 ms free CPU allowance and 128 MB memory are not a sound replacement for the existing ASGI/Gunicorn service.
- The Pages Function proxy and Altare backend are synthetic-pilot infrastructure only. API payloads traverse Cloudflare and a non-Iraqi hosting region; do not send real patient identifiers, clinical results or documents through this route.
- `backend/Dockerfile.altare` prepares a reproducible Python 3.12 image for a free Altare pilot. It limits the application to one Gunicorn worker and an estimated eight database connections, below Altare Postgres’ 25-connection ceiling. See `docs/deployment/ALTARE_FREE_PILOT.md` for the exact secret and runtime configuration.
- Altare is limited to synthetic/test data until its database backup restore, TLS, access controls, region, spend cap and uptime behaviour are verified. Its PostgreSQL free instance is only 256 MiB RAM/1 GiB disk with 25 connections and three days of nightly backups; the free plan has no 99.9% SLA.
- Altare’s free regions include US (Ashburn/Los Angeles), Europe (Frankfurt/Karlskrona/London) and Asia (Bangkok/Jakarta); there is no Iraq region. The pricing page and platform resource page currently disagree on app-pool totals, so the pilot budgets against the lower published figures until the console confirms the exact allocation. Keep real Iraqi health data off this shared free tier.
- No real patient data, national identifiers, laboratory results or credentials may be placed on free shared third-party services.

### Database
- PostgreSQL remains the canonical transactional database.
- D1 is SQLite-based and is not a drop-in replacement for GULA's PostgreSQL schema, migrations, locking and transaction behaviour.
- Neon/Supabase free databases are suitable only for disposable development and integration tests because of small storage quotas, scale-to-zero/pausing and limited recovery guarantees.
- Real Iraqi health records require an approved sovereign/self-hosted PostgreSQL environment in Iraq, encrypted off-site backups, tested restoration and defined RPO/RTO. The static frontend may remain on Pages only if it does not store or cache PHI; API traffic should use the approved Iraqi hosting path unless third-party processing is legally and operationally approved.

### Security and files
- Cloudflare Turnstile is the planned free anti-bot layer, but it must be validated by the backend Siteverify API. A browser-only widget is not sufficient.
- Altare U3 is the first object-storage candidate for synthetic pilot files (10 GB, five buckets, ten access keys and free downloads). Set the Altare monthly spend cap to USD 0 before writing objects; writes pause at the cap rather than creating an unexpected charge.
- Altare KV is limited to non-clinical configuration/cache data. Valkey is the Redis-compatible cache/session service (64 MB on Always Free); it must not become the sole durable record of a clinical action.
- Altare Queues and Edge Functions are optional for lightweight non-clinical jobs; the free plan includes three queues/one million operations monthly and ten functions/three million requests monthly. They are not wired into GULA yet; do not replace the transactional outbox or clinical workflows without adapter, idempotency, retry and audit tests.
- Cloudflare R2 is not enabled. Do not activate it while Altare U3 covers the synthetic pilot requirement; reconsider only after comparing storage location, encryption, quotas and billing controls.
- Do not put secrets in Git, frontend environment variables, public build artifacts or client-side code.

## 4. Cost controls / ضوابط التكلفة

- Keep GitHub repositories public only where their source is intentionally public; public runner usage is free.
- Keep Cloudflare Pages on the Free plan and production deployments disabled during the pilot.
- Do not enable Workers Paid, R2 overage, Altare bolts, Google Cloud billing, or any other metered upgrade as part of this work.
- Altare Always Free does not require a paid subscription. Do not enable invoice billing or buy bolts. Configure its monthly spend cap to USD 0 before creating data; at the cap, writes pause.
- Review usage weekly and keep a quota alert before any pilot is opened to external users.

## 5. Deployment gates / بوابات النشر

Before enabling production:
1. Confirm the first Pages preview build succeeds and test Arabic RTL, routes, PWA install and service-worker update behaviour.
2. Decide and verify the real API origin; test CORS, Secure/HttpOnly/SameSite cookies, CSRF, CSP and health checks.
3. Verify FastAPI container startup and PostgreSQL connectivity on the chosen host.
4. Apply migrations only after backup and rollback review; no automatic production migration.
5. Test backup restoration, access isolation, load, rate limits and monitoring.
6. Confirm the hosting region, data-processing terms and legal approval before any real health data is stored.
7. Enable the production branch only after all gates pass.

قبل تشغيل الإنتاج يجب اجتياز جميع بوابات البناء والأمن والهوية وقاعدة البيانات والنسخ الاحتياطي وموقع معالجة البيانات. لا يكفي نجاح واجهة الموقع لإثبات جاهزية المنصة الصحية.

## 6. Provider references / المصادر الرسمية

- Cloudflare Pages limits: https://developers.cloudflare.com/pages/platform/limits/
- Workers free limits: https://developers.cloudflare.com/workers/platform/pricing/
- Turnstile plans: https://developers.cloudflare.com/turnstile/plans/
- R2 pricing: https://developers.cloudflare.com/r2/pricing/
- D1 pricing: https://developers.cloudflare.com/d1/platform/pricing/
- Altare Always Free: https://altare.gg/en/help/getting-started/free-package
- Altare PostgreSQL limits: https://docs.altare.gg/databases/postgres
- Altare Valkey limits: https://docs.altare.gg/databases/valkey
- Altare U3 limits: https://docs.altare.gg/u3/limits
- Altare plan quotas (Queues, Edge Functions and Cron): https://docs.altare.gg/platform/plans
- Altare KV limits: https://docs.altare.gg/kv/limits
- Neon free plan: https://neon.com/docs/introduction/plans
- Supabase free plan: https://supabase.com/pricing
- GitHub Actions public runner billing: https://docs.github.com/en/actions/concepts/billing-and-usage
