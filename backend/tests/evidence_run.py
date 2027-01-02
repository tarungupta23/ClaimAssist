"""Development-only comparison. No held-out files or development DB access."""
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

import psutil
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.migration_review import verify_schema
from app.core.migration_target import HISTORY
from app.services.auth_service import DEVELOPMENT_SCOPE
from app.services.clauses import PDF, SOURCE, PIPELINE, extract
from app.services.embedding import MODEL, REV, DIM
from app.services.evidence import (boundary, cross, embedder, select_evidence,
                                   verified_rows, corpus)
from app.services.reranking import download, rerank
from app.services.retrieval import Target, index_policy, search
from app.services.storage.local import LocalStorage
from tests.acceptance import empty_database, require, run, upgrade
from tests.retrieval_run import labels, metrics, migrate
from tests.test_intake import seed, upload

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1]/"tmp/phase5"


def datasets():
    frozen = json.loads((HERE/"phase4_baseline.json").read_bytes())
    for name, file in (("labels", "retrieval_dev.json"), ("challenge", "evidence_dev.json")):
        digest = hashlib.sha256((HERE/file).read_text(encoding="utf8").encode()).hexdigest()
        require(digest == frozen[name])
    clauses = extract(PDF.read_bytes())[1]
    require(frozen["clauses"] == [c.clause for c in clauses])
    require([frozen[k] for k in ("source","pipeline","model","revision","dimensions","pool","rrf","fts","version")]
            == [SOURCE.hex(), PIPELINE, MODEL, REV, DIM, 20, 60, "english", 1])
    original = labels(clauses)
    require(frozen["questions"] == {x["id"]:[a["clause"] for a in x["expected"]] for x in original})
    extra = json.loads((HERE/"evidence_dev.json").read_bytes())
    require(len({x["id"] for x in extra}) == len(extra) == 28)
    for case in extra:
        require(case["version"] == 1 and case["abstain"] == (not case["expected"]))
        for label in case["expected"]:
            require(any(c.clause == label["clause"] and c.page == label["page"]
                        and label["anchor"] in c.body for c in clauses))
    return {"original":original, "challenge":extra}


def distribution(values):
    return {"n":len(values), "median":round(statistics.median(values), 3),
            "p95":round(sorted(values)[math.ceil(.95*len(values))-1], 3)}


def timed(fn):
    start = perf_counter()
    result = fn()
    return result, 1000*(perf_counter()-start)


def bench():
    proc = psutil.Process()
    def rss():
        return round(proc.memory_info().rss / 2**20, 1)
    items = corpus(embedder)
    passages = [i.retrieval for i in items[:20]]
    question = "What limits apply to hospital beds?"
    embedder.encode([question])
    before = rss()
    _, load = timed(lambda: (cross.tokenizer, cross.session))
    loaded = rss()
    cpu = proc.cpu_times()
    _, cold = timed(lambda: cross.score(question, passages[:10]))
    timings = {}
    for n in (10,20):
        runs = [timed(lambda: cross.score(question, passages[:n])) for _ in range(5)]
        require(all(scores == runs[0][0] for scores, _ in runs))
        timings[n] = distribution([ms for _, ms in runs])
    end = proc.cpu_times()
    stats = dict(load=load, cold10=cold, warm=timings, before=before, loaded=loaded, after=rss(),
                 peak_mib=getattr(proc.memory_info(),"peak_wset",0)/2**20,
                 cpu_seconds=end.user+end.system-cpu.user-cpu.system)
    print(stats, flush=True)
    for idx in sorted(range(10),key=lambda i:-runs[0][0][i])[:3]:
        print(items[idx].clause, items[idx].page, round(runs[0][0][idx],3))
    return stats


def assess(question, target, hits, budget, expected, stored):
    order, ms = timed(lambda: rerank(question, target, hits, cross if budget else None,
                                    budget=budget or 10))
    report = boundary(question) or select_evidence(question,target,order,expected,stored)
    return dict(ids=[r.hit.passage.clause for r in order.rows], extra_ms=ms,
                fallback=bool(order.reason), status=report.status,
                evidence=[c.chunk.clause for c in report.citations],
                invalid="Citation validation failed" in report.note)


def summarize(records):
    answerable = [r for r in records if r["gold"]]
    negative = [r for r in records if not r["gold"]]
    result = {}
    for name in ("vector","hybrid","cross10","cross20"):
        values = [metrics(r[name]["ids"],set(r["gold"])) for r in answerable]
        data = {k:round(statistics.mean(v[k] for v in values),5) for k in values[0]}
        data["ms"] = distribution([r[name]["ms"] for r in records])
        if name != "vector":
            data.update(overhead=distribution([r[name]["extra_ms"] for r in records]),
                        fallback=sum(r[name]["fallback"] for r in records),
                        supported=sum(r[name]["status"]=="Supported passages" for r in answerable),
                        abstain=sum(r[name]["status"]!="Supported passages" for r in negative),
                        citations=sum(len(r[name]["evidence"]) for r in records),
                        invalid=sum(r[name]["invalid"] for r in records),
                        complete=sum(set(r["gold"])<=set(r[name]["evidence"]) for r in answerable))
        result[name]=data
    return result


def compare(staff, target, cases, expected, stored):
    records = []
    for case in cases:
        q = case["question"]
        def retrieve(mode):
            return search(staff, target, q, embedder, mode=mode, top=20)
        vector, vtime = timed(lambda:retrieve("semantic"))
        hybrid, htime = timed(lambda:retrieve("hybrid"))
        require(vector and hybrid)
        record = dict(id=case["id"], gold=[g["clause"] for g in case["expected"]],
                      vector=dict(ids=[v.passage.clause for v in vector[:5]], ms=vtime))
        for name, n in (("hybrid",0),("cross10",10),("cross20",20)):
            row = assess(q,target,hybrid,n,expected,stored)
            row["ms"] = htime + row["extra_ms"]
            record[name] = row
        records.append(record)
        if len(records)%8 == 0:
            print(len(records), "questions measured",flush=True)
    summary = summarize(records)
    print(summary,flush=True)
    return dict(summary=summary, rows=records)


def scenario(conn, cases, output):
    empty_database(conn)
    conn.exec_driver_sql("CREATE EXTENSION vector")
    upgrade(conn, True)
    verify_schema(conn, HISTORY)
    with TemporaryDirectory() as folder, Session(conn, join_transaction_mode="create_savepoint",
                                                  expire_on_commit=False) as db:
        staff, *_ = seed(db, LocalStorage(Path(folder)/"uploads"))
        pid = staff.publish(upload(PDF.read_bytes()))["id"]
        staff.verify(pid)
        migrate(conn)
        target = Target(pid,1,DEVELOPMENT_SCOPE)
        require(index_policy(staff,target,embedder))
        expected = corpus(embedder)
        stored = verified_rows(staff,target,expected)
        require(len(stored) == len(expected) == 77)
        for mode in ("semantic","hybrid"):
            search(staff,target,"What is a hospital episode?",embedder,mode=mode)
        for name, group in cases.items():
            print(name,flush=True)
            output[name] = compare(staff,target,group,expected,stored)
    require(not Path(folder).exists())


def main(action):
    if action == "download":
        download()
        return
    require(action in ("bench","--isolated-postgres") and __debug__)
    cases = datasets()
    OUT.mkdir(parents=True,exist_ok=True)
    output = dict(resources=bench())
    if action == "--isolated-postgres":
        run(Settings(), scenario=lambda conn, _:scenario(conn, cases, output))
    (OUT/(action.strip("-")+".json")).write_text(json.dumps(output,indent=2),encoding="utf8")


if __name__ == "__main__":
    try:
        main(*sys.argv[1:])
    except Exception as exc:
        import traceback
        print("Stopped",type(exc).__name__,getattr(getattr(exc,"orig",None),"sqlstate",None),
              [(Path(f.filename).name,f.lineno) for f in traceback.extract_tb(exc.__traceback__)
               if "site-packages" not in f.filename])
        raise SystemExit(1) from None
