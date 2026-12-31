# ClaimAssist development plan

Build a small working claim flow first. Extend it one tested step at a time. Read [requirements](docs/REQUIREMENTS.md), [architecture](docs/ARCHITECTURE.md), [database design](docs/DATABASE_DESIGN.md), [working rules](AGENTS.md) and [progress](PROGRESS.md).

Phase 2 is complete by owner confirmation, including the first local commit and GitHub push. Phase 3.1 design approved. Phase 3.2A adds [account mappings](docs/MODELS_GUIDE.md) only. Preserve the [server-rendered frontend](docs/ARCHITECTURE_DECISIONS.md). Phase 3.2C passed on migration-test. Phase 3.2D applied the same revision to development. Phase 3.2E owner verification and push confirmed. Phase 3.3 complete. Phases 3.4 and 3.5 complete. Phases 3.6–3.8 complete. Phase 3.9 implementation and isolated verification complete. Owner confirmed administrator and reviewer provisioning. Phase 3.10A verified on migration-test. Phase 3.10B completed after the owner resolved the account mismatch. Development is at ae636941ade2. Phase 3.11A documents one approved [hospitalization policy](docs/policy/CARESHIELD_POLICY_V1.md) for health insurers and Third-Party Administrators (TPAs). Keep this single domain. Phases 3.11B, C and D completed offline. [Approved bindings](docs/policy/POLICY_RULE_SPECIFICATION.md), policy PDF, synthetic fixtures and private storage are ready for future application integration. Next plan authenticated policy management and scoped claim submission. The owner handles staging, commits and pushes in PowerShell.

| Phase | Work and learning goal | Acceptance criteria before moving on |
|---|---|---|
| 1. Planning | Read all pages, inspect Windows and design boundaries | Six linked documents exist, versions and uncertainties recorded, no setup or implementation |
| 2. Native setup | Inspect existing Git metadata before reuse. Learn virtual environments, Jinja2 and HTMX, SQL and migrations. Use [Neon PostgreSQL with pgvector](docs/DATABASE_SETUP.md) for development. Check quotas and costs before use. Set ignores before tracking anything | One repository, isolated Python environment, pinned install and verified HTML, local assets and partial updates, disposable DB connects, vector extension and similarity query work, health check responds, no secrets tracked |
| 3. First workflow | Create migrations, synthetic accounts and fictional policy. Implement registration, login, scoped claims, private upload and Jinja2 forms | Fresh DB migrates and seeds twice without duplicates. Applicant submits a text form and bill. Reviewer sees permitted files. Other applicants, unauthorized roles, oversize and unreadable inputs fail safely |
| 4. Policy search | Author rules and clauses, index pages, build development labels and vector, keyword and fused search | Known query returns traceable chunks, reindex is safe, wrong version excluded in both searches. Save baseline configuration |
| 5. Reranking and reports | Add reranker, structured explanations and source viewer. Start with doubles, then bounded provider calls | Compare three variants on development examples, inspect top ten to five, verify page links. Empty evidence, foreign citations, PDF instructions, malformed output and provider failures cannot produce unsupported approval |
| 6. Review and simulation | Extract fields, build Decimal rules, neutral flags, corrections, review queue and history. Implement transaction | All mandatory review cases pass. Test below, at and above cap, partial and zero coverage, stale review, duplicate invoice, expired policy, repeat and parallel requests, rollback and shared balance. Exactly one deduction per valid claim |
| 7. Offline benchmark | Complete and manually verify 50 questions and 20 bundles. Run development, freeze settings, then run held-out comparison | Confirm 20/30 and 8/12 splits, no label leakage, isolated balances, all required metrics and counts in private JSON/CSV. Investigate failures. False automatic settlements block release. Document any retest as such |
| 8. Monitoring and private dashboard | Add sanitized metrics, restricted views, retention and two laptop tabs | Test allowlist, denied DB reads and writes, pruning and monitoring outage. Local dashboard reads reports and sanitized test records, filters live signals and binds only to loopback. No public build artifacts or routes |
| 9. Native Stage A | Run release checklist in architecture. Publish reviewed GitHub source and deploy one native FastAPI service for HTML and JSON, private storage and managed PostgreSQL when authorized | Fresh browser completes isolated demo. Verify health, HTTPS, same-origin access, quotas, timeout, restart, ownership, dashboard/report/eval 404s and laptop-only live reads. Confirm no credentials or private exports published |
| 10. Portfolio handoff | Reproduce README setup, API and tests. Record 2–5 minute demo with links and labelled fallback | Show before/after reranking, abstention, duplicate flag, clean simulation and review. Screen-share local results and a real failure privately. Only describe improvements supported by measurements |
| 11. Optional Stage B | Only after native release and core tests pass, consider backend Dockerfile matching tested Python and .dockerignore excluding secrets, uploads, caches and weights | Test build, reachable dev DB, health and workflow before committing packaging. Native demo stays usable. Compose and image publishing unnecessary |

## Phase 3.1 design and proposed migration order

Use the [schema dictionary](docs/DATABASE_DESIGN.md) and [integration review](docs/ARCHITECTURE.md). Each increment needs authorization.

| Order | Dependencies and scope | Acceptance |
|---|---|---|
| 3.2A Account models | Shared Base, named constraints, users, auth_sessions and account-only audit_logs. | Offline mapper, metadata, PostgreSQL compilation and regression tests. |
| 3.2B Identity migration | [Initial revision](docs/MIGRATIONS_GUIDE.md) with users first. Read-only comparison and offline SQL only. | One head, reviewed SQL both ways, unchanged test catalog. |
| 3.2C Isolated enforcement (complete) | Verify the disposable branch before applying any revision. | Fresh isolated upgrade. Reject invalid roles, duplicate scoped emails, invalid session lifetimes and orphan grants. Check UTC timestamps, rollback, downgrade and re-upgrade. |
| 3.2D Development (complete) | Verified both connection paths and applied only eb06819c63cc. | Empty account tables, matching ORM and revision, no drift, API and HTMX connected. |
| 3.3 Local registration (complete) | [Password hashing and applicant API](docs/REGISTRATION_GUIDE.md) | Offline API regression and verified rollback-only registration tests passed. |
| 3.4 and 3.5 (complete) | [Local authentication backend](docs/AUTHENTICATION_GUIDE.md) and CSRF | Verified signed access, independent sessions, revocation, failure rollback, browser cookies and origin checks. |
| 3.6–3.8 (complete) | [Browser forms](docs/AUTH_FRONTEND_GUIDE.md), role checks and protected workspaces | Tested corrections, CSRF, redirects, role separation, history, expiry and logout with synthetic fixtures. |
| 3.9 complete | [Private bootstrap, recovery and administrative controls](docs/ADMIN_GUIDE.md) | Offline, browser and rollback-only PostgreSQL checks passed. Owner confirmed account verification. |
| 3.10A complete | [Policy and claim models](docs/CLAIM_MODELS_GUIDE.md) and incremental migration | Verified on the disposable branch before the separate development upgrade in 3.10B. |
| 3.10B complete | Applied only ae636941ade2 on verified development | Preserved every account, session and audit row. Verified six ORM mappings and anonymous application behavior. |
| Phase 3 submission | Use policies, claims and claim_documents. Extend audit_logs with policy and claim FKs, revision and transition constraints after parents exist. | Idempotent synthetic seed, one submission and restricted [file access](docs/DOCUMENT_STORAGE.md). Keep submissions queued before processing exists. |
| Phase 4 | Check vector extension. Populate the optional policy embedding metadata and add policy_chunks after model and measured dimension are pinned. | Check version filtering, exact vector and text baselines and safe reindexing. |
| Phases 5–6 | Add claim_extractions, its audit FK, claim_checks then check_citations. Add reviews after checks, coverage_balances after users and policies, settlements last. | Verify [lifecycle](docs/CLAIM_LIFECYCLE.md), [gate boundaries](docs/BUSINESS_RULES.md), evidence, stale writes, parallel retries and shared balances. |
| Phases 7–8 | Keep offline labels separate. Add monitoring.run_metrics and private correlation id, then views and grants in a dedicated revision. Defer run_events. | Test pruning, outage, denied access and missing public evaluation routes. |

### Migration safety

1. Reserve migration-test for disposable rehearsals. The pinned development step has been applied. Review the next migration and recovery checkpoint separately. Production is disabled. Confirm branch identity and separate restricted application and migration roles. Reject unexpected, missing or production targets before DDL. Stop if isolation cannot be confirmed.
2. Use direct migration access and pooled runtime access. Keep reviewed revisions in version control. Import introduced models into Alembic metadata and review generated SQL, grants, constraints, indexes, nullability and destructive changes. No startup table creation.
3. Check vector in each isolated database. A privileged owner enables it only when needed. Do not drop a shared extension during downgrade. Keep pending policy versions unindexed until complete.
4. Rehearse fresh upgrade, second no-op upgrade, drift check, invalid fixtures, injected failure rollback, reverse-order downgrade and re-upgrade on disposable synthetic data. Remove dependent FKs and views before parents. Use separate real connections for concurrency.
5. Before any future production release, verify backups and restore, compatible expansion and backfill before tightening constraints, deployment order and lock timeouts. Use one approved migration job. Prefer corrective forward changes for populated tables. No automatic destructive rollback.

### Owner choices

Follow the [approved decisions](docs/ARCHITECTURE_DECISIONS.md). Confirm signing key custody before enabling authentication, document retention before uploads, embedding dimensions in Phase 4 and detailed fictional policy terms before simulation.

After each task, record evidence in PROGRESS.md. Pause at unresolved decisions affecting safety or cost. Do not interpret this roadmap as permission to deploy or buy services.
