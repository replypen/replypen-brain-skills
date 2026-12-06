---
name: brain-simulate
description: "Measure how well a ReplyPen brain behaves today: replay representative, deliberately hard real inbound cases through the production prompt API (`rp ask --simulation`), grade each draft against the human's historical reply on content and tone, and render a self-contained HTML report with run-trace links and copy-paste steering prompts. Use for 'how good is the brain now', a before/after check of a dev/* brain branch, to find which cases are blocked on grounding vs brain/persona gaps, or to PROVE a brain fix on a seeded fixture dossier when the real thread is retention-scrubbed or its record already changed (fixture cases with deterministic action/draft checks). Also old-vs-new on real stored email/chat runs (`ab.py`): is a brain/prompt change better, worse or the same beyond run-to-run and judge noise."
---

# brain-simulate — replay real cases, grade the drafts, steer the brain

Run from a project or tenant brain checkout. Where [`brain-ask`](../brain-ask/SKILL.md) validates
one question and [`brain-fleet-report`](../brain-fleet-report/SKILL.md) judges yesterday's real
traffic, simulate replays a **chosen set of historical cases** so the same cases can be re-run after
a brain change and diffed. Python replays and renders; **you select, judge and recommend**.

Every replay is a real production run, always `--simulation`: real brain and grounding, nothing
executes, journals or lands in a mailbox ([docs/side-effects.md](../../docs/side-effects.md)).

**Privacy.** Cases are real customer mail. Cases, bundles, scores and the HTML stay under one
gitignored scratch root (the script refuses one `git check-ignore` does not ignore) and never enter a
tracked file; recommendations describe patterns, not quotes.

Honest scoring: a case the brain can only answer with one precise question or a handover (no DB, no
write path yet) is a **valid outcome**, `blocked-on-grounding` with a high routing score, not a
failure. The report separates those from brain/persona gaps.

> [!TIP]
> **One real failing run?** `rp ask --replay-run <run id> --brain-ref dev/<branch>` reruns that exact
> stored email as a simulation and diffs it with the original. This skill is for a *set* of cases.
>
> **Real case gone** (retention-scrubbed, record already changed)? Replay a
> [fixture case](#fixture-cases) against a seeded dossier.

## Map

- `scripts/simulate.py` — `acquire | plan | select | run | score | report`; usage in its module
  docstring and `--help`. Every subcommand is re-entrant per case (`--force` to redo).
- `scripts/ab.py` — old-vs-new on real runs ([below](#old-vs-new-on-real-runs-abpy)).
- Prompts: [`selection`](templates/selection-prompt.md) · [`judge`](templates/judge-prompt.md) ·
  [`recommendations`](templates/recommendations-prompt.md) · [`ab-judge`](templates/ab-judge-prompt.md).
- Scratch: `.replypen/simulate/<tag>/` (`--tag` or `--scratch`); `runs/`, `judge/`, `scores/` are keyed
  by ref. `.replypen/simulate/history.jsonl` keeps one trend line per (tag, ref).

```bash
SKILL=<absolute path to skills/brain-simulate>
SCRATCH=.replypen/simulate/<tag>            # <tag> = local label, e.g. hs-2026-09
SIM="uv run --no-project python $SKILL/scripts/simulate.py --scratch $SCRATCH"
```

## Workflow

### 1. Acquire candidates → `cases.json`

`$SIM acquire --source helpscout|harvest|manual [--append]`:

- `helpscout --pages <dir|glob>`: Help Scout conversation JSON pages (`/conversations?embed=threads`),
  e.g. the `raw/hs-page-*.json` that `brain-helpcenter-suggestions/scripts/collect.py:hs_pages` spills.
- `harvest --corpus <file|dir>`: a v3 corpus from `rp project corpus download`
  ([brain-harvest/acquire.md](../brain-harvest/acquire.md)).
- `manual --cases <json>`: hand-written what-ifs and [fixture cases](#fixture-cases).

Agent-first threads, threads without a human prose reply and internal test chatter are dropped;
`acquire.json` says how many and why.

### 2. Cherry-pick → `selection.json`

`$SIM plan --seed 7 --target 10`, then read `candidates.md` and the brain's
`notes/mailbox-patterns.md` (if any) and choose per
[`templates/selection-prompt.md`](templates/selection-prompt.md): cover the type distribution, half or
more deliberately hard, no FAQ one-liners. Persist with `$SIM select --pick 'ID|type_tag|difficulty|reason'`.

### 3. Run → `runs/<ref>/`

```bash
$SIM run                                   # main
$SIM run --ref dev/<branch>                # a pushed candidate; add --mirror-ref <repo>=dev/<branch> for a mirror change
```

Multi-turn inbound is embedded oldest-first in one question: `--session` does **not** replay prior
turns ([brain-ask](../brain-ask/SKILL.md#simulating-a-customers-follow-up-reply)). Keep `--parallel`
low (capped at 3): the box serves live mail too.

### 4. Score → `scores/<ref>/`

`$SIM score [--ref …]` writes one judge bundle per case. You are the judge (your session, no
production LLM spend): read each `judge/<ref>/<case>.md` with
[`templates/judge-prompt.md`](templates/judge-prompt.md) and write `scores/<ref>/<case>.json`; then
[`templates/recommendations-prompt.md`](templates/recommendations-prompt.md) → `recommendations.json`;
then `$SIM score --validate`. Many cases → one bundle per subagent, never the whole scratch dir.

### 5. Report → `report.html` + `report.md`

`$SIM report [--ref dev/<branch> --compare main]`. Self-contained HTML for the owner (worst-first cases
with run-trace links, recommendations with copy-paste prompts); `report.md` is the agent twin. Hand
over the path or attach it to a ticket; never commit it.

### 6. Iterate

Change the brain on `dev/<branch>` (or a persona setting), push, `run --ref`, judge, `report --ref
dev/<branch> --compare main` for the per-case delta. Promote through
[`brain-publish`](../brain-publish/SKILL.md) when the delta holds. Grounding recommendations become a
support request, not a brain edit ([docs/support-boundary.md](../../docs/support-boundary.md)).

## Old vs new on real runs (`ab.py`)

Is the candidate better, worse or the same, beyond noise? Replays real stored runs (email or chat) on
both arms, N reps each, and a blind, position-swapped judge panel decides on a pre-registered rule.
Read [docs/ab-eval.md](../../docs/ab-eval.md) first (protocol, noise floor); commands in `ab.py --help`.

```bash
AB="uv run --no-project python $SKILL/scripts/ab.py"
$AB run     --scratch "$SCRATCH/ab" --cases ids.txt --arm main= --arm 'cand=--brain-ref dev/<branch>'
$AB collect --scratch "$SCRATCH/ab"
$AB metrics --scratch "$SCRATCH/ab" --a main --b cand    # gates first
$AB pack    --scratch "$SCRATCH/ab" --a main --b cand --plants 4
#   pack-1.md / pack-2.md (labels swapped) → one FRESH judge session each, two model families,
#   templates/ab-judge-prompt.md → cmp-main-cand/judge-<judge>-<1|2>.jsonl
$AB verdict --scratch "$SCRATCH/ab" --a main --b cand --margin 0.15 [--null <cmp-a1-a2 dir>]
```

Inconclusive → `run --reps 2` on all cases, never re-run only the losers. A-vs-A null: `--arm a1=
--arm a2=` once per case set.

## Fixture cases

A **synthetic**, committed manual case aimed at a **seeded dossier** (a fake customer with a known
record in the project's demo tenant, created by a project-side seed script). Same pipeline, plus
`tenant` (the demo tenant), `from` (the fixture customer's email, so grounding finds them) and
`expect` (deterministic checks, graded at `run` and re-graded at `score`/`report` without re-running;
allowed keys: `simulate.py:expect_problems`).

```json
"expect": {
  "actions": [{"slug": "cancel_subscription", "description_matches": ["€\\s?25\\b"]}],
  "only_listed_actions": true,
  "draft_matches": ["attest"], "draft_forbids": ["korting"],
  "outcome": "draft", "decline_kind": "none"
}
```

Gotchas not obvious from the schema:

- Regexes are case-insensitive. `actions: []` asserts *no* proposal. Action params are hash-only on
  the API, so amounts are matched on the preflight preview (`description_matches`).
- `decline_kind` (read from the run's `reply` event) pins apart "draft", "plain decline" and "identity
  stop"; `a|b` accepts either. A simulation turns an auto lookup action into a proposal, so a stop
  after a live lookup reads `identity_lookup_unavailable`.
- A failed check caps the judge verdict below `pass`.

Write one when the done-when needs a state the real record no longer has, for any action-proposal
behaviour, and for every rule that should hold for *all* tenants (an overlay-only rule needs a fixture
in that tenant). Keep the dossier pristine: simulations never execute, and the seed script resets it.
Commit fixtures in a run-excluded path (e.g. `_internal/simulate/`); scratch output stays gitignored.

## Related

[`rp-debug`](../rp-debug/SKILL.md) on any run link that looks like a host issue ·
[`brain-dream-cycle`](../brain-dream-cycle/SKILL.md) for feedback-driven consolidation ·
[`local-brain-work`](../local-brain-work/SKILL.md) for the edits the prompts ask for.
