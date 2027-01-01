"""Only the approved, digest-bound policy PDF can enter this pipeline."""
from dataclasses import dataclass
from hashlib import sha256
import json
import re
from statistics import mean, median

import pymupdf

from app.services.embedding import LIMIT, Provider
from app.services.intake import SOURCE, FIXTURE

PDF = FIXTURE.with_name("CareShield_Hospitalization_Protect_v1.pdf")
MAP = FIXTURE.with_name("clauses.json")
WORDING = FIXTURE.parents[2] / "docs/policy/CARESHIELD_POLICY_V1.md"
CODE = "CSHP-2026"
PIPELINE = "pdf1-clause1-mean1"
ID = re.compile(r"CSHP-V1-\d\d\.\d\d")


@dataclass(frozen=True)
class Clause:
    clause: str
    section: str
    title: str
    page: int
    end_page: int
    start_offset: int
    end_offset: int
    body: str


@dataclass(frozen=True)
class Chunk(Clause):
    position: int
    tokens: int
    retrieval: str
    chunk_key: str
    digest: bytes


def check(ok):
    if not ok:
        raise ValueError("Policy source, coverage or chunk boundary mismatch")


def clean(text):
    return " ".join(text.split())


def extract(raw: bytes) -> tuple[list[str], list[Clause]]:
    check(0 < len(raw) <= 5_000_000 and sha256(raw).digest() == SOURCE)
    mapping = json.loads(MAP.read_bytes())
    check(mapping["sha256"] == SOURCE.hex())
    with pymupdf.open(stream=raw, filetype="pdf") as doc:
        check(not doc.needs_pass and not doc.is_repaired and len(doc) == 16)
        lines = [page.get_text().splitlines() for page in doc]
    check(all(clean(" ".join(page)) for page in lines))
    pages = [clean(" ".join(page)) for page in lines[:2]]
    for num, page in enumerate(lines[2:], 3):
        check(page[:4] == lines[2][:3] + [f"{num:02}"] and "CSHP-2026" in page[1])
        pages.append(clean(" ".join(page[4:])))
    # Compare all ordered words including table cells. Only Markdown syntax is stripped.
    source = WORDING.read_text(encoding="utf8")
    source = source[source.index("## 01 "):]
    words = re.sub(r"(?m)^\|---.*$", "", source).replace("### ", "").replace("## ", "")
    full = " ".join(pages[2:])
    check(full == clean(words.replace("|", " ")))
    clauses = []
    cursor = 0
    for match in re.finditer(r"(?ms)^### (\S+) ([^\n]+)\n(.*?)(?=^##|\Z)", source):
        cid, title, prose = match.groups()
        prefix = source[:match.start()].split("## " + cid[8:10] + " — ")[-1]
        section = prefix.splitlines()[0]
        body = clean(re.sub(r"(?m)^\|---.*$", "", prose).replace("|", " "))
        header = f"{cid} {title} "
        start = full.index(header, cursor) + len(header)
        cursor = start + len(body)
        check(ID.fullmatch(cid) and body and full[start:cursor] == body)
        page, offset = locate(pages, start)
        last, end = locate(pages, cursor-1)
        clauses.append(Clause(cid, section, title, page, last, offset, end+1, body))
    check(len(set(c.clause for c in clauses)) == len(clauses) == 77)
    check(mapping["clauses"] == [dict(clause_id=c.clause, section=c.section,
                                       page_start=c.page, page_end=c.end_page) for c in clauses])
    return pages, clauses


def locate(pages, index):
    for num, page in enumerate(pages[2:], 3):
        if index < len(page):
            return num, index
        index -= len(page) + 1
    raise ValueError("Outside document")


def parts(body, fits):
    while not fits(body):
        ends = [m.end() for m in re.finditer(r"[.!?](?= )", body)]
        length = next((i for i in reversed(ends) if fits(body[:i])), None)
        if not length:
            raise ValueError("Sentence exceeds token budget. Review wording boundaries.")
        yield body[:length]
        body = body[length:].lstrip()
    yield body


def chunks(pages, clauses, provider: Provider) -> list[Chunk]:
    output = []
    for c in clauses:
        header = f"{c.section} | {c.clause} {c.title}\n"
        start = sum(len(p)+1 for p in pages[2:c.page-1]) + c.start_offset
        for part in parts(c.body, lambda s: provider.count(header+s) <= LIMIT):
            page, offset = locate(pages, start)
            last, end = locate(pages, start+len(part)-1)
            text = header + part
            digest = sha256(text.encode()).digest()
            key = sha256(SOURCE + PIPELINE.encode() + digest + str(start).encode()).hexdigest()
            output.append(Chunk(c.clause, c.section, c.title, page, last, offset, end+1,
                                part, len(output), provider.count(text), text, key, digest))
            start += len(part)+1
    check(len({x.chunk_key for x in output}) == len(output))
    for c in clauses:
        check(" ".join(x.body for x in output if x.clause == c.clause) == c.body)
    return output


def stats(items):
    counts = [x.tokens for x in items]
    unique = len(set(x.clause for x in items))
    return dict(chunks=len(items), clauses=unique, minimum=min(counts), maximum=max(counts),
                mean=mean(counts), median=median(counts), multi_page=sum(x.page!=x.end_page for x in items),
                split=sum(sum(x.clause == cid for x in items)>1 for cid in set(x.clause for x in items)))
