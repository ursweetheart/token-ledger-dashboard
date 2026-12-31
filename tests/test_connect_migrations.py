import re
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from db import connect


class FakeCursor:
    """Records every statement; answers the pg_tables query with preset names."""

    def __init__(self, events, tables):
        self.events = events
        self.tables = tables

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def execute(self, sql, params=None):
        self.events.append(f"sql:{sql}")

    def fetchall(self):
        return [(name,) for name in self.tables]

    def fetchone(self):
        # Legacy test database has no registry yet. Integration tests exercise
        # the populated-registry refusal against real PostgreSQL.
        return (None,)


class FakeConnection:
    def __init__(self, name, events, tables=()):
        self.name = name
        self.events = events
        self.tables = list(tables)

    def cursor(self):
        return FakeCursor(self.events, self.tables)

    def commit(self):
        self.events.append(f"commit:{self.name}")

    def close(self):
        self.events.append(f"close:{self.name}")


class RebuildTests(unittest.TestCase):
    def run_rebuild(self, tables):
        events = []
        connection = FakeConnection("main", events, tables)
        catalog = connect.DB_DIR / "02_catalog.sql"

        def open_db(dsn):
            events.append("open")
            return connection, "%s"

        def apply_migrations(dsn):
            events.append(f"migrate:{dsn}")

        def run_sql_file(conn, placeholder, path):
            self.assertIs(conn, connection)
            self.assertEqual(placeholder, "%s")
            self.assertEqual(path, catalog)
            events.append("seed:02_catalog.sql")

        with patch.object(connect, "open_db", side_effect=open_db), \
                patch.object(connect, "apply_migrations", side_effect=apply_migrations), \
                patch.object(connect, "run_sql_file", side_effect=run_sql_file):
            result = connect.rebuild("postgresql://candidate")
        return events, connection, result

    def test_missing_catalog_fails_before_migrating_opening_or_emptying(self):
        """Moving the catalog guard below the migration or open_db() would change a database before failing."""
        with tempfile.TemporaryDirectory() as empty_db_dir:
            with patch.object(connect, "DB_DIR", Path(empty_db_dir)), \
                    patch.object(connect, "open_db") as open_db, \
                    patch.object(connect, "apply_migrations") as apply_migrations:
                with self.assertRaises(SystemExit):
                    connect.rebuild("postgresql://candidate")

        open_db.assert_not_called()
        apply_migrations.assert_not_called()

    def test_rebuild_migrates_then_seeds_and_removes_nothing(self):
        """The database keeps history that data/ may no longer have: no DROP, no TRUNCATE."""
        events, connection, (result_connection, result_placeholder) = self.run_rebuild(
            ["alembic_version", "dim_model", "fact_monitoring", "ref_model_catalog"])

        self.assertEqual(events[4:], ["migrate:postgresql://candidate", "open",
                                      "seed:02_catalog.sql", "commit:main"])
        for statement in (e.upper() for e in events if e.startswith("sql:")):
            self.assertNotRegex(statement, "DROP|TRUNCATE|DELETE")
        self.assertIs(result_connection, connection)
        self.assertEqual(result_placeholder, "%s")

    def test_the_catalog_can_be_loaded_onto_rows_that_exist(self):
        """Every INSERT of the catalog must say what to do with a row that is already there."""
        text = (connect.DB_DIR / "02_catalog.sql").read_text(encoding="utf-8")
        inserts = len(re.findall(r"^INSERT INTO ", text, re.MULTILINE))
        self.assertGreater(inserts, 0)
        self.assertEqual(len(re.findall(r"^ON CONFLICT ", text, re.MULTILINE)), inserts)


class ApplyMigrationsTests(unittest.TestCase):
    def test_explicit_dsn_is_carried_in_alembic_config_across_import_aliases(self):
        alembic_module = types.ModuleType("alembic")
        command_module = types.ModuleType("alembic.command")
        config_module = types.ModuleType("alembic.config")

        captured = {}
        def upgrade(config, revision):
            captured['explicit_dsn'] = config.attributes.get('explicit_dsn')

        class Config:
            def __init__(self, path):
                self.path = path
                self.attributes = {}

        command_module.upgrade = upgrade
        config_module.Config = Config
        alembic_module.command = command_module
        alembic_module.config = config_module

        with patch.dict(sys.modules, {
            "alembic": alembic_module,
            "alembic.command": command_module,
            "alembic.config": config_module,
        }):
            connect.apply_migrations('postgresql://isolated')

        self.assertEqual(captured.get('explicit_dsn'), 'postgresql://isolated')

    def test_active_dsn_is_reset_when_alembic_upgrade_fails(self):
        """Omitting the finally reset leaks a candidate DSN into later migrations."""
        alembic_module = types.ModuleType("alembic")
        command_module = types.ModuleType("alembic.command")
        config_module = types.ModuleType("alembic.config")

        def upgrade(config, revision):
            self.assertEqual(connect.ACTIVE_DSN, "postgresql://candidate")
            raise RuntimeError("upgrade failed")

        class Config:
            def __init__(self, path):
                self.path = path
                self.attributes = {}

        command_module.upgrade = upgrade
        config_module.Config = Config
        alembic_module.command = command_module
        alembic_module.config = config_module

        with patch.dict(sys.modules, {
            "alembic": alembic_module,
            "alembic.command": command_module,
            "alembic.config": config_module,
        }):
            with self.assertRaisesRegex(RuntimeError, "upgrade failed"):
                connect.apply_migrations("postgresql://candidate")

        self.assertIsNone(connect.ACTIVE_DSN)
