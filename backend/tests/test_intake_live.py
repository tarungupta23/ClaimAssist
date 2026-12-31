"""One rollback-only end-to-end service test. Never use development."""
from tempfile import TemporaryDirectory
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.migration_target import verified_connection
from app.schemas.intake import Details, Submit, Upload
from app.services.storage.local import LocalStorage
from tests.test_intake import seed, upload
from tests.test_postgres_live import assert_empty, live_arguments
from tools.claims import CASES, KINDS, SAMPLES
from tools.policy import PDF


def exercise(db, folder):
    staff, alternate, owner, peer, admin = seed(db, LocalStorage(folder/"uploads"))
    pid = staff.publish(upload(PDF.read_bytes()))["id"]
    assert owner.catalogue() == []
    staff.verify(pid)
    assert owner.catalogue()[0]["index_status"] == "pending"
    assert owner.policy_detail(pid, True) == PDF.read_bytes()
    for case in CASES:
        c = owner.create(pid)
        cid = c["id"]
        c = owner.edit(cid, Details(version=c["version"], requested_amount=case["requested"],
                                    treatment_start=case["admission"][:10],
                                    treatment_end=case["discharge"][:10]))
        for kind in KINDS:
            raw = (SAMPLES/"claims"/case["id"]/(kind+".pdf")).read_bytes()
            c = owner.attach(cid, Upload(version=c["version"], kind=kind), upload(raw))
            did = next(d["id"] for d in c["documents"] if d["kind"] == kind)
            assert owner.retrieve(cid, did)[0] == raw
        assert not c["missing"]
        owner.submit(cid, Submit(version=c["version"], confirm="yes"))
        assert staff.listing(True)["counts"]["available"] == 1
        with pytest.raises(HTTPException):
            staff.detail(cid)
        staff.assign(cid)
        assert staff.retrieve(cid, did)[0] == raw
        for denied in (peer, alternate, admin):
            with pytest.raises(HTTPException):
                denied.retrieve(cid, did)
    assert owner.listing()["counts"]["pending"] == 3
    assert peer.listing()["total"] == 0
    assert staff.listing(True)["counts"]["assigned"] == 3


def test_intake_live(request):
    target = live_arguments(request.config.getoption("--live-target"))
    settings = Settings()
    stage = "branch guard"
    try:
        with verified_connection(target, settings) as conn:
            assert_empty(conn)
            outer = conn.get_transaction()
            assert outer and outer.is_active
            stage = "workflow"
            try:
                with TemporaryDirectory() as directory:
                    with Session(conn, join_transaction_mode="create_savepoint", expire_on_commit=False) as db:
                        exercise(db, Path(directory))
                assert not Path(directory).exists()
            finally:
                assert outer.is_active
                outer.rollback()
    except Exception as exc:
        import traceback
        print(stage, type(exc).__name__, [x.lineno for x in traceback.extract_tb(exc.__traceback__)
                                        if x.filename.endswith("test_intake_live.py")])
        pytest.fail("Isolated integration failed", pytrace=False)
    finally:
        if stage == "workflow":
            try:
                with verified_connection(target, settings, read_only=True) as final:
                    assert_empty(final)
                    print("Final users sessions audits policies claims documents: 0 0 0 0 0 0")
            except Exception:
                pytest.fail("Cleanup verification unavailable", pytrace=False)
