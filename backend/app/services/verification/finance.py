"""Exact arithmetic on reconciled and supported service amounts only."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from app.schemas.policy import Benefits

# Independent simulation gate from docs/BUSINESS_RULES.md, outside benefit configuration.
CEILING = Decimal("25000.00")
ZERO = Decimal("0.00")


def amount(value: Decimal) -> Decimal:
    if (not isinstance(value, Decimal) or not value.is_finite() or value < 0
            or value.as_tuple().exponent < -2):
        raise ValueError("Invalid money")
    return value


def threshold(request: Decimal, eligible: Decimal | None) -> bool | None:
    if not ZERO < amount(request) <= CEILING:
        return False
    return None if eligible is None else ZERO < amount(eligible) <= request


def sufficient(eligible, balance):
    if eligible is None or balance is None:
        return None
    return ZERO < amount(eligible) <= amount(balance)


def occupies(start: datetime, end: datetime, day: date) -> bool:
    midnight = datetime.combine(day,time.min,start.tzinfo)
    return start < end and start < midnight+timedelta(days=1) and end > midnight


@dataclass(frozen=True)
class Charge:
    source: str
    day: date
    category: str
    net: Decimal


def calculate(charges: list[Charge], limits: Benefits, categories: list[str]):
    """Only use after classification and overlap checks. Never net a duplicate away."""
    if not charges or len({c.source for c in charges}) != len(charges):
        raise ValueError("Missing or repeated charge")
    groups = defaultdict(list)
    for line in charges:
        amount(line.net)
        if line.category not in categories and line.category!="excluded":
            raise ValueError("Unsupported classification")
        groups[line.day,line.category].append(line)
    steps = []
    def reduce(rule, rows, gross, cap):
        kept = min(gross,cap)
        steps.append(dict(rule="V1-"+rule, sources=[r.source for r in rows],
                          before=str(gross), reduction=str(gross-kept), after=str(kept)))
        return kept

    for day in sorted({line.day for line in charges}):
        beds, subtotal = [], ZERO
        for kind,rule,cap in (("general","ROOM",limits.general_day),("icu","ICU",limits.icu_day)):
            rows = groups[day,kind]
            if len(rows)>1:
                raise ValueError("Unresolved bed units")
            if rows:
                subtotal += reduce(rule,rows,rows[0].net,cap)
                beds.extend(rows)
        if len(beds)==2:
            reduce("TRANSFER",beds,subtotal,limits.combined_day)
    for category,rule,cap in (("ambulance","AMB",limits.ambulance_episode),("excluded","EXCLUDE",ZERO)):
        rows = [c for c in charges if c.category==category]
        if rows:
            reduce(rule,rows,sum((r.net for r in rows),ZERO),cap)
    total = sum((c.net for c in charges),ZERO)
    reductions = {key:sum((Decimal(s["reduction"]) for s in steps if s["rule"]=="V1-"+key),ZERO)
                  for key in ("ROOM","ICU","TRANSFER","AMB","EXCLUDE")}
    eligible = amount(total-sum(reductions.values(),ZERO))
    return eligible,steps,reductions
