"""One reviewed, additive migration for the populated local demonstration."""
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import Connection

from app.core.config import Settings
from app.core.migration_review import ACCOUNTS, catalog_signature, inventory, verify_schema
from app.core.migration_target import CLAIMS, DEVELOPMENT, INITIAL, TargetError, verified_connection
from app.services.auth_service import DEVELOPMENT_SCOPE

EXPECTED = {
    "applicant01@example.test": "applicant",
    "applicant02@example.test": "applicant",
    "reviewer01@example.test": "reviewer",
    "admin01@example.test": "admin",
}


@dataclass(frozen=True, repr=False)
class Baseline:
    rows: tuple[tuple[bytes, ...], ...]
    schema: str
    vector: str

    @property
    def counts(self) -> dict[str, int]:
        return dict(zip(ACCOUNTS, map(len, self.rows)))


def limits(db: Connection) -> None:
    db.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
    db.exec_driver_sql("SET LOCAL statement_timeout = '30s'")
    db.exec_driver_sql("SET LOCAL TIME ZONE 'UTC'")


def capture(db: Connection) -> Baseline:
    users = db.exec_driver_sql("SELECT email, role, active, scope_id FROM public.users").all()
    if len(users) != len(EXPECTED) or {email: role for email, role, _, _ in users} != EXPECTED:
        raise TargetError("Unexpected development identities or role distribution.")
    if not all(active and scope == DEVELOPMENT_SCOPE for _, _, active, scope in users):
        raise TargetError("Unexpected development activation or scope.")
    # PostgreSQL hashes each entire row, including the UUID, before transfer.
    # The ordered per-row digests stay private and are discarded after verification.
    rows = tuple(tuple(db.exec_driver_sql(
        f"SELECT sha256(convert_to(to_jsonb(r)::text, 'UTF8')) FROM public.{table} r ORDER BY id"
    ).scalars()) for table in ACCOUNTS)
    vector = db.exec_driver_sql("SELECT extversion FROM pg_extension WHERE extname='vector'").scalar_one()
    return Baseline(rows, catalog_signature(db, ACCOUNTS + ("alembic_version",)), vector)


def require_same(before: Baseline, after: Baseline) -> None:
    if before != after:
        raise TargetError("Account records, catalog or extension changed. Stop and review.")


def inspect_development(db: Connection, revision: str, *, lock: bool = False) -> Baseline:
    limits(db)
    if not db.exec_driver_sql("""
        SELECT has_schema_privilege('public', 'CREATE')
          AND has_schema_privilege('public', 'USAGE')
          AND has_table_privilege('public.users', 'REFERENCES')
          AND has_table_privilege('public.alembic_version', 'UPDATE')
          AND current_setting('transaction_isolation') = 'read committed'
    """).scalar_one():
        raise TargetError("Development privileges or transaction isolation unsuitable.")
    verify_schema(db, revision, lock=lock, development=True)
    return capture(db)


def preflight(settings: Settings) -> Baseline:
    inventory()
    with verified_connection(list(DEVELOPMENT), settings, read_only=True) as direct:
        baseline = inspect_development(direct, INITIAL)
    with verified_connection(list(DEVELOPMENT), settings, read_only=True, pooled=True) as pooled:
        limits(pooled)
        require_same(baseline, capture(pooled))
    return baseline


def apply_development(settings: Settings, migrate: Callable[[Connection], None]) -> None:
    before = preflight(settings)
    with verified_connection(list(DEVELOPMENT), settings) as db:
        transaction = db.get_transaction()
        if not transaction:
            raise TargetError("Missing verified transaction.")
        require_same(before, inspect_development(db, INITIAL, lock=True))
        inventory()
        migrate(db)
        if not transaction.is_active or transaction is not db.get_transaction():
            raise TargetError("Transaction boundary changed. Inspect state before proceeding.")
        require_same(before, inspect_development(db, CLAIMS))
        transaction.commit()
    # Any failure from here requires inspection, never a compensating downgrade.
    try:
        with verified_connection(list(DEVELOPMENT), settings, read_only=True) as check:
            after = inspect_development(check, CLAIMS)
            require_same(before, after)
    except Exception:
        raise TargetError("Committed. Independent verification failed. Stop and inspect.") from None
    print("Committed and independently verified", CLAIMS, "pgvector", after.vector)
    print("Before", before.counts, "after", after.counts, "all row fingerprints matched.")
