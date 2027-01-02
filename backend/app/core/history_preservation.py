"""Guarded development history upgrade. Never invoked during app startup."""
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import Connection, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.development_upgrade import Baseline, capture, limits
from app.core.migration_review import BUSINESS, inventory, verify_schema
from app.core.migration_target import CLAIMS, DEVELOPMENT, HISTORY, SEARCH, EXTRACTION, VERIFICATION, TargetError, verified_connection
from app.models import Policy
from app.services.auth_service import DEVELOPMENT_SCOPE
from app.services.intake import approved
from app.services.storage.inspection import inspect_database


@dataclass(frozen=True, repr=False)
class Recovery:
    checkpoint: str
    captured_at: datetime
    uploads: Path
    backup: Path
    parent_confirmed: bool = False
    backup_confirmed: bool = False
    writes_stopped: bool = False

    def require(self):
        if (not self.checkpoint.strip() or self.checkpoint.strip().lower() in
                {"production", "migration-test", "development"} or not self.parent_confirmed
                or not self.backup_confirmed or not self.writes_stopped
                or self.captured_at.tzinfo is None or not timedelta(0) <=
                datetime.now(timezone.utc)-self.captured_at <= timedelta(hours=24)):
            raise TargetError("Confirm a fresh development checkpoint, stopped writers and private backup.")
        a, b = self.uploads, self.backup
        if (not a.is_absolute() or not b.is_absolute() or a != a.resolve() or b != b.resolve()
                or a.is_relative_to(b) or b.is_relative_to(a)):
            raise TargetError("Separate absolute original and backup roots required.")


@dataclass(frozen=True, repr=False)
class Evidence:
    accounts: Baseline
    business: tuple[tuple[bytes, ...], ...]


def check_snapshots(db: Connection):
    # Two-way comparison detects missing, altered and additional snapshots.
    mismatch = db.exec_driver_sql("""
        WITH expected AS (
            SELECT c.scope_id, c.id, c.applicant_id, c.policy_id, p.version, c.revision,
                   c.requested_amount, c.treatment_start, c.treatment_end, c.submitted_at,
                   'migration'::varchar
            FROM public.claims c JOIN public.policies p ON p.id=c.policy_id
            WHERE c.status <> 'draft'
        ), actual AS (
            SELECT scope_id, claim_id, owner_id, policy_id, policy_version, revision, amount,
                   treatment_start, treatment_end, submitted_at, origin FROM public.claim_revisions
        )
        SELECT EXISTS (SELECT * FROM expected EXCEPT ALL SELECT * FROM actual)
            OR EXISTS (SELECT * FROM actual EXCEPT ALL SELECT * FROM expected)
            OR EXISTS (SELECT FROM public.business_events)
    """).scalar_one()
    if mismatch:
        raise TargetError("Snapshot mismatch or unexpected historical events.")


def evidence(db: Connection, recovery: Recovery, revision: str, lock=False) -> Evidence:
    limits(db)
    verify_schema(db, revision, development=True, populated_history=True, lock=lock)
    accounts = capture(db)
    rows = tuple(tuple(db.exec_driver_sql(
        f"SELECT sha256(convert_to(to_jsonb(r)::text, 'UTF8')) FROM public.{name} r ORDER BY id"
    ).scalars()) for name in BUSINESS)
    if tuple(map(len, rows)) != (1, 3, 9):
        raise TargetError("Reconcile policy, claim and document counts before continuing.")
    if db.exec_driver_sql("""
        SELECT (SELECT count(reviewer_id) FROM public.claims) <> 1 OR EXISTS (
            SELECT FROM public.claims c JOIN public.users u ON u.id=c.applicant_id
            LEFT JOIN public.users r ON r.id=c.reviewer_id
            WHERE c.scope_id <> %s OR c.status <> 'submitted' OR c.submitted_at IS NULL
               OR c.requested_amount IS NULL OR c.requested_amount <= 0
               OR c.treatment_start IS NULL OR c.treatment_end IS NULL
               OR c.treatment_start > c.treatment_end
               OR u.role <> 'applicant' OR (r.id IS NOT NULL AND r.role <> 'reviewer')
               OR (SELECT count(DISTINCT d.kind) FROM public.claim_documents d
                   WHERE d.claim_id=c.id AND d.revision=c.revision AND d.scope_id=c.scope_id) <> 3
        )
    """, (DEVELOPMENT_SCOPE,)).scalar_one():
        raise TargetError("Unexpected submission, assignment or document set.")
    with Session(db, join_transaction_mode="rollback_only") as session:
        policy = session.scalar(select(Policy))
        if not policy or not approved(policy) or not policy.verified_by or not policy.verified_at:
            raise TargetError("Unexpected policy binding.")
        for root in (recovery.uploads, recovery.backup):
            if inspect_database(root, session) != {"ok": 10, "missing": 0}:
                raise TargetError("Private storage or backup verification failed.")
    if revision in (HISTORY, SEARCH):
        check_snapshots(db)
    return Evidence(accounts, rows)


def _apply_revision(db: Connection):
    _pinned_step(db, CLAIMS, HISTORY)


def _pinned_step(db: Connection, previous: str, target: str):
    if (previous, target) not in ((CLAIMS, HISTORY), (HISTORY, SEARCH),
                                   (SEARCH, EXTRACTION), (EXTRACTION, VERIFICATION)):
        raise TargetError("Unreviewed step.")
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from alembic.script import ScriptDirectory

    inventory()
    scripts = ScriptDirectory(str(Path(__file__).resolve().parents[2] / "alembic"))
    revision = scripts.get_revision(target)
    context = MigrationContext.configure(db)
    if (scripts.get_heads() != [VERIFICATION] or scripts.get_revision(VERIFICATION).down_revision != EXTRACTION
            or scripts.get_revision(EXTRACTION).down_revision != SEARCH
            or scripts.get_revision(SEARCH).down_revision != HISTORY
            or not revision or revision.down_revision != previous
            or context.get_current_heads() != (previous,) or not db.in_transaction()):
        raise TargetError("Unexpected migration path.")
    with Operations.context(context):
        revision.module.upgrade()
    # Advance only the verified predecessor on the same externally owned transaction.
    changed = db.exec_driver_sql(
        "UPDATE public.alembic_version SET version_num=%s WHERE version_num=%s RETURNING version_num",
        (target, previous),
    ).scalars().all()
    if changed != [target]:
        raise TargetError("Revision update failed.")


def upgrade_history(settings: Settings, recovery: Recovery, *, authorization: str,
                    encrypted: bool):
    return _protected_upgrade(settings, recovery, authorization, encrypted, retrieval=False)


def _protected_upgrade(settings, recovery, authorization, encrypted, *, retrieval):
    from app.core.history_recovery import manifest, private_acl, restore_test

    recovery.require()
    repo = Path(__file__).resolve().parents[3]
    step = (HISTORY, SEARCH) if retrieval else (CLAIMS, HISTORY)
    checkpoint = "backup-before-retrieval-v4" if retrieval else "backup-before-history-v3"
    if (authorization != f"development:{step[0]}->{step[1]}" or not encrypted
            or recovery.checkpoint != checkpoint
            or recovery.uploads != repo / "backend/uploads/claimassist-private"
            or recovery.backup.is_relative_to(repo)):
        raise TargetError("Development approval or recovery evidence missing.")

    def files():
        if manifest(recovery.uploads) != manifest(recovery.backup):
            raise TargetError("Backup differs.")
        for root in (recovery.uploads, recovery.backup):
            private_acl(root)

    files()
    restore_test(recovery.uploads, recovery.backup)
    if retrieval:
        from app.core.retrieval_preservation import search_evidence
        return guarded_step(settings, recovery, lambda db: _pinned_step(db, HISTORY, SEARCH),
                            verify_files=files, search_check=search_evidence)
    return guarded_step(settings, recovery, _apply_revision, verify_files=files)


def guarded_step(settings: Settings, recovery: Recovery, migrate: Callable[[Connection], None], *, verify_files=None, search_check=None):
    """Internal transaction helper for the pinned step."""
    recovery.require()
    inventory()
    previous, target = (HISTORY, SEARCH) if search_check else (CLAIMS, HISTORY)
    inspect = search_check or evidence
    args = list(DEVELOPMENT)
    with verified_connection(args, settings, read_only=True) as direct:
        baseline = inspect(direct, recovery, previous)
        if not search_check and verify_files and baseline.accounts.counts != {
            "users": 4, "auth_sessions": 10, "audit_logs": 12
        }:
            raise TargetError("Account history differs from the approved checkpoint.")

    def compare(db, revision, lock=False):
        if inspect(db, recovery, revision, lock) != baseline:
            raise TargetError("Populated baseline changed.")

    with verified_connection(args, settings, read_only=True, pooled=True) as pooled:
        compare(pooled, previous)
    with verified_connection(args, settings) as db:
        tx = db.get_transaction()
        if tx is None or not tx.is_active:
            raise TargetError("Verified transaction required.")
        try:
            compare(db, previous, True)
            inventory()
            recovery.require()
            if verify_files:
                verify_files()
            migrate(db)
            if not tx.is_active or db.get_transaction() is not tx:
                raise TargetError("Unexpected transaction boundary.")
            compare(db, target)
            if verify_files:
                verify_files()
            recovery.require()
        except BaseException:
            if tx.is_active:
                tx.rollback()
            if verify_files:
                with verified_connection(args, settings, read_only=True) as check:
                    compare(check, previous)
                raise TargetError("Precommit failure. Original state independently verified.") from None
            raise
        try:
            tx.commit()
        except Exception:
            if verify_files:
                db.close()
                with verified_connection(args, settings, read_only=True) as check:
                    actual = check.exec_driver_sql(
                        "SELECT version_num FROM public.alembic_version"
                    ).scalar_one()
                    if actual in (previous, target):
                        compare(check, actual)
                        raise TargetError(f"Commit error. Independently verified {actual}. Stop.") from None
            raise TargetError("Commit uncertain. Inspect independently before any retry.") from None
    try:
        with verified_connection(args, settings, read_only=True) as final:
            compare(final, target)
            if verify_files:
                verify_files()
    except Exception:
        raise TargetError("Committed. Independent verification failed. Keep writers stopped.") from None
    return baseline
