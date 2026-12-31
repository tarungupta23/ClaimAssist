"""Review pinned schemas and enforce separate rehearsal and development rules."""
from hashlib import sha256
from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Connection, MetaData

from app.core.database import Base
from app.core.migration_target import (
    CLAIMS, DEVELOPMENT, INITIAL, TEST, TargetError, development_operation,
)

FILES = {
    INITIAL: "743dcee30879f502c0f8a44ec8ee91be43b5b501f549a15589a0deeceb6eb0bd",
    CLAIMS: "f778076da89d5955496bbbf22a0aed683b5dda8d1ebd01decb44e45e7bb43e99",
}
ACCOUNTS = ("users", "audit_logs", "auth_sessions")
BUSINESS = ("policies", "claims", "claim_documents")


def inventory() -> None:
    files = (Path(__file__).resolve().parents[2] / "alembic" / "versions").glob("*.py")
    found = [(p.name.split("_")[0], sha256(p.read_text(encoding="utf8").encode()).hexdigest())
             for p in files]
    if len(found) != 2 or dict(found) != FILES:
        raise TargetError("Unreviewed revision inventory.")


def operation(arguments: list[str], action: str, revision: str | None) -> str | None:
    if tuple(arguments) == DEVELOPMENT:
        development_operation(action, revision)
        return INITIAL
    if tuple(arguments) != TEST:
        raise TargetError("Only explicit migration-test is enabled.")
    if action in ("current", "check") and revision is None:
        return None
    if (action, revision) == ("upgrade", CLAIMS):
        return INITIAL
    if (action, revision) == ("downgrade", INITIAL):
        return CLAIMS
    raise TargetError("Only the reviewed second step and its reversal are permitted.")


def catalog_signature(db: Connection, names: tuple[str, ...]) -> str:
    """Include CHECK expressions and index predicates that autogeneration can miss."""
    rows = db.exec_driver_sql("""
        SELECT t.relname, c.conname, pg_get_constraintdef(c.oid)
        FROM pg_constraint c JOIN pg_class t ON t.oid=c.conrelid
        WHERE t.relnamespace='public'::regnamespace AND c.contype <> 'n'
        UNION ALL
        SELECT tablename, indexname, indexdef FROM pg_indexes WHERE schemaname='public'
        UNION ALL
        SELECT table_name, column_name, concat_ws('|', ordinal_position, data_type,
               is_nullable, column_default, numeric_precision, numeric_scale, character_maximum_length)
        FROM information_schema.columns WHERE table_schema='public'
    """).all()
    entries = sorted(tuple(row) for row in rows if row[0] in names)
    return sha256(repr(entries).encode()).hexdigest()


def verify_schema(db: Connection, expected: str | None, *, lock: bool = False,
                  development: bool = False) -> str:
    if not db.exec_driver_sql("""
        SELECT current_schema()='public'
          AND EXISTS (SELECT FROM pg_extension WHERE extname='vector')
          AND NOT EXISTS (SELECT FROM pg_extension WHERE extname NOT IN ('vector','plpgsql'))
          AND NOT EXISTS (SELECT FROM pg_namespace WHERE nspname !~ '^pg_'
                          AND nspname NOT IN ('public','information_schema'))
          AND NOT EXISTS (SELECT FROM pg_trigger WHERE NOT tgisinternal)
          AND NOT EXISTS (SELECT FROM pg_event_trigger)
          AND NOT EXISTS (SELECT FROM pg_policy)
          AND NOT EXISTS (SELECT FROM pg_inherits)
          AND NOT EXISTS (SELECT FROM pg_publication_rel)
          AND NOT EXISTS (SELECT FROM pg_constraint WHERE connamespace='public'::regnamespace
                          AND NOT convalidated)
          AND NOT EXISTS (SELECT FROM pg_depend d JOIN pg_class t ON t.oid=d.refobjid
                          WHERE t.relnamespace='public'::regnamespace
                          AND d.refclassid='pg_class'::regclass AND d.classid NOT IN
                          ('pg_class'::regclass,'pg_constraint'::regclass,'pg_type'::regclass,
                           'pg_attrdef'::regclass,'pg_trigger'::regclass))
          AND NOT EXISTS (SELECT FROM pg_proc p WHERE p.pronamespace='public'::regnamespace
                          AND NOT EXISTS (SELECT FROM pg_depend d WHERE d.classid='pg_proc'::regclass
                                          AND d.objid=p.oid AND d.deptype='e'))
    """).scalar_one():
        raise TargetError("Unexpected schema, dependencies or extension state.")
    if lock:
        db.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
        locked = ACCOUNTS + (BUSINESS if expected == CLAIMS else ())
        db.exec_driver_sql("LOCK TABLE alembic_version, " + ", ".join(locked)
                           + " IN ACCESS EXCLUSIVE MODE")
    revisions = list(db.exec_driver_sql("SELECT version_num FROM alembic_version").scalars())
    if revisions not in ([INITIAL], [CLAIMS]) or (expected and revisions != [expected]):
        raise TargetError("Unexpected revision.")
    current = revisions[0]
    names = ACCOUNTS + (BUSINESS if current == CLAIMS else ())
    tables = set(db.exec_driver_sql("""
        SELECT relname FROM pg_class WHERE relnamespace='public'::regnamespace
        AND relkind NOT IN ('i','I')
    """).scalars())
    if tables != {*names, "alembic_version"}:
        raise TargetError("Unexpected relations.")
    empty = BUSINESS if development and current == CLAIMS else (() if development else names)
    if empty and db.exec_driver_sql("SELECT " + " OR ".join(
            f"EXISTS (SELECT FROM {name})" for name in empty)).scalar_one():
        raise TargetError("Records found in tables required to be empty.")
    if db.exec_driver_sql("""
        SELECT EXISTS (SELECT FROM pg_rewrite r JOIN pg_class t ON r.ev_class=t.oid
                       WHERE t.relnamespace='public'::regnamespace)
            OR EXISTS (SELECT FROM pg_class WHERE relnamespace='public'::regnamespace
                       AND (relkind NOT IN ('r','i') OR relrowsecurity OR relispartition))
            OR EXISTS (SELECT FROM pg_index i JOIN pg_class t ON t.oid=i.indrelid
                       WHERE t.relnamespace='public'::regnamespace
                       AND NOT (i.indisvalid AND i.indisready))
    """).scalar_one():
        raise TargetError("Unexpected dependencies or invalid indexes.")

    if catalog_signature(db, ACCOUNTS + ("alembic_version",)) != (
        "a9f3dd39e3da132f4f719a01066f3dfb0d015caf920c03073df64ad9ef05d2a8"
    ):
        raise TargetError("Account catalog differs from the reviewed initial revision.")
    if current == CLAIMS and catalog_signature(db, BUSINESS) != (
        "43f9a8952c0c8d2dcfaef0f3a92de994b2fb2aa3ca9d4c33b75c32b7a62db54e"
    ):
        raise TargetError("Policy or claim catalog differs from the reviewed revision.")
    metadata = MetaData(naming_convention=Base.metadata.naming_convention)
    for name in names:
        Base.metadata.tables[name].to_metadata(metadata)
    context = MigrationContext.configure(db, opts={"compare_server_default": True})
    if compare_metadata(context, metadata):
        raise TargetError("Schema differs from mapped revision.")
    constraints = set(db.exec_driver_sql("""
        SELECT t.relname, c.conname FROM pg_constraint c JOIN pg_class t ON c.conrelid=t.oid
        WHERE t.relnamespace='public'::regnamespace AND t.relname <> 'alembic_version'
          AND c.contype <> 'n' AND c.convalidated
    """).all())
    wanted = {(t.name, c.name) for t in metadata.tables.values() for c in t.constraints}
    if constraints != wanted:
        raise TargetError("Unexpected constraints.")
    return current
