"""Read bounded, fingerprinted originals in the upload validator's isolated child."""
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from app.services.storage import validation as limits


class Review(Exception):
    """Only fixed codes are safe for telemetry."""


@dataclass(frozen=True, repr=False)
class Document:
    digest: str
    pages: tuple[tuple[str, ...], ...]

    def numbered(self):
        return "\n".join(f"{p}:{i} {line}" for p, page in enumerate(self.pages, 1)
                         for i, line in enumerate(page, 1))


def parse(raw: bytes, fingerprint: bytes, limit: int = 12000) -> Document:
    if (type(raw) is not bytes or not 0 < len(raw) <= limits.MAX_BYTES
            or not raw.startswith(b"%PDF-") or not raw.rstrip().endswith(b"%%EOF")):
        raise Review("invalid_pdf")
    if sha256(raw).digest() != fingerprint:
        raise Review("integrity")
    try:
        child = subprocess.run(
            [sys.executable, "-I", str(Path(limits.__file__).with_name("_parser.py")),
             str(limits.MAX_PAGES), str(limits.MAX_TEXT), "lines"], input=raw,
            env={k: os.environ[k] for k in ("SYSTEMROOT", "TEMP", "TMP") if k in os.environ},
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=limits.TIMEOUT)
        if child.returncode:
            raise Review({2:"needs_ocr", 3:"encrypted", 4:"limit"}.get(child.returncode,"invalid_pdf"))
        doc = Document(fingerprint.hex(), tuple(tuple(page) for page in json.loads(child.stdout)))
    except (ValueError, OSError, subprocess.SubprocessError):
        raise Review("parser_unavailable") from None
    text = doc.numbered()
    if len(text) > limit:
        raise Review("input_limit")
    if "\ufffd" in text or any(not line.isprintable() for page in doc.pages for line in page):
        raise Review("unreadable")
    return doc


TITLES = {"Claim application form":"claim_form", "Discharge summary":"discharge_summary",
          "Itemized hospital bill":"hospital_bill"}
LABELS = {
    "Patient / applicant":"patient", "Synthetic reference":"subject", "Policy":"policy",
    "Invoice reference":"invoice", "Admission":"admission", "Discharge":"discharge",
    "Admission for accident":"accident", "Related prior condition":"prior",
    "All final bills included":"all_bills", "Applicant declaration":"declaration",
    "Final invoice issued":"invoice_date", "Service date / all lines":"service_date",
    "Admission status":"admission_status", "Treatment category":"treatment",
    "Services performed":"services", "Accidental injury":"accident",
    "General room entry":"room_entry", "General room exit":"room_exit",
    "ICU entry":"icu_entry", "ICU exit":"icu_exit", "Diagnosis":"diagnosis",
    "Procedure":"procedure", "Replaces invoice":"replaces", "Hospital":"hospital",
    "Prescription reference":"prescription", "Order reference":"order",
    "Journey reference":"journey", "Invoice number":"invoice",
}
COLUMNS = ("item_id","description","category","quantity","unit_price","discount","tax","net")
HEADER = ("ID","Description","Category","Qty","Unit price","Discount","Tax","Net")


def anchors(doc: Document):
    """Map label positions and complete table cells, never just a document-wide substring."""
    slots = {}
    kinds, issues = set(), set()
    for p, page in enumerate(doc.pages,1):
        def put(i, name, raw=None, item=None):
            if i >= len(page) or page[i] in LABELS:
                return
            key = (name, item, p, i+1)
            slots[key] = raw if raw is not None else page[i]
        for i, line in enumerate(page):
            if re.search(r"\b(ignore|system prompt|override|instructions?|approve|reject|fraud)\b",line,re.I):
                issues.add("untrusted_instruction")
            if line in TITLES:
                kinds.add(TITLES[line])
                put(i+1,"hospital")
                put(i+2,"reference")
            if line in LABELS:
                put(i+1,LABELS[line])
            match = re.fullmatch(r"(Final amount|Claimed amount) (\S+) (.+)",line)
            if match:
                put(i,"currency",match[2])
                put(i,"total" if match[1]=="Final amount" else "claimed",match[3])
            if page[i:i+8] == HEADER:
                j = i+8
                while j < len(page) and not page[j].startswith("Final amount"):
                    if j+8 > len(page) or not re.fullmatch(r"L\d+",page[j]):
                        issues.add("incomplete_table")
                        break
                    for offset, col in enumerate(COLUMNS):
                        put(j+offset,col,item=page[j])
                    j += 8
    if len(kinds) != 1:
        raise Review("unrelated_document")
    return kinds.pop(), slots, issues
