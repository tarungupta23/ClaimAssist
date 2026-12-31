from collections import deque
from hashlib import blake2b
from math import ceil
from secrets import token_bytes
from threading import Lock
from time import monotonic
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import DatabaseUnavailable
from app.core.security import hash_password
from app.models import AuditLog, User
from app.schemas.auth import RegistrationRequest

# Public identifier, never a credential. Only the local development router uses it.
DEVELOPMENT_SCOPE = uuid5(NAMESPACE_URL, "urn:claimassist:local-development")


class RateLimited(Exception):
    def __init__(self, retry_after: int):
        self.retry_after = retry_after


class RegistrationLimiter:
    """Single-process sliding windows. Refuse overflow instead of evicting active limits."""
    WINDOW = 900
    CAPACITY = 4096
    ACCOUNT_LIMIT = 5
    IP_LIMIT = 20

    def __init__(self) -> None:
        self._key = token_bytes(32)
        self._lock = Lock()
        self._hits: dict[bytes, deque[float]] = {}

    def check(self, ip: str, scope: UUID, email: str) -> None:
        with self._lock:
            now = monotonic()
            for key, hits in list(self._hits.items()):
                while hits and hits[0] <= now - self.WINDOW:
                    hits.popleft()
                if not hits:
                    del self._hits[key]
            for value, limit in ((f"ip:{ip}", self.IP_LIMIT), (f"account:{scope}:{email}", self.ACCOUNT_LIMIT)):
                digest = blake2b(value.encode(), key=self._key, digest_size=16).digest()
                if digest not in self._hits and len(self._hits) >= self.CAPACITY:
                    raise RateLimited(self.WINDOW)
                hits = self._hits.setdefault(digest, deque())
                if len(hits) >= limit:
                    raise RateLimited(max(1, ceil(hits[0] + self.WINDOW - now)))
                hits.append(now)


def register_applicant(db: Session, data: RegistrationRequest, *, ip: str,
                       scope: UUID, limiter: RegistrationLimiter) -> None:
    """Own one transaction on a fresh request session. No account information returned."""
    limiter.check(ip, scope, data.email)
    encoded = hash_password(data.password.get_secret_value())
    user = User(scope_id=scope, email=data.email, password_hash=encoded,
                role="applicant", active=True)
    try:
        with db.begin():
            db.add(user)
            db.flush()  # Obtain the new UUID and let PostgreSQL arbitrate competing inserts.
            db.add(AuditLog(scope_id=scope, subject_user_id=user.id,
                            event_code="account_created", reason_code="registration"))
    except IntegrityError as exc:
        if (getattr(exc.orig, "sqlstate", None) == "23505"
                and getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
                == "uq_users_scope_id_email"):
            return
        raise DatabaseUnavailable() from None
    except SQLAlchemyError:
        raise DatabaseUnavailable() from None
