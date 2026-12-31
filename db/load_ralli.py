"""Nap nhat ky Ralli vao fact_call - buoc (6) cua Ngay 2. Chi doc file.

QUY TAC AP DUNG
---------------
Quy tac 5  Truong thieu nap NULL, KHONG nap 0. `cached_tokens` vang mat o
           6.871/7.924 dong (dinh dang 1). Nap 0 roi lay trung binh la sai 7,5 lan.
           CHU Y phan biet: dinh dang 2 va 3 CO truong nay va gia tri 0 la SO 0
           THAT. Chi dong nao KHONG CO truong moi thanh NULL.
Quy tac 6  Dung `total_tokens`, khong tu cong prompt + completion. Lech 162.

MUI GIO
-------
`timestamp` khong co nhan mui gio. Da chung minh la UTC (M2, docs/mui-gio-2026-08-08.md)
nen `tz_confirmed = TRUE` va `ts_local = ts_raw + 7h`.
Cot `ts_raw` van chep NGUYEN de sau nay con kiem lai duoc.

NGHIEM THU
----------
    SELECT COUNT(*), SUM(total_tokens) FROM fact_call;             -- 7924 | 44692501
    SELECT COUNT(*) FROM fact_call WHERE cached_tokens IS NULL;    -- 6871
    SELECT record_format, COUNT(*) FROM fact_call GROUP BY 1;  -- 1:6871 2:542 3:511
"""

from __future__ import annotations

import argparse
import collections
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import connect  # noqa: E402
import history  # noqa: E402
import logs  # noqa: E402

log = logs.get_logger("load_ralli")

ROOT = Path(__file__).resolve().parents[1]


def _latest_ralli() -> Path:
    """Dot keo Ralli moi nhat. Nguon cu data/ctda/ la ban cao tay 05/08."""
    parent_dir = ROOT / "data" / "raw_web" / "ralli"
    remaining = sorted(p for p in parent_dir.glob("*") if p.is_dir())
    if not remaining:
        raise SystemExit(f"no pull batch in {parent_dir}."
                         f" Run scripts/pull_web_apps.py first.")
    return remaining[-1]


RALLI_DIR = _latest_ralli()
LOG_FILE = RALLI_DIR / "db-token_usage-raw.json"
# Stats ca nam do CHINH APP tong hop - doc lap voi bang tho. Dung lam doi chung
# cho so luot khong quy duoc ve don vi.
YEAR_STATS = RALLI_DIR / "token-usage-year.json"

RALLI = 8
RECORD_FORMATS = {8: 1, 14: 2, 16: 3}          # so truong -> ma dinh dang

# KHONG ghim so mong doi nua (truoc: 7924 / 44.692.501 / 6871 / {1:6871,2:542,3:511}
# / 7660). Ca nam so deu dung cho dot du lieu 05/08 va lam script DUNG ngay khi
# co ban ghi moi - tuc chan dung viec chung phai bao ve. Nay:
#   - bon so dau  SUY TU CHINH BANG THO, bat duoc dong roi rot khi nap
#   - so cuoi     lay tu YEAR_STATS, van la doi chung DOC LAP nhu y ban dau


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter,
                                allow_abbrev=False)
    p.add_argument("--db", default=connect.DEFAULT_DSN)
    p.add_argument("--file", type=Path, default=LOG_FILE,
                   help="token_usage JSON to load. A database dump has no app statistics next to"
                        " it, so the unit cross-check then needs --allow-unit-mismatch")
    # Danh ba to chuc chi cap nhat qua load_org.py, ma load_org bi chan khi da co
    # Gateway connection (gateway_registry.guard_legacy). Danh ba cu thi so luot
    # khong gan duoc don vi lech voi app. Co nay chi ha DUNG phep doi chieu do
    # xuong canh bao; so dong, token, cached va dinh dang van phai khop.
    p.add_argument("--allow-unit-mismatch", action="store_true",
                   help="Load even if the unresolvable-unit count differs from the app's own count")
    p.add_argument("--accept-removed", action="store_true",
                   help="Replace a day even when the file dropped calls of it")
    args = p.parse_args()

    cn, dc = connect.open_db(args.db)
    cur = cn.cursor()

    models = connect.model_lookup(cn)
    unit_of = dict(connect.query(
        cn, f"SELECT user_id, unit_id FROM dim_user WHERE agent_id = {dc}", (RALLI,)))
    # user_id cua Ralli -> account_id. Nhat ky ghi user_id theo hai dang khoa
    # khac nhau cho cung mot nguoi; ca hai dang deu tro ve MOT account_id.
    account_of = dict(connect.query(
        cn, f"SELECT user_id, account_id FROM dim_user WHERE agent_id = {dc}", (RALLI,)))
    unattributed_account = connect.query_one(
        cn, f"SELECT account_id FROM account WHERE username = {dc}",
        (f"__unattributed_{RALLI}__",))[0]
    unattributed_unit = f"__unattributed_{RALLI}__"

    calls = json.loads(args.file.read_text(encoding="utf-8-sig"))
    # App Ralli co du lieu DEMO sinh san nam chung bang voi so that (24/12/2026:
    # 196.045/208.602 dong, nhan 'bct_2026_demo'). Dong demo co dung 16 truong nhu
    # dinh dang 3, nen phep dem truong KHONG bat duoc - phai loai theo nhan.
    n_all = len(calls)
    calls = [c for c in calls if "demo_seed_tag" not in c]
    if n_all != len(calls):
        log.warning("  skipped %d demo rows (demo_seed_tag), %d real rows left",
                    n_all - len(calls), len(calls))

    records: list[tuple] = []
    missing_model: collections.Counter = collections.Counter()
    unknown_format: collections.Counter = collections.Counter()
    for c in calls:
        fmt = RECORD_FORMATS.get(len(c))
        if fmt is None:
            unknown_format[len(c)] += 1
            continue

        mid = models.get(("app", c["model"]))
        if mid is None:
            missing_model[c["model"]] += 1

        raw_ts = datetime.fromisoformat(c["timestamp"])
        uid = c.get("user_id")

        records.append((
            c["_id"], RALLI,
            raw_ts.isoformat(sep=" "),
            True,
            (raw_ts + timedelta(hours=7)).isoformat(sep=" "),
            uid,
            account_of.get(uid, unattributed_account),
            unit_of.get(uid, unattributed_unit),
            mid,
            c.get("function"),
            c.get("prompt_tokens"),
            c.get("completion_tokens"),
            c["total_tokens"],
            # QUY TAC 5: vang mat -> NULL. Co mat va bang 0 -> giu nguyen 0.
            c["cached_tokens"] if "cached_tokens" in c else None,
            fmt,
        ))

    if unknown_format or missing_model:
        raise SystemExit(
            "the data has an unknown shape - stopping, nothing loaded:\n"
            f"  unknown field count: {dict(unknown_format)}\n"
            f"  model not yet known: {dict(missing_model)}")

    # Chi xoa va dem phan cua Ralli. fact_call con chua nguon 'gateway' (do
    # load_gateway.py nap); DELETE khong loc truoc day xoa sach ca phan do, va chay
    # le file nay se lam mat so Gateway cho toi khi nap lai toan bo so LiteLLM.
    own = f"source = 'app' AND agent_id = {RALLI}"
    blocks = history.replace_blocks(
        cn, "fact_call",
        ["call_id", "agent_id", "ts_raw", "tz_confirmed", "ts_local", "user_id",
         "account_id", "unit_id", "model_id", "function_code", "prompt_tokens",
         "completion_tokens", "total_tokens", "cached_tokens", "record_format"],
        records, block=["day"], identity=["call_id"], scope=own,
        block_sql={"day": "substr(ts_local::text, 1, 10)", "day:from": "ts_local"},
        accept_removed=args.accept_removed)
    # From here on the checks look only at the days that this file replaced.
    own += " AND substr(ts_local::text, 1, 10) IN (%s)" % ",".join(
        f"'{d}'" for (d,) in sorted(blocks))

    n, tok = connect.query_one(cn, f"SELECT COUNT(*), SUM(total_tokens) FROM fact_call WHERE {own}")
    missing_cached = connect.query_one(
        cn, f"SELECT COUNT(*) FROM fact_call WHERE {own} AND cached_tokens IS NULL")[0]
    by_format = dict(connect.query(cn, f"SELECT record_format, COUNT(*) FROM fact_call"
                                    f" WHERE {own} GROUP BY 1 ORDER BY 1"))
    unattributed_calls = connect.query_one(
        cn, f"SELECT COUNT(*) FROM fact_call WHERE {own} AND unit_id = {dc}",
        (unattributed_unit,))[0]

    log.info("  %d rows | %s tokens | record format %s", n, f"{tok:,}", by_format)
    log.info("  cached_tokens NULL %d | not resolvable to a unit %d",
             missing_cached, unattributed_calls)

    # ── so mong doi suy tu chinh bang tho ──
    src_rows = len(records)
    src_tokens = sum(c["total_tokens"] for c in calls if RECORD_FORMATS.get(len(c)))
    src_missing_cached = sum(1 for c in calls
                      if RECORD_FORMATS.get(len(c)) and "cached_tokens" not in c)
    src_by_format = collections.Counter(RECORD_FORMATS[len(c)] for c in calls if RECORD_FORMATS.get(len(c)))

    # ── so doi chung DOC LAP: app tu tong hop ra muc 'Khong xac dinh' ──
    # Ta phai ra dung con so do. Lech nghia la khau gan don vi sai - xem chu
    # thich o load_org.py.
    unattributed_app = None
    year_stats = args.file.with_name(YEAR_STATS.name)
    by_unit = (json.loads(year_stats.read_text(encoding="utf-8-sig")).get("by_unit", [])
               if year_stats.exists() else [])
    for u in by_unit:
        if str(u.get("unit_name", "")).strip().lower() in ("không xác định", "khong xac dinh"):  # vi-ok: the app's own label
            unattributed_app = u.get("calls")

    errors = []
    if n != src_rows:
        errors.append(f"row count {n} != {src_rows} counted from the raw table")
    if tok != src_tokens:
        errors.append(f"tokens {tok} != {src_tokens} in the raw table")
    if missing_cached != src_missing_cached:
        errors.append(f"cached NULL {missing_cached} != {src_missing_cached} records missing the field")
    if by_format != dict(src_by_format):
        errors.append(f"record format {by_format} != {dict(src_by_format)} counted from the raw table")
    if unattributed_app is None and args.allow_unit_mismatch and not year_stats.exists():
        log.warning("  no %s next to the source - unit cross-check skipped", year_stats.name)
    elif unattributed_app is None:
        errors.append(f"could not find the 'Khong xac dinh' entry in {YEAR_STATS.name}"  # vi-ok: the app's own label
                   f" - the independent cross-check is gone, refusing to load blind")
    elif unattributed_calls != unattributed_app:
        msg = f"unresolvable {unattributed_calls} != {unattributed_app} (the app's own independent count)"
        if args.allow_unit_mismatch:
            log.warning("  %s - loading anyway (--allow-unit-mismatch)", msg)
        else:
            errors.append(msg)
    if errors:
        cn.rollback()
        raise SystemExit("ACCEPTANCE FAILED - rolled back:\n  "
                         + "\n  ".join(errors))
    cn.commit()
    log.info("  acceptance passed")


if __name__ == "__main__":
    main()
