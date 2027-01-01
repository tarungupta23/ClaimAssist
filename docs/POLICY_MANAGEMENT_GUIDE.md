# Development policy management

A policy steward is an active reviewer in the trusted development scope whose current email exactly matches a server setting. The setting defaults to empty. The same check runs inside the write transaction. A regular reviewer can read an approved shared version. Neither administrator status nor a submitted role field confers permission.

## Indexing a verified policy

Use the [development console](RETRIEVAL.md#development-console). The existing server allowlist must identify the authorized steward. Never assign the setting to a different account for convenience. The operator must sign in privately. Indexing preserves verification, source and rules. The current business event allowlist has no indexing event. Do not reuse creation or verification events for indexing. Index timestamps and model metadata identify the generation. Normal sign-in and logout create a session and revocation audit.

## Manual development procedure

The following steps create persistent development data if you perform them. The isolated verification run did not publish anything to development. Use a single native Windows process, a service-controlled NTFS workspace and the existing local authentication configuration.

From the project root, set a process environment variable in PowerShell. It applies to that terminal and its children. No edit to the private environment file is required.

```powershell
$env:POLICY_STEWARD_EMAIL = 'reviewer01@example.test'
.\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
```

1. Open [local sign-in](http://127.0.0.1:8000/app/login) and sign in as the configured reviewer. Existing AUTH_ENABLED=true development settings are required. Do not put passwords in commands.
2. Open **Policy management** from the sidebar. Select the [approved PDF](../samples/policies/CareShield_Hospitalization_Protect_v1.pdf) and keep CSHP-2026 v1 selected. Upload once.
3. Download the stored original. Compare its contents with the [approved wording](policy/CARESHIELD_POLICY_V1.md) and the limits on the details page. If they match, tick the confirmation and choose **Verify policy**. Reopen management to resume verification after a sign-in expires.
4. Check the Verified badge and pending indexing notice. Sign out. Follow the [applicant guide](CLAIM_SUBMISSION_GUIDE.md).
5. Stop with Ctrl+C. To disable stewardship for the next launch use `Remove-Item Env:POLICY_STEWARD_EMAIL` in that terminal and restart.

## Why two states?

Upload validates bytes and the pinned SHA-256 fingerprint, then loads the server-owned [typed fixture](POLICY_CONFIGURATION_GUIDE.md). No client rule expressions are accepted. The unique version prevents replacement. Verification checks stored bytes again and records the current reviewer and UTC time. There is no edit endpoint. Only approved, verified versions can start claims. The policy is shared across authorized readers. Its source is always a protected attachment.

Newly verified policies start pending. The authorized indexing service validates the immutable source and publishes version-filtered chunks before setting ready. Development CareShield v1 is ready with 77 chunks and 384 dimensions. Verification alone never enables AI or payment.

## Route reference

The same handlers use /app for HTML and /api/v1 for JSON. All mutations require the authenticated cookie pair, same-origin checks and one session CSRF proof. Send a hidden csrf_token with forms or X-CSRF-Token for JSON, never both. No query parameters. The browser sign-in flow supplies the cookies.

| Method and suffix | Purpose |
|---|---|
| GET /manage-policies | Steward catalogue including unverified version |
| GET /policies | Applicant library |
| POST /policies | Steward multipart file and configuration=CSHP-2026-v1 |
| GET /policies/{id} | Authorized policy summary |
| GET /policies/{id}/document | Authorized attachment |
| POST /policies/{id}/verify | Steward confirmation with confirm=yes |

The account audit table cannot represent policy creation or verification. The [business history migration](BUSINESS_HISTORY_GUIDE.md), installed on development, journals future creation and verification separately. Existing verifier fields remain authoritative.
