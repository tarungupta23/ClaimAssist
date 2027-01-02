"""Add private verification checks and their mapped evidence."""
from alembic import op

revision = "a65be47209cf"
down_revision = "f630c47db291"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE claim_checks (
    run_id UUID NOT NULL,
    rule_code VARCHAR NOT NULL,
    engine VARCHAR NOT NULL,
    kind VARCHAR NOT NULL,
    severity VARCHAR NOT NULL,
    result VARCHAR NOT NULL,
    detail JSONB NOT NULL,
    id UUID NOT NULL,
    scope_id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_claim_checks PRIMARY KEY (id),
    CONSTRAINT uq_claim_checks_run_id_rule_code UNIQUE (run_id, rule_code),
    CONSTRAINT uq_claim_checks_scope_id_id UNIQUE (scope_id, id),
    CONSTRAINT ck_claim_checks_result CHECK (result IN ('pass','fail','unknown')),
    CONSTRAINT ck_claim_checks_severity CHECK (severity IN ('information','review','blocking')),
    CONSTRAINT ck_claim_checks_detail CHECK (jsonb_typeof(detail)='object'),
    CONSTRAINT fk_claim_checks_run_id_claim_extractions FOREIGN KEY(run_id) REFERENCES claim_extractions (id) ON DELETE RESTRICT
)""")
    op.execute("""CREATE TABLE check_citations (
    check_id UUID NOT NULL,
    policy_id UUID NOT NULL,
    chunk_key VARCHAR NOT NULL,
    position INTEGER NOT NULL,
    digest VARCHAR NOT NULL,
    id UUID NOT NULL,
    scope_id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_check_citations PRIMARY KEY (id),
    CONSTRAINT fk_check_citations_scope_id_check_id_claim_checks FOREIGN KEY(scope_id, check_id) REFERENCES claim_checks (scope_id, id) ON DELETE RESTRICT,
    CONSTRAINT fk_check_citations_policy_id_chunk_key_policy_chunks FOREIGN KEY(policy_id, chunk_key) REFERENCES policy_chunks (policy_id, chunk_key) ON DELETE RESTRICT,
    CONSTRAINT uq_check_citations_check_id_policy_id_chunk_key UNIQUE (check_id, policy_id, chunk_key),
    CONSTRAINT uq_check_citations_check_id_position UNIQUE (check_id, position),
    CONSTRAINT ck_check_citations_reference CHECK (position > 0 AND length(digest)=64)
)""")


def downgrade():
    raise RuntimeError("Verification history requires a separately reviewed rollback.")
