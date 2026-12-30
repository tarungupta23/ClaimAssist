# PostgreSQL design

Logical schema for later Alembic migrations, based on pp. 7, 19–21. Development uses [Neon PostgreSQL with pgvector](DATABASE_SETUP.md). The tables below are planned. Use UUID primary key id, UTC created_at and updated_at on mutable rows, DATE for policy dates, NUMERIC(14,2) for INR, Decimal in Python. Reject negative amounts and excessive precision. Required unless marked ?. Arrow means foreign key. Check status values and index foreign keys. Restrict deletion of referenced history.

## Application tables

| Table | Columns and constraints |
|---|---|
| users | email unique normalized, password_hash, role (applicant/reviewer/admin), active, demo_session_id for scope |
| policies | title, version, valid_from, valid_to, limit_amount, rules_json JSONB, private_key, index_status, embedding_model, dimension, verified_by? → users, verified_at?. Unique title/version, ordered dates, positive limit |
| policy_chunks | policy_id → policies, page positive, clause, chunk_key, text, embedding vector(d), search_vector tsvector. Unique (policy_id, chunk_key) |
| claims | applicant_id → users, policy_id → policies, status, revision, claimed_amount?, extracted_json?, verified_fields_json?, eligible_amount?, current_run_id?, retrieved_chunk_ids?, reason_code? |
| claim_documents | claim_id → claims, type, private_path unique opaque key, hash, invoice_id?, revision. Index hash and normalized invoice ID without uniqueness so duplicates can be flagged |
| findings | claim_id → claims, revision, run_id, rule, result (pass/fail/unknown), detail, chunk_id? → policy_chunks. One row per linked citation or uncited rule |
| reviews | claim_id → claims, reviewer_id → users, revision, decision, notes, verified_fields, verified_policy, evidence_confirmed. Append only |
| coverage_balances | applicant_id → users, policy_id → policies, initial_amount, remaining_amount. Unique applicant/policy, remaining between zero and initial |
| risk_flags | claim_id → claims, revision, rule, evidence, review_status, resolution_review_id? → reviews. Require same-claim review and reason to resolve |
| settlements | claim_id → claims UNIQUE, coverage_id → coverage_balances, review_id → reviews, amount positive, balance_after nonnegative, status fixed to simulated, created_at. Immutable |

One applicant and one policy version each have many claims and balances. Each version owns many chunks. Each claim has many documents, findings, reviews and flags. Each chunk can support many findings. A reviewer writes many reviews. One balance funds many simulations, each claim has zero or one. Match the balance to the claim's applicant and version inside the transaction. Check cited chunk membership against claim policy and run. Scope demo accounts by session and share only the fictional policy. Never expose matching claims through duplicate details.

Add queue index (status, created_at), owner history (applicant_id, created_at), flag index (claim_id, review_status), policy filter, GIN full-text and pgvector cosine index with pinned dimension. Verify filtered search against exact results on the small corpus. Freeze versioned text and rules after indexing. Validate JSONB with typed schemas and keep canonical amounts relational.

## State and concurrency

1. Draft → submitted → extracted → checked → awaiting review. Any uncertainty routes to review or correction. Reviewer can request correction, decline or verify. Changes increment revision, invalidate prior verification and require new screening. Preserve old findings and decisions. Reject stale transitions with 409. Settled and declined are terminal.
2. For automatic simulation or retry, begin one transaction. Lock claim then matching balance FOR UPDATE in consistent order. If settlement exists, return it unchanged. Require all document, review and flag edits to lock the claim too.
3. Re-read latest revision, reviewer evidence, policy, required fields, dates, limits, totals, duplicate checks, unresolved flags and balance. Serialize duplicate checks for shared invoice/hash keys within demo scope when processing concurrent submissions. Block on uncertainty. Apply [cap assumptions](REQUIREMENTS.md).
4. Failed gate records review reason without deduction. Otherwise calculate min(eligible expenses, remaining amount), require positive amount, insert unique settlement, deduct once and set simulated status atomically. Roll back on any failure. On uniqueness conflict reload committed result. Test simultaneous retries and different claims sharing a balance.

## Monitoring schema

monitoring.run_metrics has run_id UUID primary key, occurred_at, model_version, config_version, status, policy_version, retrieval_ms, rerank_ms, generation_ms, total_ms, chunk_count, token_count if returned, schema_failure_count, citation_ids_valid, abstained, review_outcome, gate_result, settlement_outcome and error_code. Allow null for unexecuted stages. Use bounded codes, booleans and nonnegative counts. Index occurred_at and (config_version, occurred_at). Update later outcomes by opaque run ID. No user or claim identifiers, raw errors, documents, amounts, prompts, reasoning, credentials or token values. Optional run_events deferred.

Separate schema owner controls migrations, grants and owner-only pruning beyond proposed 30 days. Revoke public access. App has limited write grants for metrics. Dedicated laptop role gets connection, schema usage and SELECT on explicit sanitized views over TLS only. Deny base tables, application data, writes and object creation. Verify grants with actual denied operations in a disposable test database. Keep offline labels, fixtures and reports outside demo storage.
