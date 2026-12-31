"""Trusted synthetic development inputs only. Never consume user uploads here."""
import hashlib
import json
import re
import sys
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pymupdf

from tools.layout import BLUE, NAVY, PALE, ROOT, SAMPLES, TEAL, WHITE, Sheet
from tools.policy import check

CASES = json.loads(Path(__file__).with_name("cases.json").read_bytes())
KINDS = {"claim_form": "Claim application form", "hospital_bill": "Itemized hospital bill",
         "discharge_summary": "Discharge summary"}
MANIFEST = SAMPLES/"artifacts.json"
PRIVATE = ROOT/"tmp/claimassist-development/expectations.json"


def values(case):
    start, end = (datetime.fromisoformat(case[k]) for k in ("admission", "discharge"))
    for instant in (start, end):
        check(instant.utcoffset() == timedelta(minutes=330) and instant.year == 2026
              and instant.second == instant.microsecond == 0, "Timestamp")
    check(start.timetuple().tm_yday > 30 and end-start > timedelta(days=1), "Stay")
    lines = []
    for i, (description, category, q, price, discount, tax) in enumerate(case["items"], 1):
        check(type(q) is int and q > 0 and all(re.fullmatch(r"\d+\.\d\d", x)
              for x in (price, discount, tax)), "Line format")
        gross = q*Decimal(price)
        check(gross > 0 and gross >= Decimal(discount), "Line amount")
        net = gross-Decimal(discount)+Decimal(tax)
        lines.append([f"L{i}", description, category, str(q), price, discount, tax, str(net)])
    return lines, sum(Decimal(row[-1]) for row in lines)


def document(case, kind, path, build):
    lines, total = values(case)
    fields = []
    if build:
        sheet = Sheet(path, KINDS[kind])
        sheet.frame("CSHP-2026   /   VERSION 1", "01")

    def label(x, y, value, size=11, color=NAVY, face="Body", width=None):
        fields.append(value)
        if build:
            sheet.text(x, y, value, size, color, face, width)

    def row(y, key, val):
        label(50, y, key, 10, TEAL, "Bold", 206)
        label(260, y, val, 11)

    label(40, 99, KINDS[kind], 23, NAVY, "Bold")
    label(40, 127, case["hospital"], 13, BLUE)
    ref = {"claim_form": "FORM", "hospital_bill": "BILL", "discharge_summary": "DS"}[kind]
    label(408, 126, ref+"-"+case["id"], 10, TEAL, "Bold")
    if build:
        sheet.box(40, 153, 515, 193, PALE)
    for i, pair in enumerate([
        ("Patient / applicant", case["name"]), ("Synthetic reference", case["patient"]),
        ("Policy", "CSHP-2026 / v1"), ("Invoice reference", case["invoice"]),
        ("Admission", case["admission"]), ("Discharge", case["discharge"]),
    ]):
        row(180+29*i, *pair)
    if kind == "hospital_bill":
        row(385, "Final invoice issued", case["discharge"][:10])
        row(415, "Service date / all lines", case["admission"][:10])
        label(40, 462, "Inpatient services   /   INR", 14, BLUE, "Bold")
        check(len(lines) <= 5, "Bill layout capacity")
        columns = [43, 73, 169, 239, 273, 349, 417, 475, 555]
        for i, line in enumerate([["ID", "Description", "Category", "Qty", "Unit price",
                                    "Discount", "Tax", "Net"], *lines]):
            y = 500+i*31
            if build:
                sheet.box(40, y-19, 515, 30, PALE if i else NAVY)
            for j, val in enumerate(line):
                label(columns[j], y, val, 9, NAVY if i else WHITE, "Body" if i else "Bold",
                      columns[j+1]-columns[j]-2)
        label(40, 711, f"Final amount     INR {total}", 16, TEAL, "Bold")
    elif kind == "claim_form":
        label(40, 401, "Claimed amount     INR "+case["requested"], 16, BLUE, "Bold")
        row(462, "Admission for accident", "No")
        row(498, "Related prior condition", "No")
        row(534, "All final bills included", "Yes")
        label(40, 623, "Applicant declaration", 14, TEAL, "Bold")
        label(40, 658, "I confirm the supplied details and invoice set are complete.")
        label(40, 692, "Signed by synthetic attestation   /   "+case["patient"])
    else:
        label(40, 405, "Episode record", 16, BLUE, "Bold")
        row(459, "Admission status", "Formal inpatient admission")
        row(495, "Treatment category", "Ordinary inpatient care")
        row(531, "Services performed", "Two ward rounds and bedside care")
        row(567, "Accidental injury", "No")
        row(603, "Related prior condition", "No")
        row(650, "General room entry", case["admission"])
        row(686, "General room exit", case["discharge"])
    if build:
        sheet.c.save()
    raw = path.read_bytes()
    with pymupdf.open(stream=raw, filetype="pdf") as doc:
        check(len(doc) == 1 and 0 < len(raw) <= 5_000_000, "File limits")
        text = doc[0].get_text().splitlines()
        check(" ".join(text[4:]).split() == " ".join(fields).split(), "Unexpected PDF fields")
        check("SYNTHETIC" in text[2] and not re.search(
            r"eligible|review|expected|discrepancy|adjustment|fraud|@|https?:", " ".join(text), re.I
        ), "Unexpected disclosure")
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def complete(folder):
    return {p.stem for p in folder.glob("*.pdf")} == set(KINDS)


def run(build=False):
    manifest = {}
    expected = []
    for case in CASES:
        key = case["id"]
        check(re.fullmatch(r"DEMO-\d{3}", key), "Demo ID")
        folder = SAMPLES/"claims"/key
        for kind in KINDS:
            path = folder/(kind+".pdf")
            manifest[path.relative_to(SAMPLES).as_posix()] = document(case, kind, path, build)
        check(complete(folder), "Bundle")
        lines, total = values(case)
        # Only the three controlled development stories, never a claim decision service.
        excess = max(Decimal("0.00"), Decimal(lines[0][-1])-Decimal("5000"))
        mismatch = Decimal(case["requested"]) != total
        expected.append(dict(fields=case, lines=lines, invoice=str(total),
            duration_minutes=int((datetime.fromisoformat(case["discharge"])
                                  - datetime.fromisoformat(case["admission"])).total_seconds()//60), reduction=str(excess), eligible=None if mismatch else str(total-excess),
            flags=["request_mismatch"] if mismatch else [],
            objective="reconciliation" if mismatch else "daily ceiling" if excess else "ordinary stay",
            workflow="manual correction" if mismatch else "reviewer verification before any simulation",
            rules={"V1-TIME":"pass", "V1-ROOM":"cap" if excess else "pass",
                   "V1-SUM":"conflict" if mismatch else "pass"},
            clauses=["CSHP-V1-"+n for n in ("06.02", "07.01", "08.01", "08.02", "16.04")]))
    from tools.policy import PDF
    manifest[PDF.relative_to(SAMPLES).as_posix()] = {
        "bytes": PDF.stat().st_size, "sha256": hashlib.sha256(PDF.read_bytes()).hexdigest()}
    if build:
        PRIVATE.parent.mkdir(parents=True, exist_ok=True)
        for path, obj in ((MANIFEST, manifest), (PRIVATE, expected)):
            path.write_text(json.dumps(obj, indent=2)+"\n", encoding="utf8")
    check(json.loads(MANIFEST.read_bytes()) == manifest, "Artifact mismatch")
    return expected


if __name__ == "__main__":
    print(len(run(sys.argv[1:] == ["--generate"])), "synthetic bundles verified")
