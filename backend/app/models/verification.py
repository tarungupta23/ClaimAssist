"""Immutable private checks. The extraction attempt is the execution identity."""
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from .common import ScopedRecord


class ClaimCheck(ScopedRecord, Base):
    __tablename__ = "claim_checks"
    __table_args__ = (
        UniqueConstraint("run_id","rule_code"),
        UniqueConstraint("scope_id","id"),
        CheckConstraint("result IN ('pass','fail','unknown')", name="result"),
        CheckConstraint("severity IN ('information','review','blocking')", name="severity"),
        CheckConstraint("jsonb_typeof(detail)='object'", name="detail"),
    )
    run_id: Mapped[UUID] = mapped_column(ForeignKey("claim_extractions.id",ondelete="RESTRICT"))
    rule_code: Mapped[str]
    engine: Mapped[str]
    kind: Mapped[str]
    severity: Mapped[str]
    result: Mapped[str]
    detail: Mapped[dict] = mapped_column(JSONB)


class CheckCitation(ScopedRecord, Base):
    __tablename__ = "check_citations"
    __table_args__ = (
        ForeignKeyConstraint(["scope_id","check_id"],["claim_checks.scope_id","claim_checks.id"],
                             ondelete="RESTRICT"),
        ForeignKeyConstraint(["policy_id","chunk_key"],["policy_chunks.policy_id","policy_chunks.chunk_key"],
                             ondelete="RESTRICT"),
        UniqueConstraint("check_id","policy_id","chunk_key"),
        UniqueConstraint("check_id","position"),
        CheckConstraint("position > 0 AND length(digest)=64",name="reference"),
    )
    check_id: Mapped[UUID]
    policy_id: Mapped[UUID]
    chunk_key: Mapped[str]
    position: Mapped[int]
    digest: Mapped[str]
