"""Opt-in Phase 4 acceptance. The only live target is a new disposable database."""
from dataclasses import replace
import json
from pathlib import Path
from statistics import mean, median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import uuid4

from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.runtime.environment import EnvironmentContext
from alembic.script import ScriptDirectory
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.migration_review import inventory, verify_schema
from app.core.migration_target import HISTORY, SEARCH, Settings
from app.services.auth_service import DEVELOPMENT_SCOPE
from app.services.clauses import PDF, extract, stats, PIPELINE, SOURCE
from app.services.embedding import MiniLM, download
from app.services.retrieval import Target, corpus, index_policy, search
from app.services.storage.local import LocalStorage
from tests.acceptance import require, run, empty_database, upgrade
from tests.test_intake import seed, upload

REPORT = PDF.parents[2] / "tmp/phase4"
MODES = ("keyword", "semantic", "hybrid")


def labels(clauses):
    cases = json.loads(Path(__file__).with_name("retrieval_dev.json").read_bytes())
    source = {c.clause: c for c in clauses}
    require(len({case["id"] for case in cases}) == len(cases) == 16)
    for case in cases:
        require(case["version"] == 1)
        for item in case["expected"]:
            c = source[item["clause"]]
            require(item["page"] == c.page and item["reason"] in c.body and item["anchor"] in item["reason"])
    return cases


def metrics(ranked, gold):
    top = list(dict.fromkeys(ranked))[:5]
    first = next((n for n, cid in enumerate(top, 1) if cid in gold), 0)
    return {**{f"hit{k}": int(0 < first <= k) for k in (1, 3, 5)},
            "recall": len(set(top) & gold) / len(gold), "mrr": 1/first if first else 0}


def now():
    return perf_counter() * 1000


def measure(reader, target, model, cases):
    results = {}
    for mode in MODES:
        rows = []
        for case in cases:
            start = now()
            hits = search(reader, target, case["question"], model, mode=mode, top=20)
            elapsed = now()-start
            ranked = [h.passage.clause for h in hits]
            scores = metrics(ranked, {a["clause"] for a in case["expected"]})
            rows.append(dict(id=case["id"], ms=elapsed, scores=scores,
                             hits=[dict(clause=h.passage.clause, page=h.passage.page, text=h.passage.body,
                                        dense=h.dense_rank, keyword=h.keyword_rank,
                                        cosine=h.similarity, lexical=h.lexical, rrf=h.fused) for h in hits]))
        summary = {key: mean(r["scores"][key] for r in rows) for key in rows[0]["scores"]}
        summary["median_ms"] = median(r["ms"] for r in rows)
        results[mode] = dict(summary=summary, rows=rows)
        print(mode, summary, "misses at five", [r["id"] for r in rows if not r["scores"]["hit5"]], flush=True)
    return results


def fingerprints(conn):
    return [tuple(conn.exec_driver_sql(
        f"SELECT sha256(convert_to(to_jsonb(r)::text,'UTF8')) FROM {name} r ORDER BY id").scalars())
        for name in sorted(set(Base.metadata.tables) - {"policy_chunks","claim_extractions","claim_checks","check_citations"})]


def migrate(conn):
    before = fingerprints(conn)
    inventory()
    scripts = ScriptDirectory(str(Path(__file__).resolve().parents[1] / "alembic"))

    def step(current, context):
        require(current == (HISTORY,))
        return scripts._upgrade_revs(SEARCH, current)

    with EnvironmentContext(Config(), scripts, fn=step, destination_rev=SEARCH) as env:
        env.configure(connection=conn)
        env.run_migrations()
    require(fingerprints(conn) == before)
    context = MigrationContext.configure(conn)
    require(context.get_current_heads() == (SEARCH,))
    require(conn.exec_driver_sql("SELECT count(*) FROM policy_chunks").scalar_one() == 0)
    from sqlalchemy import MetaData
    metadata = MetaData(naming_convention=Base.metadata.naming_convention)
    for table in Base.metadata.sorted_tables:
        if table.name not in {"claim_extractions","claim_checks","check_citations"}:
            table.to_metadata(metadata)
    differences = compare_metadata(context, metadata)
    if differences:
        print("Drift", [d[0] if isinstance(d, tuple) else "column" for d in differences])
    require(not differences)
    print("Incremental migration, prior rows and nine-table metadata passed", flush=True)


def allowed_failure(fn):
    try:
        fn()
    except (PermissionError, HTTPException, ValueError):
        return
    raise ValueError("Expected refusal")


def scenario(conn, model, cases, report):
    empty_database(conn)
    conn.exec_driver_sql("CREATE EXTENSION vector")
    upgrade(conn, True)
    verify_schema(conn, HISTORY)
    print("Fresh PostgreSQL to history head passed", flush=True)
    with TemporaryDirectory() as folder, Session(conn, join_transaction_mode="create_savepoint",
                                                  expire_on_commit=False) as db:
        staff, other, owner, _, admin = seed(db, LocalStorage(Path(folder)/"uploads"))
        pid = staff.publish(upload(PDF.read_bytes()))["id"]
        target = Target(pid, 1, DEVELOPMENT_SCOPE)
        allowed_failure(lambda: index_policy(staff, target, model))
        staff.verify(pid)
        migrate(conn)
        allowed_failure(lambda: index_policy(other, target, model))
        start = now()
        require(index_policy(staff, target, model))
        report["index_ms"] = now()-start
        require(not index_policy(staff, target, model))
        print("Index ms", report["index_ms"], "repeat unchanged", flush=True)
        def probe(t=target, actor=owner):
            return search(actor, t, cases[0]["question"], model)
        allowed_failure(lambda: probe(replace(target, scope=uuid4())))
        allowed_failure(lambda: probe(replace(target, version=2)))
        allowed_failure(lambda: probe(replace(target, policy_id=uuid4())))
        allowed_failure(lambda: probe(actor=admin))
        for sql in ("UPDATE policies SET dimension=768",
                    "UPDATE policies SET embedding_model='incompatible'",
                    "UPDATE policy_chunks SET retrieval='stale' WHERE position=0"):
            saved = conn.begin_nested()
            conn.exec_driver_sql(sql)
            require(probe() == [])
            saved.rollback()
        saved = conn.begin_nested()
        conn.exec_driver_sql("UPDATE policies SET index_status='retired'")
        allowed_failure(probe)
        saved.rollback()
        saved = conn.begin_nested()
        conn.exec_driver_sql("DELETE FROM policy_chunks WHERE position=0")
        require(probe() == [])
        saved.rollback()
        # Inject a failure after replacement starts and check the previous generation.
        from sqlalchemy import event
        injected = []
        def fail_insert(connection, cursor, sql, parameters, context, executemany):
            if sql.startswith("INSERT INTO policy_chunks"):
                injected.append(True)
                raise ValueError("Controlled rollback probe")
        event.listen(conn, "before_cursor_execute", fail_insert)
        try:
            allowed_failure(lambda: index_policy(staff, target, model, rebuild=True))
        finally:
            event.remove(conn, "before_cursor_execute", fail_insert)
        require(injected == [True] and len(probe()) == 5)
        require([h.passage.chunk_key for h in probe()] == [h.passage.chunk_key for h in probe()])
        require(conn.exec_driver_sql("SELECT count(*) FROM policy_chunks").scalar_one() == len(corpus(model)))
        print("Isolation, incomplete index and rollback passed", flush=True)
        report["results"] = measure(owner, target, model, cases)


def main(action):
    if action == "download":
        download()
        return
    REPORT.mkdir(exist_ok=True, parents=True)
    pages, clauses = extract(PDF.read_bytes())
    cases = labels(clauses)
    audit = dict(source=SOURCE.hex(), pipeline=PIPELINE, pages=len(pages),
                 clauses=[dict(id=c.clause, page=c.page, end=c.end_page, offset=c.start_offset,
                               stop=c.end_offset) for c in clauses])
    (REPORT/"extraction.json").write_text(json.dumps(audit, indent=2), encoding="utf8")
    if action == "extract":
        print(len(pages), len(clauses))
        return
    if action == "examples":
        data = json.loads((REPORT/"isolated-postgres.json").read_bytes())
        require(data["source"] == SOURCE.hex() and data["revision"] == MiniLM.revision)
        for i, case in enumerate(cases):
            print(case["id"], case["question"])
            for mode in MODES:
                hit = data["results"][mode]["rows"][i]["hits"][0]
                print(mode, hit["clause"], hit["page"], hit["text"][:140])
        return
    import psutil
    process = psutil.Process()
    model = MiniLM()
    items = corpus(model)
    report = dict(stats=stats(items), revision=model.revision, source=SOURCE.hex())
    print(report["stats"])
    if action == "preview":
        return
    require(action in ("model", "--isolated-postgres") and __debug__)
    report["before_mib"] = process.memory_info().rss / 2**20
    start = now()
    model.session
    report["load_ms"] = now()-start
    start = now()
    model.encode([cases[0]["question"]])
    report["first_query_ms"] = now()-start
    start = now()
    vectors = model.encode([x.retrieval for x in items])
    report["encode_ms"] = now()-start
    report["dimension"] = len(vectors[0])
    report["after_mib"] = process.memory_info().rss / 2**20
    latencies = []
    for case in cases:
        start = now()
        model.encode([case["question"]])
        latencies.append(now()-start)
    report["query_ms"] = median(latencies)
    print(report, flush=True)
    if action == "--isolated-postgres":
        run(Settings(), scenario=lambda conn, _: scenario(conn, model, cases, report))
    (REPORT/(action.strip("-")+".json")).write_text(json.dumps(report, indent=2), encoding="utf8")


if __name__ == "__main__":
    try:
        main(*sys.argv[1:])
    except Exception as exc:
        import traceback
        print("Stopped", type(exc).__name__, getattr(getattr(exc, "orig", None), "sqlstate", None),
              [(Path(f.filename).name, f.lineno) for f in traceback.extract_tb(exc.__traceback__)
               if "site-packages" not in f.filename])
        raise SystemExit(1) from None
