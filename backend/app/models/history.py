"""Append-only service history. No documents or free-form messages."""
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index,
                        Numeric, UniqueConstraint, event)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from .common import ScopedRecord


def scoped(column: str, parent: str = "users"):
    return ForeignKeyConstraint(["scope_id", column], [parent+".scope_id", parent+".id"],
                                ondelete="RESTRICT", onupdate="RESTRICT")


class ClaimRevision(ScopedRecord, Base):
    __tablename__ = "claim_revisions"
    __table_args__ = (
        scoped("claim_id", "claims"), scoped("owner_id"),
        UniqueConstraint("claim_id", "revision"),
        CheckConstraint("revision > 0 AND policy_version > 0", name="versions"),
        CheckConstraint("amount > 0 AND amount < 'Infinity'::numeric", name="amount"),
        CheckConstraint("treatment_end >= treatment_start", name="dates"),
        CheckConstraint("origin IN ('submission','migration')", name="origin"),
        Index(None, "scope_id", "owner_id"),
    )
    claim_id: Mapped[UUID]
    revision: Mapped[int]
    owner_id: Mapped[UUID]
    policy_id: Mapped[UUID] = mapped_column(ForeignKey("policies.id", ondelete="RESTRICT"))
    policy_version: Mapped[int]
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    treatment_start: Mapped[date]
    treatment_end: Mapped[date]
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    origin: Mapped[str]


class BusinessEvent(ScopedRecord, Base):
    __tablename__ = "business_events"
    __table_args__ = (
        scoped("actor_id"), scoped("subject_id"), scoped("previous_reviewer"),
        scoped("new_reviewer"), scoped("claim_id", "claims"),
        CheckConstraint("event_code IN ('policy_created','policy_verified','draft_created',"
                        "'fields_updated','document_attached','submitted','assigned','released',"
                        "'assignment_removed','correction_requested','resubmitted','role_changed')",
                        name="event"),
        CheckConstraint("reason IN ('workload','conflict','deactivation','role_change',"
                        "'missing_information','clarification')", name="reason"),
        CheckConstraint("(event_code = 'role_changed') = (policy_id IS NULL) AND "
                        "(event_code IN ('role_changed','policy_created','policy_verified')) "
                        "= (claim_id IS NULL) AND (claim_id IS NULL) = (revision IS NULL) "
                        "AND (revision IS NULL OR revision > 0)", name="context"),
        CheckConstraint("(event_code='document_attached') = (document_id IS NOT NULL)", name="document"),
        CheckConstraint("(event_code='correction_requested') = (requested IS NOT NULL) AND "
                        "requested IN ('claim_form','hospital_bill','discharge_summary',"
                        "'requested_amount','treatment_dates')", name="request"),
        CheckConstraint("(event_code='role_changed' AND old_role IS NOT NULL AND new_role IS NOT NULL "
                        "AND old_role IN ('applicant','reviewer') AND new_role IN ('applicant','reviewer') "
                        "AND old_role <> new_role) OR (event_code <> 'role_changed' AND old_role IS NULL "
                        "AND new_role IS NULL)", name="roles"),
        CheckConstraint("previous_status IN ('draft','submitted','under_review','needs_information') "
                        "AND new_status IN ('draft','submitted','under_review','needs_information')",
                        name="states"),
        CheckConstraint("claim_id IS NULL OR (subject_id IS NOT NULL AND new_status IS NOT NULL)",
                        name="owner"),
        CheckConstraint("(event_code IN ('released','assignment_removed','correction_requested',"
                        "'role_changed')) = (reason IS NOT NULL)", name="reason_required"),
        Index(None, "scope_id", "claim_id", "created_at"),
        Index(None, "policy_id", "created_at"),
        Index(None, "scope_id", "actor_id"),
    )
    actor_id: Mapped[UUID]
    subject_id: Mapped[UUID | None]
    claim_id: Mapped[UUID | None]
    policy_id: Mapped[UUID | None] = mapped_column(ForeignKey("policies.id", ondelete="RESTRICT"))
    document_id: Mapped[UUID | None] = mapped_column(ForeignKey("claim_documents.id", ondelete="RESTRICT"))
    revision: Mapped[int | None]
    event_code: Mapped[str]
    reason: Mapped[str | None]
    requested: Mapped[str | None]
    previous_status: Mapped[str | None]
    new_status: Mapped[str | None]
    previous_reviewer: Mapped[UUID | None]
    new_reviewer: Mapped[UUID | None]
    old_role: Mapped[str | None]
    new_role: Mapped[str | None]


@event.listens_for(BusinessEvent, "before_update")
@event.listens_for(BusinessEvent, "before_delete")
@event.listens_for(ClaimRevision, "before_update")
@event.listens_for(ClaimRevision, "before_delete")
def immutable(*_):
    raise ValueError("History is append-only")
