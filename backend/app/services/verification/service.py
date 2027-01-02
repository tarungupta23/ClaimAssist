"""One publication per extraction. Lock only for snapshot and final publication."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from time import perf_counter
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import defer

from app.models import ClaimCheck, CheckCitation, ClaimExtraction, ClaimDocument, PolicyChunk
from app.services.evidence import Citation, valid, embedder, cross
from app.services.extraction.bundle import inputs
from app.services.extraction.source import parse, Review
from app.services.storage.base import StorageError
from app.services.extraction.validation import PROMPT, SCHEMA, Fact, Output, Result, validate
from app.services.intake import Intake
from app.services.reranking import rerank
from app.services.retrieval import Target, corpus, current, eligible, search
from .rules import Case, BINDINGS, ENGINE, evaluate


class Unavailable(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True,repr=False)
class Snapshot:
    target: Target
    run: UUID
    manifest: dict
    fields: dict
    documents: tuple
    owner: UUID
    config: str
    model: str
    failed: bool


def snapshot(flow, cid, revision):
    scope, data, docs = inputs(flow,cid,revision)
    row = flow.claim(cid)
    if (row.requested_amount!=Decimal(data["amount"]) or str(row.treatment_start)!=data["start"]
            or str(row.treatment_end)!=data["end"]):
        raise Unavailable("stale")
    db = flow.db
    if not db.scalar(text("SELECT to_regclass('public.check_citations') IS NOT NULL")):
        raise Unavailable("schema_pending")
    run = db.scalar(select(ClaimExtraction).filter_by(scope_id=scope,claim_id=cid,revision=revision)
                    .order_by(ClaimExtraction.attempt.desc()).limit(1).execution_options(populate_existing=True))
    if not run or run.status=="running":
        raise Unavailable("missing_extraction")
    if (run.input_snapshot!=data or run.config_version!=f"offline/{PROMPT}/{SCHEMA}"
            or run.model_version!="template-double-v1" or not run.fields
            or set(run.fields)!=set(data["documents"])):
        raise Unavailable("stale")
    return Snapshot(Target(row.policy_id,data["version"],scope),run.id,data,run.fields,
                    tuple(sorted(docs,key=lambda d:str(d[0]))),row.applicant_id,
                    run.config_version,run.model_version,run.status=="failed")


def revalidate(flow, snap):
    results = {}
    for did,kind,obj in snap.documents:
        raw = flow.storage.read(obj)
        if len(raw)!=obj.metadata.size_bytes:
            raise Unavailable("integrity")
        data = snap.fields[str(did)]
        if snap.failed and set(data)=={"error"}:
            continue
        stored = Result.model_validate(data)
        doc = parse(raw,obj.metadata.sha256)
        facts = [Fact.model_validate(f.model_dump(include=set(Fact.model_fields))) for f in stored.fields]
        checked = validate(doc,kind,Output(kind=stored.kind,facts=facts))
        if checked!=stored:
            raise Unavailable("stale")
        results[did]=checked
    return results


def mapped(target, expected, rows):
    canonical = {c.chunk_key:c for c in expected}
    sources = {}
    required = {cid for rule in BINDINGS.values() for cid in rule.clauses}
    for c in expected:
        row = rows.get(c.chunk_key)
        if not row or not valid(Citation(target,c,row.indexed_at,"Rule",None),target,canonical,rows):
            raise Unavailable("invalid_citation")
        if c.clause in sources:
            raise Unavailable("invalid_citation")
        sources[c.clause]=c
    if not required <= sources.keys():
        raise Unavailable("invalid_citation")
    return sources


def source_map(flow,target,expected):
    policy = eligible(flow,target)
    if not current(flow.db,policy,expected):
        raise Unavailable("invalid_citation")
    query = select(PolicyChunk).options(defer(PolicyChunk.embedding),defer(PolicyChunk.search_vector)).where(
        PolicyChunk.policy_id==target.policy_id).execution_options(populate_existing=True)
    return mapped(target,expected,{c.chunk_key:c for c in flow.db.scalars(query)})


def related(flow,target,use_cross):
    question = "What evidence verifies a final hospital invoice, discharge summary and requested amount?"
    try:
        hits = search(flow,target,question,embedder,top=10)
        if hits:
            ranked = rerank(question,target,hits,cross if use_cross else None)
            return ranked.method,[r.hit.passage.clause for r in ranked.rows]
    except (ValueError,RuntimeError,TimeoutError,ImportError):
        pass
    return "Context unavailable",[]


def existing(db,snap,sources):
    checks = list(db.scalars(select(ClaimCheck).filter_by(run_id=snap.run,scope_id=snap.target.scope)))
    if not checks:
        return None
    if {c.rule_code for c in checks}!=BINDINGS.keys():
        raise Unavailable("stale")
    links = list(db.scalars(select(CheckCitation).where(CheckCitation.check_id.in_([c.id for c in checks]))
                            .order_by(CheckCitation.position)))
    report = {}
    for c in checks:
        rule = BINDINGS[c.rule_code]
        expected = [(i,snap.target.policy_id,sources[k].chunk_key,sources[k].digest.hex())
                    for i,k in enumerate(rule.clauses,1)]
        actual = [(r.position,r.policy_id,r.chunk_key,r.digest) for r in links if r.check_id==c.id
                  and r.scope_id==snap.target.scope]
        if (actual!=expected or c.engine!=ENGINE or c.detail["finding"]["clauses"]!=rule.clauses):
            raise Unavailable("invalid_citation")
        if c.rule_code=="V1-REVIEW":
            report = dict(c.detail["summary"])
    report["checks"]={c.rule_code:c.detail["finding"] for c in checks}
    if any(c.detail["finding"]["result"]!=c.result for c in checks):
        raise Unavailable("stale")
    return report


def publication_lock(db,run):
    key=int.from_bytes(run.bytes[:8],"big",signed=True)
    if not db.scalar(text("SELECT pg_try_advisory_xact_lock(:key)"),{"key":key}):
        raise Unavailable("busy")


def persist(db,snap,report,sources):
    publication_lock(db,snap.run)
    checks = []
    for code,finding in report["checks"].items():
        payload={"finding":finding}
        if code=="V1-REVIEW":
            payload["summary"]={k:v for k,v in report.items() if k!="checks"}
        checks.append(ClaimCheck(run_id=snap.run,scope_id=snap.target.scope,engine=ENGINE,rule_code=code,
                                 result=finding["result"],kind=finding["kind"],severity=finding["severity"],
                                 detail=payload))
    db.add_all(checks)
    db.flush()
    for c in checks:
        for pos,key in enumerate(BINDINGS[c.rule_code].clauses,1):
            src=sources[key]
            db.add(CheckCitation(scope_id=snap.target.scope,check_id=c.id,policy_id=snap.target.policy_id,
                                 position=pos,chunk_key=src.chunk_key,digest=src.digest.hex()))
    db.flush()


def prior_invoice(db,scope,cid,docs):
    # Compare verified bill identifiers only. Return a boolean, never an adjacent case.
    keys = [f.value.strip().lower() for d in docs.values() if d.kind=="hospital_bill"
            for f in d.fields if f.name=="invoice" and f.state=="verified" and f.value]
    if not keys:
        return False
    return db.scalar(text("""
        SELECT EXISTS (
          SELECT 1 FROM claim_extractions e
          JOIN claims c ON c.id=e.claim_id AND c.scope_id=e.scope_id AND c.revision=e.revision
          CROSS JOIN LATERAL jsonb_each(e.fields) d
          CROSS JOIN LATERAL jsonb_array_elements(d.value->'fields') f
          WHERE e.scope_id=:scope AND e.claim_id<>:cid AND e.status='complete'
            AND d.value->>'kind'='hospital_bill' AND f->>'name'='invoice'
            AND f->>'state'='verified' AND lower(trim(f->>'value'))=ANY(:keys))
    """),dict(scope=scope,cid=cid,keys=keys))


def verify(flow: Intake,cid: UUID,revision: int,*,publish=False,use_cross=False):
    db=flow.db
    with db.begin():
        snap=snapshot(flow,cid,revision)
    try:
        docs=revalidate(flow,snap)
        expected=corpus(embedder)
    except (Review,StorageError,ValueError,RuntimeError,ImportError):
        raise Unavailable("integrity") from None
    with db.begin():
        if snapshot(flow,cid,revision)!=snap:
            raise Unavailable("stale")
        sources=source_map(flow,snap.target,expected)
        prior=existing(db,snap,sources)
        if prior:
            return prior,docs,sources
        if not publish:
            raise Unavailable("not_run")
    method,context=related(flow,snap.target,use_cross)
    data=snap.manifest
    with db.begin():
        if snapshot(flow,cid,revision)!=snap:
            raise Unavailable("stale")
        sources=source_map(flow,snap.target,expected)
        prior=existing(db,snap,sources)
        if prior:
            return prior,docs,sources
        # Scoped existence only. Never disclose a matching claim or applicant.
        previous=select(ClaimDocument.id).where(ClaimDocument.scope_id==snap.target.scope,
            ClaimDocument.claim_id!=cid,ClaimDocument.sha256.in_([o.metadata.sha256 for _,_,o in snap.documents]))
        case=Case(cid,revision,snap.run,Decimal(data["amount"]),date.fromisoformat(data["start"]),
                  date.fromisoformat(data["end"]),docs,repeated=bool(db.scalar(previous.limit(1))),failed=snap.failed,
                  invoice_seen=prior_invoice(db,snap.target.scope,cid,docs))
        result=evaluate(case)
        result.update(context=[k for k in context if k in sources],method=method,
                      revision=revision,policy_version=snap.target.version,provider=snap.model)
        persist(db,snap,result,sources)
        return result,docs,sources


def monitored(flow,cid,revision,sink,**options):
    start=perf_counter()
    event=dict(engine=ENGINE,status="processing_failure",checks=0,unresolved=0,citations=0)
    try:
        report,docs,sources=verify(flow,cid,revision,**options)
        rows=list(report["checks"].values())
        event.update(status=report["status"],checks=len(rows),unresolved=sum(r["result"]!="pass" for r in rows),
                     categories=sorted({r["kind"] for r in rows}),citations=sum(len(r["clauses"]) for r in rows))
        return report,docs,sources
    except Unavailable as exc:
        event["status"]=exc.code
        raise
    finally:
        event["duration_ms"]=round((perf_counter()-start)*1000)
        sink(event)
