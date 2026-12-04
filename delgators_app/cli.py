"""The same explicit command interface for humans and AI helpers."""
import argparse
from contextlib import nullcontext
import json
import os
from pathlib import Path
import platform
import sys

from .adapters import discover, inventory_legacy, roots_for
from .codex_sessions import session_models
from .common import Problem, TOOLS, canonical, run
from .engine import Engine
from .models import DEFAULT_POLICY, current_session, discover_catalog, select, validate_policy, worker_availability
from .source import Source
from .storage import Lock


def pairs(values, valid=TOOLS):
    result = {}
    for value in values or []:
        if "=" not in value:
            raise Problem("Expected TOOL=VALUE, for example codex=explicit.", 3)
        key, content = value.split("=", 1)
        if key not in valid or not content:
            raise Problem(f"Invalid target/value: {key}", 3)
        result[key] = content
    return result


def ask(message, default=None):
    if not sys.stdin.isatty():
        raise Problem("Input is required. Supply explicit noninteractive arguments.", 3)
    answer = input(message + (f" [{default}]" if default else "") + ": ").strip()
    return answer or default


def output(value, machine):
    # JSON never contains raw subprocess output, account tokens, or snapshot bytes.
    if machine:
        print(json.dumps(value, ensure_ascii=True))
    else:
        print(json.dumps(value, indent=2, ensure_ascii=True))


def parser():
    p = argparse.ArgumentParser(description="Manage DelGators. For project work, use delgators inbox --help (Python 3.11+).")
    p.add_argument("command", nargs="?", default="inspect", choices=(
        "inspect", "install", "update", "uninstall", "status", "doctor", "history", "rollback", "models",
        "session-models"))
    p.add_argument("transaction", nargs="?", help="Committed transaction ID for rollback")
    p.add_argument("--home", type=Path, help="Explicit filesystem home; ignores tool-directory environment overrides")
    p.add_argument("--tool-root", action="append", metavar="TOOL=PATH", help="Override a confirmed configuration directory")
    p.add_argument("--targets", help="Comma-separated codex,cursor,claude,copilot")
    p.add_argument("--activation", action="append", metavar="TOOL=explicit|automatic")
    p.add_argument("--json", action="store_true", help="Structured output; never prompt")
    p.add_argument("--dry-run", action="store_true", help="Preview without creating files or locks")
    p.add_argument("--non-interactive", action="store_true", help="Require all choices as arguments")
    p.add_argument("--confirm-policy", action="store_true", help="Accept the child model-family policy")
    p.add_argument("--policy-file", type=Path, help="JSON family preferences/classifications, without pinned model versions")
    p.add_argument("--catalog-file", type=Path, help="Current native-picker catalog supplied by the user")
    p.add_argument("--replace", action="append", default=[], type=Path, help="After review, snapshot and replace/remove this exact conflicting resource")
    p.add_argument("--adopt-legacy", action="store_true", help="Take ownership of recognized pre-installer DelGators artifacts")
    p.add_argument("--all", action="store_true", help="Select all recorded installations for uninstall")
    p.add_argument("--installation", action="append", help="Exact installation ID from status, for selective uninstall")
    p.add_argument("--recover", action="store_true", help="With doctor, recover an interrupted transaction")
    p.add_argument("--restore-receipt", metavar="TRANSACTION", help="With doctor, restore a missing/corrupt receipt from reviewed committed history")
    p.add_argument("--purge", action="store_true", help="With history, permanently remove inactive recovery history")
    p.add_argument("--tool", choices=TOOLS, help="Harness for model discovery")
    p.add_argument("--provider", help="Explicit native provider (Copilot target stays within GitHub Copilot)")
    p.add_argument("--project", type=Path, default=Path.cwd(), help="Project context for model discovery")
    p.add_argument("--role", choices=("del", "gator", "worker"))
    p.add_argument("--task-class", choices=("lookup", "mechanical", "behavior", "architecture", "deep"))
    p.add_argument("--modality", choices=("text", "image", "audio"))
    p.add_argument("--allowed-model", action="append", help="Intersect the live catalog with model IDs supported by the current native dispatcher")
    p.add_argument("--confirmed-deep", action="store_true", help=argparse.SUPPRESS)  # Older command lines.
    p.add_argument("--thread-id", help="With session-models, use this Codex thread ID (default: CODEX_THREAD_ID)")
    p.add_argument("--turn-id", action="append", help="With session-models, include this turn ID or 'latest'; repeat to select multiple turns (default: latest)")
    return p


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["inbox"]:
        try:
            import sqlite3
            from .inbox import arguments as inbox_arguments, run_inbox
        except ModuleNotFoundError as error:
            if error.name not in ("sqlite3", "_sqlite3"):
                raise
            output({"status": "blocked", "message": "The project inbox requires Python with SQLite support."},
                   "--json" in argv)
            raise SystemExit(3)
        args = inbox_arguments(argv[1:])
        try:
            output(run_inbox(args), args.json)
        except (Problem, OSError, ValueError, sqlite3.Error) as error:
            output({"status": "blocked", "message": str(error)}, args.json)
            raise SystemExit(getattr(error, "code", 1))
        return
    args = parser().parse_args(argv)
    try:
        if platform.system() not in ("Windows", "Darwin", "Linux"):
            raise Problem("Supported deployment targets are native Windows and macOS.")
        # Linux is accepted for development/tests, and is not claimed as a tested release target.
        if args.command == "models" and args.role == "del" and args.tool:
            output(current_session(args.task_class), args.json)
            return
        home = (args.home or Path.home()).expanduser().absolute()
        overrides = pairs(args.tool_root)
        roots = roots_for(home, overrides, environment=args.home is None)
        if args.command == "session-models":
            output(session_models(roots["codex"], args.thread_id or os.environ.get("CODEX_THREAD_ID"),
                                  args.turn_id), args.json)
            return
        source = Source()
        engine = Engine(home, source)
        store = engine.store
        no_prompt = args.non_interactive or args.json
        if args.command == "status":
            output(engine.status(), args.json)
            return
        if args.command == "history" and not args.purge:
            output({"history": store.history(), "location": str(store.root)}, args.json)
            return
        if args.command == "doctor":
            recovery = None
            if args.recover and args.restore_receipt:
                raise Problem("Recover the pending transaction before restoring a receipt.", 3)
            if args.restore_receipt:
                with (Lock(store.root) if not args.dry_run else nullcontext()):
                    recovery = store.restore_receipt(args.restore_receipt, dry_run=args.dry_run)
            if args.recover:
                if args.dry_run:
                    raise Problem("Recovery changes files. Use doctor without --recover to inspect only.", 3)
                with Lock(store.root, recover=True):
                    recovery = store.recover()
            try:
                status = engine.status()
            except Problem as problem:
                status = {"status": "receipt_unreadable", "diagnostic": str(problem)}
            detection = discover(home, roots, environment=args.home is None and "copilot" not in overrides)
            output({"status": status, "recovery": recovery, "tools": detection,
                    "recovery_needed": store.pending.exists() or (store.root / "lock.json").exists(),
                    "note": "File integrity does not prove native loading or successful live delegation."}, args.json)
            return
        mutation = args.command in ("install", "update", "uninstall", "rollback") or args.purge
        context = Lock(store.root) if mutation and not args.dry_run else nullcontext()
        with context:
            if mutation:
                store.ensure_ready()
            if args.command == "rollback":
                output(store.rollback(args.transaction, dry_run=args.dry_run), args.json)
                return
            if args.command == "history" and args.purge:
                if not no_prompt and not args.dry_run and ask("Permanently purge recovery history? yes/no", "no") != "yes":
                    raise Problem("History was retained.", 3)
                output(engine.purge(dry_run=args.dry_run), args.json)
                return
            state = store.load()
            if args.command == "uninstall":
                targets = args.targets.split(",") if args.targets else None
                if targets and any(t not in TOOLS for t in targets):
                    raise Problem("Unknown uninstall target.", 3)
                if not targets and not args.all and not args.installation:
                    if no_prompt:
                        raise Problem("Choose --targets, --installation, or --all for uninstall.", 3)
                    chosen = ask("Uninstall which targets? comma-separated names or all", "all")
                    targets = None if chosen == "all" else chosen.split(",")
                    if targets and any(t not in TOOLS for t in targets):
                        raise Problem("Unknown uninstall target.", 3)
                output(engine.uninstall(targets, dry_run=args.dry_run, replace=args.replace,
                                        identities=args.installation, legacy_roots=roots,
                                        adopt_legacy=args.adopt_legacy), args.json)
                return
            detection = discover(home, roots, environment=args.home is None and "copilot" not in overrides)
            if args.command == "inspect":
                legacy = inventory_legacy(roots, home, source)
                owned = {canonical(r["path"]) for r in state["resources"].values()}
                output({"platform": platform.system(), "python": platform.python_version(),
                        "tools": detection, "version": source.version,
                        "unmanaged_artifacts": [r for r in legacy if canonical(r["path"]) not in owned],
                        "state": engine.status(),
                        "visibility": "Harnesses may discover skills from other harnesses' compatible directories; activation rules are per configured tool."}, args.json)
                return
            if args.command == "models":
                if not args.tool:
                    raise Problem("models requires --tool.", 3)
                policy = next((i["model_policy"] for i in state["installations"].values()
                               if i["tool"] == args.tool and canonical(i["root"]) == canonical(roots[args.tool])), DEFAULT_POLICY)
                catalog = discover_catalog(args.tool, detection[args.tool], cwd=args.project,
                                           catalog_file=args.catalog_file, provider=args.provider,
                                           rules=policy["family_tiers"])
                if args.role:
                    if args.allowed_model:
                        catalog["models"] = [m for m in catalog["models"] if m["id"] in args.allowed_model or
                                             m.get("dispatch_model") in args.allowed_model]
                    result = select(catalog, args.role, args.task_class, modality=args.modality, policy=policy)
                    output(result, args.json)
                else:
                    output(catalog, args.json)
                return
            targets = args.targets.split(",") if args.targets else None
            if args.command == "update" and targets is None:
                targets = sorted({i["tool"] for i in state["installations"].values()})
                if not targets:
                    raise Problem("No recorded installation to update. Run install first.", 3)
            if targets is None:
                if no_prompt:
                    raise Problem("Choose --targets; run inspect to see installed native CLIs.", 3)
                output({"detected_tools": detection}, False)
                selected = ask("Configure which tools? comma-separated codex,cursor,claude,copilot")
                targets = selected.split(",") if selected else []
            if not targets or any(t not in TOOLS for t in targets) or len(set(targets)) != len(targets):
                raise Problem("Select unique targets from codex,cursor,claude,copilot.", 3)
            if args.command == "update":
                for tool in targets:
                    recorded = [i for i in state["installations"].values() if i["tool"] == tool]
                    matches = [i for i in recorded if canonical(i["root"]) == canonical(roots[tool])]
                    env_key = {"codex": "CODEX_HOME", "claude": "CLAUDE_CONFIG_DIR",
                               "cursor": "CURSOR_CONFIG_DIR", "copilot": "OPENCODE_CONFIG_DIR"}[tool]
                    if not matches and len(recorded) == 1 and tool not in overrides and (
                            args.home is not None or not os.environ.get(env_key)):
                        roots[tool] = Path(recorded[0]["root"])
                        detection[tool]["config_root"] = str(roots[tool])
                    elif not matches:
                        raise Problem(f"No unambiguous recorded {tool} installation at the selected root. "
                                      "Choose a recorded --tool-root from status, or use install for a new profile.", 3)
            for tool in targets:
                if not detection[tool]["available"]:
                    raise Problem(f"{tool} CLI was not found. Install/sign in using the vendor, then retry. No tool configuration changed.", 3)
                if not detection[tool]["supported"]:
                    raise Problem(f"{tool}: {detection[tool]['diagnostic']}", 3)
            activations = pairs(args.activation)
            for tool in targets:
                identity = tool + ":" + canonical(roots[tool])
                if tool not in activations and identity in state["installations"]:
                    activations[tool] = state["installations"][identity]["activation"]
                if tool not in activations:
                    if no_prompt:
                        raise Problem(f"Choose --activation {tool}=explicit or {tool}=automatic.", 3)
                    activations[tool] = ask(
                        f"{tool}: explicit means ask 'Use DelGators'; automatic means ordinary project requests follow its workflow. Choose explicit/automatic", "explicit")
                if activations[tool] not in ("explicit", "automatic"):
                    raise Problem("Activation must be explicit or automatic.", 3)
            policy = None
            if args.policy_file:
                policy = validate_policy(json.loads(args.policy_file.read_text(encoding="utf-8-sig")))
            suggestions, catalogs = {}, {}
            for tool in targets:
                if tool != "copilot" and args.catalog_file is None:
                    continue
                identity = tool + ":" + canonical(roots[tool])
                chosen_policy = policy or state["installations"].get(identity, {}).get("model_policy") or DEFAULT_POLICY
                catalog = discover_catalog(tool, detection[tool], cwd=args.project,
                                           catalog_file=args.catalog_file, rules=chosen_policy["family_tiers"])
                catalogs[tool] = catalog
                suggestions[tool] = {"catalog_source": catalog["source"], "provider": catalog["provider"],
                                     "models": catalog["models"],
                                     "del": select(catalog, "del", policy=chosen_policy),
                                     "worker_lookup": worker_availability(catalog, chosen_policy)}
            if not args.confirm_policy and args.command != "update":
                if no_prompt:
                    raise Problem("Review the child model-family policy and pass --confirm-policy to accept it.",
                                  3, {"suggestions": suggestions, "policy": policy or DEFAULT_POLICY})
                output({"model_suggestions": suggestions, "policy": policy or DEFAULT_POLICY}, False)
                if ask("Accept these generic family groupings, resolving current versions during work? yes/no", "yes") != "yes":
                    raise Problem("Model policy needs review. No tool configuration changed.", 3)
            report = engine.install(targets, roots, activations, dry_run=args.dry_run,
                                    replace=args.replace, adopt_legacy=args.adopt_legacy, policy=policy,
                                    catalogs=catalogs)
            report["model_suggestions"] = suggestions
            if "cursor" in targets:
                report["cursor"] = "Local plugin imports must be allowed. Start agent normally and verify the plugin loads; policy-blocked imports are incomplete setup."
            output(report, args.json)
    except Problem as problem:
        output({"status": "blocked", "message": str(problem), **problem.details}, args.json)
        raise SystemExit(problem.code)
    except (OSError, ValueError, UnicodeError) as error:
        output({"status": "error", "message": f"{type(error).__name__}: {error}",
                "next": "Inspect status and doctor before retrying; no automatic force/replacement is performed."}, args.json)
        raise SystemExit(1)
