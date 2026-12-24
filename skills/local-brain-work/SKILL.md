---
name: local-brain-work
description: "Run and check a ReplyPen BRAIN locally from its checkout: grounding scripts, offline/live/docker test tiers, tenant projection preview, hosted-Python action dry-runs, registering a new grounding database. Use inside a brain checkout before production validation, or to route a broad did-it-work prompt to the right rp skill."
---

# Local Brain Work (`local-brain-work`)

A brain is markdown knowledge plus Python grounding/action scripts that production mounts read-only at
`/brain`. This skill runs the local engine in `scripts/` against the current brain checkout, and routes
broad prompts to the focused skills. Production runs go through public `rp` only.

Editing a tenant brain? `rp dev brain status` → `remote_mode` decides: tenant brain → `rp` throwaway
checkout, project brain → GitHub + `brain-publish` ([tenant-brain recipe](../../docs/tenant-brain.md)).

## Required Context

- [docs/brain-model.md](../../docs/brain-model.md) — layout, `include_in`, `.replypenignore`, mounts,
  project/tenant model, and why `rp …` never appears in committed brain content.
- [docs/side-effects.md](../../docs/side-effects.md) — what is read-only and what is not.
- [docs/mirrors.md](../../docs/mirrors.md) — when a script uses `lib.fs`, `/mirrors`, or KB mounts.

**Never cite a `.replypenignore`d path from run-visible content** — the run agent cannot open it and
will hallucinate around the gap. (`exclude_in` frontmatter has no run-visibility effect.)

## Route Broad Prompts

| User intent | Use |
|---|---|
| Run a grounding script, local/live/docker tests, projection preview, mirror-dependent check, or hosted-Python action dry-run | this skill |
| Try a mirror change on prod data | [`mirror-try`](../mirror-try/SKILL.md) |
| "The tables are missing", register a database, add a new DSN | [Register a grounding database](#register-a-grounding-database) |
| A migration drops or renames a table/column, or grounding broke after one | `rp project database check` (`--help`): what in ReplyPen names it, and config vs the live schema |
| "Does this change work on prod infra?" or "simulate this customer email" | `brain-ask` |
| Debug one run/thread/session or pasted run URL, explain why a draft/action happened | `rp-debug` |
| Bad chat answer, a share/run link, replay a chat turn after an edit | [`brain-chat-debug`](../brain-chat-debug/SKILL.md) |
| "How is the chat doing?", review a window of real chat conversations | [`brain-chat-pulse`](../brain-chat-pulse/SKILL.md) |
| "Is anything broken?" stale mirrors or dead letters | `rp-health` |
| "What keeps failing?" recent fleet/pattern review | `rp-fleet` |
| "Works for me but not for a parent/admin", per-principal visibility or helper coverage | [`scope-check`](../scope-check/SKILL.md) |
| Update local skills kit or `rp` CLI | `brain-dev-upgrade` |
| Reconcile local work and `origin/main`, including cross-computer divergence | `brain-git-sync` |
| Make brain edits live, promote, publish, or prepare support handoff | `brain-publish` |

## The Engine

Set `SKILL` to the directory holding this `SKILL.md`; every command is
`uv run "$SKILL/scripts/<script>.py"`, run from the brain checkout root. Flags and rule lists: `--help`.
Start any session with `brain_run.py --brief` plus the brain's own `AGENTS.md`.

| Script | For |
|---|---|
| `brain_run.py` | one grounding script, or `-m lib.db` for ad-hoc read-only SQL; `--brief` maps the brain |
| `brain_test.py` | test tiers: import smoke + offline pytest over `skills/` and other top-level test dirs (not `_internal/`), `--live`, `--tenant`; `pii_rows` tests run plain + PII-masked ([why](../brain-helper-devloop/SKILL.md#2-build-read-only-scope-safe)); a collection error or a test file yielding 0 tests fails the run; a helper beside the test imports bare (`from day_rows import …`) as in plain pytest |
| `brain_smoke.py` | import smoke alone (what publish verification runs) |
| `brain_lint.py` | action + frontmatter lint, `doc-size`; whole tree or the paths you pass; `--as tenant\|mirror` for an overlay/mirror repo |
| `brain_structure.py` | links, frontmatter, routing, privacy lint, hygiene |
| `brain_hygiene.py` | the regression-only git gates behind the managed hooks and `brain_git_sync.py` ([which gate runs what](../../docs/specs/brain-lint-gates.md)) |
| `triage_source.py` | flags two triage homes at one scope (an `include_in: [triage]` doc plus a database triage policy); `brain_publish.py` prints it as a warning |
| `brain_paths.py` | do the absolute container paths docs/scripts cite (`/brain`, `/tenant`, `/mirrors/<repo>`, `/kb`) exist in production? Run after moving/renaming files, citing a KB or mirror path, or before publishing |
| `brain_action.py` | hosted-Python action: Layer-1 + preflight + policy + write body |
| `brain_projection.py` | tenant projection preview — see [projection.md](projection.md) |
| `brain_dump.py` | explode one prod run id into `.replypen/dump/` (markdown index first, then `jq` the JSONL) |

`brain_env.py` is shared plumbing, not an entry point. Scripts resolve `lib` from a sibling `runtime/`
checkout when present (unreleased `lib` edits visible immediately), else the tag-pinned
`replypen-runtime`.

Gotchas the lint enforces, worth knowing while writing:

- An on-demand doc over **6000 bytes** spills past the production bash preview (`doc-size` /
  `doc-spill` FAIL); hard-loaded (`include_in`) docs have their own host cap.
- Import smoke discovers only `skills/**`, so lint rejects grounding Python elsewhere (action, test and
  root `conftest.py` code are exempt). One script opts out with `# rc: no-import-smoke` in its header.

**Fixed a brain defect these checks missed?** Propose a new kit rule only when it generalizes beyond this
brain, flags the demonstrated before-state, and stays quiet on other brains' current content (run it
against them; quotes, negations and examples are the usual false positives). A one-brain wording rule
is a brain-local pytest. Edit rule source only in a checkout of `replypen/replypen-brain-skills` you can
push to (`gh repo view replypen/replypen-brain-skills --json viewerPermission`: WRITE or above); the
installed kit and pinned runtime are copies. Otherwise send the before/after fixture as a support request.

## Fidelity Ladder

Stop at the cheapest rung that covers the change, and always report which rung you reached.

1. **uv mode** (default) — host Python, filesystem, network. A green `uv` run is not a green production
   run; say so when that is all you ran.
2. **`--mode docker`** — the published workspace image, read-only `/brain` and `/mirrors`, platform
   skills at `/skills/<name>` (`rp dev platform-skills pull`; env overrides in
   `brain_env.py`), container isolation. Catches image/dependency/read-only-mount breakage. Does **not**
   prove the production egress allowlist or per-scenario skill eligibility. A tenant overlay declares
   its project's mirrors in its own `.replypen.toml [mirrors]`.
3. **`rp ask --brain-ref dev/<branch>`** (`brain-ask`) — the real loop: LLM, grounding step, tenant
   scoping, egress, journal. The only rung that is a production statement.

On a principal-scoped project rungs 1–2 run with YOUR wide view; a helper can pass both and still die
for a parent or regular admin. The per-identity rung is [`scope-check`](../scope-check/SKILL.md).

When a brain rule changes the recipient or sets a subject (web-form relays, voicemail notifications,
partner forwards), production validation also checks the result's `outbound_email.to`/`cc`/`bcc` and
`subject`. Ordinary same-thread replies correctly omit `outbound_email` — not a blanket check.

## Hosted Python Actions

Concepts: [execution boundaries](../../docs/action-boundaries.md) and [docs/actions.md](../../docs/actions.md)
(incl. "Script Hygiene", the conventions behind the offline tier's hygiene block). Reading production
action evidence: [action-run-triage.md](action-run-triage.md).

`brain_action.py` is the local state-changing exception: it runs validation, preflight, policy gate and
body against whatever `./.env.action` points at. Dry-run with rollback is the default; **`--commit`
writes for real** — use a local/staging target unless a real write was explicitly asked for.

After every `actions/*/script.py`, `preflight.py`, or `policy.py` edit run `brain_lint.py` before the
slower tiers. The shipped-size budget FAILs at 96 KiB: the action transport's argv limit.

**Embassy Ruby actions** (`runtime: ruby`) have **no faithful local write body** — it depends on the
customer's Rails app, callbacks, tenant context and signing. Locally: Layer-1 + `--preflight-only`, and
`ruby -c` on the body wrapped in a lambda. Final confidence: `rp dev console action preflight` / `run`
against a safe/staging/idempotent target after the brain ref is synced ([`prod-console`](../prod-console/SKILL.md)).

## Env And Databases

`rp project env pull` writes the production grounding `.env` (0600), needed before any `--live` check.
Production DSNs are usually IP-allowlisted to ReplyPen infra, so a laptop connection often fails by
design (`lib.db` gives up after 15 s): verify through [`prod-console`](../prod-console/SKILL.md)
instead of forcing local live tests. Adding a credential: [docs/secrets.md](../../docs/secrets.md).

### Register a grounding database

Symptom: a script needs tables no registered database has. There is no `rp project database add`:
**sealing `<PROJECT>_<DBKEY>_DSN` creates the database**; `rp project database set … description=…`
only makes it visible in `rp project database ls` (which is why a working database can look absent;
`rp dev console database list` is authoritative). Recipe and prerequisites (read-only role, host
allowlists the ReplyPen box): `rp project database --help` and
[docs/secrets.md](../../docs/secrets.md#register-a-new-grounding-database). Then document it in the
brain's `skills/databases/` map and ship.

## Finish

Smallest useful checks → optionally `brain-ask` against a pushed `dev/*` ref → `brain-publish` to make it
live. Pushing `main` is **not** the same as making a channel-backed shared brain live.
