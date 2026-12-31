# Architecture decisions

## 003 — Single hospitalization workflow for health insurers and TPAs

Owner-confirmed scope, 31 December 2026. Preserve the existing FastAPI architecture and Policy, Claim and ClaimDocument mappings. Use one fictional hospitalization product. Keep deterministic expense calculations separate from reviewer decisions and application simulation gates. AI can extract and explain only. The [CareShield terms and rule bindings](policy/POLICY_RULE_SPECIFICATION.md) have owner approval. This decision introduces no executable processing, database change or second active product.

## 001 — Serve HTML and JSON from FastAPI

Accepted by the project owner on 30 December 2026 for Phase 2.5A.

The original 22-page specification recommends React, Vite, Material UI and separate static hosting. This decision supersedes those frontend and packaging recommendations, including the split deployment described on physical page 21. The original PDF is unchanged. Its native-first release order and the private evaluation requirements on pages 19–22 remain binding.

Use FastAPI, Jinja2, HTML5, CSS3, Bootstrap 5, Bootstrap Icons and HTMX. Add small vanilla JavaScript only for behavior these tools cannot provide. The original top-level frontend/ directory was empty and is no longer needed. It remains untouched.

The developer knows Python and Java and is learning JavaScript. Keeping request handling, validation and rendering in Python makes the flow easier to trace and explain in interviews. It leaves more time for retrieval, evaluation and claim verification. A single origin also removes a separate web build and cross-origin configuration.

The trade-off is that partial updates need a server round trip. Complex offline editing would require additional client logic. HTML and JSON each need presentation tests. Maintaining local assets means reviewing updates and licenses explicitly.

### Request and security plan

Phase 2.5A initially provided the public home page, static files and health fragment. Later previews remain data-free. The following protections apply as features are added.

- HTML routes under /app render full pages or fragments. Existing JSON paths stay stable. Future /api/v1 handlers and forms call the same Python services. Never call the application over HTTP from itself. An HTMX header provides no authorization.
- Parse form fields with FastAPI and validate with Pydantic. Return field errors and safe correction values. Recheck roles, ownership, active demo session and policy version server-side for every request. Only admins assign roles.
- Use short-lived signed JWTs with expiry, issuer, audience and signature checks. For browsers, use Secure, HttpOnly, SameSite=Lax cookies over HTTPS with a narrow lifetime and no Domain attribute. Revoke sessions on logout. Never expose access tokens to JavaScript. For cookie-authenticated changes, validate a session-bound CSRF token in the form or HTMX header and verify origin. Keep GET read-only.
- Keep Jinja autoescaping on. Pass only public display fields. Never render raw document text as markup or send secrets to the browser. Validate synthetic text PDFs by size (5 MB each), signature and parseability. Keep originals outside static storage, authorize downloads and clean temporary files.
- Preserve Decimal rules, neutral discrepancy screening, reviewer verification and one atomic simulated settlement within the inclusive INR 25,000 cap. AI, citations, offline evaluation, PostgreSQL and live monitoring follow the [requirements](REQUIREMENTS.md).

### Native deployment

Deploy one native Python service with templates and public static assets. No separate client build, frontend host or CORS middleware is needed. Keep credentials server-side. Ship no uploads, local reports, evaluation code or dashboard routes. The Streamlit dashboard remains on the developer laptop at 127.0.0.1 with private reports and read-only sanitized views over TLS. See the [release runbook](ARCHITECTURE.md).

## 002 — Phase 3.1 decisions approved for Phase 3.2A

30 December 2026. Owner and mentor approval. Implementation is phased. Preserve the PDF safeguards and decision 001. These recommendations replace the earlier draft schema where they differ.

| Choice | Why and trade-off |
|---|---|
| [Normalized evidence and run history](DATABASE_DESIGN.md) | Keep failed attempts and corrections separately. A report needs joins, but its source passages remain reproducible. Findings and flags share check rows. One current assignment plus an audit trail avoids a separate assignment service. |
| [Session-backed access JWT](AUTHENTICATION.md) | One short grant per sign-in without refresh tokens. A database lookup allows immediate revocation and current role checks. Expiry means another login. |
| [Scoped permissions](ACCESS_CONTROL.md) | One active reviewer per claim and an explicit policy steward permission. Public previews convey no identity. Admin account powers never imply medical file access. |
| [Private objects](DOCUMENT_STORAGE.md) | Keep original bytes apart from relational metadata. This requires orphan recovery and independent storage access controls. |
| [Guarded simulation](BUSINESS_RULES.md) | Serialize duplicate-sensitive operations per scope for a small demo. Lower concurrency buys simpler reasoning. Both requested and verified eligible amounts must independently fit the inclusive INR 25,000 cap. Insufficient coverage requires review. |

Approved account design uses scoped normalized emails, separate demo accounts, claims and balances, Argon2id for 15–128 character passwords, a dedicated strong HS256 key, 15-minute access JWTs in HttpOnly cookies, revocable database sessions, session-bound CSRF and no initial refresh tokens. Public registration creates applicants only. Bootstrap via a private command, restrict privileged role changes to administrators and audit private recovery.

Use inclusive policy dates and authorized-scope duplicate checks. Applicants see safe findings and citations without private notes. Retain sanitized monitoring for 30 days. Select embedding dimensions in Phase 4 and finalize document retention before uploads.

The [lifecycle](CLAIM_LIFECYCLE.md) controls state changes. The [roadmap](../PROJECT_PLAN.md) phases migrations so the first revision has no dependency on embeddings, AI providers or claim data.
