import json

import pytest

from app.schemas.policy import load_policy
from tools.policy import DIR, MAP, verify


def test_publication():
    raw = (DIR/"policy.json").read_bytes()
    policy = load_policy(raw)
    assert load_policy(policy.model_dump_json().encode()) == policy
    verify()
    rows = json.loads(MAP.read_bytes())["clauses"]
    assert len(rows) == 77
    assert rows[0]["page_start"] == 3 and rows[-1]["page_end"] == 16


@pytest.mark.parametrize("field,value", [
    ("limit_amount", "-1.00"), ("limit_amount", "1.001"), ("limit_amount", "NaN"),
    ("limit_amount", 500000), ("version", 2), ("valid_from", "2026-02-30"),
    ("valid_to", "2027-01-01"), ("rules_json.limits.general_day", "0.00"),
    ("rules_json.limits.icu_day", "Infinity"), ("rules_json.documents.extra", True),
    ("rules_json.rules.0.operation", "execute"), ("rules_json.rules.0.id", None),
    ("rules_json.rules.1.id", "V1-VERSION"), ("rules_json.rules.0.clauses", []),
    ("rules_json.rules.0.clauses.0", "CSHP-V1-02.01"),
    ("rules_json.rules.0.inputs", ["arbitrary expression"]),
])
def test_unapproved(field, value):
    obj = json.loads((DIR/"policy.json").read_bytes())
    part = obj
    *keys, name = field.split(".")
    for key in keys:
        part = part[int(key) if key.isdigit() else key]
    if value is None:
        del part[name]
    else:
        part[int(name) if name.isdigit() else name] = value
    with pytest.raises(ValueError):
        load_policy(json.dumps(obj).encode())
