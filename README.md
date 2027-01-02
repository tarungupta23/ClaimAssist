# ClaimAssist

**Phase 6B.9 · Development upgrade verified.** [Run the synthetic verification demonstration and inspect all 29 bindings](docs/VERIFICATION.md). [Development reached a65be47209cf](docs/MIGRATIONS_GUIDE.md#development-verification-window). All three new tables are empty. The assigned reviewer report requires a compatible extraction. No settlement operation is enabled.

**Phase 6A accepted for synthetic extraction.** [Synthetic extraction setup and measurements](docs/EXTRACTION.md) cover offline parsing, Gemini configuration and isolated persistence. Live Gemini verification used all 12 authorized attempts. Five structured responses succeeded. See the guide for failure rates and source checks. No processing route is enabled.

**Phase 5 complete.** Reviewers can use **Policy evidence** at `/app/evidence`. [Run the local models, inspect citations and compare results](docs/EVIDENCE.md). Hybrid search is the default. Local reranking is optional.

**Phase 4 complete. CareShield v1 is indexed on development.** See [local model setup and measured retrieval](docs/RETRIEVAL.md). The index survived both subsequent migrations. Use the authenticated [inspection console](docs/RETRIEVAL.md#development-console) to search the 77 verified chunks. No migration or reindex is needed.

**Phase 3 complete.** Read the [business history guide](docs/BUSINESS_HISTORY_GUIDE.md) before authenticated use. The existing migration-test application database remains at b741ec68d309. [Fresh PostgreSQL acceptance](docs/MIGRATIONS_GUIDE.md#fresh-postgresql-acceptance) passed twice through initialization in one isolated transaction. No default account or mandatory database seed is installed.

ClaimAssist focuses exclusively on hospitalization claim verification for health insurers and Third-Party Administrators (TPAs). This AI/GenAI portfolio project uses one fictional product. The owner approved [CareShield v1](docs/policy/CARESHIELD_POLICY_V1.md), its [document matrix](docs/policy/DOCUMENT_REQUIREMENTS.md), [structured rules](docs/policy/POLICY_RULE_SPECIFICATION.md), [worked examples](docs/policy/WORKED_CLAIM_EXAMPLES.md) and [retrieval plan](docs/policy/RAG_READINESS.md). Phases 3.11B–D provide the [policy PDF](samples/policies/CareShield_Hospitalization_Protect_v1.pdf), [typed configuration](docs/POLICY_CONFIGURATION_GUIDE.md), [demo documents](docs/SYNTHETIC_DATA_GUIDE.md) and [private storage foundation](docs/PDF_STORAGE_GUIDE.md). Run the offline commands in these guides before use. Authenticated local development now supports [policy stewardship](docs/POLICY_MANAGEMENT_GUIDE.md) and [claim submission and assignment](docs/CLAIM_SUBMISSION_GUIDE.md). No claim extraction or automated decisions are enabled.

ClaimAssist is a student engineering project exploring how a reviewer could verify a health insurance claim against specific clauses in one fictional policy. The current application is a working web prototype with an operational database readiness check.

**Synthetic data only.** Never use real medical records. All proposed balances and settlements are fictional. A discrepancy calls for review. It does not establish fraud. This project provides no medical advice, insurance adjudication or payments.

## Current status

| Implemented | Planned |
|---|---|
| [Local applicant registration](docs/REGISTRATION_GUIDE.md) with Argon2id, throttling and atomic auditing | Future claim ownership |
| [Opt-in local JWT, revocable sessions and CSRF](docs/AUTHENTICATION_GUIDE.md) | Production hardening |
| [Authentication forms and role-protected workspaces](docs/AUTH_FRONTEND_GUIDE.md) | Normal processing entry to corrections |
| [Private administrator provisioning, reviewer management and audit history](docs/ADMIN_GUIDE.md) | Business history deployment |
| Verified policy library, private uploads, scoped claim history, atomic assignment | Processing and review history |
| JSON health endpoints and a development-only HTMX status panel | Reviewer sign-off and generated claim explanations |
| Development database with [three account tables](docs/MODELS_GUIDE.md), three claim-domain tables and readiness checks | Additional business tables and deterministic claim rules |
| Automated tests for routing, safety boundaries and failures | Offline benchmarks, sanitized monitoring, private dashboard and native release |

There are no live claims, deployed services or measured AI results. A browser and Python are enough to explore the previews without credentials.

## Technology and architecture

- **Server** — Python 3.11, FastAPI, Uvicorn, Pydantic and Pydantic Settings.
- **Interface** — Jinja2, HTML, CSS, locally hosted Bootstrap 5, Bootstrap Icons and HTMX. A small script handles diagnostic failures.
- **Database** — Neon PostgreSQL with pgvector, synchronous SQLAlchemy and psycopg 3. The initial [Alembic revision](docs/MIGRATIONS_GUIDE.md) was applied to development. The [policy, claim and document revision](docs/CLAIM_MODELS_GUIDE.md) was rehearsed on migration-test and applied to development at ae636941ade2. Authenticated intake uses those tables. No permanent ingestion was performed during testing. Production has no migration target.
- **Testing** — pytest and HTTPX via FastAPI TestClient.

```mermaid
flowchart LR
    Browser -->|Same origin| API["FastAPI"]
    API --> Pages["Jinja2 pages and HTMX fragments"]
    API --> JSON["JSON API"]
    API --> Assets["Local CSS, fonts and scripts"]
    API -->|Explicit readiness check| DB["Neon PostgreSQL + pgvector"]
    Probe["Optional read-only probe"] -->|Pooled and direct| DB
```

One native Python service will serve HTML, static assets and JSON. The [architecture decision](docs/ARCHITECTURE_DECISIONS.md) explains why this project uses server rendering. No frontend build step is required.

### Repository layout

```text
backend/
  app/
    main.py                  Application factory
    core/                    Settings, sessions and safe responses
    routers/                 JSON and web handlers
    schemas/                 Typed response models
    templates/               Pages, layouts, components and fragments
    static/                  Local public assets and vendor licenses
    models/ services/ observability/   Reserved packages
  alembic/                   Migration environment and template
  alembic.ini                Migration settings without credentials
  evaluation/                Reserved for offline experiments
  tests/                     Offline application tests
  check_database.py          Opt-in development probe
  requirements*.txt          Pinned runtime and test packages
  .env.example               Safe settings template
docs/                        Design, setup and learning guides
```

## Run locally on Windows

Follow [fresh checkout and database setup](docs/DATABASE_SETUP.md#fresh-checkout-and-initialization) for cloning, the isolated migration rehearsal and first administrator provisioning. Use PowerShell at the repository root. Prerequisites are Python 3.11 with the Windows Python launcher, pip, a browser and network access for the initial package installation. Git is useful for obtaining the source. A PostgreSQL server is optional for the preview.

### 1. Create the environment and install dependencies

```powershell
if (-not (Test-Path .\backend\.venv)) {
    py -3.11 -m venv backend\.venv
}
.\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
.\backend\.venv\Scripts\python.exe -m pip check
```

The [development requirements](backend/requirements-dev.txt) include the [runtime requirements](backend/requirements.txt). Invoking the interpreter directly keeps packages in the project environment without changing PowerShell activation settings.

### 2. Configure local settings

The preview works with defaults. To create a private configuration file on a fresh checkout, copy the example only if the destination is absent.

```powershell
if (-not (Test-Path .\backend\.env)) {
    Copy-Item .\backend\.env.example .\backend\.env
}
git check-ignore backend/.env
```

In a Git checkout the last command should return the ignored path. Keep credentials out of the example, terminal output and Git.

| Setting | Purpose |
|---|---|
| `APP_NAME` | Defaults to ClaimAssist |
| `APP_ENV` | Defaults to development. Set explicitly to production before deployment to remove the HTML diagnostic route |
| `POLICY_STEWARD_EMAIL` | Optional exact synthetic reviewer email in the server environment. Unset denies management. |
| `DEBUG` | Leave false. Framework debug pages are disabled |
| `DATABASE_URL` | Pooled development connection for readiness and enabled authentication |
| `DIRECT_DATABASE_URL` | Direct connection for development Alembic and the optional probe |
| `DEVELOPMENT_BRANCH_ID` | Private expected development identity. Both distinct IDs and both branches’ connection settings are required for online migration checks |
| `MIGRATION_TEST_BRANCH_ID` | Private expected branch identity for test-only migrations and integration checks |
| `MIGRATION_TEST_DATABASE_URL` | Optional isolated direct connection for rehearsals, live tests and endpoint comparison |
| `AUTH_ENABLED`, `APP_ORIGIN` | Default off. Local authentication requires explicit development and http://127.0.0.1:8000 |
| `JWT_SECRET`, `CSRF_SECRET` | Separate private random keys required when enabled. Never put values in the example |
| `JWT_ISSUER`, `JWT_AUDIENCE`, `JWT_ACCESS_MINUTES` | Local issuer, browser audience and fixed 15-minute lifetime |
| `GEMINI_API_KEY` | Reserved for future work |

### 3. Start the application

```powershell
.\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --no-access-log --no-proxy-headers
```

Visit [the local home page](http://127.0.0.1:8000/app). With AUTH_ENABLED=true choose **Sign in** for your existing synthetic account. In disabled mode choose **Explore Dashboard** or **Reviewer preview** for data-free layouts. Press **Ctrl+C** in the server terminal to stop it.

| Endpoint (GET unless specified) | Purpose |
|---|---|
| `/app` | Landing page and planned workflow |
| `/app/dashboard`, `/app/policies`, `/app/claims`, `/app/claims/new` | Applicant only when enabled |
| `/app/reviewer`, `/app/review-queue` | Reviewer only when enabled. No cases |
| GET and POST `/app/register`, `/app/login` | Enabled only. Applicant registration and local sign-in |
| POST `/app/logout`, GET `/app/admin` | Enabled only. Current session sign-out and administrator overview |
| `/app/admin/users`, `/app/admin/audit` | Administrator-only account management and read-only event history |
| `/app/health` | Development-only HTML fragment requested by **Refresh status** |
| `/`, `/health` | API welcome and independent application liveness |
| `GET /auth/csrf`, `POST /auth/register`, `POST /auth/login` | Opt-in development only. Obtain CSRF proof before submitting synthetic JSON credentials |
| `GET /auth/me`, `POST /auth/logout` | Current profile and session revocation. See [local testing instructions](docs/AUTHENTICATION_GUIDE.md) before writing data |
| `/health/db` | Pooled database query. Returns 200 when connected and 503 when unavailable |
| `/docs`, `/redoc`, `/openapi.json` | Swagger UI, ReDoc and API schema |

Without database settings, a healthy application and an unavailable database are expected. The preview home page performs no database query. Signed-in pages verify the database session. Expand **Development check** to request a check explicitly.

### 4. Run offline tests

```powershell
.\backend\.venv\Scripts\python.exe -m pytest -q backend/tests
```

No running server or live credentials are needed. The pinned Starlette TestClient currently issues an HTTPX deprecation warning. See the [frontend guide](docs/FRONTEND_GUIDE.md) for the HTMX lifecycle, accessibility and error behavior.

### 5. Optional live development database check

Follow [database setup](docs/DATABASE_SETUP.md) to select an isolated Neon development database, enable the vector extension and configure the pooled and direct settings privately with TLS. Confirm current quotas and costs first. Run the following only when both connections are configured.

```powershell
.\backend\.venv\Scripts\python.exe backend/check_database.py
```

The probe runs read-only checks for connectivity, PostgreSQL and extension versions, and vector distance. No application tables are required.

## Roadmap and evaluation boundaries

1. After separate authorization, plan ownership checks and private text PDFs up to 5 MB each.
2. Combine keyword and vector retrieval, rerank clauses and check citations against the authorized policy version.
3. Use Python and Decimal for validation. Require verified evidence, reviewer confirmation and no unresolved flags. Limit automatic simulation to cases with sufficient coverage and both requested and verified eligible amounts within the inclusive INR 25,000 cap and deduct fictional coverage at most once.
4. Compare retrieval variants on isolated synthetic datasets. Keep labels, private reports and detailed monitoring outside the public application. The planned local Streamlit dashboard will bind to 127.0.0.1 and read only sanitized views over TLS and local reports. Live signals cannot establish accuracy.
5. Verify safety and reproducibility before a native release. No deployment has taken place.

## Project documentation

[Roadmap](PROJECT_PLAN.md) · [Progress](PROGRESS.md) · [Requirements](docs/REQUIREMENTS.md) · [Architecture](docs/ARCHITECTURE.md) · [Database design](docs/DATABASE_DESIGN.md) · [Contributor instructions](AGENTS.md)

Third-party assets retain their upstream notices for [Bootstrap](backend/app/static/vendor/bootstrap/LICENSE), [Bootstrap Icons](backend/app/static/vendor/bootstrap-icons/LICENSE) and [HTMX](backend/app/static/vendor/htmx/LICENSE).
