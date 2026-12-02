"""Native catalog discovery and version-independent, least-capable-sufficient policy.

This module recommends models. It never sends an inference request or silently
changes an active conversation. The installed skill enforces the dispatch gate.
"""
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import threading
import time

from .common import Problem, canonical, run

FAMILY_TIERS = {
    "luna": "light", "haiku": "light", "flash": "light", "mini": "light", "nano": "light",
    "sol": "general", "sonnet": "general", "composer": "general", "terra": "general", "pro": "general",
    "astra": "deep", "opus": "deep", "fable": "deep",
}
DEFAULT_POLICY = {"strategy": "least_capable_sufficient", "del_default": "current_session",
                  "deep_roles": ["del"],
                  "family_tiers": FAMILY_TIERS}


def validate_policy(policy):
    if not isinstance(policy, dict):
        raise Problem("Model policy must be a JSON object.", 3)
    merged = {**DEFAULT_POLICY, **policy}
    rules = merged.get("family_tiers")
    if not isinstance(rules, dict) or not rules or any(
            not isinstance(k, str) or not k or v not in ("light", "general", "deep") for k, v in rules.items()):
        raise Problem("Family classifications must map names to light, general, or deep.", 3)
    if merged.get("deep_roles") != ["del"]:
        raise Problem("Deep models cannot be assigned to child agents.", 3)
    # Accept the previous receipt and policy-file format on update.
    merged.pop("deep_requires_confirmation", None)
    if merged["del_default"] == "general":
        merged["del_default"] = "current_session"
    if merged["del_default"] != "current_session" or merged["strategy"] != "least_capable_sufficient":
        raise Problem("Del uses the current session. Child selection uses the minimum sufficient class.", 3)
    for family in ("astra", "opus", "fable"):
        if rules.get(family, "deep") != "deep":
            raise Problem(f"Cannot reclassify the deep family {family} for worker use.", 3)
    preferences = merged.get("preferred_families", {})
    if not isinstance(preferences, dict) or any(
            k not in ("light", "general", "deep") or not isinstance(v, list) or
            any(not isinstance(f, str) for f in v) for k, v in preferences.items()):
        raise Problem("preferred_families must contain class-to-family-list preferences.", 3)
    return merged


def classify(identifier, rules):
    lowered = identifier.lower()
    # Prefer the most specific approved class token. Do not classify "gpt-..."
    # by generation number or assume that unknown future families are equivalent.
    for family in sorted(rules, key=len, reverse=True):
        if re.search(r"(?:^|[-_/ ])" + re.escape(family) + r"(?:$|[-_/ \[])" , lowered):
            return family, rules[family]
    return None, None


def normalize_catalog(tool, payload, *, provider=None, rules=None):
    rules = rules or FAMILY_TIERS
    if isinstance(payload, dict):
        entries = payload.get("models", payload.get("data", []))
        provider = payload.get("provider", provider)
    else:
        entries = payload
    if isinstance(entries, dict):
        entries = [{"id": key, **(value if isinstance(value, dict) else {})}
                   for key, value in entries.items()]
    if not isinstance(entries, list):
        raise Problem("Native model catalog has an unsupported shape; supply the model-picker list.", 3)
    models = []
    for entry in entries:
        entry = {"id": entry} if isinstance(entry, str) else entry
        if not isinstance(entry, dict):
            continue
        identifier = entry.get("id") or entry.get("model") or entry.get("value")
        if not isinstance(identifier, str) or not identifier.strip():
            continue
        if entry.get("hidden") or entry.get("disabled"):
            continue
        if tool == "copilot":
            # Never accept the public OpenCode catalog as evidence of Copilot access.
            if "/" not in identifier and provider in ("github-copilot", "github-copilot-enterprise"):
                identifier = provider + "/" + identifier
            if not identifier.startswith(("github-copilot/", "github-copilot-enterprise/")):
                continue
        family, tier = classify(identifier, rules)
        if identifier == "default" and not family:
            # Claude reports its default slot's concrete family in the picker
            # description, rather than returning a separate Sonnet entry.
            family, tier = classify(entry.get("description", ""), rules)
        # Explicit user-supplied classifications override only the known policy classes.
        if entry.get("tier") in ("light", "general", "deep"):
            tier, family = entry["tier"], entry.get("family") or family
        deep_family, deep_tier = classify(identifier + (" " + entry.get("description", "") if identifier == "default" else ""),
                                          {"astra": "deep", "opus": "deep", "fable": "deep"})
        if deep_family:
            family, tier = deep_family, deep_tier
        lower = identifier.lower()
        preview = bool(entry.get("preview")) or any(s in lower for s in ("preview", "experimental", "-beta"))
        if entry.get("type", "chat") not in ("chat", "text", "language"):
            continue
        models.append({"id": identifier, "family": family, "tier": tier,
                       "preview": preview, "modalities": entry.get("inputModalities", entry.get("modalities")),
                       "reasoning_efforts": entry.get("supportedReasoningEfforts", []),
                       "upgrade": entry.get("upgrade"),
                       "description": entry.get("description"),
                       "dispatch_model": family if tool == "claude" and identifier == "default" and family else identifier,
                       "display_name": entry.get("displayName", entry.get("display_name", identifier))})
    if not models:
        raise Problem(f"No available {tool} models were verified. Open the native model picker and supply its list.", 3)
    return {"tool": tool, "provider": provider or "native-active-provider", "models": models,
            "source": "native", "freshness": "queried_now"}


def rpc_catalog(executable, tool, *, cwd, timeout=20, provider=None, env=None):
    """Probe native stdio initialization without submitting a user/inference message."""
    if tool == "codex":
        command = [executable, "app-server", "--stdio"]
    else:
        command = [executable, "--print", "--verbose", "--input-format", "stream-json",
                   "--output-format", "stream-json", "--no-session-persistence",
                   "--settings", '{"disableAllHooks":true}',
                   "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}']
    try:
        process = subprocess.Popen(command, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace", env=env)
    except OSError as error:
        raise Problem(f"Could not start native model discovery: {error}", 3)
    messages = queue.Queue()

    def consume():
        try:
            for line in process.stdout:
                try:
                    messages.put(json.loads(line))
                except ValueError:
                    continue
        finally:
            messages.put(None)

    reader = threading.Thread(target=consume, daemon=True)
    reader.start()
    deadline = time.monotonic() + timeout

    def send(value):
        try:
            process.stdin.write(json.dumps(value) + "\n")
            process.stdin.flush()
        except (OSError, BrokenPipeError):
            raise Problem("Native catalog process ended before responding. Use the model picker.", 3)

    def receive(predicate):
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise Problem("Native catalog discovery timed out. Check login and supply the model-picker list.", 3)
            try:
                value = messages.get(timeout=remaining)
            except queue.Empty:
                raise Problem("Native catalog discovery timed out. Check login and supply the model-picker list.", 3)
            if value is None:
                raise Problem("Native CLI did not expose a model catalog. Supply its model-picker list.", 3)
            if predicate(value):
                return value

    try:
        if tool == "claude":
            send({"type": "control_request", "request_id": "delgators-models",
                  "request": {"subtype": "initialize"}})
            response = receive(lambda m: m.get("type") == "control_response" and
                               m.get("response", {}).get("request_id") == "delgators-models")
            body = response.get("response", {})
            if body.get("subtype") == "error":
                raise Problem("Claude denied catalog initialization; check its native login/model picker.", 3)
            return body.get("response", {}).get("models", [])
        send({"id": 1, "method": "initialize", "params": {"clientInfo": {
            "name": "delgators", "title": "DelGators catalog discovery", "version": "0.1.0"}}})
        init = receive(lambda m: m.get("id") == 1)
        if "error" in init:
            raise Problem("Codex denied catalog initialization; inspect native account permissions.", 3)
        send({"method": "initialized", "params": {}})
        entries, cursor, seen, request_id = [], None, set(), 2
        while True:
            params = {"limit": 100, "includeHidden": False}
            if cursor:
                params["cursor"] = cursor
            if provider:
                params["modelProvider"] = provider
            send({"id": request_id, "method": "model/list", "params": params})
            response = receive(lambda m: m.get("id") == request_id)
            if "error" in response:
                raise Problem("Codex denied model/list; check provider/account permissions.", 3)
            body = response.get("result", {})
            entries.extend(body.get("data", []))
            cursor = body.get("nextCursor")
            if not cursor:
                return entries
            if cursor in seen:
                raise Problem("Native catalog pagination repeated; no model choice was made.", 3)
            seen.add(cursor)
            request_id += 1
    finally:
        if process.poll() is None:
            process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        reader.join(timeout=1)
        process.stdin.close()
        process.stdout.close()


def discover_catalog(tool, detection, *, cwd, catalog_file=None, provider=None, rules=None):
    if catalog_file:
        try:
            payload = json.loads(Path(catalog_file).read_text(encoding="utf-8-sig"))
            if "catalogs" in payload:
                payload = payload["catalogs"][tool]
            if payload.get("tool") != tool:
                raise Problem("Supplied catalog must identify the selected tool.", 3)
            if payload.get("project") and canonical(payload["project"]) != canonical(cwd):
                raise Problem("Supplied catalog belongs to a different project; refresh its picker list.", 3)
            result = normalize_catalog(tool, payload, provider=provider, rules=rules)
            result.update(source="user_supplied_picker", freshness="user_confirmed")
            return result
        except (ValueError, KeyError, TypeError, OSError):
            raise Problem("Cannot read the supplied catalog. Use the documented model-picker JSON format.", 3)
    if not detection["available"]:
        raise Problem(f"{tool} CLI is not installed or not recognized. No configuration changed.", 3)
    executable = detection["executable"]
    environment = os.environ.copy()
    if detection.get("config_root"):
        key = {"codex": "CODEX_HOME", "claude": "CLAUDE_CONFIG_DIR",
               "cursor": "CURSOR_CONFIG_DIR", "copilot": "OPENCODE_CONFIG_DIR"}[tool]
        environment[key] = detection["config_root"]
    if tool in ("codex", "claude"):
        payload = rpc_catalog(executable, tool, cwd=cwd, provider=provider, env=environment)
    else:
        if tool == "copilot":
            connection = run([executable, "auth", "list", "--format", "json"], cwd=cwd, timeout=15, env=environment)
            try:
                connection = json.loads(connection)
            except ValueError:
                raise Problem("OpenCode did not expose connected providers as JSON. Confirm Copilot in /connect and supply its model-picker list.", 3)
            def strings(value):
                if isinstance(value, dict):
                    for key, item in value.items():
                        yield key
                        yield from strings(item)
                elif isinstance(value, list):
                    for item in value:
                        yield from strings(item)
                elif isinstance(value, str):
                    yield value
            if not any(v in ("github-copilot", "github-copilot-enterprise") for v in strings(connection)):
                raise Problem("No GitHub Copilot connection was verified in OpenCode. Connect it natively, then retry.", 3)
        output = run([executable, "models"], cwd=cwd, timeout=20, env=environment)
        try:
            payload = json.loads(output)
        except ValueError:
            # Accept only unambiguous IDs from native list output; never derive IDs
            # from prose, error messages, or a model's recollection.
            entries = []
            for line in output.splitlines():
                line = re.sub(r"\x1b\[[0-9;]*m", "", line).strip()
                match = re.match(r"^(?:[•*]\s*)?([A-Za-z0-9][A-Za-z0-9_./:#\[\]=-]*)\s*(?:$|\s+-\s+)", line)
                if match:
                    identifier = match.group(1)
                    if tool == "copilot" and "/" not in identifier:
                        continue
                    if tool == "cursor" and not any(c in identifier for c in "-."):
                        continue
                    entries.append(identifier)
            payload = entries
    return normalize_catalog(tool, payload, provider=provider, rules=rules)


def latest(models):
    def key(model):
        # Compare within a family; provider/price ranking is intentionally absent
        # when the native catalog does not publish comparable evidence.
        return tuple(int(part) for part in re.findall(r"\d+", model["id"])), model["id"]
    grouped = {}
    for model in models:
        family = model["family"]
        if family not in grouped or key(model) > key(grouped[family]):
            grouped[family] = model
    return list(grouped.values())


def current_session(task_class=None):
    return {"status": "use_current_session", "role": "del", "task_class": task_class,
            "model": None, "dispatch_model": None, "tier": None, "alternatives": [],
            "supported_reasoning_efforts": [], "requires_confirmation": False,
            "reason": "Del uses the model already selected in the current session.",
            "source": "session_policy", "execution_verified": False}


def select(catalog, role, task_class=None, *, modality=None, policy=None):
    if role == "del":
        return current_session(task_class)
    policy = policy or DEFAULT_POLICY
    models = [m for m in catalog["models"] if not m["preview"]]
    if modality:
        # Unknown capability data is not proof that a model supports an input.
        models = [m for m in models if m["modalities"] and modality in m["modalities"]]
    if task_class == "deep":
        raise Problem("Deep reasoning is reserved for Del. Return this decision to Del; do not dispatch a deep worker.", 3)
    task_class = task_class or ("mechanical" if role == "worker" else "behavior")
    if role == "worker" and task_class not in ("lookup", "mechanical"):
        raise Problem("Gator must resolve the decisions or split this brief before worker dispatch.", 3)
    required = "light" if role == "worker" else "general"
    candidates = latest([m for m in models if m["tier"] == required])
    if not candidates and role == "worker":
        raise Problem("No dispatchable light worker. Gator must own or defer the task.", 3,
                      {"reason": "light_unavailable"})
    if not candidates:
        raise Problem("No verified model satisfies this role and risk class. Pause and review the native picker list.", 3,
                      {"unknown_families": [m["id"] for m in models if m["tier"] is None]})
    preferences = policy.get("preferred_families", {}).get(required, [])
    default_order = {"light": ["luna", "haiku", "flash", "mini", "nano"],
                     "general": ["sol", "sonnet", "composer", "terra", "pro"]}
    order = preferences or default_order[required]
    candidates.sort(key=lambda m: (order.index(m["family"]) if m["family"] in order else len(order), m["id"]))
    return {"status": "recommended",
            "role": role, "task_class": task_class, "model": candidates[0]["id"],
            "dispatch_model": candidates[0].get("dispatch_model", candidates[0]["id"]),
            "tier": candidates[0]["tier"], "alternatives": [m["id"] for m in candidates[1:]],
            "supported_reasoning_efforts": candidates[0]["reasoning_efforts"],
            "requires_confirmation": False,
            "reason": "Lowest approved capability class for the task's supplied risk classification.",
            "source": catalog["source"], "freshness": catalog["freshness"],
            "execution_verified": False}


def worker_availability(catalog, policy):
    try:
        return select(catalog, "worker", "lookup", policy=policy)
    except Problem as error:
        if error.details.get("reason") != "light_unavailable":
            raise
        return {"status": "unavailable", "reason": str(error)}
