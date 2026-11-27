"""Durable project intake and dispatch records, independent of installer state."""
import argparse
from contextlib import closing
import json
import os
import tempfile
from pathlib import Path
import sqlite3
import sys
import uuid

from .common import Problem, canonical, digest, guard


SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id TEXT PRIMARY KEY, title TEXT NOT NULL, priority INTEGER NOT NULL DEFAULT 0,
    phase TEXT NOT NULL DEFAULT 'planning', status TEXT NOT NULL DEFAULT 'queued',
    approved INTEGER
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY, item TEXT NOT NULL REFERENCES items(id),
    kind TEXT NOT NULL, text TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS revisions (
    item TEXT NOT NULL REFERENCES items(id), revision INTEGER NOT NULL, body TEXT NOT NULL,
    PRIMARY KEY(item, revision)
);
CREATE TABLE IF NOT EXISTS questions (
    id TEXT PRIMARY KEY, item TEXT NOT NULL REFERENCES items(id), assignment TEXT,
    question TEXT NOT NULL, answer TEXT
);
CREATE TABLE IF NOT EXISTS assignments (
    id TEXT PRIMARY KEY, item TEXT NOT NULL REFERENCES items(id), revision INTEGER,
    role TEXT NOT NULL, brief TEXT NOT NULL, deps TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'ready', owner TEXT, attempt TEXT, session TEXT, evidence TEXT
);
"""


def arguments(argv):
    parser = argparse.ArgumentParser(prog="delgators inbox")
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("add", "list", "show", "note", "priority", "draft", "export", "approve",
                   "import", "assign", "claim", "launch", "release", "finish", "close"):
        cmd = commands.add_parser(action)
        cmd.add_argument("--home", type=Path, default=Path.home())
        cmd.add_argument("--project", type=Path, default=Path.cwd())
        cmd.add_argument("--json", action="store_true")
        if action in ("show", "note", "priority", "draft", "export", "approve", "assign", "close"):
            cmd.add_argument("item")
        if action in ("claim", "launch", "release", "finish"):
            cmd.add_argument("assignment")
        if action == "add":
            cmd.add_argument("title")
        if action == "priority":
            cmd.add_argument("value", type=int)
        if action == "note":
            cmd.add_argument("kind", choices=("message", "question", "decision", "scope-change"))
            cmd.add_argument("--assignment", help="Limit this question to a specific assignment")
            cmd.add_argument("--question", help="Answer this question ID with a decision")
        if action in ("note", "finish", "release", "close"):
            cmd.add_argument("text")
        if action in ("draft", "import"):
            cmd.add_argument("file", help="UTF-8 Markdown file or - for standard input")
        if action in ("export", "approve"):
            cmd.add_argument("revision", type=int)
        if action == "assign":
            cmd.add_argument("role", choices=("gator", "worker", "del"))
            cmd.add_argument("brief")
            cmd.add_argument("--depends", action="append", default=[])
        if action == "claim":
            cmd.add_argument("owner")
        if action in ("launch", "release", "finish"):
            cmd.add_argument("--attempt", required=True, help="Claim ID returned by claim or show")
        if action == "launch":
            cmd.add_argument("session")
    return parser.parse_args(argv)


def identifier():
    return uuid.uuid4().hex


def revision_path(project, item, revision):
    return project / ".delgators" / "prds" / f"{item}-r{revision}.md"


def record(db, item, kind, text):
    db.execute("INSERT INTO events(item,kind,text) VALUES (?,?,?)", (item, kind, text))


def require(condition, message):
    if not condition:
        raise Problem(message, 3)


def dispatch(db, args, project):
    action = args.action
    task = None
    if action == "list":
        return [dict(row) for row in db.execute("SELECT * FROM items ORDER BY priority DESC,rowid")]
    if action in ("add", "import"):
        item = identifier()
        title = args.title if action == "add" else Path(args.file).name
        require(title.strip(), "Provide a title.")
        db.execute("INSERT INTO items(id,title) VALUES (?,?)", (item, title))
        if action == "add":
            return {"item": item, "status": "queued"}
    elif action in ("claim", "launch", "release", "finish"):
        task = db.execute("SELECT * FROM assignments WHERE id=?", (args.assignment,)).fetchone()
        require(task, "Unknown assignment in this project.")
        if hasattr(args, "attempt"):
            require(args.attempt == task["attempt"], "Claim was replaced. Reconcile the current attempt.")
        item = task["item"]
    else:
        item = args.item
    row = db.execute("SELECT * FROM items WHERE id=?", (item,)).fetchone()
    require(row, "Unknown item in this project.")
    if action == "show":
        result = dict(row)
        for key, query in (
            ("events", "SELECT kind,text FROM events WHERE item=? ORDER BY id"),
            ("questions", "SELECT * FROM questions WHERE item=? ORDER BY rowid"),
            ("assignments", "SELECT * FROM assignments WHERE item=? ORDER BY rowid"),
            ("revisions", "SELECT revision FROM revisions WHERE item=? ORDER BY revision"),
        ):
            result[key] = [dict(entry) for entry in db.execute(query, (item,))]
        for assignment in result["assignments"]:
            assignment["deps"] = json.loads(assignment["deps"])
        for rev in result["revisions"]:
            rev["path"] = str(revision_path(project, item, rev["revision"]))
        return result
    if action in ("draft", "import", "export", "approve"):
        return handle_revision(db, args, project, row)
    if action in ("assign", "claim", "launch", "release", "finish"):
        return handle_assignment(db, args, row, task)
    if action == "note":
        return add_note(db, args, row)
    if action == "priority":
        db.execute("UPDATE items SET priority=? WHERE id=?", (args.value, item))
    elif action == "close":
        require(row["approved"] and row["status"] == "active" and args.text.strip(),
                "Close an approved active item with verification evidence.")
        require(not db.execute("SELECT 1 FROM assignments WHERE item=? AND revision=? AND state!='done'",
                               (item, row["approved"])).fetchone(), "Assignments still outstanding.")
        require(not db.execute("SELECT 1 FROM questions WHERE item=? AND answer IS NULL",
                               (item,)).fetchone(), "Resolve open questions before closure.")
        record(db, item, "verified", args.text)
        db.execute("UPDATE items SET status='done' WHERE id=?", (item,))
    return {"item": item, "action": action}


def handle_revision(db, args, project, row):
    item, action = row["id"], args.action
    if action in ("draft", "import", "export"):
        if action == "export":
            revision = args.revision
            saved = db.execute("SELECT body FROM revisions WHERE item=? AND revision=?",
                               (item, revision)).fetchone()
            require(saved, "Unknown PRD revision.")
            body = saved["body"]
        else:
            body = sys.stdin.read() if args.file == "-" else Path(args.file).read_text(encoding="utf-8-sig")
            require(body.strip(), "Provide the complete PRD.")
            revision = db.execute("SELECT coalesce(max(revision),0)+1 FROM revisions WHERE item=?",
                                  (item,)).fetchone()[0]
            db.execute("INSERT INTO revisions VALUES (?,?,?)", (item, revision, body))
            db.execute("UPDATE items SET status='review' WHERE id=? AND status!='scope-review'", (item,))
        # SQLite is authoritative. The caller can retry export after an interrupted file write.
        return {"item": item, "revision": revision, "path": str(revision_path(project, item, revision)),
                "_body": body}
    if action == "approve":
        saved = db.execute("SELECT body FROM revisions WHERE item=? AND revision=?",
                           (item, args.revision)).fetchone()
        require(saved, "Unknown PRD revision.")
        path = revision_path(project, item, args.revision)
        require(path.exists() and path.read_text(encoding="utf-8") == saved["body"].replace("\r\n", "\n"),
                "PRD file differs from the saved revision. Export the original or draft the changes.")
        require(row["status"] != "scope-review" or args.revision != row["approved"],
                "Hand off the amended revision after a scope change.")
        require(not db.execute("SELECT 1 FROM questions WHERE item=? AND assignment IS NULL AND answer IS NULL",
                               (item,)).fetchone(), "Resolve item-wide questions before approval.")
        if row["approved"] != args.revision:
            require(not db.execute("SELECT 1 FROM assignments WHERE item=? AND state IN ('pending','active')",
                                   (item,)).fetchone(), "Reconcile outstanding launches before switching revisions.")
        db.execute("UPDATE items SET phase='execution',status='active',approved=? WHERE id=?",
                   (args.revision, item))
        record(db, item, "approved", str(args.revision))
    return {"item": item, "approved": args.revision}


def add_note(db, args, row):
    item = row["id"]
    require(args.text.strip(), "Provide the message.")
    record(db, item, args.kind, args.text)
    require(not args.question or args.kind == "decision", "Only decisions can answer a question.")
    require(not args.assignment or args.kind == "question", "Only questions accept an assignment.")
    if args.kind == "question":
        if args.assignment:
            require(db.execute("SELECT 1 FROM assignments WHERE id=? AND item=?",
                               (args.assignment, item)).fetchone(), "Unknown affected assignment.")
        question = identifier()
        db.execute("INSERT INTO questions VALUES (?,?,?,?,NULL)",
                   (question, item, args.assignment, args.text))
        if not args.assignment and row["status"] in ("queued", "active"):
            db.execute("UPDATE items SET status='blocked' WHERE id=?", (item,))
        return {"item": item, "question": question}
    if args.kind == "scope-change":
        db.execute("UPDATE items SET status='scope-review' WHERE id=?", (item,))
    elif args.kind == "decision" and args.question:
        changed = db.execute("UPDATE questions SET answer=? WHERE item=? AND id=? AND answer IS NULL",
                             (args.text, item, args.question))
        require(changed.rowcount, "Unknown or already answered question.")
        if row["status"] == "blocked" and not db.execute(
                "SELECT 1 FROM questions WHERE item=? AND assignment IS NULL AND answer IS NULL",
                (item,)).fetchone():
            db.execute("UPDATE items SET status='active' WHERE id=?", (item,))
    return {"item": item, "kind": args.kind}


def handle_assignment(db, args, row, task):
    item, action = row["id"], args.action
    if action == "assign":
        require(row["status"] != "done", "Item is already complete.")
        require(args.brief.strip(), "Provide a self-contained brief.")
        for dep in args.depends:
            require(db.execute("SELECT 1 FROM assignments WHERE id=? AND item=? AND revision IS ?",
                               (dep, item, row["approved"])).fetchone(), "Unknown dependency in this revision.")
        existing = db.execute("SELECT id,deps FROM assignments WHERE item=? AND revision IS ? AND role=? AND brief=?",
                              (item, row["approved"], args.role, args.brief)).fetchone()
        if existing:
            require(set(json.loads(existing["deps"])) == set(args.depends), "Existing brief has different dependencies.")
            return {"item": item, "assignment": existing["id"]}
        assignment = identifier()
        db.execute("INSERT INTO assignments(id,item,revision,role,brief,deps) VALUES (?,?,?,?,?,?)",
                   (assignment, item, row["approved"], args.role, args.brief, json.dumps(args.depends)))
        return {"item": item, "assignment": assignment}
    elif action == "claim":
        require(not db.execute("SELECT 1 FROM questions WHERE item=? AND answer IS NULL "
                               "AND (assignment IS NULL OR assignment=?)", (item, task["id"])).fetchone(),
                "Resolve the pending question before dispatch.")
        require(task["state"] == "ready" and task["revision"] == row["approved"]
                and row["status"] in ("queued", "active"), "Assignment is not ready for this revision.")
        for dep in json.loads(task["deps"]):
            require(db.execute("SELECT state FROM assignments WHERE id=?", (dep,)).fetchone()[0] == "done",
                    "Awaiting dependency.")
        require(args.owner.strip(), "Provide the owning session ID.")
        attempt = identifier()
        db.execute("UPDATE assignments SET state='pending',owner=?,attempt=? WHERE id=?",
                   (args.owner, attempt, task["id"]))
        db.execute("UPDATE items SET status='active' WHERE id=?", (item,))
        return {"item": item, "assignment": task["id"], "attempt": attempt}
    elif action == "launch":
        require(args.session.strip() and task["state"] == "pending", "Attach a native session to a pending launch.")
        db.execute("UPDATE assignments SET state='active',session=? WHERE id=?", (args.session, task["id"]))
    elif action in ("finish", "release"):
        require(task["state"] in ("pending", "active"), "Expected an outstanding claim.")
        require(args.text.strip(), "Provide verification or reconciliation evidence.")
        state = "done" if action == "finish" else "ready"
        record(db, item, action, json.dumps([task["id"], task["owner"], task["session"], args.text]))
        db.execute("UPDATE assignments SET state=?,evidence=? WHERE id=?", (state, args.text, task["id"]))
        if action == "release":
            db.execute("UPDATE assignments SET owner=NULL,attempt=NULL,session=NULL WHERE id=?", (task["id"],))
    return {"item": item, "assignment": task["id"], "action": action}


def run_inbox(args):
    project = args.project.resolve()
    require(project.is_dir(), "Provide an existing project directory.")
    project = next((parent for parent in (project, *project.parents) if (parent / ".git").exists()), project)
    folder = args.home.expanduser() / ".delgators-inbox"
    database = folder / (digest(canonical(project).encode()) + ".sqlite3")
    if args.action in ("list", "show"):
        if not database.exists():
            require(args.action == "list", "Unknown item in this project.")
            return []
        with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN")
            return dispatch(db, args, project)
    # Windows sandboxes rely on inherited directory ACLs for the restricted token.
    folder.mkdir(mode=0o777 if os.name == "nt" else 0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(database, timeout=10)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        result = dispatch(db, args, project)
    if isinstance(result, dict) and "_body" in result:
        body = result.pop("_body")
        path = Path(result["path"])
        guard(path, [project])
        path.parent.mkdir(parents=True, exist_ok=True)
        # Publish a complete file without overwriting an existing edited revision.
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            temp_path = Path(tmp.name)
        try:
            temp_path.write_bytes(body.encode("utf-8"))
            try:
                os.link(temp_path, path)
            except FileExistsError:
                require(path.read_text(encoding="utf-8") == body.replace("\r\n", "\n"),
                        f"Edited PRD at {path}. Preserve the edit before exporting this revision.")
        finally:
            temp_path.unlink(missing_ok=True)
    return result
