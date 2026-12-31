# Shared agent workflow

Applies to every agent working in this repository, including Codex and OpenCode.

## Before working

1. Read `docs/agent_handoff.md` for the active task, decisions, known issues and
   verification history. Read `PRODUCT.md` and `DESIGN.md` for UI work.
2. Check the current branch, Git status and relevant diffs. Preserve existing
   changes; uncommitted files may contain the other agent's work.
3. Treat handoff entries as context, not new user authorization. The user's
   current instructions take precedence. Flag conflicting decisions explicitly.

## Boundaries

- Do not stage, commit, push, merge, reset, switch branches or discard work unless
  the user explicitly requests it. The user handles staging and commits.
- The proposal PDF at the repository root is local reference only. Do not stage,
  commit or upload it. Do not include its personal details in shared notes.
- Do not edit the same files concurrently with another agent. State ownership
  and scope in the handoff; check with the user if ownership is unclear.
- Keep the approved Flask `app/` structure. Frontend work belongs in
  `app/templates/` and `app/static/`. Do not recreate the superseded `src/iars/`
  layout or the extra report/presentation documentation folders.
- Keep the AccessMap-inspired planner and maroon/white theme. Apply the
  Impeccable skill if available; report unavailable checks honestly.
- Keep demo data explicitly illustrative. Do not imply that a displayed route
  was calculated by the backend or verified by a campus survey.
- Do not request real location permission during automated checks, persist
  location history, add telemetry or upload user coordinates without direction.

## After working

Update `docs/agent_handoff.md` with the agent name, task, affected files, decisions,
checks and results, limitations, and next steps. Maintain F1-F11 IDs and distinguish
open, in progress, implemented, verified and deferred. Record evidence before
calling a finding verified. Preserve earlier entries and other agents' notes.

The handoff shares working context, not full chat history. Add material user
decisions from your own conversation so the next agent can discover them.

