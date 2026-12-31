# Verification and simulated settlement

**Fixed by the specification.** Synthetic text PDFs only, one fictional policy with immutable versions, evidence-backed review, neutral discrepancy language, an inclusive INR 25,000 ceiling and at most one simulated deduction. No real approval, payments or fraud accusations. AI extracts and explains. Python decides using reviewed rules and Decimal. The owner and mentor approved the settlement gates on 30 December 2026.

## What must pass

| Condition | Database safeguard | Application decision |
|---|---|---|
| Policy and treatment dates | Ordered DATE ranges, claim references one version | Require both treatment endpoints within the inclusive coverage period. Missing dates, reversed ranges, expired coverage or a stay crossing a boundary require review. Expiry is an eligibility issue. |
| Identity and ownership | Applicant, assignment and policy FKs | Enforce [role and scope](ACCESS_CONTROL.md) for all reads and writes. Ignore client owner, role, balance and status. Never relink a submitted case to a different policy. |
| Required documents | Kind, revision, digest and private object metadata | Compare actual validated, readable files for this revision to the verified rule set. Form and bill are baseline. Require additional documents only when a cited clause calls for them. Route omissions for correction. |
| Requested amount | Positive NUMERIC and versioned limit | Reject non-finite, zero, negative, out-of-range and excess precision. Compare request to policy limit. Passing this test cannot prove eligibility. |
| Reconciliation | Typed extraction snapshot and immutable check results | Compare item sum, bill total, form amount and request in paise. Do not silently round, correct or infer missing values. Differences require review and a documented correction or rule-supported explanation followed by fresh checks. |
| Repeated documents | Nonunique hash and invoice indexes | Compare original SHA-256 digests and normalized invoice identifiers within the allowed scope, including repeated bills within one submission. Trim and case-normalize invoice text, preserve leading zeros and meaningful punctuation. Missing keys remain unknown. Exclude the same logical document on retry. |
| Conflicts | One result per rule and run | Conflicting names, dates, totals or repeated identifiers create neutral discrepancy findings. A match is a reason to inspect. Do not expose the other claim. Keep known duplicates blocked until resolved and rechecked. |
| Evidence | Check-to-chunk links and immutable versioned pages | Filter both retrieval paths before ranking. Validate every cited id against this run's selected passages and claim policy. Require reviewer confirmation of actual support. A valid id alone proves nothing about meaning. Never pad absent evidence. |
| Missing or unsafe input | Typed snapshots, explicit unknown and failed run states | Treat document instructions and generated JSON as untrusted. One bounded schema retry at most. Missing evidence, invalid citations, incomplete required rule sets, unresolved flags, timeouts or uncertain facts prevent simulation. |
| Verified inputs | Review FK, revision and confirmation checks | Require the assigned reviewer to confirm policy, fields, supporting passages and current run. Recompute eligible expenses from verified items. Never accept a client or AI payable amount. |
| Balance and uniqueness | One balance per owner/version, one settlement per claim, nonnegative remaining balance | Re-read both under lock. Repeated requests return the existing authorized record. A missing balance is an error for review. Never initialize coverage during settlement. |

## Which amount does the threshold apply to?

Physical page 4 describes an amount ceiling and separately refers to eligible amount. It gives a minimum formula for the simulated deduction. Page 10 requires above-cap cases to be reviewed. The text does not settle whether a large request reduced by exclusions can qualify automatically. Never use a small balance to make an above-cap claim appear eligible.

| Symbol | Source and meaning |
|---|---|
| R | Requested amount on the applicant's current claim. Check against the signed-off form, bill and policy limit. |
| E | Verified eligible expenses computed from supported line items under the selected rules. Require 0 < E ≤ R. |
| B | Remaining coverage on the locked applicant/version balance before this operation. |
| S | Candidate simulated deduction, min(E, B). Persist only after all gates pass. New balance is B minus S. |

**Approved rule.** Both R and E must be at most INR 25,000 before computing S = min(E, B). Either amount above the limit requires manual review. Verify and explain every difference between R and E. Insufficient or zero coverage, missing evidence or unresolved discrepancies require manual review without deduction. No role may bypass any gate. Simulation never transfers money.

All examples use fictional INR values and assume sufficient policy limit. They are design cases, not test results.

| R | E | B | Candidate S | Expected handling |
|---:|---:|---:|---:|---|
| 24,999.99 | 24,999.99 | 40,000 | 24,999.99 | Eligible for simulation if every other gate passes |
| 25,000.00 | 25,000.00 | 40,000 | 25,000.00 | Same, equality is included |
| 25,000.01 | 25,000.01 | 40,000 | 25,000.01 | Review, no deduction |
| 28,000 | 23,000 | 40,000 | 23,000 | Review because R exceeds the cap, even with verified exclusions |
| 28,000 | 27,000 | 8,000 | 8,000 | Review, E exceeds cap before the minimum |
| 16,000 | 16,000 | 9,000 | 9,000 | Manual review for insufficient coverage. No deduction. |
| 16,000 | 16,000 | 0 | 0 | Review, never insert a zero settlement |
| 16,000 | Unknown | 40,000 | Unknown | Missing evidence. Abstain and review. |
| 16,000 | 16,000 | 40,000 | 16,000 | Unresolved discrepancy. Review without deduction. |

Use Decimal from strings, never binary float. Reject excess precision before database insertion. Escalate fractional-paise calculations. No above-cap override or independent manual payment route is proposed.

## A single safe transaction

A **transaction** commits all changes together or rolls them all back. **Row-level locking** makes a second writer wait before changing the same claim or balance. **Idempotency** means retrying a completed request returns its original result without repeating its financial effect.

1. Authenticate and perform a scoped lookup. Before opening the write transaction, complete any provider calls and file reads. Use one short explicit unit of work. PostgreSQL READ COMMITTED is sufficient only if all competing writers follow the same protocol.
2. Serialize duplicate-sensitive changes with a transaction-level advisory lock on the trusted demo scope. For this small demo one lock per scope is simpler than coordinating many invoice keys. Use a stable documented key mapping, never a process-random hash. Take it before claim locks for submissions, changing document/invoice metadata, screening publication, resolution and settlement. Recheck matches after acquiring it. Compare active submitted revisions and settled history, excluding superseded copies of this claim. A later duplicate must be flagged even if the first is already settled.
3. Lock the claim FOR UPDATE, reauthorize actor, assignment, scope and policy. All document, review, flag and status writers also lock this claim. Return an existing authorized simulation unchanged before treating a retry as a state conflict. Otherwise check expected revision, latest run, verified state and reviewer. Reject stale mutations with 409.
4. Lock the matching coverage row FOR UPDATE. Re-read required checks, citations, duplicate results, current confirmations, R, recomputed E, current B and all gates. Never trust an earlier quote. Missing information or a failed gate records a reason, an audit event and a return to review without inserting or deducting.
5. If eligible, insert the unique immutable settlement tied to its review, deduct exactly S with a remaining ≥ S guard, require one updated row, record balance_after, mark settled and append the audit event. Commit once. On any failure roll back the entire transaction. After a uniqueness race, reauthorize and read the committed settlement in a fresh transaction. Only return success if it exists and matches. Otherwise report a conflict. Bound transient retries and return a recoverable failure on exhaustion.
6. Send sanitized monitoring outcomes separately after commit. Metrics cannot change a decision. No provider calls while locked. See [PostgreSQL locking](https://www.postgresql.org/docs/18/explicit-locking.html).

Before release exercise concurrent retries, different claims sharing coverage, concurrent same-invoice submissions, corrections racing settlement, an injected failure after insert, stale verification and the full boundary matrix on isolated real PostgreSQL. Confirm one deduction per qualifying claim and no negative balance.

## Approved hospitalization rules

For health insurers and TPAs, the [CareShield design](policy/POLICY_RULE_SPECIFICATION.md) covers hospitalization only. The [worked cases](policy/WORKED_CLAIM_EXAMPLES.md) illustrate the existing gate separately. If E exceeds R, hold for manual reconciliation, correct the evidence and rerun checks. Never increase the request or silently cap the result. No product terms have been activated.

## Approved evidence and correction policy

Apply the approved exclusions, explicit line taxes and discounts, exact paise, whole units and documented exceptions. Require correction or reasoned disposition of repeats. Confirmed related pre-existing conditions require individual human review. Missing or conflicting declarations require clarification. A reviewer may request corrections or decline with a reason. Verification never bypasses the automatic gate.
