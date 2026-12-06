---
name: brain-fleet-report
description: "Investigate daily fleet evidence and publish technical/owner review queues. Use for fleet reports, dagrapport, or what to fix today."
---

Collect → drill → judge → validate → publish in the brain. Read
`_internal/fleet-report/OVERLAY.md`, [overlay.md](overlay.md), [schema](report_schema.md) and
[evidence semantics](evidence.md). Requires `rp` login; operator DB uses
`RC_HOST_CHECKOUT` (default `~/code/replypen/replypen`); DB scripts accept `--dsn` for tests.
Investigation never runs actions, sends or `rp ask`. Python helper proposals use isolated
[helper prototypes](helper-prototype.md); other implementation waits for a decision.

```bash
FR="$PWD/.agents/skills/brain-fleet-report"
uv run "$FR/scripts/collect.py" --date YYYY-MM-DD
# Read OUT/digest.md; drill evidence.
uv run "$FR/scripts/drill.py" --date YYYY-MM-DD --run RUN_ID
# Write OUT/report.json; copy collector kpis/manifest verbatim.
uv run "$FR/scripts/validate.py" "$OUT/report.json" --evidence "$OUT/evidence.json"  # --kpis/--manifest too
uv run "$FR/scripts/publish.py" "$OUT/report.json" --write
```

Publishing refuses before any write when the review-queue columns are missing
(`queue_db.require_schema`); use `--dsn` locally then. Print the owner/technical review URLs. Members use their project sessions; tenants
use tenant owner sessions; technical twins remain on project sessions. No ClickUp. After a human decision, use
the host checkout's `.agents/skills/review-implement/SKILL.md`: commit, ship, production-test.

1. Require an actionable remedy/decision or bounded investigation. Recovery/by-design is context;
   zero findings is valid.
2. Rank findings; one remedy per finding, stated once. Headlines add context.
3. Reuse Postgres prior signatures exactly; otherwise stable `<kind>:<slug>`.
4. `unchanged` inherits text/ask/prompt; counts alone do not. `changed` supplies full fields
   and delta. Owner/both supply 1–4 real options, including unchanged.
5. Fixes name diagnosed edits; investigations name checks/stop/output. Open every target path today.
   Prototype Python helper fixes/new capabilities while judging ([helper-prototype.md](helper-prototype.md)).
   Decisions authorize merge/ship; implementation owns final production verification, at most two
   fix/ship/test rounds.
6. Owner = reachable task, in the owner language (digest "Owner language" line; never assume
   Dutch), named recipient. Use the overlay's Owner reach; shared findings need a distinct owner
   ask. Asks about one tenant (FAQ/profile/master data included) use tenant scope; project scope is
   for asks crossing tenants. Ask/option wording and verbatim evidence excerpts:
   [schema guide](report_schema.md#owner-cards).
7. Read every available manual feedback comment before ranking. Group repeated corrections, including
   terminology and reply style: an explicit instruction needs implementation, not another owner
   question. Record each theme as queued, already covered (with evidence), or deferred with reason
   in OUT/feedback-disposition.md; do not equate a low score without a comment with a diagnosis.
   Keep feedback received after the run window labelled separately. Check preserved decisions
   before asking again. Aim ≤5 expanded technical, ≤4 owner findings; counters own numbers.
8. Honour DB decisions: accepted/noise reopen only on retest trigger; later after its date; post-fix
   sightings become regressions. Unpublished runtime drift needs a remedy; tooling drift stays parked.
9. First names only; no credentials/contact details. Prompt run URLs are canonical and token-free.
