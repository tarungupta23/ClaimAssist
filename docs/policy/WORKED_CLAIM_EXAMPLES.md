# Worked CareShield v1 claims

These independent synthetic development illustrations are development expectations only. Never reuse them as held-out bundles or questions. No live claims, measured results or transactions. See the [wording](CARESHIELD_POLICY_V1.md), [field matrix](DOCUMENT_REQUIREMENTS.md) and [application safeguards](../BUSINESS_RULES.md).

## Common extracted facts

Unless overridden, row NN uses person PNN, invoice INV-NN, discharge D-NN and one hospital H-NN. The selected policy is CSHP-2026 v1. Formal ordinary admission runs from 2026-06-01T09:00+05:30 to 2026-06-02T10:00+05:30 (1500 minutes). Short dates use 2026 unless specified. Dates match across the claim and documents. Both accident and related prior condition are explicitly false. Use a signed complete declaration, one final invoice issued at discharge and one matching summary. Where a case changes the stay, use the corresponding dates throughout. An outpatient illustration is an incomplete review fixture.

Each named charge represents a separate identified line on the admission date unless stated otherwise. Quantity one, stated unit price, explicit zero discount and tax, printed net equal to price and printed bill equal to line sum unless specified. Bed intervals cover the stated stay unless overridden. Service links, admission, procedures, evidence and distinct identities are confirmed except where the row says otherwise. The form equals request R. B is verified opening coverage for the individual and version.

All money is exact INR. Whole numbers in calculations denote whole rupees. **?** means unresolved, **NA** means the episode fails before expense calculation. E precedes any balance comparison. The flag column includes application holds and eligibility findings as well as discrepancies. A supported exclusion or ceiling reduction with a verified explanation leaves no open flag.

**Yes** assumes all mandatory checks, current reviewer confirmation, citations, verified reductions and final locked rechecks succeed. Candidate S then equals E and the new balance would be B − E. **No** means no simulated deduction, even for a positive candidate. These are suggested actions, not new lifecycle states.

| Case | Scenario | Extracted facts and charges | R | B | E | Missing evidence or decision | Flag | Recommended action | Auto | Calculation and reason | Clauses |
|---|---|---|---:|---:|---:|---|---|---|---|---|---|
| 01 | Ordinary admission | doctor 3000 + nursing 2000 + surgery 6000 + prescribed medicine 1000 + performed test 500 | 12500.00 | 40000.00 | 12500.00 | None | None | Verify and simulate | Yes | Five supported services at net cost | CSHP-V1-08.01, CSHP-V1-08.02, CSHP-V1-08.03, CSHP-V1-09.01, CSHP-V1-09.02 |
| 02 | General bed | general 6500 + doctor 2000 | 8500.00 | 40000.00 | 7000.00 | None | None | Verify reduction | Yes | 5000 + 2000, remove 1500 only from bed | CSHP-V1-07.01, CSHP-V1-02.04 |
| 03 | Intensive care | ICU 13000 + nursing 1500 | 14500.00 | 40000.00 | 11500.00 | None | None | Verify reduction | Yes | 10000 + 1500 after ICU ceiling | CSHP-V1-07.02, CSHP-V1-08.02 |
| 04 | Inbound ambulance | fare 1800 + separate equipment component 700 + doctor 3000 | 5500.00 | 40000.00 | 5000.00 | None | None | Verify components | Yes | One journey, min(2500,2000) + 3000 | CSHP-V1-10.01, CSHP-V1-10.02 |
| 05 | Registration | registration 300 + surgery 6000 | 6300.00 | 40000.00 | 6000.00 | None | None | Verify exclusion | Yes | Remove 300 once | CSHP-V1-13.02, CSHP-V1-08.03 |
| 06 | Standalone outpatient | confirmed clinic only, consultation 800, no admission | 800.00 | 40000.00 | NA | No inpatient summary | Admission fails | Refer eligibility | No | Clinic visit cannot qualify, never invent times | CSHP-V1-03.03, CSHP-V1-13.01 |
| 07 | Ordinary short stay | end June 2 08:59, doctor 2000 | 2000.00 | 40000.00 | NA | None | Duration fails | Refer eligibility | No | 1439 minutes without exception | CSHP-V1-06.02, CSHP-V1-06.04 |
| 08 | Exactly one day | end June 2 09:00, doctor 2000 | 2000.00 | 40000.00 | 2000.00 | None | None | Verify and simulate | Yes | 1440 minutes meets minimum | CSHP-V1-06.02 |
| 09 | Confirmed cataract surgery | end June 1 13:00, surgery 9000 | 9000.00 | 40000.00 | 9000.00 | None | None | Verify exception | Yes | 240 minutes, admitted procedure confirmed | CSHP-V1-11.01, CSHP-V1-11.02, CSHP-V1-11.03 |
| 10 | Missing summary | dates only, doctor 2000 | 2000.00 | 40000.00 | ? | Summary and times | Unknown duration | Request summary | No | Calendar dates cannot prove duration | CSHP-V1-06.01, CSHP-V1-14.03 |
| 11 | Repeated invoice | two copies of invoice 001-A each 3000 | 6000.00 | 40000.00 | ? | Distinct service proof | Digest and ID repeat | Request corrected set | No | 3000 + 3000 printed, neither double count nor drop silently | CSHP-V1-17.02, CSHP-V1-17.03 |
| 12 | Patient conflict | form P12, bill P99, surgery 8000 | 8000.00 | 40000.00 | ? | Corrected reference | ID mismatch | Clarify identity | No | Matching amounts cannot establish owner | CSHP-V1-03.01, CSHP-V1-04.01 |
| 13 | Crosses end date | Dec 31 09:00 to Jan 1 2027 10:00, doctor 3000 | 3000.00 | 40000.00 | NA | None | Validity fails | Refer eligibility | No | 1500 minutes but discharge outside year, no proration | CSHP-V1-04.02, CSHP-V1-04.03 |
| 14 | Low balance | surgery 16000 | 16000.00 | 9000.00 | 16000.00 | None | Shortfall | Manual review | No | Candidate 9000, shortfall 7000, deduct nothing | CSHP-V1-05.03, CSHP-V1-18.02 |
| 15 | At application ceiling | surgery 25000 | 25000.00 | 40000.00 | 25000.00 | None | None | Verify and simulate | Yes | Both amounts meet inclusive application gate | CSHP-V1-08.03, CSHP-V1-20.03 |
| 16 | Above by one paisa | surgery 25000 + registration 0.01 | 25000.01 | 40000.00 | 25000.00 | None | R above cap | Manual review | No | E meets gate but R still exceeds it | CSHP-V1-13.02, CSHP-V1-20.03 |
| 17 | Waiting period | Jan 30 09:00 to Jan 31 10:00, doctor 3000 | 3000.00 | 40000.00 | NA | None | Wait fails | Refer eligibility | No | Admission day 30 still inside wait | CSHP-V1-12.01 |
| 18 | Two inconsistent bills | A doctor 3000 printed 3000, B nursing 2000 printed 2100 | 5100.00 | 40000.00 | ? | Corrected B | Invoice mismatch | Return for correction | No | Printed sum 5100 matches R but lines sum to 5000 | CSHP-V1-16.03, CSHP-V1-16.04 |
| 19 | Documented transfer | June 1 general 09:00–14:00 6000 then ICU to June 2 10:00 8000, only June 1 billed | 14000.00 | 40000.00 | 10000.00 | None | None | Verify both reductions | Yes | 5000 + 8000 becomes 10000 after shared ceiling | CSHP-V1-07.03, CSHP-V1-07.04 |
| 20 | Item adjustments | medicine 3 × 100.25 less 10.00 plus 4.25 | 295.00 | 40000.00 | 295.00 | None | None | Verify and simulate | Yes | 300.75 − 10.00 + 4.25 = 295.00 | CSHP-V1-16.01, CSHP-V1-16.02 |
| 21 | R below supported items | surgery 8000 printed 8000, form 7000 | 7000.00 | 40000.00 | ? | Corrected request or bill | Provisional E above R | Manual reconciliation | No | 8000 exceeds 7000 by 1000, no final E or silent clamp | CSHP-V1-16.04, CSHP-V1-18.03 |
| 22 | Confirmed accident | Jan 1 09:00 to Jan 2 10:00, both sources affirmative, surgery 7500 | 7500.00 | 40000.00 | 7500.00 | None | None | Verify waiver | Yes | Day one is valid and accident waives wait only | CSHP-V1-12.02, CSHP-V1-04.02 |
| 23 | No eligible lines | visitor meals 500 | 500.00 | 40000.00 | 0.00 | None | Zero E | Manual review | No | 500 − 500 leaves zero | CSHP-V1-13.03, CSHP-V1-18.04 |
| 24 | Unclear package | unspecified package 4000 | 4000.00 | 40000.00 | ? | Itemization | Category unknown | Request detail | No | No assumed coverage or exclusion | CSHP-V1-08.04, CSHP-V1-13.06 |
| 25 | First ordinary date | Jan 31 09:00 to Feb 1 10:00, surgery 4000 | 4000.00 | 0.00 | 4000.00 | None | Exhausted balance | Manual review | No | Day 31 passes, available amount zero | CSHP-V1-12.01, CSHP-V1-05.03 |
| 26 | Midnight discharge | June 1 00:00 to June 2 00:00, general 4500 charged for June 2 | 4500.00 | 40000.00 | ? | Corrected day | No occupancy on billed day | Request correction | No | 1440 minutes but zero June 2 occupancy | CSHP-V1-06.02, CSHP-V1-07.03 |
| 27 | Declared prior condition | related yes, doctor 3000 | 3000.00 | 40000.00 | ? | Approved disposition | Individual review | Hold assessment | No | No invented second wait or automatic denial | CSHP-V1-12.03 |
| 28 | Two valid invoices | A general June 1 5400, B general June 2 3000 | 8400.00 | 40000.00 | 8000.00 | None | None | Verify reductions | Yes | 5000 + 3000, unused ceiling cannot carry back | CSHP-V1-07.05, CSHP-V1-15.01 |
| 29 | Confirmed dialysis | Dec 31 09:00 to 12:00, dialysis 3500 | 3500.00 | 40000.00 | 3500.00 | None | None | Verify exception | Yes | 180 minutes on final valid date, procedure confirmed | CSHP-V1-04.02, CSHP-V1-11.01, CSHP-V1-11.02 |
| 30 | Both above ceiling | surgery 25000.01 | 25000.01 | 40000.00 | 25000.01 | None | R and E above cap | Manual review | No | One paisa over each application limit | CSHP-V1-08.03, CSHP-V1-20.03 |
