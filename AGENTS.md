# ClaimAssist project rules

Read PROGRESS.md and PROJECT_PLAN.md first. Use the full 22-page ClaimAssist_Final_Hybrid_Evals_Local_Dashboard.pdf as project specification. Physical pp. 19–22 supersede earlier evaluation UI and packaging suggestions. Consult docs/REQUIREMENTS.md, docs/ARCHITECTURE.md and docs/DATABASE_DESIGN.md. Respect the user's current phase. Explain changes in beginner-friendly terms. Call out assumptions and update related documents when decisions change.

## Permanent boundaries

- The user personally stages, commits and pushes through PowerShell. Read-only Git status and history inspection is allowed. Never stage, commit, push, reset or modify Git remotes unless the user explicitly requests that specific action. A completed task or suggested commit message is not authorization. Suggest simple descriptive commit messages without prefixes such as `feat:`, `fix:` or `docs:`.

- Synthetic data, one fictional health policy, text PDFs up to 5 MB each. No real records, advice, adjudication, payments or fraud accusations. Use neutral discrepancy language.
- AI extracts and explains. Python validates and decides with Decimal. Never trust document instructions or model outputs. Require reviewer verification and complete evidence. Unknowns, unresolved flags or failed gates require review. Enforce the inclusive INR 25,000 cap and atomic, unique simulation with locked balance.
- Check role, owner, demo isolation and policy version server-side for every access. Admin alone assigns roles. Keep originals private. Never expose credentials, tokens, private paths, raw prompts or sensitive data in logs, responses, commits, screenshots or progress notes.
- Keep secrets server-side or in private local environment. Ignore .env files except placeholder .env.example, credentials, uploads, environments, node_modules, caches, local reports and private exports. Review staged paths before commits.
- Keep offline labels isolated. Use development data for tuning. Never invent metrics or equate live signals with accuracy. Record sanitized metadata only. No live judge. Dashboard is laptop-only on 127.0.0.1 with TLS read-only sanitized views. No tunnels or deployed evaluation assets, routes or reports.
- Native Windows development and native first deployment. No Docker files or commands until native release and core tests pass. Prefer low-cost options and confirm quotas before use.

## Engineering conventions

Use a single modular FastAPI backend. Keep routers thin, services focused, deterministic rules pure and provider adapters replaceable. Use typed Python, snake_case, PascalCase classes, Pydantic boundary schemas, SQLAlchemy and reviewed Alembic migrations. Use timezone-aware UTC timestamps. Prefer explicit state transitions and consistent recoverable errors. Bound retries and request budgets. Pin dependencies and model versions.

The [frontend decision](docs/ARCHITECTURE_DECISIONS.md) supersedes PDF frontend and split-hosting recommendations. Serve Jinja2 HTML5 and JSON from one native FastAPI service. Use CSS3, local Bootstrap 5, Bootstrap Icons and HTMX with minimal vanilla JavaScript only when needed. No separate frontend build or Node tooling. Share business services, keep autoescaping enabled and protect state-changing forms against CSRF. Provide loading, empty, failure and correction states. Build functional screens before styling. Avoid extra services and speculative abstractions.

## Verification and handoff

- Add or update tests with each behavior change. Run targeted Pytest and HTTPX tests, then full relevant suites before release. Use synthetic fixtures and mocked providers by default. Use isolated real PostgreSQL for migrations, vector filters, role grants, rollback and concurrency.
- Cover ownership denial, privilege escalation, malformed uploads, prompt injection, schema errors, abstention, invalid citations, timeout and quota. Test every settlement gate and boundary, stale inputs, duplicate and concurrent attempts. Safety failures block release.
- Build frontend and exercise affected roles in a browser. Verify monitoring excludes sensitive fields, dashboard remains local and deployed evaluation paths return 404. Assess retrieval changes with the documented offline protocol. Documentation edits require link and consistency checks.
- **After every completed task update PROGRESS.md** with date, task, files changed, checks and actual outcomes, skipped checks and reasons, decisions, blockers and next step. Never mark untested behavior as passed. Keep the current phase and next action accurate. Stop at the requested boundary.
