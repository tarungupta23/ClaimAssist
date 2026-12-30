# Local applicant registration

Only an explicit APP_ENV=development enables POST /auth/register. Use a single local worker bound to loopback with proxy headers and access logging disabled. There is no sign-in, session cookie, automatic login or registration page yet.

## What happens on a request

1. The [router](../backend/app/routers/auth.py) checks the client, Host, optional Origin and browser fetch metadata. It rejects forwarding headers, query parameters, encoded bodies and non-JSON submissions. A client without Origin may call the loopback API. A browser sending Origin must match the local scheme, host and port. No wildcard CORS is configured. This temporary boundary cannot replace authenticated CSRF controls.
2. The body dependency counts bytes as they arrive, including chunked requests. It stops at 4096 bytes before parsing. [Pydantic](../backend/app/schemas/auth.py) accepts only email and password strings. Both fields are omitted from representations. SecretStr masks the password. The dependency discards error details because raw validation errors can include submitted input.
3. FastAPI dependency injection supplies the validated request and a SQLAlchemy session through Depends. The session is closed by get_db. The [service](../backend/app/services/auth_service.py) owns the write transaction. The router supplies a stable server-side UUID5 derived from a fixed development namespace. This identifier is public in principle and confers no privileges. Tests use independent synthetic cohorts. Future recruiter sessions require distinct server-issued scopes.
4. The limiter tracks valid attempts, including duplicates, in rolling 15-minute windows. It allows five per scoped normalized email and 20 per peer IP. A lock protects counter updates. A process-private keyed digest hides raw identifiers in the counters. Expired entries are removed on access. At 4096 keys the process rejects new keys until capacity returns. Retry-After gives a delay in seconds. Restarting clears the limits and multiple workers would multiply them. Require shared enforcement before scaling.

## Validating synthetic input

Trim outer email whitespace, lowercase the whole ASCII address and retain dots and plus tags. For example, `First.Last+Tag@Example.Test` becomes `first.last+tag@example.test`. Allow dot-separated unquoted local atoms and ordinary domain labels under .test only. Raw email input is bounded at 320 characters, the trimmed address at 254, local part at 64 and each domain label at 63. This deliberately small grammar needs no DNS lookup, email delivery or additional email package.

Passwords require 15–128 Unicode code points. Spaces and capitalization are preserved. The [password helpers](../backend/app/core/security.py) check a separate comparison key against a small project-authored list of common sequences, keyboard patterns, repeated phrases and project-specific guesses. Comparison ignores case, whitespace and selected trailing punctuation. Single-character repetitions are blocked. The list is illustrative and cannot detect all compromised passwords. No external corpus was imported or remote service contacted.

## Why Argon2id

Encryption is reversible with a key. A password verifier allows checking a candidate without recovering the original. The library generates a fresh random salt for each hash. Identical passwords therefore produce different encoded strings. Store the complete encoding because it contains the algorithm, parameters, salt and verifier. Never log it. verify_password returns false on mismatch and raises a safe PasswordError on verification failures. Only after a future successful login should needs_rehash inform a parameter upgrade.

We used [argon2-cffi 25.1.0](https://argon2-cffi.readthedocs.io/en/stable/api.html) and the [OWASP storage baseline](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html). Memory cost is measured in KiB, time cost counts passes, and parallelism controls lanes per operation. Local median milliseconds on 30 December 2026 follow one warm-up per configuration and six hash/verify pairs per worker-count trial.

| MiB / passes / lanes | Workers | Hash ms | Verify ms |
|---|---:|---:|---:|
| 19 / 2 / 1 | 1 | 31.0 | 31.1 |
| 19 / 2 / 1 | 2 | 37.3 | 38.4 |
| 64 / 3 / 1 | 1 | 171.3 | 169.1 |
| 64 / 3 / 1 | 2 | 210.3 | 209.1 |

The selected 65536 KiB, three passes and one lane increase guessing cost within the measured local budget. Two concurrent password operations use roughly 128 MiB of Argon2 working memory plus runtime overhead. Rebenchmark before changing hardware or worker count.

## One transaction and a generic response

Hashing occurs before opening a database transaction. Inside `with db.begin()`, the service inserts an active applicant, flushes to obtain its UUID, then adds an account_created audit entry with reason registration and no actor. Only a successful transaction commits both. A failed audit rolls back the account. No password, email or raw request belongs in audit history.

A race occurs when two requests attempt the same registration before either finishes. PostgreSQL arbitrates through the unique scope and email pair. Only SQLSTATE 23505 for uq_users_scope_id_email counts as an existing registration. Other database errors are unavailable responses. Duplicates never update an account.

Both valid outcomes return HTTP 200 with the same message, so the client cannot determine account existence from the response contract. Hashing occurs on either path. Database timing can still differ. See [OWASP authentication guidance](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html).

| HTTP | Meaning |
|---|---|
| 200 | Request processed, continue to sign in when available |
| 400 / 403 | Invalid request metadata or untrusted origin or peer |
| 404 | Route absent outside explicit development |
| 413 / 415 / 422 | Body too large, unsupported media or invalid input |
| 429 | Wait for Retry-After |
| 503 / 500 | Database unavailable or unexpected internal failure |

## Later authorized Swagger test

**A successful submission can permanently create an account and audit record.** Wait for approval to write development data. Start the [local server](../README.md), open /docs, expand POST /auth/register and choose Try it out. Use a fresh synthetic .test address and a unique disposable passphrase. Never use a personal password. The example below is illustrative.

~~~json
{"email":"applicant01@example.test","password":"synthetic example passphrase"}
~~~

Execute once, then repeat with uppercase email to check the identical HTTP 200 response. No authentication cookie should be issued.

~~~json
{"message":"Registration request received. You can continue to sign in when available."}
~~~

[Opt-in integration tests](../backend/tests/test_registration_live.py) instead use a verified disposable branch with rollback-only outer transactions. Competing inserts demonstrate lock contention and successful retry after rollback. A concurrent winner committing permanently is outside that test. Login, JWT verification, session revocation and [CSRF protections](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html) remain future work. Protect anonymous registration and login as well as session-bound forms before browser release.
