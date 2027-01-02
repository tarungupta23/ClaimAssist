# Claim lifecycle

The [claim model](CLAIM_MODELS_GUIDE.md) enforces eight states, submission completeness and reviewer requirements. The [intake service](CLAIM_SUBMISSION_GUIDE.md) implements creation, edits, draft → submitted, under_review → needs_information and needs_information → submitted. The [history migration](BUSINESS_HISTORY_GUIDE.md) is installed on development. Acquisition and reasoned release leave status unchanged. No normal processing path reaches under_review yet. Phase 3.10A defines the optional reason codes missing_evidence, discrepancy, processing_failed, correction_requested, review_required and reviewer_declined. These describe workflow events and do not establish coverage. Validate the reason against the action and evidence when implementing transitions.

The [Phase 6A extraction foundation](EXTRACTION.md) accepts only an assigned submitted revision in isolated rehearsal. Attempts are separate from claim status. Even a complete extraction can contain findings requiring clarification. No automatic transition is enabled.

Proposed workflow for the synthetic demo. The state belongs to the claim. Each processing attempt has its own running, complete or failed result. This avoids separate claim states for extraction, retrieval and every rule. See [database keys](DATABASE_DESIGN.md) and [settlement safeguards](BUSINESS_RULES.md).

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> submitted
    submitted --> processing
    processing --> under_review
    under_review --> processing
    under_review --> needs_information
    needs_information --> submitted
    under_review --> verified
    verified --> under_review
    verified --> settled
    under_review --> declined
    settled --> [*]
    declined --> [*]
```

| From → to | Who | Preconditions and effects |
|---|---|---|
| Start → draft | Applicant | Server sets owner and scope. Select an allowed, verified policy version. Phase 3 may use the explicitly approved synthetic seed while indexing is pending. No balance change. |
| draft → submitted | Owner | Validate positive request, ordered dates and baseline uploads. Incomplete drafts stay editable with field errors. Freeze submission and stamp time. |
| submitted → processing | Authorized internal service or assigned reviewer through service | Lock and validate revision. Start the next unique run. Before AI exists leave submissions queued. |
| processing → under_review | Service | Save checks and evidence or record a failed attempt with a safe reason. Both success and uncertainty need human inspection. |
| under_review → processing | Assigned reviewer requests retry, service executes | Corrected or newly supported inputs or a recoverable failure. Invalidate previous authority and allocate next attempt. Retain past decisions. |
| under_review → needs_information | Assigned reviewer | Record a correction request with a safe reason and requested fields or documents. Only the owner may respond. |
| needs_information → submitted | Owner | Validate and atomically publish a complete replacement revision. Increment revision and clear current verification. Preserve history. |
| under_review → verified | Assigned reviewer | Record explicit verification on the latest complete run with confirmed fields, policy, evidence and successful required rules. No open issue, no manual override. |
| verified → settled | Guarded Python service only | Revalidate every gate under lock and commit one simulated record, balance change and audit together. A reviewer can request the same guarded retry. |
| verified → under_review | Service | Gate failed, facts changed, assignment invalidated or new evidence required. Record reason with no deduction. A new attempt is required before fresh verification. |
| under_review → declined | Assigned reviewer | Explicit reason backed by reviewed evidence. Terminal fictional disposition. An outage alone is never grounds for decline. |
| settled or declined → end | None | Terminal. An authorized settlement retry reads the existing result only. |

### Changes without a state transition

Draft edits stay in draft. Assignment and reassignment are audited under lock. Reassignment of a verified claim must first return it to review. Assignment changes do not confer authority to edit historical evidence. An assigned reviewer can resolve a discrepancy in review with a recorded reason linked to the original check. Require reprocessing and a fresh pass. A correction to extracted fields is a separate review input, never a rewrite of original output. Store the correction in the next attempt snapshot and rescreen it. A change to submitted amounts, dates or originals requires applicant resubmission.

### Recovery and audit

- Deny all unlisted transitions. Check role, owner, scope, version and assignment before revealing state. Return 409 for stale revisions or competing transitions. Lock order follows the [transaction protocol](BUSINESS_RULES.md).
- Claim the run in a short transaction. Release locks before calling providers. Publish results only if revision, attempt and processing state still match. Discard late responses. A bounded deadline and a recovery action mark an abandoned run failed and return it to review under lock. No unbounded retries.
- Treat invalid dates or expiry as eligibility problems. Treat conflicting identifiers, names and repeated documents as discrepancies. Use neutral reasons. Missing evidence or uncertain outputs require review or correction. AI cannot authorize settlement or independently decline a claim.
- A failed write rolls back state, review and any deduction together. After a timeout reload committed state before retry. Append actor or system, trusted scope, claim, revision, run if any, old and new status, action, time and reason code for every committed change. Store human notes only in protected reviews. Record authorization failures separately as safe event codes without disclosing hidden records.

## Submitted revision inspection

[Verification](VERIFICATION.md) creates findings only for an assigned submitted revision with a compatible extraction. The claim remains submitted. Repeated inspection uses the existing attempt. Correction invalidates the old current-revision selection while preserving historical checks. Review and simulation actions remain deferred.
