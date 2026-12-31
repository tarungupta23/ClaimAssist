"""Generate or independently verify the approved policy and physical page map."""
import hashlib
import json
import re
import sys
from collections import Counter

import pymupdf
from reportlab.lib.utils import simpleSplit

from app.schemas.policy import load_policy
from tools.layout import BLUE, H, NAVY, PALE, ROOT, SAMPLES, TEAL, W, WHITE, Sheet

DIR = SAMPLES / "policies"
PDF = DIR / "CareShield_Hospitalization_Protect_v1.pdf"
MAP = DIR / "clauses.json"
SOURCE = ROOT / "docs/policy/CARESHIELD_POLICY_V1.md"
GROUPS = [(1,), (2,), (3,), (4, 5), (6,), (7,), (8, 9), (10, 11),
          (12,), (13,), (14, 15), (16, 17), (18, 19), (20,)]
SECTIONS = re.split(r"(?m)^## ", SOURCE.read_text(encoding="utf8"))


def draw_section(sheet, section, y, size, gap, paint):
    heading, *parts = section.split("### ")
    if paint:
        sheet.text(40, y, heading.strip(), 17, BLUE, "Bold")
    y += 27
    for part in parts:
        title, body = part.strip().split("\n", 1)
        code, name = title.split(" ", 1)
        if paint:
            sheet.text(40, y, code, 9, TEAL, "Bold")
            sheet.text(154, y, name, 11.5, NAVY, "Bold")
        y += size + 7
        for line in body.splitlines():
            if line.startswith("|---"):
                continue
            if line.startswith("|"):
                cells = [x.strip() for x in line.strip("|").split("|")]
                header = cells[0] == "Benefit"
                widths = (155, 205, 155)
                face = "Bold" if header else "Body"
                columns = [simpleSplit(v, face, 9, w-14) for v, w in zip(cells, widths, strict=True)]
                height = max(map(len, columns))*12 + 10
                if paint:
                    sheet.box(40, y-10, 515, height-1, NAVY if header else PALE)
                    for x, col in zip((47, 202, 407), columns):
                        for j, val in enumerate(col):
                            sheet.text(x, y+4+j*12, val, 9, WHITE if header else NAVY, face)
                y += height
            elif line:
                for val in simpleSplit(line, "Body", size, 515):
                    if paint:
                        sheet.text(40, y, val, size)
                    y += size*1.37
        y += gap
    return y+12


def generate():
    s = Sheet(PDF, "CareShield Hospitalization Protect | CSHP-2026")
    s.box(0, 0, W, H, NAVY)
    for i in range(14):
        s.c.setStrokeColorRGB(.07, .38+i*.014, .53)
        s.c.circle(535, 690, 75+10*i, stroke=1)
    s.box(40, 54, 12, 12, "#47DFCB")
    s.text(63, 66, "CareShield Demo Insurance", 14, WHITE, "Bold")
    s.text(40, 229, "INDIVIDUAL HOSPITALIZATION INSURANCE", 11, "#75E3D6", "Bold")
    for j, name in enumerate(("CareShield", "Hospitalization", "Protect")):
        s.text(37, 303+58*j, name, 48, WHITE, "Bold")
    s.box(40, 473, 515, 105, BLUE)
    s.text(58, 505, "CSHP-2026    /    VERSION 1", 12, WHITE, "Bold")
    s.text(58, 548, "01 JAN 2026   —   31 DEC 2026", 20, WHITE)
    notice = SECTIONS[0].split("**")[-1].strip()
    for i, line in enumerate(simpleSplit(notice, "Body", 11, 495)):
        s.text(40, 697+17*i, line, 11, WHITE)
    s.text(40, 808, "SYNTHETIC DEMONSTRATION     /     POLICY WORDING", 10, "#75E3D6")
    s.text(535, 808, "01", 10, WHITE)
    s.c.showPage()
    s.frame("CSHP-2026   /   VERSION 1", "02")
    s.text(40, 105, "Contents", 28, NAVY, "Bold")
    for page, group in enumerate(GROUPS, 3):
        for i in group:
            y = 116+i*31
            if i % 2:
                s.box(40, y-20, 515, 31, PALE)
            s.text(51, y, SECTIONS[i].splitlines()[0], 11)
            s.text(515, y, f"{page:02}", 11, TEAL, "Bold")
    s.c.showPage()
    for page, group in enumerate(GROUPS, 3):
        s.frame("CSHP-2026   /   VERSION 1", f"{page:02}")

        def layout(size, gap, paint=False):
            y = 88
            for i in group:
                y = draw_section(s, SECTIONS[i], y, size, gap, paint)
            return y-gap-12

        size = next(n/4 for n in range(52, 35, -1) if layout(n/4, 9) < 777)
        gap = min(42, 9+(777-layout(size, 9))/(sum(SECTIONS[i].count("###") for i in group)-1))
        layout(size, gap, True)
        s.c.showPage()
    s.c.save()


def check(condition, message):
    if not condition:
        raise ValueError(message)


def verify(write=False):
    policy = load_policy((DIR/"policy.json").read_bytes())
    check(0 < PDF.stat().st_size <= 5_000_000, "Policy size")
    mapping = []
    with pymupdf.open(PDF) as doc:
        check(not doc.needs_pass and len(doc) == len(GROUPS)+2, "Page count")
        pages = [p.get_text().splitlines() for p in doc]
    check(all(lines for lines in pages), "Empty page")
    for page, group in enumerate(GROUPS, 3):
        lines = pages[page-1]
        check(lines[1].startswith("CSHP-2026") and lines[3] == f"{page:02}", "Furniture")
        actual = lines[4:]
        expected = "".join(SECTIONS[i] for i in group)
        words = re.sub(r"(?m)^\|---.*$", "", expected.replace("### ", "")).replace("|", " ")
        check(Counter(words.split()) == Counter(" ".join(actual).split()), f"Text mismatch page {page}")
        # Match prose in order, allowing line wrapping and multi-column table extraction.
        flat = " ".join(" ".join(actual).split())
        for prose in words.splitlines():
            if prose.strip():
                check(" ".join(prose.split()) in flat, f"Reading order page {page}")
        for line in actual:
            if line in [SECTIONS[i].splitlines()[0] for i in group]:
                section = line[5:]
            if re.fullmatch(r"CSHP-V1-\d\d\.\d\d", line) and line.startswith("CSHP-V1-"+section_number(section)):
                mapping.append(dict(clause_id=line, section=section, page_start=page, page_end=page))
            elif mapping and line not in [SECTIONS[i].splitlines()[0] for i in group]:
                mapping[-1]["page_end"] = page
    ids = [item["clause_id"] for item in mapping]
    source = re.findall(r"(?m)^### (\S+)", SOURCE.read_text(encoding="utf8"))
    check(ids == source and len(set(ids)) == 77, "Clause order")
    check(set(ids) == {c for r in policy.rules_json.rules for c in r.clauses}, "Bindings")
    for value in [policy.limit_amount, *policy.rules_json.limits.model_dump().values()]:
        check(f"INR {value:,.2f}" in " ".join(pages[3]), "Schedule")
    result = dict(sha256=hashlib.sha256(PDF.read_bytes()).hexdigest(), clauses=mapping)
    if write:
        MAP.write_text(json.dumps(result, indent=2)+"\n", encoding="utf8")
    check(json.loads(MAP.read_text()) == result, "Stale page map")
    print(len(pages), PDF.stat().st_size, result["sha256"])


def section_number(title):
    return next(t[:2] for t in SECTIONS[1:] if t.splitlines()[0][5:] == title)


if __name__ == "__main__":
    build = sys.argv[1:] == ["--generate"]
    if build:
        generate()
    verify(build)
