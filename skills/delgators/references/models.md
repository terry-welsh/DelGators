# Live model selection

The installer owns files; the active native harness owns the conversation and
model execution. The manager returns catalog evidence and recommendations. It
does not switch the conversation or submit inference requests.

The installed policy authorizes routine light/general model selection without
per-task or per-dispatch confirmation. This applies across Codex, Claude Code,
Cursor, and OpenCode, including newer stable versions of approved families on
the same provider/account. It is not approval for deep escalation, unknown
families, provider changes, or unrelated actions. Honor native tool restrictions.

## Before a new request

1. Read the installed instruction block or delegated role for `Runtime` and
   `Harness`. Use the Python 3.11+ interpreter available on this machine. On Mac
   that is normally `python3`; on Windows it can be `python` or `py -3`.
2. Check the main conversation's current model from native session metadata or
   the native model picker. Do not infer it from the installer's recommendation.
3. Run the installed manager in the current project's directory:

   ```text
   python "<Runtime>" models --tool <Harness> --project "<project directory>" --role del --json
   ```

   Replace the placeholders with the recorded values; do not paste the angle
   brackets literally. The harness names are `codex`, `cursor`, `claude`, and
   `copilot` (OpenCode with GitHub Copilot).
4. Recommend the reported general model for Del. Keep the current model if it
   already satisfies that confirmed class. If it does not, request a switch in
   the native picker and wait for confirmation. A recommendation is not proof
   that the active model changed.

## Before dispatch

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

Refresh discovery immediately before each dispatch:

```text
python "<Runtime>" models --tool <Harness> --project "<project directory>" --role worker --task-class mechanical --json
```

Use `--role gator` for coordination, or `--modality image` when image input is
required. If the current dispatch tool exposes a narrower model list, pass those
current IDs using repeated `--allowed-model ID` arguments. A provider catalog is
not proof that this session's dispatcher can launch every entry. Supply the resulting `dispatch_model` through the native model
parameter where permitted; use the configured-agent procedure below for OpenCode.
Leave portable source agent definitions unpinned. If native dispatch cannot
apply the model, stop rather than inherit a stronger parent model silently.
Ask Del to choose among equivalent family alternatives using the task's needs;
the resolver's family order is a preference, not a benchmark or cost estimate.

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

## OpenCode configured models

OpenCode's `subagent.model` argument is restricted to a particular model named by
the user. Do not ask for that name on each routine dispatch or treat a general
standing policy as permission to override the native tool's instruction.
Instead, install/update generates account-specific model bindings from the live
Copilot catalog. Gator uses general. Both worker profiles use light and are omitted when no eligible light model is available. The portable templates remain unpinned.
Install/update also ensures `experimental.subagent_depth` is at least `2` in the
global OpenCode configuration, preserving a higher existing value. The managed
config file is snapshotted for rollback/uninstall; later user edits cause a
review conflict instead of being overwritten.

Before dispatch, inspect effective agent configuration with `opencode debug agents`
in the task's directory. Compare the configured model with the current catalog,
task class, and required modalities. Choose a matching configured agent and omit
the per-call `model` argument. Project agent settings can override global files;
verify the effective configuration rather than assuming the installed file wins.
Inspect `opencode debug config` for project/managed overrides of the setup's
nesting depth. If the active depth does not allow Gator to start workers, use
Del's direct-dispatch fallback without changing those overrides during the task.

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
Gator's work. Each Gator can similarly launch multiple worker sessions from the
configured worker profiles. Depth `2` permits both levels; it does not prescribe
their width. Del must still check the native capacity and reserve room for workers.

## Del escalation gate

Start with Sol-class capability. Exhaust reasonable scope clarification,
decomposition, and supported reasoning effort before recommending Astra-class
capability. Explain the concrete remaining risk and the proposed model. State
that the task cannot proceed until the user confirms the escalation.

The manager exits with status 3 and `confirmation_required` for an unconfirmed
deep recommendation. After explicit user confirmation for this task only, use:

```text
python "<Runtime>" models --tool <Harness> --project "<project directory>" --role del --task-class deep --confirmed-deep --json
```

Then request/verify the native picker change. The flag records the agent's
assertion that confirmation was given; it is not a technical permission boundary
and must never be supplied speculatively. If confirmation is absent or denied,
pause the task. Gator/workers remain in non-deep classes even after Del escalates.

If the conversation already runs on a deep-class model, confirm its use for the
current task or request a switch to general capability before proceeding.

## Discovery and provider limits

Catalogs are queried on demand. Do not use stale cached IDs, website catalogs,
or a model's memory as evidence of current account availability. Native tools
can advertise a model that later fails entitlement checks; pause and refresh if
a dispatch fails. Do not change provider, account, or billing route to bypass it.

If native discovery fails, show its specific diagnostic. Ask the user to check
the native picker/login and provide the available-model list. A user-provided
catalog can be passed with `--catalog-file`; see the installer README for its
format. Unknown families need user-confirmed classification. New stable versions
of known families are resolved automatically without a reinstall.

Native account catalogs and capabilities differ by harness and installed version.
Claude's default picker slot may identify its underlying family in its native
description. Supported native aliases follow that tool's current alias mapping;
they do not guarantee that every provider offers the globally latest release.
