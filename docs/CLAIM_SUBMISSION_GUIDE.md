# From draft to assigned hospitalization claim

This guide describes persistent manual development steps. First [configure and verify the policy](POLICY_MANAGEMENT_GUIDE.md). Only use synthetic records. The independent demonstration identities are document references. No account UUID or clinical identity matching is implied.

## Applicant walkthrough

1. Sign in as applicant01@example.test. Open **Policies**. Check the dates, limits, required evidence and original. Select **Start new claim**, then **Create draft**.
2. Enter one row below and select **Save draft** before uploading. My claims lets you resume it after signing in again. Use applicant02@example.test in a separate session to check that the other applicant's records remain hidden.
3. Open the corresponding folder under samples/claims. Choose the matching type and upload claim_form.pdf, hospital_bill.pdf and discharge_summary.pdf separately. Confirm each download link. A multipart form carries a file and a few text fields in one request. Refresh checklist uses HTMX, with a normal page link as fallback.
4. Choose **Review submission**. Check the saved request, dates and originals. Tick the confirmation and choose **Submit claim**. This freezes revision 1. Repeat with a fresh draft for each folder.
5. Open Dashboard or My claims, then **View claim**. Sign out. Sign in as reviewer01@example.test and open **Review queue**. Choose **Assign to me**. Open the documents for the assigned claim. Another reviewer cannot inspect them.

| Folder | Requested INR | Treatment start | Treatment end |
|---|---:|---|---|
| DEMO-001 | 8100.00 | 2026-03-12 | 2026-03-13 |
| DEMO-002 | 13500.00 | 2026-06-12 | 2026-06-13 |
| DEMO-003 | 9000.00 | 2026-09-12 | 2026-09-13 |

The third request deliberately differs from the bill. Enter it as shown. These examples illustrate intake only. No code reads expected labels, checks benefit eligibility, reconciles invoices or performs settlement.

## Rules and race protection

A draft belongs to the authenticated applicant, trusted scope and original verified policy. Save replaces the optional fields. Enter both dates together in order and a positive amount with at most two decimal places. The INR 25,000 simulation gate does not limit intake. One claim form and one to five bills are required for submission. One discharge summary is optional until final verification. Originals are append-only. Start a fresh draft if you selected an incorrect file. No draft replacement or deletion. [Release and correction](BUSINESS_HISTORY_GUIDE.md) require the history migration, installed on development. Correction starts only from under_review.

A transaction groups database changes. Each edit locks the current account, session and claim and compares the last update value with the form version. This prevents stale saves without incrementing the evidence revision. Submission rechecks current originals, stamps UTC time and changes draft to submitted. Assignment locks the submitted claim and tests that it is still free. The first winner gains access without changing processing status. Account deactivation or loss of reviewer role clears submitted assignments in the same administrative transaction. Further processing requires the future processing stage.

Counts are calculated before ten-row pagination. Applicant total includes draft, pending (submitted, processing, needs_information, under_review) and reviewed (verified, settled, declined). Reviewer total counts available and personally assigned submitted items only, excluding self-review. Available entries show a reference, time and status. All document reads recheck scope, ownership or current assignment, revision and parent claim.

## Request contract

Use /app for HTML or /api/v1 for JSON with the [same session and CSRF rules](POLICY_MANAGEMENT_GUIDE.md). JSON input fields are strings. All claim paths use opaque references.

| Action | Method and suffix | Input |
|---|---|---|
| Applicant overview or history | GET /dashboard, /claims, /claims/page/{number} | None |
| Policy choices | GET /claims/new | None |
| Start | POST /claims | policy_id |
| View | GET /claims/{id} | None |
| Save | POST /claims/{id} | version, requested_amount, treatment_start, treatment_end |
| Attach | POST /claims/{id}/documents | Multipart version, kind, file |
| Download | GET /claims/{id}/documents/{document_id} | None |
| Review draft | GET /claims/{id}/review | None |
| Submit | POST /claims/{id}/submit | version, confirm=yes |
| Workload | GET /reviewer, /review-queue, /review-queue/page/{number} | None |
| Acquire | POST /claims/{id}/assign | confirm=yes |

The response version is the last update value. Always use the latest one. Browser requests may redirect to sign-in. API 401 means sign in again, 403 means disallowed or invalid proof, 404 conceals unavailable records, 409 means refresh the record, 413 indicates excessive size, 415 indicates unsupported request type, 422 means correct fields or evidence, 429 means wait and 503 means check availability. After a connection failure check saved state before retrying. See [storage recovery](DOCUMENT_STORAGE.md).

## Offline and isolated verification

From the repository root, run the default suite in the backend directory. The optional second test requires the explicitly authorized, empty migration-test branch and configured branch safeguards. Never substitute a development URL.

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m pytest -q tests
.\.venv\Scripts\python.exe -m pytest -q -s tests/test_intake_live.py --live-target=migration-test --tb=no
Pop-Location
```

The isolated test creates temporary service identities and grants, uses savepoints inside one outer transaction and rolls back before checking all six application tables on a separate connection. SQLite UI checks cannot establish PostgreSQL locking behavior. Test simultaneous writers separately before release.
