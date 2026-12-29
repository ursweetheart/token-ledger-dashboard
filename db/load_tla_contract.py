"""Nap so lieu su dung TLA Hop Dong vao fact_app_daily. Chi doc file.

Nguon: data/raw_web/tla-hd/<ngay>/usage-day-user-model.json
       do scripts/pull_tla_contract_usage.py sinh ra.

VI SAO KHONG VAO fact_call
--------------------------
fact_call la TUNG LUOT GOI. Du lieu cua TLA HD la so DA TONG HOP theo
(ngay x nguoi x model) - app khong phoi log tho. Nhet no vao fact_call thi phai
bia ra 2.834 luot gia voi moc thoi gian gia. Bang rieng noi dung su that: day la
so da gop san, va gop den muc nao.

QUY TAC AP DUNG
---------------
Quy tac 5  Truong thieu nap NULL, KHONG nap 0.
Quy tac 6  Dung `total_tokens` cua API, khong tu cong prompt + completion.

BA CACH MAP, THEO THU TU
------------------------
1. user_id (UUID cua app) -> dim_user.user_id       <- duong chinh
2. username                -> account.username       <- cho ban ghi khong co UUID
3. khong khop              -> tai khoan 'unattributed' cua agent, VA DEM LAI

Buoc 3 khong duoc im lang. Neu no lon dan qua thoi gian nghia la danh ba va so
lieu su dung dang troi ra xa nhau, va do la thu can biet som.

TEN MODEL KHONG UNG VOI MODEL NAO
---------------------------------
API tra ve 'none' cho vai luot khong ghi duoc model (2 luot, 0 token - trung voi
`legacy_calls: 2` trong khoi costs). Day KHONG phai model. No nam trong
NOT_A_MODEL duoi day, tuc bo mot cach CO GHI CHEP: so luot bi bo duoc in ra
moi lan chay. Ten la khong nam trong danh sach do thi khau nap DUNG HAN - dung
tinh than cua dim_model_alias, hong on ao chu khong tra ve rong.

KEY JSON TIENG VIET (`tu_ngay`, `den_ngay`, `keo_luc`, `tong_luot`) LA TEN DU LIEU
TREN DIA: cac file da keo ve deu mang chung. Doi ten o day thi file cu doc khong ra.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import connect  # noqa: E402
import history  # noqa: E402
import logs  # noqa: E402

log = logs.get_logger("load_tla_contract")

ROOT = Path(__file__).resolve().parents[1]
TLA_CONTRACT = 5
SRC_FILE = "usage-day-user-model.json"

# Ten API tra ve nhung KHONG phai model. Bo, nhung bo co ghi chep.
NOT_A_MODEL = {
    "none": "the app could not record a model for this call (matches legacy_calls)",
}

COLUMNS = ["row_id", "day", "agent_id", "account_id", "model_id", "raw_model",
           "calls", "total_tokens", "prompt_tokens", "completion_tokens"]


def _latest(parent: Path, filename: str) -> Path:
    """Dot keo moi nhat CO file can. Xem ghi chu cung ten trong load_org.py."""
    remaining = sorted((p for p in parent.glob("*") if p.is_dir()), reverse=True)
    for p in remaining:
        if (p / filename).exists():
            return p
    raise SystemExit(
        f"no batch in {parent} contains {filename}."
        f" Run scripts/pull_tla_contract_usage.py first.")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter,
                                allow_abbrev=False)
    p.add_argument("--db", default=connect.DEFAULT_DSN)
    p.add_argument("--accept-removed", action="store_true",
                   help="Replace a day even when the file dropped rows of it")
    args = p.parse_args()

    folder = _latest(ROOT / "data" / "raw_web" / "tla-hd", SRC_FILE)
    payload = json.loads((folder / SRC_FILE).read_text(encoding="utf-8"))
    rows = payload["rows"]
    log.info("  source: %s/%s (%s -> %s, pulled at %s)", folder.name, SRC_FILE,
             payload["tu_ngay"], payload["den_ngay"], payload["keo_luc"])

    cn, ph = connect.open_db(args.db)

    # ── ba bang tra cuu ───────────────────────────────────────────────
    by_uid = dict(connect.query(
        cn, f"SELECT user_id, account_id FROM dim_user WHERE agent_id = {ph}",
        (TLA_CONTRACT,)))
    by_name = {(u or "").strip().lower(): a for u, a in connect.query(
        cn, "SELECT username, account_id FROM account")}
    model_of = dict(connect.query(
        cn, "SELECT raw_name, model_id FROM dim_model_alias WHERE source = 'app'"))
    unmapped = connect.query_one(
        cn, f"SELECT account_id FROM account WHERE username = {ph}",
        (f"__unattributed_{TLA_CONTRACT}__",))[0]

    # ── kiem TEN MODEL truoc khi nap dong nao ────────────────────────
    # `model` = None nghia la app khong noi model - da biet va chap nhan duoc,
    # khac han voi mot TEN LA chua ai thay bao gio. Chi ten la moi dung khau nap.
    unknown_models = sorted({r["model"] for r in rows
                 if r.get("model")
                 and r["model"] not in model_of
                 and r["model"] not in NOT_A_MODEL})
    if unknown_models:
        raise SystemExit(
            f"Unknown model name, not in dim_model_alias (source='app'): {unknown_models}\n"
            f"  Add it to db/gen_catalog.py if it is a real model,\n"
            f"  or to NOT_A_MODEL in this file if it is not.")

    # ── dung dong ────────────────────────────────────────────────────
    # Sap xep TRUOC roi danh so: row_id phai giong nhau giua SQLite va Postgres,
    # nen khong duoc phu thuoc thu tu doc file.
    rows = sorted(rows, key=lambda r: (r["day"], (r.get("username") or "").lower(),
                                       r.get("model") or ""))
    # Nhieu nguoi khong map duoc cung roi vao tai khoan 'unattributed', nen hai
    # dong khac nguoi trong file co the trung (ngay, tai khoan, model) sau khi map.
    # Do 28/10/2026: 5 tai khoan law-*rollout-* cung goi gemini-2.5-pro ngay 14/10.
    # Cong gop cac dong do thay vi nap trung; tong luot va token van khop file.
    merged_into: dict[tuple, int] = {}
    out_rows, unmappable, skipped = [], {}, {}
    for r in rows:
        name = (r.get("username") or "").strip()
        acc = by_uid.get(r.get("user_id")) or by_name.get(name.lower())
        if acc is None:
            acc = unmapped
            unmappable[name or "(no name)"] = \
                unmappable.get(name or "(no name)", 0) + (r["calls"] or 0)

        raw = r.get("model")
        if raw in NOT_A_MODEL:
            skipped[raw] = skipped.get(raw, 0) + (r["calls"] or 0)
            mid = None
        else:
            mid = model_of.get(raw)          # None khi app khong noi model

        key = (r["day"], acc, raw)
        if key in merged_into:
            j = merged_into[key]
            old = out_rows[j]
            # QUY TAC 5: NULL + NULL van la NULL, khong thanh 0.
            add = lambda a, b: None if a is None and b is None else (a or 0) + (b or 0)
            out_rows[j] = old[:6] + (add(old[6], r["calls"]), add(old[7], r["total_tokens"]),
                                     add(old[8], r.get("prompt_tokens")),
                                     add(old[9], r.get("completion_tokens")))
            continue
        merged_into[key] = len(out_rows)
        out_rows.append((len(out_rows) + 1, r["day"], TLA_CONTRACT, acc, mid, raw,
                   r["calls"], r["total_tokens"], r.get("prompt_tokens"),
                   r.get("completion_tokens")))
    merged = len(rows) - len(out_rows)
    if merged:
        log.info("  merged %d file rows that share (day, account, model) after mapping"
                 " unresolvable people to the unattributed account", merged)

    # row_id is only a serial number: continue after the rows of the days that stay.
    days = {r["day"] for r in rows}
    base = max((i for i, d in connect.query(cn, "SELECT row_id, day::text FROM fact_app_daily")
                if d not in days), default=0)
    out_rows = [(base + r[0], *r[1:]) for r in out_rows]
    history.replace_blocks(cn, "fact_app_daily", COLUMNS, out_rows, block=["day"],
                           identity=["account_id", "raw_model"],
                           accept_removed=args.accept_removed)

    # ── NGHIEM THU ───────────────────────────────────────────────────
    # Doi chieu voi CHINH FILE NGUON o moi lan chay, khong ghim so cung.
    errors = []
    want_calls = sum(r["calls"] or 0 for r in rows)
    want_tokens = sum(r["total_tokens"] or 0 for r in rows)
    loaded = [(c, t) for d, c, t in connect.query(
        cn, "SELECT day::text, calls, total_tokens FROM fact_app_daily") if d in days]
    actual = (len(loaded), sum(c for c, _ in loaded), sum(t for _, t in loaded))
    if actual[0] != len(out_rows):
        errors.append(f"loaded {actual[0]} rows != {len(rows)} rows in the file"
                      f" minus {merged} merged")
    if int(actual[1] or 0) != want_calls:
        errors.append(f"calls {actual[1]} != {want_calls} in the file")
    if int(actual[2] or 0) != want_tokens:
        errors.append(f"tokens {actual[2]} != {want_tokens} in the file")
    file_total = payload["tong_luot"]  # vi-ok: on-disk JSON key
    if want_calls != file_total:
        errors.append(f"the file contradicts itself: summing rows gives {want_calls}"
                   f" != its own total of {file_total}")

    # Khoa tu nhien phai duy nhat, du khoa chinh la so thu tu. Trung o day nghia
    # la mot nguoi co hai dong cung ngay cung model - tuc da gop hut o khau keo.
    dupes = connect.query_one(cn, """
        SELECT COUNT(*) FROM (
            SELECT day, account_id, raw_model, COUNT(*) AS n
            FROM fact_app_daily GROUP BY day, account_id, raw_model
            HAVING COUNT(*) > 1) t""")[0]
    if dupes:
        errors.append(f"{dupes} duplicated (day, account, model) tuples - the pull is broken")

    log.info("  fact_app_daily: %d rows, %s calls, %s tokens",
             actual[0], f"{int(actual[1] or 0):,}", f"{int(actual[2] or 0):,}")
    if skipped:
        for name, calls in sorted(skipped.items()):
            log.info("  DROPPED (%d calls): model %r - %s", calls, name, NOT_A_MODEL[name])
    missing_model = connect.query_one(
        cn, "SELECT COUNT(*), SUM(calls) FROM fact_app_daily WHERE model_id IS NULL")
    if missing_model[0]:
        log.warning("  %d rows have no model_id (%d calls) - they do not reach"
                    " fact_usage_daily", missing_model[0], int(missing_model[1] or 0))
    if unmappable:
        total = sum(unmappable.values())
        log.warning("  %d people not resolvable to an account (%d calls): %s",
                    len(unmappable), total, sorted(unmappable))

    if errors:
        cn.rollback()
        raise SystemExit("ACCEPTANCE FAILED - rolled back:\n  "
                         + "\n  ".join(errors))
    cn.commit()
    log.info("  acceptance passed")


if __name__ == "__main__":
    main()
