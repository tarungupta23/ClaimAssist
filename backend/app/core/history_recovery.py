"""Read-only file checks and isolated restore for the development history step."""
import hashlib
import os
import re
import subprocess
from pathlib import Path
from tempfile import mkdtemp

from app.core.migration_target import TargetError
from app.services.storage.local import check_path, restrict
from app.services.storage.validation import MAX_BYTES


def manifest(root: Path):
    check_path(root)
    if set(p.name for p in root.iterdir()) != {"policy", "claim", "validation"}:
        raise TargetError("Unexpected private storage layout.")
    result = {}
    for folder, count in (("policy", 1), ("claim", 9), ("validation", 0)):
        directory = root / folder
        check_path(directory)
        files = list(directory.iterdir())
        if len(files) != count:
            raise TargetError("Unexpected inventory or pending recovery.")
        for path in files:
            check_path(path)
            info = path.stat()
            if (not re.fullmatch("[0-9a-f]{32}", path.name) or not path.is_file()
                    or info.st_nlink != 1 or not 0 < info.st_size <= MAX_BYTES):
                raise TargetError("Unsafe storage entry.")
            result[path.relative_to(root)] = (info.st_size, hashlib.sha256(path.read_bytes()).digest())
    return result


def private_acl(root: Path):
    # Check each child independently in case inheritance was disabled.
    check_path(root)
    script = r"""
$ErrorActionPreference = 'Stop'
$me = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$items = @(Get-Item -LiteralPath $env:CHECK_ROOT) + @(Get-ChildItem -LiteralPath $env:CHECK_ROOT -Force -Recurse)
foreach ($item in $items) {
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {exit 1}
    $acl = $item.GetAccessControl()
    if ($acl.GetOwner([Security.Principal.SecurityIdentifier]).Value -notin @($me,'S-1-5-18','S-1-5-32-544')) {exit 1}
    foreach ($rule in $acl.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier])) {
        if ($rule.AccessControlType -eq 'Allow' -and
            $rule.IdentityReference.Value -notin @($me,'S-1-5-18','S-1-5-32-544')) {exit 1}
    }
}
"""
    if subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                      env={**os.environ, "CHECK_ROOT": str(root)}, timeout=20,
                      capture_output=True).returncode:
        raise TargetError("Private access verification failed.")


def restore_test(original: Path, backup: Path):
    expected = manifest(original)
    if manifest(backup) != expected:
        raise TargetError("Backup differs.")
    # Create a new sibling, never inside either input tree.
    root = Path(mkdtemp(dir=backup.parent, prefix="restore-"))
    if root.parent != backup.parent:
        raise TargetError("Unexpected restore directory.")
    def verify():
        restrict(root)
        private_acl(root)
        for name in ("policy", "claim", "validation"):
            (root / name).mkdir()
        for relative in expected:
            with (root / relative).open("xb") as out:
                out.write((backup / relative).read_bytes())
        private_acl(root)
        if manifest(root) != expected or manifest(original) != expected or manifest(backup) != expected:
            raise TargetError("Restore verification failed.")
    verify()
    for relative in expected:
        (root / relative).unlink()
    for name in ("policy", "claim", "validation"):
        (root / name).rmdir()
    root.rmdir()
    if root.exists():
        raise TargetError("Check temporary restore cleanup.")
