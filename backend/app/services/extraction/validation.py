"""Untrusted response boundary and source-grounded, single-document checks."""
from collections import Counter
from datetime import date, datetime
from decimal import Decimal
import json
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from .source import COLUMNS, Document, Review, anchors

PROMPT = "extract-2"
SCHEMA = "facts-1"
Kind = Literal["hospital_bill","claim_form","discharge_summary"]
COMMON = {"hospital","subject","patient","policy","admission","discharge","reference"}
REQUIRED = {
    "claim_form": COMMON | {"claimed","currency","accident","prior","all_bills","declaration"},
    "hospital_bill": COMMON | {"invoice","invoice_date","service_date","currency","total"},
    "discharge_summary": COMMON | {"admission_status","treatment","services","accident"},
}
OPTIONAL = {
    "claim_form": {"invoice"},
    "hospital_bill": {"replaces","prescription","order","journey","procedure"},
    "discharge_summary": {"invoice","prior","room_entry","room_exit","icu_entry","icu_exit",
                          "diagnosis","procedure","prescription","order","journey"},
}
MONEY = {"claimed","total","unit_price","discount","tax","net"}
DATES = {"invoice_date","service_date","admission","discharge","room_entry","room_exit",
         "icu_entry","icu_exit"}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class Fact(Strict):
    name: str = Field(pattern=r"^[a-z_]{1,30}$")
    item: str | None = Field(default=None,max_length=30)
    raw: str | None = Field(default=None,max_length=350)
    page: int | None = Field(default=None,ge=1,le=32)
    line: int | None = Field(default=None,ge=1,le=20000)
    uncertain: bool = False


class Output(Strict):
    kind: Kind
    facts: list[Fact] = Field(max_length=180)


class Checked(Fact):
    value: str | None = None
    state: Literal["verified","missing","ambiguous","unsupported","inconsistent","unable_to_verify"]


class Result(Strict):
    kind: Kind
    digest: str
    status: Literal["verified","review"]
    fields: list[Checked]
    findings: list[str]
    prompt: str = PROMPT
    schema_version: str = SCHEMA


def decode(text: str) -> Output:
    def unique(pairs):
        if len(dict(pairs)) != len(pairs):
            raise ValueError()
        return dict(pairs)
    if not text or not text.strip():
        raise Review("empty")
    try:
        if len(text)>100000:
            raise ValueError()
        return Output.model_validate(json.loads(text,object_pairs_hook=unique))
    except (ValueError, RecursionError):
        raise Review("invalid_structure") from None


def normalize(name: str, raw: str) -> str:
    value = " ".join(raw.split())
    if not value:
        raise ValueError()
    if name in MONEY:
        if not re.fullmatch(r"(?:INR\s*|₹\s*)?(?:\d{1,12}|\d{1,2}(?:,\d{2})*,\d{3}|\d{1,3}(?:,\d{3})+)(?:\.\d{1,2})?",value,re.ASCII):
            raise ValueError()
        amount = Decimal(value.removeprefix("INR").removeprefix("₹").replace(",","").strip())
        if amount >= 10**12 or (name in {"unit_price","claimed"} and amount == 0):
            raise ValueError()
        return format(amount,".2f")
    if name == "currency":
        if value not in {"INR","₹"}:
            raise ValueError()
        return "INR"
    if name == "quantity":
        if not re.fullmatch(r"[1-9][0-9]{0,5}",value):
            raise ValueError()
    if name in DATES:
        if re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d\+05:30",value):
            return datetime.fromisoformat(value).isoformat(timespec="minutes")
        if re.fullmatch(r"\d\d/\d\d/\d{4}",value):
            if int(value[:2]) <= 12 and value[:2] != value[3:5]:
                raise Review("ambiguous_date")
            return datetime.strptime(value,"%d/%m/%Y").date().isoformat()
        if not re.fullmatch(r"\d{4}-\d\d-\d\d",value):
            raise ValueError()
        return date.fromisoformat(value).isoformat()
    if name == "invoice":
        value = re.sub(r"\s*-\s*","-",value)
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9./-]{0,63}",value):
            raise ValueError()
    return value.casefold() if name in {"hospital","patient","category"} else value


def validate(doc: Document, expected: Kind, output: Output) -> Result:
    kind, sources, issues = anchors(doc)
    if expected != kind or output.kind != kind:
        raise Review("wrong_type")
    if "untrusted_instruction" in issues:
        raise Review("untrusted_instruction")
    required = {(n,None) for n in REQUIRED[kind]}
    allowed = REQUIRED[kind] | OPTIONAL[kind]
    if kind == "hospital_bill":
        allowed = allowed | set(COLUMNS)
        items = {item for _,item,_,_ in sources if item}
        if not items:
            issues.add("incomplete_table")
        required.update((n,item) for n in COLUMNS for item in items)
    counts = Counter((n,item) for n,item,_,_ in sources)
    counts_out = Counter((f.name,f.item) for f in output.facts)
    verified, checked = {}, []
    for fact in output.facts:
        name, item = key = fact.name,fact.item
        original = sources.get((*key,fact.page,fact.line))
        value, state = None,"unsupported"
        if name not in allowed or (name in COLUMNS) != bool(item):
            issues.add("unexpected_field")
        elif counts[key]>1 or counts_out[key]>1 or fact.uncertain:
            state = "ambiguous"
        elif fact.raw is None:
            state = "missing"
        elif original is not None and name in MONEY and re.search(r"\bor\b|/",original,re.I):
            state = "ambiguous"
        elif original is not None:
            try:
                actual = normalize(name,original)
                if normalize(name,fact.raw) == actual:
                    state,value = "verified",actual
                    verified[key] = value
            except Review:
                state = "ambiguous"
            except ValueError:
                state = "unable_to_verify"
        checked.append(Checked(**fact.model_dump(),state=state,value=value))
    for key in sorted(required | set(counts),key=lambda k:(k[0],k[1] or '')):
        if counts[key]>1:
            issues.add("duplicate_line" if key[1] else "conflicting_source")
        if key not in counts_out:
            checked.append(Checked(name=key[0],item=key[1],state="missing"))
    for f in checked:
        if f.state!="verified" and (f.state!="missing" or (f.name,f.item) in required | set(counts)):
            issues.add(f.state)
    def get(n,item=None):
        return verified.get((n,item))
    for start,end in (("admission","discharge"),("room_entry","room_exit"),("icu_entry","icu_exit")):
        a,b = get(start),get(end)
        if bool(a)!=bool(b) or a and b and len(a)!=len(b):
            issues.add("incomplete_interval")
        elif a and b and (b<a or (len(a)>10 and b==a)):
            issues.add("chronology")
        if kind=="discharge_summary" and a and len(a)==10:
            issues.add("timestamp_required")
    if kind=="hospital_bill":
        amounts = []
        inconsistent_items = set()
        for item in items:
            if all(get(n,item) is not None for n in COLUMNS):
                q,price,discount,tax,net = (Decimal(get(n,item)) for n in COLUMNS[3:])
                if q*price-discount+tax != net or discount>q*price:
                    inconsistent_items.add(item)
                    issues.add("line_arithmetic")
                amounts.append(net)
        if not amounts or len(amounts)!=len(items) or "incomplete_table" in issues or not get("total"):
            issues.add("unverified_total")
        elif sum(amounts) != Decimal(get("total")):
            issues.add("total_arithmetic")
    else:
        inconsistent_items = set()
    for f in checked:
        if f.state=="verified" and (
            f.name=="total" and "total_arithmetic" in issues or
            f.name=="net" and f.item in inconsistent_items or
            f.name in DATES and "chronology" in issues):
            f.state="inconsistent"
    return Result(kind=kind,digest=doc.digest,status="review" if issues else "verified",
                  fields=checked,findings=sorted(issues))
