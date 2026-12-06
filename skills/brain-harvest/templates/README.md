# Harvest templates

Two kinds of template feed the harvest pipeline ([`../SKILL.md`](../SKILL.md); rationale in the
[v2 spec](../../../docs/specs/brain-harvest-long-horizon-v2.md)).

## Archetype skeletons

Brain layouts so synthesis **edits structure instead of inventing it**. Pick the one matching the
harvested mailbox, keep only the sections the corpus justifies, and fill them with *distilled patterns
only*.

| Template | Use when |
|---|---|
| [`product-support.md`](product-support.md) | A single product's support inbox: bounded topics, playbooks, terminology, actions. |
| [`personal-mixed.md`](personal-mixed.md) | A personal or mixed mailbox: triage skill + case files + patterns + escalation/privacy. |

Onboarding-shaped outputs land in `notes/onboarding-inbox.md` (survey facts) and
`notes/mailbox-patterns.md` (distilled patterns), where the mechanical seeder already points.

## Pipeline prompt/format templates

The first three are prompts for **local coding-agent subagents**: they may reference scratch paths and
opaque IDs, but laptop-side `rp` orchestration stays in the SKILL. The last two are operator-facing
formats.

| Template | Step | Emits |
|---|---|---|
| [`cluster-agent-prompt.md`](cluster-agent-prompt.md) | 3 — per-cluster drafts | `drafts/<cluster>.md` + `.report.json` |
| [`critic-prompt.md`](critic-prompt.md) | 5 — early critic on the untouched drafts | `critic/critic.md` |
| [`reduction-prompt.md`](reduction-prompt.md) | 6 — per-topic reduction | `critic/reduced.md` + strict `reduced.json` (read by `review`) |
| [`review-brief.md`](review-brief.md) | 10 — review brief | evaluation/metrics contracts, generated brief layout |
| [`harvest-record.md`](harvest-record.md) | 10/12 — record | tracked-safe JSON candidate, copied byte-identically after approval |

Numbers quoted in these templates (sample cap, risk cap, holdout, era bands) are defaults from
`../scripts/prepare_harvest.py:DEFAULTS`, overridable per run.

## Runtime boundary (both kinds)

Generated brain instructions describe the production runtime (`bash` plus its terminal tool, no `rp`
binary, read-only `/brain`, grounding through `/brain` scripts and injected `lib.*`; see
[`docs/brain-model.md`](../../../docs/brain-model.md)). Local authenticated CLI workflows stay in this
kit, never in a generated brain or a committed harvest record.
