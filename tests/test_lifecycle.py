import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import shutil

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from delngator_app.adapters import roots_for
from delngator_app.common import Problem, canonical, read
from delngator_app.engine import Engine
from delngator_app.source import Source
from delngator_app.storage import Lock

ROOT = Path(__file__).resolve().parents[1]


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="delngator & test ü ")
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.bin = self.home / "bin"
        self.bin.mkdir()
        for command, brand in (("codex", "codex-cli 0.172.0"), ("claude", "Claude Code 2.1.128"),
                               ("agent", "Cursor Agent 2026.11 --plugin-dir models"), ("opencode", "opencode 2.0.0")):
            path = self.bin / (command + (".cmd" if os.name == "nt" else ""))
            path.write_text("@echo off\n" + f"echo {brand}\n" if os.name == "nt" else
                            "#!/bin/sh\n" + f"printf '%s\\n' '{brand}'\n")
            path.chmod(0o755)
        self.catalog = self.home / "picker.json"
        self.catalog.write_text(json.dumps({"catalogs": {
            tool: {"tool": tool, "provider": "github-copilot" if tool == "copilot" else "native",
                   "models": ["github-copilot/gpt-6.1-sol", "github-copilot/gpt-6.1-luna"] if tool == "copilot" else
                   ["gpt-6-sol", "gpt-6.1-sol", "gpt-6-luna", "gpt-6.1-luna", "gpt-6-astra"]}
            for tool in ("codex", "cursor", "claude", "copilot")}}))
        self.env = {"PATH": str(self.bin) + os.pathsep + os.environ.get("PATH", "")}

    def cli(self, *args, code=0, entry=None, env=None):
        process = subprocess.run(
            [sys.executable, str(entry or ROOT / "delngator.py"),
             "--home", str(self.home), "--json", *args],
            capture_output=True, text=True, encoding="utf-8",
            env={**os.environ, **self.env, **(env or {})},
        )
        self.assertEqual(process.returncode, code, process.stdout + process.stderr)
        return json.loads(process.stdout) if process.stdout.strip() else {}

    def install(self, *extra):
        return self.cli("install", "--targets", "codex", "--activation", "codex=explicit",
                        "--non-interactive", "--catalog-file", str(self.catalog), "--confirm-policy", *extra)

    def test_install_creates_skill_and_preserves_instructions(self):
        instructions = self.home / ".codex" / "AGENTS.md"
        instructions.parent.mkdir()
        instructions.write_bytes(b"My existing instructions.\r\n")
        self.install()
        self.assertTrue((self.home / ".agents/skills/delngator/SKILL.md").is_file(),
                        "Installation must deploy the DelnGator skill")
        self.assertTrue(instructions.read_bytes().startswith(b"My existing instructions.\r\n"))

    def test_repeat_install_is_idempotent_and_dry_run_creates_nothing(self):
        self.install("--dry-run")
        self.assertFalse((self.home / ".delngator").exists())
        self.assertFalse((self.home / ".agents").exists())
        self.install()
        before = (self.home / ".delngator/receipt.json").read_bytes()
        self.assertEqual(self.install()["status"], "unchanged")
        self.assertEqual(before, (self.home / ".delngator/receipt.json").read_bytes())

    def test_uninstall_preserves_later_unrelated_instructions(self):
        instructions = self.home / ".codex/AGENTS.md"
        instructions.parent.mkdir()
        baseline = b"Existing instructions.\r\n"
        instructions.write_bytes(baseline)
        self.install()
        instructions.write_bytes(instructions.read_bytes() + b"\r\nAdded later.\r\n")
        self.cli("uninstall", "--all")
        self.assertEqual(instructions.read_bytes(), baseline + b"\r\nAdded later.\r\n")
        self.assertFalse((self.home / ".agents/skills/delngator/SKILL.md").exists())
        self.assertTrue((self.home / ".delngator/manager.pyz").exists())
        self.assertEqual(self.cli("uninstall", "--all")["status"], "not_installed")

    def test_conflict_stops_every_selected_change_and_explicit_replace_snapshots(self):
        self.install()
        skill = self.home / ".agents/skills/delngator/SKILL.md"
        skill.write_bytes(skill.read_bytes() + b"\nMy edit\n")
        before = (self.home / ".delngator/receipt.json").read_bytes()
        result = self.cli("uninstall", "--all", code=2)
        self.assertIn("review", result["message"].lower())
        self.assertEqual(before, (self.home / ".delngator/receipt.json").read_bytes())
        self.assertTrue((self.home / ".codex/agents/delngator-gator.toml").exists())
        removed = self.cli("uninstall", "--all", "--replace", str(skill))
        journal = json.loads((self.home / ".delngator/history" / (removed["transaction"] + ".json")).read_bytes())
        import base64
        self.assertTrue(any(b"My edit" in base64.b64decode(c["before"]) for c in journal["changes"] if c["before"]))

    def test_recovery_manager_works_without_checkout(self):
        self.install()
        manager = self.home / ".delngator/manager.pyz"
        self.cli("uninstall", "--all", entry=manager, env={"PYTHONPATH": ""})
        self.assertFalse((self.home / ".codex/agents/delngator-gator.toml").exists())

    def test_selective_uninstall_leaves_other_tool(self):
        self.cli("install", "--targets", "codex,cursor,claude,copilot", "--activation", "codex=explicit",
                 "--activation", "cursor=automatic", "--activation", "claude=explicit", "--activation", "copilot=automatic",
                 "--catalog-file", str(self.catalog), "--confirm-policy")
        self.assertTrue((self.home / ".cursor/plugins/local/delngator/.cursor-plugin/plugin.json").exists())
        self.cli("uninstall", "--targets", "cursor")
        self.assertFalse((self.home / ".cursor/plugins/local/delngator/.cursor-plugin/plugin.json").exists())
        self.assertTrue((self.home / ".claude/agents/delngator-worker.md").exists())
        self.assertEqual(len(self.cli("status")["installations"]), 3)

    def test_malformed_markers_block_install(self):
        path = self.home / ".codex/AGENTS.md"
        path.parent.mkdir()
        path.write_text("<!-- DelnGator begin -->\nbroken\n")
        process = subprocess.run([sys.executable, str(ROOT / "delngator.py"), "--home", str(self.home),
            "--json", "install", "--targets", "codex", "--activation", "codex=explicit", "--confirm-policy",
            "--catalog-file", str(self.catalog)], capture_output=True, text=True, env={**os.environ, **self.env})
        self.assertEqual(process.returncode, 2, process.stdout + process.stderr)
        self.assertFalse((self.home / ".agents").exists())

    def test_activation_change_replaces_one_block(self):
        self.install()
        self.cli("update", "--targets", "codex", "--activation", "codex=automatic",
                 "--catalog-file", str(self.catalog))
        text = (self.home / ".codex/AGENTS.md").read_text()
        self.assertEqual(text.count("<!-- DelnGator begin -->"), 1)
        self.assertIn("for new project work", text)

    def test_corrupt_and_future_receipts_never_uninstall(self):
        self.install()
        receipt = self.home / ".delngator/receipt.json"
        baseline = receipt.read_bytes()
        receipt.write_text("{bad")
        self.cli("uninstall", "--all", code=4)
        self.assertTrue((self.home / ".agents/skills/delngator/SKILL.md").exists())
        data = json.loads(baseline)
        data["schema"] = 999
        receipt.write_text(json.dumps(data))
        self.cli("uninstall", "--all", code=4)

    def test_missing_required_arguments_do_not_configure_tools(self):
        self.cli("install", "--targets", "codex", code=3)
        self.assertFalse((self.home / ".agents").exists())

    def test_purge_requires_no_active_installations(self):
        self.install()
        self.cli("history", "--purge", code=2)
        self.cli("uninstall", "--all")
        self.cli("history", "--purge")
        self.assertFalse((self.home / ".delngator/receipt.json").exists())

    def test_missing_receipt_restores_from_history(self):
        installed = self.install()
        receipt = self.home / ".delngator/receipt.json"
        receipt.unlink()
        self.cli("uninstall", "--all", code=4)
        result = self.cli("doctor", "--restore-receipt", installed["transaction"])
        self.assertEqual(result["recovery"]["status"], "receipt_restored")
        self.cli("uninstall", "--all")
        self.assertFalse((self.home / ".agents/skills/delngator/SKILL.md").exists())

    def test_overridden_root_update_uses_recorded_profile(self):
        custom = self.home / "custom profile"
        self.install("--tool-root", "codex=" + str(custom))
        result = self.cli("update", "--catalog-file", str(self.catalog))
        self.assertEqual(result["status"], "unchanged")
        self.assertFalse((self.home / ".codex").exists())
        self.assertTrue((custom / "agents/delngator-gator.toml").exists())

    def test_codex_override_instructions_are_the_effective_target(self):
        directory = self.home / ".codex"
        directory.mkdir()
        override = directory / "AGENTS.override.md"
        override.write_bytes(b"Temporary global override\n")
        self.install()
        self.assertIn(b"<!-- DelnGator begin -->", override.read_bytes())
        self.assertFalse((directory / "AGENTS.md").exists())
        self.cli("uninstall", "--all")
        self.assertEqual(override.read_bytes(), b"Temporary global override\n")

    def test_unmanaged_skill_additions_are_retained_and_reported(self):
        self.install()
        extra = self.home / ".agents/skills/delngator/my-notes.md"
        extra.write_text("My notes")
        removed = self.cli("uninstall", "--all")
        self.assertTrue(extra.exists())
        self.assertIn(str(extra), removed["retained_unmanaged_artifacts"])

    def test_stale_lock_is_recovered_explicitly(self):
        directory = self.home / ".delngator"
        directory.mkdir()
        lock = directory / "lock.json"
        lock.write_text('{"pid": 999999999}')
        self.install_error = self.cli("install", "--targets", "codex", code=4)
        self.cli("doctor", "--recover")
        self.assertFalse(lock.exists())

    def test_native_command_wrapper_runs_from_another_directory(self):
        if os.name == "nt":
            command = [str(ROOT / "delngator.cmd"), "--home", str(self.home), "status", "--json"]
        else:
            command = ["sh", str(ROOT / "delngator"), "--home", str(self.home), "status", "--json"]
        result = subprocess.run(command, cwd=self.home, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "not_installed")

    def test_old_cli_is_detected_but_not_configured(self):
        path = self.bin / ("codex.cmd" if os.name == "nt" else "codex")
        path.write_text("@echo off\necho codex-cli 0.1.0\n" if os.name == "nt" else
                        "#!/bin/sh\nprintf '%s\\n' 'codex-cli 0.1.0'\n")
        path.chmod(0o755)
        report = self.cli("inspect")
        self.assertTrue(report["tools"]["codex"]["available"])
        self.assertFalse(report["tools"]["codex"]["supported"])
        self.cli("install", "--targets", "codex", "--activation", "codex=explicit", code=3)
        self.assertFalse((self.home / ".agents").exists())


class TransactionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name) / "home"
        self.home.mkdir()
        self.source = Source(ROOT)
        self.engine = Engine(self.home, self.source)
        self.roots = roots_for(self.home, environment=False)

    def install(self, **kwargs):
        return self.engine.install(["codex"], self.roots, {"codex": "explicit"}, **kwargs)

    def test_failure_rolls_back_and_records_recovery(self):
        def fail(index):
            if index == 1:
                raise OSError("injected write failure")
        with self.assertRaises(OSError):
            self.install(fault=fail)
        self.assertFalse((self.home / ".agents/skills/delngator/SKILL.md").exists())
        self.assertFalse(self.engine.store.pending.exists())
        self.assertEqual(self.engine.store.history()[0]["status"], "recovered")

    def test_interrupted_transaction_requires_recovery_then_restores_baseline(self):
        baseline = self.home / ".codex/AGENTS.md"
        baseline.parent.mkdir()
        baseline.write_bytes(b"Original\n")
        def crash(index):
            if index == 1:
                raise KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            self.install(fault=crash)
        self.assertTrue(self.engine.store.pending.exists())
        with self.assertRaises(Problem):
            self.install()
        self.engine.store.recover()
        self.assertEqual(baseline.read_bytes(), b"Original\n")
        self.assertFalse((self.home / ".agents/skills/delngator/SKILL.md").exists())

    def test_recovery_conflict_preserves_manual_edit(self):
        def crash(index):
            if index == 0:
                raise KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            self.install(fault=crash)
        journal = json.loads(self.engine.store.pending.read_bytes())
        touched = Path(journal["changes"][0]["path"])
        touched.write_bytes(b"User edit during recovery\n")
        with self.assertRaises(Problem):
            self.engine.store.recover()
        self.assertEqual(touched.read_bytes(), b"User edit during recovery\n")

    def test_upgrades_remove_obsolete_owned_files_and_restore_overwritten_files(self):
        unrelated = self.home / ".codex/agents/delngator-worker.toml"
        unrelated.parent.mkdir(parents=True)
        unrelated.write_bytes(b"Unrelated pre-existing content\n")
        with self.assertRaises(Problem):
            self.install()
        self.install(replace=[unrelated])
        self.assertNotEqual(unrelated.read_bytes(), b"Unrelated pre-existing content\n")
        self.source.files["skills/delngator/old.txt"] = b"old asset"
        self.install()
        old = self.home / ".agents/skills/delngator/old.txt"
        self.assertTrue(old.exists())
        del self.source.files["skills/delngator/old.txt"]
        self.source.files["skills/delngator/new.txt"] = b"new asset"
        self.install()
        self.assertFalse(old.exists())
        self.engine.uninstall()
        self.assertEqual(unrelated.read_bytes(), b"Unrelated pre-existing content\n")

    def test_lock_excludes_another_writer(self):
        with Lock(self.engine.store.root):
            with self.assertRaises(Problem):
                with Lock(self.engine.store.root):
                    pass

    def test_symlink_targets_are_not_followed(self):
        outside = self.home / "outside"
        outside.mkdir()
        try:
            (self.home / ".agents").symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest("Symlink creation unavailable on this machine")
        with self.assertRaises(Problem):
            self.install()
        self.assertEqual(list(outside.iterdir()), [])

    def test_legacy_requires_review_then_uninstalls(self):
        skill = self.home / ".agents/skills/delngator/SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_bytes(self.source.files["skills/delngator/SKILL.md"])
        with self.assertRaises(Problem):
            self.engine.uninstall(legacy_roots=self.roots)
        self.engine.uninstall(legacy_roots=self.roots, adopt_legacy=True)
        self.assertFalse(skill.exists())

    def test_guarded_rollback_restores_previous_installation(self):
        first = self.install()
        self.engine.store.rollback(first["transaction"])
        self.assertFalse((self.home / ".agents/skills/delngator/SKILL.md").exists())
        self.assertFalse(self.engine.store.load()["installations"])

    def test_shared_skill_survives_removal_of_one_profile(self):
        self.install()
        second_roots = {**self.roots, "codex": self.home / "work-codex"}
        self.engine.install(["codex"], second_roots, {"codex": "explicit"})
        identity = "codex:" + canonical(self.roots["codex"])
        self.engine.uninstall(identities=[identity])
        self.assertTrue((self.home / ".agents/skills/delngator/SKILL.md").exists())
        self.assertTrue((second_roots["codex"] / "agents/delngator-gator.toml").exists())
        self.engine.uninstall()
        self.assertFalse((self.home / ".agents/skills/delngator/SKILL.md").exists())

    def test_owned_missing_file_is_repaired(self):
        self.install()
        worker = self.home / ".codex/agents/delngator-worker.toml"
        worker.unlink()
        self.install()
        self.assertTrue(worker.exists())

    def test_adoption_removes_recognized_old_native_cursor_roles(self):
        legacy = self.roots["cursor"] / "agents/delngator-worker.md"
        legacy.parent.mkdir(parents=True)
        legacy.write_bytes(self.source.files["adapters/cursor/delngator-worker.md"])
        self.engine.install(["cursor"], self.roots, {"cursor": "explicit"}, adopt_legacy=True)
        self.assertFalse(legacy.exists())
        self.assertTrue((self.roots["cursor"] / "plugins/local/delngator/agents/delngator-worker.md").exists())

    def test_rollback_refuses_later_unrelated_edits(self):
        first = self.install()
        instructions = self.home / ".codex/AGENTS.md"
        instructions.write_bytes(instructions.read_bytes() + b"User addition\n")
        with self.assertRaises(Problem):
            self.engine.store.rollback(first["transaction"])
        self.assertIn(b"User addition", instructions.read_bytes())

    def test_explicit_replacement_uninstall_failure_restores_edited_file(self):
        self.install()
        skill = self.home / ".agents/skills/delngator/SKILL.md"
        edited = skill.read_bytes() + b"Edited by user\n"
        skill.write_bytes(edited)
        def fail(index):
            if index == 1:
                raise OSError("injected")
        with self.assertRaises(OSError):
            self.engine.uninstall(replace=[skill], fault=fail)
        self.assertEqual(skill.read_bytes(), edited)

    @unittest.skipUnless(os.name == "nt", "Windows junction-specific test")
    def test_windows_junction_targets_are_not_followed(self):
        outside = self.home / "outside"
        outside.mkdir()
        junction = self.home / ".agents"
        result = subprocess.run(["cmd", "/d", "/c", "mklink", "/J", str(junction), str(outside)],
                                capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        with self.assertRaises(Problem):
            self.install()
        self.assertEqual(list(outside.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
