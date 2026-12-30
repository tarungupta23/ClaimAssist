# Authentication design

**Approved Phase 3 design. No authentication exists yet.** Authentication proves which account is making a request. [Authorization](ACCESS_CONTROL.md) decides whether that account may open this claim. Both HTML and JSON use the same server-side dependencies.

## Libraries and policy

Use [argon2-cffi](https://pypi.org/project/argon2-cffi/) directly for Argon2id and [PyJWT](https://pypi.org/project/PyJWT/) for signed JWTs. Both projects list Python 3.11 support. These are design recommendations based on project documentation checked on 30 December 2026. No install, dependency resolution, benchmark or version pin was performed. Recheck supported releases, advisories and the Windows environment before pinning. The [FastAPI security guide](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/) illustrates token verification. ClaimAssist chooses cookies for its same-origin browser.

**Password hashing** transforms a password and unique random salt into a deliberately expensive verifier. The server verifies a candidate using the stored encoded hash. It never needs the original password back. Start benchmarking Argon2id at or above the [OWASP minimum](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) of 19 MiB, two iterations and one lane. Measure memory and latency at limited concurrent logins before picking parameters. Use the library salt generator, store the complete encoded hash and follow [rehash guidance](https://argon2-cffi.readthedocs.io/en/stable/howto.html) on successful authentication.

## Registration and login

1. Accept a strict email/password request only. Reject extra fields such as role, active, scope or user id. Derive scope on the server. For this demo require synthetic addresses, validate ASCII email syntax, trim outer whitespace and lowercase the entire address as an explicit product convention. Preserve dots and plus suffixes. Enforce uniqueness per trusted scope and handle a concurrent insert conflict generically.
2. Approved single-factor policy is 15–128 characters, accepting spaces, Unicode, paste and password managers. Never trim, case-fold or truncate passwords. Reject common or compromised choices using a local blocklist. Bound body size and validation cost. See [OWASP authentication guidance](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html).
3. Hash outside long transactions. Create an active applicant only, with an audit event. Return a generic registration result for accepted and already-known addresses, then direct to login. No real email delivery, public password recovery or administrator registration. No automatic claim access based on email. Before expanding beyond synthetic accounts, design verified email ownership and recovery.
4. Before password work, throttle registration and login by trusted client address and normalized account within scope. Proposed initial limits are five failed attempts per account and 20 attempts per address per 15 minutes with bounded cooldown, 429 and Retry-After. Avoid permanent lockout and plaintext identifiers in counters. Use bounded expiring in-process counters for single-process development. Require shared enforcement before multi-worker deployment. Trust forwarded addresses only from configured proxies.
5. On login, verify with the library. For unknown accounts use a dummy hash of comparable cost. Use the same 401 message for unknown, disabled and incorrect credentials. Re-read the locked account and verify that the checked hash and active state are unchanged before inserting a session. Discard the anonymous session. Issue cookies only after commit. Infrastructure failure returns a generic 503. Never log inputs, hashes, tokens, cookies or raw validation errors.

## Short-lived signed access token

A **JWT** carries signed claims. Anyone holding it may read its contents. Use HS256 with a separate high-entropy signing key of at least 256 random bits per environment, provisioned privately in a later phase. Never derive it from credentials or reuse another key. Fail closed on missing or invalid signing configuration once auth is enabled. No default or generated key in this phase.

- Issue one access JWT per login for 15 minutes. Require sub (user UUID string), jti (random auth_sessions id string), iss, aud, iat, nbf, exp and a fixed access purpose. Set issuer and audience from trusted settings. Do not embed medical information, email, privileges or database identifiers beyond the opaque user and session references.
- Use [PyJWT verification](https://pyjwt.readthedocs.io/en/stable/api.html) with a fixed server algorithm allowlist, signature verification enabled, configured issuer and audience and explicit required claims. Validate UUID types, time ordering, maximum lifetime and purpose. Reject unsigned, expired, wrong-purpose and malformed tokens. Do not select keys or algorithms from untrusted headers.
- Each protected request looks up the session by jti and sub, confirms it is unrevoked and unexpired, and reloads the active account, scope and current role. A missing user or session denies access. Recheck under lock for sensitive changes. A stolen token stops working on revocation. Database outage fails closed.
- No refresh token in this short demo. Sign in again on expiry. This avoids persistent refresh secrets, replay tracking and rotation complexity. The session lookup costs one database query but supports immediate logout and disabled accounts.
- POST logout checks CSRF, sets revoked_at, expires both authenticated cookies and succeeds harmlessly on repeat. Expired sessions need no renewal. Password changes, role changes, deactivation, demo reset or suspected compromise revoke all affected sessions in the same transaction. Re-enabling an account never restores sessions. On signing key rotation invalidate existing grants and require login. Never leave the old signing key accepted indefinitely.

## Browser and CSRF

An **HttpOnly cookie** travels with matching requests but ordinary page scripts cannot read it. **CSRF** is a different risk. A malicious site may induce the browser to send a request carrying that cookie. Therefore an authenticated cookie alone cannot authorize a change.

| Context | Cookie and transport plan |
|---|---|
| Production and local HTTPS | Host-only access cookie with __Host- prefix, Secure, HttpOnly, SameSite=Lax, Path=/, no Domain and Max-Age bounded by remaining token lifetime. Enforce HTTPS and trusted hosts. |
| Loopback development | Prefer local HTTPS. If HTTP is necessary, use a distinct non-prefixed development name, HttpOnly, SameSite=Lax, host-only and Secure=false only with explicit development configuration on 127.0.0.1. Never permit that exception in production. |
| All environments | No access token in response JSON, page markup, URLs, local storage or JavaScript. Clear with matching cookie name, path and attributes. Require explicit environment and canonical origin before enabling auth. No wildcard CORS. |

See [cookie attributes](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Set-Cookie) and [OWASP CSRF guidance](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html).

1. Protect login and registration too. Issue a short-lived anonymous, signed, host-only HttpOnly cookie containing a fresh nonce and expiry, bound to a separate CSRF signing key. Render its nonce as the form CSRF field. Check signature, expiry and equality before login. Discard it on success. Do not promote an anonymous grant.
2. For an authenticated session issue a new random CSRF value, store its SHA-256 digest in auth_sessions and keep the original in a companion cookie with the access cookie protections. The server renders this CSRF value into protected forms. This is the only browser-visible verification value. Never expose the JWT or signing key.
3. For POST, PUT, PATCH and DELETE including HTMX, JSON, uploads and logout, check exact trusted Origin or same-origin Referer fallback. Reject absent or mismatched proof. Send the CSRF value via hidden form field or X-CSRF-Token header, including HTMX requests. Compare its digest against the active session in constant time. Never rely on the presence of a cookie, HX-Request or SameSite alone. Return a generic 403 on failure. Keep GET free of business changes.
4. Rotate on login, new session or privilege changes. Protect personalized responses with no-store, disable HTMX history snapshots for sensitive screens, and exclude secrets from request logging and error pages. Keep Jinja escaping enabled. Test expired sessions, replay after logout, tampering, wrong origins, missing CSRF, cross-scope requests and disabled accounts on real browser and JSON paths.
