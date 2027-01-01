from datetime import datetime
from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import CheckConstraint, Computed, DateTime, ForeignKey, Index, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class PolicyChunk(Base):
    __tablename__ = "policy_chunks"
    __table_args__ = (
        UniqueConstraint("policy_id", "position"),
        Index(None, "policy_id", "page"),
        Index("ix_policy_chunks_search_vector", "search_vector", postgresql_using="gin"),
        CheckConstraint("page >= 1 AND end_page >= page AND start_offset >= 0 AND end_offset > 0 "
                        "AND (end_page > page OR end_offset > start_offset)", name="span"),
        CheckConstraint("position >= 0 AND tokens BETWEEN 1 AND 256", name="ordering"),
        CheckConstraint("octet_length(digest) = 32 AND chunk_key ~ '^[0-9a-f]{64}$'", name="identity"),
        CheckConstraint("length(trim(body)) > 0 AND length(trim(retrieval)) > 0", name="passage"),
        CheckConstraint("abs(vector_norm(embedding) - 1) < 0.0001", name="normalized"),
    )
    policy_id: Mapped[UUID] = mapped_column(ForeignKey("policies.id", ondelete="RESTRICT"), primary_key=True)
    chunk_key: Mapped[str] = mapped_column(Text, primary_key=True)
    clause: Mapped[str] = mapped_column(Text)
    section: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    page: Mapped[int]
    end_page: Mapped[int]
    start_offset: Mapped[int]
    end_offset: Mapped[int]
    position: Mapped[int]
    tokens: Mapped[int]
    body: Mapped[str] = mapped_column(Text)
    retrieval: Mapped[str] = mapped_column(Text)
    digest: Mapped[bytes]
    pipeline: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(Vector(384))
    search_vector: Mapped[str] = mapped_column(TSVECTOR, Computed(
        "to_tsvector('english'::regconfig, retrieval)", persisted=True))
    indexed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
