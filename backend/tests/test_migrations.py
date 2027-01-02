"""Synthetic URLs and offline SQL only. Never open a network connection."""
from io import StringIO
from pathlib import Path
import re

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from pydantic import SecretStr
from sqlalchemy import URL
from sqlalchemy.dialects.postgresql import dialect
from sqlalchemy.schema import CreateIndex, CreateTable

from app import models  # noqa: F401
from app.core.config import Settings
from app.core.database import Base
from app.core.migration_target import TargetError, migration_url

INI = str(Path(__file__).resolve().parents[1] / "alembic.ini")
TARGET = ["target=migration-test"]
INITIAL = "eb06819c63cc"
HEAD = "ae636941ade2"


def synthetic(label, **params):
    url = URL.create("postgresql", username="fixture", password="private-marker",
                     host=f"ep-{label}.invalid.neon.tech", database="fixture",
                     query={"sslmode": "require", "channel_binding": "require", **params})
    return SecretStr(url.render_as_string(hide_password=False))


@pytest.fixture
def settings(monkeypatch):
    for key in ("PGHOSTADDR", "PGSERVICE", "PGOPTIONS", "PGHOST",
                "MIGRATION_TEST_DATABASE_URL"):
        monkeypatch.delenv(key, raising=False)
    return Settings(_env_file=None, database_url=synthetic("primary-pooler"),
                    direct_database_url=synthetic("primary"))


def test_optional_and_explicit(settings):
    assert settings.migration_test_database_url is None
    with pytest.raises(TargetError):
        migration_url(TARGET, settings)
    settings.migration_test_database_url = synthetic("isolated")
    assert migration_url(TARGET, settings) is settings.migration_test_database_url
    assert "private-marker" not in repr(settings)


@pytest.mark.parametrize("args", [[], ["target=development"], ["target=production"],
                                  ["target=other"], TARGET * 2])
def test_target_required(settings, args):
    settings.migration_test_database_url = synthetic("isolated")
    with pytest.raises(TargetError):
        migration_url(args, settings)


@pytest.mark.parametrize("value", [
    None, SecretStr("private-marker"), synthetic("primary"), synthetic("isolated-pooler"),
    synthetic("isolated", sslmode="disable"), synthetic("isolated", host="override"),
])
def test_fail_closed(settings, value, caplog):
    settings.migration_test_database_url = value
    with pytest.raises(TargetError) as error:
        migration_url(TARGET, settings)
    assert "private-marker" not in str(error.value) + caplog.text
    assert "neon.tech" not in str(error.value) + caplog.text


def test_pooler_alias_and_environment_override(settings, monkeypatch):
    settings.direct_database_url = synthetic("different")
    settings.migration_test_database_url = synthetic("primary")
    with pytest.raises(TargetError, match="conflicts"):
        migration_url(TARGET, settings)
    settings.migration_test_database_url = synthetic("isolated")
    monkeypatch.setenv("PGHOSTADDR", "invalid")
    with pytest.raises(TargetError, match="routing"):
        migration_url(TARGET, settings)


def test_initial_revision():
    scripts = ScriptDirectory.from_config(Config(INI))
    sixth, fifth, fourth, third, second, revision = scripts.walk_revisions()
    assert third.revision == "b741ec68d309" and third.down_revision == HEAD
    assert second.revision == HEAD and second.down_revision == INITIAL
    assert fourth.revision == "d4b32790ac61" and fourth.down_revision == third.revision
    assert fifth.revision == "f630c47db291" and fifth.down_revision == fourth.revision
    assert sixth.revision == "a65be47209cf" and sixth.down_revision == fifth.revision
    assert scripts.get_heads() == [sixth.revision]
    assert revision.revision == INITIAL and revision.down_revision is None


def test_offline_round_trip(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Offline SQL attempted engine creation")

    monkeypatch.setattr("app.core.database.build_engine", forbidden)
    up, down = StringIO(), StringIO()
    command.upgrade(Config(INI, output_buffer=up), HEAD, sql=True)
    command.downgrade(Config(INI, output_buffer=down), HEAD + ":" + INITIAL, sql=True)
    sql, reverse = up.getvalue(), down.getvalue()
    tables = ["users", "audit_logs", "auth_sessions"]
    added = ["policies", "claims", "claim_documents"]
    assert re.findall(r"CREATE TABLE (\w+)", sql) == ["alembic_version", *tables, *added]
    assert re.findall(r"DROP TABLE (\w+)", reverse) == added[::-1]
    assert "DROP " not in sql and "CASCADE" not in sql and "EXTENSION" not in sql
    assert "INSERT INTO alembic_version" in sql and "UPDATE alembic_version" in reverse
    assert sql.count("CREATE INDEX ") == 16 and reverse.count("DROP INDEX ") == 9
    assert "WHERE revoked_at IS NULL" in sql
    for table in Base.metadata.sorted_tables:
        if table.name not in tables + added:
            continue  # History SQL is checked separately.
        # Constraint order can differ. Compare every column and constraint separately.
        ddl = str(CreateTable(table).compile(dialect=dialect()))
        actual = sql.split(f"CREATE TABLE {table.name} (")[1].split(");")[0]
        expected = ddl.split(f"CREATE TABLE {table.name} (")[1].rsplit(")", 1)[0]
        def definitions(body):
            return sorted(line.strip().rstrip(",") for line in body.splitlines() if line.strip())

        assert definitions(actual) == definitions(expected)
        for index in table.indexes:
            assert str(CreateIndex(index).compile(dialect=dialect())) + ";" in sql
            if table.name in tables:
                assert index.name not in reverse
                continue
            assert reverse.index(f"DROP INDEX {index.name};") < reverse.index(f"DROP TABLE {table.name};")

def test_history_sql():
    output = StringIO()
    command.upgrade(Config(INI, output_buffer=output), HEAD+":b741ec68d309", sql=True)
    sql = output.getvalue()
    assert sql.count("CREATE TABLE") == 2 and sql.count("CREATE INDEX") == 4
    assert "INSERT INTO claim_revisions" in sql and "INSERT INTO business_events" not in sql
    assert not any(verb in sql for verb in ("DROP ", "ALTER ", "TRUNCATE ", "DELETE FROM"))
    for name in ("claim_revisions", "business_events"):
        t = Base.metadata.tables[name]
        ddl = str(CreateTable(t).compile(dialect=dialect()))
        def parts(text):
            body = text.split(f"CREATE TABLE {name} (")[1].split("\n)")[0]
            return sorted(l.strip().rstrip(",") for l in body.splitlines() if l.strip())
        assert parts(ddl) == parts(sql)
        for index in t.indexes:
            assert str(CreateIndex(index).compile(dialect=dialect())) in sql
