# Business history and corrections

**Migration-test and development verified.** This checkout requires b741ec68d309 for authenticated intake and staff changes. The controlled development upgrade completed on 1 January 2027. The original ten documents and backup matched, and the restore test passed. Windows reported BitLocker protection On for the volume. The local encrypted backup requirement was added in Phase 3.13B and enforced by the Phase 3.13C operator function. The specification and AGENTS require private originals. The storage guide separately calls for encryption at rest for future cloud storage.

## What persists

Account audit requires a user subject and account-specific events. Preserving it avoids changing old records or breaking readers. Business events record actions, including future before/after role pairs alongside the existing account events. Claim revisions preserve what was submitted. The service writes both inside the transaction that changes the corresponding record. If history fails, the change rolls back.

Only identifiers and controlled metadata belong in business events. Do not send them to AI monitoring or expose them to applicants. No user mutation routes exist and ORM updates and deletes are rejected. Before deployment also limit runtime SQL privileges on history to SELECT and INSERT. Privileged SQL is outside the ORM guard.

Each submission has one snapshot per claim and revision. Find original documents by scope, claim and revision. Historical summaries show amount, treatment dates, policy version, submission time and origin. Downloads stay limited to the current revision. A migration snapshot preserves the current known submission and distinguishes its original submission time from the later copy time. No previous events are inferred.

## Actions

Use authenticated POST under /app or /api/v1. Each action requires a session CSRF proof, latest version token and confirm=yes.

| Suffix | Permission and result |
|---|---|
| /claims/{id}/release | Assigned submitted reviewer selects workload or conflict. The claim returns to the queue. Another reviewer can acquire it without a status change. |
| /claims/{id}/correction | Assigned reviewer in under_review selects missing_information or clarification and one requested field or kind. The owner sees the controlled reason and requested item only. |
| /claims/{id}/resubmit | Owner in needs_information sends multipart amount, treatment dates, one claim_form, one to five hospital_bill files and one discharge_summary. All originals are new. Snapshot the next revision once, clear assignment and request authority, and return to submitted. |

No ordinary processing path produces under_review yet. Use only isolated valid-state fixtures to test corrections. Future verification must bind to the latest revision and run. Staff deactivation or role loss revokes sessions and removes outstanding assignments atomically.

## Contention and recovery

A row lock makes another writer wait. Recheck the actor, status, assignment and last-update token after acquiring it. The token advances even on repeated clock ticks. Database uniqueness separately protects snapshots. Sequential conflict tests do not prove simultaneous behavior.

On 1 January 2027 the guarded upgrade from ae636941ade2 to b741ec68d309 committed on migration-test. Independent checks confirmed the expected schema and eight empty application tables before fixtures and after cleanup. PostgreSQL showed blocking on all seven competing transactions. The losing operations returned draft 409, submit 409, assign 409, release 404 for former reviewer access, snapshot 23505 for duplicate insertion, deactivate 401 for revoked access and resubmit 409. Event counts matched and the claim ended submitted with revisions 1 and 2 and no reviewer. This approval covered that run only.

The PostgreSQL race suite requires an empty verified migration-test branch at the new head and explicit temporary commit approval. It checks pg_blocking_pids before releasing the winning transaction. It journals exact generated IDs before each commit in ignored temporary storage. Cleanup targets only those IDs and the unique scope, plus the exact synthetic policy. If interrupted, preserve that manifest and verify branch and ownership before operator recovery. Never reset tables. See [storage recovery](DOCUMENT_STORAGE.md).

## Development preparation

Completed procedure for the original checkpoint. Do not rerun on the upgraded database.

1. Stop the server with Ctrl+C and pause every writer until verification finishes. In the [Neon Console](https://neon.com/docs/manage/branches), open the correct project, select Branches → New branch, explicitly select development as parent and choose the latest data and schema. Use a unique name such as backup-before-history-YYYYMMDD-HHmm. Keep it available throughout recovery. Wait for readiness, verify the parent and branch privately and record creation time with timezone. The local guard accepts owner confirmation within 24 hours. Refresh both copies if writes resume or the checkpoint expires.
2. Neon only protects database contents. In File Explorer copy the entire claimassist-private folder under backend/uploads into a new empty encrypted owner-only location outside the repository and synced folders. Preserve names and subfolders. Exclude environment files. Test restoring to a separate private directory and compare relative names, sizes and SHA-256 locally. Expect one policy and nine supporting originals. Stop for missing, unexpected or mismatched files or unresolved markers. Share only confirmation and timing.
3. Require separate development authorization. The verified upgrade_history function uses only the pinned Alembic step on the verified transaction. It checks Windows permissions on both trees and requires encryption evidence and owner confirmation of checkpoint parentage and capture time. The general development CLI remains disabled. Verify direct and pooled branch and database identity, old head ae636941ade2, migration hashes, schema fingerprints, constraints, extension and absence of drift.
4. Capture fresh counts and complete fingerprints across all six original tables, including authentication sessions, account audit, assignments and document references. Reconcile the four accounts, policy, three claims and nine documents with the owner. Check file sizes, digests and unresolved markers. Stop on discrepancies.
5. Lock and repeat the baseline. Apply only the reviewed increment in one transaction. Check every prior row and original schema, one exact migration snapshot per persisted non-draft submission, zero invented events and no drift before commit. Verify again independently after commit and smoke-test authorized reads before restarting. Downgrade is refused. Use the approved checkpoint recovery plan if required.
