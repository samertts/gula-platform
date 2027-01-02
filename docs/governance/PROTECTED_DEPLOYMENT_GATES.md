# GULA Protected Deployment Gates
# ضوابط النشر والاستعادة المحمية

**Status:** Proposed workflow controls; GitHub Environment settings and variables require repository-administrator configuration.
**Date:** 2027-01-02

## 1. Core rule

No workflow may mutate production unless all of these conditions are true:

1. It runs from the repository's trusted `main` branch.
2. The relevant repository variable is explicitly set to the string `true`.
3. The job targets a GitHub Environment with required reviewers and branch restrictions.
4. The job receives only the credential needed for its task.
5. Deployment/rollback actions fail visibly; critical `kubectl` errors must not be swallowed.

Referencing an Environment in YAML does not create approval protection by itself. Administrators must configure the environment's protection rules, reviewers, branch restrictions and scoped secrets in GitHub Settings.

## 2. Required GitHub variables

Create these repository Actions variables, initially set to `false`:

| Variable | Purpose | Enable only after |
|---|---|---|
| `GULA_PRODUCTION_DEPLOY_ENABLED` | Allows production blue-green and canary jobs and production Vercel rollback | `production` Environment is protected, deployment credentials are environment-scoped, and a dry-run/health verification is reviewed |
| `GULA_PRODUCTION_RECOVERY_ENABLED` | Allows the separate production recovery jobs | `production-recovery` Environment is restricted and a recovery-only credential with minimal RBAC is installed and tested |

Undefined variables and any value other than the literal string `true` keep the guarded jobs disabled.

Do not set either variable to true merely to make a workflow run. The Environment protections and credentials must be verified first.

## 3. Required GitHub Environments

| Environment | Required protection | Secrets |
|---|---|---|
| `production` | Required reviewers; deployment branches limited to `main`; prevent self-review where supported | `KUBE_CONFIG`, production-specific Vercel credentials if used |
| `production-recovery` | Restricted to `main`; explicit recovery-owner approval for manual recovery; no broad repository deployment token | `KUBE_CONFIG_RECOVERY`, `ALERT_WEBHOOK_URL` |
| `preview` | No production credentials; restrict to approved preview branches | Preview-only credentials |
| `release-tag` | Required reviewer approval before version/tag writes | Only the release-tag permissions/secrets needed |
| `release-publication` | Required reviewer approval before public release creation | Release publication credentials |
| `store-release` | Required reviewer approval before store submission | Android/iOS store credentials |

Move production credentials from repository-wide secrets into the corresponding protected Environment. Do not leave a second copy at repository scope.

## 4. Credential separation

### Production deployment credential

`KUBE_CONFIG` must be scoped to the `production` Environment and restricted to the `gula` namespace and only the resources that the deployment workflow must change. It must not be a cluster-admin kubeconfig.

### Production recovery credential

`KUBE_CONFIG_RECOVERY` must be a separate service credential, not a copy of the full deployment credential. It should be limited to:
- Reading the active service/traffic split and deployment health.
- Restoring the stable traffic selector and supported traffic split weights.
- No image deployment, secret reads, RBAC writes, namespace administration, or cluster-wide access.

Keep `GULA_PRODUCTION_RECOVERY_ENABLED=false` until this credential and the `production-recovery` Environment have been tested. A skipped recovery job is preferable to a recovery path that silently uses an over-privileged deployment credential.

## 5. Workflow gates added in the protection PR

- `.github/workflows/blue-green-deploy.yml`: manual or workflow-run deployment requires the deployment-enable variable, a trusted main ref/head repository, and `production` Environment approval. The existing `workflow_run` source workflow name was not changed because the declared build workflow is not present in the current workflow inventory; automatic blue-green triggering remains unverified.
- `.github/workflows/canary-deploy.yml`: production Environment and main-only enable gate; image tag and monitoring duration validation; TrafficSplit presence required; rollout/health/traffic-patch failures stop promotion; rollback failure is reported rather than swallowed.
- `.github/workflows/auto-rollback.yml`: uses the separate recovery Environment and recovery credential; requires the recovery-enable variable and main ref. The free-text rollback reason is passed through environment variables and JSON-encoded with `jq`, not interpolated into shell source.
- `.github/workflows/rollback.yml`: preview rollback remains separate; production Vercel rollback requires the deployment-enable variable, main ref and the dynamically selected protected Environment.
- `.github/workflows/deploy.yml`: remains a health-verification workflow only; it does not receive production credentials or mutate deployment state.

## 6. Acceptance tests

Before enabling either variable:

- [ ] Confirm each Environment exists and required reviewers/branch restrictions are active.
- [ ] Confirm a workflow dispatch from a feature branch cannot access production credentials or mutate production.
- [ ] Confirm an unset/false enable variable prevents production jobs from running.
- [ ] Confirm an authorized main-branch production dispatch waits for Environment approval.
- [ ] Confirm invalid image tags and invalid monitoring duration fail before any Kubernetes mutation.
- [ ] Confirm a missing TrafficSplit, failed rollout, failed health probe or failed traffic patch prevents promotion.
- [ ] Confirm the recovery credential cannot deploy images or read application secrets.
- [ ] Confirm a rollback reason containing shell metacharacters is logged as inert text and cannot execute commands.
- [ ] Confirm release, publication and store Environments have independent approvals.

No production deployment or rollback was executed while implementing these controls.
