from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from secrets import token_urlsafe
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import csrf, security, tokens
from app.core.config import Settings
from app.models import AuditLog, AuthSession, User
from app.schemas.auth import LoginRequest
from app.services.auth_service import RegistrationLimiter


@lru_cache(maxsize=1)
def _dummy() -> str:
    return security.hash_password(token_urlsafe(32))


@dataclass(frozen=True, repr=False)
class Grant:
    access: tokens.Access
    proof: str
    role: str


def login(db: Session, data: LoginRequest, settings: Settings, *, scope: UUID,
          ip: str, limiter: RegistrationLimiter) -> Grant:
    limiter.check(ip, scope, data.email)
    with db.begin():
        account = db.execute(select(User.id, User.password_hash, User.active).where(
            User.scope_id == scope, User.email == data.email
        )).one_or_none()

    # No transaction or row lock during expensive password work.
    password = data.password.get_secret_value()
    dummy = _dummy()  # Pay the one-time initialization cost on either path.
    encoded = account.password_hash if account else dummy
    correct = security.verify_password(password, encoded)
    if not correct or not account or not account.active:
        raise tokens.InvalidAccess()
    replacement = security.hash_password(password) if security.needs_rehash(encoded) else None

    with db.begin():
        user = db.scalar(select(User).where(
            User.id == account.id, User.scope_id == scope, User.email == data.email
        ).with_for_update().execution_options(populate_existing=True))
        if not user or not user.active or user.password_hash != encoded:
            raise tokens.InvalidAccess()
        if replacement:
            user.password_hash = replacement
        start = tokens.now()
        access = tokens.Access(user.id, uuid4(), start, start + settings.jwt_access_minutes * 60)
        proof = token_urlsafe(32)
        db.add(AuthSession(
            id=access.session_id, scope_id=scope, user_id=user.id,
            created_at=datetime.fromtimestamp(start, timezone.utc),
            expires_at=datetime.fromtimestamp(access.expires, timezone.utc),
            csrf_digest=csrf.digest(proof),
        ))
        return Grant(access, proof, user.role)


@dataclass(frozen=True, repr=False)
class Identity:
    email: str
    role: str
    digest: bytes


def _active(db: Session, access: tokens.Access, scope: UUID, *,
            lock: bool = False) -> tuple[User, AuthSession]:
    if lock:
        # Acquire the account before its grant, matching recovery and bulk revocation.
        db.scalar(select(User.id).where(User.scope_id == scope, User.id == access.user_id)
                  .with_for_update())
    statement = select(User, AuthSession).join(AuthSession, User.sessions).where(
        User.id == access.user_id, User.scope_id == scope,
        AuthSession.id == access.session_id, AuthSession.scope_id == scope,
    ).execution_options(populate_existing=True)
    pair = db.execute(statement.with_for_update() if lock else statement).one_or_none()
    if not pair:
        raise tokens.InvalidAccess()
    user, grant = pair
    if (not user.active or user.id != access.user_id or grant.user_id != user.id
            or grant.id != access.session_id or grant.scope_id != scope or user.scope_id != scope
            or grant.revoked_at is not None or grant.expires_at <= datetime.now(timezone.utc)
            or grant.expires_at.timestamp() != access.expires):
        raise tokens.InvalidAccess()
    return user, grant


def current(db: Session, access: tokens.Access, scope: UUID) -> Identity:
    with db.begin():
        user, grant = _active(db, access, scope)
        return Identity(user.email, user.role, grant.csrf_digest)


def logout(db: Session, access: tokens.Access, scope: UUID, cookie: str, proof: str) -> None:
    with db.begin():
        user, grant = _active(db, access, scope, lock=True)
        csrf.check_session(cookie, proof, grant.csrf_digest)
        grant.revoked_at = datetime.now(timezone.utc)
        db.add(AuditLog(scope_id=scope, actor_id=user.id, subject_user_id=user.id,
                        event_code="session_revoked", reason_code="logout"))
