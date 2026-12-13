---
name: brain-hygiene
description: "Monthly whole-brain hygiene pass for a ReplyPen brain: prune and clean up so the brain talks in north star terms (intent + the exact values a literal reader needs) instead of piles of case patches, join duplicate helpers in the Python, and prove behaviour did not change (baseline, themed commits on a dev ref, replay, rollback). Use for 'monthly hygiene', 'prune the brain', 'clean up the brain', 'north star', 'duplicate helpers', 'brain too big', 'brain contradicts itself'. Not the per-commit git gate (brain_hygiene.py) and not learning from runs (brain-dream-cycle)."
---

# brain-hygiene — the monthly pruning pass

`brain_hygiene.py` is the per-commit git gate on changed files; this skill is the periodic whole-brain
pass. [`brain-dream-cycle`](../brain-dream-cycle/SKILL.md) adds what runs taught; hygiene removes what
no longer earns its words. Each step links the skill that owns the mechanics; this file owns the order
and the stop rules.

## North star

A brain is read once, literally, by a smaller model. Every line must change what a run does. Hygiene
removes what does not, and replaces piles of case patches by the intent that produces them, without
changing what correct runs do. North star is not vague: keep the exact flag, value, wording and
threshold a literal reader needs ([brain-writing](../../docs/brain-writing.md)).

**Two passes, different data.** The structure pass (inventory + reading the brain) needs no customer
data. The evidence pass (helper usage, replays, simulation) reads real runs: run it under whatever data
terms your organisation requires for customer content, and carry only counts and verdicts back.

## 0. Scope and ownership

- One brain per pass. A shared layer (mirror, tenant overlay source, this kit, the host prompt) has
  exactly one writer: its owner's pass. From a consuming brain you write a short proposal list for the
  owner; you never edit the shared layer.
- Brain text that restates the host prompt is deleted brain-side, not argued
  ([Production Prompt Boundary](../../docs/brain-model.md#production-prompt-boundary)).
- Sync first ([brain-git-sync](../brain-git-sync/SKILL.md)); leave others' uncommitted work alone.

## 1. Baseline before the first edit

```bash
INV="$PWD/.agents/skills/brain-hygiene/scripts/inventory.py"
uv run --no-project python "$INV" [--usage <usage.json>] [--compare <last month's inventory.json>]
#   → .replypen/hygiene/<today>/inventory.md (ranked shortlists) + inventory.json
```

Read-only; layers = the brain plus each `[mirrors]` checkout on disk (flagged `shared`). The shortlists
are hints for the judge, never verdicts. Then, still before any edit:

- gates green: `brain_test.py` and `brain_lint.py` ([local-brain-work](../local-brain-work/SKILL.md));
- the behaviour set you will replay after: representative recent runs per channel and the top topics
  ([brain-simulate](../brain-simulate/SKILL.md) cases, the [triage eval](../brain-triage-eval/SKILL.md)
  corpus, the brain's own fixtures);
- helper usage: `usage.py` ([helper-devloop § Live usage](../brain-helper-devloop/SKILL.md#live-usage--which-helpers-do-real-runs-execute)),
  passed to `inventory.py --usage` so launch counts sit on the module rows;
- note the base commit (`inventory.json` records each layer's `head`): that is the rollback point.

## 2. Judge (the strongest model you have; this is the thinking step)

Per area, write its intent in 1-3 sentences first. Then sort every rule, paragraph and helper:
**keep · rewrite as intent · merge into the one home · move** (mirror, KB, tenant profile, persona,
triage, action guard; [what lives where](../../docs/brain-model.md#brain-versus-external-context))
**· delete**.

Delete or collapse when it:

- restates the host prompt or another doc (inventory "Repeated text"; brain restating the mirror first);
- is history: dates, "used to", run hashes, who/when stamps (inventory "History smells");
- patches one run that the area's intent already covers;
- routes to a file that does not exist or nobody opens (inventory "Dangling", "Orphans");
- uses emphasis instead of a reason (inventory "Emphasis density").

Never prune on style: safety and write guards, tenant and principal boundaries, money and legal rules,
action preflight conditions, literal customer-facing wording, anything an eval case pins. A rule whose
reason is unknown: `git log -S '<phrase>'` and `_internal/` before deleting; still unknown and risky =
keep it and list it. Startup load (`AGENTS.md` + hard-loaded docs) is judged against its
[budget](../../docs/brain-model.md#startup-context-budget); moving a rule out keeps it reachable.

## 3. Python

- Join duplicates into the one seam the layer already has (a `_shared/` module, a sibling helper); a
  helper used by 2+ brains belongs in the shared layer: propose it to its owner. Generated bundles are
  skipped by the inventory: fix the source they are built from.
- Stable contract: script paths, argv, the first output lines and exit codes that runs and routing
  lines depend on do not change in a hygiene pass. A rename or new interface is a normal
  [devloop](../brain-helper-devloop/SKILL.md) change.
- Retire a helper only on usage evidence from every consuming project, never on "no reference found"
  alone.

## 4. Change in themed commits on a dev ref

One theme per commit (one revert undoes one theme), behaviour-neutral by intent; a behaviour change
found on the way is a separate normal change. Biggest win first. Stop after the themes that matter
(a budget such as the top 5-8), not when the whole brain is rewritten.

## 5. Evaluate against the baseline

- **Deterministic:** tests, lint, `inventory.py --compare <baseline>/inventory.json --out
  .replypen/hygiene/<today>-after` (headline delta; it refuses to overwrite the baseline it compares),
  and a merged helper's output byte-identical on the same inputs (live data:
  [mirror-try](../mirror-try/SKILL.md); per audience: [scope-check](../scope-check/SKILL.md)).
- **Probabilistic:** `rp project triage eval --brain-ref dev/<branch> --baseline HEAD` when triage text
  moved; replay the behaviour set on the dev ref (`simulate.py run --ref dev/<branch>`, then
  `report --ref dev/<branch> --compare main`; one run: `rp ask --replay-run <run> --brain-ref dev/<branch>`);
  `ab.py` when a text rewrite could plausibly shift answers ([ab-eval](../../docs/ab-eval.md)).
  A tenant brain: `--brain-ref` is the PROJECT brain, so prove the overlay with `rp dev brain push`
  (prints `dev/<name>`), then `rp ask --replay-run <run> --tenant-brain-ref dev/<name>`; triage eval
  does not apply (triage reads only the project brain) ([tenant-brain](../../docs/tenant-brain.md)).
  Bar: equal or better, no safety, tenant or grounding regression.
- A regression = restore that theme (revert its commit). Do not patch around it.

## 6. Publish and roll back

Publish through [brain-publish](../brain-publish/SKILL.md), then re-ask a couple of live questions
([brain-ask](../brain-ask/SKILL.md)). Rollback is a forward publish: `git revert` the theme commit(s)
and publish the resulting SHA the same way (a tenant brain without GitHub: the
[tenant-brain recipe](../../docs/tenant-brain.md), same revert-then-publish).

## 7. Report and next month

Before/after numbers from `--compare`, the themes done, proposals for shared-layer owners, and what you
kept because its reason is unknown. "Nothing worth changing" is a valid result. Keep this month's
`inventory.json` path for next month's `--compare`. The cadence is monthly by design; this skill never
schedules mutations itself.

Laptop-side only: no `rp` guidance goes into committed brain content.
