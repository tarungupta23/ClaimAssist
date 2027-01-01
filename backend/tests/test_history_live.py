"""Explicitly opt-in, temporary committed fixtures on verified migration-test only."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
from secrets import token_urlsafe
from time import monotonic, sleep
from uuid import uuid4

from fastapi import HTTPException
import pytest
from sqlalchemy import delete, event, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import security, tokens
from app.core.config import Settings
from app.core.migration_review import inventory, verify_schema
from app.core.migration_target import HISTORY, verified_connection
from app.models import (AuditLog, AuthSession, BusinessEvent, Claim, ClaimDocument,
                        ClaimRevision, Policy, User)
from app.schemas.intake import Details, Release, Submit, Upload
from app.services import admin_service, intake
from app.services.history import snapshot
from tests import test_intake as setup
from tests.test_history import correction, replacement, files
from tests.test_postgres_live import assert_empty, live_arguments

ORDER = (BusinessEvent, ClaimRevision, ClaimDocument, Claim, Policy, AuditLog, AuthSession, User)


class Run:
    def __init__(self, target):
        self.target, self.settings = target, Settings()
        self.scope = uuid4()
        self.entries = {model: set() for model in ORDER}
        self.manifest = Path(__file__).resolve().parents[2]/"tmp"/"phase-3.13"/f"{self.scope}.json"
        self.storage = setup.Memory()
        self.password = token_urlsafe(40)

    def remember(self, session, _):
        for row in session.new:
            assert isinstance(row, Policy) or row.scope_id == self.scope
            assert row.id
            self.entries[type(row)].add(row.id)

    def commit(self, conn):
        # Journal exact generated identities before any outer commit, even on lost ACK.
        self.manifest.parent.mkdir(exist_ok=True, parents=True)
        stage = self.manifest.with_suffix(".tmp")
        stage.write_text(json.dumps({m.__tablename__: sorted(map(str, ids))
                                     for m, ids in self.entries.items()}))
        stage.replace(self.manifest)
        conn.commit()

    @contextmanager
    def connection(self):
        with verified_connection(self.target, self.settings) as conn:
            assert conn.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one() == HISTORY
            conn.exec_driver_sql("SET LOCAL lock_timeout = '12s'")
            conn.exec_driver_sql("SET LOCAL statement_timeout = '20s'")
            yield conn

    @contextmanager
    def session(self, conn):
        with Session(conn, join_transaction_mode="create_savepoint", expire_on_commit=False) as db:
            event.listen(db, "after_flush", self.remember)
            yield db

    def prepare(self):
        inventory()
        with self.connection() as conn:
            verify_schema(conn, HISTORY)
            assert_empty(conn)
            with self.session(conn) as db:
                staff, other, owner, _, admin = setup.seed(db, self.storage)
                self.access = [s.access for s in (staff, other, owner, admin)]
                self.email = staff.email
                with db.begin():
                    db.get(User, admin.access.user_id).password_hash = security.hash_password(self.password)
                c = setup.draft([staff, other, owner])
                self.cid, self.pid = c["id"], c["policy"]["id"]
                for kind in ("claim_form", "hospital_bill"):
                    c = owner.attach(self.cid, Upload(version=c["version"], kind=kind), setup.upload(b"fixture"))
                self.did = c["documents"][0]["id"]
                self.version = c["version"]
                # Separate valid pre-snapshot state to exercise the database unique key.
                with db.begin():
                    row = Claim(scope_id=self.scope, applicant_id=owner.access.user_id,
                                policy_id=self.pid, status="submitted", revision=1,
                                requested_amount=100, submitted_at=datetime.now(timezone.utc),
                                treatment_start=c["treatment_start"], treatment_end=c["treatment_end"])
                    db.add(row)
                    db.flush()
                    self.legacy = row.id
            self.commit(conn)

    def flows(self, db):
        return [intake.Intake(db, a, self.email, self.storage) for a in self.access]

    def race(self, label, first, second, expected):
        # Hold the first transaction open. Observe actual PostgreSQL blocking
        # before releasing it. A fast sequential fallback must fail this test.
        with self.connection() as a, self.connection() as b:
            pid = b.exec_driver_sql("SELECT pg_backend_pid()").scalar_one()
            with self.session(a) as db:
                result = first(*self.flows(db))

            def contender():
                try:
                    with self.session(b) as other:
                        second(*self.flows(other))
                except HTTPException as exc:
                    return exc.status_code
                except IntegrityError as exc:
                    return exc.orig.sqlstate
                except tokens.InvalidAccess:
                    return 401
                return 200

            with ThreadPoolExecutor(max_workers=1) as worker:
                future = worker.submit(contender)
                try:
                    deadline = monotonic()+9
                    while not a.scalar(text("SELECT pg_backend_pid() = ANY(pg_blocking_pids(:pid))"), {"pid":pid}):
                        assert not future.done() and monotonic() < deadline
                        sleep(0.05)
                    self.commit(a)
                    assert future.result(timeout=25) == expected
                finally:
                    a.rollback()
            print(label, "lock wait observed and outcome checked")
            return result

    def exercise(self):
        cid = self.cid
        def edit(a,b,o,m):
            return o.edit(cid, Details(version=self.version, requested_amount="9000.00",
                          treatment_start="2026-04-01", treatment_end="2026-04-02"))
        updated = self.race("draft", edit, edit, 409)

        def submit(a,b,o,m):
            return o.submit(cid, Submit(version=updated["version"], confirm="yes"))
        self.race("submit", submit, submit, 409)
        assigned = self.race("assign", lambda a,b,o,m: a.assign(cid),
                             lambda a,b,o,m: b.assign(cid), 409)
        self.race("release", lambda a,b,o,m: a.release(cid, Release(
            version=assigned["version"], confirm="yes", reason="conflict")),
            lambda a,b,o,m: a.retrieve(cid, self.did), 404)

        def snap(a,b,o,m):
            with o.db.begin():
                snapshot(o.db, o.db.get(Claim,self.legacy), o.db.get(Policy,self.pid))
        self.race("snapshot", snap, snap, "23505")
        with self.connection() as conn:
            with self.session(conn) as db:
                a,b,o,m = self.flows(db)
                b.assign(cid)
                with db.begin():
                    self.stamp = db.get(User,b.access.user_id).updated_at.isoformat()
            self.commit(conn)

        def disable(a,b,o,m):
            assert admin_service.change(m.db,m.access,self.scope,b.access.user_id,
                                        "disable",self.password,self.stamp)
        self.race("deactivate",disable,lambda a,b,o,m: b.retrieve(cid,self.did),401)
        with self.connection() as conn:
            with self.session(conn) as db:
                a,b,o,m = self.flows(db)
                a.assign(cid)
                with db.begin():
                    db.get(Claim,cid).status = "under_review"  # isolated fixture only
                a.request_correction(cid, correction(a.detail(cid)["version"]))
                data = replacement(o.detail(cid)["version"])
            self.commit(conn)

        def replace(a,b,o,m):
            return o.resubmit(cid, data, files())
        self.race("resubmit", replace, replace, 409)
        with self.connection() as conn:
            codes = list(conn.scalars(select(BusinessEvent.event_code).where(BusinessEvent.claim_id==cid)))
            for code in ("submitted","released","correction_requested","assignment_removed","resubmitted"):
                assert codes.count(code) == 1
            assert codes.count("assigned")==3 and codes.count("fields_updated")==2
            assert codes.count("document_attached")==5
            assert sorted(conn.scalars(select(ClaimRevision.revision).where(ClaimRevision.claim_id==cid)))==[1,2]
            assert conn.execute(select(Claim.revision,Claim.reviewer_id,Claim.status)
                                .where(Claim.id==cid)).one()==(2,None,"submitted")

    def cleanup(self):
        if any(self.entries.values()):
            with self.connection() as conn:
                for model in ORDER:
                    ids = self.entries[model]
                    if not ids:
                        continue
                    predicate = model.id.in_(ids)
                    if model is Policy:
                        predicate &= (Policy.source_hash == intake.SOURCE) & (Policy.version == 1)
                    else:
                        predicate &= model.scope_id == self.scope
                    found = set(conn.scalars(select(model.id).where(predicate).with_for_update()))
                    if found:
                        removed = set(conn.scalars(delete(model).where(predicate).returning(model.id)))
                        assert removed == found
                conn.commit()
        with verified_connection(self.target, self.settings, read_only=True) as conn:
            assert_empty(conn)
            print("All eight tables empty")


def test_history_races(request, monkeypatch):
    target = live_arguments(request.config.getoption("--live-target"))
    if not request.config.getoption("--history-races"):
        pytest.skip("Requires explicit temporary committed fixture opt-in")
    run = Run(target)
    monkeypatch.setattr(intake, "DEVELOPMENT_SCOPE", run.scope)
    monkeypatch.setattr(setup, "SCOPE", run.scope)
    try:
        try:
            run.prepare()
            run.exercise()
        finally:
            run.cleanup()
    except Exception as exc:
        import traceback
        print(type(exc).__name__, getattr(getattr(exc, "orig", None), "sqlstate", None),
              [x.lineno for x in traceback.extract_tb(exc.__traceback__) if x.filename == __file__])
        pytest.fail("Guarded race or cleanup check failed", pytrace=False)
