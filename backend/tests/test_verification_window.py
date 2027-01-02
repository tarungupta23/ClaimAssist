"""No live configuration, files or database needed."""
from contextlib import nullcontext
from unittest.mock import MagicMock

import pytest

from tools import verification_window as window


def test_inventory():
    window.inventory()
    assert [len(window.tables_at(r)) for r in window.CHAIN[-3:]] == [9, 10, 12]


@pytest.mark.parametrize("failure,steps", [
    ("pooled", 0), ("locked", 0), ("intermediate", 1), ("final", 2),
    ("transaction", 1), ("ambiguous", 2), ("files", 0), (None, 2)
])
def test_window(monkeypatch, failure, steps):
    db = MagicMock()
    db.dialect.name = "postgresql"
    db.exec_driver_sql.return_value.scalar_one.return_value = window.SEARCH
    tx = db.get_transaction.return_value
    connect = MagicMock(return_value=nullcontext(db))
    migrate = MagicMock()
    inspect = MagicMock(return_value="original")
    for key in ("WINDOW", "Settings", "source", "restore_test", "report", "files"):
        monkeypatch.setattr(window, key, MagicMock())
    monkeypatch.setattr(window, "verified_connection", connect)
    monkeypatch.setattr(window, "_pinned_step", migrate)
    monkeypatch.setattr(window, "inspect", inspect)
    if failure in ("pooled", "locked", "intermediate", "final"):
        index = ("pooled", "locked", "intermediate", "final").index(failure)
        inspect.side_effect = ["original"] * (index + 1) + ["drift", "original"]
    if failure == "transaction":
        # Simulate loss only after the first DDL step.
        tx.is_active = True
        migrate.side_effect = lambda *_: setattr(tx, "is_active", False)
    if failure == "ambiguous":
        tx.commit.side_effect = RuntimeError()
    if failure == "files":
        window.files.side_effect = window.TargetError()
    with pytest.raises(window.TargetError) if failure else nullcontext():
        window.run(True)
    assert migrate.call_count == steps
    assert tx.commit.call_count == int(failure in ("ambiguous", None))
    if steps:
        assert connect.call_args.kwargs["read_only"]
    if not failure:
        assert [c.args[1] for c in inspect.call_args_list] == [
            window.SEARCH, window.SEARCH, window.SEARCH, window.EXTRACTION,
            window.VERIFICATION, window.VERIFICATION, window.VERIFICATION]
        assert connect.call_args.kwargs["pooled"]
