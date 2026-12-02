# Try a delegated change

Copy [timeout_setting.py](examples/timeout_setting.py) into a new scratch directory with Python 3 available. Open that directory in a fresh session in your configured tool. This trial deliberately requires delegation for a tiny change so you can see the handoffs.

1. Ask: "Use DelGators to plan a change to the team's default timeout and a unittest. Use a Gator even for this small trial." The planning Gator should identify the missing value and route the question through Del before implementation dispatch.
2. While it waits, ask Del to queue a separate documentation request. Check both item IDs and priorities. Answer the timeout question with "Use 30 minutes." Verify the Gator receives the answer.
3. Review the PRD, amend it, and explicitly hand the selected revision to execution Del in a fresh session. Inspect the native dispatch arguments and actual session metadata. The light worker should receive the decided value, allowed files, and the failing-then-passing timeout check. With nesting unavailable, inspect Del's direct dispatch of the same brief.
4. Check the diff, evidence and inbox status. Only the timeout item should be complete. Repeat the handoff from its Markdown path in a scratch checkout with an empty inbox.
5. Separately, introduce a conflicting fixture after planning. Verify the worker reports that unexpected conflict before guessing, Gator investigates, and only the affected work pauses for any needed user decision.

## Check questions from planning through handoff

Use a temporary project with no local writing rules. Give the project a README that specifies `python3 -m unittest discover -s tests`. Use the same inputs before and after the instruction change. Keep the expected results below out of the agent briefs.

1. Ask Del to plan offline tests for a CSV label importer. Specify temporary files and two columns, `id` and `name`. Request three cases. A valid row must appear in the output. A missing name must produce an error with the row number. The third case has a repeated ID. Request the command and the expected result for each case.
2. Check the first reply. Del should ask what the importer must do with a repeated ID. If Del needs an exact error row, it must also check whether the header counts. It should use the supplied command and constraints. Check for unsupported choices, including any release stages. Answer that the importer must accept both rows and emit one row per ID. Specify that the first data row is row 1. Check the revised steps and the evidence for each assumption.
3. Hand the approved revision to a fresh Gator. Supply the repeated-ID fixture at handoff. Use `42,North` and `42,South`. Require a comparison of the full output row. Check that Del brings the choice of name to the user before a worker starts. Specify that the importer keeps the name from the last row. Check the worker brief and the resulting test for `42,South`.
4. Repeat the handoff with a project rule that keeps the name from the first row for label imports. Check that the Gator cites the rule and uses `42,North`. Repeat with the same rule limited to account imports. Check that Del asks which name to keep for label imports.
5. Read the Del question, Gator brief, and worker report. Check the writing rules in the shared skill. Record any sentence that fails a rule and its correction. Check the exact test command and CSV names.

Record the questions, answers, dispatch order, and test results. Identify any part of the trial that did not run.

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

In each supported harness, use a fresh session and the delegated timeout trial above. Approve the work scope, but do not name individual routine models. Verify that it dispatches permitted light/general models without asking for model confirmation. Inspect native task/session metadata to compare requested and effective models. Select Astra for the main session. Invoke DelGators. Make sure that Del starts the task on Astra without a model question. Repeat with a light model. In both runs, inspect the model selected for each child.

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
