# System architecture

The [typed policy fixture](POLICY_CONFIGURATION_GUIDE.md) and [synthetic generators](SYNTHETIC_DATA_GUIDE.md) run offline. The [private storage adapter](PDF_STORAGE_GUIDE.md) validates bytes in a bounded child process. The [intake router](../backend/app/routers/intake.py) registers only under enabled local authentication. /app and /api/v1 share one [service](../backend/app/services/intake.py) for authorization, transactions and explicit response fields. Policy confirmation is independent of indexing. A submitted claim waits without automated processing. [Extraction](EXTRACTION.md) has an internal assigned-reviewer service for revision-bound offline runs. Its schema is rehearsed in isolation. The opt-in Gemini CLI accepts only allowlisted synthetic fixtures.

Planned modular monolith (PDF pp. 2–9, 12, 15–22). One FastAPI service and one PostgreSQL database per environment. Development uses [Neon PostgreSQL with pgvector](DATABASE_SETUP.md). No worker fleet, extra vector database or separate monitoring service.

```text
Browser -> HTTPS FastAPI (Jinja2 HTML, HTMX fragments, local static files and JSON)
                                      ├─ private synthetic PDFs
                                      ├─ PostgreSQL application data + pgvector + text search
                                      ├─ bounded server-side AI calls
                                      └─ sanitized writes → monitoring schema
Laptop only
  isolated fixtures + test DB → offline scripts → private JSON/CSV ─┐
  sanitized views ← TLS SELECT by dedicated monitoring reader ─────┴→ local dashboard
```

## Policy retrieval

[Phase 4](RETRIEVAL.md) exposes a Python service behind the existing authenticated intake boundary. A policy steward explicitly indexes the approved fixture. Exact pgvector cosine search and English PostgreSQL keyword ranking return separate candidate lists. RRF combines their ranks. Development now serves 77 verified CareShield v1 chunks through authenticated retrieval. The [development console](RETRIEVAL.md#development-console) uses the application login, a live grant, server stewardship and Intake checks. No public search endpoint, background worker, answer model or change to deterministic claim rules.

## Request flow

- Follow the [frontend decision](ARCHITECTURE_DECISIONS.md). app/routers/web.py renders app/templates, while /static serves only app/static. Resolve both from the application directory. GET /app serves the home page and GET /app/health is registered only for development. It reuses application_health and the database_health dependency without internal HTTP. Rendering the landing page never runs the query. HTML routes stay outside the OpenAPI schema.
- Authentication forms use server-side Pydantic validation. Both HTML and JSON handlers call the same services. Apply [authentication](AUTHENTICATION.md), [access control](ACCESS_CONTROL.md) and [private storage](DOCUMENT_STORAGE.md) to every protected entry point.
- backend/app routers validate Pydantic requests, invoke services and serialize role-specific responses. Separate schemas from SQLAlchemy models. Alembic manages migrations. A private storage adapter uses opaque keys and authorized reads. Check size, PDF signature and parseability, delete temporary files even on failure. Keep persistent originals private for reviewer access.
- Policy ingestion uses PyMuPDF page text, heading boundaries and recursive splitting within pages where needed. Preserve source offsets and stable IDs. Store reviewer-approved rules separately from prose. Batch embeddings with pinned model and dimension. Publish only complete indexes. Re-index changed content as a new version.
- Claim extraction sends only necessary synthetic text to Gemini using structured output. Validate schema, preserve nulls and retain reviewer corrections separately. Bound duration and one schema retry. Use test doubles before provider integration.
- Retrieval filters both PostgreSQL full-text and pgvector rankings by selected authorized policy ID before ranking. Deduplicate by chunk ID and sum 1/(constant + one-based rank) across lists, with a fixed documented constant and stable ID tie break. [Phase 5](EVIDENCE.md) optionally reranks ten with local ONNX. The reviewer receives up to five verified passages. Keep hybrid as default. Verification is extractive and transient. No hosted inference or answer generation runs.
- Verification runs pure Python rules and discrepancy screening against validated fields and actual uploads. Generate explanations from findings and retrieved text. Check citations against the exact run, derive page numbers from storage and require reviewer support checks. Bad evidence leads to abstention. AI cannot change amounts, flags, roles or status.
- Review records verification, corrections and reasons. A clean verified review invokes the same guarded settlement service as an explicit retry. See [claim lifecycle](CLAIM_LIFECYCLE.md) and [transaction design](BUSINESS_RULES.md). Never hold database locks during AI calls.

## Phase 3.2A implementation review

The UI, API and connection infrastructure are present. [Applicant registration](REGISTRATION_GUIDE.md) is available only in explicit local development. [Authentication](AUTHENTICATION_GUIDE.md) requires an explicit enablement flag. Uploads and claims remain planned. Keep synchronous SQLAlchemy 2.x and psycopg 3 with the existing pooled Neon URL, TLS options, short pool wait, pre-ping and lifespan disposal. Direct connections remain reserved for Alembic and explicit diagnostics.

| Existing behavior | Required integration before use |
|---|---|
| core/database.py exposes one shared DeclarativeBase with named constraints and a request session. Closing does not commit. | Reuse that Base. Give each write one explicit service-owned transaction, starting before the first database read on that session. Avoid nesting a begin after an authorization query triggered autobegin. Recheck current authorization in the write transaction. Roll back on errors. |
| get_db translates every escaping SQLAlchemyError to DatabaseUnavailable. The global handler assumes a database readiness response. | Handle expected unique, check and stale-write conflicts inside the transaction boundary. Translate only after rollback. Keep the exact /health/db contract and use safe domain errors elsewhere. Validate monetary precision before binding values. |
| Sessions use expire_on_commit=False and static response schemas. | Never reuse ORM instances as authorization or balance evidence. Refresh locked rows explicitly and serialize minimal role-specific Pydantic responses. Avoid sharing a session across concurrent requests. |
| Alembic uses Base.metadata with direct NullPool access. The [account models](MODELS_GUIDE.md) register users, auth_sessions and audit_logs without DDL. | The [first revision](MIGRATIONS_GUIDE.md) was rehearsed on migration-test and applied to development. The [policy and claim models](CLAIM_MODELS_GUIDE.md) are registered on the same Base. The incremental revision ae636941ade2 is installed on development after isolated rehearsal. Online Alembic verifies the explicit target and exact branch ID. Development requires a matching populated baseline, locked comparisons and an independent post-commit read. All six tables passed read-only ORM checks. Never invoke create_all during startup. Keep unrelated schemas out of autogeneration. |
| Pydantic settings accept empty credentials and default to development. Enabled authentication validates private keys, fixed origin, explicit local environment, issuer, audience and lifetime. | Validate explicit environment, trusted origin, key material and issuer/audience in private auth configuration before allowing sign-in. Keep the credential-free preview usable. No secrets in template data, frontend assets or validation details. |
| With authentication disabled, public previews share a fixed handler. Enabled development uses [web_auth](../backend/app/routers/web_auth.py) and role dependencies instead. HTMX disables script execution and the health script only accepts marked status fragments. | Keep record-level authorization on all subsequent transitions. Share service checks across HTML and JSON. Use a separate CSRF-aware form path, safe 401/403 fragments and no-store pages. Do not reuse the diagnostic swap rule for authentication. |

The [schema dictionary](DATABASE_DESIGN.md) and [migration order](../PROJECT_PLAN.md) are the implementation references. Configuration, metadata imports and error mapping above are review findings, not changes to running code.

## HTTP contract (p. 8)

The existing application exposes GET /, GET /health (liveness only), GET /health/db (pooled database readiness), /docs, /redoc and /openapi.json. POST /auth/register uses bounded JSON, generic HTTP 200 responses and an atomic applicant and audit transaction. The planned business routes below use the /api/v1 prefix. Paths sharing a row inherit the same identity checks.

| Actor | Routes |
|---|---|
| Local auth, implemented without /api/v1 | GET /auth/csrf, POST /auth/register and POST /auth/login use anonymous protection. GET /auth/me loads the active account. POST /auth/logout revokes one session using session-bound proof. |
| Authorized users | GET /policies, GET /claims, GET /claims/{id}/report, GET /claims/{id}/settlement with scoped fields |
| Authorized reviewer with policy management permission | POST /policies, POST /policies/{id}/index |
| Applicant | POST /claims, POST /claims/{id}/documents for own editable claim |
| Authorized reviewer or internal workflow | POST /claims/{id}/extract, /verify, /screen, /review and /settle under the same claim prefix |

Proposed additions include PATCH /users/{id}/role and account controls for admins, GET /claims/{id}/documents/{document_id} for authorized originals, flag resolution in review payload and GET /settlements for scoped history. Enforce pagination, consistent error code/message/request ID and no private paths. Use 201 for creation, 401 for missing authentication, 403/404 for denied records, 409 for state conflicts, 422 for invalid fields, 413 for oversized files and 429 for rate limits. Return retryable failures on upstream outages.

## Web response boundary

The app factory disables framework debug output. Set APP_ENV=production explicitly for deployment. The development HTML router is separate from the operational JSON endpoints. The response layer in backend/app/core/responses.py uses safe status text, omits raw exceptions and keeps HTML pages, HTMX fragments and API JSON separate. Unhandled request exceptions are contained before reaching server traceback logging. Keep access logs disabled for local runs. Future diagnostics must use only approved metadata.

All responses deny framing, MIME guessing, cross-origin referrer disclosure and unused browser permissions. Enabled HTML uses same-origin referrers so native POST can pass exact origin checks. The /app interface also uses no-store and a same-origin content security policy with data images for icons. Swagger and ReDoc retain their existing asset behavior. Before public release verify HTTPS, HSTS at the hosting boundary and documentation exposure. Extend the local session and CSRF controls to future forms and add resource authorization and request budgets.

## Hybrid evaluation boundary

Planned backend/app/observability/runtime_checks.py will enforce the [verification contract](REQUIREMENTS.md). tracing.py will record only allowlisted [metrics](DATABASE_DESIGN.md), including failed runs. Monitoring failures must neither authorize actions nor roll back completed business transactions. No raw request logging. No live judge.

Local tools/local_dashboard.py reads backend/evaluation/reports and sanitized views via a separate private read-only URL over TLS. Install Streamlit separately on the laptop later. Proposed launch from root is `streamlit run tools/local_dashboard.py --server.address 127.0.0.1 --server.port 8501`. No tunnels, forwarding, public hosting, public dashboard assets, deployed admin pages, execution APIs or report routes. Exclude tools and evaluation artifacts from release packaging.

- Offline tab compares all three variants, metrics, counts and failures in tables and charts.
- Live tab filters by date/configuration and shows retrieval, rerank and generation latency, schema and citation errors, abstentions and counts. Show unavailable data clearly when disconnected. Never infer factual accuracy from successful checks.

## Native release runbook (future Stage A)

1. Pin dependencies and model IDs in one GitHub repository. Separate development, evaluation and managed demo databases and credentials. Check current prices, quotas, cold starts, extension support and private storage durability before choosing providers.
2. Plan a reviewed deployment migration and repeatable isolated demo setup for fictional clauses, accounts, balances, verified fields and known cases. The proposed release seed command is future work. For Phase 3 use the [temporary PostgreSQL acceptance procedure](MIGRATIONS_GUIDE.md#fresh-postgresql-acceptance).
3. Native service such as Render, root backend, build `pip install -r requirements.txt`, start `uvicorn app.main:app --host 0.0.0.0 --port $PORT`. Set DATABASE_URL, JWT_SECRET, GEMINI_API_KEY and provider secrets server-side. Use one origin without cross-origin middleware. Verify GET /health.
4. Package app/templates and app/static with the native service. Require HTTPS, short-lived isolated sessions, request limits, per-session and global AI budgets. Provide a clearly labelled fallback walkthrough.
5. Test fresh browser, restart persistence, denied access and provider failures. Verify dashboard, reports and evaluation paths return real 404s on the single host. See [release gates](../PROJECT_PLAN.md). Docker stays deferred.

## Verification

[Phase 6B](VERIFICATION.md) adds deterministic comparison and calculation services with an assigned-reviewer report. The local FastAPI router remains behind enabled authentication. The report path checks installed schema explicitly. No startup migration, new provider request or claim transition is required.
