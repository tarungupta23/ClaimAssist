"""Apply the reviewed CareShield bindings to revalidated field evidence."""
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from app.schemas.policy import load_policy
from app.services.extraction.source import COLUMNS
from app.services.extraction.validation import Result, PROMPT, SCHEMA
from app.services.intake import FIXTURE
from .finance import Charge, ZERO, amount, calculate, occupies, sufficient, threshold

ENGINE = "verification-1"
POLICY = load_policy(FIXTURE.read_bytes())
RULES = POLICY.rules_json
BINDINGS = {r.id:r for r in RULES.rules}


@dataclass(frozen=True,repr=False)
class Support:
    """Trusted confirmations for one exact execution, never from browser or model."""
    run: UUID
    accident: bool = False
    short_procedure: str | None = None
    linked_services: frozenset[tuple[str,str]] = frozenset()
    inbound: frozenset[tuple[str,str,str]] = frozenset()
    excluded: frozenset[tuple[str,str]] = frozenset()


@dataclass(frozen=True,repr=False)
class Case:
    claim: UUID
    revision: int
    run: UUID
    requested: Decimal
    start: date
    end: date
    docs: dict[UUID,Result]
    # Trusted inputs only. No mapping, reviewer confirmations or balance are assumed.
    subject: str | None = None
    balance: Decimal | None = None
    repeated: bool = False
    failed: bool = False
    invoice_seen: bool = False
    support: Support | None = None


def wait(day, declared, documented, confirmed=False):
    if day < POLICY.valid_from or day > POLICY.valid_to:
        return None
    if day >= POLICY.valid_from+timedelta(days=RULES.waiting.days):
        return True
    if declared==documented=="No":
        return False
    return True if declared==documented=="Yes" and confirmed else None


def duration(start, end, procedure, matching_bill, confirmed=False):
    if not start or not end:
        return None
    if end<=start:
        return False
    if end-start >= timedelta(minutes=RULES.hospitalization.minimum_minutes):
        return True
    if procedure in RULES.day_care:
        return True if matching_bill and confirmed else None
    return False if procedure=="ordinary_inpatient_care" else None


def compare(values):
    known = {v for v in values if v is not None}
    if len(known)>1:
        return False
    return True if known and None not in values else None


def together(*states):
    return False if False in states else None if None in states else True


def fields(doc):
    return {(f.name,f.item):f.value for f in doc.fields if f.state=="verified" and f.value is not None}


def evaluate(case: Case) -> dict:
    amount(case.requested)
    support = case.support or Support(case.run)
    if support.run != case.run:
        raise ValueError("Stale supporting evidence")
    checks = {}
    def check(code, state, explanation, names="", kind="eligibility"):
        rule = BINDINGS["V1-"+code]
        refs = {str(key):[i for i,f in enumerate(doc.fields) if f.name in names.split()]
                for key,doc in case.docs.items()}
        checks[rule.id] = dict(name=rule.name, inputs=rule.inputs, clauses=rule.clauses,
            result="unknown" if state is None else "pass" if state else "fail",
            severity="review" if state is None else "information" if state else "blocking",
            kind=kind, reason=explanation, refs={k:v for k,v in refs.items() if v})
    docs = case.docs
    if any(d.prompt!=PROMPT or d.schema_version!=SCHEMA for d in docs.values()):
        raise ValueError("Stale extraction")
    values = {k:fields(d) for k,d in docs.items()}
    def get(key,name,item=None):
        return values.get(key,{}).get((name,item))
    def ids(kind):
        return [k for k,d in docs.items() if d.kind==kind]
    forms, summaries, bills = map(ids,("claim_form","discharge_summary","hospital_bill"))
    form = forms[0] if len(forms)==1 else None
    summary = summaries[0] if len(summaries)==1 else None
    complete = bool(form and summary and bills and not case.failed and
                    all(d.status=="verified" and not d.findings for d in docs.values()))
    missing = [k for k in RULES.documents.model_dump() if not ids(k)]
    check("FILES",True if complete else None,"Require a complete form, all final bills and a summary.",
          "reference declaration all_bills","completeness")
    def across(name,expected=None):
        data = [get(k,name) for k in docs]
        if expected is not None:
            data.append(expected)
        return compare(data) if docs else None
    version = across("policy",f"{RULES.metadata.code} / v{POLICY.version}")
    check("VERSION",version,"Match every printed policy reference to the verified version.","policy")
    identities = {n:across(n) for n in ("hospital","patient","subject")}
    person = together(*identities.values(),across("subject",case.subject) if case.subject else None)
    check("PERSON",person,"Compare names, facility and subject with the trusted owner mapping.",
          "hospital patient subject","discrepancy")
    dates = []
    for name,bound in (("admission",case.start),("discharge",case.end)):
        dates.append(compare([bound]+[date.fromisoformat(get(k,name)[:10]) if get(k,name) else None for k in docs]))
    period = together(*dates,POLICY.valid_from<=case.start<=case.end<=POLICY.valid_to)
    check("PERIOD",period,"Both endpoints must agree and fall inside the policy period.","admission discharge")
    def instant(name):
        s = get(summary,name)
        return datetime.fromisoformat(s) if s and "T" in s else None
    start,end = instant("admission"),instant("discharge")
    admission = get(summary,"admission_status")
    formal = True if admission=="Formal inpatient admission" else False if admission=="Standalone outpatient" else None
    check("ADMIT",formal,"Confirm formal inpatient admission.","admission_status")
    treatment = (get(summary,"treatment") or "").casefold().replace(" ","_")
    procedure_class = {"cataract_surgery":"surgery","dialysis_session":"dialysis"}.get(treatment)
    matching_bill = bool(procedure_class and any(
        get(k,"category",item)==procedure_class and desc.casefold().replace(" ","_")==treatment
        for k in bills for (name,item),desc in values[k].items() if name=="description"))
    elapsed = duration(start,end,treatment,matching_bill,support.short_procedure==treatment)
    check("TIME",elapsed,"Check ordered instants and minimum minutes or a confirmed waiver.","admission discharge")
    check("SHORT",elapsed,"Short stays require a listed treatment, matching bill and reviewer confirmation.",
          "treatment services procedure description")
    waiting = wait(case.start,get(form,"accident"),get(summary,"accident"),support.accident) if period else None
    check("WAIT",waiting,"Use admission day. An accident exception requires explicit confirmation.","admission accident")
    prior = True if get(form,"prior")==get(summary,"prior")=="No" else None
    check("PRIOR",prior,"Unclear or positive declarations require human interpretation.","prior")
    check("REQUEST",ZERO<case.requested<=POLICY.limit_amount,"Positive request within annual limit.","claimed")
    invoice = lambda k: (get(k,"invoice") or "").strip().casefold()
    numbers = [invoice(k) for k in bills]
    repeats = []
    if case.repeated or len({d.digest for d in docs.values()})!=len(docs):
        repeats.append("document_repeat")
    if case.invoice_seen or any(n and count>1 for n,count in Counter(numbers).items()):
        repeats.append("invoice_repeat")
    if any("duplicate_line" in d.findings for d in docs.values()):
        repeats.append("item_repeat")
    if any("conflicting_source" in d.findings for d in docs.values()):
        repeats.append("conflicting_reference")
    references = [invoice(k) for k in (form,summary) if invoice(k)]
    mismatch = bool(numbers and all(numbers) and any(n not in numbers for n in references))
    lines, seen, amounts = [],set(),[]
    totals, discounts, taxes = [],[],[]
    net, chronology, units = (True if bills else None), (True if bills else None), True
    categories = set()
    unresolved = []
    bed_days = set()
    unresolved_categories = set()
    journeys = set()
    intervals = {}
    for c,prefix in (("general","room"),("icu","icu")):
        a,b = instant(prefix+"_entry"),instant(prefix+"_exit")
        if a and b:
            intervals[c]=(a,b)
    if len(intervals)==2 and max(a for a,b in intervals.values()) < min(b for a,b in intervals.values()):
        units=False
    for k in bills:
        total = get(k,"total")
        if total is not None:
            totals.append(Decimal(total))
        service, issued = get(k,"service_date"),get(k,"invoice_date")
        day = date.fromisoformat(service[:10]) if service else None
        chronology = together(chronology,case.start<=day<=case.end if day else None,
                              date.fromisoformat(issued[:10])>=case.end if issued else None)
        items = sorted({f.item for f in docs[k].fields if f.item})
        if not items or get(k,"currency")!="INR" or "incomplete_table" in docs[k].findings:
            net=together(net,None)
        subtotal = ZERO
        for item in items:
            row = [get(k,n,item) for n in COLUMNS]
            if None in row or not day:
                net=together(net,None)
                continue
            ident,desc,category,q,price,discount,tax,printed = row
            signature=(day,desc.casefold(),category,q,price,discount,tax,printed)
            if signature in seen:
                repeats.append("service_overlap")
            seen.add(signature)
            value = Decimal(q)*Decimal(price)-Decimal(discount)+Decimal(tax)
            if ident!=item or value!=Decimal(printed) or value<0:
                net=False
                continue
            subtotal+=value
            discounts.append(Decimal(discount))
            taxes.append(Decimal(tax))
            source = str(k)+"/"+item
            amounts.append(dict(source=source,day=str(day),quantity=q,price=price,
                                discount=discount,tax=tax,net=printed,category=category))
            categories.add(category)
            exclusions = {reason for ref,reason in support.excluded if ref==source}
            if exclusions:
                if len(exclusions)==1 and exclusions <= set(RULES.exclusions):
                    amounts[-1]["exclusion"]=next(iter(exclusions))
                    category="excluded"
                else:
                    unresolved.append(source)
            elif category in ("general","icu"):
                interval=intervals.get(category)
                if not interval or not start or not end:
                    units=together(units,None)
                else:
                    a,b=interval
                    units=together(units,start<=a<b<=end and occupies(a,b,day)
                                   and q=="1" and (day,category) not in bed_days)
                bed_days.add((day,category))
            elif category in ("doctor","nursing"):
                service_text=(get(summary,"services") or "").casefold()
                if (desc.casefold() not in service_text or "package" in desc.casefold()
                        or not start or not end or not occupies(start,end,day)):
                    unresolved.append(source)
            elif category in ("medicine","diagnostic","surgery","dialysis"):
                required = {"medicine":"prescription","diagnostic":"order"}.get(category,"procedure")
                references = {get(doc,required) for doc in (k,summary)} - {None}
                if (len(references)!=1 or (source,next(iter(references))) not in support.linked_services
                        or not start or not end or not occupies(start,end,day)):
                    unresolved.append(source)
            elif category=="ambulance":
                journey=get(k,"journey")
                destination=get(form,"hospital")
                if (not journey or not destination or day!=case.start or
                        (source,journey,destination) not in support.inbound):
                    unresolved.append(source)
                if journey and journey in journeys:
                    repeats.append("journey_repeat")
                journeys.add(journey)
            elif category=="registration" and desc.casefold()=="registration":
                amounts[-1]["exclusion"]="registration"
                category="excluded"
            elif category=="personal_comfort" and desc.casefold().replace(" ","_") in RULES.comfort:
                amounts[-1]["exclusion"]="personal_comfort"
                category="excluded"
            else:
                # These cells lack item-specific supporting links in facts-1.
                unresolved.append(source)
            if source in unresolved:
                unresolved_categories.add(category)
            lines.append(Charge(source,day,category,value))
        if total is None:
            net=together(net,None)
        elif net and subtotal!=Decimal(total):
            net=False
        if {"line_arithmetic","total_arithmetic"} & set(docs[k].findings):
            net=False
    unique = False if repeats or mismatch else True if numbers and all(numbers) and not any(
        get(k,"replaces") for k in bills) else None
    check("REVISION",unique,"Inspect matching originals, invoice references and item details. Never subtract suspected repeats.",
          "invoice replaces item_id service_date description quantity unit_price net","discrepancy")
    check("DATES",chronology,"Service within stay and invoice issued on or after discharge.",
          "invoice_date service_date admission discharge")
    check("NET",net,"Verify quantity times unit price less discount plus tax against each printed line.",
          "item_id quantity unit_price discount tax net total currency","discrepancy")
    stated = sum(totals,ZERO) if bills and len(totals)==len(bills) else None
    reconciled = stated if unique and net else None
    claimed = get(form,"claimed")
    sums = compare([case.requested,Decimal(claimed) if claimed else None,reconciled])
    check("SUM",sums,"Distinct invoices, form and request must match to the paisa.",
          "claimed total net","discrepancy")
    classified = True if lines and not unresolved and net else None
    check("CLASS",classified,"Require supported categories and separate package components.",
          "description category services procedure")
    check("EXCLUDE",classified,"Count a documented exclusion once. Uncertain purpose requires review.",
          "category description")
    check("UNITS",units if lines else None,"One supported unit per bed type and occupied date. Intervals must not overlap.",
          "room_entry room_exit icu_entry icu_exit service_date quantity")
    for code,category in (("DOCTOR","doctor"),("NURSE","nursing"),("SURGERY","surgery"),
                          ("MED","medicine"),("TEST","diagnostic"),("AMB","ambulance")):
        applicable = category in categories or (code=="SURGERY" and "dialysis" in categories)
        supported = category not in unresolved_categories and not (code=="SURGERY" and "dialysis" in unresolved_categories)
        check(code,True if net and supported else None,
              "Check dated service evidence and overlapping components." if applicable else "No such verified charge identified.",
              "category description service_date services procedure prescription order journey")
    eligible,steps,reductions=None,[],{}
    declarations = (get(form,"all_bills")=="Yes" and
                    get(form,"declaration")=="I confirm the supplied details and invoice set are complete.")
    if (get(form,"accident") != get(summary,"accident") or
            get(form,"accident") not in ("Yes","No")):
        checks["V1-WAIT"].update(result="fail" if get(form,"accident")!=get(summary,"accident") and get(form,"accident") and get(summary,"accident")
                                else "unknown",severity="blocking",
                                reason="Resolve accident declarations before applying the waiting rule.")
    if not declarations:
        checks["V1-FILES"].update(result="unknown",severity="review")
    if all(c["result"]=="pass" for c in checks.values()):
        eligible,steps,reductions=calculate(lines,RULES.limits,RULES.categories)
    for code in ("ROOM","ICU","TRANSFER"):
        check(code,True if eligible is not None else None,"Apply individual daily ceilings before the combined transfer ceiling.",
              "service_date category net room_entry room_exit icu_entry icu_exit")
    gate = threshold(case.requested,eligible)
    check("ELIGIBLE",gate,"Reconcile reductions. Both positive amounts must independently meet the simulation ceiling.",
          "claimed total net")
    balance = case.balance
    if balance is not None and amount(balance)>POLICY.limit_amount:
        balance=None
    check("BALANCE",sufficient(eligible,balance),"A verified remaining balance must cover the eligible amount.")
    check("REVIEW",None,"Assigned reviewer must confirm fields, exceptions, wording and unresolved findings.",kind="evidence")
    if checks.keys()!=BINDINGS.keys():
        raise ValueError("Rule inventory mismatch")
    available = min(balance,eligible) if balance is not None and eligible is not None else None
    money = dict(available=available,shortfall=eligible-available if available is not None else None,
                 requested=case.requested,stated=stated,reconciled=reconciled,
                 subtotal=sum((c.net for c in lines),ZERO) if net else None,
                 discounts=sum(discounts,ZERO) if net else None,taxes=sum(taxes,ZERO) if net else None,
                 form=claimed,request_less_bills=case.requested-reconciled if reconciled is not None else None,
                 form_less_bills=Decimal(claimed)-reconciled if claimed and reconciled is not None else None,
                 eligible=eligible,balance=balance,duplicate_adjustment=ZERO if unique else None,**reductions)
    status = ("processing_failure" if case.failed else "missing_information" if missing else
              "partial" if not complete else "review_required")
    for code, finding in checks.items():
        finding["code"]=code
        finding["review_required"]=BINDINGS[code].reviewer_required
    return dict(engine=ENGINE,status=status,checks=checks,missing=missing,repeats=sorted(set(repeats)),
                identity=identities,dates=dates,lines=amounts,steps=steps,unresolved=unresolved,threshold=gate,
                amounts={k:str(v) if v is not None else None for k,v in money.items()})
