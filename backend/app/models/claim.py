from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, Numeric,
    Text, UniqueConstraint, func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from .common import ScopedRecord

if TYPE_CHECKING:
    from .user import User
    from .policy import Policy
    from .claim_document import ClaimDocument


class Claim(ScopedRecord, Base):
    __tablename__ = "claims"
    __table_args__ = (
        UniqueConstraint("scope_id", "id"),
        ForeignKeyConstraint(["scope_id", "applicant_id"], ["users.scope_id", "users.id"],
                             ondelete="RESTRICT", onupdate="RESTRICT"),
        ForeignKeyConstraint(["scope_id", "reviewer_id"], ["users.scope_id", "users.id"],
                             ondelete="RESTRICT", onupdate="RESTRICT"),
        CheckConstraint("reviewer_id <> applicant_id", name="self_review"),
        CheckConstraint("status IN ('draft','submitted','processing','needs_information',"
                        "'under_review','verified','settled','declined')", name="status"),
        CheckConstraint("revision > 0", name="revision"),
        CheckConstraint("requested_amount > 0 AND requested_amount < 'Infinity'::numeric",
                        name="amount"),
        CheckConstraint("(treatment_start IS NULL) = (treatment_end IS NULL) "
                        "AND treatment_end >= treatment_start", name="dates"),
        CheckConstraint("status = 'draft' OR (requested_amount IS NOT NULL AND "
                        "treatment_start IS NOT NULL AND submitted_at IS NOT NULL)", name="submitted"),
        CheckConstraint("status NOT IN ('verified','settled','declined') OR reviewer_id IS NOT NULL",
                        name="reviewer"),
        CheckConstraint("reason_code IN ('missing_evidence','discrepancy','processing_failed',"
                        "'correction_requested','review_required','reviewer_declined')", name="reason"),
        Index(None, "scope_id", "applicant_id", "created_at"),
        Index(None, "scope_id", "reviewer_id", "status", "created_at"),
        Index(None, "scope_id", "status", "created_at"),
        Index(None, "policy_id"),
    )

    applicant_id: Mapped[UUID]
    reviewer_id: Mapped[UUID | None]
    policy_id: Mapped[UUID] = mapped_column(
        ForeignKey("policies.id", ondelete="RESTRICT", onupdate="RESTRICT"))
    status: Mapped[str] = mapped_column(Text, server_default="draft")
    revision: Mapped[int] = mapped_column(server_default="1")
    requested_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    treatment_start: Mapped[date | None]
    treatment_end: Mapped[date | None]
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reason_code: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    applicant: Mapped["User"] = relationship(
        foreign_keys="[Claim.scope_id, Claim.applicant_id]", back_populates="applicant_claims",
        viewonly=True)
    reviewer: Mapped["User | None"] = relationship(
        foreign_keys="[Claim.scope_id, Claim.reviewer_id]", back_populates="assigned_claims",
        viewonly=True)
    policy: Mapped["Policy"] = relationship(back_populates="claims", viewonly=True)
    documents: Mapped[list["ClaimDocument"]] = relationship(back_populates="claim", viewonly=True)
