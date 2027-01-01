"""Add the policy evidence index."""
from alembic import op

revision = "d4b32790ac61"
down_revision = "b741ec68d309"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE policy_chunks (
    policy_id UUID NOT NULL,
    chunk_key TEXT NOT NULL,
    clause TEXT NOT NULL,
    section TEXT NOT NULL,
    title TEXT NOT NULL,
    page INTEGER NOT NULL,
    end_page INTEGER NOT NULL,
    start_offset INTEGER NOT NULL,
    end_offset INTEGER NOT NULL,
    position INTEGER NOT NULL,
    tokens INTEGER NOT NULL,
    body TEXT NOT NULL,
    retrieval TEXT NOT NULL,
    digest BYTEA NOT NULL,
    pipeline TEXT NOT NULL,
    embedding VECTOR(384) NOT NULL,
    search_vector TSVECTOR GENERATED ALWAYS AS (to_tsvector('english'::regconfig, retrieval)) STORED NOT NULL,
    indexed_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_policy_chunks PRIMARY KEY (policy_id, chunk_key),
    CONSTRAINT uq_policy_chunks_policy_id_position UNIQUE (policy_id, position),
    CONSTRAINT ck_policy_chunks_span CHECK (page >= 1 AND end_page >= page AND start_offset >= 0 AND end_offset > 0 AND (end_page > page OR end_offset > start_offset)),
    CONSTRAINT ck_policy_chunks_ordering CHECK (position >= 0 AND tokens BETWEEN 1 AND 256),
    CONSTRAINT ck_policy_chunks_identity CHECK (octet_length(digest) = 32 AND chunk_key ~ '^[0-9a-f]{64}$'),
    CONSTRAINT ck_policy_chunks_passage CHECK (length(trim(body)) > 0 AND length(trim(retrieval)) > 0),
    CONSTRAINT ck_policy_chunks_normalized CHECK (abs(vector_norm(embedding) - 1) < 0.0001),
    CONSTRAINT fk_policy_chunks_policy_id_policies FOREIGN KEY(policy_id) REFERENCES policies (id) ON DELETE RESTRICT
)""")
    op.execute("""CREATE INDEX ix_policy_chunks_policy_id_page ON policy_chunks (policy_id, page)""")
    op.execute("""CREATE INDEX ix_policy_chunks_search_vector ON policy_chunks USING gin (search_vector)""")


def downgrade():
    raise RuntimeError("Preserve indexed evidence. Review recovery before changing schema.")
