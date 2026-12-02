import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from delgators_app.common import Problem
from delgators_app.models import discover_catalog, normalize_catalog, rpc_catalog, select, validate_policy


class ModelTests(unittest.TestCase):
    def catalog(self, models):
        return normalize_catalog("codex", models)

    def test_newest_numeric_version_in_family_is_selected(self):
        catalog = self.catalog(["gpt-6-luna", "gpt-6.2-luna", "gpt-6.10-luna", "gpt-6.1-sol"])
        self.assertEqual(select(catalog, "worker", "lookup")["model"], "gpt-6.10-luna")
        self.assertEqual(select(catalog, "worker")["model"], "gpt-6.10-luna")
        with self.assertRaises(Problem):
            select(catalog, "worker", "behavior")
        with self.assertRaises(Problem):
            select(self.catalog(["gpt-6-sol"]), "worker", "mechanical")
        self.assertEqual(select(catalog, "gator")["model"], "gpt-6.1-sol")

    def test_default_claude_picker_slot_uses_reported_family(self):
        catalog = normalize_catalog("claude", [{"value": "default", "description": "Sonnet 4.6 · Everyday coding"},
                                                {"value": "haiku"}, {"value": "opus"}])
        self.assertEqual(select(catalog, "gator")["model"], "default")
        self.assertEqual(select(catalog, "gator")["dispatch_model"], "sonnet")
        unknown = normalize_catalog("claude", [{"value": "default", "description": "An unknown runtime default"}])
        with self.assertRaises(Problem):
            select(unknown, "gator")

    def test_del_uses_the_current_session_for_any_family(self):
        for model in ("gpt-6-astra", "gpt-6-sol", "gpt-6-luna", "new-family-preview"):
            with self.subTest(model=model):
                result = select(self.catalog([model]), "del", "deep")
                self.assertEqual(result["status"], "use_current_session")
                self.assertIsNone(result["model"])
                self.assertFalse(result["requires_confirmation"])

    def test_children_cannot_dispatch_deep_models(self):
        catalog = self.catalog(["gpt-6-sol", "gpt-6-astra"])
        for role in ("worker", "gator"):
            with self.assertRaises(Problem):
                select(catalog, role, "deep")
        with self.assertRaises(Problem):
            select(self.catalog(["gpt-6-astra"]), "worker")

    def test_unknown_and_preview_models_do_not_get_guessed(self):
        catalog = self.catalog(["gpt-7-sol-preview", "totally-new-9", "gpt-6-sol"])
        self.assertEqual(select(catalog, "gator")["model"], "gpt-6-sol")
        with self.assertRaises(Problem):
            select(self.catalog(["totally-new-9"]), "gator")

    def test_copilot_never_uses_another_provider(self):
        catalog = normalize_catalog("copilot", ["openai/gpt-7-sol", "github-copilot/gpt-6-sol"])
        self.assertEqual(select(catalog, "gator")["model"], "github-copilot/gpt-6-sol")
        with self.assertRaises(Problem):
            normalize_catalog("copilot", ["openai/gpt-7-sol"])

    def test_missing_capability_metadata_is_not_assumed(self):
        catalog = self.catalog([{"id": "gpt-6-sol", "inputModalities": ["text", "image"]}, "gpt-6.1-sol"])
        self.assertEqual(select(catalog, "gator", modality="image")["model"], "gpt-6-sol")
        with self.assertRaises(Problem):
            select(catalog, "gator", modality="audio")

    def test_failed_discovery_does_not_use_cache(self):
        with patch("delgators_app.models.run", side_effect=Problem("Permission denied", 3)):
            with self.assertRaisesRegex(Problem, "Permission denied"):
                discover_catalog("cursor", {"available": True, "executable": "fake"}, cwd=Path.cwd())

    def test_user_catalog_is_scoped_to_tool_and_project(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "catalog.json"
            path.write_text(json.dumps({"tool": "claude", "models": ["sonnet"]}))
            with self.assertRaises(Problem):
                discover_catalog("codex", {}, cwd=Path.cwd(), catalog_file=path)
            path.write_text(json.dumps({"tool": "codex", "models": ["gpt-6-sol"], "project": folder}))
            with self.assertRaises(Problem):
                discover_catalog("codex", {}, cwd=Path.cwd(), catalog_file=path)

    def test_native_stream_handshakes_and_pagination_without_inference(self):
        script = r'''
import json,sys
for line in sys.stdin:
    m=json.loads(line)
    if m.get("type")=="control_request":
        assert m["request"]["subtype"]=="initialize"
        print(json.dumps({"type":"control_response","response":{"request_id":m["request_id"],"subtype":"success","response":{"models":[{"value":"sonnet"}]}}}),flush=True)
    elif m.get("method")=="initialize":
        print(json.dumps({"id":m["id"],"result":{}}),flush=True)
    elif m.get("method")=="initialized":
        pass
    elif m.get("method")=="model/list":
        second=m["params"].get("cursor")=="page2"
        print(json.dumps({"id":m["id"],"result":{"data":[{"id":"gpt-6.1-sol" if second else "gpt-6-sol"}],"nextCursor":None if second else "page2"}}),flush=True)
    else:
        raise RuntimeError("Unexpected inference request")
'''
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "native.py"
            path.write_text(script)
            original_popen = subprocess.Popen
            def launch(command, **kwargs):
                return original_popen([sys.executable, str(path)], **kwargs)
            with patch("delgators_app.models.subprocess.Popen", side_effect=launch):
                self.assertEqual(len(rpc_catalog("fake", "codex", cwd=folder)), 2)
                self.assertEqual(rpc_catalog("fake", "claude", cwd=folder)[0]["value"], "sonnet")

    def test_connected_copilot_is_required_for_native_discovery(self):
        detection = {"available": True, "executable": "opencode"}
        with patch("delgators_app.models.run", return_value='[{"provider":"openai"}]'):
            with self.assertRaisesRegex(Problem, "No GitHub Copilot connection"):
                discover_catalog("copilot", detection, cwd=Path.cwd())
        with patch("delgators_app.models.run", side_effect=[
                '[{"provider":"github-copilot"}]',
                'github-copilot/gpt-6.1-sol\nopenai/gpt-7-sol']):
            catalog = discover_catalog("copilot", detection, cwd=Path.cwd())
            self.assertEqual(select(catalog, "gator")["model"], "github-copilot/gpt-6.1-sol")

    def test_profile_root_is_passed_to_native_discovery_without_global_changes(self):
        before = os.environ.get("CODEX_HOME")
        detection = {"available": True, "executable": "codex", "config_root": "/custom/profile"}
        with patch("delgators_app.models.rpc_catalog", return_value=["gpt-6-sol"]) as probe:
            discover_catalog("codex", detection, cwd=Path.cwd())
            self.assertEqual(probe.call_args.kwargs["env"]["CODEX_HOME"], "/custom/profile")
        self.assertEqual(os.environ.get("CODEX_HOME"), before)

    def test_deep_families_cannot_be_reclassified_for_workers(self):
        with self.assertRaises(Problem):
            validate_policy({"family_tiers": {"astra": "light", "sol": "general"}})
        catalog = self.catalog([{"id": "gpt-6-astra", "tier": "light"}])
        with self.assertRaises(Problem):
            select(catalog, "worker", "lookup")


if __name__ == "__main__":
    unittest.main()
