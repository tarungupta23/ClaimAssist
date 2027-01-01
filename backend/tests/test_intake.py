"""SQLite mirrors columns only. PostgreSQL enforces the real constraints separately."""
from datetime import datetime, timezone
from io import BytesIO
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import UniqueConstraint, Column, JSON, MetaData, Table, create_engine, event, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core import csrf, tokens
from app.models import BusinessEvent, ClaimRevision, AuditLog, AuthSession, Claim, ClaimDocument, Policy, User
from app.services.auth_service import DEVELOPMENT_SCOPE as SCOPE
from app.services.intake import Intake, SOURCE, approved
from app.services.storage.base import Metadata, Stored
from tools.policy import PDF


def mirror():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    meta = MetaData()
    for model in (User, AuthSession, AuditLog, Claim, ClaimDocument, Policy, BusinessEvent, ClaimRevision):
        Table(model.__tablename__, meta, *[
            Column(c.name, JSON() if isinstance(c.type, JSONB) else c.type,
                   primary_key=c.primary_key, server_default=c.server_default)
            for c in model.__table__.columns])
    meta.tables["claim_revisions"].append_constraint(UniqueConstraint("claim_id", "revision"))
    meta.create_all(engine)
    return engine


def restore_zone(session, instance):
    if isinstance(instance, AuthSession):
        instance.expires_at = instance.expires_at.replace(tzinfo=timezone.utc)


class Memory:
    def __init__(self):
        self.data = {}
        self.markers = set()

    def pending(self, obj):
        self.markers.add(obj.key)

    def resolved(self, obj):
        self.markers.discard(obj.key)

    def save(self, ns, stream, *args):
        from hashlib import sha256
        data = stream.read()
        obj = Stored(ns, uuid4(), Metadata(len(data), sha256(data).digest(), 1))
        self.data[obj.key] = data
        return obj

    def read(self, obj):
        return self.data[obj.key]

    def discard_uncommitted(self, obj):
        self.data.pop(obj.key)


def upload(raw):
    return SimpleNamespace(file=BytesIO(raw), filename="sample.pdf", content_type="application/pdf")


def seed(db, storage):
    flows = []
    with db.begin():
        for i, role in enumerate(("reviewer", "reviewer", "applicant", "applicant", "admin")):
            now = tokens.now()
            access = tokens.Access(uuid4(), uuid4(), now, now+900)
            user = User(id=access.user_id, email=f"demo{i}@example.test", scope_id=SCOPE,
                        password_hash="nonlogin", role=role, active=True)
            db.add(user)
            db.flush()
            db.add(AuthSession(id=access.session_id, scope_id=SCOPE, user_id=user.id,
                               created_at=datetime.fromtimestamp(now, timezone.utc),
                               expires_at=datetime.fromtimestamp(access.expires, timezone.utc),
                               csrf_digest=csrf.digest("a"*43)))
            flows.append(Intake(db, access, "demo0@example.test", storage))
    return flows


@pytest.fixture
def flows():
    with Session(mirror(), expire_on_commit=False) as db:
        event.listen(db, "loaded_as_persistent", restore_zone)
        yield seed(db, Memory())


def test_policy(flows):
    staff, normal, owner, _, admin = flows
    for denied in (normal, owner, admin):
        with pytest.raises(HTTPException):
            denied.publish(upload(PDF.read_bytes()))
    with pytest.raises(HTTPException):
        staff.publish(upload(b"wrong"))
    assert not staff.storage.data
    pid = staff.publish(upload(PDF.read_bytes()))["id"]
    assert not owner.catalogue()
    with pytest.raises(HTTPException):
        owner.policy_detail(pid, True)
    with pytest.raises(HTTPException):
        staff.publish(upload(PDF.read_bytes()))
    assert len(staff.storage.data) == 1
    assert staff.verify(pid)["index_status"] == "pending"
    assert owner.catalogue()[0]["verified"]
    assert owner.policy_detail(pid, True) == PDF.read_bytes()
    with pytest.raises(HTTPException):
        staff.verify(pid)
    with staff.db.begin():
        p = staff.db.get(Policy, pid)
        assert p.source_hash == SOURCE
        p.rules_json = {}
        assert not approved(p)

from app.schemas.intake import Details, Submit, Upload


def draft(flows):
    staff, _, applicant, *_ = flows
    pid = staff.publish(upload(PDF.read_bytes()))["id"]
    staff.verify(pid)
    c = applicant.create(pid)
    return applicant.edit(c["id"], Details(version=c["version"], requested_amount="26000.01",
                          treatment_start="2026-05-01", treatment_end="2026-05-02"))


def test_submit(flows):
    staff, other, owner, peer, admin = flows
    c = draft(flows)
    cid = c["id"]
    for denied in (staff, peer, admin):
        with pytest.raises(HTTPException):
            denied.detail(cid)
    for kind in ("hospital_bill", "hospital_bill", "claim_form"):
        with pytest.raises(HTTPException):
            owner.submit(cid, Submit(version=c["version"], confirm="yes"))
        c = owner.attach(cid, Upload(version=c["version"], kind=kind), upload(b"synthetic"))
    submit = Submit(version=c["version"], confirm="yes")
    assert owner.submit(cid, submit)["missing"] == ["discharge_summary"]
    with pytest.raises(HTTPException):
        owner.submit(cid, submit)
    assert owner.listing()["counts"]["pending"] == 1
    assert peer.listing()["total"] == 0
    assert other.listing(True)["rows"][0]["available"]
    staff.assign(cid)
    with pytest.raises(HTTPException):
        other.assign(cid)
    did = c["documents"][0]["id"]
    assert staff.retrieve(cid, did)[0] == b"synthetic"
    for denied in (admin, other, peer):
        with pytest.raises(HTTPException):
            denied.retrieve(cid, did)

@pytest.mark.parametrize("amount", ["0", "-2", "NaN", "Infinity", "1.001", "1e4", "1234567890123"])
def test_amount(amount):
    with pytest.raises(ValueError):
        Details(version="v", requested_amount=amount)


@pytest.mark.parametrize("bad", [{"reviewer_id": "x"}, {"status": "submitted"},
                                  {"scope_id": "x"}, {"applicant_id": "x"},
                                  {"treatment_start": "2026-05-01"},
                                  {"treatment_start": "2026-05-03", "treatment_end": "2026-05-01"}])
def test_draft_fields(bad):
    with pytest.raises(ValueError):
        Details(version="v", **bad)


def test_missing_bill_stale_and_cleanup(flows, monkeypatch):
    owner = flows[2]
    c = draft(flows)
    cid = c["id"]
    first = Upload(version=c["version"], kind="claim_form")
    c = owner.attach(cid, first, upload(b"a"))
    with pytest.raises(HTTPException):
        owner.edit(cid, Details(version=first.version))
    with pytest.raises(HTTPException):
        owner.submit(cid, Submit(version=c["version"], confirm="yes"))
    with pytest.raises(HTTPException):
        owner.attach(cid, Upload(version=c["version"], kind="claim_form"), upload(b"b"))
    assert len(owner.storage.data) == 2
    old_flush = owner.db.flush

    def fail(*args, **kwargs):
        if owner.db.new:
            raise RuntimeError
        return old_flush(*args, **kwargs)
    monkeypatch.setattr(owner.db, "flush", fail)
    with pytest.raises(RuntimeError):
        owner.attach(cid, Upload(version=c["version"], kind="hospital_bill"), upload(b"c"))
    assert len(owner.storage.data) == 2


def test_scope_and_revocation(flows):
    owner = flows[2]
    row = draft(flows)
    with owner.db.begin():
        owner.db.get(Claim, row["id"]).scope_id = uuid4()
    with pytest.raises(HTTPException):
        owner.detail(row["id"])
    with owner.db.begin():
        owner.db.get(User, owner.access.user_id).active = False
    with pytest.raises(tokens.InvalidAccess):
        owner.listing()


def test_steward_default(flows):
    staff = flows[0]
    staff.email = None
    with pytest.raises(HTTPException):
        staff.catalogue(True)


def test_http(flows, monkeypatch):
    from app.main import create_app
    from app.core.database import get_db
    from app.core import cookies
    from app.routers import intake
    from tests.test_auth_core import enabled
    from fastapi.testclient import TestClient
    staff, other, owner, peer, admin = flows
    settings = enabled(policy_steward_email=staff.email)
    app = create_app(settings)
    app.dependency_overrides[get_db] = lambda: staff.db
    monkeypatch.setattr(intake, "storage", lambda: staff.storage)
    with TestClient(app, base_url=settings.app_origin, client=("127.0.0.1", 9000)) as client:
        client.headers["Origin"] = settings.app_origin
        root = "/api/v1"
        def login(flow):
            client.cookies.set(cookies.name(settings, "access"), tokens.issue(settings, flow.access))
            client.cookies.set(cookies.name(settings, "companion"), "a"*43)
        assert client.get(root+"/claims").status_code == 401
        login(staff)
        assert client.post(root+"/claims", json={}).status_code == 403
        assert client.post(root+"/policies", files={"file": ("x.pdf", b"a")}).status_code == 403
        client.headers["X-CSRF-Token"] = "a"*43
        response = client.post(root+"/policies", data={"configuration":"CSHP-2026-v1"},
                               files={"file": ("x.pdf", PDF.read_bytes(), "application/pdf")})
        assert response.status_code == 200
        pid = response.json()["id"]
        assert client.post(root+f"/policies/{pid}/verify", json={"confirm":"yes"}).status_code == 200
        login(owner)
        response = client.post(root+"/claims", json={"policy_id":pid})
        assert response.status_code == 200
        c = response.json()
        assert "storage_key" not in response.text and "scope_id" not in response.text
        path = root+"/claims/"+c["id"]
        assert client.post(path+"/documents", content=b"x"*5_016_385,
                           headers={"Content-Type":"multipart/form-data; boundary=demo"}).status_code == 413
        assert client.post(path+"/submit", json={"version":c["version"], "confirm":"yes"}).status_code == 422
        login(peer)
        assert client.get(path).status_code == 404
        login(admin)
        assert client.get(path).status_code == 403


def test_commit_acknowledgement_lost(flows):
    staff = flows[0]

    def interrupted(session):
        raise RuntimeError("commit acknowledgement lost")

    event.listen(staff.db, "after_commit", interrupted, once=True)
    from app.services.storage.base import Namespace
    with pytest.raises(RuntimeError):
        with staff.publication(Namespace.CLAIM, upload(b"synthetic")):
            pass
    assert staff.storage.markers and staff.storage.markers == set(staff.storage.data)


def test_locked_submission_and_parent(flows):
    staff, alternate, owner, peer, admin = flows
    c = draft(flows)
    cid = c["id"]
    second = owner.create(c["policy"]["id"])
    for kind in ("claim_form", "hospital_bill"):
        c = owner.attach(cid, Upload(version=c["version"], kind=kind), upload(b"test"))
    did = c["documents"][0]["id"]
    with pytest.raises(HTTPException):
        owner.retrieve(second["id"], did)
    c = owner.submit(cid, Submit(version=c["version"], confirm="yes"))
    for action in (lambda: owner.edit(cid, Details(version=c["version"])),
                   lambda: owner.attach(cid, Upload(version=c["version"], kind="hospital_bill"),
                                        upload(b"new"))):
        with pytest.raises(HTTPException) as refused:
            action()
        assert refused.value.status_code == 409
    with owner.db.begin():
        owner.db.get(User, owner.access.user_id).role = "reviewer"
    with pytest.raises(HTTPException):
        owner.assign(cid)
    staff.assign(cid)
    with staff.db.begin():
        staff.db.get(User, staff.access.user_id).role = "applicant"
    with pytest.raises(HTTPException):
        staff.retrieve(cid, did)
    assert not staff.storage.markers


def test_claim_upload_limits(flows):
    c = draft(flows)
    owner = flows[2]
    for _ in range(5):
        c = owner.attach(c["id"], Upload(version=c["version"], kind="hospital_bill"), upload(b"x"))
    with pytest.raises(HTTPException):
        owner.attach(c["id"], Upload(version=c["version"], kind="hospital_bill"), upload(b"x"))
    assert len(c["documents"]) == 5 and not owner.storage.markers
