"""Authenticated non-AI intake. Only return explicit public projections."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.tokens import Access
from app.models import BusinessEvent, Claim, ClaimDocument, ClaimRevision, Policy
from app.schemas.intake import Details
from app.schemas.policy import load_policy
from app.services.auth_service import DEVELOPMENT_SCOPE
from app.services.session_service import _active
from app.services.history import record, snapshot
from app.services.storage.base import Metadata, Namespace, Storage, Stored

SOURCE = bytes.fromhex("4f9bbc7c8fecab5dbc4a049efaf1a37852f30e02cb9e0a7dbc14c6a07fecd1d9")
FIXTURE = Path(__file__).resolve().parents[3]/"samples/policies/policy.json"
GROUPS = {"draft": ("draft",), "pending": ("submitted", "processing", "needs_information", "under_review"),
          "reviewed": ("verified", "settled", "declined")}


def utc(value):
    # SQLite's offline mirror returns naive UTC, PostgreSQL returns aware timestamps.
    return value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)


def next_update(row):
    # Windows clock ticks can repeat. Keep the locked row's edit token monotonic.
    return max(datetime.now(timezone.utc), utc(row.updated_at) + timedelta(microseconds=1))


def steward(user, email):
    return bool(email and user.role == "reviewer" and user.active
                and user.scope_id == DEVELOPMENT_SCOPE and user.email == email)


def approved(policy):
    config = load_policy(FIXTURE.read_bytes())
    return (policy.version == config.version and policy.title == config.title
            and policy.limit_amount == config.limit_amount and policy.valid_from == config.valid_from
            and policy.valid_to == config.valid_to and policy.source_hash == SOURCE
            and policy.rules_json == config.rules_json.model_dump(mode="json")
            and policy.index_status in ("pending", "ready"))


def summary(p):
    return dict(id=p.id, title=p.title, version=p.version, valid_from=p.valid_from,
                valid_to=p.valid_to, limit_amount=str(p.limit_amount), verified=bool(p.verified_at),
                index_status=p.index_status, limits=p.rules_json["limits"],
                documents=p.rules_json["documents"], source_verified=True)


def original(row):
    policy = isinstance(row, Policy)
    return Stored(Namespace.POLICY if policy else Namespace.CLAIM, row.storage_key,
                  Metadata(row.size_bytes, row.source_hash if policy else row.sha256, 0))


class Intake:
    def __init__(self, db: Session, access: Access, email: str | None, storage: Storage):
        self.db, self.access, self.email, self.storage = db, access, email, storage

    def actor(self, role=None, *, manage=False, lock=False):
        user, _ = _active(self.db, self.access, DEVELOPMENT_SCOPE, lock=lock)
        if (user.role not in ("applicant", "reviewer") or role and role != user.role
                or manage and not steward(user, self.email)):
            raise HTTPException(403)
        return user

    def policy(self, pid: UUID, *, manage=False, lock=False):
        query = select(Policy).where(Policy.id == pid)
        p = self.db.scalar(query.with_for_update() if lock else query)
        if not p or not approved(p) or not manage and not (p.verified_by and p.verified_at):
            raise HTTPException(404)
        return p

    def catalogue(self, manage=False):
        with self.db.begin():
            self.actor(manage=manage)
            return [summary(p) for p in self.db.scalars(select(Policy).where(Policy.version == 1))
                    if approved(p) and (manage or p.verified_by and p.verified_at)]

    def policy_detail(self, pid, download=False):
        with self.db.begin():
            user = self.actor()
            p = self.policy(pid, manage=steward(user, self.email))
            return self.storage.read(original(p)) if download else summary(p)

    @contextmanager
    def publication(self, namespace, file):
        with self.batch(namespace, [file]) as objects:
            yield objects[0]

    @contextmanager
    def batch(self, namespace, files):
        # Parse outside locks. Clean up only definite failures. A lost commit
        # acknowledgement must never cause deletion of a referenced original.
        objects = []
        committing = False
        try:
            for file in files:
                obj = self.storage.save(namespace, file.file, file.filename or "", file.content_type or "")
                objects.append(obj)
                self.storage.pending(obj)
            with self.db.begin():
                yield objects
                self.db.flush()
                committing = True
        except BaseException as error:
            if not committing or isinstance(error, IntegrityError):
                for obj in objects:
                    self.storage.discard_uncommitted(obj)
                    self.storage.resolved(obj)
            if isinstance(error, IntegrityError):
                raise HTTPException(409) from None
            raise
        else:
            for obj in objects:
                self.storage.resolved(obj)

    def publish(self, file):
        with self.db.begin():
            self.actor(manage=True)
        config = load_policy(FIXTURE.read_bytes())
        with self.publication(Namespace.POLICY, file) as obj:
            actor = self.actor(manage=True, lock=True)
            if obj.metadata.sha256 != SOURCE:
                raise HTTPException(422)
            if self.db.scalar(select(Policy.id).where(Policy.version == config.version)):
                raise HTTPException(409)
            p = Policy(**config.model_dump(exclude={"rules_json"}),
                       rules_json=config.rules_json.model_dump(mode="json"),
                       storage_key=obj.key, size_bytes=obj.metadata.size_bytes,
                       source_hash=SOURCE, index_status="pending")
            self.db.add(p)
            self.db.flush()
            record(self.db, actor, "policy_created", policy_id=p.id)
            return summary(p)

    def verify(self, pid):
        with self.db.begin():
            actor = self.actor(manage=True, lock=True)
            p = self.policy(pid, manage=True, lock=True)
            if p.verified_at or p.verified_by:
                raise HTTPException(409)
            self.storage.read(original(p))
            p.verified_at = datetime.now(timezone.utc)
            p.verified_by = actor.id
            record(self.db, actor, "policy_verified", policy_id=p.id)
            return summary(p)

    def create(self, pid):
        with self.db.begin():
            actor = self.actor("applicant", lock=True)
            self.policy(pid)
            row = Claim(applicant_id=actor.id, scope_id=actor.scope_id, policy_id=pid)
            self.db.add(row)
            self.db.flush()
            record(self.db, actor, "draft_created", row, previous_status=None)
            return self.view(row)

    def claim(self, cid, *, edit=None, lock=False):
        user = self.actor("applicant" if edit else None, lock=lock)
        self.user = user
        allowed = (Claim.applicant_id == user.id if user.role == "applicant" else
                   (Claim.reviewer_id == user.id) & (Claim.applicant_id != user.id)
                   & Claim.status.in_(("submitted", "under_review", "needs_information")))
        query = select(Claim).where(Claim.scope_id == user.scope_id, Claim.id == cid, allowed)
        query = query.execution_options(populate_existing=True)
        row = self.db.scalar(query.with_for_update() if lock else query)
        if not row:
            raise HTTPException(404)
        self.policy(row.policy_id)
        if edit and (row.status != "draft" or utc(row.updated_at).isoformat() != edit.version):
            raise HTTPException(409)
        return row

    def documents(self, row):
        return list(self.db.scalars(select(ClaimDocument).where(
            ClaimDocument.claim_id == row.id, ClaimDocument.scope_id == row.scope_id,
            ClaimDocument.revision == row.revision).order_by(ClaimDocument.created_at)))

    def view(self, row):
        docs = self.documents(row)
        kinds = {d.kind for d in docs}
        return dict(id=row.id, status=row.status, revision=row.revision,
                    history=self.history(row), correction=self.correction(row),
                    version=utc(row.updated_at).isoformat(), submitted_at=row.submitted_at,
                    policy=summary(self.policy(row.policy_id)),
                    requested_amount=str(row.requested_amount) if row.requested_amount else None,
                    treatment_start=row.treatment_start, treatment_end=row.treatment_end,
                    documents=[dict(id=d.id, kind=d.kind) for d in docs],
                    missing=sorted({"claim_form", "hospital_bill", "discharge_summary"}-kinds))

    def detail(self, cid):
        with self.db.begin():
            return self.view(self.claim(cid, lock=True))

    def edit(self, cid, data: Details):
        with self.db.begin():
            row = self.claim(cid, edit=data, lock=True)
            row.requested_amount = Decimal(data.requested_amount) if data.requested_amount else None
            row.treatment_start, row.treatment_end = data.treatment_start, data.treatment_end
            record(self.db, self.user, "fields_updated", row)
            row.updated_at = next_update(row)
            self.db.flush()
            self.db.refresh(row)
            return self.view(row)

    def attach(self, cid, data, file):
        with self.db.begin():
            self.claim(cid, edit=data)
        with self.publication(Namespace.CLAIM, file) as obj:
            row = self.claim(cid, edit=data, lock=True)
            docs = self.documents(row)
            limit = 5 if data.kind == "hospital_bill" else 1
            if sum(d.kind == data.kind for d in docs) >= limit:
                raise HTTPException(409)
            doc = ClaimDocument(scope_id=row.scope_id, claim_id=row.id,
                                      revision=row.revision, kind=data.kind, storage_key=obj.key,
                                      size_bytes=obj.metadata.size_bytes, sha256=obj.metadata.sha256)
            self.db.add(doc)
            self.db.flush()
            record(self.db, self.user, "document_attached", row, document_id=doc.id)
            row.updated_at = next_update(row)
            self.db.flush()
            self.db.refresh(row)
            return self.view(row)

    def submit(self, cid, data):
        with self.db.begin():
            row = self.claim(cid, edit=data, lock=True)
            docs = self.documents(row)
            if (not row.requested_amount or row.requested_amount <= 0 or not row.treatment_start
                    or not row.treatment_end or row.treatment_start > row.treatment_end
                    or not {"claim_form", "hospital_bill"} <= {d.kind for d in docs}):
                raise HTTPException(422)
            for doc in docs:
                self.storage.read(original(doc))
            row.status = "submitted"
            row.submitted_at = row.updated_at = next_update(row)
            snapshot(self.db, row, self.policy(row.policy_id))
            record(self.db, self.user, "submitted", row, previous_status="draft")
            return self.view(row)

    def retrieve(self, cid, did):
        with self.db.begin():
            row = self.claim(cid, lock=True)
            for doc in self.documents(row):
                if doc.id == did:
                    return self.storage.read(original(doc)), doc.kind
            raise HTTPException(404)

    def listing(self, reviewer=False, number=1):
        if not 1 <= number <= 100000:
            raise HTTPException(404)
        with self.db.begin():
            user = self.actor("reviewer" if reviewer else "applicant")
            query = select(Claim).where(Claim.scope_id == user.scope_id)
            if reviewer:
                query = query.where(Claim.status == "submitted", Claim.applicant_id != user.id,
                                    Claim.reviewer_id.is_(None) | (Claim.reviewer_id == user.id))
                groups = {"available": Claim.reviewer_id.is_(None), "assigned": Claim.reviewer_id == user.id}
            else:
                query = query.where(Claim.applicant_id == user.id)
                groups = {k: Claim.status.in_(v) for k, v in GROUPS.items()}
            counts = {name: self.db.scalar(query.where(condition).with_only_columns(
                func.count(Claim.id))) for name, condition in groups.items()}
            rows = []
            for row in self.db.scalars(query.order_by(Claim.updated_at.desc(), Claim.id)
                                       .limit(10).offset((number-1)*10)):
                item = dict(id=row.id, status=row.status, submitted_at=row.submitted_at,
                            available=reviewer and row.reviewer_id is None)
                if not item["available"]:
                    item.update(policy=self.policy(row.policy_id).title,
                                requested_amount=str(row.requested_amount) if row.requested_amount else None,
                                updated=row.updated_at, treatment_start=row.treatment_start,
                                treatment_end=row.treatment_end)
                rows.append(item)
            total = sum(counts.values())
            return dict(counts=counts, total=total, rows=rows, number=number, more=total > number*10)

    def assign(self, cid):
        with self.db.begin():
            user = self.actor("reviewer", lock=True)
            row = self.db.scalar(select(Claim).where(
                Claim.scope_id == user.scope_id, Claim.id == cid, Claim.applicant_id != user.id,
                Claim.status == "submitted").with_for_update().execution_options(populate_existing=True))
            if not row:
                raise HTTPException(404)
            if row.reviewer_id is not None:
                raise HTTPException(409)
            self.policy(row.policy_id)
            row.reviewer_id = user.id
            record(self.db, user, "assigned", row, previous_reviewer=None)
            row.updated_at = next_update(row)
            return self.view(row)

    def assigned(self, cid, version):
        user = self.actor("reviewer", lock=True)
        row = self.claim(cid, lock=True)
        if utc(row.updated_at).isoformat() != version:
            raise HTTPException(409)
        return user, row

    def release(self, cid, data):
        with self.db.begin():
            user, row = self.assigned(cid, data.version)
            if row.status != "submitted":
                raise HTTPException(409)
            row.reviewer_id = None
            row.updated_at = next_update(row)
            record(self.db, user, "released", row, reason=data.reason, previous_reviewer=user.id)
            return {"released": True}

    def request_correction(self, cid, data):
        with self.db.begin():
            user, row = self.assigned(cid, data.version)
            if row.status != "under_review":
                raise HTTPException(409)
            row.status = "needs_information"
            row.reason_code = "correction_requested"
            row.updated_at = next_update(row)
            record(self.db, user, "correction_requested", row, reason=data.reason,
                   requested=data.requested, previous_status="under_review")
            return self.view(row)

    def correctable(self, cid, version, lock=False):
        self.actor("applicant", lock=lock)
        row = self.claim(cid, lock=lock)
        if (row.status != "needs_information" or utc(row.updated_at).isoformat() != version
                or not self.correction(row) or not any(
                    h["revision"] == row.revision for h in self.history(row))):
            raise HTTPException(409)
        return row

    def history(self, row):
        query = select(ClaimRevision).where(
            ClaimRevision.scope_id == row.scope_id, ClaimRevision.claim_id == row.id,
            ClaimRevision.owner_id == row.applicant_id, ClaimRevision.policy_id == row.policy_id,
        ).order_by(ClaimRevision.revision.desc())
        return [dict(revision=r.revision, submitted_at=r.submitted_at, amount=str(r.amount),
                     treatment_start=r.treatment_start, treatment_end=r.treatment_end,
                     policy_version=r.policy_version, origin=r.origin) for r in self.db.scalars(query)]

    def correction(self, row):
        if row.status != "needs_information":
            return None
        event = self.db.scalar(select(BusinessEvent).where(
            BusinessEvent.scope_id == row.scope_id, BusinessEvent.claim_id == row.id,
            BusinessEvent.revision == row.revision, BusinessEvent.subject_id == row.applicant_id,
            BusinessEvent.event_code == "correction_requested"))
        return dict(reason=event.reason, requested=event.requested) if event else None

    def resubmit(self, cid, data, files):
        kinds = [kind for kind, file in files]
        if (set(kinds) != {"claim_form", "hospital_bill", "discharge_summary"}
                or kinds.count("claim_form") != 1 or kinds.count("discharge_summary") != 1
                or kinds.count("hospital_bill") > 5):
            raise HTTPException(422)
        with self.db.begin():
            self.correctable(cid, data.version)
        with self.batch(Namespace.CLAIM, [file for kind, file in files]) as objects:
            row = self.correctable(cid, data.version, lock=True)
            previous = row.reviewer_id
            row.revision += 1
            row.status, row.reason_code, row.reviewer_id = "submitted", None, None
            row.requested_amount = Decimal(data.requested_amount)
            row.treatment_start, row.treatment_end = data.treatment_start, data.treatment_end
            row.submitted_at = row.updated_at = next_update(row)
            for kind, obj in zip(kinds, objects, strict=True):
                doc = ClaimDocument(scope_id=row.scope_id, claim_id=row.id, revision=row.revision,
                                    kind=kind, storage_key=obj.key, size_bytes=obj.metadata.size_bytes,
                                    sha256=obj.metadata.sha256)
                self.db.add(doc)
                self.db.flush()
                record(self.db, self.user, "document_attached", row, document_id=doc.id)
            snapshot(self.db, row, self.policy(row.policy_id))
            record(self.db, self.user, "resubmitted", row, previous_status="needs_information",
                   previous_reviewer=previous)
            return self.view(row)
