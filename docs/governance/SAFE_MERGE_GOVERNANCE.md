# GULA Safe Merge Governance
# حوكمة الدمج الآمن لمنصة GULA

**Status:** Proposed repository policy — not yet enforced by GitHub branch rulesets.  
**Date:** 2027-01-02

## 1. Why this policy exists | سبب السياسة

A green CI result is necessary, but it is not proof that a change is safe to merge. CI cannot reliably judge clinical meaning, authorization intent, data migration reversibility, tenant boundaries, or whether a large change is reviewable.

The repository history demonstrates the control gap:

| Pull request | Merged into | Commits | Changed files | Additions / deletions | Human approval found in review API |
|---|---|---:|---:|---:|---|
| [#337](https://github.com/samertts/gula-platform/pull/337) | `main` | 51 | 272 | +81,072 / -1,126 | No; only automated COMMENTED reviews |
| [#320](https://github.com/samertts/gula-platform/pull/320) | `main` | 23 | 156 | +34,554 / -185 | No; only automated COMMENTED reviews |
| [#341](https://github.com/samertts/gula-platform/pull/341) | `main` | 5 | 11 | +841 / -188 | No review found |

PRs #337 and #320 were merged on 2026-12-12 at 09:01:25Z and 09:01:27Z respectively. This is evidence of a weak merge-control process, not proof by itself that either PR caused a particular production defect. A separate regression/incident review must connect each defect to its introducing change.

Repository inspection on 2027-01-02 found:
- The repository Rulesets API returned an empty list.
- Reading legacy branch protection returned HTTP 403 to the connected GitHub integration. Therefore legacy branch protection is **unverified**, not confirmed absent.
- Repository metadata indicates `allow_auto_merge=true`. This only enables the feature; it does not create review or CI requirements.
- `.github/CODEOWNERS` assigns the repository to `@samertts`; there is no independent code-owner coverage.
- The current PR template asks for self-review and tests but does not require migration, clinical-safety, security, rollback, or operational evidence.

## 2. Branch model | نموذج الفروع

| Branch | Purpose | Required control |
|---|---|---|
| `main` | Stable, releasable baseline | Strict PR-only protection; no direct push |
| `staging` | Integration and acceptance | Same CI and review controls as main |
| `release/**` | Release candidates and hotfix preparation | Strict PR-only protection; release evidence |
| `feat/**`, `fix/**`, `security/**`, `governance/**` | Short-lived work branches | PR into staging or main according to risk |

Do not merge a large integration branch into `main) merely because it has many commits or a passing test. Split it into reviewable, independently testable PRs.

## 3. Required GitHub ruleset for main | قواعد حماية main

Create an active repository ruleset targeting exactly `main` with these settings:

1. **Require a pull request before merging.** Do not allow direct pushes.
2. **Require at least one approving review from a person other than the PR author.** An author cannot provide their own approval.
3. **Dismiss stale approvals when new commits are pushed.**
4. **Require approval of the most recent reviewable push.**
5. **Require all review conversations to be resolved.**
6. **Require status checks to pass, with the branch up to date with the base branch (strict checks).**
7. **Block force pushes and branch deletion.**
8. **Do not grant routine bypass to administrators, bots, or integrations.** Emergency exceptions must be separately documented and audited.
9. Keep the PR in draft until the change is reviewable and evidence is attached.
10. Do not enable mandatory Code Owner approval until at least one independent code owner/reviewer has been configured. At present the only CODEOWNER is the repository owner, which cannot approve their own PR.

Use the same protections for `staging`. Apply them to `release/**` before using those branches for release candidates.

### Required status checks

Choose the exact check names from GitHub's status-check picker after confirming they run successfully on the target branch. The core set should include:

- `CI Pipeline / Backend Tests`
- `CI Pipeline / Migration Check`
- `CI Pipeline / Lint`
- `CI Pipeline / Security Scan`
- `Changed Files Quality Gate / Ruff/MyPy changed-files non-regression`
- `Formatting Check / Ruff Format (Python)`
- `Formatting Check / Prettier (TypeScript/JSON)`
- `IAM Hardening Gate / Backend identity unit and compile gates`
- `IAM Hardening Gate / Security and tenant isolation regression`
- `IAM Hardening Gate / PostgreSQL migration and schema gate`
- `IAM Hardening Gate / Frontend v3 contract, type and build gates`
- `Dependency Review / Dependency Review`

Do not require Vercel's `Vercel` status while it reports an unrelated build-rate-limit failure. Do not use a preview deployment status as a substitute for tests. A check that is skipped can report Success in GitHub, so required checks must be selected carefully and should not be made optional by path filters or job-level conditions.

## 4. Risk classification | تصنيف خطورة التغيير

The repository workflow `.github/workflows/pr-risk-classification.yml` classifies changed paths and PR size. Before that workflow is merged, create these labels in **Settings → Labels**:

- `risk:high-reviewed`
- `risk:large-reviewed`
- `risk:dependency-reviewed`

The workflow fails when a relevant label is missing. Labels are review declarations only; they do not replace a required human approval.

### High-risk changes

Treat these areas as high risk:
- Identity, authentication, sessions, authorization, NIAM and role/membership enforcement.
- Clinical, patient, laboratory result, FHIR, audit, consent and privacy logic.
- Database schema, migrations, encryption, signing, backups and restore.
- Tenant isolation, offline synchronization, event processing and data reconciliation.
- CI/CD, workflow permissions, deployment, containers, secrets and infrastructure.

Require `risk:high-reviewed`, a written threat/impact analysis, relevant regression tests and an independent reviewer.

### Large changes

A PR is classified as large when it changes **50 or more files** or has **5,000 or more combined additions and deletions**. Require `risk:large-reviewed`, a decomposition explanation and a file-by-file review plan. The threshold is a guardrail, not permission to merge an oversized PR.

### Dependency updates

Dependency and lockfile changes require `risk:dependency-reviewed`. Do not auto-merge grouped major/minor updates or broad groups that mix runtime, security, database, frontend and CI dependencies. Keep patch updates small and run the full relevant tests. Authentication, cryptography, database drivers, FastAPI/Starlette, SQLAlchemy and core frontend runtime upgrades always require manual review.

## 5. Auto-merge policy | سياسة الدمج التلقائي

Auto-merge is a mechanism for completing a merge **after** configured protections pass. It is not a safety policy by itself.

Allowed after branch protections are active:
- Documentation-only changes with the required checks.
- Isolated, low-risk patch dependency updates with no runtime/security/database impact, full relevant CI, and the required approval.

Never auto-merge:
- Identity, IAM, sessions, authorization, tenant isolation or account model changes.
- Clinical workflows, patient/result semantics, FHIR, consent, audit or privacy changes.
- Database migrations, encryption, keys, backups, restore, offline sync or event consistency changes.
- Deployment, workflow permission, infrastructure, container or secret-management changes.
- Large PRs or grouped dependency changes.

For these changes, CI success is only one input. Require a reviewer and an explicit merge decision.

## 6. Merge queue | طابور الدمج

GitHub merge queues are available for public repositories owned by an organization, or private repositories on GitHub Enterprise Cloud. This repository is currently under a personal account, so do not assume that a merge queue can be enabled here.

For the current repository, use strict up-to-date required status checks and avoid merging competing PRs into `main` simultaneously. If the repository is later transferred to a GitHub organization and becomes eligible, enable a merge queue and add `merge_group: types: [checks_requested]` to every workflow whose check is required by the queue. Test the merge-group event before making the queue mandatory.

## 7. Release and rollback controls | الإصدار والتراجع

Before a release:
- Produce a release candidate tag and immutable CI artifacts.
- Verify database migration upgrade, downgrade/forward-repair plan, backup and restore.
- Run smoke, clinical safety, tenant isolation and authorization tests against the candidate.
- Deploy only through a protected GitHub Environment with required approval; never deploy production from an ordinary PR workflow.
- Record release commit, migration version, artifact digest and operator approval.

When a merged change causes a regression:
- Identify the introducing PR/commit using the incident window, deployment history and `git bisect`.
- Prefer a reviewed `git revert) PR to preserve history. Do not reset or rewrite shared `main` history.
- For database changes, do not blindly downgrade if data may have been written under the new schema; use a tested forward repair or restore plan.
- Add a regression test before reintroducing the feature.
- Keep the incident, affected release and recovery commit linked.

## 8. GitHub security and automation | أدوات GitHub

Use these controls together:
- **Rulesets / branch protection:** enforce PRs, reviews, checks, no force-push and no deletion.
- **Actions:** independent CI jobs, minimal per-job permissions, pinned action SHAs, artifact retention and auditable results.
- **CodeQL / code scanning:** detect source-level security issues; do not treat a clean scan as clinical approval.
- **Dependency Review + Dependabot alerts:** review vulnerable/new dependencies and lockfile changes.
- **Secret scanning + push protection:** block committed credentials; rotate any exposed credential rather than merely deleting it from the latest commit.
- **CODEOWNERS:** map each critical subsystem to an accountable reviewer; use at least two independent maintainers for critical paths.
- **Protected Environments:** require approval for production deployment and scope deployment secrets to the environment.
- **Releases and tags:** publish only from validated commits and retain artifact evidence.

All workflows should use read-only permissions by default, grant write permission only to the job that needs it, and never run untrusted PR code with privileged `pull_request_target` secrets.


## 9. Current workflow findings | نتائج تدقيق سير العمل الحالي

The governance PR run on 2027-01-02 revealed an existing security-audit failure unrelated to the files changed by this governance PR:

- `Security Hardening / Python Dependency Audit (backend/requirements-lock.txt)` fails because the manifest pins `pillow==13.0.0`, which is affected by **CVE-2026-137940**.
- Pillow `13.1.0` was released on 2027-01-02. Its official release notes include the fix for `GHSA-rr9w-vmjp-9cg9` (the advisory for CVE-2026-137940). A direct repository search on the default branch found no `ImageMath` references, but that alone does not prove the vulnerable path is unreachable through every direct or transitive dependency.
- The proper remediation is a separate dependency PR updating the locked Pillow version to `13.1.0`, followed by dependency resolution, compatibility tests, image-ingestion/TIFF tests, and a green `pip-audit` run. Do not suppress the entire audit or make the failed audit non-required. If the upgrade causes a verified compatibility blocker, document a narrowly scoped, time-limited exception with an owner and expiry, not a blanket bypass.

The current workflow inventory also contains overlapping security jobs:
- `CodeQL Advanced` and `CodeQL Analysis` both analyze Python and JavaScript/TypeScript on pull requests to `main`.
- `Security Hardening` includes a `Dependency Review` job while a separate `Dependency Review` workflow runs the same action on pull requests.

Do not require duplicate checks as separate merge conditions. Consolidate each tool into one authoritative workflow after confirming query coverage, SARIF upload and licensing policy are preserved. Retain the distinct secret scan and pinned-manifest vulnerability audit.

A separate merge-gate defect was found and corrected in this governance branch:
- The current `Data Preservation Gate` script returns 1 for WARNING, but the old CI shell step printed a warning and exited successfully. That made an unaccepted warning appear green to GitHub.
- This branch now makes both WARNING (exit code 1) and FAIL (exit code 2) fail the check; only exit code 0 passes. The CI run on this PR must confirm the baseline does not produce warnings before the check is made required.
- This does not automatically create exceptions. Any accepted exception must be explicit, scoped, time-limited and independently reviewed.

Until Pillow is updated and the dependency audit passes on the resulting PR head, treat the current backend dependency-audit failure as a real security hold. The governance PR itself does not modify Pillow or the dependency lockfile.


A further CI defect was found during verification: the original soft-delete check scanned every model file on every PR, regardless of whether the PR changed any model. The baseline currently reports 29 model files without a soft-delete marker, including models with different lifecycle semantics. This made unrelated PRs fail once warnings were correctly made blocking.

The governance branch now scopes this check to model files changed by the PR/commit, fetches sufficient Git history to compute that diff, and fails closed if the diff cannot be determined. A changed model file without a soft-delete marker still fails and must receive an approved lifecycle design. The existing 29-file baseline is not silently waived; it requires a separate model-by-model lifecycle review and issue tracking.
## 10. Operational acceptance criteria | شروط القبول التشغيلي

The merge-control repair is not complete until all the following are verified in GitHub settings:

- Active rulesets target `main`, `staging` and `release/**).
- A PR attempting a direct push or a merge with a failing required check is blocked.
- An unapproved PR is blocked; an approval becomes stale after a new reviewable commit.
- An unresolved review conversation blocks merge.
- The risk-classification workflow blocks missing high-risk, large-change and dependency-review labels as applicable.
- Auto-merge remains pending until every review and required check passes.
- Only protected deployment environments can deploy production.
- A test rollback/revert is documented and verified.

**Until those settings are active and tested, treat auto-merge as disabled for all meaningful code changes.**

---

# الملخص التنفيذي بالعربية

المشكلة التي ظهرت في تاريخ المستودع أن PRs ضخمة دخلت `main` دون موافقة بشرية موثقة. لذلك لا يكفي إضافة اختبارات أكثر. يجب أن يصبح الدمج مستحيلاً عند غياب المراجعة المستقلة أو أي فحص إلزامي.

القواعد الأساسية: حماية `main` و`staging` و`release/**`، طلب PR إلزامي، موافقة مستقلة واحدة على الأقل، إبطال الموافقات القديمة بعد أي تعديل، حل جميع المحادثات، فحوص إلزامية صارمة، منع force-push والحذف، وعدم السماح بتجاوز الحماية في العمل الاعتيادي.

الدمج التلقائي يُسمح به لاحقاً للتغييرات منخفضة الخطورة فقط وبعد تفعيل الحماية. أما الهوية والصلاحيات والبيانات السريرية والترحيلات والتشفير والتدقيق والتزامن والعمل دون اتصال والنشر، فتتطلب مراجعة بشرية مستقلة وقرار دمج صريح.

لم يتم تفعيل قواعد الحماية الإدارية في إعدادات GitHub من هذه الجلسة؛ صلاحية القراءة مرفوضة حالياً، ولا توجد أداة كتابة Rulesets متاحة عبر الاتصال. هذا المستند يحدد الإعدادات المطلوبة، والـ workflow يضيف بوابة تصنيف للمراجعات بعد دمج طلب الحوكمة.
