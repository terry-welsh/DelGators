# Live model selection

The installer owns files; the active native harness owns the conversation and
model execution. The manager returns catalog evidence and recommendations. It
does not switch the conversation or submit inference requests.

## Del uses the current session

Start work with the model the user selected in the native harness. This applies to
every model, including Astra, Opus, and families the manager does not recognize.
Invocation needs no catalog lookup, model switch, or model confirmation. If the
harness hides the model ID, continue and report it as `unverified`.
The user can change the session model in the harness at any time.

## Before dispatch

Use the runtime and harness name in the installed instructions. The commands
below require Python 3.11 or later. The installed policy authorizes light and
general child models on the same provider and account. Use it for each child
even when Del runs on a deep model.

Classify the task using its actual brief, evidence, and failure consequences.
Ask: what is the minimum capability that can accomplish this with quality and
sufficiently mitigate risk? Model generation numbers do not answer that question.

- `lookup`: bounded factual retrieval, without design or behavior decisions.
- `mechanical`: a fully specified edit with straightforward verification.
- `behavior`: implementation requiring logic, tests, or judgment.
- `architecture`: substantial ambiguity or cross-component reasoning; use a
  general model with appropriate supported effort, or bring the decision to Del.
- `deep`: exceptional reasoning that Del considers impossible to handle
  adequately in the general class. This class is prohibited for Gator/workers.

For workers, request low reasoning effort when supported by both the selected model and native dispatcher.
Only lookup and mechanical briefs are eligible for worker dispatch. Keep behavior and architecture decisions with the coordinator.

Run discovery before the first dispatch in a group of equivalent briefs.

```text
python "<Runtime>" models --tool <Harness> --project "<project directory>" --role worker --task-class mechanical --json
```

Use `--role gator` for coordination, or `--modality image` when image input is
required. If the current dispatch tool exposes a narrower model list, pass those
current IDs using repeated `--allowed-model ID` arguments. Reuse the result within
the same group when the project, harness, provider, account, role, task class,
required capabilities, and dispatcher model list match. Refresh when one of
these changes or a launch fails because the model is unavailable or access is
denied. Start discovery again for a new group. Supply the resulting
`dispatch_model` through the native model parameter where permitted. Use the
configured-agent procedure below for OpenCode. Leave portable source agent
definitions unpinned. If the dispatcher cannot apply the selected model, stop
the affected dispatch. Ask Del to choose among equivalent families when the
task needs a choice.

Include the chosen model, task class, risk rationale, verification criteria, and
escalation rule in each brief. Verify the actual model in native task metadata
when available. Report requested and effective models separately; if effective
model data is unavailable, say so. Stop on an unexpected premium-model fallback.

Start a fresh child for each new Gator problem. In a Codex dispatcher exposing
`fork_turns`, use `none`; otherwise inspect the native schema for its fresh-context
control rather than inventing arguments. A fresh brief must include the model
policy and approved decisions because parent conversation history is not inherited.
Resume a child only for the same problem. Fresh context still includes the
harness's applicable instructions and access to the assigned repository.

## Check Codex session models

Run this command from Del's Codex session if you lack evidence for an included
turn or lack a child session ID.

```text
python "<Runtime>" session-models --json
```

The manager reads local Codex session records for the current thread and its
children. It uses `CODEX_THREAD_ID` to find the thread and selects the latest turn
by default. Use `--thread-id ID` if the environment does not supply the thread ID.
Keep the returned turn IDs with the ledger. For a report that covers prior turns
of the same task, add `--turn-id ID` for each earlier turn and `--turn-id latest`
for the current turn.

Match each record to the dispatch ledger by thread ID. If the launch result gave
only a task name, match the canonical task name and parent. Keep the model from
the launch request in the ledger. Use the model from the saved turn record as the
effective model. Report all recorded models if they changed during the task. If
the check cannot find a model for a session or turn, use any matching native
execution evidence. Use `unverified` if that evidence is also missing.

## OpenCode configured models

OpenCode's `subagent.model` argument is restricted to a particular model named by
the user. Do not ask for that name on each routine dispatch or treat a general
standing policy as permission to override the native tool's instruction.
Instead, install/update generates account-specific model bindings from the live
Copilot catalog. Gator uses general. The `delgators-worker` profile uses light.
It is available when the catalog contains an eligible light model.
Install/update also ensures `experimental.subagent_depth` is at least `2` in the
global OpenCode configuration, preserving a higher existing value. The managed
config file is snapshotted for rollback/uninstall; later user edits cause a
review conflict instead of being overwritten.

Before the first dispatch in a group, inspect effective agent configuration with `opencode debug agents`
in the task's directory. Compare the configured model with the current catalog,
task class, and required modalities. Choose a matching configured agent and omit
the per-call `model` argument. Project agent settings can override global files;
verify the effective configuration rather than assuming the installed file wins.
Inspect `opencode debug config` for project or managed overrides of the nesting
depth. Repeat these checks after a configuration change or reload. If the active
depth does not allow Gator to start workers, use Del's direct-dispatch fallback.

If bindings need refresh, run the installed manager's `update --targets copilot
--project <project directory> --json`, then `opencode reload` and recheck effective
agents. This routine policy refresh needs no model confirmation. Try once; report
conflicts, unavailable models, or an ineffective reload instead of retrying
indefinitely, overwriting user configuration, or inheriting the parent's model.
Respect Plan mode and planning-only boundaries: report a required configuration
refresh for implementation rather than mutating configuration in those modes.
If a task requires capabilities no configured agent has, report the specific setup
limitation. A recommendation or configured model is not effective execution evidence.

For the final report, use returned child session IDs and native session/model
metadata where available. A resumed child keeps its ID and is counted once;
forward descendant entries when nested workers run. If nesting is unavailable,
Gator returns briefs and Del dispatches the configured workers directly.

Del can launch multiple new sessions using the same `delgators-gator` agent ID.
Omit `sessionID` for each new problem; include it only when continuing that same
Gator's work. Each Gator can launch multiple sessions from the configured worker
profile. Check native capacity and reserve room for workers.

## Discovery and provider limits

Use native catalog evidence from the current provider and account, or a current
picker list from the user. Keep the provider, account, and billing route fixed
when a model fails an access check.

If native discovery fails, show its specific diagnostic. Ask the user to check
the native picker/login and provide the available-model list. A user-provided
catalog can be passed with `--catalog-file`; see the installer README for its
format. An unknown family needs classification before child dispatch. New stable versions
of known families are resolved automatically without a reinstall.

Native account catalogs and capabilities differ by harness and installed version.
Claude's default picker slot may identify its underlying family in its native
description. Supported native aliases follow that tool's current alias mapping;
they do not guarantee that every provider offers the globally latest release.
