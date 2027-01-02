"""Explicit disposable PostgreSQL rehearsal. No provider traffic."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import Base
from app.core.migration_target import SEARCH, EXTRACTION
from app.core.migration_review import inventory
from app.models import ClaimExtraction, Claim
from app.services.storage.local import LocalStorage
from app.services.extraction.bundle import extract_bundle
from tests.acceptance import run, require, empty_database, upgrade
from tests.retrieval_run import migrate, fingerprints
from tests.test_intake import seed, draft, upload, Upload, Submit
from tools.extraction import Offline, APPROVED, ROOT


def scenario(conn,_):
    empty_database(conn)
    conn.exec_driver_sql("CREATE EXTENSION vector")
    upgrade(conn,True)
    migrate(conn)
    before = fingerprints(conn)
    inventory()
    context=MigrationContext.configure(conn)
    scripts=ScriptDirectory(str(Path(__file__).resolve().parents[1]/"alembic"))
    step=scripts.get_revision(EXTRACTION)
    require(context.get_current_heads()==(SEARCH,) and step.down_revision==SEARCH)
    with Operations.context(context):
        step.module.upgrade()
    require(conn.exec_driver_sql("UPDATE alembic_version SET version_num=%s WHERE version_num=%s RETURNING version_num",
                                 (EXTRACTION,SEARCH)).scalar_one()==EXTRACTION)
    require(context.get_current_heads()==(EXTRACTION,) and fingerprints(conn)==before)
    from sqlalchemy import MetaData
    previous = MetaData(naming_convention=Base.metadata.naming_convention)
    for table in Base.metadata.sorted_tables:
        if table.name not in {"claim_checks","check_citations"}:
            table.to_metadata(previous)
    require(not compare_metadata(context,previous))
    print("Extraction revision and full metadata passed",flush=True)
    with TemporaryDirectory() as tmp, Session(conn,join_transaction_mode="create_savepoint",
                                             expire_on_commit=False) as db:
        actors=seed(db,LocalStorage(Path(tmp)/"uploads"))
        staff,other,owner,peer,admin=actors
        row=draft(actors)
        cid=row["id"]
        for kind in APPROVED:
            raw=(ROOT/"samples/claims/DEMO-001"/(kind+".pdf")).read_bytes()
            row=owner.attach(cid,Upload(version=row["version"],kind=kind),upload(raw))
        owner.submit(cid,Submit(version=row["version"],confirm="yes"))
        staff.assign(cid)
        for actor,rev in [(other,1),(owner,1),(peer,1),(admin,1),(staff,2)]:
            try:
                extract_bundle(actor,cid,rev,Offline())
            except HTTPException as exc:
                require(exc.status_code in (403,404,409))
            else:
                raise AssertionError()
        before=fingerprints(conn)
        class Broken(Offline):
            model="fault-double"
            def extract(self,doc,metrics):
                if metrics.kind=="hospital_bill":
                    raise TimeoutError()
                return super().extract(doc,metrics)
        partial=extract_bundle(staff,cid,1,Broken())
        require(len(partial.results)==2 and len(partial.failures)==1)
        result=extract_bundle(staff,cid,1,Offline())
        require(len(result.results)==3 and not result.failures and result.attempt==2)
        require(extract_bundle(staff,cid,1,Offline())==result)
        with db.begin():
            require(db.get(Claim,cid).status=="submitted")
            require(list(db.scalars(select(ClaimExtraction.status).order_by(ClaimExtraction.attempt)))
                    ==["failed","complete"])
        require(before==fingerprints(conn))
    require(not Path(tmp).exists())
    print("Authorization, revision, partial failure, persistence, reuse and preservation passed")


if __name__=="__main__":
    if sys.argv[1:]!=["--isolated-postgres"] or not __debug__:
        raise SystemExit("Explicit temporary test required")
    try:
        run(Settings(),scenario=scenario)
    except Exception as exc:
        import traceback
        print(type(exc).__name__,getattr(getattr(exc,"orig",None),"sqlstate",None),
              [(Path(f.filename).name,f.lineno) for f in traceback.extract_tb(exc.__traceback__)
               if "site-packages" not in f.filename])
        raise SystemExit(1) from None
