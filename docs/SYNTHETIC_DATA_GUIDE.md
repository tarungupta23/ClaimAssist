# Synthetic development documents

[Demo inputs](../backend/tools/cases.json) contain invented subject references, facilities, admission and discharge instants and invoice rows. Use only invented data. Each record produces a signed synthetic declaration, a final invoice and a summary. Never use account IDs or private records. No database is needed.

From the repository root run the following in PowerShell. Omit the generation command to inspect existing samples without writing files.

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m tools.claims --generate
.\.venv\Scripts\python.exe -m tools.claims
Pop-Location
Invoke-Item .\samples\claims\DEMO-001\hospital_bill.pdf
```

Change the input data to create another ordinary admission in this template. Use a unique DEMO-NNN ID, a general room as the first item, two ward rounds and separately billed bedside care. The single-page bill supports up to five short lines. Review conditional details and templates before introducing different treatment categories. Dates include UTC+05:30. All three sample stays last 26 hours and fall after the initial wait. Every invoice has explicit zero taxes and a 100.00 discount on two 1500.00 rounds.

| Folder | Demonstration |
|---|---|
| DEMO-001 | Ordinary stay with matching records |
| DEMO-002 | General room charge above the daily limit |
| DEMO-003 | Form amount and invoice disagree |

Only the three PDF originals per folder are candidate future upload inputs. The [manifest](../samples/artifacts.json) contains sizes and fingerprints only. Regeneration writes synthetic development expectations separately under ignored tmp/claimassist-development. Keep these labels, generation inputs, code, tests and guides out of model prompts, retrieval indexes and uploads. The tool calculates expectations for these narrow scenarios only. Even a complete example needs reviewer verification and all application gates.

These samples are public portfolio illustrations. Exclude them from the future labelled 8/12 bundle and 20/30 question splits. No held-out data or performance estimates were created.
