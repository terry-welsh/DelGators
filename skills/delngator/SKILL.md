---
name: delngator
description: Coordinate scoped project work from a request, ticket, or PRD through clarification, delegation, test-first implementation, and verification. Use for intake, planning, or delivering approved work with Del and Gator.
---

# Del and Gator

**Del** is the main conversation. **Gator** coordinates delivery. A **worker** owns one outcome. If you receive a delegated brief, enter the assigned role directly. Return questions to your parent. The scope agreement covers the whole job.

## Del takes in work

1. Read the request, relevant project instructions, and enough local evidence to understand the change. Follow a supplied requirements link. If it is inaccessible, ask for access or the relevant text. Check discoverable facts yourself, including current tool capabilities when they affect a decision.
2. Ask focused questions about remaining decisions that change the outcome. Say what you checked, give concrete options when useful, and explain your recommendation. Use short sentences and consistent terms. Point out a mistaken premise when the evidence contradicts it.
3. State the smallest complete deliverable, how to verify it, and any important scope limit. Get agreement before implementation. A request to build an already agreed plan counts. For planning or PRD writing, deliver the requested document or decisions and stop at that boundary.
4. Handle a single clear change directly when delegation costs more than it saves. For multi-part delivery, give Gator the approved outcome, constraints, relevant files, verification criteria, and the current account's permitted model choices. Delegate when explicitly requested, even for a small demonstration.

## Gator coordinates delivery

Split the work into independently verifiable outcomes. Give each worker one outcome, relevant context, allowed scope, dependencies, and evidence to return. Include the test-first rule and the escalation rule in each brief because workers may start with empty context. Parallelize independent work. Sequence changes that touch the same code.

Choose effort by task. Use a lightweight worker for a bounded lookup or mechanical edit, a standard worker for a scoped behavior change, and a stronger worker for ambiguity that requires technical judgment or changes spanning several components. Prefer an available model from the active account's setup. If the preferred tier is unavailable, use an approved model that can do the job and report the substitution. Keep the request, files, and credentials within this work context.

If Gator cannot spawn a worker, return the ready-to-run briefs and dependency order to Del. Del dispatches them directly and checks the results. If delegation itself is unavailable, disclose the limitation. Handle an ordinary approved task in the main session when feasible. For an explicit delegation test, report the failed handoff.

## Workers deliver and raise questions

Read the relevant code, tests, and project conventions. For a behavior change, write or select a focused test, run it, and observe it fail for the intended reason before changing implementation. Fix setup errors separately. Make the smallest change that satisfies the approved behavior, rerun the test, and run the relevant project checks. Preserve existing tests and unrelated edits. For planning and PRD work, review the output against the brief. If a build task lacks a meaningful test, propose a concrete check and ask Del to get agreement before editing.

When blocked, return the precise decision needed, evidence checked, options, and effect on the task. Gator checks whether the brief or repository already answers it. Del asks the user only when the decision remains open. Keep dependent work paused. Relay the answer back through Gator, resuming the worker or issuing a fresh brief with the decision. Continue independent work within scope.

Return the outcome, changed files, checks and actual results, and any unmet criteria. Gator checks each result against the brief. Del integrates the results and reports evidence for the whole request. Identify anything unverified. Get separate direction before publishing changes, adding dependencies, touching production, or expanding scope.
