# ClaimAssist verification guide

## Run a synthetic demonstration

Use the existing Python 3.11 environment in PowerShell. No key, live inference or database is needed for these commands.

```powershell
Set-Location D:\ClaimAssist\backend
.\.venv\Scripts\python.exe -m tools.verification compare
.\.venv\Scripts\python.exe -m tools.verification amounts
.\.venv\Scripts\python.exe -m tools.verification sources
.\.venv\Scripts\python.exe -m tools.verification measure
.\.venv\Scripts\python.exe -m pytest -q tests/test_verification.py
.\.venv\Scripts\python.exe -m pytest -q tests
.\.venv\Scripts\python.exe -m tools.verification_preview
Start-Process (Resolve-Path ..\tmp\verification\preview.html).Path
```

The preview is a local, inert rendering using synthetic test sessions and a fixture report. It includes a trusted synthetic owner mapping for the calculation demonstration. Links are disabled. No user login or private record is saved. The actual assigned-reviewer page is linked under a submitted claim. Development now has both migrations. A claim without a compatible extraction shows an empty state. It cannot invoke Gemini or extract new uploads.

## Data flow

1. Verify the active reviewer, assignment, trusted scope, immutable submitted revision and policy. Resolve only registered originals. The [orchestrator](../backend/app/services/verification/service.py) accepts a current Phase 6A template-double extraction. It rechecks the manifest, model, prompt, schema, private object integrity and each extracted source position against a fresh parse. An unavailable or incompatible extraction cannot produce a passing report.
2. Compare patient, subject, facility and dates across documents and the entered request. Use exact normalized strings and preserve original values for inspection. Missing values remain unknown. Do not fuzzy-match facilities or infer medical categories. Untrusted instructions are already blocked at extraction. Technical details expose the relevant source page, line and field only to the assigned reviewer.
3. [Reconciliation](../backend/app/services/verification/rules.py) checks the current invoice set, item IDs, explicit invoice references, digest equality and repeated service details including date, quantity and price. Scoped prior claim lookup returns only existence of a matching hash or verified invoice key. Keep leading zeros and punctuation. A suspected duplicate blocks reconciliation. Confirmed repeats require a corrected set under clause 17.03. Never add a consolidated bill to its components or automatically subtract a suspected duplicate. Different quantities or dates are separate evidence. Additional replacement chains, ambiguous journeys or package overlap need interpretation.
4. Apply the approved rule inputs to exact Decimal amounts. Do not round or infer missing charges. Show gross-to-net steps, signed form and request differences separately, then confirmed exclusions and reductions. A missing eligible amount is distinct from a supported zero. The independent [simulation threshold](BUSINESS_RULES.md) is inclusive for both request and eligible amount before any balance comparison. No deduction, settlement, final decision or coverage initialization occurs.
5. For each check use the complete approved mapping, even when more than five clauses are required. Validate each chunk against the policy version, approved PDF extraction, current database index, content digest, source and positions through the existing Phase 5 citation validator. Unverifiable policy evidence withholds the report. A separate fixed question obtains supplemental context from authorized hybrid RRF with optional Cross-10 via the service. The five-result cap applies only to supplemental context. Scores cannot change calculations. Only mapped links are persisted as check citations. Their position is the policy binding order.
6. Return pass, fail or unknown per rule with a stable binding code, severity, expected relationship and evidence indexes. Missing documents, partial extraction, processing failure and required review are distinct report outcomes. Stale and invalid evidence block publication. Complete execution still requires human verification. The service can supply structured findings to a later explanation adapter. No generated prose is used.

## Worked synthetic cases

- The complete development fixture bills INR 3,800 for the room, two consultations at INR 1,500 less INR 100 and INR 1,400 nursing. Printed lines and request reconcile to INR 8,100. With a trusted synthetic subject supplied, the rule demonstration gives provisional INR 8,100. The registered application lacks that trusted mapping and withholds the eligible amount. Matching names alone cannot establish ownership.
- A signed amount of INR 8,100.01 against bills and request of INR 8,100 produces a one-paisa form discrepancy. Provisional eligibility stays unknown.
- Raising the room charge to INR 6,000 with matching totals gives INR 10,300 requested, INR 1,000 room reduction and INR 9,300 provisional. On a supported transfer date, INR 6,000 general plus INR 12,000 ICU first reduce to INR 5,000 and INR 10,000. The combined ceiling removes a further INR 5,000, leaving INR 10,000. No line is deducted twice.
- Two separately supported inbound ambulance components of INR 1,100 and INR 1,400 yield INR 2,000 after one INR 500 reduction. A generic transport line lacks enough evidence. With INR 5,200 eligible and a verified INR 4,000 balance, the shortfall is INR 1,200 and review is required.
- Both INR 24,999.99 and INR 25,000 meet the numerical gate. INR 25,000.01 fails it. A request of INR 28,000 reduced to INR 23,000 also fails. Zero, missing or negative amounts cannot authorize action.

## Rule coverage

The [approved policy](../samples/policies/policy.json) provides all 29 bindings. Clause numbers below use the CSHP-V1- prefix. Full means the calculation or comparison is implemented for verified inputs. Partial means only the described evidence patterns are supported. Input dependent means trusted confirmation or identity data cannot currently be supplied by the application. A rule can pass while the report still requires review.

| Binding | Coverage | Required inputs | Deterministic behavior | Source clauses |
|---|---|---|---|---|
| V1-VERSION | Full | code, version, verified row | Approved version, printed references and verified row | 01.01, 01.02, 01.03, 01.04, 04.01, 20.01, 20.02, 20.03 |
| V1-PERSON | Input dependent | owner mapping, IDs, hospital, episode | Exact synthetic reference, collapsed and case-folded names. Owner mapping unavailable in application | 03.01, 03.02, 04.01, 15.01 |
| V1-PERIOD | Full | start, end, policy dates | Inclusive coverage and submitted versus document dates | 02.02, 04.02, 04.03 |
| V1-ADMIT | Partial | status, episode | Recognized formal admission or explicit outpatient wording. Other descriptions remain unknown | 03.03, 13.01 |
| V1-TIME | Full | summary instants | Ordered offset-aware minutes with short-stay gate | 03.04, 06.01, 06.02, 06.03, 06.04 |
| V1-SHORT | Input dependent | short stay, performed category, bill, confirmation | Closed procedure list, matching line and trusted confirmation | 11.01, 11.02, 11.03 |
| V1-WAIT | Input dependent | admission, start, accident evidence and confirmation | First 30 admission days inclusive. Accident must be documented and confirmed | 12.01, 12.02 |
| V1-PRIOR | Partial | declaration, clarification | Explicit negatives only. Positive, conflicting or absent declarations require review | 12.03, 19.02 |
| V1-FILES | Partial | revision, kinds, matrix fields | Current document set and verified fields. Signature interpretation stays with reviewer | 14.01, 14.02, 14.03, 14.04, 15.01 |
| V1-REQUEST | Full | R, annual limit | Positive request through configured annual limit | 15.02 |
| V1-REVISION | Partial | digest, IDs, line keys, history, resolution | Hashes, IDs, billing overlaps, current revision and scoped prior matches. Replacement chains need review | 15.03, 17.02, 17.03 |
| V1-DATES | Partial | invoice and service dates, episode | Issue date and shared service date per bill. Mixed dates require expanded extraction | 04.04, 09.03, 15.02 |
| V1-NET | Full | quantity, price, discount, tax | Exact printed net against whole quantity times unit price less discount plus tax | 03.05, 16.01, 16.02 |
| V1-SUM | Full | net, printed lines, final totals, form, R | Distinct current totals versus signed form and request, zero tolerance | 16.03, 16.04 |
| V1-CLASS | Partial | item, package, purpose, evidence | Known supported classes only. Unallocated packages remain unresolved | 08.04, 13.06, 19.02 |
| V1-EXCLUDE | Partial | verified reason, net | Separate registration, closed comfort descriptions and explicitly confirmed exclusions only | 13.01, 13.02, 13.03, 13.04, 13.05, 10.03, 09.03 |
| V1-UNITS | Partial | intervals, billed day, bed class, quantity | Single supported interval per bed class, one positive-occupancy unit per category and date | 07.03, 07.05 |
| V1-ROOM | Full | supported general net by date | Configured general daily ceiling | 07.01, 02.01 |
| V1-ICU | Full | supported ICU net by date | Configured ICU daily ceiling | 07.02 |
| V1-TRANSFER | Full | nonoverlap proof, two capped amounts | Adjacent intervals allowed, individual reductions before shared ceiling | 07.04, 07.05 |
| V1-DOCTOR | Partial | inpatient service, net | Item description and corresponding summary service on an occupied date | 08.01 |
| V1-NURSE | Partial | separate care, net | Separate service with summary support. Package overlap needs confirmation | 08.02 |
| V1-SURGERY | Input dependent | surgery or dialysis, performance, net | Matching performed procedure confirmation, including dialysis | 08.03, 11.02 |
| V1-MED | Input dependent | prescription or administration link, inpatient use, net | Prescription or administration reference and confirmed supply link | 09.01, 09.03 |
| V1-TEST | Input dependent | order or test link, performance, net | Order and confirmed performance link | 09.02 |
| V1-AMB | Input dependent | inbound date, destination, distinct components | Admission date, journey, verified inbound destination, aggregate ceiling | 10.01, 10.02, 10.03 |
| V1-ELIGIBLE | Full | supported nets, date results, ambulance, R, deductions | Supported reconciled lines less explained reductions and both threshold gates | 02.03, 02.04, 18.01, 18.03, 18.04 |
| V1-BALANCE | Input dependent | annual, completed history, B, E | Read-only comparison and shortfall with verified balance. No balance assumed | 05.01, 05.02, 05.03, 05.04, 18.02 |
| V1-REVIEW | Deferred | findings, citations, confirmations | Always requires assigned human sign-off and resolution in the next workflow | 03.06, 17.01, 19.01, 19.02, 19.03 |

## Rehearsal and historical results

[Migration a65be47209cf](../backend/alembic/versions/a65be47209cf_verification.py) follows f630c47db291. It creates claim_checks and check_citations only. An immutable extraction attempt identifies a verification execution. Check details hold the comparison and references to existing private extraction fields. The REVIEW check also stores the financial summary, service lines and context. Check citations reference the composite policy and chunk key. The service validates scope and version, locks the current submitted claim before writing, takes a transaction-scoped publication lock and uses unique run/rule and check/position keys. A transaction failure rolls back all checks and links. Repeat reads return the stored execution. New revisions and new extraction attempts keep earlier history separate. No additional business event is emitted because there is no workflow transition. Reindexing linked chunks requires a preservation plan because the foreign keys restrict deletion.

An authorized isolated rehearsal uses two separate commands from backend. Each creates a new disposable logical database on verified migration-test and removes only that database after rollback, ownership, catalog and connection checks. Do not point these commands at development.

```powershell
.\.venv\Scripts\python.exe -B -u -m tests.verification_run --fresh
.\.venv\Scripts\python.exe -B -u -m tests.verification_run --populated
```

Both paths reached the single Alembic head. The populated path preserved fingerprints for five users and sessions, one policy, 77 chunks, one assigned submitted claim and revision, three documents and nine business events. One extraction was added at the intermediate step and preserved through the new revision. A forced post-insert failure left no partial rows. A second verified connection contested the publication lock. This exercises lock exclusion, not a full pair of simultaneous HTTP requests. Repeating the same execution preserved every row. Another synthetic attempt retained the previous 29 checks and 88 citations. No permanent database was migrated.

## Measurement limits

The [24 expected cases](../backend/tools/verification_cases.json) predate execution. They modify copies of offline extracted fields to isolate specific comparisons. These are rule-level tests, separate from PostgreSQL and browser exercises. One designated finding per case agreed in 24/24 cases, including 11 expected failures, 11 unknowns and two passes. Zero missed designated failures among 11 and zero incorrect failure flags among 13 other designated outcomes. Three numeric expected amounts matched exactly and 21 deliberately unresolved amounts remained null. All 24 returned the full 29-binding inventory and required review. The sample includes no approved final decisions. Median pure evaluation time in one pass was 0.836 ms, excluding parsing, database and retrieval. On the final populated run publication took 7.617 seconds and repeat validation took 4.137 seconds, one measurement each including private parsing, authorization and Neon round trips. These timings include a warmed process after a forced rollback. The isolated stored report linked 88/88 required references and validated all 77 policy chunks before publication. These results do not estimate production accuracy or human interpretation quality.

Operational metrics are confined to duration, engine version, check counts, categories, outcomes and validated reference counts. The HTTP adapter stores the event on request state only. No dashboard, applicant data, money or medical text is logged. The final evaluation questions and bundles are untouched.

The [development upgrade](MIGRATIONS_GUIDE.md#development-verification-window) passed on 2 January 2027. All three new tables were empty. Later work must supply trusted subject mappings, explicit service confirmations and authoritative balances, preserve reviewer resolutions and recheck stale claims before any simulation. No Phase 6C actions exist here.

## Phase 6C recommendation only

Keep the [approved gates](BUSINESS_RULES.md) and [history protocol](BUSINESS_HISTORY_GUIDE.md). No processing or settlement is authorized by this design.

1. Authorize only the assigned active reviewer in the same scope. Accept a submitted revision and expected attempt, never a client file path or owner. Lock the claim, validate policy version, registered document set, digests and extraction configuration. Allocate a unique running attempt and commit before external work. Reuse an identical completed result on retry. Add a leased processing key, expiry and fenced completion to claim_extractions. Reconcile abandoned attempts under lock, record failure and require an explicit retry for uncertain provider outcomes.
2. Start with doubles. Require new owner approval of the precise synthetic document set, Gemini model, request budget, disclosure and quota before genuine use. Send only approved synthetic evidence. Validate structured output, source positions and hashes before accepting a versioned provider adapter alongside the template adapter. Reject instructions, unverifiable values and stale completions. Keep provider calls outside database locks. Persist failures separately from unknown facts.
3. Recheck the latest attempt and revision before publishing immutable checks and citations. Store signed-off confirmations and reasons in append-only reviews tied to reviewer, run and revision. With the current unique run/rule constraint, preserve original results by creating a new linked assessment attempt for revised inputs, reusing validated extraction evidence without another provider call. Append processing and decision events atomically. Request information with a reason, preserve prior documents and decisions, and require a fresh submitted revision after correction. Decline requires an authorized reason. Verification requires complete confirmed evidence and cannot waive a gate.
4. Add separately reviewed migrations for trusted synthetic enrollment per owner and policy version, reviews, coverage_balances and settlements. Extend business event constraints and references. Seed balances only from approved fictional coverage and prior activity. Never infer available balance from the printed annual limit. Lock claim and coverage in consistent order, serialize overlapping invoice checks, reauthorize, return an existing authorized simulation on retry, then recheck latest inputs, unresolved flags, confirmations and evidence. Require positive Decimal eligible amount no greater than the request, each at most INR 25,000 before applying the balance. In one transaction insert a unique settlement per claim, deduct the positive minimum of eligible and remaining with a conditional update, store the resulting balance, update status and append history. Roll back together. No payment.
5. Show applicants safe status, corrections and simulated outcomes. Give reviewers an assigned queue, attempt status, originals, cited evidence, detailed arithmetic and explicit decisions with CSRF protection. Exercise the whole sequence on isolated PostgreSQL, including stale callbacks, interrupted work, corrections, duplicate invoices, concurrent retries, competing claims, injected rollback, missing balance and both sides of the inclusive cap. Keep evaluation labels outside the workflow.

| Unresolved input | Required authority or experiment |
|---|---|
| Person and coverage | Owner-approved fictional enrollment fixture and structured mapping, independent of extracted names. Confirm the source of opening balances and prior usage. |
| Admission, short stay, accident, prior conditions | Extract explicit episode, declarations, timing and performed procedures. Reviewer confirms exceptions and requests clarification on conflict. |
| Required files, dates, repeated invoices, replacement chains | Structured revision and replacement links, extraction of invoice and service dates, reviewer disposition and corrected evidence. |
| Classification, exclusions, packages, ward intervals and units | Extract item purpose, package boundaries, timed transfers and units. Require reviewer confirmation of ambiguous allocation. No inferred split. |
| Doctor, nursing, surgery, drugs, tests and ambulance | Extract performance, orders, administration, inpatient linkage, journey, destination and components. Reviewer confirms corresponding sources. |
| Review and balance | Persist assigned-reviewer confirmation and trusted ledger state. Unknowns remain blocked. |
| Generalization | Later isolated evaluation of provider reliability, abstention, citation support and duplicate detection on unseen synthetic layouts. Never substitute metrics for missing evidence. |

Owner decisions before implementation include who certifies enrollment and opening balances, which supplementary synthetic forms and clarification evidence are accepted, and whether simulation needs a separate reviewer action after verification. Future provider use needs distinct authorization.
