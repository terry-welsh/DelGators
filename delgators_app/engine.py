"""Declarative reconciliation of desired resources against recorded ownership."""
import copy
import json
from pathlib import Path

from .adapters import block, inventory_legacy, legacy_known, make_manifest
from .common import (Problem, SCHEMA, canonical, decoded, digest, encoded, guard,
                     read)
from .models import DEFAULT_POLICY, validate_policy
from .storage import Store


class Engine:
    def __init__(self, home, source):
        self.home = Path(home).absolute()
        self.source = source
        self.store = Store(self.home)

    def install(self, targets, roots, activations, *, dry_run=False,
                replace=(), adopt_legacy=False, policy=None, fault=None, catalogs=None):
        self.store.ensure_ready()
        previous = self.store.load()
        state = copy.deepcopy(previous)
        allowed = {self.store.root.absolute(), (self.home / ".agents").absolute()}
        allowed.update(Path(item["root"]).absolute() for item in previous["installations"].values())
        allowed.update(Path(root).absolute() for root in roots.values())
        replacements = {canonical(path) for path in replace}
        desired = {}
        selected_ids = set()
        obsolete = set()
        for tool in targets:
            root = Path(roots[tool]).absolute()
            identity = tool + ":" + canonical(root)
            selected_ids.add(identity)
            state["installations"][identity] = {"tool": tool, "root": str(root),
                "activation": activations[tool], "version": self.source.version,
                "model_policy": validate_policy(policy or previous["installations"].get(identity, {}).get("model_policy")
                                                or DEFAULT_POLICY)}
            for item in make_manifest(tool, root, self.home, self.source, activations[tool],
                                      catalog=(catalogs or {}).get(tool),
                                      policy=state["installations"][identity]["model_policy"]):
                key = item["kind"] + ":" + canonical(item["path"])
                if key in desired and desired[key]["content"] != item["content"]:
                    raise Problem("Selected targets disagree about a shared resource; review their activation settings.", 2)
                desired.setdefault(key, {**item, "owners": []})["owners"].append(identity)
        if adopt_legacy:
            self._adopt(state, roots, targets, replacements)
        # Unregister only selected owners. Resources still used by another target survive.
        for key, resource in state["resources"].items():
            resource["owners"] = [owner for owner in resource["owners"] if owner not in selected_ids]
            if key not in desired and not resource["owners"]:
                obsolete.add(key)
        changes, conflicts = [], []
        for key, item in desired.items():
            path = Path(item["path"])
            guard(path, list(allowed))
            current = read(path)
            old = previous["resources"].get(key)
            if not old and key in state["resources"]:
                old = copy.deepcopy(state["resources"][key])
            resource = copy.deepcopy(old) if old else {"kind": item["kind"], "path": str(path),
                                                       "original": None, "created_file": current is None}
            try:
                if item["kind"] == "file":
                    if old:
                        if current is not None and current != decoded(old["installed"]) and canonical(path) not in replacements:
                            raise Problem("Owned file was edited.", 2)
                    elif current is not None:
                        known = legacy_known(current, path, self.source)
                        if not (item.get("opencode_settings") or (known and adopt_legacy) or canonical(path) in replacements):
                            raise Problem("Existing file needs ownership review; use --adopt-legacy for recognized content or --replace PATH.", 2)
                        resource["original"] = None if known and adopt_legacy else encoded(current)
                    after = item["content"]
                else:
                    found = block(current)
                    expected = decoded(old["installed"]) if old else None
                    if old and found is not None and found != expected and canonical(path) not in replacements:
                        raise Problem("Managed instruction block was edited.", 2)
                    if not old and found:
                        known = legacy_known(found, path, self.source)
                        if not ((known and adopt_legacy) or canonical(path) in replacements):
                            raise Problem("Existing instruction block needs ownership review.", 2)
                        resource["original"] = None if known and adopt_legacy else encoded(found)
                    after, segment = self._insert_block(current, found, item["content"], old)
                    resource["segment"] = encoded(segment)
                    # Use the file's actual newline style for drift comparisons.
                    item["content"] = block(after)
                resource.update(installed=encoded(item["content"]), hash=digest(item["content"]),
                                owners=sorted(set(state["resources"].get(key, {}).get("owners", []) + item["owners"])))
                state["resources"][key] = resource
                if current != after:
                    changes.append({"path": str(path), "before": current, "after": after})
            except Problem as problem:
                if problem.code != 2:
                    raise
                conflicts.append({"path": str(path), "reason": str(problem)})
        for key in sorted(obsolete):
            resource = state["resources"][key]
            try:
                change = self._remove_resource(resource, replacements)
                if change:
                    changes.append(change)
                del state["resources"][key]
            except Problem as problem:
                conflicts.append({"path": resource["path"], "reason": str(problem)})
        if conflicts:
            raise Problem("Review conflicts before changing any selected installation. --replace PATH explicitly backs up and replaces/removes that resource.",
                          2, {"conflicts": conflicts})
        self._validate_resources(desired.values())
        # Upgrade manager and assets along with the resource transaction. Its content
        # is deterministic, and uninstall never needs the checkout afterwards.
        manager = self.store.root / "manager.pyz"
        current_manager, desired_manager = read(manager), self.source.bundle()
        if current_manager != desired_manager:
            changes.append({"path": str(manager), "before": current_manager, "after": desired_manager})
        unchanged = (not changes and state == previous)
        report = {"status": "unchanged" if unchanged else ("dry_run" if dry_run else "installed"),
                  "targets": targets, "version": self.source.version,
                  "changes": [{"path": c["path"], "action": "remove" if c["after"] is None else
                               ("create" if c["before"] is None else "replace")} for c in changes],
                  "verification": "files_validated; native loading and live behavior unverified",
                  "manager": str(manager),
                  "next": "Start a fresh native CLI session and ask it to identify DelGators and both roles."}
        if dry_run or unchanged:
            return report
        report["transaction"] = self.store.transact(changes, state, list(allowed), "install/update",
                                                    fault=fault, directory_roots=list(allowed))
        return report

    @staticmethod
    def _insert_block(current, found, desired, old):
        current = current or b""
        newline = b"\r\n" if b"\r\n" in current else b"\n"
        desired = desired.replace(b"\r\n", b"\n").replace(b"\n", newline)
        if found:
            # block() re-encodes UTF-8 without touching the rest of the file/BOM.
            after = current.replace(found, desired, 1)
            old_segment = decoded(old.get("segment")) if old else None
            segment = old_segment.replace(found, desired, 1) if old_segment and found in old_segment else desired
            return after, segment
        prefix = b"" if not current else (newline if current.endswith(newline) else newline * 2)
        segment = prefix + desired + newline
        return current + segment, segment

    def _remove_resource(self, resource, replacements):
        path = Path(resource["path"])
        current = read(path)
        original = decoded(resource["original"])
        installed = decoded(resource["installed"])
        if resource["kind"] == "file":
            if current is not None and current != installed and canonical(path) not in replacements:
                raise Problem("Owned file was edited; uninstall is paused for review.", 2)
            after = original
        else:
            found = block(current)
            if found and found != installed and canonical(path) not in replacements:
                raise Problem("Managed instruction block was edited; uninstall is paused for review.", 2)
            if not found:
                return None
            segment = decoded(resource.get("segment"))
            if original is not None:
                after = current.replace(found, original, 1)
            elif segment and segment in current:
                after = current.replace(segment, b"", 1)
            else:
                after = current.replace(found, b"", 1)
            if resource.get("created_file") and not after:
                after = None
        return None if current == after else {"path": str(path), "before": current, "after": after}

    def _adopt(self, state, roots, targets, replacements):
        """Register only reviewed known artifacts; collect stale legacy files too."""
        for candidate in inventory_legacy(roots, self.home, self.source):
            path = Path(candidate["path"])
            eligible = [tool for tool in targets if path.is_relative_to(Path(roots[tool]))]
            if path.is_relative_to(self.home / ".agents") and "codex" in targets:
                eligible.append("codex")
            if not eligible:
                continue
            tool = max(eligible, key=lambda t: len(str(roots[t])))
            key = candidate["kind"] + ":" + canonical(path)
            if key in state["resources"]:
                continue
            if not candidate["recognized"] and canonical(path) not in replacements:
                raise Problem("Unrecognized legacy artifact requires ownership review; no changes made.", 2,
                              {"conflicts": [candidate]})
            identity = tool + ":" + canonical(roots[tool])
            state["installations"].setdefault(identity, {"tool": tool, "root": str(roots[tool]),
                "activation": "explicit", "version": {"release": "legacy"},
                "model_policy": copy.deepcopy(DEFAULT_POLICY)})
            content = read(path)
            if candidate["kind"] == "block":
                content = block(content)
            state["resources"][key] = {"kind": candidate["kind"], "path": str(path),
                "owners": [identity], "installed": encoded(content), "original": None,
                "created_file": False, "hash": digest(content)}

    @staticmethod
    def _validate_resources(resources):
        import tomllib
        for resource in resources:
            path, data = Path(resource["path"]), resource["content"]
            if path.suffix == ".toml":
                parsed = tomllib.loads(data.decode("utf-8"))
                if not all(isinstance(parsed.get(k), str) and parsed[k] for k in
                           ("name", "description", "developer_instructions")):
                    raise Problem(f"Invalid Codex role definition: {path}")
                if "model" in parsed:
                    raise Problem("Portable role definitions must not pin a model; use runtime dispatch/policy.")
            elif resource.get("opencode_settings"):
                from .opencode_config import parse_config
                parse_config(data)
            elif path.suffix == ".json":
                json.loads(data)
            elif path.name == "SKILL.md" or (path.parent.name == "agents" and path.suffix == ".md"):
                text = data.decode("utf-8")
                if not text.startswith("---") or len(text.split("---", 2)) < 3:
                    raise Problem(f"Missing role/skill frontmatter: {path}")
                header = text.split("---", 2)[1]
                if "description:" not in header or (path.name == "SKILL.md" and "name:" not in header):
                    raise Problem(f"Incomplete role/skill frontmatter: {path}")
                model_lines = [line for line in header.splitlines() if line.startswith("model:")]
                if model_lines and (not resource.get("configured_model") or
                                    model_lines != ["model: " + json.dumps(resource["configured_model"])]):
                    raise Problem("Portable roles must not pin a model; use runtime dispatch/policy.")

    def uninstall(self, targets=None, *, dry_run=False, replace=(), identities=None, fault=None,
                  legacy_roots=None, adopt_legacy=False):
        self.store.ensure_ready()
        state = self.store.load()
        if legacy_roots:
            if adopt_legacy:
                self._adopt(state, legacy_roots, targets or list(legacy_roots), {canonical(p) for p in replace})
            elif not state["installations"]:
                legacy = inventory_legacy(legacy_roots, self.home, self.source)
                if legacy:
                    raise Problem("Unmanaged artifacts found. Review inspect, then use --adopt-legacy to remove recognized artifacts.",
                                  2, {"unmanaged_artifacts": legacy})
        selected = {identity for identity, install in state["installations"].items()
                    if (not targets or install["tool"] in targets) and (not identities or identity in identities)}
        if not selected:
            return {"status": "not_installed", "history_retained": True}
        roots = {self.store.root.absolute(), (self.home / ".agents").absolute()}
        roots.update(Path(item["root"]).absolute() for item in state["installations"].values())
        replacements = {canonical(p) for p in replace}
        changes, conflicts = [], []
        for key, resource in list(state["resources"].items()):
            if not selected.intersection(resource["owners"]):
                continue
            resource["owners"] = [owner for owner in resource["owners"] if owner not in selected]
            if resource["owners"]:
                continue
            guard(Path(resource["path"]), list(roots))
            try:
                change = self._remove_resource(resource, replacements)
                if change:
                    changes.append(change)
                del state["resources"][key]
            except Problem as problem:
                conflicts.append({"path": resource["path"], "reason": str(problem)})
        if conflicts:
            raise Problem("Uninstall is paused for review. Nothing was removed. Use --replace PATH only after reviewing that conflict.",
                          2, {"conflicts": conflicts})
        for identity in selected:
            del state["installations"][identity]
        report = {"status": "dry_run" if dry_run else "uninstalled", "installations": sorted(selected),
                  "changes": [{"path": c["path"], "action": "restore" if c["after"] else "remove"} for c in changes],
                  "history_retained": True, "recovery_manager": str(self.store.root / "manager.pyz")}
        recorded_paths = {canonical(c["path"]) for c in changes}
        tracked_paths = {canonical(r["path"]) for r in state["resources"].values()}
        scan_roots = {tool: self.home / {"codex": ".codex", "claude": ".claude", "cursor": ".cursor", "copilot": ".config/opencode"}[tool]
                      for tool in ("codex", "claude", "cursor", "copilot")}
        for install in self.store.load()["installations"].values():
            scan_roots[install["tool"]] = Path(install["root"])
        report["retained_unmanaged_artifacts"] = [c["path"] for c in inventory_legacy(scan_roots, self.home, self.source)
            if canonical(c["path"]) not in recorded_paths | tracked_paths]
        if not dry_run:
            report["transaction"] = self.store.transact(changes, state, list(roots), "uninstall", fault=fault)
        return report

    def status(self):
        state = self.store.load()
        checks = []
        roots = [self.store.root.absolute(), (self.home / ".agents").absolute()]
        roots += [Path(i["root"]).absolute() for i in state["installations"].values()]
        for resource in state["resources"].values():
            try:
                path = Path(resource["path"])
                guard(path, roots)
                current = read(path)
                current = block(current) if resource["kind"] == "block" else current
                result = "ok" if current == decoded(resource["installed"]) else ("missing" if current is None else "edited")
            except (Problem, UnicodeError) as problem:
                result = "conflict: " + str(problem)
            checks.append({"path": resource["path"], "status": result})
        return {"status": "recovery_required" if self.store.pending.exists() else
                ("drift" if any(c["status"] != "ok" for c in checks) else
                 ("installed" if state["installations"] else "not_installed")),
                "installations": state["installations"], "resources": checks,
                "native_loading": "unverified", "live_behavior": "unverified",
                "history_entries": len(self.store.history())}

    def purge(self, *, dry_run=False):
        self.store.ensure_ready()
        state = self.store.load()
        if state["installations"] or state["resources"]:
            raise Problem("Uninstall every recorded target before purging recovery history.", 2)
        # Flat, explicitly verified file list. Never recursively delete an inferred path.
        paths = list((self.store.root / "history").glob("*.json"))
        paths += [self.store.receipt, self.store.root / "manager.pyz"]
        for path in paths:
            guard(path, [self.store.root.absolute()])
        if not dry_run:
            for path in paths:
                path.unlink(missing_ok=True)
            for folder in (self.store.root / "history",):
                try:
                    folder.rmdir()
                except OSError:
                    pass
        return {"status": "dry_run" if dry_run else "history_purged",
                "files": [str(p) for p in paths], "note": "Unknown files and the active lock directory are preserved."}
