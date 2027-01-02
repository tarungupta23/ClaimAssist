"""Assigned reviewer, immutable inputs, isolated snapshot persistence only."""
from dataclasses import dataclass
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select, func

from app.models import ClaimRevision, ClaimExtraction as Run
from app.services.intake import Intake, original
from .provider import Provider, process
from .source import Review, parse
from .validation import Result, PROMPT, SCHEMA


@dataclass(frozen=True,repr=False)
class Bundle:
    claim_id: UUID
    revision: int
    attempt: int
    results: dict[UUID,Result]
    failures: dict[UUID,str]


def inputs(flow: Intake, cid: UUID, revision: int):
    flow.actor("reviewer",lock=True)
    row = flow.claim(cid,lock=True)
    if row.status!="submitted" or row.revision!=revision:
        raise HTTPException(409)
    snap = flow.db.scalar(select(ClaimRevision).filter_by(
        claim_id=cid,scope_id=row.scope_id,revision=revision,owner_id=row.applicant_id,
        policy_id=row.policy_id,policy_version=flow.policy(row.policy_id).version))
    if not snap:
        raise HTTPException(409)
    docs = flow.documents(row)
    if not {"hospital_bill","claim_form"} <= {d.kind for d in docs} or len(docs)>7:
        raise HTTPException(409)
    manifest = dict(policy=str(snap.policy_id),version=snap.policy_version,
                    amount=str(snap.amount),start=str(snap.treatment_start),end=str(snap.treatment_end),
                    documents={str(d.id):[d.kind,d.sha256.hex(),d.size_bytes] for d in docs})
    return row.scope_id,manifest,[(d.id,d.kind,original(d)) for d in docs]


def extract_bundle(flow: Intake, cid: UUID, revision: int, provider: Provider) -> Bundle:
    # External export of registered documents has no authorization in Phase 6A.
    if provider.name!="offline":
        raise HTTPException(403)
    db = flow.db
    config = f"{provider.name}/{PROMPT}/{SCHEMA}"
    with db.begin():
        scope, snapshot, documents = inputs(flow,cid,revision)
        last = db.scalar(select(Run).filter_by(scope_id=scope,claim_id=cid,revision=revision)
                         .order_by(Run.attempt.desc()).limit(1).execution_options(populate_existing=True))
        if last and last.status=="running":
            raise HTTPException(409)
        if (last and last.status=="complete" and last.config_version==config
                and last.model_version==provider.model and last.input_snapshot==snapshot
                and set(last.fields)==set(snapshot["documents"])):
            cached = {UUID(k):Result.model_validate(v) for k,v in last.fields.items()}
            if all(cached[did].status=="verified" and cached[did].digest==obj.metadata.sha256.hex()
                   and cached[did].kind==kind for did,kind,obj in documents):
                for _,_,obj in documents:
                    flow.storage.read(obj)
                return Bundle(cid,revision,last.attempt,cached,{})
        number = last.attempt+1 if last else 1
        run = Run(scope_id=scope,claim_id=cid,revision=revision,attempt=number,
                  input_snapshot=snapshot,model_version=provider.model,config_version=config)
        db.add(run)
        db.flush()
        rid = run.id
    results, failures = {},{}
    for did,kind,obj in documents:
        try:
            raw = flow.storage.read(obj)
            if len(raw)!=obj.metadata.size_bytes:
                raise Review("integrity")
            outcome = process(parse(raw,obj.metadata.sha256),kind,provider)
            if outcome.result:
                results[did]=outcome.result
            else:
                failures[did]=outcome.metrics.error
        except Review as exc:
            failures[did]=str(exc)
        except Exception:
            failures[did]="unavailable"
    with db.begin():
        current_scope,current,registered = inputs(flow,cid,revision)
        if current_scope!=scope or current!=snapshot or set(registered)!=set(documents):
            raise HTTPException(409)
        run = db.scalar(select(Run).filter_by(id=rid,scope_id=scope,status="running")
                        .with_for_update().execution_options(populate_existing=True))
        if not run:
            raise HTTPException(409)
        run.fields={str(k):v.model_dump(mode="json") for k,v in results.items()}
        for k,v in failures.items():
            run.fields[str(k)]={"error":v}
        run.retrieved_ids=[]
        run.finished_at=func.clock_timestamp()
        run.status="failed" if failures else "complete"
        run.error_code="document_failure" if failures else None
    return Bundle(cid,revision,number,results,failures)
