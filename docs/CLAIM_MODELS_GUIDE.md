# Policy, claim and document models

Phase 3.10A adds metadata for one fictional product. There is no policy content, claim submission or document ingestion in this change. The reviewed [migration](../backend/alembic/versions/ae636941ade2_create_policy_claim_and_document_tables.py) was rehearsed on migration-test and applied to development at ae636941ade2 in Phase 3.10B. All three new tables were empty after the upgrade.

## Read the relationships

```mermaid
erDiagram
    users o|--o{ policies : verifies
    users ||--o{ claims : applicant
    users o|--o{ claims : reviewer
    policies ||--o{ claims : version
    claims ||--o{ claim_documents : evidence
```

A foreign key points to a row that must exist. A composite key checks two values together. For instance, (scope_id, reviewer_id) must match the **same** user row's (scope_id, id). An unassigned reviewer is allowed. The applicant and reviewer cannot be the same person. Document (scope_id, claim_id) similarly references claims(scope_id, id). The extra unique pair on claims enables that reference even though id alone is already unique.

All new relationships are view-only in the ORM. Set the foreign key fields explicitly after authorization. This prevents two relationships from overwriting the shared scope. PostgreSQL restricts deletion and key changes on referenced parents. The database does not grant permission to see a row just because its ID exists. Future handlers must filter by trusted scope and owner or current assignment, verify active roles and deny self-review.

## Column reference

Each table has **id UUID** as its primary key with a Python UUID4 default and **created_at TIMESTAMPTZ** defaulting to now(). A question mark means nullable. Other fields are required. Times are timezone-aware UTC instants. PostgreSQL dates are inclusive calendar days. Python supplies a separate UUID4 for each storage_key. Direct SQL writers must supply these UUID values themselves.

### [Policy](../backend/app/models/policy.py)

| Column | PostgreSQL type | Meaning or restriction |
|---|---|---|
| version | INTEGER | Unique positive version of the single product |
| title | TEXT | Contains a non-whitespace character |
| valid_from, valid_to | DATE | End on or after start |
| limit_amount | NUMERIC(14,2) | Positive finite INR amount |
| rules_json | JSONB | JSON object, with future validation of allowed keys and values |
| storage_key | UUID | Unique private policy object reference |
| source_hash | BYTEA | Exactly 32 SHA-256 bytes |
| size_bytes | INTEGER | 1 through 5,000,000 |
| index_status | TEXT | Defaults to pending. Also indexing, ready, failed or retired |
| verified_by | UUID? | References users.id and pairs with verified_at |
| verified_at | TIMESTAMPTZ? | Verification instant |
| embedding_model | TEXT? | Nonblank if present. Paired with dimension |
| dimension | INTEGER? | Positive when present |
| updated_at | TIMESTAMPTZ | Default now(), ORM on-update now() |

Ready requires both pairs. Verification metadata alone cannot establish the verifier's authority. A future controlled policy steward service must validate the source, rules, dates, approval and actual embedding length. Share only approved, read-only versions across cohorts. Freeze published data, issue a new version for corrections and retire old versions from selection without changing historical claim references. No database trigger freezes these fields today. Future chunks and balances reference the exact policy ID. No vector dimension or insurance clause is selected here.

### [Claim](../backend/app/models/claim.py)

| Column | PostgreSQL type | Meaning or restriction |
|---|---|---|
| scope_id | UUID | Trusted cohort |
| applicant_id | UUID | Scoped owner |
| reviewer_id | UUID? | Scoped assignee |
| policy_id | UUID | Exact policies.id |
| status | TEXT | Defaults to draft. See [eight states](CLAIM_LIFECYCLE.md) |
| revision | INTEGER | Positive, default 1 |
| requested_amount | NUMERIC(14,2)? | Positive and finite when present |
| treatment_start, treatment_end | DATE? | Both absent or both present and ordered |
| submitted_at | TIMESTAMPTZ? | Submission instant |
| reason_code | TEXT? | Controlled workflow reason |
| updated_at | TIMESTAMPTZ | Default now(), ORM on-update now() |

A draft can be incomplete. Every other state requires an amount, both treatment dates and a submission instant. Verified, settled and declined require a reviewer. The database checks the current row. A future service must check the prior state, actor, policy eligibility and evidence under lock before allowing any transition. Preserve the original applicant and policy. Prevent reassignment to a claim's owner and handle open assignments before changing account roles.

Use Python Decimal to avoid binary floating-point rounding. NUMERIC(14,2) stores twelve whole digits and two paise digits. The positive lower bound and strict upper bound below PostgreSQL numeric infinity exclude negative amounts, zero, infinities and NaN. Future request validation must reject fractional paise before PostgreSQL rounds them. The settlement cap is a later business gate, not a restriction on recording requests.

### [ClaimDocument](../backend/app/models/claim_document.py)

| Column | PostgreSQL type | Meaning or restriction |
|---|---|---|
| scope_id, claim_id | UUID | Composite parent reference |
| revision | INTEGER | Positive submission revision |
| kind | TEXT | claim_form, hospital_bill or discharge_summary |
| storage_key | UUID | Unique private claim object reference |
| sha256 | BYTEA | Exactly 32 fingerprint bytes |
| size_bytes | INTEGER | 1 through 5,000,000 |
| invoice_normalized | TEXT? | Nonblank lookup value when present |

Multiple bills, including matching fingerprints or invoice IDs, can belong to one revision. A fingerprint helps identify repeated bytes. A storage key independently locates one private object. Potential matches prompt neutral review. Never disclose another applicant's information. Keep policy and claim storage namespaces separate.

A correction advances the claim revision and adds a complete new document set. Documents do not reference the mutable current revision as a foreign key. That would invalidate historical rows on correction. The future submission transaction must lock the claim and enforce revision equality for new writes. Future extraction snapshots retain the exact input IDs and revision. No account audit code or payload was repurposed. Add claim-specific audit references and events before implementing business changes.

## Why these indexes exist

- Policies use (index_status, version) and verified_by. Unique version and storage keys have their own indexes.
- Claim history uses (scope_id, applicant_id, created_at). The reviewer queue uses (scope_id, reviewer_id, status, created_at). Scoped status queries use (scope_id, status, created_at). A separate policy_id index supports version lookups.
- Documents use (scope_id, claim_id, revision, kind), (scope_id, sha256) and (scope_id, invoice_normalized) for non-null invoices. The last two are deliberately nonunique.

## Incremental migration

Alembic changes the schema one parent-linked step at a time. The new revision adds policies before claims and claims before documents because children depend on parents. Only its reverse order is used for the disposable empty rehearsal. It never removes account tables. See [migration review](MIGRATIONS_GUIDE.md), [offline tests](../backend/tests/test_claim_models.py) and [isolated PostgreSQL tests](../backend/tests/test_claim_live.py). The separate populated development upgrade compared every existing account, session and audit row before and after migration. See the [development procedure](MIGRATIONS_GUIDE.md).
