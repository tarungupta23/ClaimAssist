# ClaimAssist migration review

SQLAlchemy models describe the structure we want. Alembic records steps to reach that structure so each installation can follow the same path. A revision is one versioned Python file. Its ID identifies the step, and down_revision identifies its parent. The [initial revision](../backend/alembic/versions/eb06819c63cc_create_users_sessions_and_audit_logs.py) has ID `eb06819c63cc`, no parent and no side branches. The [second revision](../backend/alembic/versions/ae636941ade2_create_policy_claim_and_document_tables.py) is its only child. The [third revision](../backend/alembic/versions/b741ec68d309_business_history.py) follows ae636941ade2 and establishes the Phase 3 baseline b741ec68d309. Migration-test permanently reached this head on 1 January 2027. Development advanced from ae636941ade2 to b741ec68d309 on the same day. All six original tables matched the preflight fingerprints after commit. Three migration snapshots matched submitted claims and no historical events were generated. Do not replay this step. The restricted [operator function](../backend/app/core/history_preservation.py) requires verified backups and explicit approval. Stop on any uncertain commit and inspect independently before any retry. See the [populated upgrade checklist](BUSINESS_HISTORY_GUIDE.md). Base means no applied revision.

## Phase 4 source head

The [new migration](../backend/alembic/versions/d4b32790ac61_policy_chunks.py) d4b32790ac61 follows b741ec68d309. It creates policy_chunks with vector(384), a generated English search vector, two secondary indexes and a restricted parent reference. Reviewed offline SQL and tested the complete chain on fresh temporary PostgreSQL with populated synthetic Phase 3 rows before the incremental step. Prior rows matched. No historical migration changed. Downgrade refuses to discard evidence. On 1 January 2027 the guarded development upgrade from b741ec68d309 committed after preflight and independent recovery testing. The initial attempt rolled back due to psycopg placeholder parsing in the verification query. Independent checks confirmed the original revision. After replacing pattern matching with substring checks and retesting, the guarded run preserved all 42 existing rows across eight tables. Fresh connections verified the ninth table empty, vector(384), stored search vector, GIN, constraints and ORM compatibility. Do not replay. General online migration paths remain restricted. Keep the recovery checkpoint and protected originals until final acceptance. Stop on discrepancies and inspect independently before retrying or considering restoration.

Use the [isolated retrieval command](RETRIEVAL.md) for all four revisions. The Phase 3 acceptance command below deliberately stops at the third revision.

## Fresh PostgreSQL acceptance

With explicit permission to create and remove a temporary logical database on migration-test, run from the repository root after [setup](DATABASE_SETUP.md#fresh-checkout-and-initialization).

~~~powershell
Push-Location backend
try {
    .\.venv\Scripts\python.exe -B -m tests.acceptance --create-temporary-on-migration-test
} finally {
    Pop-Location
}
~~~

The [acceptance runner](../backend/tests/acceptance.py) requires the development test dependencies, a direct migration-test role with CREATEDB and vector installation privileges, and distinct trusted branch identities. It accepts no database name. A new random name, owner and database OID distinguish the run from pre-existing databases. Database creation and removal are separate from transactional tests.

The runner uses Alembic's upgrade planner on the verified connection from base to the pinned Phase 3 revision, then runs it again at head. Both passes share a PostgreSQL transaction. A savepoint isolates the registration seed. One synthetic scoped applicant registers twice using fresh discarded credentials. The existing scoped email constraint and registration service retain the first account and its single audit row. The runner compares full row digests and counts, then rolls back the seed before exercising separate administrator and intake fixtures. No production seed command or default login exists.

The outer rollback removes all test schema and data. A fresh connection checks emptiness before removal. Missing ownership evidence, unexpected objects or open sessions block removal. If interrupted, preserve any residual database for independent review. Never guess ownership from its name or force disconnects.

### Verified 1 January 2027

| State | Application tables | Users | Account audit | Each other table |
|---|---:|---:|---:|---:|
| Fresh catalog | 0 | absent | absent | absent |
| First upgrade before seed | 8 | 0 | 0 | 0 |
| First seed | 8 | 1 | 1 | 0 |
| Repeat upgrade and seed | 8 | 1 | 1 | 0 |
| Seed savepoint rolled back | 8 | 0 | 0 | 0 |

Both row fingerprints matched. Separate service fixtures exercised registration, authentication, administration, policy review, three submissions, nine documents and three assignments. Each claim had one submission snapshot. The fresh database and temporary uploads were removed after checks. This demonstrates transactional repeatability. Permanent commit and reconnect evidence is recorded separately for Phases 3.13B and 3.13C.

## Initial account revision

- upgrade() defines users first. It adds the scoped email and ID keys, normalization and role checks, server defaults and account lookup index. The composite ID key lets each child reference scope and user together.
- Next come audit_logs with two restricted user references, allowlisted events and reasons, actor rules and three lookup indexes. Then auth_sessions adds one restricted user reference, time and digest checks and three indexes. Its partial index covers unrevoked sessions only.
- UUID4 generation and automatic updates to updated_at belong to SQLAlchemy. PostgreSQL receives initial now(), applicant and true defaults. See [model definitions](MODELS_GUIDE.md).
- downgrade() removes each table's explicit indexes before its table, starting with sessions, then audit history, then users. Table constraints disappear with their tables. Once committed, this loses all rows in those tables. Reapplying the migration restores structure only. A downgrade differs from cancelling an uncommitted transaction.
- Alembic separately maintains alembic_version. The offline upgrade includes creating this tracking table and recording the revision. The reverse script removes its revision row and leaves the empty tracking table. Neither script was applied during Phase 3.2B.

## Target safety

Normal FastAPI requests still use DATABASE_URL. Online Alembic requires one explicit target. The [selector](../backend/app/core/migration_target.py) compares all three configured endpoints locally, removing the pooler suffix for comparisons. It rejects collisions between environments, pooled migration destinations, unsupported options and unsafe TLS settings. TLS and channel binding parameters pass through unchanged.

| Target | Access |
|---|---|
| `-x target=development` | Disabled. Historical instructions do not authorize an upgrade. |
| `-x target=migration-test` | MIGRATION_TEST_DATABASE_URL for separately authorized disposable rehearsals and integration checks. |
| Production | No supported target. |

A different endpoint label cannot prove a branch name, parent or isolation. Multiple endpoints may serve one branch. Before any write, privately match the endpoint and branch ID to the disposable migration-test branch in the Neon console. Check for environment overrides, authorized privileges, unexpected objects and data. Stop on uncertainty. A child branch may inherit data from its parent. Never use the development connectivity probe to inspect this branch.

The operator privately sets distinct DEVELOPMENT_BRANCH_ID and MIGRATION_TEST_BRANCH_ID values from the Neon console. The shared verified_connection helper checks the exact value returned by PostgreSQL's current_setting('neon.branch_id', true) on the same direct connection and transaction used for the operation. Missing, unavailable and mismatched IDs stop the operation. The expected value must come from a trusted source. The check does not establish branch ancestry. Treat shell overrides as private configuration and review them before use.

Alembic owns the final commit after successful online execution. The rehearsal guard checks the known initial schema and locks existing tables before checking revision and emptiness. The [incremental guard](../backend/app/core/migration_review.py) pins both reviewed files and checks the appropriate predecessor and successor schemas. Never automate destructive downgrade against retained records.

## How the review was generated

Autogeneration compares the database catalog to registered model metadata and proposes Python operations. Always inspect both directions for unintended deletions, name changes, missing checks and index predicates. For the empty database, we used Alembic's produce_migrations and render_python_code inside a transaction explicitly set to READ ONLY, then rolled it back. The revision template was generated locally and populated with the reviewed output. This bypassed the online revision runner, which can initialize version tracking. Never assume ordinary autogeneration is read-only.

## Local PowerShell review

From the project root, these commands read local revision files and render SQL text. Offline mode never sends the SQL to a server. The last two commands write review files in an ignored directory.

~~~powershell
$python = '.\backend\.venv\Scripts\python.exe'
$config = 'backend\alembic.ini'
& $python -m alembic -c $config history
& $python -m alembic -c $config heads
New-Item -ItemType Directory -Force tmp\phase-3.10a | Out-Null
& $python -m alembic -c $config upgrade eb06819c63cc:ae636941ade2 --sql | Set-Content -Encoding utf8 tmp\phase-3.10a\upgrade.sql
& $python -m alembic -c $config downgrade ae636941ade2:eb06819c63cc --sql | Set-Content -Encoding utf8 tmp\phase-3.10a\downgrade.sql
~~~

The reverse range tells offline Alembic where to start because it cannot query current revision state.

## Verified outcome on 30 December 2026

The verified disposable branch started empty on PostgreSQL 18.7 with pgvector 0.8.7. Upgrade to eb06819c63cc succeeded. Repeating it preserved table, index and constraint identities. With zero rows and no unexpected dependencies, downgrade returned to base with only the empty tracking table. Reapplication restored the same schema. All 21 live cases passed before and after reversal. Alembic reported no drift. The branch then remained at eb06819c63cc with one tracking row and zero users, sessions or audit entries. Development and production were untouched. These results cover the initial empty-schema rehearsal, not migration of populated installations.

## Phase 3.2D development inspection

The initial upgrade on development succeeded after the pooled and direct connections matched the same expected server branch ID and logical database. All three account tables were empty, with one Alembic tracking row. ORM reads, API readiness and the HTMX panel passed. The rehearsal branch was left alone during this phase.

## Phase 3.10A incremental rehearsal

The second revision was generated offline from the three new SQLAlchemy tables with Alembic operations and reviewed against PostgreSQL DDL. The upgrade creates policies, claims and claim_documents in that order, adds nine explicit indexes and updates the tracking row. Its reverse drops only those indexes and tables in child-first order and restores eb06819c63cc. See the [column reference](CLAIM_MODELS_GUIDE.md). No account table, extension or audit change is included.

Rehearsal commands require the explicit migration-test target. The only enabled online change is the explicit upgrade from ae636941ade2 to b741ec68d309 on the empty disposable branch after authorization. The new revision refuses downgrade. Symbolic targets, stamp, reset and unreviewed history fail closed. Read-only current and check are available for the disposable target. The CLI does not restrict unrelated SQL clients.

The guard verifies the configured database and branch in the transaction, then checks the public schema, pgvector, relations, dependencies and empty state. Existing tables are locked before migration. Alembic compares metadata including defaults. Catalog fingerprints additionally cover named checks, index definitions and column characteristics. They depend on PostgreSQL catalog formatting. Investigate a mismatch on a server upgrade before reviewing new fingerprints. Never replace a digest simply to make a check pass. A post-check failure rolls back the transaction.

Synthetic tests require explicit opt-in. Expected constraint errors roll back to savepoints. The outer transaction rolls back every fixture. Independent reads verify no retained records. The [claim tests](../backend/tests/test_claim_live.py) cover valid revisions, invalid rows, cross-scope links and restricted deletes. The reversal rehearsal leaves migration-test at the second revision. No development connection or production access is part of this phase.

On 31 December 2026, 46 claim cases passed before reversal. The independent check after reversal confirmed the first revision, the original account schema and pgvector. All 72 live cases passed after reapplication. Final checks showed ae636941ade2, six empty application tables, one revision row and pgvector 0.8.7 with no schema drift. Ordinary pytest blocks psycopg connections and skips isolated cases unless explicitly selected.

## Phase 3.10B populated development upgrade

The owner reports creating backup-before-claims from development and checking the original revision and account, session and audit counts there. This is owner-confirmed information. Automation did not access that checkpoint. After registering the missing applicant through the application, the owner confirmed a replacement checkpoint, backup-before-claims-v2, created from development and verified with the current schema and data. Neither checkpoint was accessed by automation. For future changes create and verify a fresh recovery branch before DDL. If recovery is needed, preserve the current database, review the checkpoint and obtain separate authorization for recovery. Never run a development downgrade as a recovery shortcut.

The initial migration assumed an empty schema. The [development guard](../backend/app/core/development_upgrade.py) accepts existing account data and requires the exact original schema, reviewed files, expected active identities, roles and trusted scope. Both development endpoints must match the expected branch and database. The first preflight stopped at three active accounts. After registration a fresh preflight verified the required four active identities and roles without relaxing the guard.

The guarded path compares ordered, private whole-row fingerprints for users, sessions and audit logs, including identifiers and sensitive fields. Only counts and outcomes may be reported. The direct write transaction uses a five-second lock timeout, a thirty-second statement timeout and exclusive locks on existing tables. It repeats the comparison before DDL and verifies the six-table schema, three empty new tables, unchanged records, account catalog and vector version before commit. Failure before commit rolls back. A fresh read-only connection must confirm the result after commit. Inspect ambiguous commit outcomes before retrying.

On 31 December 2026 development advanced from eb06819c63cc to ae636941ade2. All four users, five sessions and nine audit entries matched before and after commit, including private fields. The account catalog and pgvector 0.8.7 were unchanged. Policies, claims and claim_documents had zero rows. Independent schema checks, read-only ORM queries and anonymous HTTP checks passed. The guard refuses a second application at head. Future revisions require a new review.

## Proposed verification maintenance window

Historical plan, executed below. Do not use a generic upgrade to head.

1. Stop writers and confirm a fresh recovery checkpoint, verified development branch and logical database, reviewed source inventory and expected predecessor. Validate current schema, policy index, storage metadata and private original fingerprints. Establish fresh per-table counts and ordered row fingerprints, including legitimate session and audit activity.
2. In one externally owned transaction acquire bounded locks, recheck the baseline, apply f630c47db291 only, verify the ten-table intermediate schema, empty extraction table, revision and preserved records. Stop on drift.
3. Apply a65be47209cf separately in the same transaction. Check all twelve mapped tables, constraint definitions, composite keys, empty additions, current revision, existing policy generation, assignment, history and original hashes. Roll back on any discrepancy before commit.
4. Commit once. On uncertainty inspect independently before considering a retry. Validate direct and pooled read-only access, migration state and application compatibility before resuming writers. Recovery requires a separately approved plan. Never downgrade or silently reset an existing branch. See [isolated rehearsal](VERIFICATION.md#rehearsal-and-historical-results).

## Development verification window

Completed 2 January 2027. Do not replay the [one-window operator](../backend/tools/verification_window.py). The owner confirmed stopped writers and backup-before-verification-v6 from development at 23:11:13 IST (UTC+05:30). The guard verified freshness within 24 hours, local listener inactivity, volume protection, restricted ownership and access, exact roots, ten matching file names, sizes, SHA-256 values and database associations. A separate private restore matched and was removed. No backup branch was queried.

| Boundary | Revision | Application tables | Extractions | Checks | Citations |
|---|---|---:|---:|---:|---:|
| Locked baseline | d4b32790ac61 | 9 | absent | absent | absent |
| Intermediate | f630c47db291 | 10 | 0 | absent | absent |
| Before commit | a65be47209cf | 12 | 0 | 0 | 0 |
| Fresh direct and pooled | a65be47209cf | 12 | 0 | 0 | 0 |

Both upgrades contained only transactional table and index creation. One direct transaction locked the original tables and version row via exclusive table locks and committed once. Each boundary checked the pinned revision, mapped schema, keys, indexes, constraints, protected files and ordered full-row hashes. Counts stayed at four users, twelve sessions, fourteen account audits, one policy, three submitted claims with one assignment, nine documents, three snapshots, zero business events and 77 chunks. pgvector 0.8.7, 384-dimensional normalized vectors, approved source spans, English search vectors and keyword lookup passed. No reindex or provider request.

Fresh repeatable-read inspections used server branch identity and the configured database on each endpoint. On precommit failure connection closure rolls back, followed by independent inspection. On ambiguous commit inspect the durable revision and compare the original baseline without retry. Keep writers stopped on unresolved outcomes. No automatic downgrade or restore.
