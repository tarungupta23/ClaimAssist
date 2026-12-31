# Evidence matrix for CareShield Hospitalization Protect v1

Approved for synthetic demonstrations. Read [clauses 14–17](CARESHIELD_POLICY_V1.md), [private storage](../DOCUMENT_STORAGE.md) and the [claim lifecycle](../CLAIM_LIFECYCLE.md) together.

| Stage | claim_form | hospital_bill | discharge_summary | When incomplete |
|---|---|---|---|---|
| Submit current revision | Exactly one | One or more | Zero or one | Keep draft editable if the minimum, selected policy, positive request or ordered treatment dates are missing |
| Finish verification | Exactly one | All distinct final bills, at least one | Exactly one including day-care | Request evidence and hold verification |
| Offline incomplete bundle | May be absent | May be absent | May be absent | Exercise missing-field detection without creating a submitted claim |

Only private, synthetic, text-readable PDF originals of 1–5,000,000 bytes each. Validate actual content and readability before acceptance. No image-only scans, encrypted originals, real identifiers or extra attachment types. Presence at submission does not prove field completeness. A proposed rule can be evaluated independently when its inputs exist. Keep all other findings unknown and block final verification.

## Reading the tables

The heading identifies the source for every row. **R** means required for verification. **C** means required when the stated condition applies, otherwise explicitly inapplicable. **O** means optional. **Ask** means retain unknown, identify the field and request a correction. **Hold** means manual clarification with no assumed value. **Check** requires the assigned reviewer to compare every present value with the original and the listed sources. **Confirm** additionally requires a recorded interpretation. Both apply on every relevant line or interval. Conflicts always block until resolved and checked again.

Use bounded nonblank text, ISO local dates, minute timestamps with +05:30 and exact INR decimal strings (up to 12 integral digits and two fractional digits for stored NUMERIC(14,2) amounts). Reject overflow before persistence. Compare synthetic subject IDs exactly to a trusted owner mapping. Compare hospital names after trimming, collapsing spaces and case folding. Never fuzzy-merge identities. Keep provenance by revision, document, page and field location.

## claim_form

| Field | Type | Need | Validation | Compare with | Missing | Review |
|---|---|---|---|---|---|---|
| Applicant reference | ID | R | Synthetic only | Owner and all patient IDs | Ask | Check |
| Policy code | text | R | CSHP-2026 | Selected policy metadata | Ask | Check |
| Version | integer | R | 1 | Selected version | Ask | Check |
| Hospital name | text | R | One facility | Bills and summary | Ask | Check |
| Admission date | date | R | Within period | Claim start, summary and bills | Ask | Check |
| Discharge date | date | R | Within period, ≥ admission | Claim end, summary and bills | Ask | Check |
| Claimed amount | money | R | Positive, ≤ annual limit | Request and sum of bills | Ask | Check |
| Declaration | boolean | R | Synthetic signed attestation true, includes all bills | Current invoice set | Ask | Confirm |
| Accident | boolean | R | Explicit answer | Summary cause for waiver, investigate contradictions | Ask | Confirm |
| Related pre-existing condition | yes/no/unknown | R | Only confirmed no clears | Summary and clarifications | Hold | Confirm |

## hospital_bill

Repeat header checks on **each** final invoice. Repeat item checks for each service. A missing value in one bill cannot be supplied by another bill's totals.

| Field | Type | Need | Validation | Compare with | Missing | Review |
|---|---|---|---|---|---|---|
| Patient reference | ID | R | Synthetic only | Form, owner, summary | Ask | Check |
| Hospital name | text | R | One facility | Form and summary | Ask | Check |
| Admission date | date | R | Episode start | Summary and form | Ask | Check |
| Discharge date | date | R | ≥ start | Summary and form | Ask | Check |
| Invoice identifier | text | R | Trim, uppercase, retain punctuation and leading zeros | Scoped invoice history and other bills | Ask | Check |
| Invoice date | date | R | ≥ discharge | Summary end and service dates | Ask | Check |
| Final status | boolean | R | Final itemization only | Form completeness declaration | Ask | Check |
| Replaces invoice | ID | C for correction | Link prior revision | Superseded original | Hold | Confirm |
| Item identifier | text | R | Unique within invoice | Repeated services on all bills | Ask | Check |
| Description | text | R | Specific service, split packages | Summary and category | Ask | Confirm |
| Expense category | enum | R | Supported benefit or exclusion, unknown holds | Description and summary | Hold | Confirm |
| Service date | date | R | Check episode window | Summary intervals and other bills | Ask | Check |
| Quantity | integer | R | Positive, bed unit exactly one | Occupancy or item detail | Ask | Check |
| Unit price | money | R | Positive | Quantity and printed line | Ask | Check |
| Discount | money | R | Zero through gross inclusive | Line and invoice | Ask | Check |
| Tax | money | R | Nonnegative | Line and invoice | Ask | Check |
| Line total | money | R | Quantity × price − discount + tax | Printed net and final sum | Ask | Check |
| Final amount | money | R | Nonnegative exact line sum | All invoices together against request and form | Ask | Check |
| Journey ID, direction, destination | ID, enum, text | C for transport | Separate components, inbound hospital ambulance on admission date for benefit | Facility and dates on summary and form | Hold | Confirm |
| Prescription or administration reference | ID | C for medicines | Documented inpatient supply and use | Supporting bill detail or summary | Hold | Confirm |
| Order or test reference and performance | ID, boolean | C for diagnostics | Performed during stay | Bill detail or summary | Hold | Confirm |
| Procedure and purpose | text | C for procedures | Explicit service, cosmetic purpose requires express evidence | Summary treatment and day-care indication | Hold | Confirm |

## discharge_summary

| Field | Type | Need | Validation | Compare with | Missing | Review |
|---|---|---|---|---|---|---|
| Patient reference | ID | R | Synthetic only | Owner, form and bills | Ask | Check |
| Hospital name | text | R | Single hospital | Form, bills and journey | Ask | Check |
| Discharge reference | ID | R | Identifies episode | Prior revisions and episode details | Ask | Check |
| Admission status | enum | R | Formal admission or confirmed outpatient | Form and bill context | Hold | Confirm |
| Admission timestamp | instant | R | Date, minute and explicit offset in field or source | Start date on claim, form and bills | Ask | Check |
| Discharge timestamp | instant | R | Strictly later at same precision | End date on claim, form and bills | Ask | Check |
| Treatment category and performed description | enum, text | R | Ordinary, cataract surgery, dialysis session or unresolved | Bill procedure and purpose | Hold | Confirm |
| Bed type, start and end | enum, instant, instant | C per bed interval | General or ICU, positive, within stay, no overlap | Each charged day across bills | Hold | Confirm |
| Accidental injury statement | text | C for waiver | Explicit relationship to admission | Form declaration | Hold | Confirm |
| Supporting service references | ID list | C when bill alone lacks detail | Link prescription, administration or performed diagnostics | Corresponding invoice lines | Ask | Check |
| Additional context | text | O | Synthetic factual notes only | Investigate any conflicting facts | Leave absent | Check |

## Reconciliation across originals

Identify repeats by digest, normalized invoice ID and item evidence. Compare item IDs within an invoice and compare service date, description, category, quantity, price, adjustments and service reference across invoices. A match prompts inspection, even when totals agree. Two distinct components may share a journey reference. Require independent support before including both. Apply daily and episode limits once across all bills. Reconcile exact totals before deductions. Preserve superseded copies outside current arithmetic.

A confirmed outpatient visit may be detected from partial evidence. Record the eligibility finding and any missing evidence separately. Never fabricate admission timestamps to complete such a bundle. Corrections to originals require a new revision and fresh checks. Restrict review to the assigned reviewer and authorized scope. No applicant or generated field can self-certify.
