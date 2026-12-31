"""Validate original bytes. The parser runs in a bounded child process."""
import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import BinaryIO

from .base import InvalidPDF, Metadata

MAX_BYTES = 5_000_000
MAX_PAGES = 32
MAX_TEXT = 200_000
TIMEOUT = 10


def bounded(stream: BinaryIO, output: BinaryIO) -> tuple[int, bytes]:
    size = 0
    digest = hashlib.sha256()
    while True:
        data = stream.read(min(65536, MAX_BYTES+1-size))
        if not isinstance(data, bytes):
            raise InvalidPDF("invalid_stream")
        if not data:
            break
        size += len(data)
        if size > MAX_BYTES:
            raise InvalidPDF("file_too_large")
        digest.update(data)
        if output.write(data) != len(data):
            raise OSError
    if not size:
        raise InvalidPDF("empty_file")
    return size, digest.digest()


def validate(stream: BinaryIO, temp: BinaryIO, filename: str, mime: str) -> Metadata:
    if not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_ -]{0,119}\.pdf", filename, re.I | re.ASCII):
        raise InvalidPDF("invalid_filename")
    if mime.lower() != "application/pdf":
        raise InvalidPDF("unsupported_type")
    size, digest = bounded(stream, temp)
    temp.seek(0)
    raw = temp.read(MAX_BYTES+1)
    if not raw.startswith(b"%PDF-") or not raw.rstrip().endswith(b"%%EOF"):
        raise InvalidPDF("invalid_pdf")
    try:
        child = subprocess.run(
            [sys.executable, "-I", str(Path(__file__).with_name("_parser.py")),
             str(MAX_PAGES), str(MAX_TEXT)], input=raw,
            env={k: os.environ[k] for k in ("SYSTEMROOT", "TEMP", "TMP") if k in os.environ},
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=TIMEOUT, check=False,
        )
    except subprocess.TimeoutExpired:
        raise InvalidPDF("processing_limit") from None
    if child.returncode == 2:
        raise InvalidPDF("text_readable_pdf_required")
    if child.returncode == 3:
        raise InvalidPDF("encrypted_pdf")
    if child.returncode == 4:
        raise InvalidPDF("processing_limit")
    if child.returncode or not child.stdout.isdigit() or not 1 <= int(child.stdout) <= MAX_PAGES:
        raise InvalidPDF("invalid_pdf")
    return Metadata(size, digest, int(child.stdout))
