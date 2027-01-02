"""Opt-in isolated fresh and populated paths. No external inference."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import sys
from uuid import uuid4

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from fastapi import HTTPException
from sqlalchemy import select, MetaData
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import Base
from app.core.migration_target import SEARCH, EXTRACTION, VERIFICATION, TEST, verified_connection
from app.core.migration_review import inventory
from app.models import ClaimCheck, CheckCitation, ClaimExtraction
from app.services.storage.local import LocalStorage
from app.services.extraction.bundle import extract_bundle
from app.services.verification import service as v
from app.services.retrieval import index_policy, Target
from app.services.auth_service import DEVELOPMENT_SCOPE
from tests.acceptance import run, require, empty_database, upgrade
from tests.retrieval_run import migrate
from tests.test_intake import seed, upload, Upload, Submit, Details, PDF
from tools.extraction import Offline, APPROVED, ROOT


def hashes(conn,names):
    return {n:sorted(conn.exec_driver_sql(
        f"SELECT sha256(convert_to(to_jsonb(r)::text,'UTF8')) FROM {n} r").scalars()) for n in names}


def promote(conn,old,new,names):
    inventory()
    before=hashes(conn,names)
    scripts=ScriptDirectory(str(Path(__file__).resolve().parents[1]/"alembic"))
    ctx=MigrationContext.configure(conn)
    step=scripts.get_revision(new)
    require(ctx.get_current_heads()==(old,) and step.down_revision==old)
    with Operations.context(ctx):
        step.module.upgrade()
    require(conn.exec_driver_sql("UPDATE alembic_version SET version_num=%s WHERE version_num=%s RETURNING version_num",
                                 (new,old)).scalar_one()==new)
    require(ctx.get_current_heads()==(new,) and hashes(conn,names)==before)
    metadata=MetaData(naming_convention=Base.metadata.naming_convention)
    for table in Base.metadata.sorted_tables:
        if new==VERIFICATION or table.name not in ("claim_checks","check_citations"):
            table.to_metadata(metadata)
    require(not compare_metadata(ctx,metadata))
    print(new,"metadata and prior counts preserved",{k:len(v) for k,v in before.items()},flush=True)


def populate(db,folder):
    actors=seed(db,LocalStorage(Path(folder)/"uploads"))
    staff,other,owner,peer,admin=actors
    pid=staff.publish(upload(PDF.read_bytes()))["id"]
    staff.verify(pid)
    require(index_policy(staff,Target(pid,1,DEVELOPMENT_SCOPE),v.embedder))
    row=owner.create(pid)
    cid=row["id"]
    row=owner.edit(cid,Details(version=row["version"],requested_amount="8100.00",
                   treatment_start="2026-03-12",treatment_end="2026-03-13"))
    for kind in APPROVED:
        raw=(ROOT/"samples/claims/DEMO-001"/(kind+".pdf")).read_bytes()
        row=owner.attach(cid,Upload(version=row["version"],kind=kind),upload(raw))
    owner.submit(cid,Submit(version=row["version"],confirm="yes"))
    staff.assign(cid)
    return actors,cid


def scenario(conn,settings,populated):
    empty_database(conn)
    conn.exec_driver_sql("CREATE EXTENSION vector")
    upgrade(conn,True)
    migrate(conn)
    names=set(Base.metadata.tables)-{"claim_checks","check_citations","claim_extractions"}
    with TemporaryDirectory() as tmp, Session(conn,join_transaction_mode="create_savepoint",expire_on_commit=False) as db:
        if populated:
            actors,cid=populate(db,tmp)
        promote(conn,SEARCH,EXTRACTION,names)
        names.add("claim_extractions")
        if populated:
            require(len(extract_bundle(actors[0],cid,1,Offline()).results)==3)
        promote(conn,EXTRACTION,VERIFICATION,names)
        if not populated:
            print("Fresh path verified",flush=True)
            return
        staff,*others=actors
        before=hashes(conn,names)
        for actor,rev in [(a,1) for a in others]+[(staff,2)]:
            try:
                v.verify(actor,cid,rev,publish=True)
            except HTTPException as exc:
                require(exc.status_code in (403,404,409))
            else:
                raise AssertionError()
        key=uuid4()
        with verified_connection(list(TEST),settings) as second:
            v.publication_lock(second,key)
            try:
                v.publication_lock(conn,key)
            except v.Unavailable as exc:
                require(exc.code=="busy")
            else:
                raise AssertionError()
        print("Denied other roles, stale revision and concurrent publication",flush=True)
        save=v.persist
        def abort(*args):
            save(*args)
            raise RuntimeError("rollback")
        with patch.object(v,"persist",abort):
            try:
                v.verify(staff,cid,1,publish=True)
            except RuntimeError as exc:
                require(str(exc)=="rollback")
            else:
                raise AssertionError()
        require(not any(hashes(conn,["claim_checks","check_citations"]).values()))
        events=[]
        report,docs,sources=v.monitored(staff,cid,1,events.append,publish=True)
        require(len(report["checks"])==29 and report["method"]=="Hybrid")
        require(report["amounts"]["reconciled"]=="8100.00" and report["amounts"]["eligible"] is None)
        after=hashes(conn,Base.metadata.tables)
        require(len(after["claim_checks"])==29 and len(after["check_citations"])==events[0]["citations"])
        require(v.monitored(staff,cid,1,events.append,publish=True)[0]==report)
        require(after==hashes(conn,Base.metadata.tables) and before==hashes(conn,names))
        with db.begin():
            require(v.prior_invoice(db,DEVELOPMENT_SCOPE,uuid4(),docs))
            require(not v.prior_invoice(db,DEVELOPMENT_SCOPE,cid,docs))
            require(not v.prior_invoice(db,uuid4(),uuid4(),docs))
            original=db.scalar(select(ClaimExtraction))
            db.add(ClaimExtraction(scope_id=original.scope_id,claim_id=cid,revision=1,
                attempt=2,status="complete",fields=original.fields,input_snapshot=original.input_snapshot,
                retrieved_ids=[],finished_at=original.finished_at,model_version=original.model_version,
                config_version=original.config_version))
        second_report=v.verify(staff,cid,1,publish=True)[0]
        history=hashes(conn,["claim_checks","check_citations"])
        for table,rows in history.items():
            require(set(after[table])<=set(rows) and len(rows)==2*len(after[table]))
        require(second_report["checks"]==report["checks"])
        print("Prior invoice scope and historical attempt preservation passed",flush=True)
        print("Rollback, validation, repeat and immutable records passed",events,flush=True)
    require(not Path(tmp).exists())


if __name__=="__main__":
    if sys.argv[1:] not in (["--fresh"],["--populated"]) or not __debug__:
        raise SystemExit("Choose a temporary rehearsal")
    try:
        run(Settings(),scenario=lambda c,s:scenario(c,s,sys.argv[1]=="--populated"))
    except Exception as exc:
        import traceback
        print(type(exc).__name__,getattr(getattr(exc,"orig",None),"sqlstate",None),
              [(Path(f.filename).name,f.lineno) for f in traceback.extract_tb(exc.__traceback__)
               if "site-packages" not in f.filename])
        raise SystemExit(1) from None
