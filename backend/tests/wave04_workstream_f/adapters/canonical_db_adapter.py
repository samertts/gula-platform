"""Explicit in-memory session/repository adapter for canonical services.

SEMANTICS: ``IN_MEMORY_SIMULATION``.

This adapter feeds canonical application modules (MPI, LIMS, identity, pharmacy)
with deterministic Python objects. It records flush/commit/rollback counters and
snapshots, enforces a test-local tenant filter and a small uniqueness subset, and
records explicit lock requests. It is NOT a database proof: there is no SQL, no
row lock, no transaction isolation and no durable storage.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import Integer
from sqlalchemy.sql.elements import (
    AsBoolean,
    BinaryExpression,
    BindParameter,
    BooleanClauseList,
    Grouping,
    UnaryExpression,
)

SEMANTICS = "IN_MEMORY_SIMULATION"

TENANT_PRIMARY = "SYN-W04F-0001"
TENANT_FOREIGN = "SYN-W04F-9999"
LAB_PRIMARY = 901
LAB_FOREIGN = 902


class SyntheticIntegrityError(RuntimeError):
    """Test-local stand-in for a database uniqueness violation."""


@dataclass(frozen=True)
class SessionSnapshot:
    """Non-clinical description of one visible object at a transaction point."""

    tenant_id: str
    model: str
    object_id: str

    def to_dict(self) -> dict[str, str]:
        return {
            "tenant_id": self.tenant_id,
            "model": self.model,
            "object_id": self.object_id,
        }


@dataclass
class SyntheticStore:
    """Process-local object store shared by tenant-scoped sessions."""

    tenant_labs: dict[str, tuple[int, ...]] = field(default_factory=dict)
    objects: list[Any] = field(default_factory=list)
    tenants: dict[int, str] = field(default_factory=dict)
    committed: tuple[Any, ...] = ()
    _id_counters: dict[str, int] = field(default_factory=dict)

    def next_id(self, model_name: str, prefix: str = "SYN-W04F", *, numeric: bool = False) -> Any:
        self._id_counters[model_name] = self._id_counters.get(model_name, 0) + 1
        counter = self._id_counters[model_name]
        return 1000 + counter if numeric else f"{prefix}-{model_name.upper()}-{counter:04d}"

    def _uses_integer_id(self, obj: Any) -> bool:
        table = getattr(type(obj), "__table__", None)
        column = table.columns.get("id") if table is not None else None
        return column is not None and isinstance(column.type, Integer)

    def visible(self, tenant_id: str) -> list[Any]:
        return [obj for obj in self.objects if self.tenants.get(id(obj)) == tenant_id]

    def add(self, obj: Any, tenant_id: str) -> None:
        if any(existing is obj for existing in self.objects):
            return
        object_id = getattr(obj, "id", None)
        if object_id is None or object_id == "":
            obj.id = self.next_id(type(obj).__name__, numeric=self._uses_integer_id(obj))
        self.objects.append(obj)
        self.tenants[id(obj)] = tenant_id

    def snapshot(self, tenant_id: str) -> tuple[SessionSnapshot, ...]:
        return tuple(
            SessionSnapshot(
                tenant_id=tenant_id,
                model=type(obj).__name__,
                object_id=str(getattr(obj, "id", "")),
            )
            for obj in self.visible(tenant_id)
        )

    def commit(self) -> None:
        self.committed = tuple(self.objects)

    def rollback(self, tenant_id: str) -> None:
        committed_ids = {id(obj) for obj in self.committed}
        self.objects[:] = [obj for obj in self.objects if id(obj) in committed_ids]
        self.tenants = {key: value for key, value in self.tenants.items() if key in committed_ids}

    def snapshot_payload(self, tenant_id: str) -> tuple[dict[str, str], ...]:
        return tuple(item.to_dict() for item in self.snapshot(tenant_id))


def _literal(node: Any) -> Any:
    if isinstance(node, BindParameter):
        return node.value
    if hasattr(node, "value") and not callable(node.value):
        return node.value
    text = str(node)
    if text == "true":
        return True
    if text == "false":
        return False
    if text == "NULL":
        return None
    return node


def _column_key(node: Any) -> str:
    for attribute in ("key", "name"):
        value = getattr(node, attribute, None)
        if isinstance(value, str) and value:
            return value
    raise TypeError(f"unsupported column expression: {node!r}")


def _matches(row: Any, predicate: Any) -> bool:
    if callable(predicate) and not isinstance(predicate, type):
        return bool(predicate(row))

    if isinstance(predicate, Grouping):
        return _matches(row, predicate.element)

    if isinstance(predicate, BooleanClauseList):
        results = [_matches(row, clause) for clause in predicate.clauses]
        operator = getattr(predicate.operator, "__name__", "and_")
        return all(results) if operator == "and_" else any(results)

    if isinstance(predicate, AsBoolean):
        value = getattr(row, _column_key(predicate.element))
        operator = getattr(predicate.operator, "__name__", "")
        if operator == "is_false":
            return value is False
        if operator == "is_true":
            return value is True
        if operator == "is_not":
            return (
                value is not _literal(predicate.right)
                if hasattr(predicate, "right")
                else value is not True
            )
        if operator == "is_":
            return (
                value is _literal(predicate.right) if hasattr(predicate, "right") else value is True
            )
        if operator == "not_":
            return not bool(value)
        raise TypeError(f"unsupported unary operator: {operator}")

    if isinstance(predicate, UnaryExpression):
        modifier_name = getattr(predicate.modifier, "__name__", "")
        if modifier_name in {"nullslast_op", "nullsfirst_op", "asc_op", "desc_op"}:
            return _matches(row, predicate.element)
        return not _matches(row, predicate.element)

    if isinstance(predicate, BinaryExpression):
        actual = getattr(row, _column_key(predicate.left))
        expected = _literal(predicate.right)
        operator = getattr(predicate.operator, "__name__", "")
        if operator == "eq":
            return bool(actual == expected)
        if operator == "ne":
            return bool(actual != expected)
        if operator == "is_":
            return bool(actual is expected)
        if operator == "is_not":
            return bool(actual is not expected)
        if operator in {"ge", "gt", "le", "lt"}:
            if actual is None or expected is None:
                return False
            return bool(
                {
                    "ge": actual >= expected,
                    "gt": actual > expected,
                    "le": actual <= expected,
                    "lt": actual < expected,
                }[operator]
            )
        if operator == "in_op":
            return bool(actual in expected)
        if operator == "not_in_op":
            return bool(actual not in expected)
        if operator == "ilike_op":
            pattern = str(expected).strip("%")
            return pattern.lower() in str(actual).lower()
        raise TypeError(f"unsupported binary operator: {operator}")

    if hasattr(predicate, "compile") and hasattr(predicate, "left"):
        return _matches(row, BinaryExpression(predicate.left, predicate.right, predicate.operator))

    raise TypeError(f"unsupported predicate: {predicate!r}")


def _sort_key(expression: Any) -> tuple[Any, bool]:
    descending = False
    current = expression
    for _ in range(4):
        operator = getattr(current, "operator", None)
        operator_name = getattr(operator, "__name__", "")
        modifier = getattr(current, "modifier", None)
        modifier_name = getattr(modifier, "__name__", "")
        if operator_name in {
            "asc_op",
            "desc_op",
            "nullslast_op",
            "nullsfirst_op",
        } or modifier_name in {"asc_op", "desc_op", "nullslast_op", "nullsfirst_op"}:
            if operator_name == "desc_op" or modifier_name == "desc_op":
                descending = True
            current = current.element
            continue
        break
    return lambda row: getattr(row, _column_key(current)), descending


class SyntheticQuery:
    """Deterministic query subset used by canonical services in these tests."""

    def __init__(self, rows: Iterable[Any], session: SyntheticSession | None = None) -> None:
        self._rows = list(rows)
        self._session = session
        self._offset = 0
        self._limit: int | None = None

    def _clone(self, rows: Iterable[Any]) -> SyntheticQuery:
        query = SyntheticQuery(rows, session=self._session)
        query._offset = self._offset
        query._limit = self._limit
        return query

    def filter(self, *predicates: Any) -> SyntheticQuery:
        rows = self._rows
        for predicate in predicates:
            rows = [row for row in rows if _matches(row, predicate)]
        return self._clone(rows)

    def filter_by(self, **kwargs: Any) -> SyntheticQuery:
        return self._clone(
            row
            for row in self._rows
            if all(getattr(row, key, None) == value for key, value in kwargs.items())
        )

    def with_for_update(self, *_: Any, **__: Any) -> SyntheticQuery:
        """Record the lock request; no cross-session lock is simulated."""
        if self._session is not None:
            self._session.record_locks(self._rows)
        return self

    def order_by(self, *expressions: Any) -> SyntheticQuery:
        rows = list(self._rows)
        try:
            keys = [_sort_key(expression) for expression in expressions]
        except TypeError:
            return self._clone(rows)
        for key, descending in reversed(keys):
            rows.sort(
                key=lambda row, key=key: (key(row) is None, key(row)),
                reverse=descending,
            )
        return self._clone(rows)

    def offset(self, amount: int) -> SyntheticQuery:
        query = self._clone(self._rows)
        query._offset = amount
        return query

    def limit(self, amount: int) -> SyntheticQuery:
        query = self._clone(self._rows)
        query._limit = amount
        return query

    def _window(self) -> list[Any]:
        end = None if self._limit is None else self._offset + self._limit
        return self._rows[self._offset : end]

    def all(self) -> list[Any]:
        return list(self._window())

    def first(self) -> Any | None:
        rows = self._window()
        return rows[0] if rows else None

    def one(self) -> Any:
        rows = self._window()
        if len(rows) != 1:
            raise SyntheticIntegrityError(f"expected exactly one row, got {len(rows)}")
        return rows[0]

    def count(self) -> int:
        return len(self._rows)

    def update(self, values: dict[str, Any]) -> int:
        changed = 0
        for row in self._rows:
            for key, value in values.items():
                setattr(row, key, value)
            changed += 1
        return changed


class SyntheticResult:
    """Minimal result object with an optional scalar payload."""

    def __init__(self, values: Iterable[Any] = (), scalar: Any = None) -> None:
        self._values = list(values)
        self._scalar = scalar

    def scalar_one_or_none(self) -> Any:
        return self._scalar

    def scalar_one(self) -> Any:
        if self._scalar is None:
            raise SyntheticIntegrityError("no scalar result")
        return self._scalar

    def scalars(self) -> SyntheticResult:
        return self

    def all(self) -> list[Any]:
        return list(self._values)

    def fetchone(self) -> Any:
        return self._values[0] if self._values else None


_UNIQUE_KEYS: dict[str, tuple[str, ...]] = {
    "PatientLink": ("patient_id",),
    "CitizenLink": ("citizen_id",),
}


class SyntheticSession:
    """IN_MEMORY_SIMULATION session with explicit transaction bookkeeping."""

    semantics = SEMANTICS

    def __init__(
        self,
        store: SyntheticStore | None = None,
        *,
        tenant_id: str = TENANT_PRIMARY,
        lab_ids: tuple[int, ...] = (LAB_PRIMARY,),
    ) -> None:
        self.store = store or SyntheticStore({tenant_id: lab_ids})
        self.tenant_id = tenant_id
        self.lab_ids = lab_ids
        self.flush_count = 0
        self.commit_count = 0
        self.rollback_count = 0
        self.execute_count = 0
        self.lock_count = 0
        self._locked_ids: set[int] = set()
        self.flush_snapshots: list[tuple[dict[str, str], ...]] = []
        self.commit_snapshots: list[tuple[dict[str, str], ...]] = []
        self._closed = False

    def add(self, instance: Any) -> None:
        self._enforce_unique(instance)
        self.store.add(instance, self.tenant_id)

    def _enforce_unique(self, instance: Any) -> None:
        keys = _UNIQUE_KEYS.get(type(instance).__name__)
        if not keys:
            return
        for existing in self.store.visible(self.tenant_id):
            if type(existing) is not type(instance):
                continue
            if all(getattr(existing, key, None) == getattr(instance, key, None) for key in keys):
                raise SyntheticIntegrityError(
                    f"duplicate {type(instance).__name__} on {','.join(keys)}"
                )

    def flush(self) -> None:
        self.flush_count += 1
        self.flush_snapshots.append(self.store.snapshot_payload(self.tenant_id))

    def commit(self) -> None:
        self.commit_count += 1
        self.store.commit()
        self.commit_snapshots.append(self.store.snapshot_payload(self.tenant_id))
        self._locked_ids.clear()

    def rollback(self) -> None:
        self.rollback_count += 1
        self.store.rollback(self.tenant_id)
        self._locked_ids.clear()

    def refresh(self, instance: Any) -> None:
        return None

    def expire(self, instance: Any, attributes: list[str] | None = None) -> None:
        return None

    def get_bind(self) -> None:
        """No dialect: canonical advisory-lock code records a documented no-op."""
        return

    def close(self) -> None:
        self._closed = True

    @property
    def closed(self) -> bool:
        return self._closed

    def record_locks(self, rows: Iterable[Any]) -> None:
        for row in rows:
            self._locked_ids.add(id(row))
            self.lock_count += 1

    @property
    def locked_ids(self) -> frozenset[int]:
        return frozenset(self._locked_ids)

    def query(self, model: type) -> SyntheticQuery:
        rows = [obj for obj in self.store.visible(self.tenant_id) if isinstance(obj, model)]
        if any(getattr(obj, "lab_id", None) is not None for obj in rows):
            rows = [
                obj
                for obj in rows
                if getattr(obj, "lab_id", None) is None or obj.lab_id in self.lab_ids
            ]
        return SyntheticQuery(rows, session=self)

    def get(self, model: type, key: Any) -> Any | None:
        for obj in self.query(model).all():
            if getattr(obj, "id", None) == key:
                return obj
        return None

    def execute(self, statement: Any, *_: Any, **__: Any) -> SyntheticResult:
        self.execute_count += 1
        sql = str(statement)
        if "chain_hash" in sql and "audit_logs" in sql and "ORDER BY" in sql.upper():
            entries = [
                obj
                for obj in self.store.objects
                if type(obj).__name__ == "AuditLog" and getattr(obj, "chain_hash", None)
            ]
            latest = max(entries, key=lambda entry: getattr(entry, "id", 0), default=None)
            chain_hash = getattr(latest, "chain_hash", None)
            return SyntheticResult(values=[(chain_hash,)] if chain_hash else [])
        if "niam_audit_entries" in sql:
            entries = [
                obj
                for obj in self.store.visible(self.tenant_id)
                if type(obj).__name__ == "IdentityAuditEntry"
            ]
            if "entry_hash" in sql and "ORDER BY" in sql.upper():
                latest = max(
                    entries, key=lambda entry: getattr(entry, "occurred_at", 0), default=None
                )
                return SyntheticResult(
                    values=[latest] if latest is not None else [],
                    scalar=getattr(latest, "entry_hash", None),
                )
            return SyntheticResult(values=entries)
        if hasattr(statement, "table") and hasattr(statement, "_values"):
            return self._execute_update(statement)
        return SyntheticResult()

    def _execute_update(self, statement: Any) -> SyntheticResult:
        model_name = str(getattr(getattr(statement, "table", None), "name", ""))
        model = next(
            (
                item
                for item in {type(obj) for obj in self.store.objects}
                if getattr(item, "__tablename__", "") == model_name
            ),
            None,
        )
        if model is None:
            return SyntheticResult()
        conditions: dict[str, Any] = {}
        whereclause = getattr(statement, "whereclause", None)
        if whereclause is not None:
            for clause in (
                [whereclause]
                if not isinstance(whereclause, BooleanClauseList)
                else whereclause.clauses
            ):
                if isinstance(clause, BinaryExpression):
                    operator = getattr(clause.operator, "__name__", "")
                    if operator == "eq":
                        conditions[_column_key(clause.left)] = _literal(clause.right)
        matches = [
            obj
            for obj in self.query(model).all()
            if all(getattr(obj, key, None) == value for key, value in conditions.items())
        ]
        if not matches:
            return SyntheticResult(scalar=None)
        increments = statement._values or {}
        for obj in matches:
            for column, value in increments.items():
                column_name = getattr(column, "key", getattr(column, "name", str(column)))
                current = getattr(obj, column_name, 0) or 0
                if isinstance(value, int):
                    updated = current + value
                elif hasattr(value, "left") and hasattr(value, "right"):
                    # SQLAlchemy ``version = version + 1``; no real DB arithmetic.
                    updated = int(current) + int(_literal(value.right))
                else:
                    updated = _literal(value)
                setattr(obj, column_name, updated)
        return SyntheticResult(values=matches, scalar=getattr(matches[0], "version", None))

    def snapshot(self) -> tuple[dict[str, str], ...]:
        """Return the current visible state without mutating it."""
        return self.store.snapshot_payload(self.tenant_id)

    def snapshot_json(self) -> str:
        return json.dumps(self.snapshot(), sort_keys=True)


def new_tenant_store() -> SyntheticStore:
    """Store with the primary and foreign tenant/lab partitions pre-declared."""
    return SyntheticStore(
        {
            TENANT_PRIMARY: (LAB_PRIMARY,),
            TENANT_FOREIGN: (LAB_FOREIGN,),
        }
    )
