"""Operator-only read-only reconciliation. Pass the private subtree and trusted metadata."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from typing import Iterable

from .base import Stored, StorageError
from .local import check_path
from .validation import MAX_BYTES


def inspect(root: Path, records: Iterable[Stored]) -> dict[str, int]:
    counts = Counter()
    check_path(root)
    expected = {}
    for obj in records:
        expected[(obj.namespace.value, obj.key.hex)] = obj.metadata
    for folder in ("policy", "claim", "validation"):
        directory = root/folder
        check_path(directory)
        if not directory.exists():
            counts["missing_directories"] += 1
            continue
        for path in directory.iterdir():
            try:
                check_path(path)
                if not path.is_file() or path.stat().st_nlink != 1:
                    counts["unsafe"] += 1
                    continue
                if folder == "validation":
                    counts["pending" if path.suffix == ".pending" else "temporary"] += 1
                    continue
                meta = expected.pop((folder, path.name), None)
                if not meta:
                    counts["unexpected"] += 1
                elif path.stat().st_size != meta.size_bytes or not 0 < meta.size_bytes <= MAX_BYTES:
                    counts["size_mismatch"] += 1
                else:
                    with path.open("rb") as stream:
                        digest = sha256(stream.read(MAX_BYTES+1)).digest()
                    counts["ok" if digest == meta.sha256 else "checksum_mismatch"] += 1
            except (StorageError, OSError):
                counts["unreadable"] += 1
    counts["missing"] = len(expected)
    return dict(counts)


def inspect_database(root, session):
    from sqlalchemy import select
    from app.models import ClaimDocument, Policy
    from app.services.intake import original

    with session.no_autoflush:
        return inspect(root, (original(row) for model in (Policy, ClaimDocument)
                              for row in session.scalars(select(model))))
