# Private PDF storage and validation

The [service](../backend/app/services/storage/local.py) is called only through authorized [intake handlers](CLAIM_SUBMISSION_GUIDE.md). Use only a trusted, dedicated local uploads directory under a service-controlled parent outside public assets. Never use user input to choose this root. The adapter restricts its claimassist-private child to the Windows account via icacls or mode 0700 on POSIX. Use a fresh NTFS directory with no extra explicit grants. Inspect ACLs before use. Reject network roots, traversal, links and Windows reparse points. These checks assume no hostile local writer can race directory operations. Do not use shared writable parents.

## Lifecycle

1. The intake service authorizes the active owner or assigned reviewer, cohort, policy, revision and action before using storage. Never let a client supply a Stored object. A UUID identifies bytes and grants no permission.
2. LocalStorage.save accepts only the policy or claim enum. The original name must be a simple ASCII basename with a single .pdf suffix and application/pdf MIME type. It never becomes a path. Stream up to 64 KiB per read into private validation space. Reject empty data or more than 5,000,000 bytes. Hash original bytes with SHA-256 for integrity. Equal bytes retain independent UUIDs. Scope duplicate screening separately.
3. Require PDF signature and end marker. The parser reopens bytes in a separate interpreter with a 10-second timeout and 384 MiB process memory budget. Reject repairs, encryption, common active content, attachments, annotations, links, over 32 pages, over 3,000 cross-reference slots, over 200,000 extracted characters or fewer than 20 alphanumeric characters on any page. Text presence does not prove legibility or synthetic origin. Scans need a text-readable replacement. No OCR.
4. Publish by create-only hard link in the selected namespace on the same volume. Cleanup removes the temporary name. Read checks size and digest. The future database stores metadata and authorization context only. Use discard_uncommitted only after a definite rollback. For ambiguous commits, interrupted processes or cleanup failures reconcile against committed references before removing anything. See [storage workflow](DOCUMENT_STORAGE.md).
5. Downloads follow the authenticated attachment design. Do not mount private directories or expose paths, raw parser diagnostics, hashes or document text. The isolated child limits resource use but is not a hardened security sandbox. Before public exposure add malware screening, restricted worker identity, network and filesystem isolation, request and concurrency budgets, security patch review and orphan reconciliation.

## Dependencies and licensing

Runtime uses PyMuPDF 1.28.2 and existing Pydantic 2.14.4. Development adds ReportLab 5.2.0, Pillow 13.0.0 and charset-normalizer 3.5.3. Use the pinned requirements files. The [Artifex licensing terms](https://artifex.com/licensing/) describe AGPLv3 and commercial options. Before distribution, public hosting or commercial use review the entire application, network source obligations and license notices. Obtain commercial terms if AGPL obligations cannot be met. Running the parser as a child does not establish an exemption. [ReportLab](https://pypi.org/project/reportlab/) uses a BSD license. Retain applicable notices and check bundled font and transitive terms. No commercial clearance is claimed.

From the project root in a normal Windows account with permission to restrict fresh test directories, run the offline suite. No live flag is required or permitted for these checks.

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q tests
Pop-Location
```
