# CareShield policy retrieval

Phase 4 is complete. Development has the Phase 4 schema and a ready CareShield v1 index. Use inspect mode for routine searches. Ordinary application startup does not load model weights or migrate anything. No public search, evaluation endpoint, answer generator or coverage decision is included.

## Development acceptance

On 2 January 2027 independent direct and pooled read-only checks confirmed the approved policy, revision d4b32790ac61, matching source and pipeline, one indexing timestamp and 77 unique keys, clauses and vectors. The 384-dimensional unit vectors matched local MiniLM recomputation within 0.000001. All English search vectors matched PostgreSQL regeneration. The owner completed the activation command. Its second indexing call must skip replacement and preserve row digests before measurement can start. The read-only check did not trigger another build.

The sanitized development report contains 16 rankings per mode after two warm-ups. All 48 ordered top-five clause lists matched the isolated run. Recalculation from the unchanged labels reproduced every reported metric. Hit@3, Hit@5 and macro Recall@5 were 1.0 for every mode. This small answerable set cannot establish generalization or abstention quality.

| Mode | Hit@1 | MRR@5 | Isolated median ms | Development median ms | Development p95 ms |
|---|---:|---:|---:|---:|---:|
| Keyword | 13/16 | 0.8958 | 705.0 | 534.8 | 962.4 |
| Semantic | 15/16 | 0.9583 | 690.8 | 544.0 | 613.9 |
| Hybrid RRF | 16/16 | 1.0000 | 863.1 | 618.6 | 746.3 |

Hybrid median / p95 in milliseconds by stage, with 16 observations each.

| Stage | Median | p95 |
|---|---:|---:|
| Preparation | 0.23 | 0.28 |
| Query embedding | 6.08 | 7.35 |
| Session, policy authorization, locking and timeout setup | 332.06 | 467.50 |
| Full manifest integrity | 68.50 | 74.33 |
| Semantic ranking | 71.66 | 83.70 |
| Keyword ranking | 70.22 | 82.83 |
| Fusion | 0.26 | 0.45 |
| Transaction finish | 65.64 | 73.44 |

Timings include network and client work. Stage medians need not sum to the end-to-end median. With 16 samples nearest-rank p95 is the maximum. The main cost is sequential database work in the authorization path. Compare a single locked, refreshed policy lookup with the current lock and subsequent policy lookup before considering vector acceleration. Preserve account revocation, scope and source checks. Network conditions, connections and harness differ across runs. Do not attribute the entire observed reduction to timeout batching.

**Technical debt.** The business event allowlist has no policy indexing action. The persisted generation timestamp, model metadata and operator checks establish state but do not provide a dedicated actor-attributed indexing history. If required in a later approved change, add one transactional event for each successful new generation and none for a no-op or rollback. Never synthesize events for this activation.

## Development console

From the project root, use a private interactive PowerShell terminal. Follow [steward configuration](POLICY_MANAGEMENT_GUIDE.md#manual-development-procedure) for the existing designated reviewer. Set only the process variable in that guide. The following activation procedure has already run. Skip it for inspection. Leave the web server stopped for any future authorized activation. Do not pass passwords, connection strings or tokens as arguments.

~~~powershell
Set-Location D:\ClaimAssist\backend
.\.venv\Scripts\python.exe -m tools.retrieval_console activate --development
~~~

Enter the designated synthetic reviewer email and password at the hidden prompts. Select 1 for the verified CareShield v1. Activation runs the existing indexer twice, validates the stored evidence, normalized embeddings and manifest, compares protected row fingerprints, then measures all three modes. The command refuses to rebuild inconsistent or partial state. If an error occurs after activation, check the actual state before another attempt. Sign-in and logout use the normal session service. The schema has no indexing event code. Do not fabricate policy verification history.

For a ready index use these commands separately from backend.

~~~powershell
.\.venv\Scripts\python.exe -m tools.retrieval_console measure --development
.\.venv\Scripts\python.exe -m tools.retrieval_console inspect --development
~~~

Measurement uses the unchanged 16 development questions, two warm-up searches per mode, and one timed search per question per mode. It writes only clause IDs and aggregate measurements in ignored tmp/phase4/development.json. Timings include preparation, embedding where applicable, authorization and policy locking, integrity, ranking including network and materialization, fusion and transaction completion. The p95 uses nearest rank. The interactive inspector accepts a synthetic policy question, keyword, semantic or hybrid mode and a top count from 1 to 10. An empty question exits. Only policy evidence is displayed. Do not enter any claim or account details. Sign in again after session expiry.

During pre-index verification, four direct connection setups including server identity checks had median 2,537 ms and p95 13,720 ms. SELECT 1 across 20 warmed samples had median 107 ms and p95 521 ms. Two separate timeout statements measured 267/951 ms median/p95 versus 91/349 ms for one statement setting both transaction-local values. The service uses the combined form. Neither timeout changed. These are network-inclusive probes, not retrieval metrics. The manifest is still checked on each search. Avoid caching permissions or policy readiness across requests.

## Reproduce the demonstration

Use the existing Python 3.11 environment. From the project root in PowerShell run these steps. Installation and the explicit download need network access. The cache contains only two data files checked against pinned SHA-256 values. Subsequent inference is local.

~~~powershell
Set-Location backend
.\.venv\Scripts\python.exe -m pip install -r requirements-retrieval.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m tests.retrieval_run extract
.\.venv\Scripts\python.exe -m tests.retrieval_run download
.\.venv\Scripts\python.exe -m tests.retrieval_run preview
.\.venv\Scripts\python.exe -m tests.retrieval_run model
.\.venv\Scripts\python.exe -m pytest -q tests
~~~

Only with explicit permission for a fresh disposable logical database, use the [migration-test configuration](DATABASE_SETUP.md#fresh-checkout-and-initialization). Run the following from backend. Allow the command to reach its cleanup message.

~~~powershell
.\.venv\Scripts\python.exe -B -u -m tests.retrieval_run --isolated-postgres
.\.venv\Scripts\python.exe -m tests.retrieval_run examples
~~~

The first command creates a new database on the verified test branch. It enables vector, applies the first three migrations, publishes and verifies the fixture through a synthetic steward, applies only the new step and compares prior rows. It indexes twice, tests recovery, runs all three searches, rolls back, independently verifies the empty database and removes only that run's database. It requires no development document access. The second command prints source passages from the saved run without database access. The ignored tmp/phase4 folder holds extraction.json, model.json and isolated-postgres.json. No labels enter the index. Do not publish local reports.

## From document to citation

[Extraction](../backend/app/services/clauses.py) accepts only the pinned fictional source. PyMuPDF reads physical pages. The cover and contents are retained for inspection but excluded from evidence. On pages 3–16 the repeated four-line header must match the expected template and page. Normalize whitespace and compare every ordered word and table cell with the Markdown after stripping its structural markers. Reject mismatched headings, order, clause IDs, page map, blank or malformed sources. Amounts, dates and exceptions stay in the passage. The approved wording uses INR. No OCR or invented substitutions.

One chunk starts with the section, identifier and title, followed by the verbatim whitespace-normalized body. This keeps conditions with their exceptions. The schedule includes its table. Long bodies split at complete sentences with the heading repeated, without overlap. Reject a sentence too long to fit. Offsets address the body in normalized page text, zero-based with an exclusive end. Spans retain both page endpoints. The key binds document digest, pipeline, retrieval digest and source position. The structured policy configuration stays outside the evidence text.

## Local embedding and storage

[MiniLM](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41) is Apache-2.0. Review the [PyMuPDF licensing options](https://pymupdf.readthedocs.io/en/latest/about.html) before redistribution or deployment. The [local provider](../backend/app/services/embedding.py) uses ONNX Runtime CPU, two intra-op threads, one inter-op thread and batches of four. Loading is lazy. The 256-token budget includes special tokens. Disable tokenizer truncation, average visible token outputs using the attention mask and divide by vector length. The result is 384 numerical coordinates describing a passage. Reject incompatible revisions, non-finite values, wrong shapes and non-unit vectors.

[PolicyChunk](../backend/app/models/policy_chunk.py) belongs to the existing verified shared policy. The parent stores version, source hash, status, model with revision and dimension. Each child stores the pipeline, evidence, offsets, digest, timestamp, vector and generated lexical representation. Only the trusted development scope is supported. The service checks the active account, session, role and trusted scope from Intake. An administrator has no implicit read permission. Only the designated steward can index. Future claim callers must pass a policy selected from a server-authorized claim and verify episode applicability. No user-selected scope may grant access.

The service prepares embeddings before taking the replacement lock. A short transaction rechecks the steward and policy, replaces only that policy's rows, verifies the ordered manifest and sets ready. A repeat with a matching manifest skips writes. A failed replacement rolls back, retaining the previous generation. Readers hold a shared policy lock during selection and both rankings. A stale model, missing row, unknown version, wrong source, inactive policy or altered text fails closed. The test harness retains an outer rollback transaction for isolation.

## How search works

Call [search](../backend/app/services/retrieval.py) with an authenticated Intake, trusted Target, synthetic question and reused MiniLM. Choose mode keyword, semantic or hybrid. The defaults request 20 candidates from each method and return five. The test runner requests 20 for inspection, deduplicates by clause and evaluates the first five distinct clauses.

- Exact dense search ranks by one minus pgvector cosine distance. Greater similarity means closer wording or meaning. It gives no probability of eligibility. With 77 rows an approximate HNSW or IVFFlat index would introduce avoidable recall and filtering tradeoffs. Reconsider after measuring larger filtered workloads against exact results.
- English full-text search uses a generated tsvector and GIN index. Bound word tokens joined with OR support natural questions. Cover-density rank with normalization 32 rewards lexical overlap. Exact clause IDs receive a separate boost. Stemming and token boundaries can obscure abbreviations, punctuation, dates, percentages and comma-separated amounts. Never use matching as numeric validation.
- RRF adds 1/(60 + one-based rank) for each list containing the same policy and chunk. Missing candidates contribute zero. Rank 1 and rank 2 give 1/61 + 1/62. Stable chunk keys resolve ties. Original ranks and scores remain available. Cosine and text scores do not share a scale. The [optional cross-encoder](EVIDENCE.md) jointly scores each question and candidate after retrieval.

## Safety and troubleshooting

Missing or corrupt cache files block model use. Check the pinned revision and network, quarantine only the invalid cache artifact and repeat download. A changed source or page mismatch needs review against the approved wording. Never change the evidence to force a match. A database timeout or missing privilege requires operator review. If cleanup cannot verify ownership, preserve any residual database for investigation. Never reset a shared branch. If application tables lack policy_chunks, continue using the existing Phase 3 application until a separately approved migration. Do not use a generic upgrade command on development.

The [development labels](../backend/tests/retrieval_dev.json) are 16 answerable smoke questions with explicit source anchors. [Phase 5](EVIDENCE.md) adds 28 development cases including abstentions. The separate 50-question evaluation, held-out split, grounded generation and local monitoring remain future work. No measurements here estimate production accuracy.

## Isolated baseline on 1 January 2027

The approved PDF yielded 16 nonempty pages. All 4,232 words and table cells on the evidence pages matched in order after whitespace normalization. All 77 clauses in 20 sections matched their map on pages 3–16. No missing, duplicated, split or multi-page clauses. The 77 chunks ranged from 57 to 231 WordPiece tokens, mean 83.70 and median 80.

Python 3.11.4 on Windows AMD64. Model revision 1110a243fdf4706b3f48f1d95db1a4f5529b4d41. The final run started from cached files. Creating the CPU session took 581 ms, first query 8.0 ms, warmed median embedding 5.84 ms and encoding 77 chunks 1.86 seconds. Process working set moved from 124.8 to 314.2 MiB between tokenization and encoding. This is not peak memory. Warm indexing including embedding and SQL took 5.39 seconds. A second pass skipped replacement. Both migration rehearsals removed their disposable databases.

| Variant | Hit@1 | Hit@3 | Hit@5 | Recall@5 | MRR@5 | Median ms |
|---|---:|---:|---:|---:|---:|---:|
| English keyword | 13/16 | 16/16 | 16/16 | 1.00 | 0.8958 | 705 |
| MiniLM cosine | 15/16 | 16/16 | 16/16 | 1.00 | 0.9583 | 691 |
| RRF 60 | 16/16 | 16/16 | 16/16 | 1.00 | 1.0000 | 863 |

For each question deduplicate ranked chunks by clause in first-seen order. Hit@K asks if any gold clause appears by K. Recall@5 is the fraction of that question's gold clauses found by five. MRR@5 uses 1 divided by the first relevant rank or zero on a miss. Average each over questions. Each method ran once per question in a fixed order. Latencies include service authorization, manifest checks, query embedding where needed and Neon round trips inside the isolated harness. These timings do not represent production percentiles or isolated database execution time.

Keyword missed first place on DEV01 (version wording), DEV08 (formal admissions) and DEV11 (known illness paraphrase). Dense missed DEV08, prioritizing a short-episode cross-reference over the list of procedures. The actual list CSHP-V1-11.01 on page 10 ranked third dense and second lexical, giving 1/63 + 1/62 = 0.032002, first after fusion. The sample is small, answerable and source-derived. No generalization or answer quality claim follows. Preserve these labels and benchmark hard negatives separately.
