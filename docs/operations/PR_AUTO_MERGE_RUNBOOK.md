# Pull Request Auto-Merge Runbook

## Purpose

GULA uses an opt-in GitHub Actions workflow to request GitHub auto-merge after the repository's CI pipeline succeeds. The workflow does not bypass branch protection, required reviews, required status checks, conversation resolution, or deployment policies. It also does not merge or deploy during a dry run.

## Policy gate

A pull request is eligible only when all of the following are true:

| Gate | Requirement |
|---|---|
| Target | The base branch is `main`. |
| Source | The head branch belongs to `samertts/gula-platform`, not an untrusted fork. |
| State | The pull request is open and not a draft. |
| Intent | The pull request has the explicit `automerge-approved` label. |
| Quality | Every required current-head check run is completed successfully; all present check runs/statuses are successful. |
| Review | At least one reviewer other than the PR author approved the exact current PR head SHA; no independent reviewer has an outstanding `CHANGES_REQUESTED` state. |
| Governance | GitHub branch protection remains an additional mandatory control. |

The label is an explicit opt-in signal. It is not a substitute for a human review when `main` requires an approving review from someone other than the last person who pushed.

## Dry-run procedure

The default manual mode is `dry-run`. It evaluates a pull request and writes an eligibility report to the Actions summary without requesting auto-merge:

```bash
gh workflow run "Opt-in PR Auto-Merge" \
  --repo samertts/gula-platform \
  --ref feat/fhir-interoperability-20260815 \
  -f pull_request=209 \
  -f mode=dry-run
```

Review the run under **Actions → Opt-in PR Auto-Merge**. The summary must show the expected base branch, source repository, open/non-draft state, label state, and `Production merge/deploy performed | false`.

## Arming auto-merge

After a successful dry run, a maintainer may explicitly arm auto-merge:

```bash
gh workflow run "Opt-in PR Auto-Merge" \
  --repo samertts/gula-platform \
  --ref feat/fhir-interoperability-20260815 \
  -f pull_request=209 \
  -f mode=arm
```

Alternatively, the workflow re-evaluates after each relevant CI, security, CodeQL, dependency, quality, preview or review event. It arms auto-merge only after all required checks complete successfully and an independent approval is attached to the exact current head SHA. A new push invalidates the approval requirement until a reviewer approves that new SHA. GitHub branch protection remains authoritative as an additional control.

## Safety boundaries

The workflow uses read-only permissions for eligibility evaluation and grants `pull-requests: write` only to the isolated auto-merge arm job. It does not use `--admin`, force pushes, direct writes to `main`, `pull_request_target`, or production credentials. It does not alter branch protection settings and it does not perform a production deployment.

For a healthcare production repository, keep at least one independent approval, the complete security and migration gates, and conversation resolution enabled on `main`. Use this runbook as an operational convenience, not as a replacement for review or release governance.

## Troubleshooting

If the workflow reports `missing explicit automerge-approved label`, add the label only after the change has passed review. If it reports that the base is not `main`, do not arm it; create or retarget the pull request correctly. If it reports no independent approval on the current head SHA, an authorized reviewer must approve the latest commit. If it reports an outstanding `CHANGES_REQUESTED` review, the reviewer must resolve that review state after re-evaluation. The workflow listens for completion of every relevant workflow so a slow CodeQL or security run does not permanently prevent a later eligibility check.
