"""Create policy claim and document tables

Revision ID: ae636941ade2
Revises: eb06819c63cc
Create Date: 2026-12-31 17:25:06.313112

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'ae636941ade2'
down_revision: Union[str, Sequence[str], None] = 'eb06819c63cc'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('policies',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('title', sa.Text(), nullable=False),
    sa.Column('valid_from', sa.Date(), nullable=False),
    sa.Column('valid_to', sa.Date(), nullable=False),
    sa.Column('limit_amount', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('rules_json', postgresql.JSONB(), nullable=False),
    sa.Column('storage_key', sa.Uuid(), nullable=False),
    sa.Column('source_hash', sa.LargeBinary(), nullable=False),
    sa.Column('size_bytes', sa.Integer(), nullable=False),
    sa.Column('index_status', sa.Text(), server_default='pending', nullable=False),
    sa.Column('verified_by', sa.Uuid(), nullable=True),
    sa.Column('verified_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('embedding_model', sa.Text(), nullable=True),
    sa.Column('dimension', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("(embedding_model IS NULL) = (dimension IS NULL) AND dimension > 0 AND embedding_model ~ '[^[:space:]]'", name=op.f('ck_policies_embedding')),
    sa.CheckConstraint("index_status <> 'ready' OR (verified_by IS NOT NULL AND dimension IS NOT NULL)", name=op.f('ck_policies_ready')),
    sa.CheckConstraint("index_status IN ('pending','indexing','ready','failed','retired')", name=op.f('ck_policies_status')),
    sa.CheckConstraint("jsonb_typeof(rules_json) = 'object'", name=op.f('ck_policies_rules')),
    sa.CheckConstraint("limit_amount > 0 AND limit_amount < 'Infinity'::numeric", name=op.f('ck_policies_amount')),
    sa.CheckConstraint("title ~ '[^[:space:]]'", name=op.f('ck_policies_title')),
    sa.CheckConstraint('(verified_by IS NULL) = (verified_at IS NULL)', name=op.f('ck_policies_verification')),
    sa.CheckConstraint('octet_length(source_hash) = 32', name=op.f('ck_policies_digest')),
    sa.CheckConstraint('size_bytes BETWEEN 1 AND 5000000', name=op.f('ck_policies_size')),
    sa.CheckConstraint('valid_to >= valid_from', name=op.f('ck_policies_dates')),
    sa.CheckConstraint('version > 0', name=op.f('ck_policies_version')),
    sa.ForeignKeyConstraint(['verified_by'], ['users.id'], name=op.f('fk_policies_verified_by_users'), onupdate='RESTRICT', ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_policies')),
    sa.UniqueConstraint('storage_key', name=op.f('uq_policies_storage_key')),
    sa.UniqueConstraint('version', name=op.f('uq_policies_version'))
    )
    op.create_index(op.f('ix_policies_index_status_version'), 'policies', ['index_status', 'version'], unique=False)
    op.create_index(op.f('ix_policies_verified_by'), 'policies', ['verified_by'], unique=False)
    op.create_table('claims',
    sa.Column('applicant_id', sa.Uuid(), nullable=False),
    sa.Column('reviewer_id', sa.Uuid(), nullable=True),
    sa.Column('policy_id', sa.Uuid(), nullable=False),
    sa.Column('status', sa.Text(), server_default='draft', nullable=False),
    sa.Column('revision', sa.Integer(), server_default='1', nullable=False),
    sa.Column('requested_amount', sa.Numeric(precision=14, scale=2), nullable=True),
    sa.Column('treatment_start', sa.Date(), nullable=True),
    sa.Column('treatment_end', sa.Date(), nullable=True),
    sa.Column('submitted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('reason_code', sa.Text(), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('scope_id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("reason_code IN ('missing_evidence','discrepancy','processing_failed','correction_requested','review_required','reviewer_declined')", name=op.f('ck_claims_reason')),
    sa.CheckConstraint("requested_amount > 0 AND requested_amount < 'Infinity'::numeric", name=op.f('ck_claims_amount')),
    sa.CheckConstraint("status = 'draft' OR (requested_amount IS NOT NULL AND treatment_start IS NOT NULL AND submitted_at IS NOT NULL)", name=op.f('ck_claims_submitted')),
    sa.CheckConstraint("status IN ('draft','submitted','processing','needs_information','under_review','verified','settled','declined')", name=op.f('ck_claims_status')),
    sa.CheckConstraint("status NOT IN ('verified','settled','declined') OR reviewer_id IS NOT NULL", name=op.f('ck_claims_reviewer')),
    sa.CheckConstraint('(treatment_start IS NULL) = (treatment_end IS NULL) AND treatment_end >= treatment_start', name=op.f('ck_claims_dates')),
    sa.CheckConstraint('reviewer_id <> applicant_id', name=op.f('ck_claims_self_review')),
    sa.CheckConstraint('revision > 0', name=op.f('ck_claims_revision')),
    sa.ForeignKeyConstraint(['policy_id'], ['policies.id'], name=op.f('fk_claims_policy_id_policies'), onupdate='RESTRICT', ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['scope_id', 'applicant_id'], ['users.scope_id', 'users.id'], name=op.f('fk_claims_scope_id_applicant_id_users'), onupdate='RESTRICT', ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['scope_id', 'reviewer_id'], ['users.scope_id', 'users.id'], name=op.f('fk_claims_scope_id_reviewer_id_users'), onupdate='RESTRICT', ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_claims')),
    sa.UniqueConstraint('scope_id', 'id', name=op.f('uq_claims_scope_id_id'))
    )
    op.create_index(op.f('ix_claims_policy_id'), 'claims', ['policy_id'], unique=False)
    op.create_index(op.f('ix_claims_scope_id_applicant_id_created_at'), 'claims', ['scope_id', 'applicant_id', 'created_at'], unique=False)
    op.create_index(op.f('ix_claims_scope_id_reviewer_id_status_created_at'), 'claims', ['scope_id', 'reviewer_id', 'status', 'created_at'], unique=False)
    op.create_index(op.f('ix_claims_scope_id_status_created_at'), 'claims', ['scope_id', 'status', 'created_at'], unique=False)
    op.create_table('claim_documents',
    sa.Column('claim_id', sa.Uuid(), nullable=False),
    sa.Column('revision', sa.Integer(), nullable=False),
    sa.Column('kind', sa.Text(), nullable=False),
    sa.Column('storage_key', sa.Uuid(), nullable=False),
    sa.Column('sha256', sa.LargeBinary(), nullable=False),
    sa.Column('size_bytes', sa.Integer(), nullable=False),
    sa.Column('invoice_normalized', sa.Text(), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('scope_id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("invoice_normalized ~ '[^[:space:]]'", name=op.f('ck_claim_documents_invoice')),
    sa.CheckConstraint("kind IN ('claim_form','hospital_bill','discharge_summary')", name=op.f('ck_claim_documents_kind')),
    sa.CheckConstraint('octet_length(sha256) = 32', name=op.f('ck_claim_documents_digest')),
    sa.CheckConstraint('revision > 0', name=op.f('ck_claim_documents_revision')),
    sa.CheckConstraint('size_bytes BETWEEN 1 AND 5000000', name=op.f('ck_claim_documents_size')),
    sa.ForeignKeyConstraint(['scope_id', 'claim_id'], ['claims.scope_id', 'claims.id'], name=op.f('fk_claim_documents_scope_id_claim_id_claims'), onupdate='RESTRICT', ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_claim_documents')),
    sa.UniqueConstraint('storage_key', name=op.f('uq_claim_documents_storage_key'))
    )
    op.create_index(op.f('ix_claim_documents_scope_id_claim_id_revision_kind'), 'claim_documents', ['scope_id', 'claim_id', 'revision', 'kind'], unique=False)
    op.create_index(op.f('ix_claim_documents_scope_id_invoice_normalized'), 'claim_documents', ['scope_id', 'invoice_normalized'], unique=False, postgresql_where=sa.text('invoice_normalized IS NOT NULL'))
    op.create_index(op.f('ix_claim_documents_scope_id_sha256'), 'claim_documents', ['scope_id', 'sha256'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_claim_documents_scope_id_sha256'), table_name='claim_documents')
    op.drop_index(op.f('ix_claim_documents_scope_id_invoice_normalized'), table_name='claim_documents', postgresql_where=sa.text('invoice_normalized IS NOT NULL'))
    op.drop_index(op.f('ix_claim_documents_scope_id_claim_id_revision_kind'), table_name='claim_documents')
    op.drop_table('claim_documents')
    op.drop_index(op.f('ix_claims_scope_id_status_created_at'), table_name='claims')
    op.drop_index(op.f('ix_claims_scope_id_reviewer_id_status_created_at'), table_name='claims')
    op.drop_index(op.f('ix_claims_scope_id_applicant_id_created_at'), table_name='claims')
    op.drop_index(op.f('ix_claims_policy_id'), table_name='claims')
    op.drop_table('claims')
    op.drop_index(op.f('ix_policies_verified_by'), table_name='policies')
    op.drop_index(op.f('ix_policies_index_status_version'), table_name='policies')
    op.drop_table('policies')
