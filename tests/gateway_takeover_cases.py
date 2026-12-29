"""Migration 017: có Gateway thì lấy Gateway, hoá đơn/monitoring chỉ bù chỗ thiếu.

Chạy trên Postgres dùng một lần, cùng cách với connection_migration_cases.py.
"""
import os
from pathlib import Path
import uuid
from urllib.parse import urlsplit

import psycopg2
from psycopg2 import sql
import pytest
from alembic import command
from alembic.config import Config

DMS, CRM, HD, HD_GW, SALE, NEW = 6, 7, 5, 9, 2, 10
FLASH, LITE = 1, 2
ROWS = [  # day, agent, model, source, tokens, cost, calls
    # Hợp Đồng: cùng 413 token, hoá đơn ghi sớm một ngày.
    ('2026-10-10', HD, FLASH, 'billing', 100, 1, None),
    ('2026-10-11', HD, FLASH, 'monitoring', 100, None, 3),
    ('2026-12-13', HD, FLASH, 'billing', 413, 5, None),
    ('2026-12-14', HD_GW, FLASH, 'gateway', 413, 5, 7),
    # DMS: flash-lite qua Gateway, flash gọi thẳng cho tới 04/11.
    ('2026-10-09', DMS, LITE, 'billing', 115, 2, None),
    ('2026-10-10', DMS, LITE, 'gateway', 115, 2, 4),
    ('2026-10-10', DMS, FLASH, 'billing', 500, 3, None),
    ('2026-11-04', DMS, FLASH, 'billing', 900, 9, None),
    ('2026-11-04', DMS, FLASH, 'monitoring', 60, None, 8),
    ('2026-11-05', DMS, LITE, 'gateway', 50, 1, 2),
    ('2026-11-05', NEW, FLASH, 'gateway', 900, 9, 6),
    # CRM: lượt thử trước mốc không che hoá đơn cùng ngày.
    ('2026-10-03', CRM, FLASH, 'gateway', 38, 1, 1),
    ('2026-10-03', CRM, FLASH, 'billing', 168, 2, None),
    # Sale Agent chưa qua Gateway: ngày hoá đơn không có dòng thì không lấy monitoring lấp.
    ('2026-07-01', SALE, FLASH, 'monitoring', 7, None, 1),
    ('2026-07-02', SALE, FLASH, 'billing', 69, 1, None),
    ('2026-07-03', SALE, FLASH, 'monitoring', 59, None, 5),
    ('2026-07-04', SALE, FLASH, 'billing', 10, 1, None),
    ('2026-07-05', SALE, FLASH, 'monitoring', 8, None, 2),
]


@pytest.fixture(scope='module')
def cur():
    dsn = os.environ.get('CONNECTION_TEST_DSN', '')
    if not dsn:
        pytest.skip('Disposable fixture DSN required')
    parsed = urlsplit(dsn)
    assert parsed.hostname == '127.0.0.1' and parsed.port == 55439 and parsed.path == '/connection_ledger_test'
    name = 'takeover_test_' + uuid.uuid4().hex[:10]
    admin = psycopg2.connect(dsn)
    admin.autocommit = True
    with admin.cursor() as c:
        c.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(name)))
    target = dsn.rsplit('/', 1)[0] + '/' + name
    try:
        config = Config(str(Path(__file__).resolve().parents[1] / 'alembic.ini'))
        config.attributes['explicit_dsn'] = target
        command.upgrade(config, 'head')
        cn = psycopg2.connect(target)
        with cn.cursor() as c:
            c.execute('SET session_replication_role = replica')   # chỉ thử view, bỏ qua khoá ngoại
            c.executemany("INSERT INTO dim_agent(agent_id,code,name,data_from,has_org_tree,is_running,has_google_source)"
                          " VALUES(%s,%s,%s,'2026-01-01',false,true,true)",
                          [(HD, 'tla-hd', 'HD'), (HD_GW, 'ai-chatbot-contract', 'HD2'), (DMS, 'dms-feedback', 'DMS'),
                           (CRM, 'crm-feedback', 'CRM'), (SALE, 'sale-agent', 'Sale'), (NEW, 'call-analyst', 'Call')])
            c.executemany("INSERT INTO dim_model(model_id,name,family,provider) VALUES(%s,%s,'f','Google')",
                          [(FLASH, 'gemini-2.5-flash'), (LITE, 'gemini-3.5-flash-lite')])
            c.executemany('INSERT INTO fact_usage_daily(day,agent_id,model_id,account_id,source,total_tokens,cost_usd,calls)'
                          ' VALUES(%s,%s,%s,1,%s,%s,%s,%s)', ROWS)
            yield c
        cn.close()
    finally:
        with admin.cursor() as c:
            c.execute(sql.SQL('DROP DATABASE {} WITH (FORCE)').format(sql.Identifier(name)))
        admin.close()


def total(cur, *agents):
    cur.execute('SELECT SUM(total_tokens), SUM(cost_usd), SUM(calls) FROM usage_resolved WHERE agent_id = ANY(%s)',
                (list(agents),))
    return tuple(int(x or 0) for x in cur.fetchone())


def test_contract_counts_the_gateway_only_after_takeover(cur):
    assert total(cur, HD, HD_GW) == (513, 6, 10)


def test_dms_invoice_fills_only_what_the_gateway_lacks(cur):
    # flash-lite 115 và 50 từ Gateway, flash 500 từ hoá đơn; 900 là của Call Analyst.
    assert total(cur, DMS) == (665, 6, 14)
    assert total(cur, NEW) == (900, 9, 6)


def test_trial_calls_do_not_hide_the_invoice(cur):
    assert total(cur, CRM) == (168, 2, 0)


def test_monitoring_fills_only_outside_the_invoice_span(cur):
    assert total(cur, SALE) == (7 + 69 + 10 + 8, 2, 8)
    cur.execute("SELECT total_tokens, cost_usd, calls, token_estimated FROM usage_resolved"
                " WHERE agent_id=%s AND day='2026-07-03'", (SALE,))
    assert tuple(int(x) for x in cur.fetchone()) == (0, 0, 5, 0)


def test_account_view_matches_the_resolved_view(cur):
    cur.execute("INSERT INTO dim_unit(unit_id,agent_id,name,is_technical) VALUES(1,5,'u',false)")
    cur.execute("INSERT INTO account(account_id,username,kind,unit_id,unit_agent_id,is_shared,unit_conflict)"
                " VALUES(1,'x','whole_agent',1,5,0,0)")
    for column in ('total_tokens', 'calls'):
        cur.execute(f'SELECT (SELECT SUM({column}) FROM usage_resolved),'
                    f' (SELECT SUM({column}) FROM usage_by_account_resolved)')
        resolved, by_account = cur.fetchone()
        assert resolved == by_account
