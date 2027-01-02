"""Private, per-revision structured snapshots. No raw provider messages."""
from datetime import datetime
from uuid import UUID
from sqlalchemy import CheckConstraint, DateTime, ForeignKeyConstraint, Index, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from .common import ScopedRecord
from .history import scoped


class ClaimExtraction(ScopedRecord, Base):
    __tablename__ = "claim_extractions"
    __table_args__ = (
        scoped("claim_id","claims"),
        ForeignKeyConstraint(["claim_id","revision"],["claim_revisions.claim_id","claim_revisions.revision"],
                             ondelete="RESTRICT",onupdate="RESTRICT"),
        UniqueConstraint("claim_id","revision","attempt"),
        CheckConstraint("attempt > 0 AND revision > 0",name="attempt"),
        CheckConstraint("status IN ('running','complete','failed') AND "
                        "(status='running')=(finished_at IS NULL) AND "
                        "(finished_at IS NULL OR finished_at >= created_at)",name="status"),
        CheckConstraint("jsonb_typeof(input_snapshot)='object' AND (status <> 'complete' OR "
                        "(fields IS NOT NULL AND jsonb_typeof(fields)='object' AND retrieved_ids IS NOT NULL "
                        "AND jsonb_typeof(retrieved_ids)='array'))",name="payload"),
        CheckConstraint("(status='failed')=(error_code IS NOT NULL) AND "
                        "(error_code IS NULL OR error_code ~ '^[a-z_]{1,40}$')",name="error"),
        Index(None,"claim_id",unique=True,postgresql_where=text("status='running'")),
        Index(None,"status","created_at"),
    )
    claim_id: Mapped[UUID]
    revision: Mapped[int]
    attempt: Mapped[int]
    status: Mapped[str] = mapped_column(server_default="running")
    input_snapshot: Mapped[dict] = mapped_column(JSONB)
    fields: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    retrieved_ids: Mapped[list | None] = mapped_column(JSONB(none_as_null=True))
    model_version: Mapped[str | None]
    config_version: Mapped[str]
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None]
