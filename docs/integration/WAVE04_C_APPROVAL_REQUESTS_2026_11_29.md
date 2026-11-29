# WAVE04 C — Approval Requests (2026-11-29)

This document lists exact approvals required before any legal/external/public-health declaration or reporting actions may proceed. No approval is inferred.

## 1) Declaration authority (legal)
- Request: Approve a named legal authority entity and a formal approval object schema/issuer process for public-health outbreak/declared-over legal declarations.
- Exact need:
  - Legal authority name(s), jurisdiction, and signing/approver identity model.
  - Required fields for an approval object (beyond `Wave04LegalAuthorityApproval` synthetic fields) and verification method.
  - Whether automation may ever set any declaration owner fields; current policy: **NOT APPROVED** (automation must not write `declared_by`).
- Status: **NOT APPROVED** (blocking any legal declaration).

## 2) NV2-D08 legal reporting scope (minimum dataset, retention, recipients)
- Request: Approve NV2-D08 legal reporting scope for public-health surveillance outputs.
- Exact need:
  - Minimum legal dataset definition (fields, sources, provenance requirements).
  - Retention periods and lawful basis constraints.
  - Authorized recipients and allowed channels (including prohibitions).
- Status: **PROPOSED / BLOCKED** pending formal approval.

## 3) Government/MoH connector and external delivery
- Request: Approve enabling and operating MoH/government connector for external delivery of public-health notifications/reports.
- Exact need:
  - Approved endpoint(s), authentication/credential governance, environment separation.
  - Message contracts, acknowledgement/retry policy, and failure handling.
  - Explicit prohibition list (what must never be sent automatically).
- Status: **BLOCKED** (no external delivery implemented in Wave04C; MoH connector remains read-only/not wired externally by this workstream).

## 4) Official recipients and retention policy
- Request: Approve official recipient lists and retention policy for public-health workflow artifacts (signals, investigations, notifications, closure records).
- Exact need:
  - Named recipient roles/orgs and contact routing rules.
  - Retention duration per artifact class and deletion/legal hold rules.
  - Audit requirements for recipient resolution changes.
- Status: **NOT APPROVED** until policy is formally approved.

## 5) Clinical/public-health truth provenance and certification/release boundary
- Request: Approve provenance rules defining when derived analytics become clinical/public-health truth, and approve certification/release gate criteria for any declaration-capable workflow.
- Exact need:
  - Provenance chain requirements (source systems, versions, timestamps, human review steps).
  - Conditions under which AI/analytics outputs may inform but not become legal truth.
  - Certification/release sign-off roles and evidence requirements.
- Status: **NOT APPROVED** (current stance: derived analytics are not clinical truth by default).

## 6) Explicit non-approvals carried forward
- No real PHI, real patients, real national IDs, real disease reports, external delivery, or network calls are approved by this document.
- No legal outbreak declaration is approved by this document.
- No gate/certification/release is awarded by this document.
