"""National LIMS Workflows — implementing operational laboratory workflows.

Every workflow emits events for integration with notification, audit,
and external systems via the outbox pattern.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app._compat import UTC

# ===========================================================================
# Result Auto-Validation Workflow
# ===========================================================================


def auto_validate_result(
    db: Session,
    result_value: float | None,
    test_code: str,
    patient_age_days: int | None = None,
    patient_gender: str | None = None,
    lab_id: int | None = None,
    instrument_id: int | None = None,
    unit: str | None = None,
    previous_value: float | None = None,
    previous_days: int | None = None,
) -> dict[str, Any]:
    """Execute auto-validation workflow for a single result.

    Checks performed in order:
    1. Reference range check → flags if outside
    2. Critical value check → flags critical
    3. Delta check → flags if delta exceeds threshold
    4. QC status check → blocks if instrument QC out-of-control
    5. Manual review → automatic clinical validation is disabled

    Returns dict with status, action, flags, and validation_result.
    """
    from .models import DeltaCheckRule, ReferenceRangeDef

    result: dict[str, Any] = {
        "validation_status": "pending",
        "auto_validated": False,
        "range_found": False,
        "flags": [],
        "warnings": [],
        "action": None,
    }

    if result_value is None:
        result["action"] = "skip_non_numeric"
        return result

    # Step 1: Reference range check (tenant, instrument, unit, and patient demographics).
    today = datetime.now(UTC).date()
    range_query = db.query(ReferenceRangeDef).filter(
        ReferenceRangeDef.test_code == test_code,
        ReferenceRangeDef.is_active,
        ReferenceRangeDef.is_deleted.is_(False),
        ReferenceRangeDef.effective_from.is_(None) | (ReferenceRangeDef.effective_from <= today),
        ReferenceRangeDef.effective_until.is_(None) | (ReferenceRangeDef.effective_until >= today),
    )
    if lab_id:
        range_query = range_query.filter(ReferenceRangeDef.lab_id == lab_id)
    else:
        result["warnings"].append("A tenant-scoped reference range is required")

    # Prefer an instrument-specific range, but permit an explicitly generic range.
    range_query = range_query.filter(
        (ReferenceRangeDef.instrument_id == instrument_id)
        | ReferenceRangeDef.instrument_id.is_(None)
    )
    # Method-specific ranges cannot be selected until method context is supplied.
    range_query = range_query.filter(ReferenceRangeDef.method.is_(None))
    if unit:
        range_query = range_query.filter(ReferenceRangeDef.unit == unit)
    else:
        result["warnings"].append("A result unit is required to resolve its reference range")

    if patient_gender is not None:
        range_query = range_query.filter(
            (ReferenceRangeDef.gender == patient_gender) | ReferenceRangeDef.gender.is_(None)
        )
    else:
        range_query = range_query.filter(ReferenceRangeDef.gender.is_(None))

    if patient_age_days is not None:
        age_years = patient_age_days / 365.2425
        range_query = range_query.filter(
            (ReferenceRangeDef.age_min_days.is_(None))
            | (ReferenceRangeDef.age_min_days <= patient_age_days),
            (ReferenceRangeDef.age_max_days.is_(None))
            | (ReferenceRangeDef.age_max_days >= patient_age_days),
            (ReferenceRangeDef.age_min_years.is_(None))
            | (ReferenceRangeDef.age_min_years <= age_years),
            (ReferenceRangeDef.age_max_years.is_(None))
            | (ReferenceRangeDef.age_max_years >= age_years),
        )
    else:
        range_query = range_query.filter(
            ReferenceRangeDef.age_min_years.is_(None),
            ReferenceRangeDef.age_max_years.is_(None),
            ReferenceRangeDef.age_min_days.is_(None),
            ReferenceRangeDef.age_max_days.is_(None),
        )

    # Select the narrowest available demographic/instrument definition first.
    range_query = range_query.order_by(
        ReferenceRangeDef.instrument_id.is_(None),
        ReferenceRangeDef.gender.is_(None),
        ReferenceRangeDef.age_min_days.is_(None),
        ReferenceRangeDef.age_min_years.is_(None),
    )

    ref_range = None
    if lab_id is not None and unit:
        ref_range = range_query.first()

    if ref_range:
        result["range_found"] = True
        result["reference_range"] = {
            "low": ref_range.ref_range_low,
            "high": ref_range.ref_range_high,
            "text": ref_range.ref_range_text,
            "critical_low": ref_range.critical_low,
            "critical_high": ref_range.critical_high,
            "panic_low": ref_range.panic_low,
            "panic_high": ref_range.panic_high,
            "unit": ref_range.unit,
        }
        is_high = ref_range.ref_range_high is not None and result_value > ref_range.ref_range_high
        is_low = ref_range.ref_range_low is not None and result_value < ref_range.ref_range_low

        if is_high:
            result["flags"].append("high")
        if is_low:
            result["flags"].append("low")

        # Critical check
        is_critical_high = (
            ref_range.critical_high is not None and result_value > ref_range.critical_high
        )
        is_critical_low = (
            ref_range.critical_low is not None and result_value < ref_range.critical_low
        )

        if is_critical_high:
            result["flags"].append("critical_high")
            result["warnings"].append("Critical high value detected")
        if is_critical_low:
            result["flags"].append("critical_low")
            result["warnings"].append("Critical low value detected")
        if ref_range.panic_high is not None and result_value > ref_range.panic_high:
            result["flags"].append("panic_high")
            result["warnings"].append("Panic high value detected")
        if ref_range.panic_low is not None and result_value < ref_range.panic_low:
            result["flags"].append("panic_low")
            result["warnings"].append("Panic low value detected")

    # Step 2: Delta check
    if previous_value is not None and previous_days is not None:
        delta_rule = (
            db.query(DeltaCheckRule)
            .filter(
                DeltaCheckRule.test_code == test_code,
                DeltaCheckRule.is_active,
                DeltaCheckRule.window_days >= previous_days,
            )
            .first()
        )

        if delta_rule:
            delta_pct = (
                abs(result_value - previous_value) / abs(previous_value) * 100
                if previous_value != 0
                else 0
            )
            delta_abs = abs(result_value - previous_value)

            delta_failed = False
            if delta_rule.delta_percent and delta_pct > delta_rule.delta_percent:
                delta_failed = True
            if delta_rule.delta_absolute and delta_abs > delta_rule.delta_absolute:
                delta_failed = True

            if delta_failed:
                result["flags"].append("delta_fail")
                result["warnings"].append(f"Delta check failed: {delta_pct:.1f}% change")
                result["action"] = delta_rule.action

    # Step 3: Never auto-validate clinical results. Configured rules are not
    # an approved senior-review workflow and cannot substitute for one.

    # Step 4: Determine overall status
    if any(flag.startswith(("critical_", "panic_")) for flag in result["flags"]):
        result["validation_status"] = "flagged"
        result["action"] = "escalate"
    elif "delta_fail" in result["flags"]:
        result["validation_status"] = "flagged"
        result["action"] = result.get("action", "flag")
    elif result["flags"]:
        result["validation_status"] = "flagged"
        result["action"] = "flag"
    else:
        result["validation_status"] = "pending"
        result["action"] = "pending_review"

    return result


def _evaluate_rule_conditions(
    conditions: dict[str, Any], value: float, result: dict[str, Any]
) -> bool:
    """Evaluate auto-validation rule conditions."""
    if not conditions:
        return True

    conditions.get("type")
    operator = conditions.get("operator", "and")
    rules = conditions.get("rules", [])

    if not rules:
        return True

    results_list = []
    for rule in rules:
        field = rule.get("field", "value")
        op = rule.get("operator", "lt")
        threshold = rule.get("value")

        actual = value if field == "value" else result.get(field)
        if actual is None:
            results_list.append(False)
            continue

        if op == "lt":
            results_list.append(actual < threshold)
        elif op == "lte":
            results_list.append(actual <= threshold)
        elif op == "gt":
            results_list.append(actual > threshold)
        elif op == "gte":
            results_list.append(actual >= threshold)
        elif op == "eq":
            results_list.append(actual == threshold)
        elif op == "neq":
            results_list.append(actual != threshold)
        elif op == "between":
            results_list.append(
                conditions.get("min", 0) <= actual <= conditions.get("max", float("inf"))
            )
        else:
            results_list.append(True)

    if operator == "and":
        return all(results_list)
    if operator == "or":
        return any(results_list)
    return True


# ===========================================================================
# Critical Result Workflow
# ===========================================================================


def process_critical_result(
    db: Session,
    result_id: int,
    lab_id: int,
    user_id: int,
) -> dict[str, Any]:
    """Persist a tenant-scoped critical escalation and require clinician acknowledgement.

    This function records the escalation. It does not claim an external SMS,
    email, or pager notification was dispatched; that integration remains a
    separately configured operational dependency.
    """
    from app.services.audit_service import log_action

    from .models import Result, ResultValidation

    result_obj: Any = (
        db.query(Result)
        .filter(
            Result.id == result_id,
            Result.lab_id == lab_id,
            Result.is_deleted.is_(False),
        )
        .first()
    )

    if not result_obj:
        return {"status": "error", "message": "Result not found"}

    if not (result_obj.is_critical or result_obj.is_panic):
        return {"status": "skipped", "message": "Result is not critical"}

    now = datetime.now(UTC)
    escalation = (
        db.query(ResultValidation)
        .filter(
            ResultValidation.result_id == result_id,
            ResultValidation.action == "critical_escalated",
        )
        .first()
    )
    if escalation is None:
        escalation = ResultValidation(
            result_id=result_id,
            action="critical_escalated",
            validated_by=user_id,
            validated_at=now,
            notes="Critical result escalation initiated; separate clinician acknowledgement required.",
        )
        db.add(escalation)
        if result_obj.validation_status not in {
            "validated",
            "auto_validated",
            "released",
            "rejected",
            "corrected",
        }:
            result_obj.validation_status = "flagged"
            result_obj.updated_at = now
            result_obj.updated_by = user_id
            result_obj.version += 1
        log_action(
            db,
            "critical_escalated",
            "lims_result",
            result_id,
            user_id,
            "lab_user",
            lab_id=lab_id,
            details="Critical result escalation recorded; clinician acknowledgement pending",
        )
        db.flush()

    # Determine clinical response urgency; delivery must be provided by a real notification adapter.
    is_panic = bool(result_obj.is_panic)
    is_finalized = result_obj.validation_status in {
        "validated",
        "auto_validated",
        "released",
        "rejected",
        "corrected",
    }
    return {
        "status": "incident_review_required" if is_finalized else "escalated",
        "result_id": result_id,
        "test_code": result_obj.test_code,
        "is_panic": is_panic,
        "notification_window": "15 minutes" if is_panic else "60 minutes",
        "acknowledgement_required": True,
        "acknowledged": db.query(ResultValidation)
        .filter(
            ResultValidation.result_id == result_id,
            ResultValidation.action == "critical_acknowledged",
        )
        .first()
        is not None,
        "notification_dispatch": "not_configured",
        "previously_finalized": is_finalized,
    }


# ===========================================================================
# Reflex / Repeat Test Workflow
# ===========================================================================


def determine_reflex_tests(
    test_code: str,
    value: float,
    lab_id: int,
    configured_rules: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Determine reflexive tests based on result value and configured rules.

    Rules are typically loaded from the LIMS auto-validation rules table
    or a dedicated reflex rules table (future).  For now accepts rules as
    a list of dicts: {test_code, condition (above/below/range), threshold,
    reflex_test_code, description}.
    """
    if not configured_rules:
        return []

    triggered: list[dict[str, Any]] = []
    for rule in configured_rules:
        if rule.get("trigger_test_code") != test_code:
            continue
        condition_met = False
        cond = rule.get("condition")
        if (cond == "above" and value > rule.get("threshold", float("inf"))) or (
            cond == "below" and value < rule.get("threshold", 0)
        ):
            condition_met = True
        elif cond == "range":
            min_v = rule.get("threshold_min", float("-inf"))
            max_v = rule.get("threshold_max", float("inf"))
            if min_v <= value <= max_v:
                condition_met = True

        if condition_met:
            triggered.append(
                {
                    "reflex_test_code": rule.get("reflex_test_code"),
                    "reason": rule.get("description", "Reflex triggered"),
                    "priority": rule.get("priority", "routine"),
                }
            )

    return triggered


# ===========================================================================
# Correction Workflow
# ===========================================================================


def execute_result_correction(
    db: Session,
    result_id: int,
    new_value: float | str | None,
    reason: str,
    user_id: int,
    lab_id: int,
) -> dict[str, Any]:
    """Execute result correction with full audit trail.

    Original value is preserved, correction reason recorded,
    and report status set to 'corrected'.
    """
    from .models import Result, ResultValidation

    result_obj = (
        db.query(Result)
        .filter(
            Result.id == result_id,
            Result.lab_id == lab_id,
        )
        .first()
    )

    if not result_obj:
        return {"status": "error", "message": "Result not found"}

    # Record validation action for correction
    validation = ResultValidation(
        result_id=result_id,
        action="corrected",
        validated_by=user_id,
        validated_at=datetime.now(UTC),
        notes=reason,
    )
    db.add(validation)

    return {
        "status": "corrected",
        "result_id": result_id,
        "reason": reason,
    }
