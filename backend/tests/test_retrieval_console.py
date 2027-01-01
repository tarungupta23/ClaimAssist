from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from tools import retrieval_console as console


def test_no_credentials_in_args():
    assert console.main(["activate", "--development", "unexpected"]) == 2


def test_refuse_redirect(monkeypatch):
    monkeypatch.setattr(console.sys, "stdin", SimpleNamespace(isatty=lambda: False))
    assert console.main(["activate", "--development"]) == 2


def test_latency_summary():
    assert console.summary(list(range(1,21))) == {"n":20, "median":10.5, "p95":19}


def test_inspect(monkeypatch, capsys):
    prompts = iter(["general room", "keyword", "20", "general room", "hybrid", "3", ""])
    monkeypatch.setattr("builtins.input", lambda prompt: next(prompts))
    chunk = SimpleNamespace(clause="CSHP-V1-07.01", page=8, end_page=8, title="Room", body="Sample")
    hit = SimpleNamespace(passage=chunk, dense_rank=1, keyword_rank=2,
                          similarity=.5, lexical=.4, fused=.032)
    rank = MagicMock(return_value=[hit])
    monkeypatch.setattr(console, "search", rank)
    console.inspect(None, None, None)
    rank.assert_called_once_with(None, None, "general room", None, mode="hybrid", top=3)
    out = capsys.readouterr().out
    assert "Invalid" in out and "CSHP-V1-07.01" in out and "Sample" in out and "0.032" in out


@pytest.mark.parametrize("fault", ["changed", "repeated", "drift", None])
def test_activation_verifies_repeat(monkeypatch, fault):
    reader = MagicMock()
    monkeypatch.setattr(console, "protected", MagicMock(side_effect=[1, 1, 2 if fault == "drift" else 1]))
    monkeypatch.setattr(console, "eligible", lambda *_: SimpleNamespace(
        index_status="pending", dimension=None, embedding_model=None))
    reader.db.scalar.return_value = False
    monkeypatch.setattr(console, "index_policy", MagicMock(side_effect=[True, fault=="repeated"]))
    monkeypatch.setattr(console, "verify_index", MagicMock(side_effect=[1, 2 if fault=="changed" else 1]))
    if fault:
        with pytest.raises(ValueError):
            console.activate(reader, None, None)
    else:
        console.activate(reader, None, None)
    assert console.index_policy.call_count == 2
