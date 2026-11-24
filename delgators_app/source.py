"""Versioned source snapshots and a portable, self-contained recovery zipapp."""
import io
import json
from pathlib import Path
import subprocess
import sys
import zipfile

from .common import digest


class Source:
    def __init__(self, root=None):
        self.root = Path(root or Path(__file__).resolve().parents[1])
        self.files = {}
        if root is None and zipfile.is_zipfile(sys.argv[0]):
            with zipfile.ZipFile(sys.argv[0]) as archive:
                for name in archive.namelist():
                    if name.startswith("payload/") and not name.endswith("/"):
                        self.files[name[8:]] = archive.read(name)
                self.version = json.loads(archive.read("build.json"))
                self.code = {name: archive.read(name) for name in archive.namelist()
                             if name.startswith("delgators_app/") and name.endswith(".py")}
            return
        for relative in ("skills", "adapters"):
            for path in sorted((self.root / relative).rglob("*")):
                if path.is_file():
                    self.files[path.relative_to(self.root).as_posix()] = path.read_bytes()
        for relative in ("global-rules.md", "VERSION", "delgators.py", "delgators", "delgators.cmd"):
            self.files[relative] = (self.root / relative).read_bytes()
        self.code = {p.relative_to(self.root).as_posix(): p.read_bytes()
                     for p in sorted((self.root / "delgators_app").glob("*.py"))}
        payload_hash = digest(b"".join(name.encode() + b"\0" + content + b"\0"
                                      for name, content in sorted({**self.files, **self.code}.items())))
        try:
            toplevel = subprocess.check_output(["git", "rev-parse", "--show-toplevel"], cwd=self.root,
                                               stderr=subprocess.DEVNULL, text=True).strip()
            if Path(toplevel).resolve() != self.root.resolve():
                raise OSError("Source is not the root of its own Git checkout")
            commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=self.root,
                                             stderr=subprocess.DEVNULL, text=True).strip()
            dirty = bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=self.root,
                                                stderr=subprocess.DEVNULL, text=True).strip())
        except (OSError, subprocess.CalledProcessError):
            commit, dirty = None, True
        self.version = {"release": self.files["VERSION"].decode().strip(), "commit": commit,
                        "dirty": dirty, "content_hash": payload_hash}

    def bundle(self):
        output = io.BytesIO()
        entries = {**self.code, **{"payload/" + k: v for k, v in self.files.items()},
                   "build.json": json.dumps(self.version, sort_keys=True).encode(),
                   "__main__.py": b"from delgators_app.cli import main\nmain()\n"}
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, content in sorted(entries.items()):
                info = zipfile.ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                archive.writestr(info, content)
        return output.getvalue()
