"""Scoped account operations. Each public function owns its transaction."""
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session, aliased

from app.core import security, tokens
from app.services.session_service import _active
from app.services.history import record
from app.models import AuditLog, AuthSession, Claim, User
from app.schemas.auth import RegistrationRequest


class Refused(Exception):
    """Account action not permitted."""


def _revoke(db: Session, user: User) -> None:
    db.execute(update(AuthSession).where(
        AuthSession.scope_id == user.scope_id, AuthSession.user_id == user.id,
        AuthSession.revoked_at.is_(None)
    ).values(revoked_at=datetime.now(timezone.utc)))


def _audit(db: Session, user: User, event: str, reason: str, actor: UUID | None = None) -> None:
    db.add(AuditLog(scope_id=user.scope_id, subject_user_id=user.id, actor_id=actor,
                    event_code=event, reason_code=reason))


def provision(db: Session, scope: UUID, data: RegistrationRequest, *, recover: bool) -> None:
    encoded = security.hash_password(data.password.get_secret_value())
    with db.begin():
        # Serialize even when there is no user row yet. The next READ COMMITTED
        # statement sees any preceding operator's committed bootstrap.
        isolation = db.execute(
            text("SELECT current_setting('transaction_isolation'), pg_advisory_xact_lock(:key)"),
            {"key": int.from_bytes(scope.bytes[:8], "big", signed=True)},
        ).scalar_one()
        if isolation != "read committed":
            raise Refused()
        user = db.scalar(select(User).where(
            User.scope_id == scope, User.email == data.email
        ).with_for_update().execution_options(populate_existing=True))
        if recover:
            if not user or user.role != "admin":
                raise Refused()
            user.password_hash = encoded
            user.active = True
            _revoke(db, user)
            _audit(db, user, "admin_recovered", "recovery")
        else:
            if user or db.scalar(select(User.id).where(User.scope_id == scope, User.role == "admin")):
                raise Refused()
            user = User(scope_id=scope, email=data.email, password_hash=encoded,
                        role="admin", active=True)
            db.add(user)
            db.flush()
            _audit(db, user, "admin_provisioned", "bootstrap")


EVENTS = ("admin_provisioned", "admin_recovered", "role_changed",
          "account_deactivated", "account_activated")
ACTIONS = {"reviewer": "Make reviewer", "applicant": "Change to applicant",
           "disable": "Deactivate account", "enable": "Reactivate account"}
PAGE_SIZE = 10
PUBLIC = (User.id, User.email, User.role, User.active, User.created_at, User.updated_at)


def _admin(db: Session, access: tokens.Access, scope: UUID, *, lock: bool = False) -> User:
    actor, _ = _active(db, access, scope, lock=lock)
    if actor.role != "admin":
        raise Refused()
    return actor


def _page(db: Session, statement, number: int) -> dict:
    if not 1 <= number <= 100000:
        raise Refused()
    rows = db.execute(statement.offset((number - 1) * PAGE_SIZE).limit(PAGE_SIZE + 1)).all()
    return dict(rows=rows[:PAGE_SIZE], more=len(rows) > PAGE_SIZE, number=number)


def accounts(db: Session, access: tokens.Access, scope: UUID, *, email: str = "",
             role: str = "", status: str = "", number: int = 1) -> dict:
    if role not in ("", "applicant", "reviewer", "admin") or status not in ("", "active", "disabled"):
        raise Refused()
    with db.begin():
        _admin(db, access, scope)
        query = select(*PUBLIC).where(User.scope_id == scope)
        if email:
            query = query.where(User.email.contains(email.strip().lower(), autoescape=True))
        if role:
            query = query.where(User.role == role)
        if status:
            query = query.where(User.active.is_(status == "active"))
        return _page(db, query.order_by(User.email), number)


def activity(db: Session, access: tokens.Access, scope: UUID, *,
             overview: bool = False, event: str = "", number: int = 1) -> dict:
    if event and event not in EVENTS:
        raise Refused()
    with db.begin():
        _admin(db, access, scope)
        actor = aliased(User)
        log = AuditLog
        query = select(log.created_at, log.event_code, log.reason_code,
                       actor.email.label("actor"), User.email.label("subject")).join_from(
            log, User, (User.id == log.subject_user_id) & (User.scope_id == scope)
        ).outerjoin(actor, (actor.id == log.actor_id) & (actor.scope_id == scope)).where(
            log.scope_id == scope, log.event_code.in_(EVENTS)
        ).order_by(log.created_at.desc(), log.id.desc())
        if event:
            query = query.where(log.event_code == event)
        if not overview:
            return _page(db, query, number)
        counts = db.execute(select(
            func.count(User.id), func.count().filter(User.active),
            func.count().filter(User.role == "applicant"),
            func.count().filter(User.role == "reviewer"), func.count().filter(~User.active)
        ).where(User.scope_id == scope)).one()
        return dict(counts=counts, rows=db.execute(query.limit(5)).all())


def _eligible(target, actor_id: UUID, action: str) -> None:
    if (not target or target.id == actor_id or target.role not in ("applicant", "reviewer")
            or action not in ACTIONS or (not target.active and action in ("applicant", "reviewer"))):
        raise Refused()


def details(db: Session, access: tokens.Access, scope: UUID, uid: UUID, action: str):
    with db.begin():
        actor = _admin(db, access, scope)
        target = db.execute(select(*PUBLIC).where(User.scope_id == scope, User.id == uid)).one_or_none()
        _eligible(target, actor.id, action)
        return target


def change(db: Session, access: tokens.Access, scope: UUID, uid: UUID, action: str,
           password: str, version: str) -> bool:
    if not 1 <= len(password) <= 128 or action not in ACTIONS or uid == access.user_id:
        raise Refused()
    with db.begin():
        encoded = _admin(db, access, scope).password_hash
    if not security.verify_password(password, encoded):
        raise Refused()

    with db.begin():
        actor = _admin(db, access, scope, lock=True)
        if actor.password_hash != encoded:
            raise Refused()
        user = db.scalar(select(User).where(User.scope_id == scope, User.id == uid)
                         .with_for_update().execution_options(populate_existing=True))
        _eligible(user, actor.id, action)
        if action in ("applicant", "reviewer"):
            if user.role == action:
                return False
            event, reason = "role_changed", "role_change"
        else:
            if user.active == (action == "enable"):
                return False
            event, reason = (("account_activated", "admin_action") if action == "enable"
                             else ("account_deactivated", "deactivation"))
        if user.updated_at.isoformat() != version or access.expires <= tokens.now():
            raise Refused()
        if event == "role_changed":
            record(db, actor, "role_changed", subject_id=user.id, reason="role_change",
                   old_role=user.role, new_role=action)
            user.role = action
        else:
            user.active = action == "enable"
        user.updated_at = datetime.now(timezone.utc)
        if action in ("disable", "applicant"):
            outstanding = select(Claim).where(Claim.scope_id == scope, Claim.reviewer_id == user.id,
                                              Claim.status.in_(("submitted", "under_review", "needs_information")))
            for row in db.scalars(outstanding.order_by(Claim.id).with_for_update()):
                row.reviewer_id = None
                record(db, actor, "assignment_removed", row, previous_reviewer=user.id,
                       reason="deactivation" if action == "disable" else "role_change")
        _revoke(db, user)
        _audit(db, user, event, reason, actor.id)
        return True
