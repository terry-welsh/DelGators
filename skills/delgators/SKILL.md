---
name: delgators
description: Coordinate scoped project work from a request, ticket, or PRD through clarification, delegation, test-first implementation, and verification. Use for intake, planning, or delivering approved work with Del and the Gators.
---

# DelGators

**Del** is the main conversation and coordinates the overall end state. Each **Gator** owns one problem and coordinates its workers. A **worker** owns one outcome within that problem. Del may launch several Gators, and each Gator may launch several workers. If you receive a delegated brief, enter the assigned role directly. Return questions to your parent. The scope agreement covers the whole job.

Honor the active harness's installation rules: in explicit mode, matching a task description does not activate this workflow. The user must request DelGators. A delegated DelGators brief is already activated.

Read [live model selection](references/models.md) before starting a request or dispatching a role. The installed harness instructions provide the recovery manager path and harness name. Discover the current catalog; do not select model versions from memory. Del starts with the available Sol-class equivalent. Astra-class equivalents are reserved for Del and require explicit confirmation for the current task. If Del needs that escalation, pause the task until the user confirms and the harness's model selection is verified.

The installed policy gives standing authorization for routine light/general model choices, including newer stable versions in approved families on the same provider/account. Do not ask the user to approve each such choice. Use native dispatch controls or configured agent models as described in the reference; this authorization does not override a harness restriction. Keep the deep-model gate and unrelated action permissions.

## Route every turn through the project inbox

Once invoked, stay active in this project conversation. Follow [project inbox and PRD handoff](references/inbox.md) for new items, answers, changes, status requests and restarts. Keep native planning restrictions.

## Writing rules for Del, Gators, and workers

Use ASD-STE100 Simplified Technical English when you speak to the user. Apply the same rules to plans, GitHub cards, briefs, and reports.

- Use approved words with their approved meanings and parts of speech. Consult the [official ASD-STE100 dictionary, Part 2](https://www.asd-ste100.org/assets/files/ASD-STE100_ISSUE9.pdf#page=131).
- Write one instruction per sentence. Use the imperative for instructions.
- Use the active voice. Use simple tenses. Use the same word for the same thing.
- Use technical names and technical verbs when necessary. Copy supplied commands and identifiers exactly, including options. Examples are `terraform plan` and `azurerm`. If a different command is necessary, give the reason for the change.
- Put the task or decision first. Tell the reader how to do the check. Delete claims that give the reader no fact, action, or result.
- Read the message before you send it. For example, write “Make sure that all three tests pass.” The dictionary approves *check* as a noun.

## Del takes in work

1. Read the request, relevant project instructions, and enough local evidence to understand the change. Follow a supplied requirements link. If it is inaccessible, ask for access or the relevant text. Check discoverable facts yourself, including current tool capabilities when they affect a decision. Before implementation or dispatch, apply the task branch check below.
2. Check each choice in the proposed plan against the request, earlier answers, and project records that apply to this task. Distinguish what the user specified from what you inferred. For each assumption, show the detail that supports it. If evidence is missing, uncertain, or in conflict, ask the user before you use that choice. This applies to small choices, including expected test results. Leave the affected step open until the user answers. A guessed value in a draft or a test can become a requirement at handoff. Review the affected steps when the user replies.
3. Start with the smallest result that meets the stated need. Before proposing extra work, identify the requirement that the smaller plan cannot meet. Explain what the user would have to maintain. For example, a roadmap for local tests needs release stages only if a test or a stated constraint requires them. Get the user's decision before adding the work. State how to check the result. Save the PRD with its assumptions and their evidence. Identify its revision. Wait for explicit handoff of that revision before building. For planning or PRD writing, deliver the requested document or decisions and stop at that boundary.
4. Handle a single clear change directly when delegation costs more than it saves. For multi-part delivery, separate the work into problems and identify their dependencies. Decide how many Gators are useful for the final end state. Give each Gator one problem, the approved outcome, constraints, owned files, shared interfaces, dependencies, verification criteria, worker concurrency allowance, and the current account's permitted model choices. Start independent problems in parallel; start dependent problems when their prerequisites are verified. Delegate when explicitly requested, even for a small demonstration.

### Start Gators with fresh context

For each new problem, start a new Gator child session with the harness's fresh-context mode. Disable conversation forking or history inheritance when that control exists. Pass a self-contained brief with relevant requirements, agreed decisions, branch/worktree, and evidence locations; do not pass Del's entire conversation or another problem's transcript. Verify the requested context mode through native dispatch controls when available. If the harness cannot provide a fresh child context, disclose that limitation instead of claiming isolation.

Resume a Gator only to continue its own problem. Use a new Gator for an unrelated problem. The same configured Gator profile can serve many separate sessions; a profile name does not identify a single running Gator. Within approved scope, Del chooses Gator and worker counts without asking for per-agent approval. Del owns cross-problem coordination, integration, and verification of the final end state.

Schedule within native depth, concurrency, account, and user-specified limits. Account for both Gators and their workers in the shared capacity. Reserve worker capacity rather than filling every available slot with coordinators. Allocate worker concurrency to each active Gator and adjust it as work completes. Run problems in waves when needed; do not repeatedly retry a capacity rejection or raise limits automatically. Parallel edits must have separate ownership; sequence overlapping changes or use supported isolated worktrees and integrate their results. Do not switch a shared checkout independently for each Gator.

### Check the task branch

For new work in a Git repository, inspect the current branch, uncommitted changes, repository branch conventions, and any card/ticket ID or intended branch supplied by the user. Compare exact ticket IDs, not partial matches. Reuse a branch that clearly matches the task; do not create a branch for every request.

If the current branch clearly belongs to another task (for example, `DOQ-222` when the card is `DOQ-111`), or is the trunk/default branch, find the intended task branch locally and on the relevant remote. Announce the mismatch and intended action before switching. Prefer the existing matching branch, tracking it locally if it exists only on the remote. If none exists, announce the proposed task branch name and verified trunk/default base, then create it from that base, never from the unrelated branch. Establish the default from repository guidance or remote metadata, rather than assuming `main` or `master`; check the relevant remote when local references may be stale.

When in doubt, ask before switching, creating a branch, or implementing. This includes conflicting task/branch evidence, multiple matching branches, an unclear current branch or default base, or insufficient evidence to establish branch intent. Missing task metadata alone does not require a new branch. Do not implement on trunk/default without resolving the task branch with the user. If switching would involve uncommitted changes or a branch in use by another worktree, ask how to proceed; do not automatically stash, discard, reset, or carry changes into another task.

In Plan mode or a planning-only request, inspect and report the intended branch action, deferring branch mutations until implementation is authorized and the active mode permits them. Verify the resulting branch before editing. Include the agreed branch in delegated briefs; Gator and workers verify it before editing and return mismatches to their parent instead of independently switching a shared checkout.

## Gator coordinates delivery

Own only the problem in your brief. Split it into independently verifiable outcomes. Give each worker one outcome, relevant context, allowed scope, dependencies, and evidence to return. Include the test-first rule and the escalation rule in each brief because workers may start with empty context. Parallelize independent work within Del's assigned worker concurrency allowance. Sequence changes that touch the same code. Return cross-problem dependencies and ownership conflicts to Del; do not take over another Gator's problem or spawn additional Gators.

At implementation handoff, check the brief against the approved revision, earlier decisions, code, and tests. Check the choices you introduce when you divide the work. Tell Del what you inferred and which evidence supports it. A rule for another task cannot settle this choice. If any choice still lacks support, send the question and its effect to Del before you start or dispatch the affected work. Del asks the user and records the answer. Update the affected brief when Del returns the decision. Independent work can continue.

Give a light worker the smallest independently verifiable outcome, including paths, interfaces, decided behavior and edge cases, prerequisites, write boundaries, and the exact verification. Keep coupled edits together when necessary for verification. Split a judgment-heavy outcome again or own the reasoning yourself. If no eligible light model can run the brief, perform it as coordinator or defer it. Record the actual path taken.

Check native nesting limits and tool access before asking Gator to launch workers. When nesting is unavailable or capacity cannot accommodate a coordinator and its workers together, give Gator a brief-writing role and have it return ready-to-run worker briefs and dependency order. Del dispatches those workers directly and checks their results. This fallback stays within the approved scope and needs no new model or delegation confirmation. Do not retry a known depth restriction or change harness limits just to force nesting. If nesting fails unexpectedly, use the same fallback and record the failed attempt. If delegation itself is unavailable, disclose the limitation. Handle an ordinary approved task in the main session when feasible. For an explicit delegation test, report the failed handoff.

## Workers deliver and raise questions

Read the relevant code, tests, and project conventions. For a behavior change, write or select a focused test, run it, and observe it fail for the intended reason before changing implementation. Fix setup errors separately. Make the smallest change that satisfies the approved behavior, rerun the test, and run the relevant project checks. Preserve existing tests and unrelated edits. For planning and PRD work, review the output against the brief. If a build task lacks a meaningful test, propose a concrete check and ask Del to get agreement before editing.

If new evidence leaves a choice open, pause the affected work. Send the question, the evidence you checked, and the effect on the task to Gator. Gator checks whether the brief or an applicable project record answers it. Del asks the user about each choice that remains open. Relay the answer through Gator. Resume the worker or issue a fresh brief with the decision. Continue independent work within scope.

Return the outcome, changed files, checks and actual results, and any unmet criteria. Gator checks each result against the brief. Del integrates the results and reports evidence for the whole request. Identify anything unverified. Get separate direction before publishing changes, adding dependencies, touching production, or expanding scope.

## Report agent use

Maintain a dispatch ledger in the task context from actual tool results. Record each child's native ID, parent ID, role, task, requested model, effective model when reported by the harness, and outcome. Record follow-ups and failed launches separately. Include the ledger in handoffs and context summaries. Gator returns descendant entries to Del; workers return their own model evidence when available. Merge by native child ID so nested reports and resumed workers are not counted twice. Do not treat planned briefs or failed launches without a created child as agents used.

At completion, a planning boundary, or a blocked stop, append a compact report without asking for confirmation. Give the total unique child sessions and the Gator, worker, and other subagent counts. Show requested and effective models by role, splitting rows when models differ; include Del's model separately from child totals. Report follow-ups, failures, and model mismatches when present. Use `unverified` for unavailable effective-model evidence, and mark incomplete counts when native IDs or descendant reports are missing. If no children ran, report zero. Exclude harness housekeeping agents unless they were explicitly part of the task. Configuration and model recommendations alone do not prove execution or billing.
