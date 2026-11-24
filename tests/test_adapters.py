import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from delngator_app.adapters import discover, roots_for


class DetectionTests(unittest.TestCase):
    def test_numeric_opencode_version_is_verified_using_help(self):
        with tempfile.TemporaryDirectory() as home:
            roots = roots_for(home, environment=False)
            with patch("delngator_app.adapters.shutil.which", side_effect=lambda name: "opencode" if name == "opencode" else None), \
                 patch("delngator_app.adapters.run", side_effect=["v2.0.0", "opencode CLI"]):
                result = discover(home, roots, environment=False)
            self.assertTrue(result["copilot"]["available"])
            self.assertTrue(result["copilot"]["supported"])

    def test_unrelated_agent_binary_is_not_cursor(self):
        with tempfile.TemporaryDirectory() as home:
            roots = roots_for(home, environment=False)
            with patch("delngator_app.adapters.shutil.which", side_effect=lambda name: "agent" if name == "agent" else None), \
                 patch("delngator_app.adapters.run", side_effect=["1.0.0", "SSH authentication agent"]):
                result = discover(home, roots, environment=False)
            self.assertFalse(result["cursor"]["available"])

    def test_environment_overrides_are_scoped_and_explicit_roots_win(self):
        with tempfile.TemporaryDirectory() as home:
            env = {"CODEX_HOME": str(Path(home) / "env-profile"), "CLAUDE_CONFIG_DIR": str(Path(home) / "claude-profile")}
            with patch.dict(os.environ, env):
                roots = roots_for(home, {"codex": str(Path(home) / "chosen-profile")})
                isolated = roots_for(home, environment=False)
            self.assertEqual(roots["codex"], Path(home) / "chosen-profile")
            self.assertEqual(roots["claude"], Path(home) / "claude-profile")
            self.assertEqual(isolated["codex"], Path(home) / ".codex")
