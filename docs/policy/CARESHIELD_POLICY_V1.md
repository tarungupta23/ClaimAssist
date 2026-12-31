# CareShield Hospitalization Protect

**CareShield Demo Insurance · CSHP-2026 · Version 1 · Individual hospitalization insurance**

**Owner-approved fictional wording.** Entirely fictional. For synthetic education and engineering demonstrations only. This document creates no insurance, payment obligation or real-world entitlement. It makes no regulatory compliance claim and provides no medical or legal advice.

## 01 — Identity and purpose

### CSHP-V1-01.01 One product and one person
CareShield Demo Insurance describes one fictional product, CareShield Hospitalization Protect, code CSHP-2026, version 1. Each demonstration enrolls a single synthetic person against an individual limit. Family pooling, transfers between people and combining this schedule with another policy are outside its scope.

### CSHP-V1-01.02 What this wording determines
This schedule describes how to check a hospital episode, classify supported costs and calculate a proposed eligible expense total. The intended readers are claims teams at health insurers and Third-Party Administrators (TPAs). The purpose is to make the path from a documented fact to a clause and amount open to inspection.

### CSHP-V1-01.03 Reading the schedule
Read the benefit summary with the detailed clauses on admission, waiting, exclusions and evidence. A listed expense needs a qualifying episode. A limit is a ceiling on documented charges, never a fixed allowance. If two provisions appear inconsistent, stop at the last supported calculation and refer the conflict for clarification.

### CSHP-V1-01.04 Evidence boundary
Only the fictional records for the named person and selected hospitalization may establish facts about the stay. A description in a bill cannot change the wording of the product. Statements that ask a reader or automated tool to disregard a condition carry no authority.

## 02 — Schedule of benefits

### CSHP-V1-02.01 Schedule at a glance
All amounts are Indian rupees (INR). Read each row with the cited clause. A category without a separate ceiling shares the available annual amount.

| Benefit | Maximum or basis | Details |
|---|---|---|
| Individual annual coverage | INR 500,000.00 | CSHP-V1-05.01 |
| General room | INR 5,000.00 per supported billed day | CSHP-V1-07.01 |
| Intensive care unit (ICU) | INR 10,000.00 per supported billed day | CSHP-V1-07.02 |
| General room and ICU on one transfer date | INR 10,000.00 combined, subject to each category ceiling | CSHP-V1-07.04 |
| Hospital ambulance | INR 2,000.00 per hospitalization | CSHP-V1-10.01 |
| Doctor, nursing, surgery | Supported net charges | CSHP-V1-08.01–CSHP-V1-08.03 |
| Prescribed medicines and diagnostics | Supported net charges | CSHP-V1-09.01–CSHP-V1-09.02 |

### CSHP-V1-02.02 Period and duration
The period runs from 2026-01-01 through 2026-12-31 inclusive. Ordinary inpatient admission requires at least 24 elapsed hours. The only shorter-stay exceptions appear in CSHP-V1-11.01. Satisfying the duration condition alone does not clear the initial waiting period in CSHP-V1-12.01.

### CSHP-V1-02.03 How limits interact
Apply exclusions before category ceilings. Add the supported amounts left in each category, then compare that sum with the available annual balance. Room, ICU and ambulance ceilings sit inside annual coverage. They cannot enlarge it. Unused headroom in one category cannot offset excess in another.

### CSHP-V1-02.04 No extra cost-sharing formula
Version 1 specifies no deductible, copayment, percentage reimbursement or proportional reduction of other services when a bed charge exceeds its limit. Keep the exact line and category adjustments so a reviewer can reproduce the difference between requested and eligible amounts.

## 03 — Definitions

### CSHP-V1-03.01 Covered person and reference
The covered person is the synthetic individual linked to the selected version in the controlled demonstration. The patient reference identifies that same person across the form, invoices and summary. A similar spelling or a matching display name alone cannot establish that two records concern the same person.

### CSHP-V1-03.02 Hospitalization and episode
One episode begins with formal admission by one hospital and ends at its recorded discharge. A bed transfer within that hospital continues the same episode. A discharge followed by a fresh admission starts a different episode. Refer transfers between institutions for review rather than joining their durations or allowances.

### CSHP-V1-03.03 Inpatient, day-care and outpatient
An inpatient record documents formal admission and discharge. Day-care here means a formally admitted short episode in a named category under CSHP-V1-11.01. Standalone outpatient care means a visit without formal admission. A long visit or an overnight observation label alone cannot establish inpatient status.

### CSHP-V1-03.04 Time and service date
Use the hospital's recorded local time at the fixed demonstration offset UTC+05:30. A service date is a local calendar date attached to a billed item. An elapsed hour consists of 60 consecutive minutes. A billed bed day is a documented unit assigned to one service date under CSHP-V1-07.03. These measures serve different purposes.

### CSHP-V1-03.05 Gross, net and eligible expense
Gross cost is quantity multiplied by the unit price before tax and discount. Net cost is gross less the stated discount plus the stated tax on the line. Eligible expense is the portion supported after episode checks, exclusions and category ceilings, before comparison with the remaining annual balance.

### CSHP-V1-03.06 Unknown and conflicting facts
An unknown fact lacks sufficient readable evidence. A conflict exists when two documented values that should agree differ. Neither outcome proves an exclusion. Record which fact needs clarification and which source would resolve it. Never fill a missing amount, time or declaration with a convenient default.

## 04 — Eligibility and validity

### CSHP-V1-04.01 Person and version
Confirm the person, hospital and episode against all submitted sources. The form must identify CSHP-2026 version 1 and agree with the selected coverage record. The authorized reviewer confirms the person's association with that version. An unresolved identity or policy mismatch holds the claim for review.

### CSHP-V1-04.02 Inclusive dates
Both local admission and discharge dates must fall from 2026-01-01 through 2026-12-31 inclusive. Compare the dates of the actual episode, not the date a bill was printed, a claim was entered or a reviewer opened it. A valid discharge on the last day remains within the date range.

### CSHP-V1-04.03 Stays crossing a boundary
A stay beginning before the first covered date or ending after the last does not satisfy this version's whole-stay condition. Do not split the invoice at midnight, prorate the stay or silently move it to another version. Refer it as an eligibility issue. Unclear dates require evidence before any conclusion.

### CSHP-V1-04.04 Dates on individual charges
For inpatient services, require a service date within the verified admission and discharge dates inclusive. A later invoice issue date can be consistent with an earlier service date. A service outside the episode, an impossible chronology or two incompatible accounts of the episode requires clarification before including the line.

## 05 — Annual coverage and balance

### CSHP-V1-05.01 Annual amount
The starting amount for the covered person is INR 500,000.00 for the stated policy period. It applies once across that person's episodes under this version. A new claim, invoice, correction or change of reviewer does not replenish the amount. No carry-forward, reinstatement or bonus is specified.

### CSHP-V1-05.02 Remaining amount
The remaining amount equals the starting amount less prior completed simulated deductions for this person and version. Pending reviews and estimates have no effect. Use the trusted balance record and check consistency against its history. A missing, negative or above-limit balance requires reconciliation. Never recreate a missing balance from the schedule during a claim.

### CSHP-V1-05.03 Exhaustion and shortfall
If supported expenses exceed the remaining amount, show both amounts and the shortfall separately. The annual maximum still bounds the amount available. A zero balance means no coverage is available for a further deduction. Neither a shortfall nor exhaustion changes the classification of an otherwise eligible line.

### CSHP-V1-05.04 Competing claims
Two estimates may refer to the same opening balance. Neither estimate reserves it. Recheck the available amount at final processing. Do not rely on an earlier displayed balance to complete a later case. Keep an independent record of the amount used and the remaining amount after each completed simulation.

## 06 — Hospitalization eligibility

### CSHP-V1-06.01 Authoritative episode times
Use the discharge summary's admission and discharge timestamps, including local dates and hours and minutes. Require the explicit demonstration offset or a source statement that unambiguously supplies it for both times. Confirm dates against the signed form, bill episode references and submitted treatment dates. Never substitute invoice times, midnight or upload times.

### CSHP-V1-06.02 Duration boundary
Subtract the admission instant from the discharge instant in whole minutes at the documented precision. Discharge must follow admission. A duration of 1,440 minutes qualifies under the ordinary duration rule. A duration of 1,439 minutes does not. Do not round up. Unsupported precision, missing offsets or unresolvable time differences require review.

### CSHP-V1-06.03 Calendar changes
Crossing a midnight says nothing conclusive about elapsed hours. Admission at 23:00 and discharge at 01:00 the following day span two calendar dates but only 120 minutes. A bill showing two bed units cannot substitute for measured duration. Require times even when the stay appears long from dates alone.

### CSHP-V1-06.04 Short episodes
For a documented stay shorter than 24 hours, check CSHP-V1-11.01 and CSHP-V1-11.02 before reaching a conclusion. A confirmed ordinary short admission fails the duration condition. A missing or uncertain treatment category must be clarified. Time spent in separate visits cannot be added together to reach the threshold.

## 07 — General room and intensive care

### CSHP-V1-07.01 General room
For one documented general-room day, include the lesser of the net room charge and INR 5,000.00. Group all general-room charges for the same service date across the episode's invoices. The rate applies to the bed charge only. It does not reduce separately supported nursing, consultation or other service amounts.

### CSHP-V1-07.02 Intensive care
For one documented ICU day, include the lesser of the net ICU bed charge and INR 10,000.00. Require the bill to identify the bed category and the summary to support the ICU interval. A generic monitoring fee, procedure room or high-priced general bed is insufficient evidence of ICU accommodation.

### CSHP-V1-07.03 Billed units
Count one whole unit per bed category per supported local service date with actual positive occupancy. A stay ending exactly at midnight has no occupancy on that final date. Do not infer units by dividing elapsed hours or counting calendar boundaries. Require an itemized date and charge for each day. Seek an itemized breakdown for a multi-day lump sum, fractional unit or unexplained second unit of the same category on the same date.

### CSHP-V1-07.04 Transfer on the same date
Where the summary confirms distinct, non-overlapping general and ICU intervals on one date, first cap each bed category separately. Cap their combined result at INR 10,000.00 for that date. Show the additional reduction at the date level. Adjacent intervals sharing a transfer instant are allowed. Overlap or an undocumented transfer requires review.

### CSHP-V1-07.05 Transfers on different dates
Apply the daily rules independently to each date. Add the supported daily results. Unused room allowance on one day does not increase the next day's allowance. If a second invoice repeats a unit from a prior invoice, resolve its identity under CSHP-V1-17.02 before adding it to the episode.

## 08 — Professional and surgical expenses

### CSHP-V1-08.01 Doctor consultations
Include the documented net cost of a hospital doctor's consultation delivered during the qualifying admission. Require an identifiable service, date and charge. A clinic visit after discharge has no inpatient consultation benefit. Refer a line combining inpatient and outpatient consultations for separation.

### CSHP-V1-08.02 Nursing services
Include separately itemized nursing care during the admitted episode. Check whether a room or surgical package already includes that same service. Where the scope of a package cannot be established, obtain an itemized clarification. Do not treat family accommodation or attendant meals as nursing.

### CSHP-V1-08.03 Surgery
Include documented inpatient surgical charges, including clearly identified theatre and surgeon components, once. A qualifying day-care procedure may use the same category. Review any overlapping package and component charges. A procedure described only by an unfamiliar code remains unclassified until the reviewer can establish its meaning from the records.

### CSHP-V1-08.04 Mixed packages
A package spanning categories with different limits or exclusions requires an evidenced breakdown of amounts, quantities, tax and discount. Do not divide a package according to estimated percentages. Where a single qualifying service has one supported price, use that price once and retain any item detail as supporting evidence.

## 09 — Medicines and diagnostics

### CSHP-V1-09.01 Prescribed inpatient medicines
Include prescribed medicines documented as supplied for use during the qualifying episode. Require a hospital bill line and matching prescription or administration reference within the bill or summary. An unreadable medicine name or absent prescription link requires clarification. Do not infer the indication from the product name.

### CSHP-V1-09.02 Diagnostic services
Include documented hospital diagnostic services performed during the episode. Require a stated service date and matching test or order reference supported by the bill or summary. A test described only as a possible future order does not establish that it occurred. Seek evidence of performance before calculating eligibility.

### CSHP-V1-09.03 Timing and allocation
A take-home supply for use after discharge and a standalone pre-admission test fall outside the inpatient benefit. Where an invoice combines use during the stay and later use, require a supported split before applying this rule. The date a pharmacy printed the receipt cannot establish when the medicines were used.

## 10 — Ambulance transport

### CSHP-V1-10.01 Episode ceiling
Include documented hospital ambulance transport to the admitting hospital on the admission date. Add all supported net inbound ambulance charges for that episode across invoices, then take the lesser of the sum and INR 2,000.00. Apply the limit once per hospitalization, even if the invoice divides the fare into several components.

### CSHP-V1-10.02 Journey evidence
Require the hospital bill to distinguish the inbound journey, its date, destination and charge components. Verify the destination against the hospital named on the form and summary. Treat repeated fare references as a possible repeat until checked. A generic transport line without a journey description remains unresolved.

### CSHP-V1-10.03 Other journeys
A private taxi, visitor transport or a documented return journey after discharge does not qualify under this benefit. If an invoice combines the inbound fare and an unsupported journey, request a breakdown. A missing transport line on a complete itemized bill creates no separate allowance.

## 11 — Day-care treatment exceptions

### CSHP-V1-11.01 Closed list
Two short formal admissions may meet the duration condition. These are cataract surgery and a dialysis session. Require the discharge summary to identify the performed treatment, admission and discharge, and the corresponding hospital bill to support it. Booking a procedure, attending a consultation or obtaining tests before a planned intervention does not establish performance.

### CSHP-V1-11.02 Confirmation and scope
An authorized reviewer must confirm the named category against the procedure description and bill. A broad description such as eye care cannot be mapped by similarity alone. For billing, classify the cataract procedure under surgery and the dialysis procedure as a separate dialysis service at supported net cost. A documented inpatient dialysis service during an ordinary qualifying stay has the same expense basis.

### CSHP-V1-11.03 What the exception changes
Only the minimum duration is waived. Time must still run forward and both instants must be documented. Apply the validity, waiting, exclusion, evidence and financial conditions without change. Do not combine separate sessions into one admission or grant a separate lump sum for appearing on this list.

## 12 — Waiting periods

### CSHP-V1-12.01 First thirty days
For this single fixed-period demonstration each covered person starts on 2026-01-01. Count that date as day one. The initial wait covers admissions from 2026-01-01 through 2026-01-30 inclusive. The first ordinary qualifying admission date is 2026-01-31. Use the date of admission even when discharge occurs after the wait ends. Do not count from account creation or submission.

### CSHP-V1-12.02 Accidental injury during the wait
The only exception to the initial wait is a documented admission for accidental injury. Require an affirmative declaration on the form, a consistent explicit statement in the summary and authorized reviewer confirmation of the connection. A reported accident without that support requires clarification. A confirmed non-accidental admission during the wait fails this condition. The exception cannot extend the coverage dates or waive the duration requirement.

### CSHP-V1-12.03 Pre-existing conditions
Ask whether the episode relates to a condition known before the start of this version. A positive declaration goes to individual review. An absent, uncertain or conflicting declaration requires clarification. Version 1 sets no numerical second wait or automatic exclusion for such conditions. A reviewer may record a supported negative clarification. A confirmed related case remains outside automatic handling and requires individual human review. AI cannot independently determine medical relatedness or necessity. Do not infer onset from a diagnosis or medicine.

## 13 — Exclusions

### CSHP-V1-13.01 Standalone outpatient care
Exclude services documented as a standalone outpatient visit. An outpatient-only case lacks a qualifying hospitalization. Where an invoice also includes an unrelated outpatient visit, separate and exclude that visit while assessing supported inpatient charges. A missing admission record by itself does not prove outpatient care.

### CSHP-V1-13.02 Registration
Exclude a separately identified administrative registration charge even when collected at admission. A line labelled only as a hospital fee needs clarification. Do not assume the entire amount of a combined clinical and registration fee is administrative.

### CSHP-V1-13.03 Personal comfort
Exclude separately identified television rental, visitor meals and attendant accommodation. These form the demonstration's closed personal comfort list. A patient service or unspecified miscellaneous charge must be classified on its own evidence. Seek an itemized split for bundled items.

### CSHP-V1-13.04 Purely cosmetic treatment
Exclude a charge only where the records explicitly describe its purpose as solely cosmetic and the reviewer confirms that description. A procedure name or the department performing it cannot establish purpose. Refer mixed purposes or uncertain descriptions for clarification without making a medical necessity judgment.

### CSHP-V1-13.05 Other limits of scope
Exclude confirmed services outside the episode under CSHP-V1-04.04 and CSHP-V1-09.03 and transport outside CSHP-V1-10.01 under CSHP-V1-10.03. The inbound ambulance on the admission date is expressly allowed before admission time. Assign one supported exclusion reason per amount. Where several apply, use the most specific evidenced reason, record any others as notes and deduct only once.

### CSHP-V1-13.06 Unclassified items
An unfamiliar description stays unresolved. Ask for the nature, date, amount and supporting reference of the service. Do not invent an exclusion for unlisted items or treat the absence of an exclusion as proof of coverage. An excluded item or an expired period alone is no indication of misconduct.

## 14 — Required claim documents

### CSHP-V1-14.01 Claim form
Provide one current signed synthetic claim form naming the person, policy code and version, hospital, dates of admission and discharge and requested INR amount. Include a declaration confirming the contents, the accident indication and the pre-existing condition response. A signature here is a synthetic attestation, never a real signature or identity document.

### CSHP-V1-14.02 Final itemized bills
Provide at least one final itemized hospital invoice. Identify the patient, hospital, episode, invoice number and issue date. Show each service, category, date, quantity, price, discount, tax and net line amount. State the invoice total. An estimate, deposit receipt or consolidated cover sheet may not replace the itemization or be added as a second expense.

### CSHP-V1-14.03 Discharge summary
One current summary is required to finish verification for every hospitalization including day-care. Identify the patient, hospital, discharge reference, admission status, times under CSHP-V1-06.01 and treatment performed. Include applicable bed movements, accident facts and supporting service references. Missing times require a clarified summary even if both dates appear elsewhere.

### CSHP-V1-14.04 Completeness
The form and one itemized bill are the minimum evidence for initial submission. A missing summary or further invoice leaves the assessment incomplete. Request the missing material before reaching a final amount. Include supporting details within these three record types. No fourth type of evidence is assumed.

## 15 — Submission requirements

### CSHP-V1-15.01 One episode per request
Group all final bills for one episode under one request. Confirm the applicant has identified the complete set. Match every bill to the same patient, hospital and admission and discharge dates. Require distinct invoice identifiers. An item appearing again on a consolidated total must be reconciled before counting either copy.

### CSHP-V1-15.02 Date and amount
Use the actual admission and discharge dates, allowing the same local date for a valid short episode. A final invoice may be issued on or after discharge. Resolve an earlier issue date before relying on that invoice. Request a positive amount no higher than the annual limit. This demonstration defines no filing deadline or grace period extending treatment dates.

### CSHP-V1-15.03 Revised records
Identify the earlier record and what changed. A corrected invoice replaces the referenced copy for calculation. A supplementary invoice must identify separate services. Keep prior evidence distinguishable from current evidence and repeat all affected comparisons. Do not allow a corrected copy to create a new benefit for an already counted service.

## 16 — Expense verification

### CSHP-V1-16.01 Quantities and prices
Use positive whole service units and a positive unit price in INR. Bed units additionally follow CSHP-V1-07.03. Require finite amounts with at most two decimal places and use two places for display. Negative credits, fractional units, mixed currencies and amounts requiring finer precision need a clarified invoice. Do not convert currencies or infer a missing quantity of one.

### CSHP-V1-16.02 Tax and discount
For each line multiply quantity by unit price. Subtract the separately stated nonnegative discount, which cannot exceed gross, then add the stated nonnegative tax amount. Both amounts must be explicit even when zero. Use documented amounts without inferring tax rates. Require a corrected itemization for invoice-wide adjustments lacking a line allocation. Apply exclusions and limits to the resulting net amounts.

### CSHP-V1-16.03 Exact reconciliation
Compare each calculated net to its printed line total, then add the verified lines of each bill and match its printed final amount. The tolerance is zero paise. No rounding adjustment is presumed. A one-paisa difference, a rounded invoice total or a nonzero unexplained adjustment requires clarification.

### CSHP-V1-16.04 Request comparison
Add all distinct current invoice totals, including excluded charges. Compare that sum to the form and the submitted request. Require agreement before final verification. A lower request, an omitted bill or a higher request requires reconciliation and corrected evidence. A later reduction for a stated benefit limit or exclusion is a different comparison under CSHP-V1-18.03.

## 17 — Discrepancies and missing information

### CSHP-V1-17.01 Evidence request
Identify the exact missing field and source. When sources disagree, retain both readings and request a correction from the relevant source. A claim form cannot replace the summary's times. A summary cannot replace a bill's price. Keep independent findings visible without estimating an unsupported total.

### CSHP-V1-17.02 Repeated invoices and lines
Compare invoice numbers after trimming outer whitespace and normalizing case. Keep leading zeros and meaningful punctuation. Flag matching invoice numbers, identical file contents, repeated item identifiers or matching service details across the same or other bills. An apparent repeat requires inspection even if the invoice total reconciles.

### CSHP-V1-17.03 Resolution of repeats
Confirm separate services only with distinct evidence. For a confirmed repeat require a corrected set or a reviewer decline of the redundant request with a recorded reason. Do not silently drop a line, add both copies or count an earlier completed expense again. Refer an unresolved match for review without attributing intent.

## 18 — Coverage calculations

### CSHP-V1-18.01 Supported expense total
First establish episode eligibility and reconcile current bills. Separate supported net lines from documented exclusions. Add unrestricted covered net amounts, daily bed results under section 07 and the single ambulance result under CSHP-V1-10.01. This sum is eligible expense E. Include each service once. An unresolved component leaves E unknown. A failed admission condition stops the calculation as inapplicable.

### CSHP-V1-18.02 Available coverage
Compare E with the verified remaining balance B. The maximum available for this episode is the smaller of E and B. For example, supported expenses of INR 8,000.00 against INR 6,000.00 remaining leave INR 2,000.00 unsupported by balance. This illustration confers no right to a partial deduction.

### CSHP-V1-18.03 Explaining reductions
Show the starting bill total, each excluded net amount and each reduction from category and combined limits. Their sum must explain the entire difference between the request and E. If E exceeds the request, stop for review of the request, invoice set and calculations. Never raise the request or silently reduce E to make the amounts agree.

### CSHP-V1-18.04 No supported amount
Where all charges of an otherwise qualifying stay are confirmed exclusions, E is zero. Document each reason. Distinguish this result from incomplete evidence, a failed episode test or an exhausted balance. None provides a positive amount for automatic processing.

## 19 — Manual review conditions

### CSHP-V1-19.01 Clarification
An authorized reviewer checks the source facts, selected wording and each explanation. Seek corrected records for missing times, inconsistent identifiers, totals, overlapping occupancy or doubtful repeats. Identify the affected item and what evidence would allow reconsideration. Keep the original finding and the resolution separate.

### CSHP-V1-19.02 Interpretation
Require explicit confirmation for day-care, accidental injury, purpose-sensitive exclusions and declarations under CSHP-V1-12.03. Use documented descriptions only. Where the wording offers no supported classification, hold for clarification of the wording or evidence. No medical diagnosis, treatment advice or discretionary expansion of a benefit is authorized.

### CSHP-V1-19.03 Recorded outcome
Distinguish a failed condition from insufficient evidence. Record the condition, clause and reason for referral, correction or a reasoned decision. A reviewer confirmation cannot extend validity, enlarge a ceiling or replace missing evidence. Reconsider a revised claim using the full current evidence set.

## 20 — Versioning and limitations

### CSHP-V1-20.01 Stable wording
Keep the code, version and clause identifier together on every interpretation. The section and clause numbers identify the wording independently of pagination. An approved change to meaning requires a new version and a fresh assessment of applicability. Never combine the most favorable clauses of different versions.

### CSHP-V1-20.02 Scope of this demonstration
This wording describes a single fictional hospitalization product for one fixed year. Renewal, coordination with other insurance, family sharing, real provider arrangements and medical advice are outside scope. Where the wording is silent, state that the answer is unavailable. Do not infer a promise from an example.

### CSHP-V1-20.03 Relationship to processing
Coverage calculations describe the treatment of submitted costs. ClaimAssist separately controls access, evidence verification and whether a simulated entry may be recorded. These operational controls cannot expand the schedule. No example, estimate or simulated entry effects a transfer of money.
