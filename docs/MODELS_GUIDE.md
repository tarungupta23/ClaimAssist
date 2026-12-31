# Account models in Phase 3.2A

An object-relational mapper (ORM) connects Python objects to database rows. In [User](../backend/app/models/user.py), the class describes the users table and one instance represents one account. The shared [Base](../backend/app/core/database.py) inherits SQLAlchemy DeclarativeBase. It collects table definitions in one registry of schema information called metadata.

## Reading a field

~~~python
email: Mapped[str] = mapped_column(Text, nullable=False)
~~~

Mapped tells type checkers that the attribute holds a string on an instance. mapped_column describes its SQL type and whether it may be absent. The server will validate and lowercase a synthetic ASCII email before insertion. Database checks reject blank, whitespace-containing and non-normalized values. A unique constraint on (scope_id, email) allows reuse in another cohort only.

[ScopedRecord](../backend/app/models/common.py) shares three fields without adding a fourth table.

~~~python
id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, nullable=False, default=uuid4)
~~~

The primary key identifies a row. Passing uuid4 as a function generates a fresh random UUID when SQLAlchemy inserts a row. A direct SQL writer must provide it. The server assigns scope_id from trusted demo context, never a submitted field. Use timezone-aware UTC times. PostgreSQL supplies created_at and initial updated_at with now(). SQLAlchemy requests now() on ordinary user updates. Other writers must maintain updated_at themselves. Role and active also receive database defaults on insert.

## Following a relationship

~~~text
User.sessions        1 ----- 0..many AuthSession.user
User.audit_actions   0..1 -- 0..many AuditLog.actor
User.audit_subjects  1 ----- 0..many AuditLog.subject
~~~

A foreign key requires a matching parent. A composite foreign key checks two values together. For example, a session for cohort A cannot reference a user in B under the migrated schema because users must contain the exact pair (A, user_id). UNIQUE(scope_id, id) supplies the two-column target. The same rule applies separately to actor and subject. Future services must still check the trusted cohort, current user, role and access on every operation. Never accept ownership IDs or scope from an untrusted client.

Relationships let Python follow these links. A user can own many [sessions](../backend/app/models/auth_session.py). Revoked_at marks revocation. Future services must reject missing, expired or revoked grants and never reverse a revocation. CHECK constraints describe acceptable rows, including expiry after creation and a 32-byte CSRF digest. Only the digest is stored.

An [audit entry](../backend/app/models/audit_log.py) records who acted and whose account changed. The subject is required for all current events. Only account_created, admin_provisioned and admin_recovered may omit the actor for system actions. Other events are account_activated, account_deactivated, role_changed and session_revoked. Optional reasons are registration, logout, role_change, deactivation, admin_action, bootstrap and recovery. CHECK lists leave no free-text payload. Both joins are read-only to avoid competing writes to scope_id. Supply explicit validated IDs on insert.

Preserve audit history by deactivating accounts and appending events in the same transaction. RESTRICT prevents referenced user deletion or key changes once migrated. No ORM delete cascades. Read-only navigation alone cannot prevent direct edits. Reserve audit UPDATE and DELETE privileges from the runtime role in the migration plan. Never log model dictionaries, parameters or raw database errors.

## What Alembic sees

Indexes speed lookups at a write cost. The [dictionary](DATABASE_DESIGN.md) lists the account filters, scoped references, audit timeline, expiry scan and partial index covering only unrevoked sessions. Primary and unique keys also supply indexes. Base names keys, checks and indexes with pk_, fk_, uq_, ck_ and ix_ prefixes so future revisions can refer to stable names.

[Model imports](../backend/app/models/__init__.py) register users, auth_sessions, account-only audit_logs and the [three claim-domain models](CLAIM_MODELS_GUIDE.md) when [Alembic](../backend/alembic/env.py) loads Base.metadata. A model describes the intended structure. A migration is a reviewed script that changes an actual database. The three account tables appear in the [first reviewed migration](MIGRATIONS_GUIDE.md), rehearsed on migration-test and applied to development. Read-only ORM queries loaded each mapped table successfully with zero rows. No development fixture writes were used. The remaining seven application tables, later audit references and monitoring table still need models and migrations.

[Offline tests](../backend/tests/test_models.py) compile PostgreSQL schema SQL as text and inspect mappings. [Live tests](../backend/tests/test_postgres_live.py) verified account defaults, scoped uniqueness, role and text checks, time and digest checks, restricted keys, audit allowlists and cross-cohort rejection on PostgreSQL 18.7. Savepoints isolate expected failures. An independent transaction verifies rollback. See the [rehearsal](MIGRATIONS_GUIDE.md) for the empty final state and explicit opt-in command.
