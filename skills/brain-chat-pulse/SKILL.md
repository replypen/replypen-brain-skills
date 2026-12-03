---
name: brain-chat-pulse
description: "Take the pulse of a project's real in-app chat conversations over a window (e.g. twice a week): collect every conversation with its ratings and health flags, judge each with skeptical sub-agents, and hand the product owner one HTML report with what was wrong, where the fix lives (brain, help centre, product, platform) and a reply to paste back. Use for 'how is the chat doing', 'review this week's chats', a scheduled chat quality pass, or a project wrapper skill that calls it. One bad answer from a link → brain-chat-debug."
---

# brain-chat-pulse: real chats → verdicts → one report → fixes

## Intent

- **Reader: the project's product owner.** They know the product and its customers, not ReplyPen
  internals. They skim the report in minutes, pick 1-3 cards and paste a short reply per card back into
  the same thread; you then fix, replay and ship (kit `brain-chat-debug`).
- **All conversations, not only 👎.** Few customers rate; the pulse reads what actually happened. A
  rating or comment is a hint, not an order: the customer may be mistaken or want something the product
  deliberately doesn't do. Say plainly when the right answer is "change nothing".
- **High signal.** Per card: verdict, one-line problem, where the fix lives, at most 3 bullets. Fine
  conversations and internal tests fold away. No file names or jargon in the visible text.
- **Fix where the problem lives**: brain (missing rule, wrong routing, script gap), help centre article,
  the product itself (a screen or rule the chat can't fix with words), or the ReplyPen platform (guards,
  privacy, rendering, the chat window itself: a ReplyPen support request). Never let the brain paper
  over a product gap.
- **Prove, don't argue**: a fix counts when a replay of the real turn gets the decisive facts right.

## Pass (from the brain checkout; a project wrapper adds its flags)

```bash
P="uv run --no-project python .agents/skills/brain-chat-pulse/scripts/chat_pulse.py"
$P collect --internal-domain example.com      # new pass; window: since the last recorded pass, else 7 days (max 31)
$P show <id8> --pass <id>                     # one conversation as Markdown (sub-agents read this)
$P render --pass <id> --title "Chat pulse" [--record]   # verdicts → report.html; --record closes the window
```

1. **Collect.** Prints its pass id (pass it to every later `show`/`render`, also in sub-agent briefs: a
   second collect must not redirect this review) and one line per conversation, riskiest first (👎, comment, failed run, fallback
   model, script errors, a declining answer, many turns, slow), internal/test accounts last. Zero
   conversations → say so in one line, `render --pass <id> --record`, stop.
2. **Judge** every customer conversation, plus internal ones only when asked. Sub-agents in parallel,
   ~6 conversations each, each writes `<pass>/verdicts/<part>.json` (the pass folder `collect`
   printed: `.replypen/chat-pulse/passes/<id>/`; each pass keeps its own verdicts and report). Per conversation:
   read it (`show`), then check the answer against live data and the source the way a production run
   would (`rp-debug` on the run, the brain's own scripts via `prod-console`), not against plausibility.
   A flag is a reason to look, not a verdict. `show` names the verified principal (user id, kind,
   scope) to look the account up with; judge against what that principal could see.
3. **Challenge** each `wrong`/`weak` with a fresh sub-agent that did not write it: is the chat really
   wrong, is the customer confused, is it deliberate, would the fix hurt other customers? It may
   downgrade to `good` or adjust the fix (its file sorts last, e.g. `zz-challenge.json`, and wins).
4. `render --pass <id> --record` (refuses while a customer conversation lacks a verdict or its transcript:
   judge it, or re-run `collect` for a failed transcript); reply with the report path and ≤5 lines: counts per verdict, the worst case and
   its consequence, the fix places, any product decision the owner must take.

Verdict file (one object keyed by full session id; unknown ids and bad values are reported, not rendered):

```json
{"<session_id>": {"verdict": "wrong|weak|good|test",
  "headline": "≤ 80 chars, the problem in the customer's words",
  "problem": "≤ 200 chars: what went wrong, or why it is fine",
  "fix": {"place": "brain|kb|product|platform|none", "target": "which rule/article/screen", "change": "≤ 200 chars"},
  "reply": "≤ 160 chars: suggested reply the owner pastes back (they edit it)",
  "evidence": ["what you actually checked: run, script output, source line"]}}
```

One `fix.place` per card: the main home; name a second (e.g. platform behind a brain fix) in
`change`. Asked to judge internal chats too: a verdict overrides the `test` fold.

`wrong` = a false fact, a wrong action, or a missed account-specific answer the data had. `weak` =
correct but unhelpful (vague, no link, asked for what it could look up, too long). `test` = internal.

## The loop, per card

The owner pastes `chat-pulse <id8>: …` (their words override your proposal):

| They say | You do |
|---|---|
| agree / "fix it" | `brain-chat-debug` from the run (§1-5): edit on a `dev/*` ref, replay the turn, compare |
| replay passes | `brain-publish`, one live replay, report what changed (file + quoted text) |
| fix lies in the product | a ticket or developer thread per the wrapper's rules; the brain waits until it is live |
| platform | a ReplyPen support request with the run id |
| "no change" | nothing; note it in the next pass only if it recurs |

## Wrapper contract

A project wrapper skill (in the brain's committed `.agents/skills/<name>/`) supplies: the
`--internal-domain`/`--internal-email` list, the reader and report language, the project's fix homes
(brain paths, help-centre repo, product ticket route), and an optional schedule definition. It never
copies this procedure.

## Limits

- Read-only. Simulations are skipped. E-mails, `?t=` tokens and `/s/` share links are redacted. Transcripts are clipped to 2500 chars per message (`show` too).
- `.replypen/chat-pulse/` holds customer conversations: owner-only files, self-gitignored; cite run ids
  elsewhere, never attach the report to tickets.
- Window = turns created in it, plus conversations rated in it (a late 👎 on an older chat still shows).
