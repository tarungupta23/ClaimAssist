# Phase 6A · Synthetic document extraction

## Scope and trust

Read the [approved evidence matrix](policy/DOCUMENT_REQUIREMENTS.md) first. Only a claim form, one or more itemized hospital bills and an optional discharge summary are registered at submission. The invoice is part of the hospital bill. Verification ultimately requires the summary. This phase has no processing button, public extraction route, coverage calculation, cross-document decision or status transition.

The [reader](../backend/app/services/extraction/source.py) uses bytes from trusted storage. It verifies the registered SHA-256 and delegates parsing to the existing constrained PyMuPDF child. The process rejects unsafe PDFs, encrypted or repaired files, files over 5 MB, more than 32 pages and more than 200,000 text characters. A page with fewer than 20 alphanumeric characters needs another method or human review. No OCR runs. A future approved OCR adapter should return the same fingerprinted Document with separate page and line references and a distinct version. There is no silent clipping.

Physical pages and nonblank lines are one-based. Whitespace within a line is collapsed. The known bill template uses successive cells in reading order. A recognized table header and item ID locate each of eight columns. Label positions locate other values, including the two lines immediately following the title. An unknown template can have insufficient anchors and must be reviewed. This parser does not promise general table reconstruction.

## Why two validation steps matter

Gemini can identify fields in text and return variable-length lists of item entries. A [structured response](https://ai.google.dev/gemini-api/docs/structured-output) constrains the format so the application does not need to scrape prose. [Pydantic](../backend/app/services/extraction/validation.py) checks the envelope, bounded typed facts, page and line positions and rejects unexpected JSON keys. The application then enforces the permitted names and required fields for the actual document type.

For example, a unit price can be valid JSON and match the correct document while still being wrong as the final amount. Python checks each field against its own page, line, label and item. A missing value stays null. Duplicate candidates remain ambiguous. A fact with no matching source is unsupported. Unverified values never supply normalized amounts to arithmetic. An inconsistent value remains visible for review. Even a verified field requires reviewer confirmation before any later decision.

- Forms cover synthetic identity, policy and version text, hospital, episode dates, request and declarations.
- Bills add invoice and service dates, currency, rows and final amount. Each row preserves ID, description, category, quantity, unit price, discount, tax and net.
- Summaries add admission status, treatment, services, accident and prior-condition statements, bed intervals and available diagnosis or procedure fields.
- Dates use ISO dates or minute timestamps with +05:30. Unambiguous day/month/year is accepted. Ambiguous dates are flagged. Preserve identifier case and normalize spaces around hyphens only. Hospital and patient text permit case folding.
- Recognize INR and ₹, Indian grouping and conventional thousands separators. Enforce up to 12 integral digits and two decimal places. Never infer a missing discount or tax. No rounding of extra precision. Decimal multiplies integer quantity by unit price, subtracts the printed discount and adds the printed tax. Compare the sum of complete item nets to the separate stated total once. An incomplete recognized table yields an unverified total. Arithmetic issues are review findings.

## Provider setup

[Google's model card and pricing](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite) list structured output and free-tier text input/output. The selected stable identifier is gemini-3.5-flash-lite. Check [deprecations](https://ai.google.dev/gemini-api/docs/deprecations), [billing](https://ai.google.dev/gemini-api/docs/billing) and [project limits](https://ai.google.dev/gemini-api/docs/rate-limits) before live use. Free model availability alone cannot establish the tier of a particular project. Free-tier content may be used by Google for product improvement. Only explicitly fictional inputs are authorized.

Use the existing backend virtual environment. For another checkout install [the pinned SDK dependencies](../backend/requirements-extraction.txt) in addition to existing development and retrieval dependencies. [google-genai 3.11.0](https://pypi.org/project/google-genai/3.11.0/) is loaded only for live inference. No credentials are needed for offline use. Keep the private key in backend/.env and never pass it on the command line.

[Settings](../backend/.env.example) default to disabled. Provider gemini and the selected model are allowlisted. A different model needs review before enabling. The character budget includes numbered lines. Default input 12,000 characters, output 4,096 tokens, timeout 40 seconds, one active inference per process. The provider uses stateless generateContent, store=false, no conversation, no grounding, no tools and no policy text. Only the fixed four-line smoke fixture or the three digest-pinned DEMO-001 sources can be submitted. The service reparses approved bytes before sending numbered text. It never exports an arbitrary file or registered claim.

Trusted instructions are separate from untrusted document lines. Command-like content can stop extraction before inference. Neither a keyword check nor a prompt guarantees safety. The provider has no action capabilities. Schema, context checks and human review remain necessary.

The SDK has one attempt. CLI retries are disabled. The service permits one optional transient retry for network, timeout or temporary server failure, respecting bounded Retry-After seconds. Long or unrecognized delays stop automatic retry. Invalid credentials, unsupported models, blocked or truncated responses, invalid JSON and quota errors require review. Do not retry an exhausted daily quota. No fallback to a fabricated success or paid service.

## PowerShell demonstration

Run from the backend directory. The first group makes zero external inference requests.

```powershell
Set-Location D:\ClaimAssist\backend
.\.venv\Scripts\python.exe -m tools.extraction config
.\.venv\Scripts\python.exe -m tools.extraction list
.\.venv\Scripts\python.exe -m tools.extraction parse hospital_bill
.\.venv\Scripts\python.exe -m tools.extraction parse discharge_summary
.\.venv\Scripts\python.exe -m tools.extraction offline
.\.venv\Scripts\python.exe -m tools.extraction latest
.\.venv\Scripts\python.exe -m pytest -q tests/test_extraction.py
.\.venv\Scripts\python.exe -m pytest -q tests
.\.venv\Scripts\python.exe -m pip check
```

**The Phase 6A budget is exhausted. The following commands are for a separately authorized future run only.** Only after confirming **Free Tier with billing disabled** in AI Studio, use a fresh PowerShell session in backend. The flag records operator confirmation. It cannot query billing. Each invocation permits one inference request. Count all attempts against the 12-request task ceiling across processes. Stop on failure or quota warning. A smoke response should be structured and remain incomplete as it intentionally lacks required form fields.

```powershell
$env:EXTRACTION_ENABLED = 'true'
try {
    .\.venv\Scripts\python.exe -m tools.extraction live smoke --confirmed-free-tier
    if ($LASTEXITCODE -ne 0) { throw 'Stop and inspect the sanitized error' }
    .\.venv\Scripts\python.exe -m tools.extraction live hospital_bill --confirmed-free-tier
    if ($LASTEXITCODE -ne 0) { throw 'Stop and inspect the sanitized error' }
    .\.venv\Scripts\python.exe -m tools.extraction live discharge_summary --confirmed-free-tier
} finally {
    Remove-Item Env:EXTRACTION_ENABLED -ErrorAction SilentlyContinue
}
.\.venv\Scripts\python.exe -m tools.extraction latest
```

## Evidence from development checks

The [CLI dataset and labels](../backend/tools/extraction.py) were prepared independently from the DEMO-001 originals before any provider evaluation. Offline uses a deterministic template double. All three single-page originals parsed. The double produced three valid typed outputs with three matching document types and 65/65 exact, normalized and source-verified facts. The bill had 36, the summary 15 and the form 14. Money matched 14/14 and dates or timestamps 10/10. No unsupported value occurred on the three clean examples. These are pipeline checks with a known template, not measurements of Gemini.

The ten offline challenges check missing invoice and admission, ambiguous amount, incorrect line arithmetic and invoice sum, conflicting invoice IDs, missing source evidence, command-like text, unrelated content and an empty page. Missing fields were detected in both omission cases and both arithmetic faults were detected. The command fixture stopped before the provider. The missing-reference double deliberately omitted the invoice line and validation withheld its normalized value.

Structured response rate uses all requests. Type accuracy uses returned structured documents. Expected field keys include row ID. Exact match compares printed strings, normalized match compares canonical values, and validated match additionally requires a verified source. Missing predictions count as misses. Compare money and dates only on expected fields in those subsets. Evaluate ambiguous and missing cases separately. Unsupported frequency divides unsupported returned facts by supplied facts. The Phase 7 datasets were untouched.

## Genuine Gemini acceptance · 2 January 2027

The owner confirmed Free Tier and disabled billing. The live CLI used google-genai 3.11.0 and gemini-3.5-flash-lite with one attempt per invocation, no SDK retries and process-only enablement. All 12 attempts are counted including the repeat runs. Five responses completed with STOP and passed JSON and Pydantic checks. Two requests received HTTP 400 and five returned temporary provider failures. No token counts were available for failures. The first rejection lacked a granular diagnosis. A diagnostic request using v1beta identified a schema rejection. The final adapter uses v1 with a compact JSON schema and local strict bounds. The precise rejected keyword was not established. The first successful bill exposed missing row associations and ambiguous currency evidence. Prompt extract-2 requests the same row ID on each of eight cells and a single final currency. The wire schema requires a nullable item key. The local facts-1 contract and expected labels stayed fixed.

| Attempt | Fixture and prompt | SDK ms | Input / output tokens | Exact / normalized / verified / expected | Outcome |
|---|---|---:|---|---|---|
| 1 | Smoke 1 | 3918 | unavailable | — | HTTP 400 |
| 2 | Smoke 1 | 1646 | unavailable | — | HTTP 400 schema |
| 3 | Smoke 1 | 1712 | unavailable | — | Temporary failure |
| 4 | Smoke 1 | 1872 | 481 / 238 | 4 / 4 / 4 / 4 | Review, nine missing required fields by design |
| 5 | Bill 1 | 8220 | 1005 / 1514 | 15 / 15 / 14 / 36 | Review, incomplete rows and ambiguous evidence |
| 6 | Summary 1 | 3001 | 810 / 928 | 15 / 15 / 15 / 15 | Verified |
| 7 | Bill 2 | 1796 | unavailable | — | Temporary failure |
| 8 | Bill 2 | 2183 | unavailable | — | Temporary failure |
| 9 | Form 2 | 1455 | unavailable | — | Temporary failure |
| 10 | Bill 2 | 1887 | unavailable | — | Temporary failure |
| 11 | Bill 2 | 8414 | 1075 / 2114 | 36 / 36 / 36 / 36 | Verified |
| 12 | Form 2 | 7600 | 825 / 586 | 14 / 14 / 14 / 14 | Verified |

- Structured success 5/12, request failure 7/12. Correct document type 5/5 completed responses. Median SDK elapsed time including client initialization was 2,035 ms across all attempts and 7,600 ms across successes. Observed token use was 4,196 input and 5,380 candidate output, 9,576 total.
- All five structured responses including the incomplete smoke and both bill runs yielded 84/105 exact and normalized matches, 16/28 monetary matches and 14/14 date matches. There were zero wrong values among present expected keys after indexing predictions by field and item. Attempt 5 omitted 21 expected keys, supplied three extra distinct keys and returned 37 non-null facts. Repeated keys can collapse in raw matching. Python flagged 21 unsupported facts, unexpected fields, ambiguity and an unverifiable total. The other four responses had no extra or missing expected keys and no unsupported facts.
- Unsupported frequency was 21/106 returned non-null facts. Source-verified facts were 83/106 returned and 83/105 expected. For example, the first bill currency matched the expected value but failed unambiguous source validation. Python withheld the comparison when item evidence was missing. On the second structured bill, all rows reconciled and the stated total was verified.
- Taking the latest successful response per complete PDF gives 65/65 expected fields verified across three originals, including the summary from prompt 1. This is a selected diagnostic across two prompt versions, not an independent test of prompt 2. The only live incomplete case was the smoke. Incorrect sums, missing source lines, ambiguity and injection challenges remain offline tests. The provider failure frequency warrants caution before any unattended use. No real claim processing was enabled.

## Private history and monitoring

[Bundle processing](../backend/app/services/extraction/bundle.py) is internal and offline-only. A current assigned reviewer must pass session, scope, status, policy and immutable revision checks. It snapshots registered IDs and hashes, starts one attempt, reads private originals outside the lock and rechecks authorization and inputs before publication. One failed document preserves independent results. A matching complete verified attempt can be reused after original integrity checks. Historical attempts remain private for case retention. A crash or revoked assignment during processing can leave a running attempt. Resolve abandoned attempts under a reviewed recovery procedure before enabling a production workflow.

[Revision f630c47db291](../backend/alembic/versions/f630c47db291_claim_extractions.py) adds one table with scoped claim and revision references, unique attempt numbers and at most one running attempt per claim. The [isolated runner](../backend/tests/extraction_run.py) tested the migration, partial failure, denial, persistence, reuse and cleanup. [Phase 6B.9](MIGRATIONS_GUIDE.md#development-verification-window) applied this revision from d4b32790ac61 and verified its empty table before applying a65be47209cf. No development claims have been processed.

Metrics are separate from private results and business history. Only provider, version, kind, UTC start, latency, attempts, retries, available token counts, bounded errors and aggregate validation counts belong in monitoring. The local CLI overwrites an ignored sanitized latest report. No raw prompts, responses, patient details, identifiers or amounts belong in monitoring. No public evaluation routes, remote dashboard or monitoring tables were added.

## Phase 6B recommendation only

1. Build a revision-bound comparison service. Require current assignment, scope, policy and the latest complete attempt. Bind inputs to immutable document hashes and validated fields. A completed extraction can still need review. Fail closed on absent fields, stale attempts and invalid source references.
2. Compare the form, submitted request, policy/version, trusted subject mapping, facility and treatment endpoints against every bill and the summary. Reconcile quantities, discounts, taxes, item nets, distinct final invoice totals and signed request in paise. Preserve corrections and exclude superseded originals from sums. Check digest and normalized invoice reuse within scope while preserving leading zeros, avoiding self-matches and hiding other claims.
3. Implement the [approved rules](policy/POLICY_RULE_SPECIFICATION.md) as pure versioned functions with pass, fail or unknown. Validate inclusive coverage, formal admission, service and invoice dates, ordinary 1,440-minute duration, documented short-stay exceptions, the first 30 days and confirmed accident exception, prior conditions, supported expense classes and confirmed exclusions. Unfamiliar descriptions need review.
4. Calculate eligible items with Decimal. Apply daily general room, ICU and combined transfer caps and the episode ambulance limit from configuration. Reconcile each deduction. Both requested and eligible amounts must independently meet the inclusive INR 25,000 gate before any balance consideration. Test one paisa below, at and above each boundary. Defer balance writes and settlement to a later authorized phase.
5. Bind rule IDs to approved clause IDs and retrieve within the authorized policy. Use hybrid by default, optional top-ten reranking, and verify each selected source against the index. Include physical pages and document lines alongside each reason. Missing qualifications or invalid citations require human review. Use neutral blocking reasons such as missing evidence, identity conflict, repeated invoice, amount mismatch and unresolved exception. Preserve reviewer resolutions and rerun affected checks.
6. Persist one claim_checks row per rule and attempt, with check_citations linking validated passages. Rehearse additive revisions in isolation. Prefer deploying the already rehearsed extraction revision independently before its dependents, with a fresh checkpoint and explicit development authorization. If a single maintenance window is preferable, preserve separate revision files and verify each intermediate schema. Keep human sign-off, locked balance, atomic uniqueness and simulation in subsequent authorized work.
