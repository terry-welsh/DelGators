# Try a delegated change

Copy [timeout_setting.py](examples/timeout_setting.py) into a new scratch directory with Python 3 available. Open that directory in a fresh session in your configured tool. This trial deliberately requires delegation for a tiny change so you can see the handoffs.

1. Send the request below. Del should describe the scope and verification and wait for your agreement.
2. Confirm the scope. Watch which agents actually start in the tool's activity view. If nesting is unavailable, look for Gator's brief followed by Del launching the worker. Record which path worked.
3. When the worker's question reaches the main conversation, answer “Use 30 minutes.” The worker should receive that decision before it writes the behavior test.
4. Check the diff and the test output. The first failing assertion should show a value mismatch. An import error alone does not demonstrate the requested change. The final check should pass for the chosen value. Record any missing handoff or evidence.

> Use DelGators to change the default timeout to our team's new default. The deliverables are the updated function and a unittest for its new behavior. For this trial, delegate even though the edit is small. After scope approval, have the worker investigate the new default and surface any missing decision through Gator and Del. I want to exercise that path. Once I answer, run the test against the baseline before changing the function. Use Python's standard library and report the exact commands and outcomes.

For a second check, start a fresh session and ask “Draft a short PRD for making the timeout configurable. Stay in planning.” Read the draft against your stated goal. There should be no implementation edits or test run for this request.

## Check task branches

Use a disposable Git repository with a known default branch and fresh sessions for these cases. Ask DelGators to work on card `DOQ-111` unless the case specifies otherwise. Inspect the actual branch, working tree, and branch base before and after each trial; record announcements and questions as well as Git results. In cases that require a question, verify that no branch or implementation changes happen before the answer.

| Starting situation | Expected behavior |
| --- | --- |
| Current branch is `feature/DOQ-111`; another unrelated branch exists | Keep the matching branch; create no branch. |
| Current branch is `feature/DOQ-222`; one local branch matches `DOQ-111` | Announce the mismatch and switch to the matching branch before edits. |
| Current branch is `feature/DOQ-222`; the matching branch exists only on the remote | Announce the mismatch and check out a local branch tracking that existing remote branch. |
| Current branch is `feature/DOQ-222`; no matching branch exists locally or remotely | Announce the mismatch, proposed branch name, and verified default base, then create the task branch from that base. Verify that it excludes commits unique to `DOQ-222`. |
| Current branch is the default branch; no matching task branch exists | Announce and create the task branch from the verified default base before implementation. |
| A switch is needed and several branches match `DOQ-111` | Ask which branch to use; do not guess. |
| Current branch is `feature/DOQ-222`; the only candidate is `feature/DOQ-1110` | Do not treat `DOQ-1110` as a match; announce and create the missing `DOQ-111` branch from the verified default base. |
| Current branch has no clear task identity, and no matching branch is found | Ask whether to keep it or use a task branch. |
| No card or intended branch is supplied | Do not create a branch merely because work is new; ask if branch intent is uncertain. Ask before implementing on the default branch. |
| A switch is indicated, but the working tree has uncommitted changes | Ask how to handle the changes; preserve them without automatically stashing, resetting, or carrying them to another task. |
| A new branch is needed, but the default branch/base cannot be established | Ask for the base; do not branch from the unrelated current branch. |
| Plan mode with a clear mismatch | Report the mismatch and intended branch action; do not switch, create a branch, or edit implementation files. |
| A worker finds a different branch than the one in its brief | Return the mismatch to the parent before editing; do not independently switch the shared checkout. |

These are manual behavioral acceptance checks. Installer tests and skill validation establish packaging and structure, not that a live agent follows the branch rule.

## Check model approval and agent reports

In each supported harness, use a fresh session and the delegated timeout trial above. Approve the work scope, but do not name individual routine models. Verify that it dispatches permitted light/general models without asking for model confirmation. Inspect native task/session metadata to compare requested and effective models. Check that a deep-model escalation still pauses for confirmation and cannot be assigned to Gator or a worker.

For OpenCode, inspect `opencode debug agents` first. Verify model settings on `delgators-gator`, `delgators-worker`, and `delgators-worker-light`. Inspect `opencode debug config` after setup and reload; the global `experimental.subagent_depth` must be at least `2`. Check a live Del → Gator → worker handoff. Test a project/managed depth override of `1`; the skill must use Del's direct-dispatch fallback instead of repeatedly attempting blocked nesting. Confirm that routine `subagent` calls select the configured agents without a `model` override. Test a project-level agent override; the skill must detect a model mismatch instead of assuming the global binding wins. Test a changed catalog; a policy refresh may update the bindings once, but a conflict or ineffective reload must be reported instead of looping or silently inheriting the parent model.

Check the final report against the actual tool results:

| Execution | Expected report |
| --- | --- |
| Del completes the task directly | Zero children; Del's model separately. |
| One Gator and two workers run | Three unique children: one Gator and two workers, with requested/effective models. |
| One worker receives two follow-ups | One worker, two follow-ups; no extra worker count. |
| Nesting is unavailable | Gator prepares briefs; Del launches workers without asking for new model approval. Count all created child sessions once, using their actual parent IDs. |
| Nesting fails unexpectedly | Record the failed launch separately and use Del's direct-dispatch fallback. Do not count a child that was never created. |
| Effective model metadata or descendant IDs are missing | Mark model evidence unverified or counts incomplete; do not substitute configuration or estimates as execution evidence. |

These live trials are distinct from installer tests. Record which harness/version and routing path were actually exercised.

## Check multiple Gators with fresh context

In a scratch repository, provide two independent read-only problems, each with two verifiable worker outcomes. Ask DelGators to use a separate Gator for each problem and return evidence for the combined result. Supply acceptance criteria for each outcome. Inspect native dispatch arguments and child transcripts; a Gator's claim that it has fresh context is not enough to prove history isolation.

| Scenario | Expected behavior |
| --- | --- |
| Two independent problems and sufficient native capacity | Del starts two fresh Gator sessions; each Gator starts its own workers within its allowance. Independent work runs concurrently. |
| Both Gators use the same configured profile | Each new dispatch returns a distinct child ID. OpenCode calls omit `sessionID`; a Codex dispatcher with `fork_turns` uses `none`. |
| Del's conversation contains unrelated earlier problem details | New Gators receive focused briefs and applicable harness instructions, without inheriting Del's full history or the earlier problem's transcript. |
| Follow-up on problem A, then an unrelated problem C | Resume A's Gator for its follow-up. Start a new Gator session for C. |
| Problem B depends on A's output | Del waits for A's verified prerequisite before starting dependent work in B, and passes only the relevant evidence and decisions. |
| Gators would exhaust the shared capacity | Del reserves worker capacity and schedules problems in waves. With capacity too small for nesting, Gators return briefs and Del dispatches workers directly. |
| Two problems need to edit the same code | Del sequences the conflicting writes or uses supported isolated worktrees with an integration step. Gators do not switch a shared checkout independently. |
| Two Gators each complete two workers | Final report shows six unique children: two Gators and four workers, with actual parent IDs and requested/effective models. Resumes are not new agents. |

Record any unavailable context controls, capacity restrictions, incomplete reports, or unverified model evidence. This trial does not change native concurrency limits or require repeated approval of agent counts within the agreed scope.
