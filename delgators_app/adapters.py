"""Native CLI detection and explicit, per-harness deployment manifests."""
import json
import os
from pathlib import Path
import re
import shutil

from .common import BEGIN, END, Problem, TOOLS, canonical, guard, read, run


def roots_for(home, overrides=None, *, environment=True):
    home = Path(home).absolute()
    env = os.environ if environment else {}
    roots = {
        "codex": Path(env.get("CODEX_HOME", home / ".codex")),
        "claude": Path(env.get("CLAUDE_CONFIG_DIR", home / ".claude")),
        "cursor": Path(env.get("CURSOR_CONFIG_DIR", home / ".cursor")),
        "copilot": Path(env.get("OPENCODE_CONFIG_DIR",
                               Path(env.get("XDG_CONFIG_HOME", home / ".config")) / "opencode")),
    }
    for tool, path in (overrides or {}).items():
        roots[tool] = Path(path).expanduser()
    return {tool: root.absolute() for tool, root in roots.items()}


def discover(home, roots, *, environment=True):
    result = {}
    candidates = {"codex": ("codex",), "claude": ("claude",),
                  "cursor": ("agent", "cursor-agent"), "copilot": ("opencode",)}
    for tool in TOOLS:
        executable, version, error, supported = None, None, None, False
        for name in candidates[tool]:
            found = shutil.which(name)
            if not found:
                continue
            try:
                text = run([found, "--version"], timeout=10)
                # "agent" is a common executable name. Confirm Cursor's identity via help.
                brands = {"codex": "codex", "claude": "claude", "cursor": "cursor", "copilot": "opencode"}
                identity = text if tool != "cursor" and brands[tool] in text.lower() else run([found, "--help"], timeout=10)
                if brands[tool] not in identity.lower():
                    raise Problem(f"Executable {name} does not identify as {brands[tool]}.", 3)
                executable, version = found, text
                minimum = {"codex": (0, 172, 0), "claude": (2, 1, 128), "copilot": (2, 0, 0)}.get(tool)
                match = re.search(r"(?:^|[^A-Za-z0-9])v?(\d+)\.(\d+)\.(\d+)\b", text)
                if minimum:
                    supported = bool(match and tuple(map(int, match.groups())) >= minimum)
                    if not supported:
                        error = "Unsupported/unrecognized CLI version; minimum adapter baseline is " + ".".join(map(str, minimum)) + ". Upgrade the native CLI or review compatibility."
                else:
                    supported = "--plugin-dir" in identity and ("models" in identity or "--list-models" in identity)
                    if not supported:
                        error = "Cursor CLI does not advertise the required plugin/model-list capabilities. Upgrade it before configuring."
                break
            except Problem as problem:
                error = str(problem)
        if tool == "copilot" and executable and environment:
            try:
                resolved = run([executable, "debug", "paths", "config"])
                if Path(resolved).is_absolute() and "\n" not in resolved:
                    roots[tool] = Path(resolved).absolute()
            except Problem:
                error = "Native config path could not be resolved; confirm --tool-root copilot=PATH."
        result[tool] = {"tool": tool, "available": executable is not None, "supported": supported,
                        "executable": executable, "version": version,
                        "config_root": str(roots[tool]),
                        "config_exists": roots[tool].is_dir(), "diagnostic": error}
    if shutil.which("cursor") and not result["cursor"]["available"]:
        result["cursor"]["diagnostic"] = "Cursor editor launcher found; Cursor AI CLI (agent) was not found."
    return result


def block(content):
    """Return one intact marked block, rejecting duplicates and broken markers."""
    text = (content or b"").decode("utf-8-sig")
    if text.count(BEGIN) != text.count(END) or text.count(BEGIN) > 1:
        raise Problem("Duplicate or malformed DelGators instruction markers; review the file.", 2)
    if BEGIN not in text:
        return None
    start, stop = text.index(BEGIN), text.index(END) + len(END)
    if stop < start:
        raise Problem("DelGators instruction markers are reversed.", 2)
    return text[start:stop].encode("utf-8")


def normalize(data):
    return data.replace(b"\r\n", b"\n").rstrip() + b"\n"


def legacy_known(content, path, source):
    """Only exact known content is automatically recognized; never delete by glob."""
    if content is None:
        return False
    for data in source.files.values():
        if normalize(content) == normalize(data):
            return True
    # Historical source fingerprints are immutable, not learned from local filenames.
    from .legacy import HASHES
    from .common import digest
    return digest(normalize(content)) in HASHES


def inventory_legacy(roots, home, source):
    candidates = []
    skills = [Path(home) / ".agents/skills/delgators",
              roots["claude"] / "skills/delgators", roots["cursor"] / "skills/delgators",
              roots["copilot"] / "skills/delgators"]
    for folder in skills:
        if folder.is_dir() and not folder.is_symlink():
            for path in folder.rglob("*"):
                if path.is_file() and not path.is_symlink():
                    candidates.append(path)
    cursor_plugin = roots["cursor"] / "plugins/local/delgators"
    if cursor_plugin.is_dir() and not cursor_plugin.is_symlink():
        candidates.extend(p for p in cursor_plugin.rglob("*") if p.is_file() and not p.is_symlink())
    for tool, root in roots.items():
        for name in ("gator", "worker", "worker-light", "worker-standard", "worker-strong"):
            extension = ".toml" if tool == "codex" else ".md"
            path = root / "agents" / ("delgators-" + name + extension)
            if path.is_file():
                candidates.append(path)
        instructions = root / ("CLAUDE.md" if tool == "claude" else "AGENTS.md")
        if instructions.is_file():
            marked = block(read(instructions))
            if marked:
                candidates.append(instructions)
    output = []
    for path in sorted(set(candidates)):
        content = read(path)
        marked = block(content) if path.name in ("AGENTS.md", "CLAUDE.md") else None
        output.append({"path": str(path), "recognized": legacy_known(marked or content, path, source),
                       "kind": "block" if marked else "file"})
    return output


def make_manifest(tool, root, home, source, activation, *, catalog=None, policy=None):
    root, home = Path(root), Path(home)
    prefix = root / "plugins/local/delgators" if tool == "cursor" else root
    skill_dir = home / ".agents/skills/delgators" if tool == "codex" else prefix / "skills/delgators"
    resources = []

    def add(path, data, kind="file"):
        resources.append({"kind": kind, "path": str(path.absolute()), "content": data})

    for name, data in source.files.items():
        if name.startswith("skills/delgators/"):
            add(skill_dir / name[len("skills/delgators/"):], data)
    if tool == "codex":
        add(skill_dir / "agents/openai.yaml",
            ("policy:\n  allow_implicit_invocation: " +
             ("true" if activation == "automatic" else "false") + "\n").encode())
    adapter = "opencode" if tool == "copilot" else tool
    for name, data in source.files.items():
        if name.startswith("adapters/" + adapter + "/"):
            add(prefix / "agents" / Path(name).name, data)
    if tool == "copilot":
        from .models import select, worker_availability
        from .opencode_config import ensure_nesting, parse_config
        settings_paths = [root / "opencode.json", root / "opencode.jsonc"]
        settings = []
        for path in settings_paths:
            guard(path, [root])
            content = read(path)
            if content is not None:
                parsed = parse_config(content)[2]
                depth = max(parsed.get("subagent_depth", 1),
                            parsed.get("experimental", {}).get("subagent_depth", 1))
                settings.append((path, content, depth))
        config_path, config_content = (settings[-1][:2] if settings else (settings_paths[-1], None))
        minimum = max([2] + [s[2] for s in settings])
        add(config_path, ensure_nesting(config_content, minimum))
        resources[-1]["opencode_settings"] = True
        if catalog is None:
            raise Problem("OpenCode agent setup needs a current Copilot catalog. Run install/update through the CLI.", 3)
        bindings = {
            "delgators-gator.md": select(catalog, "gator", policy=policy)["dispatch_model"],
        }
        light = worker_availability(catalog, policy)
        worker = next(r for r in resources if Path(r["path"]).name == "delgators-worker.md")
        if light["status"] == "unavailable":
            resources.remove(worker)
        else:
            add(prefix / "agents/delgators-worker-light.md", worker["content"])
            bindings.update({name: light["dispatch_model"] for name in
                             ("delgators-worker.md", "delgators-worker-light.md")})
        for resource in resources:
            model = bindings.get(Path(resource["path"]).name)
            if model is None:
                continue
            text = resource["content"].decode()
            if any(line.startswith("model:") for line in text.split("---", 2)[1].splitlines()):
                raise Problem("Portable roles must not pin a model; use runtime dispatch/policy.")
            resource["content"] = text.replace("---\n", "---\nmodel: " + json.dumps(model) + "\n", 1).encode()
            resource["configured_model"] = model
    runtime = (f"\n\nRuntime: {home / '.delgators/manager.pyz'}\n"
               f"Harness: {tool}. Read the installed model-selection reference before dispatch.\n")
    # Keep host/account context in the role itself, not in the shared portable skill.
    for resource in resources:
        if "/agents/delgators-" in resource["path"].replace("\\", "/"):
            if tool == "codex":
                text = resource["content"].decode()
                # TOML string append uses json escaping, which is valid basic TOML here.
                import tomllib
                parsed = tomllib.loads(text)
                parsed["developer_instructions"] += runtime
                resource["content"] = ("\n".join(k + " = " + json.dumps(v, ensure_ascii=False) for k, v in parsed.items()) + "\n").encode()
            else:
                resource["content"] += runtime.encode()
    instructions = source.files["global-rules.md"].decode().strip()
    if activation == "explicit":
        instructions = instructions.replace(
            "Use the delgators skill for new project work, including a request, ticket, or PRD.",
            "Use the delgators skill only when the user explicitly requests DelGators. "
            "Matching a task description alone does not activate this workflow.")
    instructions = instructions.replace(END, runtime + "\n" + END)
    if tool == "cursor":
        add(prefix / ".cursor-plugin/plugin.json", (json.dumps({
            "name": "delgators", "version": source.version["release"],
            "description": "DelGators workflow, roles, and live model policy",
            "skills": "./skills", "agents": "./agents", "rules": "./rules"}, indent=2) + "\n").encode())
        add(prefix / "rules/delgators.mdc", ("---\nalwaysApply: true\n---\n\n" + instructions + "\n").encode())
    else:
        instruction_path = root / ("CLAUDE.md" if tool == "claude" else "AGENTS.md")
        # A Codex override shadows AGENTS.md; configure the effective instruction source.
        if tool == "codex" and (root / "AGENTS.override.md").is_file():
            if (root / "AGENTS.override.md").stat().st_size:
                instruction_path = root / "AGENTS.override.md"
        add(instruction_path, instructions.encode(), "block")
    return resources
