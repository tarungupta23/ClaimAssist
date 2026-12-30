# Architecture decisions

## 001 — Serve HTML and JSON from FastAPI

Accepted by the project owner on 30 December 2026 for Phase 2.5A.

The original 22-page specification recommends React, Vite, Material UI and separate static hosting. This decision supersedes those frontend and packaging recommendations, including the split deployment described on physical page 21. The original PDF is unchanged. Its native-first release order and the private evaluation requirements on pages 19–22 remain binding.

Use FastAPI, Jinja2, HTML5, CSS3, Bootstrap 5, Bootstrap Icons and HTMX. Add small vanilla JavaScript only for behavior these tools cannot provide. The original top-level frontend/ directory was empty and is no longer needed. It remains untouched.

The developer knows Python and Java and is learning JavaScript. Keeping request handling, validation and rendering in Python makes the flow easier to trace and explain in interviews. It leaves more time for retrieval, evaluation and claim verification. A single origin also removes a separate web build and cross-origin configuration.

The trade-off is that partial updates need a server round trip. Complex offline editing would require additional client logic. HTML and JSON each need presentation tests. Maintaining local assets means reviewing updates and licenses explicitly.

### Request and security plan

Only the public home page, static files and health fragment are implemented in this phase. The following protections apply as features are added.

- HTML routes under /app render full pages or fragments. Existing JSON paths stay stable. Future /api/v1 handlers and forms call the same Python services. Never call the application over HTTP from itself. An HTMX header provides no authorization.
- Parse form fields with FastAPI and validate with Pydantic. Return field errors and safe correction values. Recheck roles, ownership, active demo session and policy version server-side for every request. Only admins assign roles.
- Use short-lived signed JWTs with expiry, issuer, audience and signature checks. For browsers, use Secure, HttpOnly, SameSite=Lax cookies over HTTPS with a narrow lifetime and no Domain attribute. Revoke sessions on logout. Never expose tokens to JavaScript. For cookie-authenticated changes, validate a session-bound CSRF token in the form or HTMX header and verify origin. Keep GET read-only.
- Keep Jinja autoescaping on. Pass only public display fields. Never render raw document text as markup or send secrets to the browser. Validate synthetic text PDFs by size (5 MB each), signature and parseability. Keep originals outside static storage, authorize downloads and clean temporary files.
- Preserve Decimal rules, neutral discrepancy screening, reviewer verification and one atomic simulated settlement within the inclusive INR 25,000 cap. AI, citations, offline evaluation, PostgreSQL and live monitoring follow the [requirements](REQUIREMENTS.md).

### Native deployment

Deploy one native Python service with templates and public static assets. No separate client build, frontend host or CORS middleware is needed. Keep credentials server-side. Ship no uploads, local reports, evaluation code or dashboard routes. The Streamlit dashboard remains on the developer laptop at 127.0.0.1 with private reports and read-only sanitized views over TLS. See the [release runbook](ARCHITECTURE.md).
