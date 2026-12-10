#!/usr/bin/env python3
"""DB-DRIFT-002/004: pharmacy schema parity auditor against disposable PG16 (migrated via Alembic)."""

from __future__ import annotations

import argparse
import csv
import faulthandler
import json
import os
import sys
import traceback
import types
from pathlib import Path
from typing import Any

from scripts.parity_audit_core import (
    FK_CLASS_INVALID,
    FK_CLASS_UNRESOLVED_EXTERNAL,
    classify_fk_comparison_notes,
    classify_orm_fk_dict,
)

faulthandler.enable()


def stage(msg: str) -> None:
    print(f"[parity] {msg}", file=sys.stderr, flush=True)  # noqa: T201


def _install_database_stub_if_needed() -> None:
    if "app.database" in sys.modules:
        mod = sys.modules["app.database"]
        if getattr(mod, "engine", None) is None and hasattr(mod, "Base"):
            return
    try:
        import sqlalchemy.orm

        stub = types.ModuleType("app.database")
        # NOTE: This is a parity-audit stub to avoid engine/listener init. It replaces app.database.Base
        # with a separate declarative Base instance (identity differs from real app.database.Base).
        # Pharmacy parity MUST use app.pharmacy.base.PharmacyBase.metadata as the authoritative source
        # (see docs/pharmacy-platform/DB_DRIFT_005_METADATA_VALIDATION.md).
        stub.Base = sqlalchemy.orm.declarative_base()
        stub.engine = None
        stub.SessionLocal = None
        stub.ReadSessionLocal = None
        stub.get_db = lambda: None
        stub.get_niam_db = lambda *a, **k: None
        stub.AsyncCompatSession = object
        stub.db_window = None
        stub.get_db_error_counts = dict
        stub.get_db_window_snapshot = lambda **k: {}
        sys.modules["app.database"] = stub
        stage(
            "installed app.database stub (parity mode; stub Base != app.database.Base in real app; use PharmacyBase.metadata)"
        )
    except Exception as e:
        stage(f"could not install app.database stub: {e}")


def main() -> int:
    parser = argparse.ArgumentParser(description="DB-DRIFT pharmacy schema parity auditor")
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Directory to write JSON/CSV outputs (default: docs/pharmacy-platform)",
    )
    args = parser.parse_args()

    try:
        stage("start")
        repo_dir = Path(__file__).resolve().parents[1]
        backend_dir = repo_dir / "backend"
        if str(backend_dir) not in sys.path:
            sys.path.insert(0, str(backend_dir))
        if str(repo_dir) not in sys.path:
            sys.path.insert(0, str(repo_dir))

        os.environ.setdefault("ENVIRONMENT", "development")
        os.environ.setdefault("REFRESH_TOKEN_SECRET", "dummy-drift-002-secret")
        os.environ.setdefault("AUDIT_ANCHOR_KEY", "dummy")
        os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
        os.environ.setdefault("BASE_URL", "https://localhost")
        os.environ.setdefault("ALLOWED_ORIGINS", "http://localhost")
        os.environ.setdefault(
            "DATABASE_URL", "postgresql://postgres:postgres@127.0.0.1:55434/gula_parity"
        )

        db_url = os.environ["DATABASE_URL"]
        stage(
            f"DATABASE_URL host/port/db set (masked): {db_url.split('@')[-1] if '@' in db_url else '(masked)'}"
        )

        stage("importing SQLAlchemy + inspection deps")
        from sqlalchemy import create_engine, inspect
        from sqlalchemy.sql import sqltypes

        _install_database_stub_if_needed()

        stage("importing app.pharmacy.models (loads ORM metadata)")
        import app.pharmacy.models  # noqa: F401
        from app.pharmacy.base import PharmacyBase

        stage("ORM metadata loaded")
        out_dir = (
            Path(args.output_dir) if args.output_dir else (repo_dir / "docs" / "pharmacy-platform")
        )
        out_dir.mkdir(parents=True, exist_ok=True)

        def normalize_pg_type(col) -> dict[str, Any]:
            t = col.type
            out: dict[str, Any] = {"python_type_name": type(t).__name__}
            try:
                if isinstance(t, sqltypes.String):
                    out["family"] = "string"
                    out["length"] = getattr(t, "length", None)
                elif isinstance(t, sqltypes.Text):
                    out["family"] = "text"
                elif isinstance(t, sqltypes.Integer):
                    out["family"] = "integer"
                elif isinstance(t, sqltypes.Boolean):
                    out["family"] = "boolean"
                elif isinstance(t, sqltypes.DateTime):
                    out["family"] = "datetime"
                    out["timezone"] = getattr(t, "timezone", None)
                elif isinstance(t, sqltypes.Numeric):
                    out["family"] = "numeric"
                    out["precision"] = getattr(t, "precision", None)
                    out["scale"] = getattr(t, "scale", None)
                elif isinstance(t, sqltypes.Float):
                    out["family"] = "float"
                elif isinstance(t, sqltypes.Date):
                    out["family"] = "date"
                elif isinstance(t, sqltypes.JSON):
                    out["family"] = "json"
                else:
                    out["family"] = "other"
            except Exception as e:
                out["family"] = "unknown"
                out["normalize_error"] = str(e)
            return out

        def classify_orm_fk(fk) -> dict[str, Any]:
            base = {
                "column": fk.parent.name,
                "referred_table": None,
                "referred_column": None,
                "ondelete": fk.ondelete,
                "onupdate": fk.onupdate,
                "name": fk.name,
            }
            try:
                rcol = fk.column
            except Exception as e:
                base["fk_resolution_error"] = str(e)[:200]
                base["referred_table"] = None
                base["referred_column"] = None
                base["fk_classification"] = FK_CLASS_UNRESOLVED_EXTERNAL
                return base
            try:
                t = rcol.table
                if hasattr(t, "name"):
                    base["referred_table"] = t.name
                else:
                    base["referred_table"] = str(t)
            except Exception:
                base["referred_table"] = None
            try:
                base["referred_column"] = getattr(rcol, "name", None)
            except Exception:
                base["referred_column"] = None
            return classify_orm_fk_dict(
                base, internal_table_names=set(PharmacyBase.metadata.tables.keys())
            )

        def orm_snapshot_for_table(table) -> dict[str, Any]:
            cols = []
            for c in table.columns:
                cols.append(
                    {
                        "name": c.name,
                        "nullable": bool(c.nullable),
                        "default": repr(c.default.arg)
                        if c.default is not None and hasattr(c.default, "arg")
                        else (repr(c.default) if c.default is not None else None),
                        "server_default": str(c.server_default.arg)
                        if c.server_default is not None and hasattr(c.server_default, "arg")
                        else (str(c.server_default) if c.server_default is not None else None),
                        "type_normalized": normalize_pg_type(c),
                        "type_repr": str(c.type),
                    }
                )
            pk = list(table.primary_key.columns.keys()) if table.primary_key is not None else []
            fks = []
            for fk in table.foreign_keys:
                fks.append(classify_orm_fk(fk))
            indexes = []
            for idx in table.indexes:
                indexes.append(
                    {
                        "name": idx.name,
                        "unique": bool(idx.unique),
                        "columns": [col.name for col in idx.columns],
                    }
                )
            # ORM uniques/checks not always enumerated the same way; capture table constraints if present
            orm_uniques = []
            orm_checks = []
            try:
                for uc in table.constraints:
                    try:
                        from sqlalchemy import CheckConstraint, UniqueConstraint

                        if isinstance(uc, UniqueConstraint):
                            orm_uniques.append(
                                {"name": uc.name, "column_names": [c.name for c in uc.columns]}
                            )
                        if isinstance(uc, CheckConstraint):
                            orm_checks.append({"name": uc.name, "sqltext": str(uc.sqltext)})
                    except Exception:
                        continue
            except Exception:
                pass
            return {
                "table": table.name,
                "columns": sorted(cols, key=lambda x: x["name"]),
                "primary_key": pk,
                "foreign_keys": fks,
                "indexes": indexes,
                "unique_constraints": orm_uniques,
                "check_constraints": orm_checks,
            }

        def db_snapshot_for_table(insp, table_name: str) -> dict[str, Any]:
            cols_db = insp.get_columns(table_name)
            cols = []
            for c in cols_db:
                cols.append(
                    {
                        "name": c["name"],
                        "type": str(c["type"]),
                        "nullable": bool(c.get("nullable", True)),
                        "default": c.get("default"),
                    }
                )
            pk = insp.get_pk_constraint(table_name).get("constrained_columns") or []
            fks = []
            for fk in insp.get_foreign_keys(table_name):
                opts = {}
                for k in ("ondelete", "onupdate"):
                    if k in fk:
                        opts[k] = fk.get(k)
                fks.append(
                    {
                        "name": fk.get("name"),
                        "constrained_columns": fk.get("constrained_columns") or [],
                        "referred_table": fk.get("referred_table"),
                        "referred_columns": fk.get("referred_columns") or [],
                        "options": opts,
                        "fk_classification": "RESOLVED_INTERNAL_FK"
                        if fk.get("referred_table")
                        else "UNRESOLVED_EXTERNAL_FK",
                    }
                )
            indexes = [
                {
                    "name": idx.get("name"),
                    "unique": bool(idx.get("unique", False)),
                    "columns": idx.get("column_names") or [],
                }
                for idx in insp.get_indexes(table_name)
            ]
            uniques = insp.get_unique_constraints(table_name)
            checks = insp.get_check_constraints(table_name)
            return {
                "table": table_name,
                "columns": sorted(cols, key=lambda x: x["name"]),
                "primary_key": pk,
                "foreign_keys": fks,
                "indexes": indexes,
                "unique_constraints": uniques,
                "check_constraints": checks,
            }

        stage("creating engine + inspector (direct DB connect)")
        engine = create_engine(db_url)
        insp = inspect(engine)

        tables = {
            tname: t
            for tname, t in PharmacyBase.metadata.tables.items()
            if tname.startswith("pharmacy_")
        }
        orm_names = sorted(tables.keys())
        db_names = set(insp.get_table_names())
        missing_in_db = [t for t in orm_names if t not in db_names]
        extra_pharmacy_in_db = sorted(
            [t for t in db_names if t.startswith("pharmacy_") and t not in tables]
        )

        stage(f"comparing {len(orm_names)} ORM pharmacy tables vs DB")
        results = []
        for tname in orm_names:
            orm = orm_snapshot_for_table(tables[tname])
            if tname not in db_names:
                results.append(
                    {
                        "table": tname,
                        "status": "MISSING_IN_DB",
                        "orm": orm,
                        "db": None,
                        "diffs": {"error": "missing"},
                    }
                )
                continue
            db = db_snapshot_for_table(insp, tname)
            orm_cols = {c["name"]: c for c in orm["columns"]}
            db_cols = {c["name"]: c for c in db["columns"]}
            missing_orm_in_db = sorted([k for k in orm_cols if k not in db_cols])
            db_only = sorted([k for k in db_cols if k not in orm_cols])
            type_mismatches = []
            null_mismatches = []
            default_mismatches = []
            for k in sorted(set(orm_cols) & set(db_cols)):
                oc, dc = orm_cols[k], db_cols[k]
                fam = oc["type_normalized"]["family"]
                dt = str(dc["type"]).lower()
                if fam == "string":
                    if "varchar" not in dt and "character varying" not in dt and "char(" not in dt:
                        type_mismatches.append(
                            {
                                "column": k,
                                "orm_family": fam,
                                "orm_len": oc["type_normalized"].get("length"),
                                "db_type": str(dc["type"]),
                            }
                        )
                elif fam == "text":
                    if "text" not in dt:
                        type_mismatches.append(
                            {"column": k, "orm_family": fam, "db_type": str(dc["type"])}
                        )
                elif fam == "integer":
                    if "integer" not in dt and dt != "int" and "serial" not in dt:
                        type_mismatches.append(
                            {"column": k, "orm_family": fam, "db_type": str(dc["type"])}
                        )
                elif fam == "boolean":
                    if "bool" not in dt:
                        type_mismatches.append(
                            {"column": k, "orm_family": fam, "db_type": str(dc["type"])}
                        )
                elif fam == "datetime":
                    if "timestamp" not in dt and "datetime" not in dt:
                        type_mismatches.append(
                            {"column": k, "orm_family": fam, "db_type": str(dc["type"])}
                        )
                elif fam == "numeric":
                    if "numeric" not in dt and "decimal" not in dt:
                        type_mismatches.append(
                            {"column": k, "orm_family": fam, "db_type": str(dc["type"])}
                        )
                elif fam == "json" and "json" not in dt and "jsonb" not in dt:
                    type_mismatches.append(
                        {"column": k, "orm_family": fam, "db_type": str(dc["type"])}
                    )
                if oc["nullable"] != dc["nullable"]:
                    null_mismatches.append(
                        {"column": k, "orm_nullable": oc["nullable"], "db_nullable": dc["nullable"]}
                    )
                oh = oc.get("server_default") or oc.get("default")
                dh = dc.get("default")
                if oh and dh is None:
                    default_mismatches.append(
                        {"column": k, "orm_has_default": True, "db_default": None}
                    )
            # FK classification summary
            orm_fk_unresolved = [
                f
                for f in orm["foreign_keys"]
                if f.get("fk_classification") in (FK_CLASS_UNRESOLVED_EXTERNAL, FK_CLASS_INVALID)
            ]
            db_fk_unresolved = [
                f
                for f in db["foreign_keys"]
                if f.get("fk_classification") == FK_CLASS_UNRESOLVED_EXTERNAL
            ]
            fk_mismatches = classify_fk_comparison_notes(
                orm["foreign_keys"], db["foreign_keys"], internal_table_names=set(tables.keys())
            )

            # Unique/check diffs (normalize)
            def _norm_u(u):
                if isinstance(u, dict):
                    return (
                        u.get("name"),
                        tuple(sorted(u.get("column_names") or u.get("columns") or [])),
                    )
                return (str(u),)

            def _norm_c(c):
                if isinstance(c, dict):
                    return (c.get("name"), str(c.get("sqltext") or c.get("expression") or ""))
                return (None, str(c))

            ou = {_norm_u(x) for x in (orm.get("unique_constraints") or [])}
            du = {_norm_u(x) for x in (db.get("unique_constraints") or [])}
            oc = {_norm_c(x) for x in (orm.get("check_constraints") or [])}
            dc = {_norm_c(x) for x in (db.get("check_constraints") or [])}
            unique_diff = ou != du
            check_diff = oc != dc
            pk_match = list(orm["primary_key"]) == list(db["primary_key"])
            status = "OK"
            if (
                missing_orm_in_db
                or db_only
                or type_mismatches
                or null_mismatches
                or default_mismatches
                or not pk_match
                or unique_diff
                or check_diff
                or orm_fk_unresolved
                or db_fk_unresolved
                or any(
                    k.get("kind") in ("MISSING_DATABASE_FK", "ORM_DATABASE_FK_MISMATCH")
                    for k in fk_mismatches
                )
            ):
                status = "DIFF"
            results.append(
                {
                    "table": tname,
                    "status": status,
                    "orm": orm,
                    "db": db,
                    "diffs": {
                        "missing_orm_columns_in_db": missing_orm_in_db,
                        "db_only_columns": db_only,
                        "type_mismatches": type_mismatches,
                        "nullability_mismatches": null_mismatches,
                        "default_mismatches": default_mismatches,
                        "pk_match": pk_match,
                        "fk_counts": {
                            "orm": len(orm["foreign_keys"]),
                            "db": len(db["foreign_keys"]),
                        },
                        "orm_fk_unresolved_count": len(orm_fk_unresolved),
                        "orm_fk_unresolved": orm_fk_unresolved,
                        "db_fk_unresolved_count": len(db_fk_unresolved),
                        "fk_classification_notes": fk_mismatches[:50],
                        "index_counts": {"orm": len(orm["indexes"]), "db": len(db["indexes"])},
                        "unique_constraint_diff": unique_diff,
                        "unique_orm_only": sorted([list(x) for x in (ou - du)], key=str),
                        "unique_db_only": sorted([list(x) for x in (du - ou)], key=str),
                        "check_constraint_diff": check_diff,
                        "check_orm_only": sorted([list(x) for x in (oc - dc)], key=str),
                        "check_db_only": sorted([list(x) for x in (dc - oc)], key=str),
                    },
                }
            )

        out = {
            "meta": {
                "repo": str(repo_dir),
                "head_commit": "2206654dc713ea2de8c564a3207dfe05fde23549",
                "branch": "integration/gula-unification-v1",
                "db_url": "postgresql://postgres:***@127.0.0.1:55434/gula_parity",
                "alembic_head_applied": "20261119_0003 (experimental working-tree migration baseline in disposable PG16 gula_dbdrift_pg16c)",
                "orm_table_count": len(orm_names),
                "db_pharmacy_table_count": len([t for t in db_names if t.startswith("pharmacy_")]),
                "missing_in_db": missing_in_db,
                "extra_pharmacy_in_db": extra_pharmacy_in_db,
            },
            "tables": results,
        }
        out_path = out_dir / "SCHEMA_PARITY_REPORT.json"
        out_path.write_text(json.dumps(out, indent=2, default=str), encoding="utf-8")
        csv_path = out_dir / "SCHEMA_PARITY_REPORT.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(
                [
                    "table",
                    "status",
                    "missing_orm_cols_in_db_count",
                    "db_only_cols_count",
                    "type_mismatch_count",
                    "null_mismatch_count",
                    "default_mismatch_count",
                    "pk_match",
                    "orm_fk_count",
                    "db_fk_count",
                ]
            )
            for r in results:
                d = r["diffs"]
                w.writerow(
                    [
                        r["table"],
                        r["status"],
                        len(d["missing_orm_columns_in_db"]),
                        len(d["db_only_columns"]),
                        len(d["type_mismatches"]),
                        len(d["nullability_mismatches"]),
                        len(d["default_mismatches"]),
                        d.get("pk_match"),
                        d["fk_counts"]["orm"],
                        d["fk_counts"]["db"],
                    ]
                )
        # Markdown summary
        md_path = out_dir / "SCHEMA_PARITY_REPORT.md"
        diffs = [r for r in results if r["status"] != "OK"]
        lines = [
            "# Pharmacy Schema Parity Report (DB-DRIFT-002/004)",
            "",
            f"- **Repo:** `{repo_dir}`",
            "- **Head:** `2206654dc713ea2de8c564a3207dfe05fde23549` (branch `integration/gula-unification-v1`)",
            "- **DB (disposable):** `127.0.0.1:55434/gula_parity` (container `gula_dbdrift_pg16c`, PG16), masked in JSON meta.",
            "- **Alembic (applied in this DB):** `20261119_0003` (experimental working-tree migration baseline; not claimed approved/committed/prod).",
            f"- **ORM pharmacy tables:** {len(orm_names)} | **DB pharmacy tables:** {len([t for t in db_names if t.startswith('pharmacy_')])}",
            f"- **Missing in DB (ORM-listed):** {missing_in_db or 'none'}",
            f"- **Extra pharmacy_* in DB (not in ORM):** {extra_pharmacy_in_db or 'none'}",
            "",
            "## Summary",
            "",
            f"- Tables compared: **{len(results)}**",
            f"- Tables with diffs: **{len(diffs)}**",
            f"- Tables OK: **{len(results) - len(diffs)}**",
            "",
            "## Notes (constraints)",
            "",
            "- This is a **structural** parity snapshot (columns/types/nullability/default presence signals, PK/FK/index/unique/check presence counts + details in JSON). It is **not** a data comparison.",
            "- No migrations/ORM/models were changed to produce this report.",
            "- If any category could not be compared, this report must state it (see meta/diffs).",
            "",
            "## Diff tables",
            "",
        ]
        if not diffs:
            lines.append("- None (all compared tables OK by current heuristic).")
        else:
            for r in diffs:
                d = r["diffs"]
                lines.append(f"### `{r['table']}` — {r['status']}")
                if r["status"] == "MISSING_IN_DB":
                    lines.append("- Table missing in DB.")
                    continue
                lines.append(
                    f"- Missing ORM columns in DB: {d.get('missing_orm_columns_in_db') or 'none'}"
                )
                lines.append(f"- DB-only columns: {d.get('db_only_columns') or 'none'}")
                lines.append(f"- Type mismatches: {len(d.get('type_mismatches') or [])}")
                lines.append(
                    f"- Nullability mismatches: {len(d.get('nullability_mismatches') or [])}"
                )
                lines.append(
                    f"- Default mismatches (ORM default/server_default present but DB default NULL in snapshot): {len(d.get('default_mismatches') or [])}"
                )
                lines.append(f"- PK match: {d.get('pk_match')}")
                lines.append("")
        md_path.write_text("\n".join(lines), encoding="utf-8")

        summary = {
            "wrote_json": str(out_path),
            "wrote_csv": str(csv_path),
            "wrote_md": str(md_path),
            "tables": len(results),
            "diff_tables": sum(1 for r in results if r["status"] == "DIFF"),
            "missing_in_db": missing_in_db,
            "extra_pharmacy_in_db": extra_pharmacy_in_db,
        }
        print(json.dumps(summary, indent=2), file=sys.stderr)  # noqa: T201
        stage("done")
        return 0
    except SystemExit:
        raise
    except Exception:
        print("[parity] FATAL traceback:", file=sys.stderr, flush=True)  # noqa: T201
        traceback.print_exc(file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
