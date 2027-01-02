"""One owner-confirmed development window. Default is read-only."""
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
import sys
import subprocess

from alembic.script import ScriptDirectory
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.history_preservation import Recovery, check_snapshots, evidence, _pinned_step
from app.core.history_recovery import manifest, private_acl, restore_test
from app.core.migration_review import catalog_signature, inventory, tables_at
from app.core.migration_target import (
    INITIAL, CLAIMS, HISTORY, SEARCH, EXTRACTION, VERIFICATION, DEVELOPMENT,
    TargetError, verified_connection,
)
from app.core.retrieval_preservation import verify_index_schema
from app.models import Claim, Policy, PolicyChunk, ClaimExtraction, ClaimCheck, CheckCitation
from app.services.embedding import MiniLM
from app.services.retrieval import corpus, current, rank, Target
from app.services.auth_service import DEVELOPMENT_SCOPE

ROOT = Path("D:/ClaimAssist/backend")
WINDOW = Recovery("backup-before-verification-v6", datetime.fromisoformat("2027-01-02T23:11:13+05:30"),
                  ROOT / "uploads/claimassist-private",
                  Path("D:/ClaimAssist-Backups/before-history-v3/claimassist-private"),
                  parent_confirmed=True, backup_confirmed=True, writes_stopped=True)
MODEL = MiniLM()
CHAIN = (INITIAL, CLAIMS, HISTORY, SEARCH, EXTRACTION, VERIFICATION)


def require(ok, reason):
    if not ok:
        raise TargetError(reason)


def source():
    inventory()
    scripts = ScriptDirectory(str(ROOT / "alembic"))
    require(Path(__file__).resolve().parents[1] == ROOT and scripts.get_heads() == [VERIFICATION]
            and tuple(r.revision for r in scripts.walk_revisions()) == CHAIN[::-1], "Source mismatch.")


def local_gate():
    script = r"""
$ErrorActionPreference = 'Stop'
$volume = (New-Object -ComObject Shell.Application).NameSpace('D:\').Self
if ($volume.ExtendedProperty('System.Volume.BitLockerProtection') -ne 1) {exit 1}
if ([Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port -contains 8000) {exit 1}
"""
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                            timeout=15, capture_output=True)
    require(result.returncode == 0, "Check BitLocker and stopped server.")


def files():
    local_gate()
    WINDOW.require()
    original = manifest(WINDOW.uploads)
    require(original == manifest(WINDOW.backup), "Backup mismatch.")
    for root in (WINDOW.uploads, WINDOW.backup):
        private_acl(root)
    return original


def inspect(db, revision, lock=False):
    require(revision in CHAIN[-3:], "Unsupported revision.")
    saved = evidence(db, WINDOW, revision, lock)
    check_snapshots(db)
    verify_index_schema(db)
    require(db.exec_driver_sql("""
        SELECT NOT EXISTS (SELECT FROM pg_stat_activity WHERE datname=current_database()
            AND pid<>pg_backend_pid() AND xact_start IS NOT NULL)
        AND NOT EXISTS (SELECT FROM public.policy_chunks WHERE vector_dims(embedding)<>384
            OR abs(vector_norm(embedding)-1)>=0.0001
            OR search_vector IS DISTINCT FROM to_tsvector('english', retrieval))
    """).scalar_one(), "Unexpected activity or index drift.")
    with Session(db, join_transaction_mode="rollback_only") as session:
        policy = session.scalars(select(Policy)).one()
        claims = session.scalars(select(Claim)).all()
        require(len(claims) == 3 and all(c.policy_id == policy.id for c in claims), "Claim mismatch.")
        expected = corpus(MODEL)
        rows = session.scalars(select(PolicyChunk).order_by(PolicyChunk.position)).all()
        require(current(session, policy, expected) and len(rows) == len(expected) == 77
                and all(all(getattr(row, k) == v for k, v in asdict(chunk).items())
                        for row, chunk in zip(rows, expected)), "Policy manifest drift.")
        target = Target(policy.id, policy.version, DEVELOPMENT_SCOPE)
        require(rank(session, target, expected, "hospital", None, 1), "Keyword lookup failed.")
        for model in (ClaimExtraction, ClaimCheck, CheckCitation):
            if model.__tablename__ in tables_at(revision):
                require(session.scalar(select(model).limit(1)) is None, "Nonempty addition.")
    history = tuple(tuple(db.exec_driver_sql(
        f"SELECT sha256(convert_to(to_jsonb(r)::text,'UTF8')) FROM public.{table} r ORDER BY {key}"
    ).scalars()) for table, key in (("claim_revisions", "id"), ("business_events", "id"),
                                    ("policy_chunks", "chunk_key")))
    require(tuple(map(len, history)) == (3, 0, 77), "Unexpected history.")
    return saved, history, catalog_signature(db, tables_at(SEARCH))


def report(revision, snapshot):
    saved, history, _ = snapshot
    counts = dict(zip(tables_at(SEARCH), map(len, saved.accounts.rows + saved.business + history)))
    counts.update(dict.fromkeys(tables_at(revision)[9:], 0))
    print(revision, counts, "vector", saved.accounts.vector, flush=True)


def steps(db, compare):
    tx = db.get_transaction()
    require(tx and tx.is_active and db.dialect.name == "postgresql", "Transaction required.")
    compare(db, SEARCH, True)
    for previous, target in ((SEARCH, EXTRACTION), (EXTRACTION, VERIFICATION)):
        source()
        WINDOW.require()
        _pinned_step(db, previous, target)
        require(tx.is_active and db.get_transaction() is tx, "Transaction changed.")
        compare(db, target)
    return tx


def run(apply=False):
    source()
    original = files()
    if apply:
        restore_test(WINDOW.uploads, WINDOW.backup)
        print("Restore and cleanup passed.", flush=True)
    settings = Settings()

    def connect(pooled=False):
        return verified_connection(list(DEVELOPMENT), settings, read_only=True, pooled=pooled,
                                   consistent=True)

    with connect() as db:
        baseline = inspect(db, SEARCH)
        report(SEARCH, baseline)

    def compare(db, revision, lock=False):
        snapshot = inspect(db, revision, lock)
        require(snapshot == baseline, "Protected data or catalog changed.")
        require(files() == original, "File drift.")
        report(revision, snapshot)

    with connect(True) as db:
        compare(db, SEARCH)
    if not apply:
        return
    stage = "precommit"
    try:
        with verified_connection(list(DEVELOPMENT), settings) as db:
            tx = steps(db, compare)
            source()
            WINDOW.require()
            stage = "commit"
            tx.commit()
            stage = "committed"
    except BaseException:
        # Closing the connection rolls back any open transaction before inspection.
        print(stage, "failure. No retry.", flush=True)
        with connect() as check:
            actual = check.exec_driver_sql("SELECT version_num FROM public.alembic_version").scalar_one()
            require(actual in (SEARCH, VERIFICATION), "Unexpected persistent revision.")
            compare(check, actual)
        raise TargetError("Independent state verified. Stop.") from None
    print("Committed. Checking fresh direct and pooled connections.", flush=True)
    for pooled in (False, True):
        with connect(pooled) as db:
            compare(db, VERIFICATION)
    source()
    print("Persistent verification passed.")


if __name__ == "__main__":
    try:
        require(sys.argv[1:] in ([], ["--apply-confirmed-v6"]), "Unexpected arguments.")
        run(len(sys.argv) == 2)
    except Exception as exc:
        print(str(exc) if isinstance(exc, TargetError) else type(exc).__name__)
        sys.exit(1)
