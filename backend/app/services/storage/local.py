"""Trusted local adapter. Call only after application authorization."""
import hashlib
import os
import stat
import subprocess
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import BinaryIO
from uuid import UUID, uuid4

from .base import Namespace, StorageError, Stored
from .validation import MAX_BYTES, validate


@contextmanager
def safe_io():
    try:
        yield
    except (OSError, subprocess.SubprocessError):
        raise StorageError("private_storage_unavailable") from None


def check_path(path: Path):
    for part in (*reversed(path.parents), path):
        try:
            info = part.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise StorageError("unsafe_storage_path")


def restrict(path: Path):
    if os.name == "nt":
        # Apply only to the adapter's own dedicated directory, before creating objects.
        sid = subprocess.check_output(["whoami.exe", "/user", "/fo", "csv", "/nh"],
                                      stderr=subprocess.DEVNULL).split(b'"')[-2].decode("ascii")
        subprocess.run(["icacls.exe", str(path), "/inheritance:r", "/grant:r",
                        f"*{sid}:(OI)(CI)F"], check=True, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
    else:
        path.chmod(0o700)


class LocalStorage:
    def __init__(self, root: Path):
        if (not root.is_absolute() or root.name != "uploads" or ".." in root.parts
                or root.drive.startswith("\\\\") or any(
                    part.rstrip(" .").casefold() in {"static", "templates", "public", "samples"}
                    for part in root.parts)):
            raise StorageError("unsafe_storage_root")
        root = root/"claimassist-private"
        self.root = root
        with safe_io():
            check_path(root)
            if root.resolve() != root:
                raise StorageError("unsafe_storage_root")
            root.mkdir(mode=0o700, exist_ok=True, parents=True)
            if not root.is_dir():
                raise StorageError("unsafe_storage_root")
            restrict(root)
            for folder in (root/"validation", root/"claim", root/"policy"):
                check_path(folder)
                folder.mkdir(mode=0o700, exist_ok=True)

    def _path(self, namespace: Namespace, key: UUID) -> Path:
        if type(namespace) is not Namespace or type(key) is not UUID or key.version != 4:
            raise StorageError("invalid_object")
        path = self.root/namespace.value/key.hex
        check_path(path)
        return path

    def save(self, namespace: Namespace, stream: BinaryIO, filename: str, mime: str) -> Stored:
        with safe_io():
            key = uuid4()
            target = self._path(namespace, key)
            scratch = self.root/"validation"
            check_path(scratch)
            temp = NamedTemporaryFile(dir=scratch, delete=False)
            stage = Path(temp.name)
            try:
                with temp:
                    metadata = validate(stream, temp, filename, mime)
                check_path(stage)
                check_path(target)
                # Atomic create-only publication on the same private volume.
                os.link(stage, target)
                return Stored(namespace, key, metadata)
            finally:
                try:
                    stage.unlink(missing_ok=True)
                except OSError:
                    if target.exists() and stage.samefile(target):
                        target.unlink()
                    raise

    def _marker(self, obj: Stored) -> Path:
        self._path(obj.namespace, obj.key)
        path = self.root/"validation"/f"{obj.namespace.value}-{obj.key.hex}.pending"
        check_path(path)
        return path

    def pending(self, obj: Stored) -> None:
        """Private reconciliation marker, never a download authorization."""
        with safe_io():
            self._marker(obj).touch(mode=0o600, exist_ok=False)

    def resolved(self, obj: Stored) -> None:
        with safe_io():
            self._marker(obj).unlink(missing_ok=True)

    def read(self, obj: Stored) -> bytes:
        with safe_io():
            path = self._path(obj.namespace, obj.key)
            if not path.is_file() or path.stat().st_nlink != 1:
                raise StorageError("invalid_object")
            with path.open("rb") as stream:
                data = stream.read(MAX_BYTES+1)
            if (len(data) != obj.metadata.size_bytes or len(data) > MAX_BYTES
                    or hashlib.sha256(data).digest() != obj.metadata.sha256):
                raise StorageError("invalid_object")
            return data

    def discard_uncommitted(self, obj: Stored) -> None:
        """Only for a confirmed rollback of this service's own new object."""
        with safe_io():
            self.read(obj)
            self._path(obj.namespace, obj.key).unlink()
