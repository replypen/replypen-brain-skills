---
name: brain-harvest
description: "Turn a mailbox's historical sent mail into durable brain knowledge plus persona/triage settings, locally from a brain checkout with the public rp CLI. Use when onboarding a mailbox's past replies, seeding or growing a brain from a sent-history export, or when drafts look foreign (font/signature probe in voice-format.md)."
---

# brain-harvest — synthesize a brain from historical sent mail

Run from inside a project or tenant brain checkout. Where
[`brain-dream-cycle`](../brain-dream-cycle/SKILL.md) mines a handful of recent runs, harvest sweeps the
full sent corpus once, partitions it deterministically, and distils durable patterns. Synthesis runs
**locally in your coding-agent session** (your own model subscription, not a hosted tier); the corpus
lands on the laptop only for the session.

Public-CLI only. If a needed read/write is not exposed through `rp`, finish with a support request
through [`brain-publish`](../brain-publish/SKILL.md).

**Privacy is the hard rule** (spec §7). The corpus is real customer mail. Only *distilled patterns* may
land in tracked brain files — never raw thread text, credentials, patient data, addresses, payment
links, correspondent names, or the opaque IDs that index the scratch corpus. Everything in the scratch
root is sensitive until reduced and is deleted only after the human gate. A `brain_lint.py` HARD
finding blocks a commit.

**Every harvest has two required outputs:** durable business knowledge in the brain, *and* a distilled
reply voice in persona settings at the harvested business scope (tenant for a tenant checkout, else
project — never the mailbox).

## Map

- [`docs/specs/brain-harvest-long-horizon-v2.md`](../../docs/specs/brain-harvest-long-horizon-v2.md) —
  the design and **rationale** behind the §-numbered rules below (§5 sent-only bias, §5a eras, §6 scope,
  §7 privacy, §8 ordering, §10 evaluation).
- [`docs/brain-harvest-v2-migration.md`](../../docs/brain-harvest-v2-migration.md) — deliberate
  reversals vs the v1 manual flow, and open `rp`/server gaps.
- [`docs/brain-model.md`](../../docs/brain-model.md) — what belongs in a brain and its layout.
- [`docs/rp-cli.md`](../../docs/rp-cli.md) · [`docs/side-effects.md`](../../docs/side-effects.md) ·
  [`docs/support-boundary.md`](../../docs/support-boundary.md).
- [`acquire.md`](acquire.md) — per-provider corpus acquisition (Gmail templates, Intercom, IMAP).
- [`voice-format.md`](voice-format.md) — the standalone draft font + signature probe.
- [`templates/README.md`](templates/README.md) — subagent prompts (cluster / critic / reduction), report
  formats (review brief, harvest record), two archetype brain skeletons.
- Scripts: `scripts/prepare_harvest.py` (all deterministic gates; subcommands in its module docstring),
  `scripts/brain_lint.py` (privacy/contract lint), `scripts/local_imap_harvest.py`,
  `scripts/voice_format_probe.py`; plus `../local-brain-work/scripts/brain_structure.py`.

## Scratch root

One gitignored root holds **everything sensitive**: `.replypen/harvest/<tag>/` (`<tag>` = a local
label, never the export id). The scripts re-verify with `git check-ignore` and refuse a stageable root.

```bash
SKILL=<absolute path to skills/brain-harvest>
LBW=<absolute path to skills/local-brain-work>
TAG=<local-run-tag>; EXPORT_ID=<rp export id>; SCRATCH=.replypen/harvest/$TAG
PH="uv run --no-project python $SKILL/scripts/prepare_harvest.py"
```

## Workflow

Twelve steps in exactly this order (§8). All state lives in the scratch root plus the tracked working
diff, so **any step is re-entrant**; the only irreversible step is scratch deletion (12), which is why
it comes after approval.

### 1. Preflight and acquire

Inventory scope and existing configuration first, so synthesis knows what grounding/persona/triage
already exist before proposing homes. **Never infer "no grounding" from a local repo search.** If
`rp dev brain status -o json` shows `status.brain_source.read_only == true`, stop ([read-only brain
alias](../../docs/brain-model.md#read-only-brain-alias)).

```bash
rp auth status && rp auth access && rp project mailbox ls
git status --short --branch && git pull --ff-only
rp project settings behavior get -o json
rp project triage policy get -o json && rp project triage rules ls -o json
rp dev console database list -o json   # grounding databases already wired
rp dev console capabilities            # cataloged brain scripts / tools
rp fleet health                        # mirrors and their freshness
```

Acquire the corpus per [`acquire.md`](acquire.md), then bind the target:

```bash
$PH preflight --scratch "$SCRATCH" --project <project> --mailbox <mailbox-id> \
  [--tenant <tenant-slug>] --provider <google|microsoft|imap|intercom> --export-id "$EXPORT_ID"
```

It writes private `$SCRATCH/preflight.json`. Fix any `FAIL` first; a bound target **fails closed**
unless export metadata proves the exact target. `preflight --scratch` alone is a local diagnostic only;
`prepare` needs the bound form.

### 2. Deterministic prepare, verify

```bash
$PH prepare --corpus "$SCRATCH/corpus/" [--templates "$SCRATCH/templates/export.json"] \
  --scratch "$SCRATCH" --export-id "$EXPORT_ID"   # --templates: Gmail only
$PH verify --scratch "$SCRATCH"
```

Byte-identical on re-run; what it writes and why: the module docstring and spec §1/§3. Operator gotchas:

- Clustering is **deliberately dumb** with a mandatory `mixed` bucket: a work partition, not routing
  truth.
- The **holdout** (default 8) is never readable by synthesis. Too few eligible threads → `prepare`
  hard-fails; lower `--holdout` deliberately or acquire more, never shrink silently.
- Read `diagnostics.md` (counts only) before fan-out: an odd distribution is a stop-and-fix signal.
- `ledger.json` → `risk.over_cap: true` (forced-deep set above the risk cap) blocks `review` later:
  prune risk markers via `--config` and re-run `prepare`.

Knobs (sample cap, era bands, holdout, risk cap, prose-reply threshold) are defaults in
`prepare_harvest.py:DEFAULTS`, overridable via `--config <json>` / `--holdout` / `--seed`.

### 3. Bounded per-cluster drafts

One subagent per cluster with [`templates/cluster-agent-prompt.md`](templates/cluster-agent-prompt.md)
(fill the `{{…}}` slots from `clusters.json`; the template owns the subagent contract). Orchestrator
rules:

- A subagent reads **only** its `sample_ids` in one pass plus every `deep_read_ids`; nothing beyond the
  plan.
- **Resume granularity is the cluster**: a draft is complete (proposal + report, self-lint clean) or
  the cluster reruns. Small adjacent clusters may share an agent; split a large diverse one.
- An honest `still_yielding: true` earns **one** orchestrator-controlled follow-up:
  `$PH ledger expand --scratch "$SCRATCH" --cluster <id> --count <n>`.
- Fold reports back (all-or-nothing, strict schema): `$PH ledger apply --scratch "$SCRATCH" "$SCRATCH"/drafts/*.report.json`.

### 4. Induce one candidate taxonomy

Over the draft proposals only, no new corpus reads: merge per-cluster returns into one tree of
topics/homes that reduction tightens every proposal against.

### 5. Early critic on the untouched first drafts

One critic subagent over **every** `drafts/<cluster>.md` + `.report.json` with
[`templates/critic-prompt.md`](templates/critic-prompt.md), **before any reduction** (reducing first
hides the cross-cluster picture). It flags only, into `$SCRATCH/critic/critic.md`.

### 6. Per-topic reduction

[`templates/reduction-prompt.md`](templates/reduction-prompt.md) → `critic/reduced.md` + strict
`critic/reduced.json`. Nothing tracked is written yet.

### 7. Tracked edits plus narrow settings changes

Start from the matching [archetype skeleton](templates/README.md#archetype-skeletons) and **edit** it
rather than inventing top-level structure. Search before adding (`rg` the brain for the customer
phrase, internal term, policy name), and word it per [brain-writing](../../docs/brain-writing.md).

**Durable home** per reduced signal (case detail goes to the case file; `AGENTS.md` and `agent` docs
only for rules most runs need: [startup budget](../../docs/brain-model.md#startup-context-budget)):

| Distilled signal says | Write to |
|---|---|
| Product fact, routing, terminology, source-of-truth pointer, playbook | Brain files. |
| Missing reusable script, action instructions/selection rules | Brain files or `actions/<id>/`. |
| Voice, language, signature, formality, wording preference | Persona settings (`rp project settings behavior` / `rp project tenant settings`). |
| Drafts look foreign: wrong font, missing signature/logo | [`voice-format.md`](voice-format.md). |
| Which inbound mail should become a draft | Triage policy (`rp project triage policy`). |
| Deterministic skip/force by sender/subject/header | Triage hard rule (`rp project triage rules`). |
| Shared channel promotion, or a missing public surface | [`brain-publish`](../brain-publish/SKILL.md). |

Never copy a deterministic selector into brain prose or a brain test: settings are the one source of
truth the UI and CLI share.

**Scope matrix (§6).** Re-read current values right before mutating; verify the resolved source after.

| Signal | Narrowest writable target | Rule |
|---|---|---|
| Persona | tenant when tenant-bound, else project | Mandatory output; never mailbox. |
| Triage policy / hard rules | tenant or project (no mailbox scope exists) | Mailbox evidence necessarily widens: widen only with explicit scope authority, else a **pending recommendation**. |
| Brain facts | tenant or project brain | Match the fact's business scope. |

Persona: derive a concise `persona.tone` and `persona.language` from recent human replies. `tone` is the
one tone text (formality, register switches, wording rules, each exception next to the rule it
limits), opening with 3-4 bullets an owner would recognise; set `signature` only on repeated evidence;
record a gap rather than inventing a value. Not done until the harvested mailbox *resolves* those
fields from the target scope: surface any mailbox override that shadows them.

For tenant triage pass `--project <project> --tenant <slug>` on reads and the write. For every change
marked `applied`, save the immediate pre/post `get -o json` under `$SCRATCH/settings-verification/`;
the `verification` contract is in [`reduction-prompt.md`](templates/reduction-prompt.md) and `review`
checks it. Remove any temporary rule made only to test the contract (`rp project triage rules rm <id>`).

**Skip-evidence gate (§5).** Unanswered inbound mail is never exported, so **absence proves nothing**:
no skip rule from a sender/subject being missing or rare, nor from raw frequency. The only negative
signal is repeated, machine-countable **presence-without-prose-reply** (`prose_reply=false`).
`force_process` needs repeated deterministic positive evidence. Every skip proposal goes individually,
with its count, to the review brief; never applied silently.

### 8. Lint — scratch drafts and staged brain

```bash
uv run --no-project python "$SKILL/scripts/brain_lint.py" --scratch "$SCRATCH/drafts/"
git add <brain files you wrote>
uv run --no-project python "$SKILL/scripts/brain_lint.py"                 # staged gate
uv run --no-project python "$SKILL/scripts/brain_lint.py" --all --strict  # whole tree, SOFT fatal too
```

Finding classes: the module docstring of `brain_lint.py`. In a brain checkout, `rp` command roots are
HARD (production has no `rp`).

**History rewrite is an explicit decision.** If a legacy onboarding path committed raw mail (e.g.
`notes/past-replies.md`), `git rm` leaves it in history. Do not silently delete: escalate with the exact
path and commit; scrubbing history is a coordinated rewrite (a real credential has been found this way).

### 9. Independent staged-diff review

A fresh reviewer subagent over the full staged diff: every claim traceable to corpus evidence, homes
correct, no raw data or opaque IDs, settings within the §6 matrix. Fix **against the still-present
corpus**, before the gate.

### 10. Review brief, sanitized replay, held-out evaluation

Commit to a `dev/<branch>` (WIP is fine; the gate guards `main`), push, and replay every held-out
question against it with `rp ask "<question>" --brain-ref dev/<branch>` (then `rp run debug <run-id>`).
A comparison agent scores each answer against its historical pair (0–4: facts, routing, tone); then one
representative full production replay. Schemas for `evaluation.json` / `metrics.json`:
[`templates/review-brief.md`](templates/review-brief.md).

```bash
$PH review --scratch "$SCRATCH" --agent-report "$SCRATCH"/drafts/*.report.json \
  --reduction "$SCRATCH/critic/reduced.json" --evaluation "$SCRATCH/brief/evaluation.json" \
  --metrics "$SCRATCH/brief/metrics.json" --harvest-date "$(date +%F)" --kit-version <kit-version>
uv run --no-project python "$LBW/scripts/brain_structure.py" --skip lint   # links, reachability, raw-tracked/history
```

### 11. Mandatory operator diff approval

The single human gate, **with the local evidence still present**: the operator reads
`$SCRATCH/brief/review-brief.md`, the exact `record-candidate.json` and (via opaque IDs) the corpus,
and approves each settings change and each skip proposal individually. Never a rubber stamp.

### 12. Cleanup, then publish

Only **after** approval:

```bash
$PH record --scratch "$SCRATCH" --out "notes/harvest-records/$(date +%F).json" --approved
$PH cleanup --scratch "$SCRATCH" --yes
uv run --no-project python "$LBW/scripts/brain_structure.py" --expect-clean
```

Commit including the [harvest record](templates/harvest-record.md) (the watermark for a future
incremental re-harvest), fast-forward to `main` via [`brain-git-sync`](../brain-git-sync/SKILL.md), and
run [`brain-publish`](../brain-publish/SKILL.md). Settings-only changes: record the exact `rp` commands
and the verification run id.

## When `prepare` rejects the corpus

`prepare` reads `harvest_format` v1/v2/v3 and refuses unknown formats and malformed v3. Do not
hand-parse around it: reacquire, or raise an exporter bug through
[`brain-publish`](../brain-publish/SKILL.md).
