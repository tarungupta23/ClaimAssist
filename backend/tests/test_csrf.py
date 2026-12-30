import pytest
from fastapi import HTTPException, Request

from app.core import csrf
from tests.test_auth_core import enabled


def test_nonce(monkeypatch):
    s = enabled()
    nonce, signed = csrf.anonymous(s)
    csrf.check_anonymous(s, signed, nonce)
    for value, cookie in [("", signed), (nonce, signed+"a"), (nonce[::-1], signed)]:
        with pytest.raises(HTTPException):
            csrf.check_anonymous(s, cookie, value)
    monkeypatch.setattr(csrf, "now", lambda: int(signed.split(".")[1]))
    with pytest.raises(HTTPException):
        csrf.check_anonymous(s, signed, nonce)


def test_session_proof():
    a, b = csrf.token_urlsafe(32), csrf.token_urlsafe(32)
    csrf.check_session(a, a, csrf.digest(a))
    for cookie, proof in [(a,b), (b,b), (a,"")]:
        with pytest.raises(HTTPException):
            csrf.check_session(cookie, proof, csrf.digest(a))


@pytest.mark.parametrize("ref,valid", [("",False), ("http://127.0.0.1:8000/docs",True),
                                         ("http://127.0.0.1:8000.evil.test/",False)])
def test_referer(ref, valid):
    request = Request(dict(type="http", scheme="http", method="POST", path="/auth/login",
                           client=("127.0.0.1", 1), headers=[(b"host", b"127.0.0.1:8000"),
                                                           (b"referer", ref.encode())]))
    if valid:
        csrf.check_peer(request, enabled())
        assert csrf.submitted(request, "a"*43) == "a"*43
    else:
        with pytest.raises(HTTPException):
            csrf.check_peer(request, enabled())
