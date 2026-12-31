"""Only the verified disposable branch. All fixture changes roll back."""
from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import delete, insert, select, update
from sqlalchemy.exc import DBAPIError

from app.core.config import Settings
from app.core.migration_target import verified_connection
from app.models import Claim, ClaimDocument, Policy, User
from tests.test_postgres_live import account, assert_empty, live_arguments


@pytest.fixture(scope="module")
def fixture(request):
    target = live_arguments(request.config.getoption("--live-target"))
    with verified_connection(target, Settings()) as db:
        assert_empty(db)
        outer = db.get_transaction()
        assert outer and outer.is_active
        try:
            yield setup(db)
        finally:
            outer.rollback()
    with verified_connection(target, Settings(), read_only=True) as final:
        assert_empty(final)


def setup(db):
    scope = uuid4()
    owner, peer, other = account(scope), account(scope), account(uuid4())
    peer["role"] = "reviewer"
    for user in (owner, peer, other):
        db.execute(insert(User).values(**user))
    day = date(2026, 1, 1)
    policy = dict(version=1, title="Synthetic fixture", valid_from=day, valid_to=day,
                  limit_amount=Decimal("123.45"), rules_json={}, source_hash=bytes(32), size_bytes=1)
    published = dict(policy, index_status="ready", verified_by=peer["id"],
                     verified_at=datetime.now(timezone.utc), embedding_model="fixture", dimension=1)
    pid = db.scalar(insert(Policy).values(**published).returning(Policy.id))
    draft = dict(scope_id=scope, applicant_id=owner["id"], policy_id=pid)
    row = db.execute(insert(Claim).values(**draft).returning(Claim.status, Claim.revision)).one()
    assert tuple(row) == ("draft", 1)
    claim = dict(draft, reviewer_id=peer["id"], status="submitted", requested_amount=Decimal("10.01"),
                 treatment_start=day, treatment_end=day, submitted_at=datetime.now(timezone.utc))
    cid = db.scalar(insert(Claim).values(**claim).returning(Claim.id))
    document = dict(scope_id=scope, claim_id=cid, revision=1, kind="hospital_bill",
                    size_bytes=5000000, sha256=bytes(32), invoice_normalized="FIXTURE")
    for kind in ("hospital_bill", "hospital_bill", "claim_form"):
        db.execute(insert(ClaimDocument).values(**dict(document, kind=kind)))
    db.execute(update(Claim).where(Claim.id == cid).values(revision=2))
    db.execute(insert(ClaimDocument).values(**dict(document, revision=2, kind="discharge_summary")))
    return db, policy, claim, document, other


def test_history(fixture):
    db, _, claim, document, _ = fixture
    assert sorted(db.scalars(select(ClaimDocument.revision))) == [1, 1, 1, 2]
    assert db.scalar(select(Claim.requested_amount).where(Claim.id == document["claim_id"])) == Decimal("10.01")
    assert list(db.scalars(select(Claim.policy_id))) == [claim["policy_id"]] * 2
    assert len(set(db.scalars(select(ClaimDocument.storage_key)))) == 4


@pytest.mark.parametrize("table,field,value,expected", [
    (Policy,"version",1,"uq_policies_version"),
    (Policy,"version",0,"ck_policies_version"),
    (Policy,"title","  ","ck_policies_title"),
    (Policy,"valid_to",date(2025,1,1),"ck_policies_dates"),
    (Policy,"rules_json",[],"ck_policies_rules"),
    (Policy,"index_status","unknown","ck_policies_status"),
    (Policy,"index_status","ready","ck_policies_ready"),
    (Policy,"dimension",3,"ck_policies_embedding"),
    (Policy,"verified_at",datetime.now(timezone.utc),"ck_policies_verification"),
    (Policy,"source_hash",bytes(31),"ck_policies_digest"),
    (Policy,"size_bytes",0,"ck_policies_size"),
    (Claim,"status","unknown","ck_claims_status"),
    (Claim,"reason_code","arbitrary","ck_claims_reason"),
    (Claim,"revision",0,"ck_claims_revision"),
    (Claim,"policy_id",uuid4(),"fk_claims_policy_id_policies"),
    (Claim,"submitted_at",None,"ck_claims_submitted"),
    (Claim,"requested_amount",None,"ck_claims_submitted"),
    (Claim,"treatment_end",None,"ck_claims_dates"),
    (Claim,"treatment_end",date(2025,1,1),"ck_claims_dates"),
    (ClaimDocument,"kind","other","ck_claim_documents_kind"),
    (ClaimDocument,"size_bytes",5000001,"ck_claim_documents_size"),
    (ClaimDocument,"sha256",bytes(33),"ck_claim_documents_digest"),
    (ClaimDocument,"invoice_normalized","  ","ck_claim_documents_invoice"),
    (ClaimDocument,"revision",0,"ck_claim_documents_revision"),
    (ClaimDocument,"claim_id",uuid4(),"fk_claim_documents_scope_id_claim_id_claims"),
    (ClaimDocument,"scope_id",uuid4(),"fk_claim_documents_scope_id_claim_id_claims"),
    *[(table, field, Decimal(amount), state)
      for table, field in [(Policy,"limit_amount"),(Claim,"requested_amount")]
      for amount,state in [("0","23514"),("-1","23514"),("NaN","23514"),
                           ("Infinity","22003"),("-Infinity","22003")]],
])
def test_invalid(fixture, table, field, value, expected):
    db, policy, claim, document, _ = fixture
    data = {Policy:dict(policy, version=2), Claim:claim, ClaimDocument:document}[table]
    reject(db, insert(table).values(**(data | {field:value})), expected)


def reject(db, statement, expected):
    with pytest.raises(DBAPIError) as error, db.begin_nested():
        db.execute(statement)
    original = error.value.orig
    assert expected in (original.sqlstate, original.diag.constraint_name)


@pytest.mark.parametrize("case", ["applicant", "reviewer", "self", "verified", "settled", "declined"])
def test_assignment(fixture, case):
    db, _, claim, _, other = fixture
    if case == "self":
        values, name = dict(reviewer_id=claim["applicant_id"]), "ck_claims_self_review"
    elif case in ("applicant", "reviewer"):
        values = {case+"_id": other["id"]}
        name = "fk_claims_scope_id_"+case+"_id_users"
    else:
        values, name = dict(status=case, reviewer_id=None), "ck_claims_reviewer"
    reject(db, insert(Claim).values(**(claim | values)), name)


@pytest.mark.parametrize("table", [User, Policy, Claim])
def test_restrict(fixture, table):
    db, _, claim, document, _ = fixture
    key = {User:claim["applicant_id"], Policy:claim["policy_id"], Claim:document["claim_id"]}[table]
    reject(db, delete(table).where(table.id == key), "23001")
