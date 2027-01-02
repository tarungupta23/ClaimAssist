# Policy evidence for reviewers

Phase 5 acceptance, 2 January 2027. This is transient inspection of one fictional policy. A supported passage is a source match. A person still has to decide whether it answers the question. No claim is read or changed, no model generates an explanation and no report is saved by the application.

## Run locally

Use PowerShell from the existing checkout. The existing [retrieval dependencies and embedding cache](RETRIEVAL.md) are prerequisites. The download command checks both cached reranker artifacts and fetches only missing files. The benchmark verifies the frozen inputs, measures both candidate budgets and prints a three-clause demonstration from a fixed sample of ten passages.

```powershell
Set-Location D:\ClaimAssist\backend
.\.venv\Scripts\python.exe -m tests.evidence_run download
.\.venv\Scripts\python.exe -m tests.evidence_run bench
.\.venv\Scripts\python.exe -m pytest -q tests/test_evidence.py
.\.venv\Scripts\python.exe -m pytest -q tests
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log --no-proxy-headers
```

In a second PowerShell window run `Start-Process 'http://127.0.0.1:8000/app/evidence'`. Use the existing local authentication settings and sign in privately as a reviewer. Select **Policy evidence** in the sidebar after login. Choose the ready policy, ask “What is the initial wait?” and expand the page and technical details. Check the accidental injury qualification. Compare **Hybrid + reranking**, then try “What is my remaining balance?” for a review case. Stop Uvicorn with Ctrl+C. No activation or migration is needed.

Only with separate authorization for a disposable database and configured migration-test access, run the following from backend. This one command compares all three strategies on the original set followed by the challenge set, including both rerank budgets. It creates a unique logical database, verifies its identity, uses temporary storage and a rollback transaction, verifies an empty catalog and removes only that database. Stop and investigate any guard failure. Never redirect this runner to development.

```powershell
.\.venv\Scripts\python.exe -B -u -m tests.evidence_run --isolated-postgres
```

## How the two models work

The bi-encoder embeds the question separately from each precomputed policy vector. PostgreSQL can compare those 384 numbers cheaply. Its top 20 and English text search's top 20 feed reciprocal rank fusion with constant 60. The optional cross-encoder reads each question and passage together. Its attention can relate individual words between them, at the cost of a separate prediction per pair. It cannot rescue a candidate absent from its input. Keep hybrid as the default and offer ten to five as the optional second pass.

The [official MiniLM L6 cross-encoder](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2) is Apache-2.0, revision `233902d25c440f23af6f7d6e94d2946bac0bee0a`. [Pinned SHA-256 checks](../backend/app/services/reranking.py) passed for the 91,011,230-byte ONNX file and 711,396-byte tokenizer. Only data artifacts enter the ignored cache. No remote code, startup download or new package. [Tokenizers](https://huggingface.co/docs/tokenizers/api/tokenizer) 0.21.4 adds special tokens to each pair. Preserve the two segment IDs, pad the batch with zeros and mask padding. Reject over 512 tokens without truncating wording. [ONNX Runtime](https://onnxruntime.ai/docs/api/python/api_summary.html) 1.22.1 takes three int64 arrays and returns one finite float logit per pair. Higher sorts first. The logit is uncalibrated and has no interpretation as an approval probability.

Two CPU threads, one inter-op thread, batch two, one concurrent report per process and one scoring slot. Use a single worker on the 8 GB laptop. Lazy sessions reuse weights. The eight-second scoring budget checks elapsed time and requests ONNX termination. It cannot interrupt file reads or session creation. Ties preserve hybrid order. A missing reranker, timeout or malformed output yields labelled hybrid fallback and requires review. Unavailable base retrieval has no such fallback.

## Evidence and uncertainty

[Selection](../backend/app/services/evidence.py) requires a retrieved topic or explicit clause ID. It adds direct clause references and narrow [approved bindings](policy/POLICY_RULE_SPECIFICATION.md) for the period, short stays, waiting exception, ambulance, transfers and bed units. Only one hop is expanded. Five distinct clauses maximum, without filling spare places with unrelated text. A link outside the ranked five has no invented rank. Unresolved references are listed. The interface exposes the original ranks, RRF, optional logit, indexing time, exact wording and expandable normalized physical page text.

Active reviewer, session, scope, selected version, approved source, ready manifest and model are checked server-side. The service checks again after scoring. Citations compare the complete chunk, offsets, identifiers, hashes, generation time and ranking source with canonical PDF extraction and the authorized database rows. [Extraction](../backend/app/services/clauses.py) normalizes whitespace, removes repeating headers and verifies ordered words against approved wording with physical page offsets. A failed citation is withheld and flagged. A changed index can block the whole search.

No fitted score threshold or calibration set. The conservative gate checks topic coverage, linked qualifications, unmatched terms, numbers, ambiguity, version and personal information. Unsupported premises, missing evidence, conflicting assumptions and command-like input cannot authorize action. A search miss establishes no exclusion. Vocabulary checks cannot prove entailment or reliably understand negation. Synonyms, questions spanning many sections and missing topic mappings can trigger unnecessary review. Keep all results subject to human verification. This development tool provides extractive explanations only. Generated answers, persistent claim reports, external AI and the held-out 50 questions and 20 bundles are outside this run.

## Measurements

The [frozen definition](../backend/tests/phase4_baseline.json) binds the source, clause order, pipeline, models, settings and [original labels](../backend/tests/retrieval_dev.json). The [28 additional questions](../backend/tests/evidence_dev.json) were labelled from page anchors before scoring. They include 20 answerable and eight abstention cases. No question or label was adjusted after seeing results.

Each row uses distinct clause IDs in first-seen order. Hit counts any expected clause by rank K. Recall averages each question's fraction of expected clauses found by five. MRR averages reciprocal first relevant rank with a zero for a miss by five. Percentages use answerable questions only. Latency uses all questions in each set, median and nearest-rank p95 in milliseconds.

| Run | Strategy | Hit@1 / 3 / 5 (%) | Recall@5 (%) | MRR@5 | Median / p95 ms |
|---|---|---|---:|---:|---|
| Historical development 16 | Keyword | 81.25 / 100 / 100 | 100 | .8958 | 535 / 962 |
| Historical development 16 | Vector | 93.75 / 100 / 100 | 100 | .9583 | 544 / 614 |
| Historical development 16 | Hybrid | 100 / 100 / 100 | 100 | 1 | 619 / 746 |
| Fresh original 16 | Vector | 93.75 / 100 / 100 | 100 | .9583 | 667 / 1252 |
| Fresh original 16 | Hybrid | 100 / 100 / 100 | 100 | 1 | 709 / 1047 |
| Fresh original 16 | Cross 10 | 93.75 / 100 / 100 | 100 | .9583 | 1045 / 1402 |
| Fresh original 16 | Cross 20 | 93.75 / 100 / 100 | 100 | .9583 | 1272 / 1632 |
| Challenge 28 | Vector | 75 / 90 / 95 | 95 | .835 | 640 / 1237 |
| Challenge 28 | Hybrid | 80 / 95 / 95 | 92.5 | .875 | 706 / 1889 |
| Challenge 28 | Cross 10 | 90 / 95 / 95 | 92.5 | .925 | 1036 / 2220 |
| Challenge 28 | Cross 20 | 90 / 95 / 95 | 92.5 | .925 | 1251 / 2394 |

One warmed fixed-order pass per question in isolated Neon PostgreSQL with 77 verified chunks, genuine local embeddings and reranking. Each cross latency adds actual scoring time to the same question's measured hybrid search. These include database round trips and access checks, excluding report assembly, final validation, HTTP and browser time. Median/p95 incremental ms were 281/363 and 519/615 on the originals, 281/392 and 548/602 on challenges for 10 and 20 respectively. Network variability and a small sample make tail estimates uncertain. No fallback in 88 scoring calls or failed searches in 88 base retrievals.

- H11 short-stay qualifications, H19 excluded charges and H20 pending reviews moved from second to first. H01 year-end admission slipped from first to second. DEV04 general room fell from first to third. DEV05 ICU stayed first. H16 initial submission remained a miss. Reranking improved some first results without improving overall completeness. Vector alone actually retrieved more challenge gold at five.
- Each of hybrid, cross 10 and cross 20 emitted 26/26 structurally valid citations on originals and 42/42 on challenges. Zero validation failures. This checks source fidelity only. All gold clauses appeared in 16/16 and 17/20 reports respectively. H03 missed the duration clause, H13 triggered the instruction guard on ordinary exception language and H16 lacked the submission clause. The strongest status appeared on only 3/16 and 3/20. The remaining answerable cases received more cautious outcomes.
- All eight negative questions avoided full support per report strategy, giving 8/8 correct abstentions and 0/8 false support. H28 still displayed related ambulance wording as partial evidence. Generated unsupported-answer rate is inapplicable because no answer is generated. After hardening short-word and numerical checks, offline replay of all 132 saved rankings preserved citations and aggregate rates. DEV03 and DEV09 changed from partial to needs review. These are development diagnostics with known questions.
- In the comparison process with embeddings warm, RSS rose from 286.0 to 426.7 MiB after loading and 442.9 MiB after timing. Benchmark peak was 442.9 MiB. Load took 336 ms, cold ten 304 ms. Five warm runs per fixed batch gave median/p95 304/317 ms for ten and 487/550 ms for twenty. Process CPU time was 8.47 seconds across cold and warm inference. This is a process benchmark, not a system-wide peak. L6 fit the bounded optional workload, so L2 was not benchmarked. Avoid extra workers and prefer ten since twenty provided no measured gain.

## Acceptance boundary

The temporary database passed revision and prior-row checks, rollback, empty-catalog verification, removal and original database-list comparison. No Phase 5 schema change. Offline HTTP tests cover role, CSRF, stale sessions, escaping and report rendering. Chrome exercised HTMX and source expansion on loopback using a synthetic reviewer, fixture candidates and real cross scoring. Desktop and mobile layout checks used sanitized fixture HTML. No live development browser login or end-to-end browser-to-Neon measurement. Private execution results, screenshots and weights stay ignored. Keep the existing indexing audit-event limitation tracked separately.
