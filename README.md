# Del and Gator

DelnGator brings the same working agreements to Codex, Claude Code, Cursor, and OpenCode with GitHub Copilot. Open the tool and account you use for the project and give it a request. Del investigates, clarifies decisions with you, and agrees on what “done” means. For larger jobs, Gator divides the work and verifies what workers deliver. You stay in the main conversation.

## Set up a machine

Clone this repository on your Mac or Windows machine. Open the checkout in the tool you want to configure. You can give the agent this instruction:

> Set up DelnGator for this tool and my current account using this README. Inspect existing user settings first. Install the shared skill and the two native agent definitions. Merge the marked global rules once. Preserve my existing instructions and identify any direct conflicts. Check which models this account offers and show me the local role choices. Tell me which steps require the settings UI.

For manual setup, copy the **whole** [delngator skill folder](skills/delngator) into the skills directory below. Copy the two files from the matching adapter folder into the agents directory. Create missing directories. Merge the marked block from [global-rules.md](global-rules.md) into the indicated global instructions. For Cursor, paste it into User Rules. These steps apply to local sessions.

| Tool | Global instructions | Skills directory | Copy agent definitions to |
| --- | --- | --- | --- |
| Codex | `~/.codex/AGENTS.md` | `~/.agents/skills/` | [Codex files](adapters/codex) → `~/.codex/agents/` |
| Claude Code | `~/.claude/CLAUDE.md` | `~/.claude/skills/` | [Claude files](adapters/claude) → `~/.claude/agents/` |
| Cursor editor | Customize → Rules → User Rules | `~/.cursor/skills/` | [Cursor files](adapters/cursor) → `~/.cursor/agents/` |
| OpenCode v2 with Copilot | `AGENTS.md` in the OpenCode config directory | `skills/` inside that directory | [OpenCode files](adapters/opencode) → `agents/` inside that directory |

`~` means your home folder. In native Windows PowerShell use `$HOME`, for example `Join-Path $HOME '.claude/agents'`. Use the configured directory if your client overrides its default. Run `opencode debug paths` for the actual OpenCode config path on either OS. If a compatible skills directory already supplies the same skill, reuse it and keep one active version. Start a fresh session after setup. Ask the agent to load the skill and identify the two available roles.

After pulling updates, repeat setup. Replace only the DelnGator block and its named files, comparing any local model settings first. To remove it, delete that block and the installed DelnGator skill and agent files. Keep the portable checkout free of credentials, client tickets, and project state.

## Choose models within each account

Select a strong reasoning model for **Del** in the main session. Pick a Sol-class model for **Gator**. Give workers a lightweight model for lookups, a standard model for scoped edits, and a stronger one for difficult reasoning. Astra, Sol, Terra, and Luna are examples of relative capability. Use model IDs that the current account actually offers. In OpenCode select the GitHub Copilot provider for this work context.

The supplied files leave the model field open for setup. Use the tool's picker or model list to verify availability. Record the actual role-to-model mapping in your local DelnGator rules. Pin Gator locally using `model = "…"` in its Codex TOML or `model: …` in the other tools' Markdown frontmatter. OpenCode uses the full provider/model ID. Where the launcher supports it, request the mapped worker model when dispatching. Otherwise copy the worker definition locally as `delngator-worker-light`, `delngator-worker-standard`, or `delngator-worker-strong`, adjusting the filename, internal name where present, and model. Gator selects the matching definition. Multiple tiers can share one model. Use the active subscription throughout.

OpenCode v2 defaults to one level of delegation. To enable Del → Gator → worker, merge `"subagent_depth": 2` inside the existing `experimental` object of your OpenCode config (create the object if absent). This is an experimental setting. The included Gator role allows dispatch to the DelnGator worker names. In any client where nesting is unavailable, Gator returns briefs to Del for direct dispatch. [OpenCode configuration](https://opencode.ai/docs/config/) · [Codex agents](https://learn.chatgpt.com/docs/agent-configuration/subagents) · [Claude Code agents](https://code.claude.com/docs/en/sub-agents) · [Cursor agents](https://cursor.com/docs/subagents)

## Try it

Start with ordinary language, such as “Help me turn this request into a PRD” or “Fix the date filter described in this ticket.” You can also say “Use DelnGator.” A PRD can be input to the same intake process. Confirming a build scope lets Gator execute its tasks until the criteria pass or a decision needs you.

Use the [manual trial](trial.md) to check question escalation and test-first delivery in each tool.
