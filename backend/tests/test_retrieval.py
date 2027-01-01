"""No network, PostgreSQL or model downloads."""
from dataclasses import replace
from datetime import datetime, timezone
from io import StringIO
from uuid import uuid4

from alembic import command
from alembic.config import Config
import pytest

from app.core.migration_review import inventory
from app.services import clauses as source
from app.services.embedding import MiniLM, validate
from app.services.retrieval import Hit, Target, compatible, fuse, search
from tests.retrieval_run import labels, metrics


class Words:
    def count(self, text):
        return len(text.split())


def test_policy():
    raw = source.PDF.read_bytes()
    pages, clauses = source.extract(raw)
    assert len(pages) == 16 and len(clauses) == 77
    assert len(labels(clauses)) == 16
    items = source.chunks(pages, clauses, Words())
    assert items == source.chunks(*source.extract(raw), Words())
    assert len(set(i.chunk_key for i in items)) == len(items)
    for item in items:
        assert item.body == pages[item.page-1][item.start_offset:item.end_offset]
    assert "INR 5,000.00" in next(i.body for i in items if i.clause.endswith("07.01"))


@pytest.mark.parametrize("bad", [b"", b"bad", b"%PDF-", b"x" * 1024])
def test_invalid(bad):
    with pytest.raises(ValueError):
        source.extract(bad)


def test_map_tamper(tmp_path, monkeypatch):
    fake = tmp_path/"map.json"
    fake.write_bytes(source.MAP.read_bytes().replace(b'"page_start": 3', b'"page_start": 9'))
    monkeypatch.setattr(source, "MAP", fake)
    with pytest.raises(ValueError):
        source.extract(source.PDF.read_bytes())


def test_boundary():
    assert list(source.parts("One. Two. Three.", lambda x: len(x)<=10)) == ["One. Two.", "Three."]
    with pytest.raises(ValueError):
        list(source.parts("Too long", lambda x: False))
    assert source.locate(["", "", "abcd", "xyz"], 5) == (4, 0)


@pytest.mark.parametrize("values", [[1], [0]*384, [2]*384, [float("nan")]*384, [float("inf")]*384])
def test_reject_vector(values):
    with pytest.raises(ValueError):
        validate([values], 1)


def test_incompatible(monkeypatch):
    provider = MiniLM()
    monkeypatch.setattr(provider, "revision", "stale")
    with pytest.raises(ValueError):
        compatible(provider)


def test_lexical_empty():
    assert search(None, None, "!?...", MiniLM(), mode="keyword") == []
    with pytest.raises(ValueError):
        search(None, None, "word", MiniLM(), top=0)


def test_rrf():
    items = source.chunks(*source.extract(source.PDF.read_bytes()), Words())
    target = Target(uuid4(), 1, uuid4())
    a, b, c = [Hit(target, x, datetime.now(timezone.utc), similarity=0.4) for x in items[:3]]
    result = fuse([a, b], [replace(b, lexical=0.2), c, c])
    assert len(result) == 3
    best = result[0]
    assert best.passage == b.passage
    assert best.fused == pytest.approx(1/62 + 1/61)
    assert (best.dense_rank, best.keyword_rank, best.similarity, best.lexical) == (2, 1, 0.4, 0.2)
    assert result[1].fused == 1/61 and result[2].fused == 1/62
    assert fuse([], []) == []
    ties = fuse([b], [a])
    assert [h.passage.chunk_key for h in ties] == sorted([a.passage.chunk_key,b.passage.chunk_key])


def test_clause_metrics():
    assert metrics(["x","x","a"], {"a","b"}) == dict(hit1=0, hit3=1, hit5=1, recall=.5, mrr=.5)
    assert metrics(list("12345a"), {"a"})["mrr"] == 0


def test_sql():
    inventory()
    output = StringIO()
    command.upgrade(Config("alembic.ini", output_buffer=output), "b741ec68d309:d4b32790ac61", sql=True)
    sql = output.getvalue()
    assert "VECTOR(384)" in sql and "USING gin" in sql
    assert "REFERENCES policies" in sql and "GENERATED ALWAYS" in sql
    assert "DROP " not in sql and "DELETE FROM" not in sql

def test_multipage_span():
    c = source.Clause("CSHP-V1-99.99", "Heading", "Title", 3, 4, 4, 6, "First. Second")
    pages = ["", "", "abc First.", "Second"]
    item, = source.chunks(pages, [c], Words())
    assert (item.page, item.end_page, item.start_offset, item.end_offset) == (3, 4, 4, 6)


def test_missing_or_corrupt_cache(tmp_path, monkeypatch):
    from app.services import embedding
    monkeypatch.setattr(embedding, "CACHE", tmp_path)
    with pytest.raises(RuntimeError):
        embedding.artifact("model.onnx")
    (tmp_path/"model.onnx").write_bytes(b"invalid")
    with pytest.raises(RuntimeError):
        embedding.artifact("model.onnx")


def test_query_limits_without_model():
    class VeryLong(MiniLM):
        def count(self, text):
            return 257
    with pytest.raises(ValueError, match="too long"):
        search(None, None, "word", VeryLong())


def test_fused_identity_includes_policy():
    item = source.chunks(*source.extract(source.PDF.read_bytes()), Words())[0]
    target = Target(uuid4(), 1, uuid4())
    a = Hit(target, item, datetime.now(timezone.utc))
    b = replace(a, target=replace(target, policy_id=uuid4()))
    assert len(fuse([a], [b])) == 2
