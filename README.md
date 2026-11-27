![Del waterskiing behind three alligators](assets/del-and-gators.png)

# Del and the Gators

DelGators gives Codex, Claude Code, Cursor CLI, and OpenCode with GitHub Copilot the same working agreements. Del investigates and agrees on the outcome with you. Del assigns independent problems to Gators with fresh context. Each Gator coordinates its own workers. Workers own bounded outcomes and return verification evidence. Del integrates the results and verifies the final end state. You stay in the main conversation.

## Install from a checkout

Requirements: Python **3.11+**, Git to obtain/update the checkout, and an installed native AI CLI. There are **no pip dependencies**, API keys, administrator privileges, shell-profile edits, or separate launcher required. DelGators does not install vendor tools or sign you into accounts.

Clone the repository and open its directory:

~~~sh
git clone https://github.com/terry-welsh/DelGators.git
cd DelGators
~~~

Windows PowerShell, from this checkout:

~~~powershell
.\delgators.cmd inspect
.\delgators.cmd install
~~~

macOS, Intel or Apple Silicon:

~~~sh
sh ./delgators inspect
sh ./delgators install
~~~

Alternatively run `python delgators.py` on Windows or `python3 delgators.py` on Mac. The entry scripts locate Python; install a compatible version from [python.org](https://www.python.org/downloads/) if necessary.

The installer detects actual CLIs and config roots, asks which tools to configure, and explains two activation modes for each:
- **Explicit:** ask “Use DelGators” to activate the workflow.
- **Automatic:** ordinary new-project requests follow its workflow.

Explicit is the prompt default. It then queries current model catalogs, proposes generic family groupings, and asks for confirmation. It validates the payload, journals changes, installs, and verifies file contents. Restart your native CLI and verify what actually loaded.

Cursor's editor launcher (`cursor`) does not count as its AI CLI (`agent` or `cursor-agent`). The `copilot` target means `opencode`.

To have an AI help, open this checkout and say:

> Run the DelGators inspect command. Explain the detected tools and ask which targets and activation modes I want. Use its dry run to show the changes, then apply my choices through the installer. Surface conflicts instead of editing configuration yourself.

## Invoke it in any local repo

Open the project in your **normal vendor CLI**, then say:

> Use DelGators to investigate this bug and propose the smallest complete fix.

For planning:

> Use DelGators to draft a PRD for configurable timeouts. Stay in planning.

Codex also supports `$delgators`; Claude and Cursor support `/delgators` when the skill is visible in their menus. Natural language is the common entry point. You do not copy DelGators into every repo or start a wrapper CLI.

The installation applies to this OS user and selected local config roots. Other machines, OS users, WSL environments, and cloud environments require their own setup. Harnesses can discover compatible skills from other tools' directories: selecting one target cannot guarantee the skill is invisible to other tools. Activation rules are per configured target.

## Project conversations

Invoke DelGators once in a project chat. Send new requests, clarifications, priorities and answers there. Del tracks work in a local SQLite inbox per project and gives you a Markdown PRD revision to review. Tell Del which revision to build in the same or a fresh session. Work advances while Del is active.

Run `python delgators.py inbox list --project PATH` from the checkout or invoke the installed manager by absolute path from another directory. Use `inbox --help` for commands. [Inbox commands and PRD handoff](skills/delgators/references/inbox.md)

## Parallel Gators and workers

Del decides how many Gators are appropriate for the agreed outcome. Independent problems can run in parallel, each in a new Gator session with a focused brief and fresh context. A Gator may coordinate several workers within its assigned problem. Del sequences dependent problems and integrates all results. Resume an existing Gator for follow-up work on the same problem; use a new session for a new problem.

The configured Gator profile is reusable: multiple sessions can use it at once. OpenCode's setup depth of `2` permits Del → multiple Gators → multiple workers. Concurrency limits still apply across the whole task; Del reserves worker capacity and schedules additional problems in waves. The skill avoids overlapping writes and independent branch switches in a shared checkout. The final agent report counts each actual Gator and worker session once. These dispatch choices within approved scope need no extra confirmation.

## Models during work

The policy is **least capable sufficient**, with risk assessed before each dispatch:
- Del starts with the current available Sol-class model or its confirmed equivalent.
- Gators use general models to settle design and behavior. Workers execute bounded lookup or mechanical briefs on light models. When light is unavailable the coordinator owns or defers the work.
- Installing the policy gives standing authorization for routine light/general choices on the same provider/account. These choices need no repeated model confirmation across the supported harnesses.
- Astra-class equivalents are reserved for Del. Del explains why escalation is necessary and **pauses the task until you explicitly confirm**.
- Unknown families require classification. Known families resolve current stable versions during work. OpenCode's configured agent models refresh through the installed manager's update command.

Luna/Haiku, Sol/Sonnet, and Astra/Opus are example light/general/deep groupings, not universal benchmarks or price claims. Review the proposed groupings during setup. A `--policy-file` can supply `family_tiers` and `preferred_families` for the generic policy. Deep models remain Del-only and require confirmation. Read [the runtime contract](skills/delgators/references/models.md).

~~~sh
python delgators.py models --tool codex --role del --json
python delgators.py models --tool codex --role worker --task-class lookup --json
~~~

Use `python3` where appropriate. Discovery uses Codex's stdio `model/list`, Claude's session initialization, Cursor's model-list command, and OpenCode's connected-provider/model listings. No inference prompt is submitted. Native tools may refresh their own metadata caches.

The helper **recommends**; the native harness executes. The installed skill applies native dispatch controls and verifies the effective model when reported. Main-model changes may require the native picker and your confirmation. Editing a role file does not prove a running conversation changed models.

OpenCode restricts per-call model overrides. Its installer therefore generates model settings for `delgators-gator`, `delgators-worker`, and `delgators-worker-light` from the current Copilot catalog. Dispatch selects the configured agent and omits the model override. Source templates remain unpinned. Routine refresh uses `update --targets copilot`, then `opencode reload`; the skill checks effective agent configuration for project overrides before dispatch. Native restrictions still apply; no global auto-accept setting is enabled.

Every task ends with an agent-use summary: unique child sessions, Gator/worker/other counts, requested and effective models, and any follow-ups or failed launches. Resuming a child does not create another count. Missing execution evidence is labeled unverified. The main Del session is reported separately. This report is part of the skill workflow, not a billing meter.

OpenCode install/update sets `experimental.subagent_depth` to at least `2` so Del → Gator → worker can run. A higher existing value is preserved. Setup edits the existing global `opencode.jsonc` or `opencode.json`, or creates `opencode.jsonc`, preserving other settings and comments. The installer snapshots and tracks that file for rollback/uninstall; later user edits stop update/uninstall for review instead of being overwritten. Reload OpenCode after setup.

If native limits or project/managed overrides still prevent nesting, Gator prepares briefs and Del starts the workers directly within the agreed scope. No extra approval is needed. The skill checks the active limits before attempting nested dispatch.

If discovery fails, work pauses. Check the native login/picker and provide its available-model list; do not substitute a public website catalog or switch accounts. For example:

~~~json
{
  "tool": "claude",
  "provider": "anthropic",
  "models": ["sonnet", "haiku", "opus"]
}
~~~

Pass `--catalog-file picker.json`. Multiple targets use `{"catalogs": {"codex": {"tool": "codex", "models": ["ACTUAL-PICKER-ID"]}}}`. Copy actual IDs; placeholders are not model names. An optional absolute `project` field scopes a supplied list to that repo. For an unknown family, use an entry such as `{"id": "ACTUAL-ID", "family": "confirmed-family", "tier": "general"}`. Copilot entries must have their native `github-copilot/` or `github-copilot-enterprise/` prefix.

The escalation gate is a workflow contract and nonzero helper result, not an access-control system. `--confirmed-deep` records that explicit confirmation occurred for this task; it cannot independently prove the user gave it.

## Update and uninstall

Normally, update in place; uninstalling first is not required. From a clean checkout of `main`, pull the published changes, then run:

~~~sh
git pull --ff-only
python delgators.py update
python delgators.py status
python delgators.py doctor
~~~

Use `python3` on macOS. After an OpenCode update, run `opencode reload`. Start fresh sessions in each configured harness to load the updated skill instructions.

Update uses the checkout you ran; it does not fetch code or upgrade vendor CLIs. Recorded activation and family policies are retained. Use `--targets` and `--tool-root TOOL=PATH` for a particular profile. Other recorded profiles remain until explicitly removed.

Installation is idempotent. Updates stage and validate a replacement, then remove obsolete owned files using receipts. They do not uninstall the working version first. Receipts record release, full Git commit, dirty-checkout status, content hash, schema, resources, owners, and restoration data. A content hash distinguishes uncommitted changes that a Git hash cannot.

~~~sh
python delgators.py uninstall --targets codex,cursor
python delgators.py uninstall --all
~~~

Use exact IDs from `status` with `--installation ID` for one profile. Uninstall does not need the vendor CLI or authentication. Shared resources still owned by another installation survive. User additions/unknown files are retained and reported. Only recorded empty directories are removed.

**Edited owned files or managed instruction blocks stop the entire operation before selected configurations change.** Review the exact conflict and diff. Cancel to keep it, or pass `--replace "EXACT-PATH"` after review to snapshot and replace/remove that resource. Surrounding content in shared files is preserved. There is no blanket force option.

Legacy manual installations use known paths, exact content, and historical fingerprints. Review them with `inspect`, then use `--adopt-legacy` with install or uninstall. Ambiguous artifacts also need an exact `--replace` decision. A matching filename alone never justifies deletion.

### Reinstall Codex and OpenCode

For a complete reinstall of those two integrations, run this from your DelGators checkout on macOS:

~~~sh
git switch main
git pull --ff-only
python3 delgators.py uninstall --targets codex,copilot
python3 delgators.py install --targets codex,copilot --activation codex=explicit --activation copilot=explicit --confirm-policy
python3 delgators.py status
opencode reload
~~~

On Windows, use the same commands with `python` instead of `python3`. Use the targets you actually want to reinstall; other installed integrations remain in place. These commands retain explicit activation: ask “Use DelGators” to start the workflow. `--confirm-policy` accepts the documented model-family policy at setup; deep-model escalation still requires approval for the task.

Setup configures OpenCode's delegation depth to at least `2` and installs its current Copilot model bindings. Start fresh Codex and OpenCode sessions after reinstalling. If the installer reports an edited-file conflict, review the named file before using the exact-path replacement option described above.

## History and recovery

~~~sh
python delgators.py history
python delgators.py doctor --recover
python delgators.py rollback TRANSACTION-ID
python delgators.py doctor --restore-receipt TRANSACTION-ID
~~~

- Recovery finishes cleanup of a committed transaction or restores an interrupted before-state. Later user edits cause a recovery conflict.
- Rollback requires current files/receipt to match the selected transaction's after-state. Later transactions or edits require review first.
- Missing/corrupt receipts can be restored explicitly from reviewed committed history. Check `status` afterwards for drift.
- Concurrent installers are excluded. Stale locks require recovery; unreadable locks require inspection before manual removal.

A self-contained manager survives checkout deletion or movement:

~~~sh
python "$HOME/.delgators/manager.pyz" uninstall --all
~~~

On PowerShell: `python "$env:USERPROFILE\.delgators\manager.pyz" uninstall --all`. Python 3.11+ remains required.

History remains local after uninstall and includes previous instruction/file contents: treat it as private. After every target is removed, explicitly discard it with `history --purge`. Unknown files are preserved; the empty state directory may remain. Purging removes snapshot-based recovery.

## Automation and overrides

~~~sh
python delgators.py install --targets codex --activation codex=explicit --confirm-policy --non-interactive --json --dry-run
~~~

Remove `--dry-run` to apply the reviewed choices. `--json` never prompts. Exit codes: 0 success; 1 other errors; 2 conflict; 3 missing input, discovery failure, or confirmation required; 4 recovery/schema/lock problem. JSON output never includes snapshot bytes or raw auth output.

`--home PATH` supplies an isolated filesystem home and ignores tool-directory environment overrides; CLI detection still uses PATH, and install still requires recognized native tools. `--tool-root TOOL=PATH` overrides a confirmed config root. Normal resolution honors `CODEX_HOME`, `CLAUDE_CONFIG_DIR`, `CURSOR_CONFIG_DIR`, and OpenCode's native `debug paths config` with its configured directory conventions as fallback. Credential files are not copied.

## Verification and compatibility

File validation is automatic. **Native loading and live delegation remain separately unverified** until exercised in the actual CLI. Cursor requires local plugin imports to be allowed; enterprise policy may block them. DelGators reports the needed native action instead of bypassing it.

| Target | Deployment | Verification in this checkout |
| --- | --- | --- |
| Codex CLI | User skill, TOML roles, marked global instructions | Windows catalog probe: 0.172.0; isolated lifecycle tests |
| Claude Code CLI | User skill, Markdown roles, marked instructions | Windows catalog probe: 2.1.128; isolated lifecycle tests |
| Cursor AI CLI | Local plugin with skill, rules, and roles | Fixture/manifest tests; live loading pending |
| OpenCode with Copilot | Native config-root skill, configured model profiles, nesting setup, marked instructions | Isolated lifecycle tests; Mac v2.4.1 configuration reload verified; live delegation pending |
| Mac Intel / Apple Silicon | Same Python implementation | Apple Silicon suite run locally; Intel execution unverified |

Unsupported native discovery formats stop and request the picker list. File validation does not certify every future harness version. Sources: [Codex skills](https://learn.chatgpt.com/docs/build-skills), [Codex agents](https://learn.chatgpt.com/docs/agent-configuration/subagents), [Claude models](https://code.claude.com/docs/en/model-config), [Cursor local components](https://cursor.com/docs/customize-cursor#what-each-surface-reads-from-your-home-folder), [OpenCode config](https://opencode.ai/docs/config/).

Preflight conservatively requires Codex 0.172.0+, Claude 2.1.128+, OpenCode 2.0.0+, and Cursor CLI help advertising plugin loading and model listing. These adapter baselines do not replace the native loading/live checks above.

~~~sh
python -m unittest discover -s tests -v
python -m compileall -q delgators_app tests
~~~

This repository does not run automated GitHub Actions builds or checks. Run the commands above locally when you want to validate changes. Tests use fake CLIs and temporary homes, never live configuration. Use [the manual trial](trial.md) for end-to-end handoff, escalation, and test-first acceptance. Live inference consumes normal account usage.
