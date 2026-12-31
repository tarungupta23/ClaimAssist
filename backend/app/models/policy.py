from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Numeric, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from .claim import Claim
    from .user import User


class Policy(Base):
    """One shared fictional policy version. Publication requires a steward."""
    __tablename__ = "policies"
    __table_args__ = (
        CheckConstraint("version > 0", name="version"),
        CheckConstraint("title ~ '[^[:space:]]'", name="title"),
        CheckConstraint("valid_to >= valid_from", name="dates"),
        CheckConstraint("limit_amount > 0 AND limit_amount < 'Infinity'::numeric", name="amount"),
        CheckConstraint("jsonb_typeof(rules_json) = 'object'", name="rules"),
        CheckConstraint("octet_length(source_hash) = 32", name="digest"),
        CheckConstraint("size_bytes BETWEEN 1 AND 5000000", name="size"),
        CheckConstraint("index_status IN ('pending','indexing','ready','failed','retired')",
                        name="status"),
        CheckConstraint("(verified_by IS NULL) = (verified_at IS NULL)", name="verification"),
        CheckConstraint("(embedding_model IS NULL) = (dimension IS NULL) AND dimension > 0 "
                        "AND embedding_model ~ '[^[:space:]]'", name="embedding"),
        CheckConstraint("index_status <> 'ready' OR (verified_by IS NOT NULL "
                        "AND dimension IS NOT NULL)", name="ready"),
        Index(None, "index_status", "version"),
        Index(None, "verified_by"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    version: Mapped[int] = mapped_column(unique=True)
    title: Mapped[str] = mapped_column(Text)
    valid_from: Mapped[date]
    valid_to: Mapped[date]
    limit_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    rules_json: Mapped[dict[str, Any]] = mapped_column(JSONB)
    storage_key: Mapped[UUID] = mapped_column(unique=True, default=uuid4)
    source_hash: Mapped[bytes]
    size_bytes: Mapped[int]
    index_status: Mapped[str] = mapped_column(Text, server_default="pending")
    verified_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT", onupdate="RESTRICT"))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    embedding_model: Mapped[str | None] = mapped_column(Text)
    dimension: Mapped[int | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    verifier: Mapped["User | None"] = relationship(back_populates="verified_policies", viewonly=True)
    claims: Mapped[list["Claim"]] = relationship(back_populates="policy", viewonly=True)
