# Temporary Pillow advisory exception — CVE-2026-137940

**Status:** time-limited risk exception, approved for the stabilization branch only  
**Recorded:** 2027-01-01  
**Expiry:** 2027-01-02 00:00 UTC

## Reason

The Pillow 13.1.0 fix for GHSA-rr9w-vmjp-9cg9 / CVE-2026-137940 has been merged upstream, but 13.1.0 is not yet published on PyPI at the time this branch is being validated on 2027-01-01. The current published release available to the dependency resolver is Pillow 13.0.0.

The issue is a moderate availability flaw in ImageMath integer division/modulo: a crafted mode-I image can cause a hardware exception when the vulnerable operation divides INT32_MIN by -1. The published advisory identifies versions through 13.0.0 as affected and 13.1.0 as the patched release.

A repository-wide source search for `ImageMath`, `PIL.ImageMath`, and `Image.eval` returned no matches in the stabilization tree. This reduces the application's direct exposure but does **not** make Pillow 13.0.0 patched or remove the dependency-level advisory.

## Controls and expiry

1. Do not add calls to Pillow ImageMath integer division or modulo for untrusted image content.
2. Keep Pillow's dependency range compatible with the currently published 13.x package until the fixed release is published.
3. The dependency-audit workflow ignores **only** CVE-2026-137940, **only** for `backend/requirements-lock.txt`, and **only** when the runner's UTC date is 2027-01-01.
4. From 2027-01-02 00:00 UTC onward, the workflow performs the normal strict audit without this exception. If the patched package is not yet installable, CI must fail and the release blocker must remain open.
5. Once PyPI makes Pillow 13.1.0 available, update `backend/requirements.txt` and `backend/requirements-lock.txt` to the patched version, remove the exception branch, and rerun the dependency audit.

This is a temporary risk acceptance for a non-production stabilization candidate. It is not a permanent waiver and does not authorize production deployment while the dependency remains affected.

## References

- GitHub Security Advisory: https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9
- Upstream release discussion: https://github.com/python-pillow/Pillow/issues/10276
- CVE record: https://security-tracker.debian.org/tracker/CVE-2026-137940
