"""Local authenticated console. No credentials in arguments, files or reports."""
from dataclasses import asdict, replace
from getpass import getpass, GetPassWarning
import json
import math
from statistics import median
import sys
from time import perf_counter
from uuid import uuid4
import warnings

from sqlalchemy import event, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.migration_target import DEVELOPMENT, SEARCH, verified_connection
from app.core.retrieval_preservation import verify_index_schema
from app.models import PolicyChunk, User
from app.schemas.auth import LoginRequest
from app.services.auth_service import DEVELOPMENT_SCOPE, RegistrationLimiter
from app.services.clauses import PDF, extract
from app.services.embedding import MiniLM, validate
from app.services.intake import Intake
from app.services.retrieval import Target, corpus, current, eligible, index_policy, search
from app.services.session_service import login, logout


def require(ok):
    if not ok:
        raise ValueError("Verification stopped")


def summary(values):
    return dict(n=len(values), median=round(median(values), 3),
                p95=round(sorted(values)[math.ceil(.95 * len(values))-1], 3))


def verify_index(reader, target, model):
    expected = corpus(model)
    require(len(expected) == len({c.clause for c in expected}) == 77)
    db = reader.db
    with db.begin():
        policy = eligible(reader, target)
        require(current(db, policy, expected))
        rows = list(db.scalars(select(PolicyChunk).where(PolicyChunk.policy_id == policy.id)
                               .order_by(PolicyChunk.position).execution_options(populate_existing=True)))
        validate([row.embedding for row in rows], len(expected))
        for chunk, row in zip(expected, rows, strict=True):
            require(row.search_vector and row.indexed_at and
                    all(getattr(row, k) == v for k, v in asdict(chunk).items()))
        return tuple(db.execute(text("""
            SELECT sha256(convert_to(to_jsonb(c)::text,'UTF8'))
            FROM policy_chunks c ORDER BY position
        """)).scalars())


def protected(db):
    # Exclude only the four policy fields set by the indexer.
    with db.begin():
        result = []
        for table in ("users", "auth_sessions", "audit_logs", "policies", "claims",
                      "claim_documents", "claim_revisions", "business_events"):
            row = "to_jsonb(r)"
            if table == "policies":
                row += " - 'index_status' - 'embedding_model' - 'dimension' - 'updated_at'"
            result.append(tuple(db.scalars(text(
                f"SELECT sha256(convert_to(({row})::text,'UTF8')) FROM public.{table} r ORDER BY id"
            ))))
        return result


def activate(reader, target, model):
    baseline = protected(reader.db)
    with reader.db.begin():
        policy = eligible(reader, target, True)
        if policy.index_status == "ready":
            require(current(reader.db, policy, corpus(model)))
        else:
            require(policy.index_status == "pending" and policy.dimension is None
                    and policy.embedding_model is None
                    and not reader.db.scalar(text("SELECT EXISTS(SELECT FROM policy_chunks)")))
    changed = index_policy(reader, target, model)
    first = verify_index(reader, target, model)
    require(baseline == protected(reader.db))
    require(not index_policy(reader, target, model))
    require(first == verify_index(reader, target, model))
    require(baseline == protected(reader.db))
    print("Activated" if changed else "Already ready", "77 verified chunks. Repeat unchanged.")


def measure(reader, target, model):
    from tests.retrieval_run import labels, metrics, MODES, REPORT
    cases = labels(extract(PDF.read_bytes())[1])
    verify_index(reader, target, model)
    for invalid in (replace(target, scope=uuid4()), replace(target, version=2)):
        try:
            search(reader, invalid, cases[0]["question"], model)
        except PermissionError:
            continue
        raise ValueError("Isolation failure")
    report = {}
    for mode in MODES:
        def ask(case, timings):
            start = perf_counter()
            hits = search(reader, target, case["question"], model, mode=mode, top=20, timings=timings)
            timings["total"] = 1000*(perf_counter()-start)
            require(hits and all(h.target == target for h in hits))
            return [h.passage.clause for h in hits]

        warm = ask(cases[0], {})
        require(warm == ask(cases[0], {}))
        samples, scores, rankings = [], [], {}
        for case in cases:
            timing = {}
            ids = ask(case, timing)
            rankings[case["id"]] = ids[:5]
            scores.append(metrics(ids, {a["clause"] for a in case["expected"]}))
            samples.append(timing)
        means = {k: sum(s[k] for s in scores)/len(scores) for k in scores[0]}
        durations = {k: summary([s[k] for s in samples]) for k in samples[0]}
        report[mode] = dict(metrics=means, ms=durations, clauses=rankings)
        print(mode, means, durations["total"], flush=True)
    REPORT.mkdir(parents=True, exist_ok=True)
    (REPORT/"development.json").write_text(json.dumps(report, indent=2), encoding="utf8")


def inspect(reader, target, model):
    while True:
        question = input("Synthetic policy question only (Enter to quit): ").strip()
        if not question:
            return
        mode = input("semantic / keyword / hybrid [hybrid]: ").strip().lower() or "hybrid"
        count = input("Top results 1-10 [5]: ").strip() or "5"
        if mode not in ("semantic", "keyword", "hybrid") or count not in {str(i) for i in range(1, 11)}:
            print("Invalid mode or result count.")
            continue
        start = perf_counter()
        hits = search(reader, target, question, model, mode=mode, top=int(count))
        print(f"{len(hits)} results in {1000*(perf_counter()-start):.1f} ms")
        for i, hit in enumerate(hits, 1):
            c = hit.passage
            print(i, c.clause, c.title, "pages", c.page, "-", c.end_page)
            print("Dense rank and cosine", hit.dense_rank, hit.similarity,
                  "Keyword rank and score", hit.keyword_rank, hit.lexical, "RRF", hit.fused)
            print(c.body)


def main(args):
    if args not in (["activate", "--development"], ["inspect", "--development"],
                    ["measure", "--development"]):
        return 2
    if not all(s.isatty() for s in (sys.stdin, sys.stdout, sys.stderr)):
        return 2
    settings = Settings()
    require(settings.auth_enabled and settings.app_env == "development")
    if args[0] == "activate" and not settings.policy_steward_email:
        print("Configure the authorized POLICY_STEWARD_EMAIL in this process.")
        return 2
    model = MiniLM()
    corpus(model)
    if args[0] != "inspect":
        model.session
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        data = LoginRequest(email=getpass("Synthetic account email (hidden): "),
                            password=getpass("Password (hidden): "))
    with verified_connection(list(DEVELOPMENT), settings) as conn:
        require(conn.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one() == SEARCH)
        verify_index_schema(conn)
        conn.rollback()
        with Session(conn, expire_on_commit=False) as db:
            @event.listens_for(db, "before_flush")
            def protect_accounts(session, *_):
                require(not any(isinstance(row, User) for row in session.dirty))

            grant = login(db, data, settings, scope=DEVELOPMENT_SCOPE, ip="127.0.0.1",
                          limiter=RegistrationLimiter())
            try:
                reader = Intake(db, grant.access, settings.policy_steward_email, None)
                policies = [p for p in reader.catalogue() if p["verified"] and p["version"] == 1]
                require(len(policies) == 1)
                print("1. CareShield v1", policies[0]["index_status"])
                if input("Select 1 to continue or Enter to cancel: ").strip() != "1":
                    return 0
                target = Target(policies[0]["id"], 1, DEVELOPMENT_SCOPE)
                if args[0] == "activate":
                    activate(reader, target, model)
                if args[0] == "inspect":
                    inspect(reader, target, model)
                else:
                    measure(reader, target, model)
            finally:
                db.rollback()
                logout(db, grant.access, DEVELOPMENT_SCOPE, grant.proof, grant.proof)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv[1:]))
    except (Exception, KeyboardInterrupt):
        print("Stopped. Verify configuration, authorization, model and current index state before retrying.")
        raise SystemExit(1) from None
