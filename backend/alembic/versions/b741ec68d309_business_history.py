"""Append-only business events and verified submission snapshots."""
from alembic import op

revision = "b741ec68d309"
down_revision = "ae636941ade2"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE claim_revisions (
    claim_id UUID NOT NULL,
    revision INTEGER NOT NULL,
    owner_id UUID NOT NULL,
    policy_id UUID NOT NULL,
    policy_version INTEGER NOT NULL,
    amount NUMERIC(14, 2) NOT NULL,
    treatment_start DATE NOT NULL,
    treatment_end DATE NOT NULL,
    submitted_at TIMESTAMP WITH TIME ZONE NOT NULL,
    origin VARCHAR NOT NULL,
    id UUID NOT NULL,
    scope_id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_claim_revisions PRIMARY KEY (id),
    CONSTRAINT fk_claim_revisions_scope_id_claim_id_claims FOREIGN KEY(scope_id, claim_id) REFERENCES claims (scope_id, id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_claim_revisions_scope_id_owner_id_users FOREIGN KEY(scope_id, owner_id) REFERENCES users (scope_id, id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT uq_claim_revisions_claim_id_revision UNIQUE (claim_id, revision),
    CONSTRAINT ck_claim_revisions_versions CHECK (revision > 0 AND policy_version > 0),
    CONSTRAINT ck_claim_revisions_amount CHECK (amount > 0 AND amount < 'Infinity'::numeric),
    CONSTRAINT ck_claim_revisions_dates CHECK (treatment_end >= treatment_start),
    CONSTRAINT ck_claim_revisions_origin CHECK (origin IN ('submission','migration')),
    CONSTRAINT fk_claim_revisions_policy_id_policies FOREIGN KEY(policy_id) REFERENCES policies (id) ON DELETE RESTRICT
)""")
    op.execute("""CREATE INDEX ix_claim_revisions_scope_id_owner_id ON claim_revisions (scope_id, owner_id)""")
    op.execute("""CREATE TABLE business_events (
    actor_id UUID NOT NULL,
    subject_id UUID,
    claim_id UUID,
    policy_id UUID,
    document_id UUID,
    revision INTEGER,
    event_code VARCHAR NOT NULL,
    reason VARCHAR,
    requested VARCHAR,
    previous_status VARCHAR,
    new_status VARCHAR,
    previous_reviewer UUID,
    new_reviewer UUID,
    old_role VARCHAR,
    new_role VARCHAR,
    id UUID NOT NULL,
    scope_id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    CONSTRAINT pk_business_events PRIMARY KEY (id),
    CONSTRAINT fk_business_events_scope_id_actor_id_users FOREIGN KEY(scope_id, actor_id) REFERENCES users (scope_id, id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_business_events_scope_id_subject_id_users FOREIGN KEY(scope_id, subject_id) REFERENCES users (scope_id, id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_business_events_scope_id_previous_reviewer_users FOREIGN KEY(scope_id, previous_reviewer) REFERENCES users (scope_id, id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_business_events_scope_id_new_reviewer_users FOREIGN KEY(scope_id, new_reviewer) REFERENCES users (scope_id, id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_business_events_scope_id_claim_id_claims FOREIGN KEY(scope_id, claim_id) REFERENCES claims (scope_id, id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT ck_business_events_event CHECK (event_code IN ('policy_created','policy_verified','draft_created','fields_updated','document_attached','submitted','assigned','released','assignment_removed','correction_requested','resubmitted','role_changed')),
    CONSTRAINT ck_business_events_reason CHECK (reason IN ('workload','conflict','deactivation','role_change','missing_information','clarification')),
    CONSTRAINT ck_business_events_context CHECK ((event_code = 'role_changed') = (policy_id IS NULL) AND (event_code IN ('role_changed','policy_created','policy_verified')) = (claim_id IS NULL) AND (claim_id IS NULL) = (revision IS NULL) AND (revision IS NULL OR revision > 0)),
    CONSTRAINT ck_business_events_document CHECK ((event_code='document_attached') = (document_id IS NOT NULL)),
    CONSTRAINT ck_business_events_request CHECK ((event_code='correction_requested') = (requested IS NOT NULL) AND requested IN ('claim_form','hospital_bill','discharge_summary','requested_amount','treatment_dates')),
    CONSTRAINT ck_business_events_roles CHECK ((event_code='role_changed' AND old_role IS NOT NULL AND new_role IS NOT NULL AND old_role IN ('applicant','reviewer') AND new_role IN ('applicant','reviewer') AND old_role <> new_role) OR (event_code <> 'role_changed' AND old_role IS NULL AND new_role IS NULL)),
    CONSTRAINT ck_business_events_states CHECK (previous_status IN ('draft','submitted','under_review','needs_information') AND new_status IN ('draft','submitted','under_review','needs_information')),
    CONSTRAINT ck_business_events_owner CHECK (claim_id IS NULL OR (subject_id IS NOT NULL AND new_status IS NOT NULL)),
    CONSTRAINT ck_business_events_reason_required CHECK ((event_code IN ('released','assignment_removed','correction_requested','role_changed')) = (reason IS NOT NULL)),
    CONSTRAINT fk_business_events_policy_id_policies FOREIGN KEY(policy_id) REFERENCES policies (id) ON DELETE RESTRICT,
    CONSTRAINT fk_business_events_document_id_claim_documents FOREIGN KEY(document_id) REFERENCES claim_documents (id) ON DELETE RESTRICT
)""")
    op.execute("""CREATE INDEX ix_business_events_policy_id_created_at ON business_events (policy_id, created_at)""")
    op.execute("""CREATE INDEX ix_business_events_scope_id_actor_id ON business_events (scope_id, actor_id)""")
    op.execute("""CREATE INDEX ix_business_events_scope_id_claim_id_created_at ON business_events (scope_id, claim_id, created_at)""")
    # Copy only the current persisted submission. No historical events are inferred.
    op.execute("""
        INSERT INTO claim_revisions
          (id, scope_id, claim_id, owner_id, policy_id, policy_version, revision, amount,
           treatment_start, treatment_end, submitted_at, origin)
        SELECT gen_random_uuid(), c.scope_id, c.id, c.applicant_id, c.policy_id, p.version,
               c.revision, c.requested_amount, c.treatment_start, c.treatment_end,
               c.submitted_at, 'migration'
        FROM claims c JOIN policies p ON p.id=c.policy_id
        WHERE c.status <> 'draft' AND c.submitted_at IS NOT NULL
    """)


def downgrade():
    raise RuntimeError("History is retained. Restore a verified checkpoint instead.")
