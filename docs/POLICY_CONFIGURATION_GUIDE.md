# CareShield v1 publication guide

The owner approved the [77 clauses](policy/CARESHIELD_POLICY_V1.md) and [29 bindings](policy/POLICY_RULE_SPECIFICATION.md). Version 1 covers one synthetic person for calendar 2026. The individual limit is INR 500,000.00. General beds, ICU, same-date transfers and inbound ambulance have their own ceilings. A 24-hour stay uses explicit local instants. Only documented cataract surgery and dialysis admissions can waive duration. The first 30 days require a confirmed accident exception. A related prior condition requires individual review. AI cannot establish relatedness or necessity.

Keep the [simulation rules](BUSINESS_RULES.md) separate. No configuration value can waive reviewer checks, change the inclusive INR 25,000 gates or authorize payment.

## What to inspect

- [A4 policy](../samples/policies/CareShield_Hospitalization_Protect_v1.pdf) has 16 pages and 79,467 bytes. SHA-256 is `4f9bbc7c8fecab5dbc4a049efaf1a37852f30e02cb9e0a7dbc14c6a07fecd1d9`.
- [Page map](../samples/policies/clauses.json) records the SHA-256 fingerprint of the exact bytes and physical, one-based start and end pages. A changed byte invalidates the match. Pages 1–2 are cover and contents. Only body headings establish locations. The generator keeps clauses together so all current spans are single pages. Recheck continuation ranges if layout changes.
- [Configuration](../samples/policies/policy.json) separates relational title, version, valid_from, valid_to and limit_amount from the rules_json child. In a future authorized publication use the parsed date and Decimal attributes for columns and only rules_json.model_dump(mode="json") for JSONB. Additional storage, digest, indexing and verification metadata must come from the publication workflow.

[PolicyFixture](../backend/app/schemas/policy.py) validates exact monetary strings, closed nested fields, operations and identifiers. Load the complete fixture with load_policy to reject repeated JSON keys. A canonical SHA-256 check binds the complete approved combination, including rule inputs, units and missing behavior. This guards against accidental edits. It is not a signature. Do not update the fingerprint to silence failures. Review changes as a new version. Never execute expressions from a fixture. The [steward workflow](POLICY_MANAGEMENT_GUIDE.md) publishes this approved fixture. No claim engine exists.

## Offline commands

From the repository root in PowerShell, use the existing development environment. The first command verifies without rewriting anything. The second regenerates the policy and map. Refresh the sample manifest with the third after an approved regeneration.

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m tools.policy
.\.venv\Scripts\python.exe -m tools.policy --generate
.\.venv\Scripts\python.exe -m tools.claims --generate
Pop-Location
Invoke-Item .\samples\policies\CareShield_Hospitalization_Protect_v1.pdf
```

The layout uses [ReportLab Canvas](https://docs.reportlab.com/reportlab/userguide/ch2_graphics/) with embedded Bitstream Vera subsets. The [font notice](../samples/VERA-LICENSE.txt) accompanies the samples. [PyMuPDF page extraction](https://pymupdf.readthedocs.io/en/latest/page.html) checks source text, clause sequence, bindings, page furniture and schedule. Inspect all pages visually after regeneration. Review [licensing and storage](PDF_STORAGE_GUIDE.md) before any release.
