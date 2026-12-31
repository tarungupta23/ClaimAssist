from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, Index, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from .common import ScopedRecord

if TYPE_CHECKING:
    from .claim import Claim


class ClaimDocument(ScopedRecord, Base):
    __tablename__ = "claim_documents"
    __table_args__ = (
        ForeignKeyConstraint(["scope_id", "claim_id"], ["claims.scope_id", "claims.id"],
                             ondelete="RESTRICT", onupdate="RESTRICT"),
        CheckConstraint("revision > 0", name="revision"),
        CheckConstraint("kind IN ('claim_form','hospital_bill','discharge_summary')", name="kind"),
        CheckConstraint("octet_length(sha256) = 32", name="digest"),
        CheckConstraint("size_bytes BETWEEN 1 AND 5000000", name="size"),
        CheckConstraint("invoice_normalized ~ '[^[:space:]]'", name="invoice"),
        Index(None, "scope_id", "claim_id", "revision", "kind"),
        Index(None, "scope_id", "sha256"),
        Index(None, "scope_id", "invoice_normalized",
              postgresql_where=text("invoice_normalized IS NOT NULL")),
    )

    claim_id: Mapped[UUID]
    revision: Mapped[int]
    kind: Mapped[str] = mapped_column(Text)
    storage_key: Mapped[UUID] = mapped_column(unique=True, default=uuid4)
    sha256: Mapped[bytes]
    size_bytes: Mapped[int]
    invoice_normalized: Mapped[str | None] = mapped_column(Text)
    claim: Mapped["Claim"] = relationship(back_populates="documents", viewonly=True)
