from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKeyConstraint, Index, LargeBinary, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from .common import ScopedRecord

if TYPE_CHECKING:
    from .user import User


class AuthSession(ScopedRecord, Base):
    __tablename__ = "auth_sessions"
    __table_args__ = (
        ForeignKeyConstraint(["scope_id", "user_id"], ["users.scope_id", "users.id"],
                             ondelete="RESTRICT", onupdate="RESTRICT"),
        CheckConstraint("expires_at > created_at", name="expiry"),
        CheckConstraint("revoked_at IS NULL OR revoked_at >= created_at", name="revocation"),
        CheckConstraint("octet_length(csrf_digest) = 32", name="digest_length"),
        Index(None, "scope_id", "user_id"),
        Index(None, "user_id", "expires_at", postgresql_where=text("revoked_at IS NULL")),
        Index(None, "expires_at"),
    )

    user_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    csrf_digest: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)

    user: Mapped["User"] = relationship(back_populates="sessions")
