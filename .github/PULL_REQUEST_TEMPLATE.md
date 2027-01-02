## 1. Summary | الملخص

**What changed and why? / ما الذي تغيّر ولماذا؟**

Related issue: #

## 2. Change classification | تصنيف التغيير

- [ ] Bug fix
- [ ] Feature
- [ ] Refactor
- [ ] Database/schema migration
- [ ] Identity/IAM/security/privacy
- [ ] Clinical/LIS/FHIR/audit
- [ ] Offline sync/data consistency
- [ ] CI/CD/infrastructure/deployment
- [ ] Dependency update
- [ ] Documentation only

**Risk level:** Low / Medium / High / Critical

**Required labels when applicable:**
- [ ] `risk:high-reviewed`
- [ ] `risk:large-reviewed`
- [ ] `risk:dependency-reviewed`

## 3. Impact and safety review | تحليل الأثر والسلامة

Explain affected components, APIs, data domains and users.

- [ ] Authentication/session/account behaviour reviewed
- [ ] Authorization, tenant isolation and organization scope tested
- [ ] Patient safety / clinical meaning / LIS workflow reviewed
- [ ] Privacy, PHI/PII and audit impact reviewed
- [ ] Backward compatibility and API contracts checked
- [ ] Offline, retry, idempotency and conflict behaviour checked where applicable
- [ ] No unrelated functionality or historical data was removed

**Threats, assumptions and failure modes:**

## 4. Database and migration safety | سلامة قاعدة البيانات والترحيلات

- [ ] No schema/data migration
- [ ] Migration is forward-safe and tested against PostgreSQL
- [ ] Upgrade path tested
- [ ] Rollback or forward-repair plan documented
- [ ] Backup/restore implications tested
- [ ] Existing data preservation verified

**Migration IDs and recovery procedure:**

## 5. Evidence | أدلة الاختبار

Provide exact commands, results and links to CI artifacts.

| Gate | Result | Evidence |
|---|---|---|
| Unit/integration tests | | |
| IAM/security/tenant isolation | | |
| Database migrations | | |
| Frontend lint/type/build | | |
| Ruff/MyPy/formatting | | |
| Dependency/security scan | | |
| Load/performance (when relevant) | | |

Do not write "passed" unless the corresponding run is green on the current PR head.

## 6. Deployment and rollback | النشر والتراجع

**Deployment steps:**

**Rollback / forward-repair steps:**

**Monitoring and success indicators:**

## 7. Review and acceptance | المراجعة والاعتماد

- [ ] Self-review completed
- [ ] Independent reviewer assigned
- [ ] All review conversations resolved
- [ ] Latest commit reviewed after last substantive push
- [ ] Release notes and bilingual documentation updated
- [ ] No production deployment is coupled to ordinary PR CI

## 8. Platform Constitution | مبادئ المنصة

- [ ] Free/open-source first; no unapproved paid dependency
- [ ] Sovereign data boundary respected; no real Iraqi health data in public/free pilot services
- [ ] Existing contracts, records and data preserved
- [ ] Reuse existing subsystem before introducing a new one
- [ ] Security, cost, interoperability and maintenance impact evaluated
