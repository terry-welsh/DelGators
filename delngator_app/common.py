"""Small shared primitives; no configuration or network work at import time."""
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

SCHEMA = 1
TOOLS = ("codex", "cursor", "claude", "copilot")
BEGIN = "<!-- DelnGator begin -->"
END = "<!-- DelnGator end -->"


class Problem(Exception):
    def __init__(self, message, code=1, details=None):
        super().__init__(message)
        self.code = code
        self.details = details or {}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(path):
    return os.path.normcase(str(Path(path).resolve()))


def encoded(data):
    return None if data is None else base64.b64encode(data).decode("ascii")


def decoded(data):
    return None if data is None else base64.b64decode(data, validate=True)


def read(path):
    path = Path(path)
    if path.is_symlink():
        raise Problem(f"Refusing a symlink destination: {path}", 2)
    if path.exists() and not path.is_file():
        raise Problem(f"Expected a regular file: {path}", 2)
    return path.read_bytes() if path.exists() else None


def atomic(path, data):
    path = Path(path)
    # This also protects state/history files, not just deployed resources.
    guard(path.absolute(), [path.parent.absolute()])
    path.parent.mkdir(parents=True, exist_ok=True)
    if data is None:
        path.unlink(missing_ok=True)
        return
    fd, tmp = tempfile.mkstemp(prefix=".delngator-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        # Keep existing access bits (particularly shared instruction files).
        if path.exists():
            os.chmod(tmp, path.stat().st_mode & 0o777)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def json_bytes(value):
    return (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def run(command, *, cwd=None, timeout=15, env=None):
    """Never interpolate a shell command or log credentials/environment values."""
    try:
        result = subprocess.run(command, cwd=cwd, capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=timeout,
                                env=env)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Problem(f"Native CLI could not complete {Path(command[0]).name}: {error}", 3)
    if result.returncode:
        # CLI stderr can contain tokens, URLs, or private configuration. Do not echo it.
        raise Problem(f"{Path(command[0]).name} exited with status {result.returncode}; "
                      "check its native login/model picker.", 3)
    return result.stdout.strip()


def guard(path, roots):
    """Reject escaping paths and symlink/reparse parents before filesystem changes."""
    path = Path(path).absolute()
    if not any(path != root and path.is_relative_to(root) for root in roots):
        raise Problem(f"Destination is outside the recorded installation roots: {path}", 2)
    for parent in (path, *path.parents):
        if parent.is_symlink() or (hasattr(parent, "is_junction") and parent.is_junction()):
            raise Problem(f"Refusing symlink/junction path: {parent}", 2)
        # Python 3.11 on Windows does not have Path.is_junction().
        if os.name == "nt" and parent.exists():
            import stat
            if getattr(parent.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise Problem(f"Refusing reparse-point path: {parent}", 2)
