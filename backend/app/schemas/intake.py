from datetime import date
from decimal import Decimal
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class Create(Input):
    policy_id: UUID


class Revision(Input):
    version: str = Field(min_length=1, max_length=48)


class Details(Revision):
    requested_amount: str | None = Field(None, pattern=r"^[0-9]{1,12}(\.[0-9]{1,2})?$")
    treatment_start: date | None = None
    treatment_end: date | None = None

    @model_validator(mode="after")
    def valid(self) -> Self:
        if self.requested_amount is not None and Decimal(self.requested_amount) <= 0:
            raise ValueError("Positive amount required")
        if (self.treatment_start is None) != (self.treatment_end is None):
            raise ValueError("Enter both dates")
        if self.treatment_start and self.treatment_end < self.treatment_start:
            raise ValueError("Dates out of order")
        return self


class Upload(Revision):
    kind: Literal["claim_form", "hospital_bill", "discharge_summary"]


class Verify(Input):
    confirm: Literal["yes"]


class Submit(Revision, Verify):
    pass

class Release(Submit):
    reason: Literal["workload", "conflict"]


class Correction(Submit):
    reason: Literal["missing_information", "clarification"]
    requested: Literal["claim_form", "hospital_bill", "discharge_summary",
                       "requested_amount", "treatment_dates"]


class Replacement(Details, Verify):
    requested_amount: str = Field(pattern=r"^[0-9]{1,12}(\.[0-9]{1,2})?$")
    treatment_start: date
    treatment_end: date
