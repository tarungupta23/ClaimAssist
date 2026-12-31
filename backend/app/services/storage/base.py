from dataclasses import dataclass
from enum import Enum
from typing import BinaryIO, Protocol
from uuid import UUID


class Namespace(Enum):
    POLICY = "policy"
    CLAIM = "claim"


class StorageError(Exception):
    """Safe message for an unavailable private object."""


class InvalidPDF(ValueError):
    """Only fixed reason codes may leave validation."""


@dataclass(frozen=True, slots=True)
class Metadata:
    size_bytes: int
    sha256: bytes
    pages: int


@dataclass(frozen=True, slots=True)
class Stored:
    namespace: Namespace
    key: UUID
    metadata: Metadata


class Storage(Protocol):
    def save(self, namespace: Namespace, stream: BinaryIO, filename: str, mime: str) -> Stored: ...
    def pending(self, obj: Stored) -> None: ...
    def resolved(self, obj: Stored) -> None: ...
    def read(self, obj: Stored) -> bytes: ...
    def discard_uncommitted(self, obj: Stored) -> None: ...
