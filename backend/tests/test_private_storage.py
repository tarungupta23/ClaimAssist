from dataclasses import replace
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from subprocess import TimeoutExpired

import pymupdf
import pytest

from app.services.storage import local, validation
from app.services.storage.base import InvalidPDF, Namespace, StorageError
from app.services.storage.local import LocalStorage
from tools.claims import SAMPLES

RAW = (SAMPLES/"claims/DEMO-001/claim_form.pdf").read_bytes()
MIME = "application/pdf"


def parse(raw, name="document.pdf", mime=MIME):
    return validation.validate(BytesIO(raw), BytesIO(), name, mime)


@pytest.mark.parametrize("path", list(SAMPLES.rglob("*.pdf")), ids=lambda p: p.name)
def test_samples(path):
    raw = path.read_bytes()
    result = parse(raw)
    assert result.size_bytes == len(raw)
    assert result.sha256 == sha256(raw).digest()


def test_boundary():
    # Place padding before the cross-reference table and update its byte offset.
    prefix, pointer = RAW.rsplit(b"startxref", 1)
    offset = int(pointer.split()[0])
    tail = prefix[offset:] + b"startxref\n0000000\n%%EOF"
    start = 5_000_000 - len(tail)
    raw = prefix[:offset].ljust(start-1) + b"\n" + tail.replace(
        b"\n0000000\n", f"\n{start}\n".encode())
    assert parse(raw).size_bytes == 5_000_000
    with pytest.raises(InvalidPDF, match="large"):
        parse(raw+b"\n")


@pytest.mark.parametrize("name,mime", [
    ("a.txt", MIME), ("a.pdf", "text/plain"), ("../doc.pdf", MIME),
    ("C:\\report.pdf", MIME), ("a.pdf:stream.pdf", MIME), ("a.pdf.exe", MIME),
])
def test_bad_upload(name, mime):
    with pytest.raises(InvalidPDF):
        parse(RAW, name, mime)


@pytest.mark.parametrize("data", [b"", b"hello", b"%PDF-1.7\nbroken\n%%EOF"])
def test_bad_bytes(data):
    with pytest.raises(InvalidPDF):
        parse(data)


@pytest.mark.parametrize("kind,reason", [
    ("scan", "text_readable"), ("locked", "encrypted"), ("pages", "limit"),
])
def test_generated_negative(kind, reason):
    with pymupdf.open() as doc:
        page = doc.new_page()
        options = {}
        if kind == "scan":
            page.draw_rect((50, 50, 150, 150))
        else:
            page.insert_text((50, 50), "Synthetic text for a validation fixture")
            if kind == "locked":
                options.update(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="fixture-only")
            else:
                for _ in range(validation.MAX_PAGES):
                    doc.new_page()
        data = doc.tobytes(**options)
    with pytest.raises(InvalidPDF, match=reason):
        parse(data)


def test_timeout(monkeypatch):
    def slow(*args, **kwargs):
        raise TimeoutExpired("parser", 1)
    monkeypatch.setattr(validation.subprocess, "run", slow)
    with pytest.raises(InvalidPDF, match="limit"):
        parse(RAW)


@pytest.fixture
def store(tmp_path):
    return LocalStorage(tmp_path/"uploads")


def save(store, namespace=Namespace.CLAIM, data=RAW):
    return store.save(namespace, BytesIO(data), "sample.pdf", MIME)


def test_storage(store):
    first, second = save(store), save(store)
    assert first.key.version == 4 and first.key != second.key
    assert first.metadata == second.metadata
    assert store.read(first) == RAW
    with pytest.raises(StorageError):
        store.read(replace(first, namespace=Namespace.POLICY))
    with pytest.raises(StorageError):
        store.read(replace(first, key="../untrusted"))
    with pytest.raises(StorageError):
        save(store, "../static")
    store.discard_uncommitted(first)
    with pytest.raises(StorageError):
        store.read(first)
    assert store.read(second) == RAW
    assert not list((store.root/"validation").iterdir())


def test_collision(store, monkeypatch):
    first = save(store, Namespace.POLICY)
    monkeypatch.setattr(local, "uuid4", lambda: first.key)
    with pytest.raises(StorageError):
        save(store, Namespace.POLICY)
    assert store.read(first) == RAW
    assert not list((store.root/"validation").iterdir())


def test_failed_publication(store, monkeypatch):
    def fail(*args):
        raise OSError("private detail")
    with pytest.raises(InvalidPDF):
        save(store, data=b"")
    monkeypatch.setattr(local.os, "link", fail)
    with pytest.raises(StorageError, match="^private_storage_unavailable$"):
        save(store)
    assert not list(store.root.glob("*/*"))


@pytest.mark.parametrize("folder", ["static/uploads", "templates/uploads", "samples/uploads",
                                    "private/../uploads", "docs"])
def test_root(tmp_path, folder):
    with pytest.raises(StorageError):
        LocalStorage(tmp_path/folder)


def test_static_route_isolation():
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as client:
        for path in ("/static/uploads/example.pdf", "/uploads/example.pdf",
                     "/samples/claims/DEMO-001/claim_form.pdf"):
            assert client.get(path).status_code == 404


def test_extraction_budget(monkeypatch):
    monkeypatch.setattr(validation, "MAX_TEXT", 5)
    with pytest.raises(InvalidPDF, match="limit"):
        parse(RAW)


def test_reparse_point(store, monkeypatch):
    original = Path.lstat

    def inspect(path):
        if path.name == "claim":
            return type("Info", (), {"st_mode": 0, "st_file_attributes": 1024})()
        return original(path)

    monkeypatch.setattr(Path, "lstat", inspect)
    with pytest.raises(StorageError, match="unsafe"):
        save(store)
