"""Loading data must not lose history. Opt-in: CONNECTION_TEST_DSN, disposable PostgreSQL only.

Each test is one data case of change merge-monitoring-history-instead-of-truncating.
"""
import csv
import json
import os
import sys
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "db"))

SERVICE_AI = "generativelanguage.googleapis.com"


@pytest.fixture
def db():
    dsn = os.environ.get("CONNECTION_TEST_DSN", "")
    if not dsn:
        pytest.skip("Disposable fixture DSN required")
    parsed = urlsplit(dsn)
    assert parsed.hostname == "127.0.0.1" and parsed.port == 55439 and parsed.path == "/connection_ledger_test"
    import psycopg2
    import connect
    name = "history_test_" + uuid.uuid4().hex[:10]
    admin = psycopg2.connect(dsn)
    admin.autocommit = True
    with admin.cursor() as c:
        c.execute(f'CREATE DATABASE "{name}"')
    target = dsn.rsplit("/", 1)[0] + "/" + name
    cn = None
    try:
        cn, _ = connect.rebuild(target)
        cn.autocommit = False
        yield target, cn
    finally:
        if cn:
            cn.close()
        with admin.cursor() as c:
            c.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        admin.close()


def one(cn, sql, params=()):
    import connect
    cn.rollback()
    return connect.query(cn, sql, params)


@pytest.fixture
def monitoring(db, tmp_path, monkeypatch):
    """load(rows) runs the real loader on a CSV; state() returns {(project, day, method): value}."""
    dsn, cn = db
    import history
    import load_monitoring
    projects = [p for (p,) in one(cn, "SELECT gcp_project_id FROM dim_agent ORDER BY agent_id LIMIT 2")]
    metric = one(cn, "SELECT raw_name, label FROM dim_metric_alias WHERE source='monitoring'"
                     " AND measures <> 'quota_limit' ORDER BY raw_name LIMIT 1")[0]

    def row(day, value, method="a", project=0, labels="{}", service=SERVICE_AI):
        base = dict.fromkeys([*history.KEY_COLUMNS, "metric_alias", "ts_ict", "value", "unit"], "")
        base.update(metric_type=metric[0], metric_alias=metric[1], gcp_project_id=projects[project],
                    ts_utc=f"{day} 01:00:00", ts_ict=f"{day} 08:00:00", res_service=service,
                    res_method=method, method=method, value=str(value), metric_labels_json=labels)
        return base

    def drive(day="2026-01-01"):
        # The loader requires at least one non-AI row (monitoring_ai must be smaller than the table).
        return row(day, 1, method="drive", service="drive.googleapis.com")

    def load(rows):
        folder = tmp_path / uuid.uuid4().hex
        folder.mkdir()
        with open(folder / "pull.csv", "w", newline="", encoding="utf-8") as h:
            writer = csv.DictWriter(h, fieldnames=list(row("2026-01-01", 0)))
            writer.writeheader()
            writer.writerows(rows)
        monkeypatch.setattr(sys, "argv", ["load_monitoring", "--db", dsn, "--dir", str(folder)])
        load_monitoring.main()

    def state():
        return {(projects.index(p), str(d), m): v for p, d, m, v in one(
            cn, "SELECT project, ts_local::date, method, SUM(value) FROM fact_monitoring"
                " WHERE method <> 'drive' GROUP BY 1, 2, 3")}

    return load, row, drive, state


def days(row, *numbers, value=5):
    return [row(f"2026-06-{n:02d}", value) for n in numbers]


def keys(*numbers, value=5):
    return {(0, f"2026-06-{n:02d}", "a"): value for n in numbers}


@pytest.mark.parametrize("first, second, expected", [
    ([1, 2, 3], [3], [1, 2, 3]),          # new file lacks the old days
    ([1, 2, 3], [1, 2], [1, 2, 3]),       # stale file lacks the new days
    ([1, 2], [2, 3], [1, 2, 3]),          # append with an overlap
], ids=["missing-old-days", "missing-new-days", "append"])
def test_day_ranges(monitoring, first, second, expected):
    load, row, drive, state = monitoring
    load([drive(), *days(row, *first)])
    load([drive(), *days(row, *second)])
    assert state() == keys(*expected)


def test_truncated_edge_day_keeps_the_fuller_data_and_warns(monitoring, caplog):
    load, row, drive, state = monitoring
    load([drive(), row("2026-06-11", 4406), row("2026-06-11", 7, "b")])
    load([drive(), row("2026-06-11", 944)])
    assert state() == {(0, "2026-06-11", "a"): 4406, (0, "2026-06-11", "b"): 7}


def test_fuller_old_day_merges_per_measurement(monitoring):
    load, row, drive, state = monitoring
    load([drive(), row("2026-06-01", 5, "a"), row("2026-06-01", 3, "b")])
    load([drive(), row("2026-06-01", 7, "a"), row("2026-06-01", 1, "b"), row("2026-06-01", 4, "c")])
    assert state() == {(0, "2026-06-01", "a"): 7, (0, "2026-06-01", "b"): 3, (0, "2026-06-01", "c"): 4}


def test_loading_twice_changes_nothing(monitoring):
    load, row, drive, state = monitoring
    rows = [drive(), *days(row, 1, 2)]
    load(rows)
    load(rows)
    assert state() == keys(1, 2)


def test_rows_that_differ_only_in_an_unstored_label_are_both_kept(monitoring):
    load, row, drive, state = monitoring
    load([drive(), row("2026-06-01", 2, labels='{"k":"x"}'), row("2026-06-01", 3, labels='{"k":"y"}')])
    assert state() == keys(1, value=5)


def test_a_project_missing_from_the_file_stays(monitoring):
    load, row, drive, state = monitoring
    load([drive(), row("2026-06-01", 5), row("2026-06-01", 8, project=1)])
    load([drive(), row("2026-06-01", 5)])
    assert state() == {(0, "2026-06-01", "a"): 5, (1, "2026-06-01", "a"): 8}


@pytest.mark.parametrize("bad", ["empty", "broken"])
def test_an_empty_or_broken_file_writes_nothing(monitoring, bad):
    load, row, drive, state = monitoring
    load([drive(), *days(row, 1)])
    broken = row("2026-06-02", 5)
    broken["value"] = "not-a-number"
    with pytest.raises((SystemExit, ValueError)):
        load([] if bad == "empty" else [drive(), row("2026-06-03", 5), broken])
    assert state() == keys(1)


@pytest.mark.parametrize("covered", [True, False], ids=["full-file", "file-lacks-a-day"])
def test_first_load_over_rows_without_a_key(db, monitoring, covered):
    _, cn = db
    load, row, drive, state = monitoring
    load([drive(), *days(row, 1, 2)])
    with cn.cursor() as c:
        c.execute("UPDATE fact_monitoring SET series_key = NULL")
    cn.commit()
    if covered:
        load([drive(), *days(row, 1, 2, 3)])
        assert state() == keys(1, 2, 3)
    else:
        with pytest.raises(SystemExit, match="2026-06-02|2026-06-01"):
            load([drive(), *days(row, 2)])
        assert state() == keys(1, 2)


# ---- complete sources: replace only the blocks in the file ----------------------------

BILLING = ["day", "agent_id", "project", "sku_id", "sku_name", "model_id", "kind", "quantity", "cost_usd"]


def bill(cn, rows, accept=False):
    import history
    full = [(f"2026-10-{d:02d}", 1, p, sku, sku, None, "input", 1, cost) for d, p, sku, cost in rows]
    history.replace_blocks(cn, "fact_billing_daily", BILLING, full, block=["project", "day"],
                           identity=["sku_id"], accept_removed=accept)
    cn.commit()


def bills(cn):
    return {(d.day, p, s): float(c) for d, p, s, c in
            one(cn, "SELECT day, project, sku_id, cost_usd FROM fact_billing_daily")}


def test_new_file_wins_even_when_smaller_and_other_blocks_stay(db):
    _, cn = db
    bill(cn, [(1, "crm", "in", 10), (2, "crm", "in", 20), (2, "dms", "in", 9)])
    bill(cn, [(2, "crm", "in", 18), (3, "crm", "in", 25)])
    assert bills(cn) == {(1, "crm", "in"): 10, (2, "crm", "in"): 18, (2, "dms", "in"): 9,
                         (3, "crm", "in"): 25}


@pytest.mark.parametrize("accept", [False, True], ids=["stops", "accept-removed"])
def test_a_row_missing_from_its_block(db, accept):
    _, cn = db
    bill(cn, [(2, "crm", "in", 12), (2, "crm", "cache", 3)])
    if accept:
        bill(cn, [(2, "crm", "in", 11)], accept=True)
        assert bills(cn) == {(2, "crm", "in"): 11}
    else:
        with pytest.raises(SystemExit, match="cache"):
            bill(cn, [(2, "crm", "in", 11)])
        cn.rollback()
        assert bills(cn) == {(2, "crm", "in"): 12, (2, "crm", "cache"): 3}


def test_call_log_blocks_come_from_the_timestamp(db):
    _, cn = db
    import history
    columns = ["call_id", "agent_id", "ts_raw", "tz_confirmed", "ts_local", "total_tokens"]

    def load(calls):
        history.replace_blocks(
            cn, "fact_call", columns,
            [(i, 1, f"2026-06-{d:02d} 01:00:00", True, f"2026-06-{d:02d} 08:00:00", 1) for i, d in calls],
            block=["day"], identity=["call_id"], scope="source = 'app'",
            block_sql={"day": "substr(ts_local::text, 1, 10)", "day:from": "ts_local"})
        cn.commit()

    load([("x", 1), ("y", 2)])
    load([("y", 2), ("z", 3)])
    assert sorted(c for (c,) in one(cn, "SELECT call_id FROM fact_call")) == ["x", "y", "z"]


# ---- directory ----------------------------------------------------------------------

@pytest.fixture
def directory(db, tmp_path, monkeypatch):
    """load(usernames) runs the real load_org on a tiny organisation; state() reads dim_user."""
    dsn, cn = db
    import runpy
    import shutil
    # load_org looks for data/ next to itself, so it runs from a copy that has its own data/.
    script = tmp_path / "db" / "load_org.py"
    script.parent.mkdir()
    shutil.copy(ROOT / "db" / "load_org.py", script)
    ralli, contract = (tmp_path / "data" / "raw_web" / app / "2026-01-01" for app in ("ralli", "tla-hd"))

    def write(folder, **files):
        folder.mkdir(parents=True, exist_ok=True)
        for name, content in files.items():
            (folder / (name.replace("__", "-") + ".json")).write_text(json.dumps(content), encoding="utf-8")

    def load(usernames):
        write(ralli, units={"data": [{"id": f"r{i}", "name": n} for i, n in enumerate(
                  ["Toàn công ty", "Tổng công ty Rạng Đông", "C4LED", "PBH1", "PBH2", "PBH3"])]},  # vi-ok: names the loader requires
              users__list=[{"id": f"id-{u}", "username": u, "unit_id": "r3"} for u in usernames])
        (ralli / "db-token_usage-raw.json").write_text("[]")
        write(contract, units__tree={"tree": [{"id": f"c{i}", "name": n} for i, n in enumerate(
                  ["TT C4LED", "Phòng BH1", "Phòng BH2", "Phòng BH3"])]},  # vi-ok: names the loader requires
              units__members=[], token__usage__year={}, token__usage__filter__options={},
              usage__day__user__model={"rows": []})
        monkeypatch.setattr(sys, "argv", ["load_org", "--db", dsn])
        runpy.run_path(str(script), run_name="__main__")

    def state():
        return {name: (found_in, account) for name, found_in, account in one(
            cn, "SELECT username, found_in, account_id FROM dim_user WHERE NOT is_technical")}

    return load, state


def test_a_person_who_left_keeps_the_account_but_leaves_the_directory(directory):
    load, state = directory
    load(["an", "binh"])
    before = state()
    load(["an"])
    assert state() == {"an": before["an"], "binh": ("log", before["binh"][1])}
    load(["an", "binh"])
    assert state() == before


def test_a_person_who_left_is_listed_only_while_they_have_usage(db, directory):
    _, cn = db
    load, state = directory
    load(["an", "binh"])
    load(["an"])
    sys.path.insert(0, str(ROOT))
    from backend import store
    assert [a["username"] for a in store.accounts(cn)] == ["an"]
    with cn.cursor() as c:
        c.execute("INSERT INTO fact_usage_daily (day, agent_id, account_id, model_id, source, total_tokens)"
                  " VALUES ('2026-01-01', 8, %s, 1, 'app', 5)", (state()["binh"][1],))
    cn.commit()
    assert [a["username"] for a in store.accounts(cn)] == ["an", "binh"]


# ---- provider route -----------------------------------------------------------------

def test_routes_only_relabels_vertex_calls_and_nothing_else(db, monkeypatch):
    dsn, cn = db
    sys.path.insert(0, str(ROOT))
    from db import load_gateway
    with cn.cursor() as c:
        for call in ("express", "studio"):
            c.execute("INSERT INTO fact_call (call_id, agent_id, ts_raw, tz_confirmed, source, total_tokens, provider_route)"
                      " SELECT %s, MIN(agent_id), '2026-01-01', true, 'gateway', 1, 'ai_studio' FROM dim_agent",
                      (call,))
    cn.commit()
    before = one(cn, "SELECT to_jsonb(f) - 'provider_route' FROM fact_call f ORDER BY call_id")
    monkeypatch.setattr(load_gateway, "read_ledger",
                        lambda gw, since: [("express", "vertex"), ("studio", "ai_studio"), ("unknown", "vertex")])
    routes = "SELECT call_id, provider_route FROM fact_call ORDER BY call_id"
    args = ["--db", dsn, "--gateway-db", dsn, "--routes-only"]

    assert load_gateway.main(args + ["--dry-run"]) == 0
    assert one(cn, routes) == [("express", "ai_studio"), ("studio", "ai_studio")]
    assert load_gateway.main(args) == 0
    assert one(cn, routes) == [("express", "vertex"), ("studio", "ai_studio")]
    assert one(cn, "SELECT to_jsonb(f) - 'provider_route' FROM fact_call f ORDER BY call_id") == before


# ---- rebuild ------------------------------------------------------------------------

def test_rebuild_twice_keeps_history_and_prices(db):
    dsn, cn = db
    import connect
    bill(cn, [(1, "crm", "in", 10)])
    prices = one(cn, "SELECT COUNT(*) FROM ref_price")
    connect.rebuild(dsn)[0].close()
    assert bills(cn) == {(1, "crm", "in"): 10}
    assert one(cn, "SELECT COUNT(*) FROM ref_price") == prices


def test_a_renumbered_model_stops_the_rebuild(db):
    dsn, cn = db
    import connect
    with cn.cursor() as c:
        c.execute("UPDATE dim_model SET name = 'something-else' WHERE model_id = 1")
    cn.commit()
    with pytest.raises(Exception, match="change meaning"):
        connect.rebuild(dsn)


def test_shrinking_is_reported():
    import history
    before = {"ralli log": ("2026-03-14", "2026-11-04", 100), "billing": (None, None, 0)}
    assert history.shrunk(before, {"ralli log": ("2026-03-14", "2026-11-05", 101)}) == []
    for after in [("2026-04-01", "2026-11-04", 100), ("2026-03-14", "2026-11-01", 100),
                  ("2026-03-14", "2026-11-04", 99)]:
        assert history.shrunk(before, {"ralli log": after})


def test_latency_day_with_fewer_samples_never_wins(db, tmp_path, monkeypatch):
    _, cn = db
    import build_performance
    project = one(cn, "SELECT gcp_project_id FROM dim_agent ORDER BY agent_id LIMIT 1")[0][0]

    def load(rows):
        path = tmp_path / "latency.csv"
        head = "day,project,samples,p50_s,p95_s,p95_bucket_from,p95_bucket_to,p99_s"
        path.write_text("\n".join([head, *(f"{d},{project},{n},1,{p},1,9,9" for d, n, p in rows)]))
        monkeypatch.setattr(build_performance, "LATENCY_CSV", path)
        build_performance.load_latency(cn, "%s")
        cn.commit()

    load([("2026-06-01", 100, 5), ("2026-06-02", 50, 4)])
    load([("2026-06-02", 3, 8), ("2026-06-03", 20, 2)])
    assert [(n, p) for n, p in one(cn, "SELECT samples, p95_seconds FROM fact_latency_daily ORDER BY day")] \
        == [(100, 5), (50, 4), (20, 2)]
