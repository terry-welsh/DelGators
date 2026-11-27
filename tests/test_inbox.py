from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import unittest

from delgators_app.common import Problem
from delgators_app.inbox import arguments, run_inbox


class InboxTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.project = self.home / "project"
        self.project.mkdir()

    def call(self, *args):
        return run_inbox(arguments([*args, "--home", str(self.home), "--project", str(self.project)]))

    def test_nested_directory_resumes_checkout_inbox(self):
        (self.project / ".git").mkdir()
        item = self.call("add", "Root task")["item"]
        self.project = self.project / "src"
        self.project.mkdir()
        self.assertEqual(self.call("show", item)["title"], "Root task")

    def test_revision_portability_and_scope_change(self):
        self.assertEqual(self.call("list"), [])
        self.assertFalse((self.home / ".delgators-inbox").exists())
        item = self.call("add", "timeout")["item"]
        original = self.project / "draft.md"
        original.write_text("# Use 10 minutes")
        self.call("draft", item, str(original))
        self.call("approve", item, "1")
        self.call("note", item, "scope-change", "Use 30 instead")
        original.write_text("# Use 30 minutes")
        revised = Path(self.call("draft", item, str(original))["path"])
        with self.assertRaises(Problem):
            self.call("approve", item, "1")
        self.call("approve", item, "2")
        self.assertEqual(self.call("show", item)["approved"], 2)
        revised.unlink()
        self.call("export", item, "2")
        self.project = self.home / "elsewhere"
        self.project.mkdir()
        self.assertEqual(self.call("list"), [])
        imported = self.call("import", str(revised))
        self.assertEqual(Path(imported["path"]).read_text(), "# Use 30 minutes")
        self.assertIsNone(self.call("show", imported["item"])["approved"])
        self.call("approve", imported["item"], "1")

    def test_concurrent_claim_recovery_and_dependencies(self):
        item = self.call("add", "Plan")["item"]
        task = self.call("assign", item, "gator", "Inspect dependencies")["assignment"]
        following = self.call("assign", item, "worker", "Lookup", "--depends", task)["assignment"]
        with self.assertRaises(Problem):
            self.call("claim", following, "early")

        def claim(owner):
            try:
                return self.call("claim", task, owner)["attempt"]
            except Problem:
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            attempts = list(pool.map(claim, ["del-a", "del-b"]))
        self.assertEqual(attempts.count(None), 1)
        pending = self.call("show", item)["assignments"][0]
        self.assertEqual(pending["state"], "pending")
        old = pending["attempt"]
        self.call("release", task, "No native child created", "--attempt", old)
        current = claim("del-c")
        with self.assertRaises(Problem):
            self.call("launch", task, "stale", "--attempt", old)
        self.call("launch", task, "native-id", "--attempt", current)
        self.call("finish", task, "Requirements checked", "--attempt", current)
        self.call("claim", following, "del-c")

    def test_targeted_question_and_priority(self):
        item = self.call("add", "Timeout")["item"]
        other = self.call("add", "Docs")["item"]
        self.call("priority", other, "5")
        self.assertEqual(self.call("list")[0]["id"], other)
        edit = self.call("assign", item, "worker", "Edit timeout")["assignment"]
        lookup = self.call("assign", item, "worker", "Inspect tests")["assignment"]
        question = self.call("note", item, "question", "Which value?", "--assignment", edit)["question"]
        self.call("claim", lookup, "gator")
        with self.assertRaises(Problem):
            self.call("claim", edit, "gator")
        self.call("note", item, "decision", "30", "--question", question)
        self.call("claim", edit, "gator")
        self.assertEqual(self.call("show", item)["questions"][0]["answer"], "30")
