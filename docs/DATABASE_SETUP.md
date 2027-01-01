# Development database setup for Neon PostgreSQL with pgvector

**Phase 2.4 complete.** Both Python connections passed SELECT 1 and returned PostgreSQL 18.7, pgvector 0.8.7 and distance 5 on 30 December 2026.

## Retrieval setup

Development is at d4b32790ac61. The established migration-test application database remains on b741ec68d309. Use [the Phase 4 guide](RETRIEVAL.md) for optional CPU dependencies, pinned model cache, local checks and the isolated test database. Do not replay the completed development migration. The index is ready. Use the [private console](RETRIEVAL.md#development-console) in inspect mode.

## Fresh checkout and initialization

1. Copy the HTTPS clone URL from GitHub and run `git clone <repository-url> ClaimAssist` with the placeholder replaced, then `Set-Location ClaimAssist`. Follow the [Windows setup](../README.md#run-locally-on-windows) to create the Python 3.11 environment, install pinned development requirements, check packages and copy the placeholder configuration once.
2. Keep pooled and direct development URLs and the distinct direct migration-test URL in the private environment file. Confirm both expected branch IDs from Neon. For authenticated local use set development explicitly, enable authentication, configure the loopback origin and supply separate random signing secrets. Never reuse keys or put secrets on a command line.
3. For an existing development database confirm the reviewed application revision before starting. For an isolated fresh rehearsal follow the [acceptance procedure](MIGRATIONS_GUIDE.md#fresh-postgresql-acceptance). It creates the temporary logical database, enables vector, runs all three migrations and repeats the seed. No separate reference rows are required. The rehearsal removes its database and cannot initialize persistent development. A new permanent environment requires a separately reviewed target and migration authorization. Do not repoint the rehearsal at it.
4. On a prepared development database follow the [administrator bootstrap](ADMIN_GUIDE.md#first-administrator) once. Applicants register normally. An administrator promotes a registered reviewer. Configure the designated steward and follow [policy publication and verification](POLICY_MANAGEMENT_GUIDE.md). The versioned configuration and PDF are inputs, never automatic approval. Applications create claims, documents, revisions and events through services.
5. Use the [local startup and test commands](../README.md#run-locally-on-windows). Check both health endpoints. Ordinary pytest runs block PostgreSQL. Keep isolated acceptance credentials separate from any deployment.

## Why Neon and pgvector

The Windows inventory found no usable local PostgreSQL installation. Managed PostgreSQL avoids maintaining a local server and matching extension build. We can keep relational records, full-text search and vector search in one database. Check plan limits and costs before use. Keep development separate from evaluation and the public demo.

An embedding is a list of numbers representing text. pgvector lets PostgreSQL store and compare these lists. Later, ClaimAssist will combine similar policy passages with keyword matches from the authorized policy version. Similarity alone cannot establish coverage.

## SQL reference for a fresh development database

These steps are for reproducing setup. No repeat is needed for the reported checks. In the Neon SQL editor, select the intended development branch and database. With a role allowed to enable extensions, run the [pgvector setup statement](https://neon.com/docs/extensions/pgvector) once per database.

```sql
CREATE EXTENSION IF NOT EXISTS vector;
```

Verify the installed version and calculate a distance without creating a table.

```sql
SELECT extversion FROM pg_extension WHERE extname = 'vector';
SELECT '[0,0,0]'::vector <-> '[3,4,0]'::vector AS distance;
```

Expect one version row and a Euclidean distance of 5. These are example expectations. If the version row is missing, check the database selection and extension permissions before continuing.

## Private configuration

Keep the three defaults in `backend/.env.example` and all private fields empty there. On a fresh checkout, copy it to `backend/.env` only if absent. Never overwrite an existing local file. Configure database access privately. Keep debug mode off.

Use Neon’s connection settings for the same development branch and database. Preserve TLS settings. See [Neon connection pooling](https://neon.com/docs/connect/connection-pooling).

| Variable | Use |
|---|---|
| `DATABASE_URL` | Pooled endpoint for normal SQLAlchemy requests. Neon reuses server connections across transactions. Avoid relying on session state between transactions. |
| `DIRECT_DATABASE_URL` | Direct development endpoint for Alembic, the opt-in probe and collision checks. |
| `DEVELOPMENT_BRANCH_ID` | Private development identity from the Neon console. Both distinct IDs are required for verified online operations. |
| `MIGRATION_TEST_BRANCH_ID` | Private expected branch ID copied independently from the Neon console. Required for online Alembic and opt-in live tests only. |
| `MIGRATION_TEST_DATABASE_URL` | Optional direct endpoint for the isolated migration-test branch. See [migration targeting](MIGRATIONS_GUIDE.md). |

Use a limited application role and restrict schema changes to a migration role. Keep URLs, JWT secrets and API keys in private backend configuration. Never put them in frontend variables, logs, screenshots, chat or Git. Verify that `git check-ignore backend/.env` returns the path before adding any secrets.

## How Python connects

SQLAlchemy 2.1.10 is the Python database toolkit. Its engine manages access through the synchronous psycopg 3.3.11 driver. The code selects that driver while retaining the URL query parameters, including TLS options. The connection timeout is 10 seconds.

Connection pooling lets requests reuse open connections. The local pool permits two connections per process with no overflow and waits up to five seconds for a free slot. It checks reused connections before handing them out. Neon also pools transactions on the server. Shutdown disposes of the local pool.

A session groups database work for one request. The get_db dependency closes it even if a query fails. Closing releases its connection and rolls back uncommitted changes. The ORM (object-relational mapper) connects Python classes to rows. Base collects their table definitions as metadata. No tables are created on startup.

Alembic 1.20.1 manages migrations, versioned scripts describing schema changes. Its online environment requires explicit target selection and permits only the reviewed incremental upgrade on development after the account baseline matches. Development advanced from eb06819c63cc to ae636941ade2. The six application tables are users, auth_sessions, audit_logs, policies, claims and claim_documents. The upgrade guard rejects replay at the new revision. Before any future change verify a fresh recovery checkpoint and follow the [preservation procedure](MIGRATIONS_GUIDE.md). Use verified branch identity and a direct connection without pooling. The configuration file holds no credentials. alembic/env.py imports the [six-model package](CLAIM_MODELS_GUIDE.md). Register future models in that package before comparing Base.metadata with the verified disposable branch. Review generated changes against the [planned schema](DATABASE_DESIGN.md) and test rollback in isolation.

## Verification

Each migration connection validates the actual server branch ID against the expected private setting on every connection before releasing it to Alembic or integration tests. The selector checks all three URL settings locally for collisions. Only the selected migration target is contacted. Development preflight separately confirmed the pooled application and direct migration connections reached the same expected branch and logical database. See [inspection commands](MIGRATIONS_GUIDE.md). The development probe below is separate.

Run the [opt-in check](../README.md) only against development. It opens read-only transactions on both connections and checks the queries above. The pgvector Python package (0.5.1) and PostgreSQL extension have independent versions. No live access is needed for pytest.

GET /health/db checks only the pooled query. A 503 means to check private configuration, network access and database availability. GET /health stays independent. For diagnosis, use the probe's failure stage and keep raw driver errors private.
