"""Load data without losing history. Change merge-monitoring-history-instead-of-truncating.

Two rules, one per kind of source:
  Monitoring     Google truncates old days -> merge per measurement, keep the larger value.
  Complete files (billing, TLA, Ralli) -> replace only the blocks the file has, and stop
                 when a row already stored is missing from its block.
"""
from __future__ import annotations

import collections
import hashlib
import json

import connect

# The raw columns that identify one measurement. Fixed on purpose: a column that a later
# pull adds must not change the key of rows already stored.
KEY_COLUMNS = ("metric_type", "gcp_project_id", "ts_utc", "model", "method",
               "response_code", "thinking_enabled", "output_modality", "limit_name",
               "res_service", "res_location", "res_method", "res_credential_id",
               "aligner", "metric_labels_json", "resource_labels_json")


def series_key(row: dict) -> str:
    parts = []
    for column in KEY_COLUMNS:
        value = row.get(column) or ""
        if column.endswith("_json") and value:
            value = json.dumps(json.loads(value), sort_keys=True)
        parts.append(value)
    return hashlib.sha256(json.dumps(parts).encode("utf-8")).hexdigest()


def _listing(items) -> str:
    items = sorted(items, key=str)
    more = f"\n  ... and {len(items) - 10} more" if len(items) > 10 else ""
    return "\n".join(f"  {i}" for i in items[:10]) + more


def merge_monitoring(cn, columns: list[str], rows: dict, log) -> None:
    """Upsert `rows` (series_key -> tuple in `columns` order) into fact_monitoring. No commit."""
    if not rows:
        raise SystemExit("the monitoring files hold no rows - nothing written")
    at = {name: columns.index(name) for name in ("project", "ts_local")}
    new = collections.Counter((r[at["project"]], str(r[at["ts_local"]])[:10])
                              for r in rows.values())

    def per_day(where: str) -> dict:
        return {(p, str(d)): n for p, d, n in connect.query(
            cn, "SELECT project, ts_local::date, COUNT(*) FROM fact_monitoring"
                f" WHERE {where} GROUP BY 1, 2")}

    old = per_day("TRUE")
    # Rows loaded before series_key existed cannot be matched one to one, so they are
    # replaced - only when the files cover every (project, day) they hold.
    legacy = per_day("series_key IS NULL")
    uncovered = [f"{p} {d}: database {n}, files {new.get((p, d), 0)}"
                 for (p, d), n in legacy.items() if new.get((p, d), 0) < n]
    if uncovered:
        raise SystemExit("first load after the upgrade needs the full merged pull; these"
                         " (project, day) have fewer rows in the files. Nothing written:\n"
                         + _listing(uncovered))
    with cn.cursor() as cur:
        cur.execute("DELETE FROM fact_monitoring WHERE series_key IS NULL")

    fewer = [f"{p} {d}: database {old[p, d]}, files {n}"
             for (p, d), n in new.items() if n < old.get((p, d), 0)]
    if fewer:
        log.warning("  files hold fewer rows than the database (kept the database rows):\n%s",
                    _listing(fewer))
    absent = {p for p, _ in old} - {p for p, _ in new}
    if absent:
        log.warning("  projects missing from the files (kept): %s", ", ".join(sorted(absent)))

    connect.insert_many(
        cn, "%s", "fact_monitoring", [*columns, "series_key"],
        [(*r, key) for key, r in rows.items()],
        on_conflict="ON CONFLICT (series_key) DO UPDATE SET"
                    " value = GREATEST(fact_monitoring.value, EXCLUDED.value)")

    now = per_day("TRUE")
    grew = [f"{p} {d}: {old[p, d]} -> {n}" for (p, d), n in now.items()
            if (p, d) in old and n > old[p, d] * 1.2]
    if grew:
        log.warning("  more than 20%% new rows on days already stored - check that Google did"
                    " not rename a label:\n%s", _listing(grew))


def replace_blocks(cn, table: str, columns: list[str], rows: list[tuple], block: list[str],
                   identity: list[str], scope: str = "TRUE", block_sql: dict | None = None,
                   accept_removed: bool = False) -> set:
    """Replace in `table` only the blocks that `rows` has. Returns those blocks. No commit.

    block / identity are column names. block_sql gives the SQL expression for a block
    column that is not stored as such (and then block_of reads it from `rows`).
    A stored row of a replaced block that the file no longer has stops the load.
    """
    if not rows:
        raise SystemExit(f"the source holds no rows for {table} - nothing written")
    block_sql = block_sql or {}
    exprs = [f"({block_sql.get(c, c)})::text" for c in block]
    index = {c: i for i, c in enumerate(columns)}

    def new_value(row, column):
        value = str(row[index[block_sql[column + ':from']]])[:10] if column + ':from' in block_sql \
            else row[index[column]]
        return str(value)

    new_blocks = {tuple(new_value(r, c) for c in block) for r in rows}
    new_keys = {(tuple(new_value(r, c) for c in block),
                 tuple(str(r[index[c]]) for c in identity)) for r in rows}

    stored = connect.query(
        cn, f"SELECT {', '.join(exprs + [f'({c})::text' for c in identity])}"
            f" FROM {table} WHERE {scope}")
    old_keys = set()
    for r in stored:
        key = tuple(str(v) for v in r)
        if key[:len(block)] in new_blocks:
            old_keys.add((key[:len(block)], key[len(block):]))
    removed = old_keys - new_keys
    if removed and not accept_removed:
        raise SystemExit(
            f"{table}: {len(removed)} stored rows are missing from the new file"
            f" (block {', '.join(block)} | row {', '.join(identity)}). Nothing written."
            f" Download the file again, or pass --accept-removed if the source really"
            f" dropped them:\n" + _listing(f"{b} | {k}" for b, k in removed))

    from psycopg2.extras import execute_values
    with cn.cursor() as cur:
        execute_values(cur, f"DELETE FROM {table} WHERE {scope} AND ({', '.join(exprs)})"
                            f" IN (VALUES %s)", sorted(new_blocks), page_size=10000)
    connect.insert_many(cn, "%s", table, columns, rows)
    return new_blocks


def snapshot(cn) -> dict:
    """source -> (first day, last day, rows). Missing tables count as empty."""
    sources = {
        "billing": ("fact_billing_daily", "day", "TRUE"),
        "tla contract": ("fact_app_daily", "day", "TRUE"),
        "monitoring": ("fact_monitoring", "ts_local::date", "TRUE"),
        "ralli log": ("fact_call", "ts_local::date", "source = 'app'"),
        "gateway": ("fact_call", "ts_local::date", "source = 'gateway'"),
        "latency": ("fact_latency_daily", "day", "source = 'monitoring'"),
    }
    out = {}
    for name, (table, day, where) in sources.items():
        if connect.query_one(cn, "SELECT to_regclass(%s)", (f"public.{table}",))[0] is None:
            continue
        lo, hi, n = connect.query_one(
            cn, f"SELECT MIN({day}), MAX({day}), COUNT(*) FROM {table} WHERE {where}")
        out[name] = (str(lo) if lo else None, str(hi) if hi else None, n)
    return out


def shrunk(before: dict, after: dict) -> list[str]:
    errors = []
    for name, (lo, hi, n) in before.items():
        if not n:
            continue
        lo2, hi2, n2 = after.get(name, (None, None, 0))
        if n2 < n or not n2 or lo2 > lo or hi2 < hi:
            errors.append(f"{name}: {lo}..{hi} {n} rows -> {lo2}..{hi2} {n2} rows")
    return errors
