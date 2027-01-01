#!/usr/bin/env python3
"""Synthetic end-to-end acceptance for the GULA pilot laboratory workflow.

Runs against a live API backed by disposable PostgreSQL/Redis using only
synthetic patient data. Credentials are read from the environment and never
printed. Raw artifacts are written to ``GULA_EVIDENCE_DIR``.

Covered workflow
----------------
1.  Lab administrator login and lab context.
2.  Staff directory lookup (doctor and technician identities).
3.  Patient registration and search by printed health ID.
4.  Result entry by a technician (maker).
5.  Issuance blocked until clinical review validates the order (fail closed).
6.  Maker cannot validate or verify their own work (separation of duties).
7.  Administrator validation locks the order.
8.  Public result JSON, audit trail of the public view, and PDF issuance with
    real DB content (patient, tests, Arabic/RTL text).
9.  Doctor review of an order assigned to that doctor; unassigned doctor is
    denied.
10. Critical-value detection and the critical-alerts workspace.
11. Cross-lab isolation for patient and order reads.
12. Laboratory statistics derived from the real database.

Required environment variables:
    PILOT_ADMIN_PASSWORD
    PILOT_REVIEWER_PASSWORD
    PILOT_TECHNICIAN_PASSWORD
Optional:
    ISOLATION_ADMIN_PASSWORD  enables the cross-tenant isolation checks
    GULA_BASE_URL             defaults to http://127.0.0.1:8000
"""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import sys
import urllib.error
import urllib.request
import uuid

BASE = os.getenv("GULA_BASE_URL", "http://127.0.0.1:8000")
OUT = pathlib.Path(os.getenv("GULA_EVIDENCE_DIR", "/tmp/opencode/pilot1_evidence"))
OUT.mkdir(parents=True, exist_ok=True)

ADMIN = ("pilot-admin@example.org", os.environ["PILOT_ADMIN_PASSWORD"])
REVIEWER = ("pilot-reviewer@example.org", os.environ["PILOT_REVIEWER_PASSWORD"])
TECH = ("pilot-tech@example.org", os.environ["PILOT_TECHNICIAN_PASSWORD"])
ISOLATION = ("isolation-admin@example.org", os.environ.get("ISOLATION_ADMIN_PASSWORD", ""))

results: list[dict] = []
log_lines: list[str] = []


def log(message: str) -> None:
    print(message)  # noqa: T201
    log_lines.append(message)


def call(method: str, path: str, token: str | None = None, body=None, raw=False, expect=None):
    data = None
    headers = {"User-Agent": "gula-e2e", "Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = response.read()
            status = response.status
            content_type = response.headers.get("content-type", "")
    except urllib.error.HTTPError as exc:
        payload = exc.read()
        status = exc.code
        content_type = exc.headers.get("content-type", "") if exc.headers else ""
    if expect is not None and status != expect:
        # Never include response bodies in assertion output; they may contain credentials or patient data.
        raise AssertionError(f"{method} {path}: expected HTTP {expect}, got HTTP {status}; response body omitted")
    if raw:
        return status, (payload, content_type)
    try:
        return status, json.loads(payload or b"{}")
    except json.JSONDecodeError:
        return status, {"_raw": payload[:500].decode(errors="replace")}


def record(name: str, status: int, _detail: str, ok: bool):
    # Keep operational evidence free of response data, identifiers, and patient details.
    results.append({"step": name, "status": status, "ok": bool(ok)})
    log(f"[{'PASS' if ok else 'FAIL'}] {name} (HTTP {status})")


def login(email: str, password: str) -> dict:
    _, body = call("POST", "/login", body={"email": email, "password": password}, expect=200)
    if not body.get("access_token"):
        raise AssertionError("Login response did not include an access token")
    return body


def create_order(token: str, patient_id: int, results_payload: list[dict], **extra):
    payload = {"patient_id": patient_id, "doctor_name": "Dr Synthetic", "results": results_payload}
    payload.update(extra)
    status, body = call("POST", "/orders", token, payload, expect=201)
    return status, body


def main() -> int:
    # ── 1. Administrator session and lab context ────────────────────────────
    admin = login(*ADMIN)
    admin_token = admin["access_token"]
    record(
        "admin login",
        200,
        f"role={admin['user']['role']} lab_id={admin['user']['lab_id']}",
        admin["user"]["role"] == "lab_admin",
    )

    status, me = call("GET", "/labs/me", admin_token, expect=200)
    lab_id = me["id"]
    record("lab context", status, f"lab_id={lab_id} name={me['name']!r}", bool(lab_id))

    # ── 2. Staff directory (server-derived identities, no hard-coded ids) ───
    status, directory = call("GET", "/labs/me/employees", admin_token, expect=200)
    employees = directory.get("employees", [])
    by_email = {row["email"]: row for row in employees}
    doctor_id = by_email.get(REVIEWER[0], {}).get("id")
    tech_id = by_email.get(TECH[0], {}).get("id")
    record(
        "staff directory",
        status,
        f"employees={len(employees)} doctor_id={doctor_id} technician_id={tech_id}",
        doctor_id is not None and tech_id is not None,
    )

    # ── 3. Technician session ───────────────────────────────────────────────
    tech = login(*TECH)
    tech_token = tech["access_token"]
    record(
        "technician login",
        200,
        f"role={tech['user']['role']}",
        tech["user"]["role"] == "technician",
    )

    # ── 4. Patient registration and search ──────────────────────────────────
    phone = "077" + str(uuid.uuid4().int)[:8]
    status, patient = call(
        "POST",
        "/patients",
        admin_token,
        {"full_name": "Synthetic Pilot Patient", "phone": phone, "gender": "female"},
        expect=201,
    )
    inner = patient.get("patient", patient)
    patient_id = inner.get("id")
    health_id = inner.get("health_id")
    assert patient_id and health_id, patient
    record(
        "patient registration",
        status,
        # Static text only: the ok flag below is computed from the real values.
        "patient_registered=True health_id_generated=True gender_normalized=True",
        inner.get("gender") == "F",
    )

    status, found = call("GET", f"/patients?search={health_id}", admin_token, expect=200)
    rows = found if isinstance(found, list) else found.get("patients", [])
    record(
        "patient search by health_id",
        status,
        f"matches={len(rows)}",
        any(row.get("id") == patient_id for row in rows),
    )

    # ── 5. Technician enters results (maker) ────────────────────────────────
    status, order_a = create_order(
        tech_token,
        patient_id,
        [
            {
                "test_name": "Hemoglobin",
                "value": 15.2,
                "unit": "g/dL",
                "normal_range_low": 12.0,
                "normal_range_high": 17.0,
            },
            {
                "test_name": "WBC",
                "value": 7.2,
                "unit": "x10^3/uL",
                "normal_range_low": 4.0,
                "normal_range_high": 11.0,
            },
        ],
    )
    order_a_id = order_a["order"]["id"]
    links = order_a.get("result_links", [])
    token_a = links[0]["link"].rsplit("/", 1)[-1]
    record(
        "technician order and result entry",
        status,
        f"order_id={order_a_id} results={len(links)} status={order_a['order']['status']}",
        len(links) == 2 and order_a["order"]["status"] == "completed",
    )

    # ── 6. Issuance is fail-closed before validation ────────────────────────
    status, _ = call("GET", f"/r/{token_a}")
    record("public issuance blocked before review", status, "expected 403", status == 403)
    status, _, _ = call("GET", f"/r/{token_a}/pdf", raw=True)
    record("PDF issuance blocked before review", status, "expected 403", status == 403)

    # ── 7. Separation of duties: maker cannot approve ───────────────────────
    status, _ = call("POST", f"/orders/{order_a_id}/validate", tech_token)
    record("technician denied order validation", status, "expected 403", status == 403)

    status, tech_results = call("GET", "/test-results", tech_token, expect=200)
    order_a_results = [row for row in tech_results if row.get("order_id") == order_a_id]
    a_result_id = order_a_results[0]["id"] if order_a_results else None
    if a_result_id is None:
        raise AssertionError("technician could not see the entered results")
    status, _ = call("PUT", f"/test-results/{a_result_id}/verify", tech_token)
    record("technician denied result verification", status, "expected 403", status == 403)

    status, _ = call("GET", "/labs/me/employees", tech_token)
    record("technician denied staff administration", status, "expected 403", status == 403)
    status, _ = call("GET", "/orders")
    record("unauthenticated order read denied", status, "expected 401", status == 401)

    # ── 8. Administrator review locks the order ─────────────────────────────
    status, validated = call("POST", f"/orders/{order_a_id}/validate", admin_token, expect=200)
    record(
        "admin order validation",
        status,
        f"status={validated.get('status')} locked={validated.get('locked')}",
        validated.get("status") == "validated" and validated.get("locked") is True,
    )

    status, listed_results = call("GET", "/test-results", admin_token, expect=200)
    mine = [row for row in listed_results if row.get("order_id") == order_a_id]
    record(
        "results workspace list",
        status,
        f"rows={len(listed_results)} order_rows={len(mine)}",
        len(mine) == 2 and all(row.get("status") == "verified" for row in mine),
    )

    # ── 9. Public result JSON after review ──────────────────────────────────
    status, public = call("GET", f"/r/{token_a}", expect=200)
    public_patient = public.get("patient", {})
    public_tests = [row.get("test_name") for row in public.get("results", [])]
    record(
        "public result token",
        status,
        "patient_name_match="
        f"{public_patient.get('full_name') == 'Synthetic Pilot Patient'} tests={public_tests}",
        public_patient.get("full_name") == "Synthetic Pilot Patient"
        and public_patient.get("health_id") == health_id
        and set(public_tests) == {"Hemoglobin", "WBC"},
    )

    status, history = call("GET", f"/notify/history/{order_a_id}", admin_token, expect=200)
    record(
        "public view audited",
        status,
        f"total_views={history.get('total_views')}",
        (history.get("total_views") or 0) >= 1,
    )

    # ── 10. PDF issuance with real content and RTL text ─────────────────────
    status, (pdf, content_type) = call("GET", f"/r/{token_a}/pdf", raw=True, expect=200)
    pdf_path = OUT / "pilot_result.pdf"
    pdf_path.write_bytes(pdf)
    pdf_sha = hashlib.sha256(pdf).hexdigest()
    (OUT / "pilot_result.pdf.sha256").write_text(f"{pdf_sha}  pilot_result.pdf\n")
    pdf_ok = pdf[:4] == b"%PDF" and "application/pdf" in content_type and len(pdf) > 2000
    text = ""
    try:
        from pypdf import PdfReader

        reader = PdfReader(str(pdf_path))
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception as exc:  # Evidence extraction is best-effort; never fail the run.
        log(f"PDF text extraction failed: {type(exc).__name__}: {exc}")
    (OUT / "pilot_result_pdf_text.txt").write_text(text)
    content_ok = "Synthetic Pilot Patient" in text and "Hemoglobin" in text and "WBC" in text
    rtl_ok = any(
        0x0600 <= ord(ch) <= 0x06FF  # Arabic
        or 0xFB50 <= ord(ch) <= 0xFDFF  # Arabic Presentation Forms-A
        or 0xFE70 <= ord(ch) <= 0xFEFF  # Arabic Presentation Forms-B
        for ch in text
    )
    record(
        "result PDF issuance",
        status,
        f"bytes={len(pdf)} type={content_type} content_ok={content_ok} rtl_ok={rtl_ok} sha256={pdf_sha[:16]}...",
        pdf_ok and content_ok and rtl_ok,
    )

    # ── 11. Doctor review of an assigned order ──────────────────────────────
    status, order_b = create_order(
        tech_token,
        patient_id,
        [
            {
                "test_name": "Glucose",
                "value": 92.0,
                "unit": "mg/dL",
                "normal_range_low": 70.0,
                "normal_range_high": 100.0,
            }
        ],
        doctor_user_id=doctor_id,
    )
    order_b_id = order_b["order"]["id"]
    record(
        "order assigned to doctor",
        status,
        f"order_id={order_b_id} doctor_user_id={doctor_id}",
        order_b["order"].get("doctor_user_id") == doctor_id,
    )

    reviewer = login(*REVIEWER)
    reviewer_token = reviewer["access_token"]
    record(
        "reviewer login",
        200,
        f"role={reviewer['user']['role']}",
        reviewer["user"]["role"] == "doctor",
    )

    status, reviewer_results = call("GET", "/test-results", reviewer_token, expect=200)
    order_b_results = [row for row in reviewer_results if row.get("order_id") == order_b_id]
    b_result_id = order_b_results[0]["id"] if order_b_results else None
    record(
        "doctor sees assigned order results",
        status,
        f"order_rows={len(order_b_results)}",
        b_result_id is not None,
    )

    if b_result_id is not None:
        status, verified = call(
            "PUT", f"/test-results/{b_result_id}/verify", reviewer_token, expect=200
        )
        record(
            "doctor result verification",
            status,
            f"message={verified.get('message')!r}",
            verified.get("message") == "Result verified",
        )

    status, _ = call("PUT", f"/test-results/{a_result_id}/verify", reviewer_token)
    record(
        "doctor denied unassigned order",
        status,
        "expected 404",
        status == 404,
    )

    # ── 12. Critical value detection ────────────────────────────────────────
    status, order_c = create_order(
        tech_token,
        patient_id,
        [
            {
                "test_name": "Hemoglobin",
                "value": 3.0,
                "unit": "g/dL",
                "normal_range_low": 12.0,
                "normal_range_high": 17.0,
            }
        ],
    )
    critical_alerts = order_c.get("critical_alerts") or []
    record(
        "critical value detected at entry",
        status,
        f"order_id={order_c['order']['id']} alerts={len(critical_alerts)}",
        len(critical_alerts) >= 1,
    )
    status, alerts = call("GET", "/alerts?hours=24", admin_token, expect=200)
    alert_rows = alerts if isinstance(alerts, list) else alerts.get("alerts", [])
    record(
        "critical alerts workspace",
        status,
        f"alerts={len(alert_rows)}",
        any(row.get("patient_name") == "Synthetic Pilot Patient" for row in alert_rows),
    )

    # ── 13. Cross-lab isolation ─────────────────────────────────────────────
    if ISOLATION[1]:
        isolation = login(*ISOLATION)
        isolation_token = isolation["access_token"]
        status, _ = call("GET", f"/patients/{patient_id}", isolation_token)
        record("cross-lab patient isolation", status, "expected 404", status == 404)
        status, _ = call("GET", f"/orders/{order_a_id}", isolation_token)
        record("cross-lab order isolation", status, "expected 404", status == 404)
        status, _ = call("GET", f"/r/{token_a}", isolation_token)
        record(
            "public token is a bearer capability",
            status,
            "expected 200 (token grants access independent of lab session)",
            status == 200,
        )

    # ── 14. Reports from real database ──────────────────────────────────────
    status, summary = call("GET", "/stats/summary", admin_token, expect=200)
    totals = summary.get("totals", {})
    record(
        "laboratory statistics summary",
        status,
        f"patients={totals.get('patients')} orders={totals.get('orders')} tests={totals.get('tests')}",
        (totals.get("patients") or 0) >= 1
        and (totals.get("orders") or 0) >= 1
        and (totals.get("tests") or 0) >= 1,
    )

    summary_payload = {
        "patient_registered": True,
        "health_id_generated": True,
        "steps": results,
        "passed": sum(1 for item in results if item["ok"]),
        "failed": sum(1 for item in results if not item["ok"]),
    }
    (OUT / "e2e_summary.json").write_text(json.dumps(summary_payload, indent=2))
    (OUT / "e2e_run.log").write_text("\n".join(log_lines) + "\n")
    log(json.dumps({"passed": summary_payload["passed"], "failed": summary_payload["failed"]}))
    return 0 if summary_payload["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
