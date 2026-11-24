"""Receipt storage, exclusive mutation lock, and recoverable file transactions."""
import json
import os
from pathlib import Path
from datetime import datetime, timezone
import uuid

from .common import Problem, SCHEMA, TOOLS, atomic, canonical, decoded, digest, encoded, guard, json_bytes, read


def require(condition):
    """Receipt validation must remain enabled under Python's optimized mode."""
    if not condition:
        raise ValueError("Invalid installation state")


def pid_alive(pid):
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.restype = wintypes.HANDLE
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            return ctypes.get_last_error() == 5  # Access denied is not proof of death.
        try:
            code = wintypes.DWORD()
            kernel.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
            if not kernel.GetExitCodeProcess(handle, ctypes.byref(code)):
                return True
            return code.value == 259
        finally:
            kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


class Lock:
    def __init__(self, folder, recover=False):
        self.folder = folder
        self.path = folder / "lock.json"
        self.recover = recover

    def __enter__(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        guard(self.path, [self.folder.absolute()])
        if os.name != "nt":
            os.chmod(self.folder, 0o700)
        for attempt in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                with os.fdopen(fd, "w") as output:
                    json.dump({"pid": os.getpid()}, output)
                return self
            except FileExistsError:
                try:
                    pid = json.loads(self.path.read_text())["pid"]
                    if not isinstance(pid, int) or pid < 1:
                        raise ValueError("Invalid PID")
                except (ValueError, KeyError, OSError):
                    raise Problem("Installation lock is unreadable. Review lock.json before removing it.", 4)
                if pid_alive(pid):
                    raise Problem("Another installer is running. No changes were made.", 4)
                if not self.recover:
                    raise Problem("A previous installer stopped unexpectedly. Run doctor --recover.", 4)
                if attempt == 0:
                    self.path.unlink()
        raise Problem("Could not acquire the installation lock.", 4)

    def __exit__(self, *_):
        self.path.unlink(missing_ok=True)


class Store:
    def __init__(self, home):
        self.root = Path(home).absolute() / ".delngator"
        self.receipt = self.root / "receipt.json"
        self.pending = self.root / "pending.json"

    def load(self):
        content = read(self.receipt)
        if content is None:
            if any(item["status"] == "committed" for item in self.history()):
                raise Problem("Receipt is missing but committed history exists. Review history, then use doctor --restore-receipt TRANSACTION.", 4)
            return {"schema": SCHEMA, "installations": {}, "resources": {}, "directories": []}
        try:
            state = json.loads(content)
            if state["schema"] != SCHEMA:
                raise Problem("Unsupported receipt schema. Use the matching/newer manager; no changes made.", 4)
            require(isinstance(state["installations"], dict))
            require(isinstance(state["resources"], dict))
            require(isinstance(state.get("directories", []), list))
            for identity, item in state["installations"].items():
                require(item["tool"] in TOOLS and Path(item["root"]).is_absolute())
                require(identity == item["tool"] + ":" + canonical(item["root"]))
                require(item["activation"] in ("explicit", "automatic"))
                from .models import validate_policy
                validate_policy(item["model_policy"])
            for item in state["resources"].values():
                require(item["kind"] in ("file", "block"))
                require(isinstance(item["owners"], list))
                require(Path(item["path"]).is_absolute())
                require(item["owners"] and all(owner in state["installations"] for owner in item["owners"]))
                require(digest(decoded(item["installed"])) == item["hash"])
                decoded(item["original"])
            return state
        except (ValueError, TypeError, KeyError, AssertionError):
            raise Problem("Installation receipt is corrupt. Run doctor and inspect history; nothing was removed.", 4)

    def ensure_ready(self):
        if self.pending.exists():
            raise Problem("An unfinished transaction needs recovery. Run doctor --recover first.", 4)

    def transact(self, changes, state, roots, action, *, fault=None, directory_roots=()):
        self.ensure_ready()
        roots = [Path(p).absolute() for p in roots]
        changes = [dict(change) for change in changes]
        # Track only directories we create; never recursively remove a tool directory.
        directories = set(state.get("directories", []))
        for change in changes:
            path = Path(change["path"])
            guard(path, roots)
            if read(path) != change["before"]:
                raise Problem(f"File changed since inspection: {path}", 2)
            if change["after"] is not None:
                for parent in path.parents:
                    if parent.exists():
                        break
                    if any(parent.is_relative_to(Path(root)) for root in directory_roots):
                        directories.add(str(parent))
        state["directories"] = sorted(directories)
        receipt_before = read(self.receipt)
        changes.append({"path": str(self.receipt), "before": receipt_before,
                        "after": json_bytes(state)})
        identifier = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:10]
        journal = {"schema": SCHEMA, "id": identifier, "action": action,
                   "roots": [str(p) for p in roots],
                   "changes": [{"path": c["path"], "before": encoded(c["before"]),
                                "after": encoded(c["after"])} for c in changes],
                   "directories": sorted(directories)}
        atomic(self.pending, json_bytes(journal))
        try:
            for index, change in enumerate(changes):
                guard(Path(change["path"]), roots)
                if read(change["path"]) != change["before"]:
                    raise Problem(f"File changed during transaction: {change['path']}", 2)
                atomic(change["path"], change["after"])
                if fault:
                    fault(index)
            for change in changes:
                if read(change["path"]) != change["after"]:
                    raise Problem(f"Verification failed: {change['path']}", 4)
            journal["status"] = "committed"
            atomic(self.root / "history" / (identifier + ".json"), json_bytes(journal))
            self.pending.unlink()
            self.prune_directories(directories, roots)
            return identifier
        except Exception:
            try:
                self.recover()
            except Exception:
                raise Problem("Transaction failed and rollback needs review. Run doctor --recover.", 4)
            raise

    def recover(self):
        content = read(self.pending)
        if content is None:
            return {"status": "no_pending_transaction"}
        try:
            journal = json.loads(content)
            require(journal["schema"] == SCHEMA)
            roots = [Path(p).absolute() for p in journal["roots"]]
            require(self.root.absolute() in roots)
            # A commit can finish just before the pending file is removed.
            history = self.root / "history" / (journal["id"] + ".json")
            if history.exists() and json.loads(history.read_bytes()).get("status") == "committed":
                self.pending.unlink()
                return {"status": "committed_transaction_finalized", "transaction": journal["id"]}
            for change in journal["changes"]:
                guard(Path(change["path"]), roots)
                current = read(change["path"])
                if current not in (decoded(change["before"]), decoded(change["after"])):
                    raise Problem(f"Recovery conflict; preserve and review {change['path']}", 2)
            for change in reversed(journal["changes"]):
                if read(change["path"]) == decoded(change["after"]):
                    atomic(change["path"], decoded(change["before"]))
            journal["status"] = "recovered"
            atomic(history, json_bytes(journal))
            self.pending.unlink()
            self.prune_directories(journal.get("directories", []), roots)
            return {"status": "recovered", "transaction": journal["id"]}
        except (ValueError, TypeError, KeyError, AssertionError):
            raise Problem("Recovery journal is invalid; preserve it and inspect backups before proceeding.", 4)

    @staticmethod
    def prune_directories(directories, roots):
        for directory in sorted(directories, key=lambda p: len(Path(p).parts), reverse=True):
            path = Path(directory)
            if not path.exists() or not any((path / ".delngator-path-check").is_relative_to(root) for root in roots):
                continue
            try:
                guard(path / ".delngator-path-check", roots)
                path.rmdir()  # Empty directories only; never recursive.
            except (OSError, Problem):
                pass

    def history(self):
        items = []
        for path in sorted((self.root / "history").glob("*.json")):
            try:
                data = json.loads(path.read_bytes())
                items.append({k: data.get(k) for k in ("id", "action", "status")})
            except (ValueError, OSError):
                items.append({"id": path.stem, "status": "unreadable"})
        return items

    def rollback(self, identifier, *, dry_run=False):
        if not identifier or any(c not in "0123456789Tabcdef-" for c in identifier):
            raise Problem("Invalid transaction identifier.")
        path = self.root / "history" / (identifier + ".json")
        if not path.is_file():
            raise Problem("Transaction not found.")
        journal = json.loads(path.read_bytes())
        if journal.get("schema") != SCHEMA or journal.get("status") != "committed":
            raise Problem("Only a committed transaction of this schema can be rolled back.", 4)
        changes = []
        state = None
        roots = [Path(p) for p in journal["roots"]]
        for item in journal["changes"]:
            target = Path(item["path"])
            guard(target, roots)
            if read(target) != decoded(item["after"]):
                raise Problem(f"Rollback conflict or later transaction: {target}", 2)
            if target == self.receipt:
                state = (json.loads(decoded(item["before"])) if item["before"] else
                         {"schema": SCHEMA, "installations": {}, "resources": {}, "directories": []})
            else:
                changes.append({"path": str(target), "before": decoded(item["after"]),
                                "after": decoded(item["before"])})
        if state is None:
            raise Problem("Transaction has no receipt snapshot.", 4)
        if dry_run:
            return {"status": "dry_run", "files": [c["path"] for c in changes]}
        identifier = self.transact(changes, state, roots, "rollback " + identifier)
        return {"status": "rolled_back", "transaction": identifier}

    def restore_receipt(self, identifier, *, dry_run=False):
        self.ensure_ready()
        if not identifier or any(c not in "0123456789Tabcdef-" for c in identifier):
            raise Problem("Invalid transaction identifier.")
        path = self.root / "history" / (identifier + ".json")
        try:
            journal = json.loads(path.read_bytes())
            if journal.get("schema") != SCHEMA or journal.get("status") != "committed":
                raise Problem("Select a committed transaction matching this receipt schema.", 4)
            snapshot = next(change for change in journal["changes"] if Path(change["path"]) == self.receipt)
            state = json.loads(decoded(snapshot["after"]))
            if state["schema"] != SCHEMA:
                raise Problem("Receipt snapshot has an unsupported schema.", 4)
            roots = [Path(root).absolute() for root in journal["roots"]]
            if self.root.absolute() not in roots:
                raise Problem("Receipt snapshot does not belong to this installation home.", 4)
            for resource in state["resources"].values():
                guard(Path(resource["path"]), roots)
            if dry_run:
                return {"status": "dry_run", "source_transaction": identifier, "installations": list(state["installations"])}
            transaction = self.transact([], state, roots, "restore receipt " + identifier)
            return {"status": "receipt_restored", "transaction": transaction,
                    "note": "Run status to review drift before updating or uninstalling."}
        except (OSError, ValueError, KeyError, StopIteration, TypeError):
            raise Problem("No usable receipt snapshot was found in that transaction.", 4)
