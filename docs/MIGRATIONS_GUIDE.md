# Reviewing the first ClaimAssist migration

SQLAlchemy models describe the structure we want. Alembic records steps to reach that structure so each installation can follow the same path. A revision is one versioned Python file. Its ID identifies the step, and down_revision identifies its parent. The [initial revision](../backend/alembic/versions/eb06819c63cc_create_users_sessions_and_audit_logs.py) has ID `eb06819c63cc`, no parent and no side branches. It is the only head (latest step). Base means no applied revision.

## Read the operations

- upgrade() defines users first. It adds the scoped email and ID keys, normalization and role checks, server defaults and account lookup index. The composite ID key lets each child reference scope and user together.
- Next come audit_logs with two restricted user references, allowlisted events and reasons, actor rules and three lookup indexes. Then auth_sessions adds one restricted user reference, time and digest checks and three indexes. Its partial index covers unrevoked sessions only.
- UUID4 generation and automatic updates to updated_at belong to SQLAlchemy. PostgreSQL receives initial now(), applicant and true defaults. See [model definitions](MODELS_GUIDE.md).
- downgrade() removes each table's explicit indexes before its table, starting with sessions, then audit history, then users. Table constraints disappear with their tables. Once committed, this loses all rows in those tables. Reapplying the migration restores structure only. A downgrade differs from cancelling an uncommitted transaction.
- Alembic separately maintains alembic_version. The offline upgrade includes creating this tracking table and recording the revision. The reverse script removes its revision row and leaves the empty tracking table. Neither script was applied during Phase 3.2B.

## Target safety

Normal FastAPI requests still use DATABASE_URL. Online Alembic requires one explicit target. The [selector](../backend/app/core/migration_target.py) compares all three configured endpoints locally, removing the pooler suffix for comparisons. It rejects collisions between environments, pooled migration destinations, unsupported options and unsafe TLS settings. TLS and channel binding parameters pass through unchanged.

| Target | Access |
|---|---|
| `-x target=development` | DIRECT_DATABASE_URL with explicit APP_ENV=development. Permit current, check and only the exact initial revision on an empty schema. |
| `-x target=migration-test` | MIGRATION_TEST_DATABASE_URL for separately authorized disposable rehearsals and integration checks. |
| Production | No supported target. |

A different endpoint label cannot prove a branch name, parent or isolation. Multiple endpoints may serve one branch. Before any write, privately match the endpoint and branch ID to the disposable migration-test branch in the Neon console. Check for environment overrides, authorized privileges, unexpected objects and data. Stop on uncertainty. A child branch may inherit data from its parent. Never use the development connectivity probe to inspect this branch.

The operator privately sets distinct DEVELOPMENT_BRANCH_ID and MIGRATION_TEST_BRANCH_ID values from the Neon console. The shared verified_connection helper checks the exact value returned by PostgreSQL's current_setting('neon.branch_id', true) on the same direct connection and transaction used for the operation. Missing, unavailable and mismatched IDs stop the operation. The expected value must come from a trusted source. The check does not establish branch ancestry. Treat shell overrides as private configuration and review them before use.

Alembic owns the final commit after successful online execution. The rehearsal guard checks the known initial schema and locks existing tables before checking revision and emptiness. It is scoped to the initial CLI rehearsal. Review this guard before adding later revisions or running against populated databases. Never automate destructive downgrade against retained records.

## How the review was generated

Autogeneration compares the database catalog to registered model metadata and proposes Python operations. Always inspect both directions for unintended deletions, name changes, missing checks and index predicates. For the empty database, we used Alembic's produce_migrations and render_python_code inside a transaction explicitly set to READ ONLY, then rolled it back. The revision template was generated locally and populated with the reviewed output. This bypassed the online revision runner, which can initialize version tracking. Never assume ordinary autogeneration is read-only.

## Local PowerShell review

From the project root, these commands read local revision files and render SQL text. Offline mode never sends the SQL to a server. The last two commands write review files in an ignored directory.

~~~powershell
$python = '.\backend\.venv\Scripts\python.exe'
$config = 'backend\alembic.ini'
& $python -m alembic -c $config history
& $python -m alembic -c $config heads
New-Item -ItemType Directory -Force tmp\migration-review | Out-Null
& $python -m alembic -c $config upgrade head --sql | Set-Content -Encoding utf8 tmp\migration-review\upgrade.sql
& $python -m alembic -c $config downgrade eb06819c63cc:base --sql | Set-Content -Encoding utf8 tmp\migration-review\downgrade.sql
~~~

The reverse range tells offline Alembic where to start because it cannot query current revision state.

## Verified outcome on 30 December 2026

The verified disposable branch started empty on PostgreSQL 18.7 with pgvector 0.8.7. Upgrade to eb06819c63cc succeeded. Repeating it preserved table, index and constraint identities. With zero rows and no unexpected dependencies, downgrade returned to base with only the empty tracking table. Reapplication restored the same schema. All 21 live cases passed before and after reversal. Alembic reported no drift. The branch remains at eb06819c63cc with one tracking row and zero users, sessions or audit entries. Development and production were untouched. These results cover the initial empty-schema rehearsal, not migration of populated installations.

## Phase 3.2D development inspection

The initial upgrade on development succeeded after the pooled and direct connections matched the same expected server branch ID and logical database. All three account tables were empty, with one Alembic tracking row. ORM reads, API readiness and the HTMX panel passed. The rehearsal branch was left alone during this phase.

From the project root, inspect local history and the verified development database without writes. Current reads the applied revision. Check compares the schema with model metadata. For a detailed review, use a read-only transaction and inspect PostgreSQL catalogs for column defaults, named CHECK definitions, foreign key actions and partial indexes. Alembic comparison alone does not cover every constraint.

~~~powershell
$python = '.\backend\.venv\Scripts\python.exe'
$config = 'backend/alembic.ini'
& $python -m alembic -c $config history
& $python -m alembic -c $config heads
& $python -m alembic -c $config -x target=development current
& $python -m alembic -c $config -x target=development check
~~~

Development downgrade would erase account data and audit history. The CLI refuses downgrade, stamp, online autogeneration, symbolic upgrade targets and other unsupported operations. The initial guard pins the sole revision and its file digest, checks schema privileges and requires an empty schema. It will refuse a second development upgrade now that tables exist. Before later revisions review the expected predecessor, permitted schema changes, data preservation, privileges and recovery plan. These CLI checks do not restrict independent SQL clients.

## Repeating the Phase 3.2C rehearsal

Obtain fresh authorization before repeating database changes. Confirm the disposable branch first. Use the variables above. This command contacts the selected database to inspect the current revision.

~~~powershell
& $python -m alembic -c $config -x target=migration-test current
~~~

**Changes the database.** Apply the reviewed revision only after checking the target. Repeat to verify a no-op at the same revision.

~~~powershell
& $python -m alembic -c $config -x target=migration-test upgrade eb06819c63cc
~~~

**Live synthetic writes with rollback.** Run only on the empty, migrated test branch. The first command explicitly opts into [PostgreSQL tests](../backend/tests/test_postgres_live.py). The second compares schema and models without creating a revision. Ordinary pytest skips the live cases.

~~~powershell
& $python -B -m pytest -q backend/tests/test_postgres_live.py --live-target=migration-test --tb=no
& $python -m alembic -c $config -x target=migration-test check
~~~

A transaction groups operations until commit. Other connections cannot see these uncommitted inserts. A savepoint marks a place inside the transaction so one expected error can be rolled back without losing earlier fixtures. Tests check both the PostgreSQL SQLSTATE and the named constraint. On PostgreSQL 18.7 a restricted key update or deletion returns 23001. A missing referenced user returns 23503. The separate failed-transaction test rolls back the entire account and invalid session attempt. Independent verified connections check that no rows survived.

Before reversal verify revision, zero rows, all keys and indexes, absence of unexpected dependencies, and no data to retain.

**Destructive database change.** With only this revision applied, downgrade removes all three account tables and their data. Use only on the authorized disposable branch. Reapply the upgrade afterward to test reproducibility.

~~~powershell
& $python -m alembic -c $config -x target=migration-test downgrade base
~~~
