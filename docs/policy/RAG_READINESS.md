# Retrieval readiness for CareShield v1

The [policy](CARESHIELD_POLICY_V1.md) provides 20 topical sections and 77 separately identifiable clauses. The benefit table, detailed conditions, similar limits and narrow exceptions offer both exact keywords and paraphrase targets. The material supports planning a small hybrid retrieval experiment. The 16-page PDF passed text checks. See the [physical page map](../../samples/policies/clauses.json). Retrieval performance remains unmeasured.

## Proposed indexing and evidence checks

1. Freeze approved wording first. After PDF creation compare extracted text against every clause heading, amount, offset, date, table row and exception. Map physical pages to clauses, allowing spans. Keep page numbers as evidence locations only.
2. Start each chunk with its section and full clause heading. Preserve table headers with each row and keep short exceptions intact. Split oversized clauses at paragraph boundaries, retain the parent ID and use a stable part number. Record policy ID, version, source digest, chunk ID, clause, page span and offsets. Link related conditions without silently combining versions.
3. Use the policy alone as the answer corpus. Exclude examples, application documents, prompts and labels. Scope both keyword and vector candidates to the permitted policy version before ranking. Compare the three retrieval variants in [requirements](../REQUIREMENTS.md) with a fixed generator and top five. For hybrid retrieval fuse ranks and rerank ten when available. Cite three to five supporting passages when possible. Never pad.
4. Validate each citation against the selected passages, version, page and clause. Require actual support and reviewer inspection. A schedule hit alone cannot answer a conditional benefit question. Abstain on missing evidence, unresolved conflicts, unspecified benefits, real coverage, renewal terms or application-only thresholds.

## Confusion tests

| Similar concepts | Anchor evidence | What an answer must preserve |
|---|---|---|
| General bed and ICU | CSHP-V1-07.01, CSHP-V1-07.02, CSHP-V1-07.04 | Separate limits then one combined ceiling on transfer day |
| Billed days and duration | CSHP-V1-07.03, CSHP-V1-06.02 | Occupied units cannot prove elapsed minutes |
| Ordinary stay and day-care | CSHP-V1-06.04, CSHP-V1-11.01, CSHP-V1-11.03 | Formal admission still required |
| Eligible service and exclusion | CSHP-V1-09.01, CSHP-V1-09.03, CSHP-V1-13.06 | Inpatient use, take-home use and unknown use differ |
| Annual limit and simulation ceiling | CSHP-V1-05.01, CSHP-V1-20.03 | INR 25,000 is application-only and cannot be sourced from contract text |
| Waiting and validity | CSHP-V1-04.02, CSHP-V1-12.01, CSHP-V1-12.02 | Accident waiver never extends the year |
| Missing and conflicting evidence | CSHP-V1-14.03, CSHP-V1-17.01, CSHP-V1-17.02 | Absence, disagreement and a possible repeat require distinct findings |

## Proposed allocation only

Assign each question one primary topic. Distribute paraphrases and multi-clause reasoning across topics. Keep near-duplicates in the same split.

| Topic | Development | Held out |
|---|---:|---:|
| Identity, dates and waiting | 3 | 5 |
| Duration and exceptions | 3 | 4 |
| Beds, transfers and transport | 3 | 5 |
| Expenses and exclusions | 3 | 4 |
| Evidence, corrections and repeats | 3 | 4 |
| Calculations and annual balance | 2 | 3 |
| Unsupported or unanswerable | 2 | 3 |
| Wrong-version isolation | 1 | 2 |
| Total | 20 | 30 |

Reserve 8 development and 12 held-out claim bundles separately for complete, incomplete, conflicting, duplicate, balance and gate cases. None of the [worked illustrations](WORKED_CLAIM_EXAMPLES.md) belongs in held-out data. No final questions, bundles or labels are created here.

Later create a private offline-only copy of a short passage with a distinct synthetic version, digest and chunk namespace and one deliberately changed limit. Put it only in the isolated test fixture corpus alongside the permitted version. Never publish it, seed a second policy or send it to a live index. Verify exclusion from both candidate paths before scoring and from every citation. With only wrong-version support require abstention.

Independently label supporting chunk sets and expected abstentions. Keep labels separate from prompts and indexes. Tune only on development. Freeze corpus, split, chunking, models, filters, configuration, prompts and K before held-out runs. Report measured results only.
