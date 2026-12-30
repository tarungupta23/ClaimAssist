"""Local password policy and Argon2id helpers. Never log inputs or results."""
from threading import BoundedSemaphore

from argon2 import PasswordHasher, Type
from argon2.exceptions import HashingError, InvalidHashError, VerificationError, VerifyMismatchError

_HASHER = PasswordHasher(memory_cost=65536, time_cost=3, parallelism=1, type=Type.ID)
_SLOTS = BoundedSemaphore(2)

# Project-authored demo blocklist. No third-party corpus or remote queries.
_COMMON = {
    "password123456", "passwordpassword", "password123456789", "password1234567",
    "password12345678", "password1234567890", "123456789012345",
    "1234567890123456", "12345678901234567890", "123456789123456789",
    "qwertyuiopasdfghjkl", "qwertyuiop123456", "qwerty123456789",
    "letmeinletmeinletmein", "iloveyouiloveyou", "welcome123456789",
    "thisisapassword", "thisismypassword", "thisisatestpassword",
    "mysecretpassword", "correcthorsebatterystaple", "claimassist12345",
    "claimassistpassword", "changemechangeme", "administrator123",
    "abcdefghijklmnopqrstuvwxyz", "qwertyuiopasdfg", "qwertyuiopasdfgh",
    "passwordpassword123", "1234567890abcdef", "letmein123456789",
}


class PasswordError(Exception):
    """Internal password processing failure, distinct from a wrong password."""


def validate_password(password: str) -> None:
    if not 15 <= len(password) <= 128:
        raise ValueError("Password length outside policy.")
    # Compare a separate blocklist key only. Hash the exact original string.
    key = "".join(password.casefold().split()).rstrip("!@#$%.")
    if len(set(password)) == 1 or not key or key in _COMMON:
        raise ValueError("Common password.")
    try:
        password.encode("utf-8")
    except UnicodeError:
        raise ValueError("Invalid password encoding.") from None


def hash_password(password: str) -> str:
    validate_password(password)
    try:
        with _SLOTS:
            return _HASHER.hash(password)
    except HashingError:
        raise PasswordError("Password hashing unavailable.") from None


def verify_password(password: str, encoded: str) -> bool:
    try:
        with _SLOTS:
            return _HASHER.verify(encoded, password)
    except VerifyMismatchError:
        return False
    except (InvalidHashError, VerificationError, UnicodeError):
        raise PasswordError("Password verification unavailable.") from None


def needs_rehash(encoded: str) -> bool:
    try:
        return _HASHER.check_needs_rehash(encoded)
    except (InvalidHashError, ValueError, UnicodeError):
        raise PasswordError("Invalid stored verifier.") from None
