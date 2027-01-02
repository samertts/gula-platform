# NIAM Async Database Sessions / جلسات قاعدة بيانات NIAM غير المتزامنة

## Purpose / الغرض

NIAM services use SQLAlchemy `AsyncSession`. They must not receive the legacy synchronous `Session` supplied by `get_db`. The dedicated `get_niam_db` dependency provides an async connection pool while leaving legacy clinical and laboratory routes on the synchronous provider.

تستخدم خدمات NIAM جلسات SQLAlchemy غير المتزامنة. يجب عدم تمرير جلسة `get_db` المتزامنة إليها. يوفّر `get_niam_db` اتصالاً غير متزامن مستقلاً، مع إبقاء واجهات المختبرات والمسارات القديمة على مزودها المتزامن.

## Configuration / الإعداد

- `NIAM_DATABASE_URL` (optional): override the NIAM database URL. If omitted, NIAM uses `DATABASE_URL`.
- PostgreSQL URLs are normalized to `postgresql+psycopg` (psycopg 3 async driver).
- SQLite URLs are normalized to `sqlite+aiosqlite`, preserving local/offline deployments.
- Supported backends are PostgreSQL with psycopg 3 and SQLite with aiosqlite. Other drivers fail closed.

- `NIAM_DATABASE_URL` (اختياري): تحديد عنوان قاعدة بيانات NIAM بشكل مستقل. عند عدم تحديده، يستخدم NIAM قيمة `DATABASE_URL`.
- يتم تحويل روابط PostgreSQL إلى برنامج التشغيل غير المتزامن psycopg 3.
- يتم تحويل روابط SQLite إلى aiosqlite للحفاظ على دعم التشغيل المحلي ودون اتصال.
- المحركات المدعومة هي PostgreSQL وSQLite فقط؛ أي برنامج تشغيل آخر يُرفض بوضوح.

## Pool limits / حدود الاتصالات

| Setting | Default | Meaning |
|---|---:|---|
| `NIAM_DB_POOL_SIZE` | 2 | PostgreSQL base connections per worker |
| `NIAM_DB_MAX_OVERFLOW` | 3 | PostgreSQL burst connections per worker |
| `NIAM_DB_POOL_TIMEOUT` | 10 sec | Maximum pool checkout wait |
| `NIAM_DB_POOL_RECYCLE` | 1800 sec | Connection recycle interval |
| `DB_CONNECTION_BUDGET` | 80 | Warning threshold for estimated total connections |

The default PostgreSQL connection ceiling is calculated per process as:

`WEB_CONCURRENCY × (DB_POOL_SIZE + DB_MAX_OVERFLOW + NIAM_DB_POOL_SIZE + NIAM_DB_MAX_OVERFLOW)`

With the current defaults and two workers, the estimated ceiling is 40 connections. SQLite is intentionally restricted to one async connection per worker because more pooled connections do not increase its single-writer throughput.

يتم حساب الحد الأعلى للاتصالات على مستوى جميع العمال وفق المعادلة أعلاه. بالقيم الافتراضية وعاملَي تشغيل، التقدير 40 اتصالاً. أما SQLite فتستخدم اتصالاً غير متزامن واحداً لكل عامل لأن زيادة الاتصالات لا تزيد قدرة الكتابة المتزامنة فيها.

## Transaction and lifecycle rules / قواعد المعاملات ودورة الحياة

- `get_niam_db` yields an `AsyncSession` and rolls it back when an exception escapes the request.
- It does not auto-commit. Services must commit only at explicit transaction boundaries.
- `dispose_niam_database` is called during graceful application shutdown.
- TestClient overrides the dependency with a test-file SQLite database and an outer rollback transaction. It never falls through to the runtime database URL.
- Do not point `NIAM_DATABASE_URL` at a separate production database until the complete NIAM schema, migrations, backup, restore, and monitoring path have been verified.

- يوفّر `get_niam_db` جلسة غير متزامنة ويتراجع عن المعاملة عند خروج استثناء من الطلب.
- لا ينفذ حفظاً تلقائياً؛ يجب أن يكون الحفظ ضمن حدود معاملات صريحة داخل الخدمات.
- يتم إغلاق مجمع الاتصالات عند الإيقاف المنظم للتطبيق.
- تستخدم اختبارات TestClient قاعدة SQLite اختبارية مع معاملة خارجية للتراجع، ولا تصل إلى قاعدة التشغيل.
- لا توجّه NIAM إلى قاعدة إنتاج منفصلة قبل التحقق من المخطط والترحيلات والنسخ الاحتياطي والاستعادة والمراقبة.

## Rollout status / حالة التنفيذ

This change introduces the provider and migrates NIAM async API dependencies. It does not change production environment variables, run database migrations, or deploy anything. The branch must pass backend tests, Ruff, MyPy, IAM gates, and security checks before merge.

يضيف هذا التغيير مزود الجلسات وينقل واجهات NIAM غير المتزامنة إليه. لا يغيّر متغيرات الإنتاج، ولا ينفذ ترحيلات على قاعدة التشغيل، ولا ينشر النظام. يجب اجتياز اختبارات الخلفية وRuff وMyPy وبوابات IAM والأمن قبل الدمج.
