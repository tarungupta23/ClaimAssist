from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, Index, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from .common import ScopedRecord

if TYPE_CHECKING:
    from .user import User


class AuditLog(ScopedRecord, Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        ForeignKeyConstraint(["scope_id", "actor_id"], ["users.scope_id", "users.id"],
                             ondelete="RESTRICT", onupdate="RESTRICT"),
        ForeignKeyConstraint(["scope_id", "subject_user_id"], ["users.scope_id", "users.id"],
                             ondelete="RESTRICT", onupdate="RESTRICT"),
        CheckConstraint(
            "event_code IN ('account_created', 'account_activated', 'account_deactivated', "
            "'role_changed', 'session_revoked', 'admin_provisioned', 'admin_recovered')",
            name="event",
        ),
        CheckConstraint(
            "actor_id IS NOT NULL OR event_code IN "
            "('account_created', 'admin_provisioned', 'admin_recovered')", name="actor",
        ),
        CheckConstraint(
            "reason_code IN ('registration', 'logout', 'role_change', 'deactivation', "
            "'admin_action', 'bootstrap', 'recovery')", name="reason",
        ),
        Index(None, "scope_id", "actor_id"),
        Index(None, "scope_id", "subject_user_id"),
        Index(None, "scope_id", "created_at"),
    )

    actor_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    subject_user_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    event_code: Mapped[str] = mapped_column(Text, nullable=False)
    reason_code: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Neither relationship may overwrite the shared scope.
    actor: Mapped["User | None"] = relationship(
        foreign_keys="[AuditLog.scope_id, AuditLog.actor_id]",
        back_populates="audit_actions", viewonly=True,
    )
    subject: Mapped["User"] = relationship(
        foreign_keys="[AuditLog.scope_id, AuditLog.subject_user_id]",
        back_populates="audit_subjects", viewonly=True,
    )
