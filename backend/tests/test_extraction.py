"""Synthetic offline extraction. Never allow an SDK call to leave the process."""
from dataclasses import asdict, replace
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.core.config import Settings
from app.services.extraction import provider as api
from app.services.extraction.bundle import extract_bundle
from app.services.extraction.source import Review, parse, anchors
from app.services.extraction.validation import Fact, Output, normalize, validate, decode
from tests.test_intake import flows, draft, Upload, Submit, upload
from tools.extraction import APPROVED, CASES, Offline, challenge, fixture, measure


@pytest.fixture(scope="module")
def bill():
    return fixture("hospital_bill")


@pytest.mark.parametrize("kind",APPROVED)
def test_labels(kind):
    r=measure(kind,Offline())
    assert r["structured"] and r["classified"]
    assert r["exact"]==r["validated"]==r["normalized"]==r["expected"]
    assert r["metrics"]["attempts"]==0


@pytest.mark.parametrize("name",CASES)
def test_challenges(name):
    assert challenge(name)


@pytest.mark.parametrize("raw", [b"","unsafe.pdf",b"%PDF-broken%%EOF",b"png"])
def test_bad_pdf(raw):
    with pytest.raises(Review):
        parse(raw,b"")


def test_pages_and_limits():
    import pymupdf
    with pymupdf.open() as pdf:
        for n in range(2):
            pdf.new_page().insert_text((30,30),f"Explicitly synthetic document number {n}")
        raw=pdf.tobytes()
    assert "2:1 Explicitly" in parse(raw,sha256(raw).digest()).numbered()
    with pytest.raises(Review,match="integrity"):
        parse(raw,b"")
    with pytest.raises(Review,match="input_limit"):
        parse(raw,sha256(raw).digest(),10)


@pytest.mark.parametrize("name,value,expected",[
    ("total","₹ 1,23,456.70","123456.70"),("tax","0","0.00"),
    ("invoice","INV - X01","INV-X01"),("admission","23/02/2026","2026-02-23"),
    ("hospital","Demo   Ward","demo ward"),("currency","₹","INR")])
def test_normalize(name,value,expected):
    assert normalize(name,value)==expected


@pytest.mark.parametrize("name,value",[("tax","-1"),("tax","1,2"),("total","1.001"),
    ("quantity","0"),("admission","2026-02-30"),("admission","02/04/2026"),
    ("unit_price","1e9"),("currency","USD"),("total","1000000000000")])
def test_invalid_values(name,value):
    with pytest.raises((ValueError,Review)):
        normalize(name,value)


@pytest.mark.parametrize("key,change",[("invoice",dict(raw="fabricated")),("invoice",dict(page=9)),
    ("total",dict(raw="3800.00")),("net",dict(line=37)),("total",dict(line=None)),
    ("invoice",dict(raw=None)),("hospital",dict(uncertain=True))])
def test_field_context(bill,key,change):
    data=Offline().extract(bill,None)
    f=next(x for x in data.facts if x.name==key)
    for attr,value in change.items():
        setattr(f,attr,value)
    result=validate(bill,data.kind,data)
    assert result.status=="review"
    assert next(x for x in result.fields if x.name==key).value is None


def test_unsupported_diagnosis():
    doc=fixture("discharge_summary")
    data=Offline().extract(doc,None)
    data.facts.append(Fact(name="diagnosis",page=1,line=26,raw="Two ward rounds and bedside care"))
    assert "unsupported" in validate(doc,data.kind,data).findings


def test_duplicate_chronology_and_missing(bill):
    lines=list(bill.pages[0])
    lines[16],lines[18]=lines[18],lines[16]
    lines[40]="L1"
    doc=replace(bill,pages=(tuple(lines),))
    result=validate(doc,"hospital_bill",Offline().extract(doc,None))
    assert {"chronology","duplicate_line","unverified_total"}<=set(result.findings)
    data=Offline().extract(bill,None)
    data.facts=[f for f in data.facts if f.item!="L1"]
    result=validate(bill,data.kind,data)
    assert "unverified_total" in result.findings and "total_arithmetic" not in result.findings
    assert api.process(bill,"claim_form",Offline()).metrics.error=="wrong_type"


@pytest.mark.parametrize("text",["", "[]","not JSON",'{"kind":"hospital_bill","facts":[],"extra":1}',
    '{"kind":"claim_form","facts":[],"facts":[]}', '{"kind":"claim_form","facts":[{"name":"claimed","raw":1.3}]}'])
def test_malformed(text):
    with pytest.raises(Review):
        decode(text)


def settings(**changes):
    return Settings(_env_file=None,**({"gemini_api_key":"synthetic-marker","extraction_enabled":True}|changes))


@pytest.mark.parametrize("options,code",[({"gemini_api_key":None},"missing_key"),
    ({"gemini_model":"gemini-invalid"},"model"),({"extraction_enabled":False},"disabled")])
def test_config(bill,options,code,monkeypatch):
    monkeypatch.setattr(api,"generate",Mock(side_effect=AssertionError))
    assert api.process(bill,"hospital_bill",api.Gemini(settings(**options),free_tier_confirmed=True)).metrics.error==code
    assert api.process(bill,"hospital_bill",api.Gemini(settings())).metrics.error=="disabled"
    api.generate.assert_not_called()
    with pytest.raises(ValidationError):
        settings(extraction_retries=2)


@pytest.mark.parametrize("code,expected,calls",[(401,"credentials",1),(403,"credentials",1),
    (404,"model",1),(429,"rate_limit",1),(503,"temporary",2),(400,"request",1),
    (None,"timeout",2)])
def test_errors(bill,monkeypatch,code,expected,calls):
    error=RuntimeError("synthetic-marker") if code else TimeoutError()
    error.code=code
    monkeypatch.setattr(api,"generate",Mock(side_effect=error))
    monkeypatch.setattr(api,"sleep",Mock())
    model=api.Gemini(settings(extraction_retries=1),free_tier_confirmed=True)
    run=api.process(bill,"hospital_bill",model)
    assert run.metrics.error==expected and api.generate.call_count==calls
    assert "synthetic-marker" not in repr(asdict(run.metrics))+repr(model.settings)
    assert "INV-X001" not in repr(asdict(run.metrics))
    assert not run.result


@pytest.mark.parametrize("reason,error",[("MAX_TOKENS","truncated"),("SAFETY","blocked"),("STOP","empty")])
def test_block(reason,error):
    response=SimpleNamespace(usage_metadata=None,candidates=[SimpleNamespace(finish_reason=reason,content=None)])
    with pytest.raises(Review,match=error):
        api.response_data(response,None)


def test_sdk_without_network(monkeypatch):
    http=pytest.importorskip("httpx2")
    pytest.importorskip("google.genai")
    import json
    def send(self,request,*args,**kwargs):
        body=json.loads(request.content)
        assert body["store"] is False and "tools" not in body
        assert body["generationConfig"]["responseMimeType"]=="application/json"
        assert "responseJsonSchema" in body["generationConfig"]
        assert "synthetic-marker" not in str(request.url)
        return http.Response(200,request=request,json={"candidates":[{"finishReason":"STOP",
            "content":{"parts":[{"text":'{"kind":"hospital_bill","facts":[]}'}]}}],
            "usageMetadata":{"promptTokenCount":8,"candidatesTokenCount":2}})
    monkeypatch.setattr(http.Client,"send",send)
    metrics=api.Metrics("gemini",api.MODEL,"hospital_bill")
    assert api.response_data(api.generate(settings(),"synthetic"),metrics).facts==[]
    assert metrics.input_tokens==8 and metrics.output_tokens==2


def test_quota_and_retry_hint(monkeypatch):
    model=api.Gemini(settings(extraction_retries=1),free_tier_confirmed=True)
    for code,text,expected in [(429,"requestsPerDay","quota"),(503,"failure","temporary")]:
        exc=RuntimeError(text)
        exc.code=code
        exc.response=SimpleNamespace(headers={"retry-after":"60"})
        monkeypatch.setattr(api,"generate",Mock(side_effect=exc))
        run=api.process(api.SMOKE,"claim_form",model)
        assert run.metrics.error==expected and api.generate.call_count==1


def test_retry_recovers(monkeypatch):
    response=SimpleNamespace(usage_metadata=None,candidates=[SimpleNamespace(finish_reason="STOP",
        content=SimpleNamespace(parts=[SimpleNamespace(thought=False,text=Offline().extract(api.SMOKE,None).model_dump_json())]))])
    monkeypatch.setattr(api,"generate",Mock(side_effect=[TimeoutError(),response]))
    monkeypatch.setattr(api,"sleep",Mock())
    run=api.process(api.SMOKE,"claim_form",api.Gemini(settings(extraction_retries=1),free_tier_confirmed=True))
    assert run.metrics.retries==1 and run.metrics.outcome=="review" and run.metrics.missing>0


def test_untrusted_provider_error(bill):
    double=Offline()
    double.extract=Mock(side_effect=Review("private-marker"))
    assert api.process(bill,"hospital_bill",double).metrics.error=="provider"


def test_no_export(bill,monkeypatch):
    monkeypatch.setattr(api,"generate",Mock())
    model=api.Gemini(settings(),free_tier_confirmed=True)
    changed=replace(bill,pages=(bill.pages[0]+("extra",),))
    assert api.process(changed,"hospital_bill",model).metrics.error=="integrity"
    with api._gate:
        assert api.process(bill,"hospital_bill",model).metrics.error=="busy"
    api.generate.assert_not_called()


def test_assigned_revision(flows):
    staff,other,owner,peer,admin=flows
    row=draft(flows)
    cid=row["id"]
    for kind in ("claim_form","hospital_bill"):
        row=owner.attach(cid,Upload(version=row["version"],kind=kind),upload(b"synthetic"))
    owner.submit(cid,Submit(version=row["version"],confirm="yes"))
    staff.assign(cid)
    for actor,rev in [(admin,1),(peer,1),(owner,1),(other,1),(staff,2)]:
        with pytest.raises(HTTPException):
            extract_bundle(actor,cid,rev,Offline())
    with pytest.raises(HTTPException):
        extract_bundle(staff,cid,1,api.Gemini(settings(),free_tier_confirmed=True))

def test_small_provider_schema_strict_local_validation():
    import json
    schema = api.wire_schema()
    assert "$defs" not in json.dumps(schema)
    item = schema["properties"]["facts"]["items"]
    assert set(item["required"]) == {"name","item","raw","page","line"}
    assert "null" in item["properties"]["item"]["type"]
    with pytest.raises(ValidationError):
        Fact(name="invoice",page=33)
    with pytest.raises(ValidationError):
        Output(kind="hospital_bill",facts=[Fact(name="invoice")]*181)


def test_detached_cell_is_not_reconciled(bill):
    out = Offline().extract(bill,None)
    cell = next(f for f in out.facts if f.name=="net")
    cell.item = None
    result = validate(bill,out.kind,out)
    assert {"missing","unexpected_field","unverified_total"} <= set(result.findings)
    assert result.status=="review"


def test_wire_diagnostics_are_bounded(monkeypatch):
    failure = RuntimeError("synthetic-private-marker schema")
    failure.code=400
    monkeypatch.setattr(api,"generate",Mock(side_effect=failure))
    result=api.process(api.SMOKE,"claim_form",api.Gemini(settings(),free_tier_confirmed=True))
    assert result.metrics.error=="request_schema"
    assert result.metrics.request_ms is not None
    assert "private-marker" not in repr(result.metrics)


def test_smoke_partial_and_sanitized(monkeypatch):
    assert measure("smoke",Offline())["validated"]==4
    assert measure("smoke",Offline())["findings"]==["missing"]
    usage = SimpleNamespace(prompt_token_count=42,candidates_token_count=30,total_token_count=74)
    response=SimpleNamespace(usage_metadata=usage,candidates=[SimpleNamespace(finish_reason="STOP",
        content=SimpleNamespace(parts=[SimpleNamespace(thought=False,text=Offline().extract(api.SMOKE,None).model_dump_json())]))])
    monkeypatch.setattr(api,"generate",Mock(return_value=response))
    report=measure("smoke",api.Gemini(settings(),free_tier_confirmed=True))
    assert report["metrics"]["total_tokens"]==74
    assert "123.45" not in repr(report) and "FORM-DEMO" not in repr(report)
