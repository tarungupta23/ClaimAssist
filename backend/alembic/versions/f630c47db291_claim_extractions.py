"""Private extraction attempts. Additive only, isolated rehearsal."""
from alembic import op

revision = "f630c47db291"
down_revision = "d4b32790ac61"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE claim_extractions (
    claim_id UUID NOT NULL,
    revision INTEGER NOT NULL,
    attempt INTEGER NOT NULL,
    status VARCHAR DEFAULT 'running' NOT NULL,
    input_snapshot JSONB NOT NULL,
    fields JSONB,
    retrieved_ids JSONB,
    model_version VARCHAR,
    config_version VARCHAR NOT NULL,
    finished_at TIMESTAMP WITH TIME ZONE,
    error_code VARCHAR,
    id UUID NOT NULL,
    scope_id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_claim_extractions PRIMARY KEY (id),
    CONSTRAINT fk_claim_extractions_scope_id_claim_id_claims FOREIGN KEY(scope_id, claim_id) REFERENCES claims (scope_id, id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_claim_extractions_claim_id_revision_claim_revisions FOREIGN KEY(claim_id, revision) REFERENCES claim_revisions (claim_id, revision) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT uq_claim_extractions_claim_id_revision_attempt UNIQUE (claim_id, revision, attempt),
    CONSTRAINT ck_claim_extractions_attempt CHECK (attempt > 0 AND revision > 0),
    CONSTRAINT ck_claim_extractions_status CHECK (status IN ('running','complete','failed') AND (status='running')=(finished_at IS NULL) AND (finished_at IS NULL OR finished_at >= created_at)),
    CONSTRAINT ck_claim_extractions_payload CHECK (jsonb_typeof(input_snapshot)='object' AND (status <> 'complete' OR (fields IS NOT NULL AND jsonb_typeof(fields)='object' AND retrieved_ids IS NOT NULL AND jsonb_typeof(retrieved_ids)='array'))),
    CONSTRAINT ck_claim_extractions_error CHECK ((status='failed')=(error_code IS NOT NULL) AND (error_code IS NULL OR error_code ~ '^[a-z_]{1,40}$'))
)""")
    op.execute("CREATE UNIQUE INDEX ix_claim_extractions_claim_id ON claim_extractions (claim_id) WHERE status='running'")
    op.execute("CREATE INDEX ix_claim_extractions_status_created_at ON claim_extractions (status, created_at)")


def downgrade():
    raise RuntimeError("Extraction history requires a separately reviewed rollback.")
