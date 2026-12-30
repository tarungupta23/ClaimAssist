"""Create users sessions and audit logs

Revision ID: eb06819c63cc
Revises:
Create Date: 2026-12-30 19:47:01.334939

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'eb06819c63cc'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('users',
        sa.Column('email', sa.Text(), nullable=False),
        sa.Column('password_hash', sa.Text(), nullable=False),
        sa.Column('role', sa.Text(), server_default='applicant', nullable=False),
        sa.Column('active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('scope_id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("email = lower(trim(email)) AND email !~ '[[:space:]]' AND email <> ''", name=op.f('ck_users_normalized_email')),
        sa.CheckConstraint("password_hash ~ '[^[:space:]]'", name=op.f('ck_users_nonblank_hash')),
        sa.CheckConstraint("role IN ('applicant', 'reviewer', 'admin')", name=op.f('ck_users_role')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
        sa.UniqueConstraint('scope_id', 'email', name=op.f('uq_users_scope_id_email')),
        sa.UniqueConstraint('scope_id', 'id', name=op.f('uq_users_scope_id_id'))
    )
    op.create_index(op.f('ix_users_scope_id_role_active'), 'users', ['scope_id', 'role', 'active'], unique=False)

    op.create_table('audit_logs',
        sa.Column('actor_id', sa.Uuid(), nullable=True),
        sa.Column('subject_user_id', sa.Uuid(), nullable=False),
        sa.Column('event_code', sa.Text(), nullable=False),
        sa.Column('reason_code', sa.Text(), nullable=True),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('scope_id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("actor_id IS NOT NULL OR event_code IN ('account_created', 'admin_provisioned', 'admin_recovered')", name=op.f('ck_audit_logs_actor')),
        sa.CheckConstraint("event_code IN ('account_created', 'account_activated', 'account_deactivated', 'role_changed', 'session_revoked', 'admin_provisioned', 'admin_recovered')", name=op.f('ck_audit_logs_event')),
        sa.CheckConstraint("reason_code IN ('registration', 'logout', 'role_change', 'deactivation', 'admin_action', 'bootstrap', 'recovery')", name=op.f('ck_audit_logs_reason')),
        sa.ForeignKeyConstraint(['scope_id', 'actor_id'], ['users.scope_id', 'users.id'], name=op.f('fk_audit_logs_scope_id_actor_id_users'), onupdate='RESTRICT', ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['scope_id', 'subject_user_id'], ['users.scope_id', 'users.id'], name=op.f('fk_audit_logs_scope_id_subject_user_id_users'), onupdate='RESTRICT', ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_audit_logs'))
    )
    op.create_index(op.f('ix_audit_logs_scope_id_actor_id'), 'audit_logs', ['scope_id', 'actor_id'], unique=False)
    op.create_index(op.f('ix_audit_logs_scope_id_created_at'), 'audit_logs', ['scope_id', 'created_at'], unique=False)
    op.create_index(op.f('ix_audit_logs_scope_id_subject_user_id'), 'audit_logs', ['scope_id', 'subject_user_id'], unique=False)

    op.create_table('auth_sessions',
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('csrf_digest', sa.LargeBinary(), nullable=False),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('scope_id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('expires_at > created_at', name=op.f('ck_auth_sessions_expiry')),
        sa.CheckConstraint('octet_length(csrf_digest) = 32', name=op.f('ck_auth_sessions_digest_length')),
        sa.CheckConstraint('revoked_at IS NULL OR revoked_at >= created_at', name=op.f('ck_auth_sessions_revocation')),
        sa.ForeignKeyConstraint(['scope_id', 'user_id'], ['users.scope_id', 'users.id'], name=op.f('fk_auth_sessions_scope_id_user_id_users'), onupdate='RESTRICT', ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_auth_sessions'))
    )
    op.create_index(op.f('ix_auth_sessions_expires_at'), 'auth_sessions', ['expires_at'], unique=False)
    op.create_index(op.f('ix_auth_sessions_scope_id_user_id'), 'auth_sessions', ['scope_id', 'user_id'], unique=False)
    op.create_index(op.f('ix_auth_sessions_user_id_expires_at'), 'auth_sessions', ['user_id', 'expires_at'], unique=False, postgresql_where=sa.text('revoked_at IS NULL'))


def downgrade() -> None:
    op.drop_index(op.f('ix_auth_sessions_user_id_expires_at'), table_name='auth_sessions', postgresql_where=sa.text('revoked_at IS NULL'))
    op.drop_index(op.f('ix_auth_sessions_scope_id_user_id'), table_name='auth_sessions')
    op.drop_index(op.f('ix_auth_sessions_expires_at'), table_name='auth_sessions')
    op.drop_table('auth_sessions')
    op.drop_index(op.f('ix_audit_logs_scope_id_subject_user_id'), table_name='audit_logs')
    op.drop_index(op.f('ix_audit_logs_scope_id_created_at'), table_name='audit_logs')
    op.drop_index(op.f('ix_audit_logs_scope_id_actor_id'), table_name='audit_logs')
    op.drop_table('audit_logs')
    op.drop_index(op.f('ix_users_scope_id_role_active'), table_name='users')
    op.drop_table('users')
