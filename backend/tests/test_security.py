import pytest
from argon2 import PasswordHasher

from app.core.security import (
    PasswordError, hash_password, needs_rehash, validate_password, verify_password,
)


def test_exact_password_and_random_salt(caplog):
    value = "  Moonlit café 星 42  "
    first, second = hash_password(value), hash_password(value)
    assert first.startswith("$argon2id$") and first != second
    assert first.split("$")[4] != second.split("$")[4]
    assert verify_password(value, first)
    for wrong in (value.strip(), value.lower(), value.replace("é", "e\u0301"), value + "x"):
        assert not verify_password(wrong, first)
    assert not needs_rehash(first)
    assert value not in first and value not in caplog.text and first not in caplog.text


def test_old_cost():
    older = PasswordHasher(memory_cost=19456, time_cost=2, parallelism=1)
    assert needs_rehash(older.hash("a synthetic example only"))


@pytest.mark.parametrize("size", [14, 15, 128, 129])
def test_length(size):
    value = "a" * (size - 1) + "星"
    if size in (15, 128):
        validate_password(value)
    else:
        with pytest.raises(ValueError):
            hash_password(value)


@pytest.mark.parametrize("value", ["Password123456!", "PasswordPassword!", "123456789012345", " " * 20,
                                   "correct horse battery staple", "a" * 21])
def test_blocked(value):
    with pytest.raises(ValueError) as error:
        validate_password(value)
    assert value not in str(error.value)


@pytest.mark.parametrize("bad", ["invalid-marker", "$argon2id$broken-marker"])
def test_malformed(bad, caplog):
    for function in (lambda: verify_password("synthetic-pass-marker", bad),
                     lambda: needs_rehash(bad)):
        with pytest.raises(PasswordError) as exc:
            function()
        assert bad not in repr(exc.value) + caplog.text
        assert "synthetic-pass-marker" not in str(exc.value)
