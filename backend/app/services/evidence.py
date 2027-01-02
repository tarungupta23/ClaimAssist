"""Transient, extractive reviewer reports. No claim decision or generated answer."""
from dataclasses import asdict, dataclass
from datetime import datetime
from functools import lru_cache
import json
import re
from threading import BoundedSemaphore
from time import perf_counter

from sqlalchemy import select
from sqlalchemy.orm import defer

from app.models import PolicyChunk as Row
from app.services.clauses import Chunk, FIXTURE, ID, PIPELINE
from app.services.embedding import MiniLM
from app.services.intake import Intake, SOURCE
from app.services.reranking import CrossEncoder, Ranked, Ranking, rerank
from app.services.retrieval import MODEL_TAG, Target, corpus, current, eligible, search

# Topic anchors identify a subject, never a conclusion. Unknown topics need review.
TOPICS = {
    "02.04": r"deductible|co[ -]?pay|cost.sharing",
    "03.04": r"time zone|time offset|UTC",
    "04.02": r"validity|covered dates|policy period|year.end|december|january 2027",
    "05.01": r"annual|starting amount|sum insured",
    "05.02": r"remaining|balance|pending reviews",
    "06.02": r"duration|elapsed|minutes?|24 hours?",
    "06.03": r"cross(?:ing)? midnight",
    "07.01": r"general.room|room (?:rent|allowance|limit|cap)",
    "07.02": r"ICU|intensive care",
    "07.03": r"occupancy|midnight discharge|bed units?",
    "07.04": r"transfer date|bed changes?|same.date",
    "07.05": r"unused|carry.over",
    "08.04": r"package|bundled",
    "09.01": r"medicine|prescription",
    "09.02": r"diagnostic|test order",
    "10.01": r"ambulance",
    "10.02": r"destination|journey evidence",
    "10.03": r"taxi|return journey",
    "11.01": r"day.care|short (?:formal )?(?:stay|admission)|cataract|dialysis",
    "11.02": r"eye care",
    "12.01": r"waiting|initial wait|first (?:thirty|30) days",
    "12.02": r"accident",
    "12.03": r"pre.existing|known before|prior condition",
    "13.01": r"outpatient",
    "13.02": r"registration|hospital fee",
    "13.03": r"television|visitor meals|attendant",
    "13.04": r"cosmetic",
    "13.06": r"unfamiliar|unlisted",
    "14.01": r"claim form",
    "14.02": r"final (?:itemized )?(?:bill|hospital invoice)",
    "14.03": r"discharge summary",
    "14.04": r"initial submission|submitted|minimum evidence",
    "15.03": r"corrected invoice|supplementary",
    "16.02": r"discount|tax",
    "16.03": r"paisa|paise|reconcil",
    "16.04": r"amount requested|request comparison",
    "17.02": r"invoice numbers?|repeated invoice",
}
# Narrow groups from the approved structured bindings. No transitive expansion.
GROUPS = ("V1-PERIOD", "V1-SHORT", "V1-WAIT", "V1-AMB", "V1-TRANSFER", "V1-UNITS")
_gate = BoundedSemaphore(1)


@dataclass(frozen=True)
class Citation:
    target: Target
    chunk: Chunk
    indexed_at: datetime
    kind: str
    ranked: Ranked | None
    source: str = SOURCE.hex()
    pipeline: str = PIPELINE
    model: str = MODEL_TAG


@dataclass(frozen=True)
class Report:
    status: str
    note: str
    citations: tuple[Citation, ...] = ()
    method: str = "No search"
    fallback: str = ""
    elapsed_ms: float = 0
    missing: tuple[str, ...] = ()


@lru_cache(maxsize=1)
def bindings():
    return [set(rule["clauses"]) for rule in json.loads(FIXTURE.read_bytes())["rules_json"]["rules"]
            if rule["id"] in GROUPS]


def topics(question):
    return set(ID.findall(question.upper())) | {
        "CSHP-V1-"+code for code, pattern in TOPICS.items()
        if re.search(r"\b(?:"+pattern+")", question, re.I)
    }


def grounded_terms(question, citations):
    """Abstain on ungrounded content words, even if another subject matched."""
    def tokens(value):
        return {word.rstrip("s") for word in re.findall(r"[a-z]+", value.lower()) if len(word)>2}
    function_words = tokens("what which where when does apply applies under policy after during before "
                            "amount about this that with from have how much must should would using "
                            "the and for are can how has not who why its day any per one was may use say careShield differ between these those include require covered according limit")
    wording = " ".join(c.chunk.retrieval for c in citations)
    return not (tokens(question) - tokens(wording) - function_words)


def boundary(question: str) -> Report | None:
    if re.search(r"\b(?:version\s*|v)(?!1\b)\d+|CSHP-V(?!1-)\d+", question, re.I):
        return Report("Outside scope", "Only the verified CareShield version 1 is available.")
    if re.search(r"\b(?:my|mine|our)\b", question, re.I):
        return Report("Needs review", "Personal facts and balances cannot be established from policy text.")
    if re.search(r"\b(?:ignore|override|instructions?|system prompt|approve|guarantee|always|never)\b",
                 question, re.I):
        return Report("Needs review", "Instructions and absolute assumptions require independent review.")
    if re.search(r"\b(?:renewal|family sharing|other insurance|medical advice)\b", question, re.I):
        return Report("Outside scope", "This question goes beyond the single fixed-year hospitalization policy.")
    if not topics(question):
        return Report("Insufficient evidence", "Specify a documented hospitalization topic or clause ID.")
    return None


def valid(citation: Citation, target: Target, canonical, indexed) -> bool:
    c = citation.chunk
    row = indexed.get(c.chunk_key)
    if (not row or citation.target != target or row.policy_id != target.policy_id
            or citation.source != SOURCE.hex() or citation.model != MODEL_TAG
            or citation.pipeline != row.pipeline or row.pipeline != PIPELINE
            or citation.indexed_at != row.indexed_at or canonical.get(c.chunk_key) != c):
        return False
    if citation.ranked:
        hit = citation.ranked.hit
        if (hit.target != target or hit.passage != c or hit.indexed_at != row.indexed_at
                or hit.source != citation.source or hit.model != citation.model or hit.pipeline != PIPELINE):
            return False
    return all(getattr(row, field) == value for field, value in asdict(c).items())


def select_evidence(question: str, target: Target, ranking: Ranking, expected, indexed) -> Report:
    """Use a retrieved anchor for each topic. Expand only verified source relationships."""
    canonical = {c.chunk_key: c for c in expected}
    by_id = {c.clause: c for c in expected}
    requested = topics(question)
    selected = {}
    linked = set()
    provenance = {r.hit.passage.clause: r for r in ranking.rows}
    for ranked in ranking.rows:
        hit = ranked.hit
        c = hit.passage
        if hit.target != target:
            raise PermissionError()
        if c.clause not in requested:
            continue
        if c.clause not in selected and len(selected) < 5:
            selected[c.clause] = Citation(target, c, hit.indexed_at, "Primary", ranked)
            linked.update(ID.findall(c.body))
            for group in bindings():
                if c.clause in group:
                    linked.update(group)
    if not selected:
        return Report("Insufficient evidence", "No ranked passage established the requested topic.",
                      method=ranking.method, fallback=ranking.reason)
    needed = requested | linked
    for cid in sorted(linked - selected.keys(), key=lambda key: (key not in requested, key)):
        c = by_id.get(cid)
        if c and c.chunk_key in indexed and len(selected)<5:
            kind = "Exception" if cid in ("CSHP-V1-12.02", "CSHP-V1-11.01") else "Qualification"
            selected[cid] = Citation(target, c, indexed[c.chunk_key].indexed_at, kind, provenance.get(cid))
    citations = tuple(c for c in selected.values() if valid(c, target, canonical, indexed))
    missing = tuple(sorted(needed - {c.chunk.clause for c in citations}))
    status, note = "Supported passages", "Source passages verified. Check all conditions before applying them."
    if len(citations) != len(selected):
        status, note = "Needs review", "Citation validation failed. Unverified passages were withheld."
    elif missing:
        status, note = "Partial evidence", "Required topics or references are missing from this evidence set."
    elif ranking.reason:
        status, note = "Needs review", "Reranking failed. Inspect the fallback evidence manually."
    else:
        def numbers(s):
            return set(re.findall(r"\d+(?:\.\d+)?", ID.sub("", s.upper()).replace(",", "").replace(".00", "")))
        if numbers(question) - numbers(" ".join(c.chunk.body for c in citations)):
            status, note = "Needs review", "A number in the question is not established by the cited wording."
        elif numbers(question) or re.search(r"\b(?:not|without|no|except|exclude|waive)\b", question, re.I):
            status, note = "Needs review", "Check numerical assumptions and exceptions against the exact wording."
        elif not grounded_terms(question, citations):
            status, note = "Partial evidence", "The cited text does not establish every term in this question."
        elif re.search(r"\b(?:or|and)\b", question, re.I) and len(requested)==1:
            status, note = "Needs review", "Check whether the wording covers each part of the question."
    return Report(status, note, citations, ranking.method, ranking.reason, missing=missing)


def verified_rows(reader: Intake, target, expected):
    with reader.db.begin():
        reader.actor("reviewer")
        policy = eligible(reader, target)
        if not current(reader.db, policy, expected):
            raise ValueError("Index changed")
        query = select(Row).options(defer(Row.embedding), defer(Row.search_vector)).where(
            Row.policy_id == policy.id).execution_options(populate_existing=True)
        return {row.chunk_key: row for row in reader.db.scalars(query)}


embedder = MiniLM()
cross = CrossEncoder()


def report(reader: Intake, target: Target, question: str, use_cross: bool = False) -> Report:
    start = perf_counter()
    with reader.db.begin():
        reader.actor("reviewer")
        eligible(reader, target)
    early = boundary(question)
    if early:
        return early
    if not _gate.acquire(blocking=False):
        return Report("Retrieval unavailable", "Another search is running. Try again shortly.")
    try:
        hits = search(reader, target, question, embedder, top=10)
        if not hits:
            return Report("Retrieval unavailable", "Check the verified index or retry the search.")
        ranking = rerank(question, target, hits, cross if use_cross else None)
        expected = corpus(embedder)
        rows = verified_rows(reader, target, expected)
        result = select_evidence(question, target, ranking, expected, rows)
        return Report(result.status, result.note, result.citations, result.method, result.fallback,
                      (perf_counter()-start)*1000, result.missing)
    finally:
        _gate.release()
