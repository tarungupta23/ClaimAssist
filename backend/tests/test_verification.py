"""Development cases and independent boundary expectations. No external providers."""
from dataclasses import replace
from datetime import date,datetime,timedelta
from decimal import Decimal as D
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.routers import verification as web
from app.services.verification import service as v
from app.services.verification.finance import Charge, calculate, threshold, sufficient, occupies
from app.services.verification.rules import RULES, BINDINGS, evaluate, duration, wait
from tests.test_intake import flows, draft, Upload, Submit, upload
from tests.test_evidence import workspace, sample
from tools.verification import LABELS,scenario


@pytest.mark.parametrize("name,code,state,eligible",LABELS)
def test_case(name,code,state,eligible):
    r=evaluate(scenario(name))
    assert r["checks"]["V1-"+code]["result"]==state
    assert r["amounts"]["eligible"]==eligible
    assert len(r["checks"])==len(BINDINGS)==29
    assert all(c["clauses"] and c["reason"] for c in r["checks"].values())
    assert r["checks"]["V1-REVIEW"]["result"]=="unknown"


@pytest.mark.parametrize("request_amount,eligible,expected",[
    ("24999.99","24999.99",True),("25000.00","25000.00",True),("25000.01","25000.01",False),
    ("28000","23000",False),("16000",None,None),("16000","0",False),("1","2",False)])
def test_cap(request_amount,eligible,expected):
    assert threshold(D(request_amount),D(eligible) if eligible else None) is expected


@pytest.mark.parametrize("value",[D("-1"),D("1.001"),D("NaN"),D("Infinity"),1.0])
def test_bad_money(value):
    with pytest.raises(ValueError):
        threshold(value,D(1))


def test_balance():
    assert sufficient(D(16000),D(9000)) is False
    assert sufficient(D(16000),D(16000))
    assert sufficient(D(16000),None) is None


@pytest.mark.parametrize("day,answers,confirmation,expected",[
    ("2026-01-01","No",False,False),("2026-01-30","No",False,False),
    ("2026-01-30","Yes",False,None),("2026-01-30","Yes",True,True),
    ("2026-01-31","No",False,True),("2026-12-31","No",False,True),
    ("2027-01-01","No",False,None),("2025-12-31","No",False,None)])
def test_wait(day,answers,confirmation,expected):
    assert wait(date.fromisoformat(day),answers,answers,confirmation) is expected


def test_short():
    a=datetime.fromisoformat("2026-04-01T00:00+05:30")
    b=a+timedelta(minutes=1439)
    for category in RULES.day_care:
        assert duration(a,b,category,True,True)
        assert duration(a,b,category,False,True) is None
        assert duration(a,b,category,True) is None
    assert duration(a,b,"eye_care",True,True) is None
    assert duration(a,b,"ordinary_inpatient_care",False) is False
    assert duration(a,b+timedelta(minutes=1),"ordinary_inpatient_care",False)
    assert not occupies(a,b+timedelta(minutes=1),date(2026,4,2))
    assert occupies(a,b+timedelta(minutes=2),date(2026,4,2))


@pytest.mark.parametrize("lines,total,adjustments",[
    ([("general","6000")],"5000",{"ROOM":1000}),
    ([("icu","12000")],"10000",{"ICU":2000}),
    ([("general","6000"),("icu","12000")],"10000",{"ROOM":1000,"ICU":2000,"TRANSFER":5000}),
    ([("ambulance","1100"),("ambulance","1400")],"2000",{"AMB":500}),
    ([("excluded","700")],"0",{"EXCLUDE":700}),
    ([("medicine","700"),("diagnostic","700")],"1400",{})])
def test_supported_charges(lines,total,adjustments):
    charges=[Charge(str(i),date(2026,4,1),kind,D(n)) for i,(kind,n) in enumerate(lines)]
    eligible,steps,red=calculate(charges,RULES.limits,RULES.categories)
    assert eligible==D(total)
    assert {k:v for k,v in red.items() if v}==adjustments
    assert sum(red.values())+eligible==sum(c.net for c in charges)


def test_duplicate_prevention():
    a=Charge("x",date(2026,4,1),"general",D(6000))
    for pair in ([a,a],[a,replace(a,source="y")],[],[replace(a,category="unknown")]):
        with pytest.raises(ValueError):
            calculate(pair,RULES.limits,RULES.categories)
    assert calculate([a,replace(a,source="y",day=date(2026,4,2))],RULES.limits,RULES.categories)[0]==10000
    assert evaluate(scenario("repeat"))["amounts"]["reconciled"] is None
    assert evaluate(replace(scenario("baseline"),invoice_seen=True))["repeats"]==["invoice_repeat"]


def test_stale():
    c=scenario("baseline")
    next(iter(c.docs.values())).schema_version="obsolete"
    with pytest.raises(ValueError):
        evaluate(c)


def test_mapped():
    t,items,rows,_=sample()
    assert len(v.mapped(t,items,rows))==77
    with pytest.raises(v.Unavailable):
        v.mapped(replace(t,policy_id=uuid4()),items,rows)
    rows[items[0].chunk_key].page=90
    with pytest.raises(v.Unavailable):
        v.mapped(t,items,rows)
    with pytest.raises(v.Unavailable):
        v.mapped(t,items,{})


def test_telemetry(monkeypatch):
    def failed(*a,**kw):
        raise v.Unavailable("invalid_citation")
    monkeypatch.setattr(v,"verify",failed)
    events=[]
    with pytest.raises(v.Unavailable):
        v.monitored(None,None,1,events.append)
    assert events[0]["status"]=="invalid_citation"
    assert set(events[0])=={"status","engine","duration_ms","checks","citations","unresolved"}


def presentation(actors,unsafe=False):
    staff,other,owner,_,admin=actors
    row=draft(actors)
    cid=row["id"]
    for kind in ("claim_form","hospital_bill","discharge_summary"):
        row=owner.attach(cid,Upload(version=row["version"],kind=kind),upload(b"synthetic"))
    owner.submit(cid,Submit(version=row["version"],confirm="yes"))
    staff.assign(cid)
    path=f"/app/claims/{cid}/verification/1"
    client,login=workspace(staff)
    case=scenario("room")
    report=evaluate(case)
    report.update(context=[],method="Synthetic preview",provider="Offline template",policy_version=1)
    sources={c.clause:c for c in sample()[1]}
    if unsafe:
        next(iter(case.docs.values())).fields[0].raw="<script>bad()</script>"
    with client, patch.object(web,"storage",return_value=staff.storage), patch.object(web,"monitored") as mock:
        assert client.get(path,follow_redirects=False).status_code==303
        for actor in (owner,other,admin):
            login(actor)
            assert client.get(path).status_code in (403,404)
        login(staff)
        assert client.get(path[:-1]+"2").status_code==409
        assert client.post(path,data={"csrf_token":"bad"}).status_code==403
        mock.assert_not_called()
        mock.side_effect=v.Unavailable("schema_pending")
        assert "not installed" in client.get(path).text
        for code, message in (("missing_extraction", "No compatible completed extraction"),
                              ("not_run", "ready for verification")):
            mock.side_effect=v.Unavailable(code)
            notice=client.get(path)
            assert notice.status_code==200 and message in notice.text
        mock.side_effect=None
        mock.return_value=(report,case.docs,sources)
        partial=client.post(path,data={"csrf_token":"a"*43},headers={"HX-Request":"true"})
        assert "Financial breakdown" in partial.text and "<html" not in partial.text
        response=client.get(path)
        assert response.status_code==200 and response.headers["cache-control"]=="no-store"
        return response.text


def test_reviewer(flows):
    html=presentation(flows,True)
    assert "9300.00" in html and "CSHP-V1-07.01" in html
    assert "&lt;script&gt;bad()" in html and "<script>bad()" not in html
    assert "No final decision" in html

@pytest.mark.parametrize("category,reference",[
    ("medicine","prescription"),("diagnostic","order"),("surgery","procedure"),("dialysis","procedure"),
    ("ambulance","journey")])
def test_linked_support(category,reference):
    from app.services.extraction.validation import Checked
    from app.services.verification.rules import Support
    case=scenario("baseline")
    bill=next(iter(case.docs))
    doc=case.docs[bill]
    field=next(f for f in doc.fields if f.name=="category" and f.item=="L2")
    field.value=category
    source=str(bill)+"/L2"
    doc.fields.append(Checked(name=reference,raw="REF",value="REF",state="verified",page=1,line=18))
    assert evaluate(case)["amounts"]["eligible"] is None
    hospital=next(f.value for f in doc.fields if f.name=="hospital")
    evidence=Support(case.run,linked_services=frozenset([(source,"REF")]),
                     inbound=frozenset([(source,"REF",hospital)]))
    supported=evaluate(replace(case,support=evidence))
    assert supported["amounts"]["eligible"]==("7200.00" if category=="ambulance" else "8100.00")
    with pytest.raises(ValueError):
        evaluate(replace(case,support=replace(evidence,run=uuid4())))


def test_exclusion_and_balance():
    from app.services.verification.rules import Support
    case=scenario("baseline")
    doc=next(iter(case.docs))
    proof=Support(case.run,excluded=frozenset([(str(doc)+"/L2","purely_cosmetic")]))
    result=evaluate(replace(case,support=proof,balance=D("4000.00")))
    assert result["amounts"]["EXCLUDE"]=="2900.00"
    assert result["amounts"]["eligible"]=="5200.00"
    assert result["amounts"]["shortfall"]=="1200.00"
    assert result["checks"]["V1-BALANCE"]["result"]=="fail"


def test_transfer_and_overlap():
    from app.services.extraction.validation import Checked
    case=scenario("baseline")
    bill,summary,_=case.docs.values()
    next(f for f in bill.fields if f.name=="category" and f.item=="L2").value="icu"
    for f in bill.fields:
        if f.item=="L2" and f.name=="quantity":
            f.value="1"
        if f.item=="L2" and f.name=="unit_price":
            f.value="3000.00"
    for name,instant in (("icu_entry","2026-03-12T16:00+05:30"),("icu_exit","2026-03-13T11:00+05:30")):
        summary.fields.append(Checked(name=name,value=instant,state="verified"))
    assert evaluate(case)["checks"]["V1-UNITS"]["result"]=="fail"
    next(f for f in summary.fields if f.name=="room_exit").value="2026-03-12T16:00+05:30"
    assert evaluate(case)["amounts"]["eligible"]=="8100.00"
