from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models import BusinessEvent, Claim, ClaimRevision, ClaimDocument
from app.schemas.intake import Correction, Release, Replacement, Submit, Upload
from tests.test_intake import draft, flows, upload


def submitted(flows):
    owner = flows[2]
    row = draft(flows)
    for kind in ("claim_form", "hospital_bill"):
        row = owner.attach(row["id"], Upload(kind=kind, version=row["version"]), upload(b"before"))
    return owner.submit(row["id"], Submit(version=row["version"], confirm="yes"))


def test_release(flows):
    a, b, owner, _, admin = flows
    cid = submitted(flows)["id"]
    view = a.assign(cid)
    data = Release(version=view["version"], confirm="yes", reason="workload")
    for denied in (b, owner, admin):
        with pytest.raises(HTTPException):
            denied.release(cid, data)
    a.release(cid, data)
    assert b.listing(True)["counts"]["available"] == 1
    b.assign(cid)
    with pytest.raises(HTTPException):
        a.detail(cid)
    with a.db.begin():
        events = list(a.db.scalars(select(BusinessEvent)))
        assert {e.event_code for e in events} >= {"policy_created","policy_verified","submitted",
            "draft_created","fields_updated","document_attached","assigned","released"}
        released = next(e for e in events if e.event_code == "released")
        assert released.previous_reviewer == a.access.user_id and not released.new_reviewer


def correction(version):
    return Correction(version=version, confirm="yes", reason="missing_information",
                      requested="discharge_summary")


def replacement(version):
    return Replacement(version=version, confirm="yes", requested_amount="100.00",
                       treatment_start="2026-02-01", treatment_end="2026-02-02")


def files():
    return [(kind, upload(b"replacement")) for kind in ("claim_form","hospital_bill","discharge_summary")]


def test_correction(flows):
    staff, other, owner, peer, admin = flows
    cid = submitted(flows)["id"]
    view = staff.assign(cid)
    with pytest.raises(HTTPException):
        staff.request_correction(cid, correction(view["version"]))
    with staff.db.begin():
        staff.db.get(Claim,cid).status = "under_review"  # isolated valid-state fixture
    for denied in (owner, other, admin):
        with pytest.raises(HTTPException):
            denied.request_correction(cid, correction(view["version"]))
    staff.request_correction(cid, correction(staff.detail(cid)["version"]))
    state = owner.detail(cid)
    assert state["correction"]["requested"] == "discharge_summary"
    data = replacement(state["version"])
    for denied in (peer, other, staff):
        with pytest.raises(HTTPException):
            denied.resubmit(cid, data, files())
    with pytest.raises(HTTPException):
        owner.resubmit(cid, data, files()[:2])
    new = owner.resubmit(cid, data, files())
    assert new["revision"] == 2 and new["status"] == "submitted" and not new["correction"]
    assert [r["amount"] for r in new["history"]] == ["100.00","26000.01"]
    with pytest.raises(HTTPException):
        owner.resubmit(cid, data, files())
    with pytest.raises(HTTPException):
        staff.detail(cid)
    with owner.db.begin():
        old = list(owner.db.scalars(select(ClaimDocument).where(ClaimDocument.revision==1)))
        assert len(old)==2 and all(owner.storage.data[d.storage_key]==b"before" for d in old)
        assert owner.db.get(Claim,cid).reviewer_id is None


@pytest.mark.parametrize("model", [ClaimRevision, BusinessEvent])
def test_immutable(flows, model):
    submitted(flows)
    db = flows[0].db
    with pytest.raises(ValueError, match="append-only"), db.begin():
        db.delete(db.scalar(select(model)))
    with db.begin():
        assert db.scalar(select(model)) is not None


@pytest.mark.parametrize("reason", ["", "arbitrary text", "missing_information"])
def test_controlled(reason):
    with pytest.raises(ValueError):
        Release(reason=reason, confirm="yes", version="1")

def test_inspection(tmp_path):
    from app.services.storage.base import Namespace, Stored, Metadata
    from app.services.storage.inspection import inspect
    from hashlib import sha256
    from uuid import uuid4

    for name in ("claim","policy","validation"):
        (tmp_path/name).mkdir()
    items = [Stored(Namespace.CLAIM, uuid4(), Metadata(1, sha256(b"a").digest(), 1)) for _ in range(4)]
    for item, content in zip(items, [b"a", b"b", b"cc"]):
        (tmp_path/"claim"/item.key.hex).write_bytes(content)
    for name in ("policy/extra", "validation/item.pending", "validation/temp"):
        (tmp_path/name).write_bytes(b"synthetic")
    before = list(tmp_path.rglob("*"))
    assert inspect(tmp_path, items) == dict(ok=1, checksum_mismatch=1, size_mismatch=1,
                                            unexpected=1, pending=1, temporary=1, missing=1)
    assert list(tmp_path.rglob("*")) == before

def test_version_advances_on_repeated_clock_tick(flows, monkeypatch):
    from app.services import intake
    from datetime import datetime
    owner = flows[2]
    c = draft(flows)

    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.fromisoformat(c["version"])

    monkeypatch.setattr(intake, "datetime", Frozen)
    edit = intake.Details(version=c["version"], requested_amount="9000")
    assert owner.edit(c["id"], edit)["version"] > c["version"]
    with pytest.raises(HTTPException):
        owner.edit(c["id"], edit)


def test_duplicate_snapshot(flows):
    from app.services.history import snapshot
    from sqlalchemy.exc import IntegrityError
    from app.models import Policy
    state = submitted(flows)
    db = flows[2].db
    with pytest.raises(IntegrityError), db.begin():
        row = db.get(Claim, state["id"])
        snapshot(db, row, db.get(Policy, row.policy_id))
    assert len(flows[2].detail(state["id"])["history"]) == 1


@pytest.mark.parametrize("action", ["disable", "applicant"])
def test_revocation_and_events(flows, monkeypatch, action):
    from app.services import admin_service
    from app.models import User, AuditLog
    from app.core import tokens
    reviewer, peer, owner, _, admin = flows
    cid = submitted(flows)["id"]
    reviewer.assign(cid)
    monkeypatch.setattr(admin_service.security, "verify_password", lambda *args: True)
    with admin.db.begin():
        user = admin.db.get(User, reviewer.access.user_id)
        version, scope = user.updated_at.isoformat(), user.scope_id
    assert admin_service.change(admin.db, admin.access, scope, user.id, action, "synthetic", version)
    with pytest.raises(tokens.InvalidAccess):
        reviewer.detail(cid)
    with admin.db.begin():
        assert admin.db.get(Claim, cid).reviewer_id is None
        assert admin.db.scalar(select(AuditLog)).actor_id == admin.access.user_id
        e = admin.db.scalar(select(BusinessEvent).where(BusinessEvent.event_code=="assignment_removed"))
        assert e.previous_reviewer == user.id and e.new_reviewer is None
    peer.assign(cid)


def test_event_failure_rolls_back_assignment(flows):
    from sqlalchemy import event
    state = submitted(flows)
    reviewer = flows[0]
    def fail(session, *args):
        if any(isinstance(obj, BusinessEvent) for obj in session.new):
            raise RuntimeError("audit failure")
    event.listen(reviewer.db, "before_flush", fail)
    with pytest.raises(RuntimeError):
        reviewer.assign(state["id"])
    with reviewer.db.begin():
        assert reviewer.db.get(Claim,state["id"]).reviewer_id is None
        assert reviewer.db.scalar(select(BusinessEvent).where(BusinessEvent.event_code=="assigned")) is None


def test_batch_failure_preserves_original(flows, monkeypatch):
    staff, _, owner, *_ = flows
    cid = submitted(flows)["id"]
    staff.assign(cid)
    with staff.db.begin():
        staff.db.get(Claim,cid).status = "under_review"
    staff.request_correction(cid,correction(staff.detail(cid)["version"]))
    version = owner.detail(cid)["version"]
    before = dict(owner.storage.data)
    save = owner.storage.save
    def fail(*args):
        if len(owner.storage.data) > len(before):
            raise RuntimeError("second file rejected")
        return save(*args)
    monkeypatch.setattr(owner.storage,"save",fail)
    with pytest.raises(RuntimeError):
        owner.resubmit(cid,replacement(version),files())
    assert owner.storage.data == before and not owner.storage.markers
    assert owner.detail(cid)["revision"] == 1
