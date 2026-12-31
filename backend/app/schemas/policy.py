"""Strict publication input for the single approved synthetic policy."""
import hashlib
import json
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

# Canonical configuration fingerprint. A change requires a new wording/binding review.
APPROVED = "63e0d724c6f406b528bdd69822bdd08b27f71ec56c38b764b6258177f640dce0"


def money(value: object) -> Decimal:
    import re
    if not isinstance(value, str) or not re.fullmatch(r"(?:0|[1-9][0-9]{0,11})\.[0-9]{2}", value):
        raise ValueError("Expected exact INR string")
    return Decimal(value)


Amount = Annotated[Decimal, BeforeValidator(money)]
Limit = Annotated[Amount, Field(gt=0)]
Clause = Annotated[str, Field(pattern=r"^CSHP-V1-[0-9]{2}\.[0-9]{2}$")]
Operation = Literal["match", "within", "member", "elapsed", "wait", "complete",
                    "distinct", "net", "reconcile", "occupancy", "actual", "cap", "available"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class Metadata(Strict):
    code: Literal["CSHP-2026"]
    insurer: Literal["CareShield Demo Insurance"]
    type: Literal["individual_hospitalization"]


class Coverage(Strict):
    balance_scope: Literal["person_policy"]
    carry_forward: bool
    proportional: bool


class Benefits(Strict):
    general_day: Limit
    icu_day: Limit
    combined_day: Limit
    ambulance_episode: Limit


class Eligibility(Strict):
    formal: bool
    offset: Literal["+05:30"]
    minimum_minutes: int = Field(gt=0)
    whole_stay: bool


class Waiting(Strict):
    days: int = Field(gt=0)
    exception: Literal["confirmed_accidental_injury"]
    related_prior: Literal["review"]


class Documents(Strict):
    claim_form: Literal["one"]
    hospital_bill: Literal["one_or_more"]
    discharge_summary: Literal["one_at_final_optional_at_submission"]


class Precision(Strict):
    currency_scale: int
    tolerance: Amount
    rounding: Literal["reject"]
    whole_units: bool


class Rule(Strict):
    id: str = Field(pattern="^V1-[A-Z]+$")
    name: str
    inputs: list[str] = Field(min_length=1)
    operation: Operation
    clauses: list[Clause] = Field(min_length=1)
    unit: Literal["INR/episode", "documents", "matches", "date", "status", "class",
                  "answer", "minutes", "days", "INR", "reason", "episode", "procedure",
                  "findings", "product", "INR/day", "units"]
    missing: Literal["Ask", "Hold"]
    reviewer_required: bool


class Rules(Strict):
    schema_version: int
    metadata: Metadata
    currency: Literal["INR"]
    coverage: Coverage
    hospitalization: Eligibility
    categories: list[Literal["general", "icu", "ambulance", "doctor", "nursing",
                             "surgery", "dialysis", "medicine", "diagnostic"]]
    limits: Benefits
    waiting: Waiting
    day_care: list[Literal["cataract_surgery", "dialysis_session"]]
    exclusions: list[Literal["standalone_outpatient", "registration", "personal_comfort",
                             "purely_cosmetic", "outside_episode", "other_transport"]]
    comfort: list[Literal["television_rental", "visitor_meals", "attendant_accommodation"]]
    documents: Documents
    validation: Precision
    rules: list[Rule]


class PolicyFixture(Strict):
    title: str
    version: int
    valid_from: date
    valid_to: date
    limit_amount: Limit
    rules_json: Rules

    @model_validator(mode="after")
    def check_approval(self) -> Self:
        rules = self.rules_json.rules
        if self.valid_from > self.valid_to or len({r.id for r in rules}) != len(rules):
            raise ValueError("Invalid period or duplicate rules")
        canonical = json.dumps(self.model_dump(mode="json"), sort_keys=True)
        if hashlib.sha256(canonical.encode()).hexdigest() != APPROVED:
            raise ValueError("Configuration differs from approved v1 metadata or bindings")
        return self


def load_policy(raw: bytes) -> PolicyFixture:
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("Repeated JSON field")
        return obj

    json.loads(raw, object_pairs_hook=unique)
    return PolicyFixture.model_validate_json(raw)
