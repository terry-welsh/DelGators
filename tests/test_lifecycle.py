import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import shutil
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from delgators_app.adapters import make_manifest, roots_for
from delgators_app.common import Problem, canonical, read
from delgators_app.engine import Engine
from delgators_app.models import normalize_catalog
from delgators_app.source import Source
from delgators_app.storage import Lock

ROOT = Path(__file__).resolve().parents[1]


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="delgators & test ü ")
        self.addCleanup(self.temp.cleanup)
        # macOS exposes temporary directories through the /var symlink.
        self.home = Path(self.temp.name).resolve()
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
            [sys.executable, str(entry or ROOT / "delgators.py"),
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
        self.assertTrue((self.home / ".agents/skills/delgators/SKILL.md").is_file(),
                        "Installation must deploy the DelGators skill")
        self.assertTrue(instructions.read_bytes().startswith(b"My existing instructions.\r\n"))

    def test_del_keeps_session_model_without_catalog_access(self):
        result = self.cli("models", "--tool", "codex", "--role", "del", "--task-class", "deep",
                          "--catalog-file", str(self.home / "missing.json"))
        self.assertEqual(result["status"], "use_current_session")
        self.assertFalse(result["requires_confirmation"])
        self.assertIsNone(result["dispatch_model"])

    def test_file_only_install_and_update_work_when_catalogs_are_unavailable(self):
        # The fixture CLIs report versions and plugin capabilities but serve no catalogs.
        targets = "codex,cursor,claude"
        activations = [argument for tool in targets.split(",") for argument in ("--activation", tool + "=explicit")]
        install = self.cli("install", "--targets", targets, "--confirm-policy", *activations)
        self.assertEqual(install["model_suggestions"], {})
        skill = self.home / ".agents/skills/delgators/SKILL.md"
        skill.unlink()
        self.assertEqual(self.cli("update", "--targets", targets)["status"], "installed")
        self.assertTrue(skill.is_file())

        result = self.cli("update", "--targets", targets, "--catalog-file", str(self.catalog))
        self.assertEqual(set(result["model_suggestions"]), set(targets.split(",")))

    def test_copilot_install_requires_catalog(self):
        result = self.cli("install", "--targets", "copilot", "--activation", "copilot=explicit",
                          "--confirm-policy", code=3)
        self.assertIn("connected providers", result["message"])
        self.assertFalse((self.home / ".config/opencode/agents").exists())

    def test_installed_manager_verifies_codex_models_for_selected_turns(self):
        self.install()
        manager = self.home / ".delgators/manager.pyz"
        history = self.home / ".codex/sessions/2026/12/04"
        history.mkdir(parents=True)

        def record(minute, kind, **payload):
            return {"timestamp": f"2026-12-04T16:{minute:02}:00.000Z", "type": kind, "payload": payload}

        def rollout(identifier, created, *records, parent=None, role=None, name=None):
            source = {"subagent": {"thread_spawn": {"parent_thread_id": parent}}} if parent else "cli"
            entry = record(created, "session_meta", id=identifier, source=source, agent_role=role, agent_path=name)
            path = history / f"rollout-2026-12-04T16-{created:02}-00-{identifier}.jsonl"
            path.write_text("\n".join(json.dumps(row) for row in (entry, *records)) + "\n", encoding="utf-8")
            return path

        root, gator, worker, missing, unrelated = [f"00000000-0000-0000-0000-{number:012}" for number in range(5)]
        rollout(root, 0,
                record(1, "turn_context", turn_id="earlier", model="earlier-model"),
                record(2, "event_msg", type="task_complete", turn_id="earlier"),
                record(3, "event_msg", type="task_started", turn_id="build"),
                record(3, "turn_context", turn_id="build", model="del-model", effort="high"),
                record(6, "function_call", arguments="private transcript content"))
        rollout(gator, 1,
                record(1, "turn_context", turn_id="first", model="previous-gator-model"),
                record(4, "turn_context", turn_id="resumed", model="gator-model", effort="medium"),
                record(4, "turn_context", turn_id="resumed", model="gator-model", effort="medium"),
                parent=root, role="delgators-gator", name="/root/gator")
        worker_rollout = rollout(worker, 5,
                                 record(4, "turn_context", turn_id="copied", model="gator-model"),
                                 record(5, "turn_context", turn_id="work", model="worker-model", effort="low"),
                                 parent=gator, role="delgators-worker", name="/root/gator/worker")
        archive = self.home / ".codex/archived_sessions"
        archive.mkdir()
        worker_rollout.rename(archive / worker_rollout.name)
        incomplete = rollout(missing, 5, parent=gator, role="delgators-worker", name="/root/gator/missing")
        with incomplete.open("a", encoding="utf-8") as output:
            output.write('{"type":"turn_context"')
        rollout(unrelated, 4, record(4, "turn_context", turn_id="other", model="unrelated-model"))

        result = self.cli("session-models", entry=manager, env={"CODEX_THREAD_ID": root})
        self.assertEqual(result["turn_ids"], ["build"])
        sessions = {session["thread_id"]: session for session in result["sessions"]}
        self.assertEqual(set(sessions), {root, gator, worker, missing})
        self.assertEqual(sessions[gator]["parent_thread_id"], root)
        self.assertEqual(sessions[worker]["parent_thread_id"], gator)
        self.assertEqual(sessions[worker]["task_name"], "/root/gator/worker")
        self.assertEqual(sessions[missing]["model_evidence"], "unverified")
        for identifier, name in ((root, "del-model"), (gator, "gator-model"), (worker, "worker-model")):
            self.assertEqual([row["model"] for row in sessions[identifier]["turns"]], [name])
            self.assertEqual(sessions[identifier]["model_evidence"], "verified")
        self.assertNotIn("private transcript content", json.dumps(result))

        result = self.cli("session-models", "--thread-id", root, "--turn-id", "earlier", entry=manager)
        sessions = {session["thread_id"]: session for session in result["sessions"]}
        self.assertEqual(set(sessions), {root, gator})
        self.assertEqual(sessions[gator]["turns"][0]["model"], "previous-gator-model")
        result = self.cli("session-models", "--thread-id", root, "--turn-id", "earlier",
                          "--turn-id", "latest", entry=manager)
        self.assertEqual(result["turn_ids"], ["earlier", "build"])
        gator_sessions = [session for session in result["sessions"] if session["thread_id"] == gator]
        self.assertEqual(len(gator_sessions), 1)
        self.assertEqual([row["model"] for row in gator_sessions[0]["turns"]],
                         ["previous-gator-model", "gator-model"])
        result = self.cli("session-models", "--thread-id", root, "--turn-id", "unknown", entry=manager)
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(result["sessions"], [])

    def test_update_reads_previous_del_policy_and_keeps_family_preferences(self):
        self.install()
        path = self.home / ".delgators/receipt.json"
        receipt = json.loads(path.read_bytes())
        policy = next(iter(receipt["installations"].values()))["model_policy"]
        policy.update(del_default="general", deep_requires_confirmation=True,
                      preferred_families={"general": ["terra", "sol"]})
        path.write_text(json.dumps(receipt))
        self.cli("update", "--targets", "codex", "--catalog-file", str(self.catalog))
        updated = next(iter(json.loads(path.read_bytes())["installations"].values()))["model_policy"]
        self.assertEqual(updated["del_default"], "current_session")
        self.assertEqual(updated["preferred_families"], policy["preferred_families"])
        self.assertNotIn("deep_requires_confirmation", updated)

    def test_fresh_install_uses_delgators_names_across_all_harnesses(self):
        self.cli("install", "--targets", "codex,claude,cursor,copilot",
                 "--activation", "codex=explicit", "--activation", "claude=explicit",
                 "--activation", "cursor=explicit", "--activation", "copilot=explicit",
                 "--catalog-file", str(self.catalog), "--confirm-policy")
        expected = [
            ".delgators/manager.pyz", ".delgators/receipt.json",
            ".agents/skills/delgators/SKILL.md",
            ".codex/agents/delgators-gator.toml",
            ".claude/skills/delgators/SKILL.md",
            ".claude/agents/delgators-gator.md",
            ".cursor/plugins/local/delgators/.cursor-plugin/plugin.json",
            ".config/opencode/skills/delgators/SKILL.md",
            ".config/opencode/agents/delgators-gator.md",
            ".config/opencode/agents/delgators-worker.md",
        ]
        for relative in expected:
            self.assertTrue((self.home / relative).is_file(), relative)
        plugin = json.loads((self.home / expected[6]).read_bytes())
        self.assertEqual(plugin["name"], "delgators")
        import tomllib
        gator = tomllib.loads((self.home / expected[3]).read_text())
        self.assertEqual(gator["name"], "delgators-gator")
        self.cli("models", "--tool", "codex", "--role", "gator",
                 "--catalog-file", str(self.catalog))

    def test_copilot_agents_use_configured_models_without_dispatch_overrides(self):
        self.cli("install", "--targets", "copilot", "--activation", "copilot=explicit",
                 "--catalog-file", str(self.catalog), "--confirm-policy")
        agents = self.home / ".config/opencode/agents"

        def model(name):
            header = (agents / (name + ".md")).read_text().split("---", 2)[1]
            fields = dict(line.split(":", 1) for line in header.splitlines() if ":" in line)
            return json.loads(fields.get("model", "null"))

        self.assertEqual(model("delgators-gator"), "github-copilot/gpt-6.1-sol")
        self.assertEqual(model("delgators-worker"), "github-copilot/gpt-6.1-luna")
        self.assertFalse((agents / "delgators-worker-light.md").exists())
        self.assertEqual(self.cli("update", "--targets", "copilot", "--catalog-file",
                                  str(self.catalog))["status"], "unchanged")
        catalog = json.loads(self.catalog.read_text())
        catalog["catalogs"]["copilot"]["models"] = ["github-copilot/gpt-7-sol"]
        self.catalog.write_text(json.dumps(catalog))
        self.cli("update", "--targets", "copilot", "--catalog-file", str(self.catalog),
                 entry=self.home / ".delgators/manager.pyz")
        self.assertEqual(model("delgators-gator"), "github-copilot/gpt-7-sol")
        self.assertFalse((agents / "delgators-worker.md").exists())
        self.cli("uninstall", "--targets", "copilot")
        self.assertFalse((agents / "delgators-gator.md").exists())

    def test_copilot_update_retires_managed_worker_alias_and_protects_edits(self):
        roots = roots_for(self.home, environment=False)
        alias = roots["copilot"] / "agents/delgators-worker-light.md"
        worker = alias.with_name("delgators-worker.md")

        def legacy_manifest(*args, **kwargs):
            resources = make_manifest(*args, **kwargs)
            if all(entry["path"] != str(alias) for entry in resources):
                profile = next(entry for entry in resources if entry["path"] == str(worker))
                resources.append({**profile, "path": str(alias)})
            return resources

        catalog = normalize_catalog("copilot", ["github-copilot/gpt-6.1-sol", "github-copilot/gpt-6.1-luna"])
        with patch("delgators_app.engine.make_manifest", side_effect=legacy_manifest):
            Engine(self.home, Source()).install(["copilot"], roots, {"copilot": "explicit"},
                                                catalogs={"copilot": catalog})

        original = alias.read_bytes()
        alias.write_bytes(original + b"\nUser edit\n")
        args = ("update", "--targets", "copilot", "--catalog-file", str(self.catalog))
        report = self.cli(*args, code=2)
        self.assertIn(str(alias), [conflict["path"] for conflict in report["conflicts"]])
        self.assertEqual(alias.read_bytes(), original + b"\nUser edit\n")
        alias.write_bytes(original)
        report = self.cli(*args)
        self.assertIn({"path": str(alias), "action": "remove"}, report["changes"])
        self.assertFalse(alias.exists())
        self.assertEqual(worker.read_bytes(), original)

    def test_copilot_deep_only_catalog_does_not_install_agents(self):
        catalog = json.loads(self.catalog.read_text())
        catalog["catalogs"]["copilot"]["models"] = ["github-copilot/gpt-6-astra"]
        self.catalog.write_text(json.dumps(catalog))
        self.cli("install", "--targets", "copilot", "--activation", "copilot=explicit",
                 "--catalog-file", str(self.catalog), "--confirm-policy", code=3)
        self.assertFalse((self.home / ".config/opencode/agents").exists())

    def test_copilot_setup_enables_nesting_and_removes_created_config(self):
        config = self.home / ".config/opencode/opencode.jsonc"
        args = ("install", "--targets", "copilot", "--activation", "copilot=explicit",
                "--catalog-file", str(self.catalog), "--confirm-policy")
        self.cli(*args, "--dry-run")
        self.assertFalse(config.exists())
        self.cli(*args)
        self.assertTrue(config.exists(), "OpenCode setup must configure nested delegation")
        self.assertEqual(json.loads(config.read_text())["experimental"]["subagent_depth"], 2)
        self.assertEqual(self.cli("update", "--targets", "copilot", "--catalog-file",
                                  str(self.catalog))["status"], "unchanged")
        self.cli("uninstall", "--targets", "copilot")
        self.assertFalse(config.exists())

    def test_copilot_setup_preserves_jsonc_and_restores_previous_depth(self):
        config = self.home / ".config/opencode/opencode.jsonc"
        config.parent.mkdir(parents=True)
        before = (b'\xef\xbb\xbf{\r\n  // Keep my settings\r\n  "experimental": {\r\n'
                  b'    "todo": true, "subagent_depth": 1, // one level\r\n'
                  b'  },\r\n  "username": "My // name",\r\n}\r\n')
        config.write_bytes(before)
        self.cli("install", "--targets", "copilot", "--activation", "copilot=explicit",
                 "--catalog-file", str(self.catalog), "--confirm-policy")
        self.assertEqual(config.read_bytes(), before.replace(b'"subagent_depth": 1', b'"subagent_depth": 2'))
        self.cli("uninstall", "--targets", "copilot")
        self.assertEqual(config.read_bytes(), before)

    def test_copilot_setup_preserves_json_settings_and_higher_depth(self):
        for experimental in ({"todo": True}, {"subagent_depth": 4, "todo": True}):
            with self.subTest(experimental=experimental):
                config = self.home / ".config/opencode/opencode.json"
                config.parent.mkdir(parents=True, exist_ok=True)
                original = {"username": "User", "experimental": experimental}
                before = json.dumps(original).encode()
                config.write_bytes(before)
                self.cli("install", "--targets", "copilot", "--activation", "copilot=explicit",
                         "--catalog-file", str(self.catalog), "--confirm-policy")
                actual = json.loads(config.read_bytes())
                self.assertEqual(actual["experimental"]["subagent_depth"], experimental.get("subagent_depth", 2))
                self.assertTrue(actual["experimental"]["todo"])
                self.assertEqual(actual["username"], "User")
                self.assertFalse(config.with_suffix(".jsonc").exists())
                if "subagent_depth" in experimental:
                    self.assertEqual(config.read_bytes(), before)
                self.cli("uninstall", "--targets", "copilot")
                self.assertEqual(config.read_bytes(), before)

    def test_copilot_setup_refuses_invalid_settings_without_configuring_agents(self):
        config = self.home / ".config/opencode/opencode.jsonc"
        config.parent.mkdir(parents=True)
        before = b'{"experimental": false}'
        config.write_bytes(before)
        self.cli("install", "--targets", "copilot", "--activation", "copilot=explicit",
                 "--catalog-file", str(self.catalog), "--confirm-policy", code=2)
        self.assertEqual(config.read_bytes(), before)
        self.assertFalse((config.parent / "agents").exists())

    def test_copilot_setup_uses_jsonc_when_both_config_files_exist(self):
        config = self.home / ".config/opencode/opencode.jsonc"
        config.parent.mkdir(parents=True)
        plain = config.with_suffix(".json")
        plain_before = b'{"experimental":{"subagent_depth":4}}'
        comment_before = b'{/*Keep*/"experimental":{"todo":true}}'
        plain.write_bytes(plain_before)
        config.write_bytes(comment_before)
        self.cli("install", "--targets", "copilot", "--activation", "copilot=explicit",
                 "--catalog-file", str(self.catalog), "--confirm-policy")
        from delgators_app.opencode_config import parse_config
        self.assertEqual(parse_config(config.read_bytes())[2]["experimental"]["subagent_depth"], 4)
        self.assertEqual(plain.read_bytes(), plain_before)
        later = config.read_bytes() + b'\n// Later user edit\n'
        config.write_bytes(later)
        self.cli("uninstall", "--targets", "copilot", code=2)
        self.assertEqual(config.read_bytes(), later)
        self.assertTrue((config.parent / "agents/delgators-gator.md").exists())

    def test_repeat_install_is_idempotent_and_dry_run_creates_nothing(self):
        self.install("--dry-run")
        self.assertFalse((self.home / ".delgators").exists())
        self.assertFalse((self.home / ".agents").exists())
        self.install()
        before = (self.home / ".delgators/receipt.json").read_bytes()
        self.assertEqual(self.install()["status"], "unchanged")
        self.assertEqual(before, (self.home / ".delgators/receipt.json").read_bytes())

    def test_uninstall_preserves_later_unrelated_instructions(self):
        instructions = self.home / ".codex/AGENTS.md"
        instructions.parent.mkdir()
        baseline = b"Existing instructions.\r\n"
        instructions.write_bytes(baseline)
        self.install()
        instructions.write_bytes(instructions.read_bytes() + b"\r\nAdded later.\r\n")
        self.cli("uninstall", "--all")
        self.assertEqual(instructions.read_bytes(), baseline + b"\r\nAdded later.\r\n")
        self.assertFalse((self.home / ".agents/skills/delgators/SKILL.md").exists())
        self.assertTrue((self.home / ".delgators/manager.pyz").exists())
        self.assertEqual(self.cli("uninstall", "--all")["status"], "not_installed")

    def test_conflict_stops_every_selected_change_and_explicit_replace_snapshots(self):
        self.install()
        skill = self.home / ".agents/skills/delgators/SKILL.md"
        skill.write_bytes(skill.read_bytes() + b"\nMy edit\n")
        before = (self.home / ".delgators/receipt.json").read_bytes()
        result = self.cli("uninstall", "--all", code=2)
        self.assertIn("review", result["message"].lower())
        self.assertEqual(before, (self.home / ".delgators/receipt.json").read_bytes())
        self.assertTrue((self.home / ".codex/agents/delgators-gator.toml").exists())
        removed = self.cli("uninstall", "--all", "--replace", str(skill))
        journal = json.loads((self.home / ".delgators/history" / (removed["transaction"] + ".json")).read_bytes())
        import base64
        self.assertTrue(any(b"My edit" in base64.b64decode(c["before"]) for c in journal["changes"] if c["before"]))

    def test_recovery_manager_works_without_checkout(self):
        self.install()
        manager = self.home / ".delgators/manager.pyz"
        self.cli("uninstall", "--all", entry=manager, env={"PYTHONPATH": ""})
        self.assertFalse((self.home / ".codex/agents/delgators-gator.toml").exists())

    def test_selective_uninstall_leaves_other_tool(self):
        self.cli("install", "--targets", "codex,cursor,claude,copilot", "--activation", "codex=explicit",
                 "--activation", "cursor=automatic", "--activation", "claude=explicit", "--activation", "copilot=automatic",
                 "--catalog-file", str(self.catalog), "--confirm-policy")
        self.assertTrue((self.home / ".cursor/plugins/local/delgators/.cursor-plugin/plugin.json").exists())
        self.cli("uninstall", "--targets", "cursor")
        self.assertFalse((self.home / ".cursor/plugins/local/delgators/.cursor-plugin/plugin.json").exists())
        self.assertTrue((self.home / ".claude/agents/delgators-worker.md").exists())
        self.assertEqual(len(self.cli("status")["installations"]), 3)

    def test_malformed_markers_block_install(self):
        path = self.home / ".codex/AGENTS.md"
        path.parent.mkdir()
        path.write_text("<!-- DelGators begin -->\nbroken\n")
        process = subprocess.run([sys.executable, str(ROOT / "delgators.py"), "--home", str(self.home),
            "--json", "install", "--targets", "codex", "--activation", "codex=explicit", "--confirm-policy",
            "--catalog-file", str(self.catalog)], capture_output=True, text=True, env={**os.environ, **self.env})
        self.assertEqual(process.returncode, 2, process.stdout + process.stderr)
        self.assertFalse((self.home / ".agents").exists())

    def test_activation_change_replaces_one_block(self):
        self.install()
        self.cli("update", "--targets", "codex", "--activation", "codex=automatic",
                 "--catalog-file", str(self.catalog))
        text = (self.home / ".codex/AGENTS.md").read_text()
        self.assertEqual(text.count("<!-- DelGators begin -->"), 1)
        self.assertIn("for new project work", text)

    def test_corrupt_and_future_receipts_never_uninstall(self):
        self.install()
        receipt = self.home / ".delgators/receipt.json"
        baseline = receipt.read_bytes()
        receipt.write_text("{bad")
        self.cli("uninstall", "--all", code=4)
        self.assertTrue((self.home / ".agents/skills/delgators/SKILL.md").exists())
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
        self.assertFalse((self.home / ".delgators/receipt.json").exists())

    def test_missing_receipt_restores_from_history(self):
        installed = self.install()
        receipt = self.home / ".delgators/receipt.json"
        receipt.unlink()
        self.cli("uninstall", "--all", code=4)
        result = self.cli("doctor", "--restore-receipt", installed["transaction"])
        self.assertEqual(result["recovery"]["status"], "receipt_restored")
        self.cli("uninstall", "--all")
        self.assertFalse((self.home / ".agents/skills/delgators/SKILL.md").exists())

    def test_overridden_root_update_uses_recorded_profile(self):
        custom = self.home / "custom profile"
        self.install("--tool-root", "codex=" + str(custom))
        result = self.cli("update", "--catalog-file", str(self.catalog))
        self.assertEqual(result["status"], "unchanged")
        self.assertFalse((self.home / ".codex").exists())
        self.assertTrue((custom / "agents/delgators-gator.toml").exists())

    def test_codex_override_instructions_are_the_effective_target(self):
        directory = self.home / ".codex"
        directory.mkdir()
        override = directory / "AGENTS.override.md"
        override.write_bytes(b"Temporary global override\n")
        self.install()
        self.assertIn(b"<!-- DelGators begin -->", override.read_bytes())
        self.assertFalse((directory / "AGENTS.md").exists())
        self.cli("uninstall", "--all")
        self.assertEqual(override.read_bytes(), b"Temporary global override\n")

    def test_unmanaged_skill_additions_are_retained_and_reported(self):
        self.install()
        extra = self.home / ".agents/skills/delgators/my-notes.md"
        extra.write_text("My notes")
        removed = self.cli("uninstall", "--all")
        self.assertTrue(extra.exists())
        self.assertIn(str(extra), removed["retained_unmanaged_artifacts"])

    def test_stale_lock_is_recovered_explicitly(self):
        directory = self.home / ".delgators"
        directory.mkdir()
        lock = directory / "lock.json"
        lock.write_text('{"pid": 999999999}')
        self.install_error = self.cli("install", "--targets", "codex", code=4)
        self.cli("doctor", "--recover")
        self.assertFalse(lock.exists())

    def test_native_command_wrapper_runs_from_another_directory(self):
        if os.name == "nt":
            command = [str(ROOT / "delgators.cmd"), "--home", str(self.home), "status", "--json"]
        else:
            command = ["sh", str(ROOT / "delgators"), "--home", str(self.home), "status", "--json"]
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
        self.home = Path(self.temp.name).resolve() / "home"
        self.home.mkdir()
        self.source = Source(ROOT)
        self.engine = Engine(self.home, self.source)
        self.roots = roots_for(self.home, environment=False)

    def install(self, **kwargs):
        return self.engine.install(["codex"], self.roots, {"codex": "explicit"}, **kwargs)

    def test_copilot_failed_setup_restores_original_settings(self):
        config = self.roots["copilot"] / "opencode.jsonc"
        config.parent.mkdir(parents=True)
        before = b'{/*Keep*/"experimental":{"subagent_depth":1}}'
        config.write_bytes(before)

        def fail_after_settings_write(_):
            if config.read_bytes() != before:
                raise OSError("injected settings write failure")

        catalog = normalize_catalog("copilot", ["github-copilot/gpt-6-sol"])
        with self.assertRaisesRegex(OSError, "injected settings"):
            self.engine.install(["copilot"], self.roots, {"copilot": "explicit"},
                                catalogs={"copilot": catalog}, fault=fail_after_settings_write)
        self.assertEqual(config.read_bytes(), before)
        self.assertFalse((config.parent / "agents/delgators-gator.md").exists())
        self.assertFalse(self.engine.store.pending.exists())

    def test_failure_rolls_back_and_records_recovery(self):
        def fail(index):
            if index == 1:
                raise OSError("injected write failure")
        with self.assertRaises(OSError):
            self.install(fault=fail)
        self.assertFalse((self.home / ".agents/skills/delgators/SKILL.md").exists())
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
        self.assertFalse((self.home / ".agents/skills/delgators/SKILL.md").exists())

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
        unrelated = self.home / ".codex/agents/delgators-worker.toml"
        unrelated.parent.mkdir(parents=True)
        unrelated.write_bytes(b"Unrelated pre-existing content\n")
        with self.assertRaises(Problem):
            self.install()
        self.install(replace=[unrelated])
        self.assertNotEqual(unrelated.read_bytes(), b"Unrelated pre-existing content\n")
        self.source.files["skills/delgators/old.txt"] = b"old asset"
        self.install()
        old = self.home / ".agents/skills/delgators/old.txt"
        self.assertTrue(old.exists())
        del self.source.files["skills/delgators/old.txt"]
        self.source.files["skills/delgators/new.txt"] = b"new asset"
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
        skill = self.home / ".agents/skills/delgators/SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_bytes(self.source.files["skills/delgators/SKILL.md"])
        with self.assertRaises(Problem):
            self.engine.uninstall(legacy_roots=self.roots)
        self.engine.uninstall(legacy_roots=self.roots, adopt_legacy=True)
        self.assertFalse(skill.exists())

    def test_guarded_rollback_restores_previous_installation(self):
        first = self.install()
        self.engine.store.rollback(first["transaction"])
        self.assertFalse((self.home / ".agents/skills/delgators/SKILL.md").exists())
        self.assertFalse(self.engine.store.load()["installations"])

    def test_shared_skill_survives_removal_of_one_profile(self):
        self.install()
        second_roots = {**self.roots, "codex": self.home / "work-codex"}
        self.engine.install(["codex"], second_roots, {"codex": "explicit"})
        identity = "codex:" + canonical(self.roots["codex"])
        self.engine.uninstall(identities=[identity])
        self.assertTrue((self.home / ".agents/skills/delgators/SKILL.md").exists())
        self.assertTrue((second_roots["codex"] / "agents/delgators-gator.toml").exists())
        self.engine.uninstall()
        self.assertFalse((self.home / ".agents/skills/delgators/SKILL.md").exists())

    def test_owned_missing_file_is_repaired(self):
        self.install()
        worker = self.home / ".codex/agents/delgators-worker.toml"
        worker.unlink()
        self.install()
        self.assertTrue(worker.exists())

    def test_adoption_removes_recognized_old_native_cursor_roles(self):
        legacy = self.roots["cursor"] / "agents/delgators-worker.md"
        legacy.parent.mkdir(parents=True)
        legacy.write_bytes(self.source.files["adapters/cursor/delgators-worker.md"])
        self.engine.install(["cursor"], self.roots, {"cursor": "explicit"}, adopt_legacy=True)
        self.assertFalse(legacy.exists())
        self.assertTrue((self.roots["cursor"] / "plugins/local/delgators/agents/delgators-worker.md").exists())

    def test_rollback_refuses_later_unrelated_edits(self):
        first = self.install()
        instructions = self.home / ".codex/AGENTS.md"
        instructions.write_bytes(instructions.read_bytes() + b"User addition\n")
        with self.assertRaises(Problem):
            self.engine.store.rollback(first["transaction"])
        self.assertIn(b"User addition", instructions.read_bytes())

    def test_explicit_replacement_uninstall_failure_restores_edited_file(self):
        self.install()
        skill = self.home / ".agents/skills/delgators/SKILL.md"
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
