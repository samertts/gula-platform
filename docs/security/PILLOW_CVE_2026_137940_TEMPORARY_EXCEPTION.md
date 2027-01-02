# Pillow CVE-2026-137940 remediation record

**Status:** upgraded dependency; CI / strict dependency-audit confirmation required before closing the security finding.  
**Updated:** 2027-01-02

## Finding

CVE-2026-137940 affects Pillow versions through 13.0.0. A crafted mode-I TIFF can trigger the ImageMath integer division/modulo overflow case (INT32_MIN with divisor -1) when the affected ImageMath operations are evaluated.

## Upstream evidence

- Upstream fix PR [python-pillow/Pillow#10641](https://github.com/python-pillow/Pillow/pull/10641) was merged on 2026-11-27.
- The fix commit is `f1d7ae17507a9131ee5f7599dd045a6ef4d40e08`.
- The released `13.1.0` source contains explicit guards in `DIV_I` and `MOD_I` for the problematic signed-integer case.
- The GitHub Reviewed Advisory still shows **no patched versions** in its metadata while identifying versions `<=13.0.0` as affected. This metadata discrepancy is recorded; it must not be hidden by an ignore rule.

## Repository remediation

- `backend/requirements.txt` now requires `Pillow>=13.1.0,<14`.
- `backend/requirements-lock.txt` now pins `pillow==13.1.0`.
- The temporary date-bounded exception and `--ignore-vuln` path were removed. All manifests run the normal strict `pip-audit` command.

## Acceptance conditions

1. The strict dependency audit must pass against the exact locked manifest.
2. Backend image-processing tests and the full CI security workflow must pass.
3. No permanent ignore, waiver, or lowered audit severity is permitted.
4. If advisory metadata still causes the strict audit to fail, keep the release blocked and investigate a verified upstream patched build; do not claim resolution.

A repository search in the stabilization baseline found no direct use of `ImageMath`, `PIL.ImageMath`, or `Image.eval`. This reduces direct reachability but is not treated as a substitute for upgrading the dependency.

## References

- [GitHub Reviewed Advisory GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9)
- [Upstream fix PR #10641](https://github.com/python-pillow/Pillow/pull/10641)
- [Upstream 13.1.0 release](https://github.com/python-pillow/Pillow/releases/tag/13.1.0)
- [Debian CVE tracker](https://security-tracker.debian.org/tracker/CVE-2026-137940)
