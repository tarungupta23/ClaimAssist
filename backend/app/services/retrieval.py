"""Shared CareShield evidence. Scope comes from an authenticated Intake session."""
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from functools import lru_cache
from time import perf_counter
import re
from uuid import UUID

from sqlalchemy.orm import defer
from sqlalchemy import case, delete, func, insert, select, text

from app.models import Policy, PolicyChunk as Row
from app.services.auth_service import DEVELOPMENT_SCOPE
from app.services.clauses import Chunk, CODE, ID, PDF, PIPELINE, chunks, extract
from app.services.embedding import DIM, LIMIT, MODEL, REV, Provider, validate
from app.services.intake import Intake, SOURCE

MODEL_TAG = MODEL + "@" + REV


@dataclass(frozen=True)
class Target:
    policy_id: UUID
    version: int
    scope: UUID


@dataclass(frozen=True)
class Hit:
    target: Target
    passage: Chunk
    indexed_at: datetime
    similarity: float | None = None
    lexical: float | None = None
    dense_rank: int | None = None
    keyword_rank: int | None = None
    fused: float | None = None
    code: str = CODE
    source: str = SOURCE.hex()
    pipeline: str = PIPELINE
    model: str = MODEL_TAG


def fuse(dense: list[Hit], keyword: list[Hit], k=60) -> list[Hit]:
    if k < 1:
        raise ValueError("Invalid fusion constant")
    merged = {}
    for is_dense, rows in ((True, dense), (False, keyword)):
        seen = set()
        for rank, hit in enumerate(rows, 1):
            key = (hit.target, hit.passage.chunk_key)
            if key in seen:
                continue
            seen.add(key)
            prev = merged.get(key, hit)
            score = (prev.fused or 0) + 1 / (k + rank)
            merged[key] = (replace(prev, dense_rank=rank, fused=score) if is_dense else
                           replace(prev, keyword_rank=rank, lexical=hit.lexical, fused=score))
    return sorted(merged.values(), key=lambda h: (-h.fused, h.passage.chunk_key))


@lru_cache(maxsize=1)
def corpus(provider: Provider) -> tuple[Chunk, ...]:
    return tuple(chunks(*extract(PDF.read_bytes()), provider))


def eligible(service: Intake, target: Target, write=False):
    db = service.db
    db.execute(text("SELECT set_config('statement_timeout','15s',true), "
                    "set_config('lock_timeout','4s',true)"))
    user = service.actor(manage=write, lock=write)
    if target.scope != DEVELOPMENT_SCOPE or user.scope_id != target.scope or target.version != 1:
        raise PermissionError("Unavailable policy")
    # Readers see one generation across the manifest and both rankers.
    locked = db.scalar(select(Policy).where(Policy.id == target.policy_id)
                       .execution_options(populate_existing=True).with_for_update(read=not write))
    if not locked:
        raise PermissionError("Unavailable policy")
    policy = service.policy(target.policy_id)
    if policy.version != target.version or policy.source_hash != SOURCE:
        raise PermissionError("Unavailable policy")
    return policy


def current(db, policy, expected):
    if (policy.index_status, policy.embedding_model, policy.dimension) != ("ready", MODEL_TAG, DIM):
        return False
    rows = db.execute(select(Row.chunk_key, Row.digest, Row.pipeline, Row.position,
                             func.sha256(func.convert_to(Row.retrieval, "UTF8"))).where(
        Row.policy_id == policy.id).order_by(Row.position)).all()
    return rows == [(x.chunk_key, x.digest, PIPELINE, x.position, x.digest) for x in expected]


def compatible(provider):
    if (provider.model, provider.revision) != (MODEL, REV):
        raise ValueError("Embedding revision mismatch")


def index_policy(service: Intake, target: Target, provider: Provider, *, rebuild=False):
    compatible(provider)
    db = service.db
    with db.begin():
        eligible(service, target, True)
    expected = corpus(provider)
    with db.begin():
        if not rebuild and current(db, eligible(service, target, True), expected):
            return False
    vectors = provider.encode([x.retrieval for x in expected])
    validate(vectors, len(expected))
    with db.begin():
        policy = eligible(service, target, True)
        if not rebuild and current(db, policy, expected):
            return False
        db.execute(delete(Row).where(Row.policy_id == policy.id))
        db.execute(insert(Row), [dict(asdict(x), policy_id=policy.id, pipeline=PIPELINE, embedding=v)
                                 for x, v in zip(expected, vectors, strict=True)])
        policy.embedding_model, policy.dimension, policy.index_status = MODEL_TAG, DIM, "ready"
        db.flush()
        if not current(db, policy, expected):
            raise ValueError("Incomplete index")
    return True


def rank(db, target, expected, question, vector, limit):
    query = select(Row).options(defer(Row.embedding), defer(Row.search_vector)).join(Policy).where(
        Row.policy_id == target.policy_id, Policy.version == target.version,
        Policy.source_hash == SOURCE, Policy.verified_at.is_not(None),
        Policy.verified_by.is_not(None), Policy.index_status == "ready",
        Policy.embedding_model == MODEL_TAG, Policy.dimension == DIM, Row.pipeline == PIPELINE)
    if vector is not None:
        score = 1 - Row.embedding.cosine_distance(vector)
    else:
        terms = re.findall(r"[^\W_]+", question.casefold())
        if not terms:
            return []
        # Only word tokens and our own OR separators reach the bound web-search parser.
        ts = func.websearch_to_tsquery("english", " OR ".join(terms))
        exact = Row.clause.in_(ID.findall(question.upper()))
        score = func.ts_rank_cd(Row.search_vector, ts, 32) + case((exact, 1), else_=0)
        query = query.where(Row.search_vector.bool_op("@@")(ts) | exact)
    query = query.add_columns(score.label("score")).order_by(score.desc(), Row.chunk_key).limit(limit)
    results = []
    for i, (row, value) in enumerate(db.execute(query.execution_options(populate_existing=True)), 1):
        chunk = expected[row.position]
        if any(getattr(row, name) != v for name, v in asdict(chunk).items()):
            raise ValueError("Evidence mismatch")
        values = dict(similarity=float(value), dense_rank=i) if vector is not None else dict(
            lexical=float(value), keyword_rank=i)
        results.append(Hit(target, chunk, row.indexed_at, **values))
    return results


def search(service: Intake, target: Target, question: str, provider: Provider, *,
           mode="hybrid", top=5, dense_pool=20, keyword_pool=20, k=60,
           timings: dict[str, float] | None = None) -> list[Hit]:
    started = perf_counter()

    def mark(stage):
        nonlocal started
        now = perf_counter()
        if timings is not None:
            timings[stage] = (now - started) * 1000
        started = now

    compatible(provider)
    if (mode not in ("semantic", "keyword", "hybrid") or len(question) > 1000
            or not 1 <= top <= min(dense_pool, keyword_pool) or max(dense_pool, keyword_pool) > 100
            or "\x00" in question or k < 1):
        raise ValueError("Invalid search settings")
    if not re.search(r"[^\W_]", question):
        return []
    if provider.count(question) > LIMIT:
        raise ValueError("Query too long")
    expected = corpus(provider)
    mark("prepare")
    vector = None
    if mode != "keyword":
        vectors = provider.encode([question])
        validate(vectors, 1)
        vector = vectors[0]
        mark("embedding")
    db = service.db
    with db.begin():
        policy = eligible(service, target)
        mark("authorization")
        if not current(db, policy, expected):
            return []
        mark("integrity")
        dense = rank(db, target, expected, question, vector, dense_pool) if vector is not None else []
        if vector is not None:
            mark("semantic")
        lexical = rank(db, target, expected, question, None, keyword_pool) if mode != "semantic" else []
        if mode != "semantic":
            mark("keyword")
        results = (fuse(dense, lexical, k) if mode == "hybrid" else dense or lexical)[:top]
        if mode == "hybrid":
            mark("fusion")
    mark("finish")
    return results
