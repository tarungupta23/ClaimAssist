from uuid import uuid4

import jwt
import pytest

from app.core.tokens import Access, InvalidAccess, issue, now, verify
from tests.test_auth_core import enabled


def test_roundtrip():
    s = enabled()
    start = now()
    a = Access(uuid4(), uuid4(), start, start + 900)
    token = issue(s, a)
    assert verify(s, token) == a
    with pytest.raises(InvalidAccess):
        verify(enabled(), token)


@pytest.mark.parametrize("change", [
    {"iss": "other"}, {"aud": "other"}, {"purpose": "refresh"}, {"sub": "invalid"},
    {"jti": "bad"}, {"exp": 1}, {"nbf": 1}, {"iat": True}, {"exp": "9999999999"},
    {"iat": []}, {"aud": ["claimassist-browser"]}, "long", "expired", "future",
    "none", "HS384", *["omit-" + k for k in "iss aud sub jti purpose exp iat nbf".split()],
])
def test_rejection(change):
    s = enabled()
    start = now()
    claims = dict(sub=str(uuid4()), jti=str(uuid4()), iss=s.jwt_issuer, aud=s.jwt_audience,
                  iat=start, nbf=start, exp=start + 900, purpose="access")
    alg = "HS256"
    if isinstance(change, dict):
        claims.update(change)
    elif change.startswith("omit-"):
        del claims[change[5:]]
    elif change == "long":
        claims["exp"] += 1
    elif change == "expired":
        claims.update(iat=start-100, nbf=start-100, exp=start-1)
    elif change == "future":
        claims.update(iat=start+30, nbf=start+30)
    else:
        alg = change
    token = jwt.encode(claims, None if alg == "none" else s.jwt_secret.get_secret_value(), algorithm=alg)
    with pytest.raises(InvalidAccess):
        verify(s, token)
