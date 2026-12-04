"""Read model evidence from local Codex session records."""
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime
import json
from pathlib import Path


@dataclass
class Session:
    path: Path
    thread_id: str
    created_at: datetime
    parent_thread_id: str | None
    role: str | None
    task_name: str | None


@dataclass
class Turn:
    started_at: datetime
    ended_at: datetime | None = None
    models: dict = field(default_factory=dict)


def records(path):
    # Codex can append a row while we are reading. Ignore an incomplete row.
    try:
        with path.open("rb") as source:
            for line in source:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict) and isinstance(row.get("payload"), dict):
                    yield row
    except OSError:
        return


def timestamp(row):
    try:
        time = datetime.fromisoformat(row["timestamp"])
    except (KeyError, TypeError, ValueError):
        return None
    return time if time.tzinfo else None


def sessions_in(root):
    by_id = {}
    for folder in (root / "sessions", root / "archived_sessions"):
        for path in folder.rglob("rollout-*.jsonl"):
            stream = records(path)
            try:
                first = next(stream, None)
            finally:
                stream.close()
            if first is None or first.get("type") != "session_meta":
                continue
            meta = first["payload"]
            thread_id, created = meta.get("id"), timestamp(first)
            if not isinstance(thread_id, str) or not thread_id or created is None or thread_id in by_id:
                continue
            source = meta.get("source")
            subagent = source.get("subagent") if isinstance(source, dict) else None
            spawn = subagent.get("thread_spawn") if isinstance(subagent, dict) else None
            spawn = spawn if isinstance(spawn, dict) else {}
            parent = spawn.get("parent_thread_id")
            by_id[thread_id] = Session(path, thread_id, created, parent if isinstance(parent, str) else None,
                                       meta.get("agent_role") or spawn.get("agent_role"),
                                       meta.get("agent_path") or spawn.get("agent_path"))
    return by_id


def turns_in(session):
    turns = {}
    for row in records(session.path):
        payload = row["payload"]
        turn_id = payload.get("turn_id")
        if not isinstance(turn_id, str) or not turn_id:
            continue
        kind = row.get("type")
        event = payload.get("type") if kind == "event_msg" else None
        if kind != "turn_context" and event not in ("task_started", "task_complete", "turn_aborted"):
            continue
        time = timestamp(row)
        if time is None or time < session.created_at:
            continue  # A fork can include records from before the child session started.
        if event in ("task_complete", "turn_aborted"):
            if turn_id in turns:
                turns[turn_id].ended_at = time
            continue
        turn = turns.setdefault(turn_id, Turn(time))
        model, effort = payload.get("model"), payload.get("effort")
        if kind == "turn_context" and isinstance(model, str) and model:
            turn.models[model, effort if isinstance(effort, str) else None] = None
    return turns


def evidence(session, turns, role):
    settings = [{"turn_id": turn_id, "model": model, "reasoning_effort": effort}
                for turn_id, turn in turns.items() for model, effort in turn.models]
    status = "unverified"
    if settings:
        status = "verified" if all(turn.models for turn in turns.values()) else "partial"
    return {"thread_id": session.thread_id, "parent_thread_id": session.parent_thread_id,
            "role": role, "task_name": session.task_name, "model_evidence": status, "turns": settings}


def session_models(root, thread_id, turn_ids):
    result = {"status": "unavailable", "thread_id": thread_id, "turn_ids": [], "sessions": []}
    if not thread_id:
        return {**result, "message": "Codex thread ID is unavailable. Supply --thread-id or run inside Codex."}
    sessions = sessions_in(root)
    if thread_id not in sessions:
        return {**result, "message": "No local Codex session record matches this thread ID."}
    main = sessions[thread_id]
    main_turns = turns_in(main)
    if not main_turns:
        return {**result, "message": "No turn records are available for this Codex thread."}
    latest = next(reversed(main_turns))
    selected = dict.fromkeys(latest if key == "latest" else key for key in turn_ids or ("latest",))
    if not selected.keys() <= main_turns.keys():
        return {**result, "message": "A selected turn ID is missing from this Codex thread."}

    # End an interrupted turn's window at the next turn if no end record was written.
    windows = []
    next_start = None
    for key, turn in reversed(main_turns.items()):
        if key in selected:
            windows.append((turn.started_at, turn.ended_at or next_start))
        next_start = turn.started_at

    def in_scope(time):
        return any(time >= start and (end is None or time < end) for start, end in windows)

    children = defaultdict(list)
    for session in sessions.values():
        children[session.parent_thread_id].append(session)
    rows = [evidence(main, {key: main_turns[key] for key in selected}, "del")]
    pending = deque(children[thread_id])
    visited = {thread_id}
    while pending:
        child = pending.popleft()
        if child.thread_id in visited:
            continue
        visited.add(child.thread_id)
        pending.extend(children[child.thread_id])
        turns = {key: turn for key, turn in turns_in(child).items() if in_scope(turn.started_at)}
        if turns or in_scope(child.created_at):
            rows.append(evidence(child, turns, child.role or "other"))
    status = "verified" if all(row["model_evidence"] == "verified" for row in rows) else "partial"
    return {"status": status, "thread_id": thread_id, "turn_ids": list(selected), "sessions": rows}
