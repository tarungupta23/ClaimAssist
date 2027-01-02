"""Synthetic rule-level exercises. No database, provider or registered uploads."""
from dataclasses import replace
from datetime import date
from decimal import Decimal
from functools import lru_cache
import json
from pathlib import Path
from statistics import median
from time import perf_counter
from uuid import UUID

from app.services.verification.rules import Case,evaluate,BINDINGS
from app.services.extraction.provider import process
from tools.extraction import Offline,fixture,APPROVED

LABELS=json.loads(Path(__file__).with_name("verification_cases.json").read_bytes())


@lru_cache
def originals():
    return {UUID(int=i):process(fixture(k),k,Offline()).result for i,k in enumerate(APPROVED,1)}


def scenario(name):
    docs={k:d.model_copy(deep=True) for k,d in originals().items()}
    bill,summary,form=docs
    case=Case(UUID(int=100),1,UUID(int=101),Decimal("8100.00"),date(2026,3,12),date(2026,3,13),
              docs,subject="SYN-001")
    def change(doc,field,value,item=None):
        f=next(f for f in docs[doc].fields if (f.name,f.item)==(field,item))
        f.value=f.raw=value
        if value is None:
            f.state="missing"
            docs[doc].status="review"
    if name=="missing_summary":
        del docs[summary]
    if name in ("no_bill","fault"):
        del docs[bill]
        case=replace(case,failed=name=="fault")
    if name=="hospital":
        change(bill,"hospital","different fictional hospital")
    if name=="identity":
        change(form,"subject","SYN-999")
    if name=="admission":
        change(bill,"admission","2026-03-11")
    if name=="reversed":
        change(summary,"discharge","2026-03-11T09:00+05:30")
    if name=="outside":
        case=replace(case,end=date(2027,1,1))
    if name=="form_total":
        change(form,"claimed","8100.01")
    if name in ("repeat","overlap"):
        more=UUID(int=4)
        docs[more]=docs[bill].model_copy(deep=True)
        if name=="overlap":
            docs[more].digest="a"*64
            change(more,"invoice","INV-X009")
    if name=="no_invoice":
        change(bill,"invoice",None)
    if name=="incomplete":
        change(bill,"unit_price",None,"L1")
    if name=="ambiguous":
        change(bill,"category","unclassified","L2")
    if name=="waiting":
        case=replace(case,start=date(2026,1,12),end=date(2026,1,13))
        for doc in docs.values():
            for f in doc.fields:
                if f.value and f.value.startswith("2026-03"):
                    f.value=f.raw=f.value.replace("2026-03","2026-01")
    if name=="prior":
        change(form,"prior","Yes")
    if name in ("daycare_pending","short"):
        change(summary,"discharge","2026-03-13T08:59+05:30")
        if name=="daycare_pending":
            change(summary,"treatment","Cataract surgery")
    if name=="room":
        change(bill,"unit_price","6000.00","L1")
        change(bill,"net","6000.00","L1")
        change(bill,"total","10300.00")
        change(form,"claimed","10300.00")
        case=replace(case,requested=Decimal("10300.00"))
    if name=="missing_source":
        change(summary,"services",None)
    if name=="wrong_policy":
        change(form,"policy","Other version")
    if name=="no_authority":
        case=replace(case,subject=None)
    return case


def measure():
    times=[]
    counts=dict(matches=0,amounts=0,required_review=0,missed=0,incorrect_flags=0)
    for name,rule,state,expected in LABELS:
        case=scenario(name)
        start=perf_counter()
        report=evaluate(case)
        times.append((perf_counter()-start)*1000)
        actual=report["checks"]["V1-"+rule]["result"]
        counts["matches"]+=actual==state
        counts["amounts"]+=report["amounts"]["eligible"]==expected
        counts["required_review"]+=report["checks"]["V1-REVIEW"]["result"]=="unknown"
        counts["missed"]+=state=="fail" and actual!="fail"
        counts["incorrect_flags"]+=state!="fail" and actual=="fail"
        if actual!=state or report["amounts"]["eligible"]!=expected:
            print("Unexpected result",name,actual,report["amounts"]["eligible"])
    print(len(LABELS),counts,"median rule ms",round(median(times),3))
    return counts


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=["compare","measure","amounts","sources"])
    mode=parser.parse_args().mode
    if mode=="measure":
        measure()
    elif mode=="sources":
        for code,r in BINDINGS.items():
            print(code,r.name,*r.clauses)
    else:
        for key in ("baseline","form_total","room"):
            r=evaluate(scenario(key))
            print(key,r["status"],r["checks"]["V1-SUM"]["result"],r["amounts"])
            if mode=="amounts":
                print(r["lines"],r["steps"])
