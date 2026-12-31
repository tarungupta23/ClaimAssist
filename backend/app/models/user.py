from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, DateTime, Index, Text, UniqueConstraint, func, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from .common import ScopedRecord

if TYPE_CHECKING:
    from .audit_log import AuditLog
    from .policy import Policy
    from .claim import Claim
    from .auth_session import AuthSession


class User(ScopedRecord, Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("scope_id", "email"),
        UniqueConstraint("scope_id", "id"),
        CheckConstraint("email = lower(trim(email)) AND email !~ '[[:space:]]' "
                        "AND email <> ''", name="normalized_email"),
        CheckConstraint("password_hash ~ '[^[:space:]]'", name="nonblank_hash"),
        CheckConstraint("role IN ('applicant', 'reviewer', 'admin')", name="role"),
        Index(None, "scope_id", "role", "active"),
    )

    email: Mapped[str] = mapped_column(Text, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False, server_default="applicant")
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    verified_policies: Mapped[list["Policy"]] = relationship(back_populates="verifier", viewonly=True)
    applicant_claims: Mapped[list["Claim"]] = relationship(
        foreign_keys="[Claim.scope_id, Claim.applicant_id]", back_populates="applicant", viewonly=True)
    assigned_claims: Mapped[list["Claim"]] = relationship(
        foreign_keys="[Claim.scope_id, Claim.reviewer_id]", back_populates="reviewer", viewonly=True)
    sessions: Mapped[list["AuthSession"]] = relationship(
        back_populates="user", passive_deletes="all"
    )
    audit_actions: Mapped[list["AuditLog"]] = relationship(
        foreign_keys="[AuditLog.scope_id, AuditLog.actor_id]",
        back_populates="actor", viewonly=True,
    )
    audit_subjects: Mapped[list["AuditLog"]] = relationship(
        foreign_keys="[AuditLog.scope_id, AuditLog.subject_user_id]",
        back_populates="subject", viewonly=True,
    )
