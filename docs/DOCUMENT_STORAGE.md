# Private synthetic document storage

[Metadata tables](CLAIM_MODELS_GUIDE.md) were verified on migration-test and applied to development. The [local adapter and validator](PDF_STORAGE_GUIDE.md) are implemented offline. Endpoint integration remains future work. Claims and documents share a composite scope key. New revisions keep prior metadata intact. Match digests and normalized invoices only within the trusted cohort. Repeated values are review signals and must never disclose another applicant’s record. The existing New Claim page remains disabled. Synthetic, text-readable PDFs for one fictional product only. No real records, OCR pipeline, public document directory or upload implementation.

## Approved hospitalization evidence

For health insurers and TPAs, the [matrix](policy/DOCUMENT_REQUIREMENTS.md) requires one claim_form and one or more hospital_bill originals at submission, plus one discharge_summary by final verification. Require all current bills and apply the existing file limit individually. Preserve incomplete bundles for correction. The owner approved these requirements.

## Storage boundary

Use a small replaceable storage adapter. In development select a private, access-restricted, Git-ignored location outside app/static and templates. Later use a private cloud bucket with public listing and anonymous access disabled, encryption at rest, TLS and a narrowly scoped service identity. The browser never receives storage credentials, object keys, local paths or permanent public URLs. Keep policy and claim objects in separate namespaces.

The server assigns a random UUID storage key for each accepted original. Construct object locations from trusted configuration and this key only. Discard client filenames after validation. Never concatenate a filename into a path or use it as a download header. Keep size, digest, type, claim and revision or policy version in the [relational metadata](DATABASE_DESIGN.md). Original bytes stay private.

## Proposed ingestion and cleanup

1. Require active authentication, CSRF, role, owner, scope, editable state, policy and expected revision before accepting content. Recheck before final publication. Policy upload is limited to authorized reviewers. Use total request, file-count, rate and processing budgets.
2. The file limit is **5,000,000 bytes per file**, inclusive. Enforce while streaming even without Content-Length. Stop oversized files with 413. Restrict to PDF extension and type, check signature and parse the PDF. Neither filename, MIME nor magic bytes alone establish safety. Reject path tricks, malformed, encrypted, unreadable, image-only or active-content files and embedded attachments. Limit pages, decompressed resources and parsing time. Return a safe correction message. See [OWASP file upload guidance](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html).
3. Stream into private temporary storage, calculating SHA-256 over exact bytes. Treat text as untrusted data, including instructions aimed at a model. Never render it as HTML. Use bounded extraction and send only necessary synthetic text to future providers. Log no names, raw text, hashes or parser exceptions.
4. Validate outside long database locks. Write the private object with a create-only key, then reauthorize and commit metadata under the [duplicate and claim locks](BUSINESS_RULES.md). An object without committed metadata is never downloadable. Compare within scope, flag potential matches neutrally and keep separate per-owner copies. No global deduplication oracle.
5. Remove temporary files in a finally path on success, rejection, timeout or cancellation. If the metadata transaction definitely rolls back, delete the new unreferenced object. On an ambiguous commit verify the key against committed metadata before cleanup. Reconcile stale orphans after a grace period. A missing original blocks verification and simulation.

## Authorized reads and retention

Use an authenticated GET under /api/v1/claims/{id}/documents/{document_id}. Select by claim and document together with active owner or assigned reviewer checks. Authorize past revisions explicitly. Bind policy downloads separately to a permitted immutable version. Admin status alone grants no access. Deny hidden records consistently. Stream as application/pdf attachment with a server-generated filename, no-store and nosniff. Record a safe access event. Never serve uploads via the public static mount.

Keep the smallest synthetic set needed for review and reproducibility. Proposed default is to retain development originals through authorized case reset and expire recruiter copies with their isolated demo. Revoke access first, then perform owner-controlled cleanup of private objects, metadata, backups and obsolete versions under the approved retention plan. Never purge referenced evidence during an active review. Confirm storage provider, backup expiry, demo lifetime and final retention period before enabling uploads.

Test exactly at the byte limit and one byte over, malformed content, duplicate bytes, reused invoice ids, traversal names, stale revision, wrong owner, another cohort, authorization changes during processing, storage failures and orphan recovery. No real PDF is needed for these tests.
