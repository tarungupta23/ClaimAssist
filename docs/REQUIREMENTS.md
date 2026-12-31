# ClaimAssist requirements

**Confirmed domain.** Health insurers and Third-Party Administrators (TPAs) are the intended organizations. Limit the workflow to hospitalization claim verification. The [fictional policy](policy/CARESHIELD_POLICY_V1.md) and [field requirements](policy/DOCUMENT_REQUIREMENTS.md) are owner-approved for synthetic use. Preserve existing simulation safeguards independently.

Source of truth is ClaimAssist_Final_Hybrid_Evals_Local_Dashboard.pdf, 29 December 2026, physical pages 1–22. The original PDF is kept outside version control. See [inspection record](../PROGRESS.md) for its fingerprint. Pages 19–20 replace earlier evaluation UI suggestions. Pages 21–22 govern release order. These are planned behaviors. Examples in the PDF are illustrative.

## Frontend override (30 December 2026)

The [approved decision](ARCHITECTURE_DECISIONS.md) replaces frontend technology and split hosting only. Serve Jinja2 HTML5, CSS3, Bootstrap 5, Bootstrap Icons, HTMX and JSON from one native FastAPI application. Use minimal vanilla JavaScript only when necessary. Preserve all screens, API contracts, safeguards and evaluation boundaries. Phase 2.5B adds public, data-free workspace previews. Phase 3 requires server-side authorization before any private records are displayed.

## People and boundaries (pp. 1–6)

One fictional health policy with version history. Accept synthetic text PDFs only, up to 5 MB each. No real medical records, advice, insurance adjudication, money movement, insurer integration or predictive fraud model. Defer OCR, complex exclusions and additional products.

| Role | Permitted behavior |
|---|---|
| Applicant | Register, sign in, select permitted policy, submit own form and hospital bill, supply corrections, see own status, requests and safe history |
| Reviewer | Manage policy versions, inspect permitted originals, fields and cited evidence, verify rules and inputs, filter queue, resolve flags, record reasons and decisions |
| Admin | Manage demo accounts and assign roles. No implied access to claims, files or evaluation |
| Local developer | Inspect private reports and sanitized monitoring views outside product roles |

Enforce ownership and demo isolation on every list, file, action and response. Default registration to applicant. Build login, policy library, new claim, claim review, review queue and simulated settlement history with balance and reasons. Show original documents beside extracted values and citations. Label every simulation.

## Verification contract (pp. 3–5, 10, 15, 19)

1. Reject unreadable policy PDFs or refer them for manual handling. Persist version, page, clause and stable chunk IDs. Verify configured policy before use.
2. Extract policy reference, names, dates, invoice IDs, claimed amount, item totals, bill total, document types and missing fields. Unknowns stay null. Validate AI output separately from user input. Treat PDF instructions as untrusted text.
3. Search only authorized versioned clauses. Combine vector and keyword ranks, rerank ten and cite three to five when available. Never pad missing evidence. Link findings to exact page and chunk. Reject foreign references. Unsupported conditions remain unknown and require review.
4. Python checks treatment date against coverage, requested amount against basic limit, actual uploads against required types and claim against item sum and bill total. A limit check alone cannot establish entitlement.
5. Flag duplicate hashes, repeated bills, invoice reuse and conflicting names, dates or amounts for inspection. Expiry is an eligibility issue. Use neutral language and never disclose another claim.
6. Require reviewer-confirmed fields and configuration, all checks passing, complete evidence, no unresolved flags, sufficient positive coverage and both requested and verified eligible amounts within the inclusive INR 25,000 automatic cap. Simulate the lesser of eligible expenses and remaining coverage once. Route every failed or uncertain gate to review with reasons. Recheck under lock.
7. Invalid schema allows at most one bounded retry before correction. Missing fields, empty evidence or invalid citations block automation. Timeouts, quotas and size limits yield recoverable errors without relaxing gates.

## Evaluation protocol (pp. 10, 16–20)

Maintain backend/evaluation/datasets/policy_questions.jsonl and claims.jsonl plus fixtures, retrieval_metrics.py, extraction_metrics.py, decision_checks.py and run_evaluation.py. Start with custom scripts. Keep reports private.

| Dataset | Development | Held out | Required coverage |
|---|---:|---:|---|
| 50 questions | 20 | 30 | Coverage, dates, documents, exclusions, paraphrases, unknowns, wrong-version distractors |
| 20 bundles | 8 | 12 | Clean, missing, inconsistent, duplicate, cap and balance boundaries, unresolved flags |

Manually check version, relevant chunk IDs, answer or abstention and expected fields, flags, decision and amount. Keep labels out of prompts and indexes. Reset balances per case. Tune only on development. Freeze corpus, splits, chunking, filters, models, prompts, configuration and K before test. Compare three independent runs with the same generator and top five.

From backend, planned CLI is `python -m evaluation.run_evaluation --variant vector --split dev`. Repeat for hybrid and rerank, then all three with split test after freezing. Save local JSON/CSV with run configuration, sample counts, failures and timing. Separate answerable and unanswerable counts. Mark empty denominators unavailable.

| Measure | Calculation |
|---|---|
| Recall@5 | Average fraction of labelled relevant chunks recovered per answerable query |
| MRR@5 | Average reciprocal first relevant rank over answerable queries, zero for a miss |
| Answer correctness | Fraction matching reference by fixed rules or documented manual rubric |
| Citation support | Fraction of checked claims supported by cited text after ID and manual content checks |
| Abstention | Correct unknowns divided by unanswerable cases |
| Extraction | Correct normalized fields divided by labelled fields, missing-field handling separately |
| Decisions | Compare flags, gate and exact Decimal amount to labels separately. List false automatic settlements explicitly |
| Latency | Median retrieval and generation times with separate reranker overhead |

No minimum ranking gain assumed. Record regressions and one actual failure. Optional offline judge requires calibration on ten manually reviewed examples. Never use a judge for live checks or settlement. Live signals measure operation, not accuracy. See [architecture](ARCHITECTURE.md) for the mandatory private dashboard and runtime boundary.

## Completion (pp. 11–15, 18, 21–22)

Require deterministic safety tests, reproducible evaluation, native browser demo, GitHub README with setup, API, architecture, test and live links, plus a 2–5 minute walkthrough. Explain retrieval versus fine-tuning, fusion, ranking trade-offs, evidence checks, ownership and transaction safety. Show measured results privately by screen share. Claim only demonstrated capabilities.

## Decisions to confirm before implementation

- Use the approved fictional clauses, dates, limits, document list, item eligibility and correction policy before labelling. Use inclusive dates and exact paise comparisons. Send either requested or eligible amounts above cap to review even when balance is lower.
- Proposed reviewer decisions allow correction, decline or verification. No manual bypass of the automatic gate. Require manual review above the cap or with insufficient coverage. Match duplicates only within authorized scope.
- Page 8 omits role management, private downloads, flag resolution and history list routes. Proposed additions are described separately. Show applicants safe findings and citations without private notes.
- Development uses [Neon PostgreSQL with pgvector](DATABASE_SETUP.md). Choose remaining providers, model IDs, dimensions, budgets and storage after resource and cost checks. Keep sanitized metrics for 30 days. Finalize document retention before uploads and embedding dimensions in Phase 4. Streamlit is optional as a dependency choice, the private dashboard is required.
