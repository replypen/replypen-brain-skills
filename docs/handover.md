# Chat handover — writing `HANDOVER.md`

When a chat cannot finish, or the user asks for a person, the agent hands the case to the project's
humans. The host owns the generic part; the brain says only what a handover means for this project.

| Who | Owns |
|---|---|
| **Host** (chat runs only) | A short floor in the prompt: hand over when asked or stuck, ask only for what is missing, the card is the consent, say "passed on" only after `ok`, once per chat, staff-only facts in staff-only params. Turned on when the chat catalog offers a handover route. Never on mail, intercom, compose or dashboard chat: there the agent already writes to staff. |
| **Action manifest** | The route itself: `purpose: handover` + `surfaces: [chat]` (a `runtime: host` mail handover with a `handover:` block is a route on its own). Params, confirm card, verified reply address, rate limit. |
| **`/brain/HANDOVER.md`** (optional) | Project semantics: destination, when (and when not), the context staff need, wording before and after the card. Wins over the host floor where they conflict. |

Absent `HANDOVER.md`, the host floor plus the action's `description` and param descriptions carry the
handover. Add the file once the project has rules the floor cannot guess.

## The file

Root of the project brain, read on demand (the host names it in the handover paragraph):

```markdown
---
surfaces: [chat]
description: Chat cannot finish or the user wants a person - when to call <action>, what to gather, what to say after the card.
---

# Handover: <destination in one line>

## When
- The user asks for a person: right away, even mid-diagnosis.
- Stuck after trying: <project blockers: money, deletion, suspected bug, data chat cannot see>.
- Not for: <what chat must still solve itself>.

## Gather first
Only what staff need and you do not have yet: <e.g. the affected record, the error text>. One question, then call.

## What goes where
- Customer-visible params (<subject/question/title>): only what the user could have written.
- Staff-only param (<staff_context>): what you checked, ids, why chat stopped, next step.

## After the card
- Done → <receipt line, in the user's language>; never promise a response time.
- Failed → say so, offer the card once more; still failing → <fallback contact>.
- Declined → keep helping.
```

## Rules of thumb

- **Deltas only.** Do not repeat the host floor; write what differs (e.g. "several tickets per chat are
  fine when the topics differ" overrides "once per conversation").
- **Cannot override the boundary.** Chat-only, the confirm card, `from_claim` reply addresses and
  `audience: staff` params are enforced by the host whatever the file says.
- **One route, one file.** No handover prose in `AGENTS.md`, a skill and the action description at
  once: `AGENTS.md` routes to `HANDOVER.md`, the action `description` keeps one decision line.
- **Ticket routes:** a ticket body the requester can read is customer-visible; put private findings in
  a staff-only param or leave them out.
- **Keep it short** (≤3 KB): it is read on the turn the agent considers a handover.
