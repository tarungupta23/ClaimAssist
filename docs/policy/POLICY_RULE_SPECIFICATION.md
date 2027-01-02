# CareShield v1 rule design

**Owner-approved bindings.** This is the approved contract for the [typed validator](../POLICY_CONFIGURATION_GUIDE.md). The approved policy is indexed on development. See the [Phase 6B implementation coverage](../VERIFICATION.md#rule-coverage). Read the [wording](CARESHIELD_POLICY_V1.md), [evidence matrix](DOCUMENT_REQUIREMENTS.md) and [worked cases](WORKED_CLAIM_EXAMPLES.md) together.

## Authoritative values

| Source | Approved value | Future contract |
|---|---|---|
| policies.title and version | CareShield Hospitalization Protect, integer 1 | Require exact pairing with product code and V1 clause namespace |
| policies.valid_from and valid_to | 2026-01-01 and 2026-12-31 | Local dates, both inclusive. Derive waiting dates from valid_from |
| policies.limit_amount | INR 500000.00 | Positive NUMERIC(14,2), serialize as a decimal string |
| policies.rules_json | Approved object below | Category ceilings, evidence requirements and bounded operation identifiers |

Join these values by policy ID. The annual amount, dates, title and product version live only in relational columns. The schema version describes the JSON format. The code describes the one product. Never let payload keys override relational fields. At future publication, compare both sources with the reviewed wording and source digest. Reject mismatches and subsequent in-place changes to approved meaning.

## Approved JSON object

```json
{
  "schema_version": 1,
  "metadata": {
    "code": "CSHP-2026",
    "insurer": "CareShield Demo Insurance",
    "type": "individual_hospitalization"
  },
  "currency": "INR",
  "coverage": {
    "balance_scope": "person_policy",
    "carry_forward": false,
    "proportional": false
  },
  "hospitalization": {
    "formal": true,
    "offset": "+05:30",
    "minimum_minutes": 1440,
    "whole_stay": true
  },
  "categories": [
    "general",
    "icu",
    "ambulance",
    "doctor",
    "nursing",
    "surgery",
    "dialysis",
    "medicine",
    "diagnostic"
  ],
  "limits": {
    "general_day": "5000.00",
    "icu_day": "10000.00",
    "combined_day": "10000.00",
    "ambulance_episode": "2000.00"
  },
  "waiting": {
    "days": 30,
    "exception": "confirmed_accidental_injury",
    "related_prior": "review"
  },
  "day_care": [
    "cataract_surgery",
    "dialysis_session"
  ],
  "exclusions": [
    "standalone_outpatient",
    "registration",
    "personal_comfort",
    "purely_cosmetic",
    "outside_episode",
    "other_transport"
  ],
  "comfort": [
    "television_rental",
    "visitor_meals",
    "attendant_accommodation"
  ],
  "documents": {
    "claim_form": "one",
    "hospital_bill": "one_or_more",
    "discharge_summary": "one_at_final_optional_at_submission"
  },
  "validation": {
    "currency_scale": 2,
    "tolerance": "0.00",
    "rounding": "reject",
    "whole_units": true
  },
  "rules": [
    {
      "id": "V1-VERSION",
      "operation": "match",
      "clauses": [
        "CSHP-V1-01.01",
        "CSHP-V1-01.02",
        "CSHP-V1-01.03",
        "CSHP-V1-01.04",
        "CSHP-V1-04.01",
        "CSHP-V1-20.01",
        "CSHP-V1-20.02",
        "CSHP-V1-20.03"
      ],
      "name": "Product match",
      "inputs": [
        "code",
        "version",
        "verified row"
      ],
      "unit": "product",
      "missing": "Hold",
      "reviewer_required": true
    },
    {
      "id": "V1-PERSON",
      "operation": "match",
      "clauses": [
        "CSHP-V1-03.01",
        "CSHP-V1-03.02",
        "CSHP-V1-04.01",
        "CSHP-V1-15.01"
      ],
      "name": "Single episode",
      "inputs": [
        "owner mapping",
        "IDs",
        "hospital",
        "episode"
      ],
      "unit": "episode",
      "missing": "Ask",
      "reviewer_required": true
    },
    {
      "id": "V1-PERIOD",
      "operation": "within",
      "clauses": [
        "CSHP-V1-02.02",
        "CSHP-V1-04.02",
        "CSHP-V1-04.03"
      ],
      "name": "Whole stay",
      "inputs": [
        "start",
        "end",
        "policy dates"
      ],
      "unit": "date",
      "missing": "Ask",
      "reviewer_required": true
    },
    {
      "id": "V1-ADMIT",
      "operation": "match",
      "clauses": [
        "CSHP-V1-03.03",
        "CSHP-V1-13.01"
      ],
      "name": "Formal admission",
      "inputs": [
        "status",
        "episode"
      ],
      "unit": "status",
      "missing": "Hold",
      "reviewer_required": true
    },
    {
      "id": "V1-TIME",
      "operation": "elapsed",
      "clauses": [
        "CSHP-V1-03.04",
        "CSHP-V1-06.01",
        "CSHP-V1-06.02",
        "CSHP-V1-06.03",
        "CSHP-V1-06.04"
      ],
      "name": "Elapsed time",
      "inputs": [
        "summary instants"
      ],
      "unit": "minutes",
      "missing": "Ask",
      "reviewer_required": true
    },
    {
      "id": "V1-SHORT",
      "operation": "member",
      "clauses": [
        "CSHP-V1-11.01",
        "CSHP-V1-11.02",
        "CSHP-V1-11.03"
      ],
      "name": "Day-care waiver",
      "inputs": [
        "short stay",
        "performed category",
        "bill",
        "confirmation"
      ],
      "unit": "procedure",
      "missing": "Hold",
      "reviewer_required": true
    },
    {
      "id": "V1-WAIT",
      "operation": "wait",
      "clauses": [
        "CSHP-V1-12.01",
        "CSHP-V1-12.02"
      ],
      "name": "Initial wait",
      "inputs": [
        "admission",
        "start",
        "accident evidence and confirmation"
      ],
      "unit": "days",
      "missing": "Hold",
      "reviewer_required": true
    },
    {
      "id": "V1-PRIOR",
      "operation": "match",
      "clauses": [
        "CSHP-V1-12.03",
        "CSHP-V1-19.02"
      ],
      "name": "Prior condition",
      "inputs": [
        "declaration",
        "clarification"
      ],
      "unit": "answer",
      "missing": "Hold",
      "reviewer_required": true
    },
    {
      "id": "V1-FILES",
      "operation": "complete",
      "clauses": [
        "CSHP-V1-14.01",
        "CSHP-V1-14.02",
        "CSHP-V1-14.03",
        "CSHP-V1-14.04",
        "CSHP-V1-15.01"
      ],
      "name": "Evidence set",
      "inputs": [
        "revision",
        "kinds",
        "matrix fields"
      ],
      "unit": "documents",
      "missing": "Ask",
      "reviewer_required": true
    },
    {
      "id": "V1-REQUEST",
      "operation": "within",
      "clauses": [
        "CSHP-V1-15.02"
      ],
      "name": "Request bounds",
      "inputs": [
        "R",
        "annual limit"
      ],
      "unit": "INR",
      "missing": "Ask",
      "reviewer_required": true
    },
    {
      "id": "V1-REVISION",
      "operation": "distinct",
      "clauses": [
        "CSHP-V1-15.03",
        "CSHP-V1-17.02",
        "CSHP-V1-17.03"
      ],
      "name": "Current originals",
      "inputs": [
        "digest",
        "IDs",
        "line keys",
        "history",
        "resolution"
      ],
      "unit": "matches",
      "missing": "Hold",
      "reviewer_required": true
    },
    {
      "id": "V1-DATES",
      "operation": "within",
      "clauses": [
        "CSHP-V1-04.04",
        "CSHP-V1-09.03",
        "CSHP-V1-15.02"
      ],
      "name": "Service chronology",
      "inputs": [
        "invoice and service dates",
        "episode"
      ],
      "unit": "date",
      "missing": "Ask",
      "reviewer_required": true
    },
    {
      "id": "V1-NET",
      "operation": "net",
      "clauses": [
        "CSHP-V1-03.05",
        "CSHP-V1-16.01",
        "CSHP-V1-16.02"
      ],
      "name": "Net line",
      "inputs": [
        "quantity",
        "price",
        "discount",
        "tax"
      ],
      "unit": "INR",
      "missing": "Ask",
      "reviewer_required": true
    },
    {
      "id": "V1-SUM",
      "operation": "reconcile",
      "clauses": [
        "CSHP-V1-16.03",
        "CSHP-V1-16.04"
      ],
      "name": "Printed totals",
      "inputs": [
        "net",
        "printed lines",
        "final totals",
        "form",
        "R"
      ],
      "unit": "INR",
      "missing": "Ask",
      "reviewer_required": true
    },
    {
      "id": "V1-CLASS",
      "operation": "member",
      "clauses": [
        "CSHP-V1-08.04",
        "CSHP-V1-13.06",
        "CSHP-V1-19.02"
      ],
      "name": "Service support",
      "inputs": [
        "item",
        "package",
        "purpose",
        "evidence"
      ],
      "unit": "class",
      "missing": "Hold",
      "reviewer_required": true
    },
    {
      "id": "V1-EXCLUDE",
      "operation": "member",
      "clauses": [
        "CSHP-V1-13.01",
        "CSHP-V1-13.02",
        "CSHP-V1-13.03",
        "CSHP-V1-13.04",
        "CSHP-V1-13.05",
        "CSHP-V1-10.03",
        "CSHP-V1-09.03"
      ],
      "name": "Exclusion decision",
      "inputs": [
        "verified reason",
        "net"
      ],
      "unit": "reason",
      "missing": "Hold",
      "reviewer_required": true
    },
    {
      "id": "V1-UNITS",
      "operation": "occupancy",
      "clauses": [
        "CSHP-V1-07.03",
        "CSHP-V1-07.05"
      ],
      "name": "Occupancy",
      "inputs": [
        "intervals",
        "billed day",
        "bed class",
        "quantity"
      ],
      "unit": "units",
      "missing": "Ask",
      "reviewer_required": true
    },
    {
      "id": "V1-ROOM",
      "operation": "cap",
      "clauses": [
        "CSHP-V1-07.01",
        "CSHP-V1-02.01"
      ],
      "name": "General room",
      "inputs": [
        "supported general net by date"
      ],
      "unit": "INR/day",
      "missing": "Ask",
      "reviewer_required": true
    },
    {
      "id": "V1-ICU",
      "operation": "cap",
      "clauses": [
        "CSHP-V1-07.02"
      ],
      "name": "Intensive care",
      "inputs": [
        "supported ICU net by date"
      ],
      "unit": "INR/day",
      "missing": "Ask",
      "reviewer_required": true
    },
    {
      "id": "V1-TRANSFER",
      "operation": "cap",
      "clauses": [
        "CSHP-V1-07.04",
        "CSHP-V1-07.05"
      ],
      "name": "Shared date",
      "inputs": [
        "nonoverlap proof",
        "two capped amounts"
      ],
      "unit": "INR/day",
      "missing": "Hold",
      "reviewer_required": true
    },
    {
      "id": "V1-DOCTOR",
      "operation": "actual",
      "clauses": [
        "CSHP-V1-08.01"
      ],
      "name": "Consultation",
      "inputs": [
        "inpatient service",
        "net"
      ],
      "unit": "INR",
      "missing": "Ask",
      "reviewer_required": true
    },
    {
      "id": "V1-NURSE",
      "operation": "actual",
      "clauses": [
        "CSHP-V1-08.02"
      ],
      "name": "Nursing",
      "inputs": [
        "separate care",
        "net"
      ],
      "unit": "INR",
      "missing": "Hold",
      "reviewer_required": true
    },
    {
      "id": "V1-SURGERY",
      "operation": "actual",
      "clauses": [
        "CSHP-V1-08.03",
        "CSHP-V1-11.02"
      ],
      "name": "Procedure",
      "inputs": [
        "surgery or dialysis",
        "performance",
        "net"
      ],
      "unit": "INR",
      "missing": "Hold",
      "reviewer_required": true
    },
    {
      "id": "V1-MED",
      "operation": "actual",
      "clauses": [
        "CSHP-V1-09.01",
        "CSHP-V1-09.03"
      ],
      "name": "Medicines",
      "inputs": [
        "prescription or administration link",
        "inpatient use",
        "net"
      ],
      "unit": "INR",
      "missing": "Ask",
      "reviewer_required": true
    },
    {
      "id": "V1-TEST",
      "operation": "actual",
      "clauses": [
        "CSHP-V1-09.02"
      ],
      "name": "Diagnostics",
      "inputs": [
        "order or test link",
        "performance",
        "net"
      ],
      "unit": "INR",
      "missing": "Ask",
      "reviewer_required": true
    },
    {
      "id": "V1-AMB",
      "operation": "cap",
      "clauses": [
        "CSHP-V1-10.01",
        "CSHP-V1-10.02",
        "CSHP-V1-10.03"
      ],
      "name": "Ambulance",
      "inputs": [
        "inbound date",
        "destination",
        "distinct components"
      ],
      "unit": "INR/episode",
      "missing": "Hold",
      "reviewer_required": true
    },
    {
      "id": "V1-ELIGIBLE",
      "operation": "reconcile",
      "clauses": [
        "CSHP-V1-02.03",
        "CSHP-V1-02.04",
        "CSHP-V1-18.01",
        "CSHP-V1-18.03",
        "CSHP-V1-18.04"
      ],
      "name": "Expense calculation",
      "inputs": [
        "supported nets",
        "date results",
        "ambulance",
        "R",
        "deductions"
      ],
      "unit": "INR",
      "missing": "Hold",
      "reviewer_required": true
    },
    {
      "id": "V1-BALANCE",
      "operation": "available",
      "clauses": [
        "CSHP-V1-05.01",
        "CSHP-V1-05.02",
        "CSHP-V1-05.03",
        "CSHP-V1-05.04",
        "CSHP-V1-18.02"
      ],
      "name": "Annual availability",
      "inputs": [
        "annual",
        "completed history",
        "B",
        "E"
      ],
      "unit": "INR",
      "missing": "Hold",
      "reviewer_required": true
    },
    {
      "id": "V1-REVIEW",
      "operation": "complete",
      "clauses": [
        "CSHP-V1-03.06",
        "CSHP-V1-17.01",
        "CSHP-V1-19.01",
        "CSHP-V1-19.02",
        "CSHP-V1-19.03"
      ],
      "name": "Evidence disposition",
      "inputs": [
        "findings",
        "citations",
        "confirmations"
      ],
      "unit": "findings",
      "missing": "Hold",
      "reviewer_required": true
    }
  ]
}
```

## Typed operation catalogue

Strict object shapes throughout. Require every listed key and exact enum membership. Reject extra or duplicate keys, coercion, non-finite values, duplicate rule IDs, unknown operations, wrong rule-operation pairs, missing rules and unresolvable clauses. Require positive integer minutes and days, genuine booleans, canonical unsigned fixed two-place money strings and unique arrays with the reviewed membership. Parse money directly as Decimal, bound intermediate results and reject excess precision before storage. No implicit rounding. The thresholds below describe the object and relational row, never a second editable configuration.

Each row fixes the accepted input types and behavior of one reviewed operation binding. Use a closed dispatcher. Never accept expressions, arbitrary lookups, imports, scripts, Python or SQL from documents, settings or model output. No eval or exec. Explanation slots accept sanitized typed facts only for the authorized case. They are plain text substitutions, never code or instructions.

| ID | Name | Source clauses | Inputs | Operation | Threshold or condition | Unit | Expected output | Missing | Explanation template |
|---|---|---|---|---|---|---|---|---|---|
| V1-VERSION | Product match | CSHP-V1-01.01, CSHP-V1-01.02, CSHP-V1-01.03, CSHP-V1-01.04, CSHP-V1-04.01, CSHP-V1-20.01, CSHP-V1-20.02, CSHP-V1-20.03 | code, version, verified row | match | CSHP-2026 v1 | product | match or conflict | Hold | Selected wording {version} compared with form |
| V1-PERSON | Single episode | CSHP-V1-03.01, CSHP-V1-03.02, CSHP-V1-04.01, CSHP-V1-15.01 | owner mapping, IDs, hospital, episode | match | one consistent | episode | match or conflict | Ask | Episode references {result} |
| V1-PERIOD | Whole stay | CSHP-V1-02.02, CSHP-V1-04.02, CSHP-V1-04.03 | start, end, policy dates | within | inclusive both endpoints | date | pass or fail | Ask | Stay {range} compared with period |
| V1-ADMIT | Formal admission | CSHP-V1-03.03, CSHP-V1-13.01 | status, episode | match | formal | status | pass or fail | Hold | Admission status {status} |
| V1-TIME | Elapsed time | CSHP-V1-03.04, CSHP-V1-06.01, CSHP-V1-06.02, CSHP-V1-06.03, CSHP-V1-06.04 | summary instants | elapsed | positive and ≥1440 ordinary | minutes | ordinary or short, invalid holds | Ask | Elapsed {minutes} minutes |
| V1-SHORT | Day-care waiver | CSHP-V1-11.01, CSHP-V1-11.02, CSHP-V1-11.03 | short stay, performed category, bill, confirmation | member | two listed only | procedure | waive duration or fail | Hold | Short admission category {category} |
| V1-WAIT | Initial wait | CSHP-V1-12.01, CSHP-V1-12.02 | admission, start, accident evidence and confirmation | wait | first 30 inclusive except confirmed accident | days | pass or fail | Hold | Admission day {day} and waiver {result} |
| V1-PRIOR | Prior condition | CSHP-V1-12.03, CSHP-V1-19.02 | declaration, clarification | match | confirmed no | answer | clear or refer | Hold | Prior declaration {result} |
| V1-FILES | Evidence set | CSHP-V1-14.01, CSHP-V1-14.02, CSHP-V1-14.03, CSHP-V1-14.04, CSHP-V1-15.01 | revision, kinds, matrix fields | complete | stage counts and all applicable fields at final | documents | complete or incomplete | Ask | Missing evidence {fields} |
| V1-REQUEST | Request bounds | CSHP-V1-15.02 | R, annual limit | within | positive through annual | INR | pass or correct | Ask | Requested amount {R} checked against annual limit |
| V1-REVISION | Current originals | CSHP-V1-15.03, CSHP-V1-17.02, CSHP-V1-17.03 | digest, IDs, line keys, history, resolution | distinct | no unresolved repeats | matches | clear or flag | Hold | Repeat screening {result} |
| V1-DATES | Service chronology | CSHP-V1-04.04, CSHP-V1-09.03, CSHP-V1-15.02 | invoice and service dates, episode | within | issue ≥ end, service in stay with inbound exception | date | supported, outside or conflict | Ask | Service date {date} checked |
| V1-NET | Net line | CSHP-V1-03.05, CSHP-V1-16.01, CSHP-V1-16.02 | quantity, price, discount, tax | net | positive whole units and price, discount 0 to gross, tax ≥0 | INR | net or invalid | Ask | Line net {gross} less {discount} plus {tax} |
| V1-SUM | Printed totals | CSHP-V1-16.03, CSHP-V1-16.04 | net, printed lines, final totals, form, R | reconcile | 0.00 difference at each step | INR | pass or discrepancy | Ask | Unexplained difference {delta} |
| V1-CLASS | Service support | CSHP-V1-08.04, CSHP-V1-13.06, CSHP-V1-19.02 | item, package, purpose, evidence | member | one supported class per amount | class | benefit, exclusion or hold | Hold | Classification {class} from {reference} |
| V1-EXCLUDE | Exclusion decision | CSHP-V1-13.01, CSHP-V1-13.02, CSHP-V1-13.03, CSHP-V1-13.04, CSHP-V1-13.05, CSHP-V1-10.03, CSHP-V1-09.03 | verified reason, net | member | listed confirmed reasons only | reason | remove net once or retain for benefit checks | Hold | Excluded {net} for {reason} |
| V1-UNITS | Occupancy | CSHP-V1-07.03, CSHP-V1-07.05 | intervals, billed day, bed class, quantity | occupancy | one billed unit per class per positive date | units | valid or conflict | Ask | Occupancy on {date} supports {units} |
| V1-ROOM | General room | CSHP-V1-07.01, CSHP-V1-02.01 | supported general net by date | cap | 5000.00 | INR/day | daily general amount | Ask | General amount {allowed} on {date} |
| V1-ICU | Intensive care | CSHP-V1-07.02 | supported ICU net by date | cap | 10000.00 | INR/day | daily ICU amount | Ask | ICU amount {allowed} on {date} |
| V1-TRANSFER | Shared date | CSHP-V1-07.04, CSHP-V1-07.05 | nonoverlap proof, two capped amounts | cap | 10000.00 combined | INR/day | daily combined amount | Hold | Combined bed amount {allowed} on {date} |
| V1-DOCTOR | Consultation | CSHP-V1-08.01 | inpatient service, net | actual | supported only | INR | net | Ask | Consultation supported {net} |
| V1-NURSE | Nursing | CSHP-V1-08.02 | separate care, net | actual | outside overlapping package | INR | net | Hold | Nursing supported {net} |
| V1-SURGERY | Procedure | CSHP-V1-08.03, CSHP-V1-11.02 | surgery or dialysis, performance, net | actual | supported once | INR | net | Hold | Procedure supported {net} |
| V1-MED | Medicines | CSHP-V1-09.01, CSHP-V1-09.03 | prescription or administration link, inpatient use, net | actual | supported supply only | INR | net | Ask | Medicine supported {net} |
| V1-TEST | Diagnostics | CSHP-V1-09.02 | order or test link, performance, net | actual | performed in stay | INR | net | Ask | Diagnostic supported {net} |
| V1-AMB | Ambulance | CSHP-V1-10.01, CSHP-V1-10.02, CSHP-V1-10.03 | inbound date, destination, distinct components | cap | 2000.00 on aggregate | INR/episode | transport amount | Hold | Inbound transport reduced by {excess} |
| V1-ELIGIBLE | Expense calculation | CSHP-V1-02.03, CSHP-V1-02.04, CSHP-V1-18.01, CSHP-V1-18.03, CSHP-V1-18.04 | supported nets, date results, ambulance, R, deductions | reconcile | E plus documented deductions equals R | INR | E and explanation or conflict | Hold | Eligible {E} after reductions {delta} |
| V1-BALANCE | Annual availability | CSHP-V1-05.01, CSHP-V1-05.02, CSHP-V1-05.03, CSHP-V1-05.04, CSHP-V1-18.02 | annual, completed history, B, E | available | 0 ≤ B ≤ annual and reconciled | INR | minimum and shortfall or hold | Hold | Available {available} with shortfall {shortfall} |
| V1-REVIEW | Evidence disposition | CSHP-V1-03.06, CSHP-V1-17.01, CSHP-V1-19.01, CSHP-V1-19.02, CSHP-V1-19.03 | findings, citations, confirmations | complete | all required and resolved | findings | verified facts or referral | Hold | Review required fields {fields} or record clearance |

## How to interpret the catalogue

- **match, within, member** compare typed identifiers, ordered bounds or closed sets. Match identity before financial work. Check both endpoints and positive elapsed time. A confirmed outside service routes to exclusion after clarification. An impossible issue date routes to correction. A standalone outpatient episode fails admission, while a separable outpatient line on an admitted case is excluded once.
- **elapsed, wait** subtract offset-aware instants in whole minutes and compare local admission dates against the first 30 calendar dates starting with the policy start. January 30 is inside and January 31 outside. Require confirmed short-stay evidence only below 1440 minutes and accident evidence only to waive the wait. Neither waiver changes the other test. A missing category or unsupported waiver stays unresolved.
- **complete, distinct** use the [field matrix](DOCUMENT_REQUIREMENTS.md) including conditional facts and the scoped repeat protocol in [business rules](../BUSINESS_RULES.md). Compare current and settled evidence, ignore a retry of the same logical copy, preserve superseded history. Never infer an omitted adjustment is zero.
- **net, reconcile** multiply units by price, subtract discount and add tax, then compare printed amounts exactly at line, bill and request levels. Explain the second comparison between request and eligible amounts using verified net exclusions and ceiling reductions. Require no unexplained residue.
- **occupancy, actual, cap** intersect each half-open bed interval with each local day. Require positive overlap, no competing occupancy and one dated unit per billed category. Use supported net once per unrestricted line. Group across bills before applying the lesser of charge and ceiling. On a transfer date replace the two subtotals with their capped sum. Apply the inbound ambulance ceiling once. Never count group inputs again.
- **available** compare the trusted balance to annual less completed deductions. Show min(E,B) and max(E−B,0) only with valid evidence. This operation writes nothing.

Each result carries rule ID, policy ID, revision, run, status, reason, evidence references, clause IDs and optional amount. Ask and Hold both mean unknown with no inferred pass. Ask identifies needed evidence and Hold requires individual review. Preserve explicit conflicts, failed conditions and errors separately. Mark a conditional check inapplicable only with proof of its trigger being absent. Verify that every mandatory check passes and every conditional check has a supported disposition. Do not add incomplete subtotals. A confirmed failure stops the affected calculation. Never turn an unknown into a zero expense.

## Future data requirements

[Current mappings](../CLAIM_MODELS_GUIDE.md) can identify the applicant, assigned reviewer, policy, revision, requested amount, treatment dates and private document metadata. JSONB currently checks object shape only. An eventual policy row also needs a private original, storage key, digest, size and indexing lifecycle. A Markdown design cannot satisfy the publication process by itself.

Claim treatment_start and treatment_end are dates. Preserve them for date comparisons. Future immutable claim_extractions snapshots should retain admission and discharge as ISO 8601 minute strings such as 2026-06-01T09:00+05:30 with the source offset, page, field location, document ID and revision. Preserve the original reading separately from reviewer corrections. Do not invent midnight or derive instants from submission metadata.

Additional evidence needed includes a trusted synthetic enrollment and patient mapping, hospital and discharge references, formal status, declarations, accident and procedure support, bed intervals, prescription and test links, transport details, all itemized amounts and package splits. Document kind, digest and optional normalized invoice ID alone cannot establish these. Future scoped history, verified snapshots, check runs, clause links, resolutions, balance ledger and settlement uniqueness need later service and persistence work. No changes to current tables are proposed here.

## Application safeguards outside the product

1. **Eligibility** requires the correct person, version, whole stay, admission, duration or documented exception, wait clearance and resolved declarations.
2. **Covered expense** E comes from supported charges. Keep E independent of available balance B. Reconcile the submitted request R with the form and bills. For E greater than R, preserve the original comparison, request manual reconciliation, require correction and fresh checks. Never increase R or silently clamp E.
3. **Human decision** requires assigned reviewer verification of the current structured facts, explanation of every R/E difference, verified policy version, complete supporting passages and valid citations. Request information, resolve with evidence and recheck, or decline with a reason under the [lifecycle](../CLAIM_LIFECYCLE.md). No discretionary bypass.
4. **Automatic simulation** requires all mandatory checks passed, no unresolved flags, 0 < E ≤ R, both R and E ≤ INR 25,000.00 inclusive and B ≥ E. Insufficient balance, zero eligible amount, missing support or any other failed gate means review with no deduction. The application ceiling never changes coverage.
5. **Final simulated entry** follows the [atomic protocol](../BUSINESS_RULES.md). Lock trusted scope, claim and matching balance in order, reauthorize and recheck latest evidence, repeats and amounts. Return an existing authorized settlement on retry. Insert once per claim, deduct S = min(E,B) with a sufficient-balance guard and audit together in one commit or roll everything back. No payment or alternate manual settlement.

## Owner decisions

The hospitalization-only audience and existing application safeguards are fixed. The owner approved the following terms.

- Product identity, fixed individual year and common enrollment start, annual amount, no carry-forward or extra cost sharing, whole-stay requirement and fixed local offset.
- Exact elapsed threshold, closed day-care list and dialysis benefit, first 30 days, accident-only waiver and continued review for confirmed related prior conditions. Confirmed related cases require individual human review.
- Benefit and exclusion lists, item evidence, bed units, shared transfer cap, ambulance scope and all monetary ceilings.
- Submission versus verification matrix, required declarations, explicit offsets, final invoice chronology, correction process and absence of a filing deadline.
- Whole quantities, line-level tax and discount, exact reconciliation without rounding, request equal to aggregate bills, treatment of confirmed repeats and referral when E exceeds R. The evidence and rule bindings are approved.
