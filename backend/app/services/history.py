from app.models import BusinessEvent, ClaimRevision


def record(db, actor, code, claim=None, **details):
    if claim is not None:
        details.setdefault("previous_status", claim.status)
        details.setdefault("previous_reviewer", claim.reviewer_id)
        details.update(subject_id=claim.applicant_id, claim_id=claim.id, policy_id=claim.policy_id,
                       revision=claim.revision, new_status=claim.status, new_reviewer=claim.reviewer_id)
    db.add(BusinessEvent(scope_id=actor.scope_id, actor_id=actor.id, event_code=code, **details))


def snapshot(db, row, policy):
    db.add(ClaimRevision(scope_id=row.scope_id, claim_id=row.id, owner_id=row.applicant_id,
                         policy_id=row.policy_id, policy_version=policy.version, revision=row.revision,
                         amount=row.requested_amount, treatment_start=row.treatment_start,
                         treatment_end=row.treatment_end, submitted_at=row.submitted_at,
                         origin="submission"))
