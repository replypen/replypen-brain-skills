# replypen-brain-skills

Reusable brain-development kit for **external project developers and their AI agents**.

This repo is the kit, not a brain:

- shipped agent skills in `skills/*/SKILL.md`;
- the Local Brain Work engine in `skills/local-brain-work/scripts/`;
- the `replypen-runtime` Python package in `runtime/` (`lib` helpers imported by brain scripts) —
  **edits here are release-gated; see [Version Coherence](#version-coherence)**;
- the workspace image in `docker/`;
- installer/plugin/release plumbing.

Brains consume this kit from a brain checkout (`replypen-brain-<project>`). Skills install once and
run from inside any brain; never copy this kit into a brain's committed `skills/`.

## Domain Taxonomy

Use the shared ReplyPen vocabulary in [Brain Model](docs/brain-model.md) and
[Run Trace Model](docs/run-trace-model.md). The distinctions that matter in this kit:

| Term | Meaning / distinction |
|---|---|
| **Project / tenant** | Project is the SaaS world being grounded; tenant is a scoped organization within it. Tenant exceptions do not belong in shared project rules. |
| **Brain / kit** | Brain is project-owned knowledge and tooling mounted read-only for runs. This kit supplies developer tooling and runtime helpers; it is not a project brain or KB. |
| **Skill** | Kit `skills/` teaches local developers; a brain's `skills/` holds production domain knowledge/scripts; mounted `/skills` holds shared file-format skills. These are separate sources, not interchangeable install paths. |
| **Tenant overlay / projection** | Overlay adds tenant-specific knowledge; projection compiles shared templates plus tenant profile values into an ephemeral `/brain` view. The compiled view is not another maintained brain. See [project and tenant brains](docs/brain-model.md#project-and-tenant-brains). |
| **Mirror / knowledge base (KB)** | Mirror is a read-only customer source checkout (UI: “Code bases”); KB is synced support material. Both are external context, refreshed independently of brain changes. See [mirrors](docs/mirrors.md). |
| **Run / workspace** | Run is one end-to-end handling of an inbound trigger; workspace is its execution container. A local script check is not a production run. |
| **Grounding / grounded** | The grounding step (not ~~pre-pass/pre-step~~) is the cheap retrieval step before the main loop: it selects files for the main agent. *Grounded* = an answer backed by real data. Selection is not a guarantee that required reference material reaches the answer-writer. See [`include_in`](docs/brain-model.md#the-include_in-contract--hard-loading-a-doc-into-a-host-prompt). |
| **Triage / persona** | Triage decides process versus skip; persona controls voice, language and signature. Neither replaces business playbooks. See [prompt ownership](docs/brain-model.md#production-prompt-boundary). |
| **Action / preflight** | Action is a vetted write intent, not a loop tool. Preflight checks it read-only; a proposal or passing preflight does not prove execution. See [side effects](docs/side-effects.md). |
| **Brain channel / kit release** | A brain channel selects a shared brain commit for runs; a kit release pins developer tooling and runtime versions. Publishing one does not update the other. See [channels and refs](docs/brain-model.md#channels-and-refs) and [releases](RELEASING.md). |

## Audience

One audience only: project developers and their agents.

They have:

- a brain checkout;
- `rp auth login`;
- maybe Docker and local `.env` via `rp project env pull`.

They do **not** have:

- private ReplyPen app source;
- host shells, SSM, registry DB access, `accounts.yml`;
- private operator scripts.

If a workflow is not exposed through public `rp`/API, produce a ReplyPen support request. Do not leak
private mechanics into shipped docs or skills.

**English only**: every doc, skill and comment here, also a guide meant for a tenant or end customer;
the agent translates it to the reader's language when it sends it.

Exception: `brain-fleet-report` queue persistence is a laptop operator job. Its DB adapter imports
the operator checkout’s existing support connection via `RC_HOST_CHECKOUT`; external developers
without that access can test with `--dsn`, but cannot publish production queues.

## Two Execution Contexts

Keep these planes explicit in every skill, template, and brain edit:

- **Local brain development:** a developer or coding agent runs outside production from a brain
  checkout. After OAuth login, it may use the public `rp` CLI for runs, settings, diagnostics, and
  guarded production primitives. The CLI skills in this kit serve only this context and install
  locally into the ignored Codex-native `.agents/skills/` tree; `.claude/skills` is a **committed**
  relative symlink to that tree (Claude Code discovers only `.claude/skills`, and git worktrees carry
  tracked files only). The alias is tracked, the skills behind it are not, so the link dangles in a
  fresh checkout — prod skips dangling relative in-repo symlinks and brain lint only WARNs.
  `.worktreeinclude` carries the ignored kit paths into worktrees. They never mount into `/brain`.
- **Production main loop:** the model has `bash` plus its scenario terminal tool (`reply` for email),
  not an `rp` binary. The committed brain is mounted read-only at `/brain`. Ground through `/brain`
  scripts and the injected `lib.db`, `lib.cloudwatch`, `lib.http`, `lib.fs`, `lib.connectors`,
  `lib.api`, `lib.mcp`, `lib.gsheets`, `lib.gdocs`, `lib.tenant`, `lib.runctx`, `lib.image`, `lib.transcribe`, `lib.docs`, `lib.apidocs`, and `lib.site_logs` capabilities available for that project/run.
  (`lib.tenant` — a script that needs a practice/tenant setting reads it itself; never let the
  playbook ask the model to copy a `{{ }}` value into an argument. Recipe, and the action-container
  env fallback: [docs/tenant-settings.md](docs/tenant-settings.md).)
  (`lib.runctx` — what KIND of run this is (plane, ingress surface, simulation, principal-scoped):
  branch on the host-stamped document, never on the prompt's prose. Descriptive, never authorization:
  [docs/run-context.md](docs/run-context.md).)
  (`lib.conversation` — the staged `/tmp/rc-conversation.jsonl` read by code: `last_outbound()` +
  `euro_amounts()` so a preflight checks the model against what staff wrote; missing file ⇒
  `ConversationUnavailable`, never "nothing said".)
  (`lib.image` — cheap preview → refine-from-preview image generation over the broker's `image`
  mount, saving to `/tmp/outbox`; absent mount ⇒ one clear "not enabled" sentence. Cost model + ladder decisions: `docs/image-generation.md`.)
  (`lib.transcribe` — on-demand transcript of a chat recording over the broker's `transcribe` mount,
  with the run's own `--instructions`/`--keywords` added to the project hints: [docs/transcription.md](docs/transcription.md).)
  (`lib.docs` — the HOST downloads a document of record (Stripe invoice/credit-note PDF link, a PDF on the project's own live website, or an
  ActiveStorage blob on a project with a document store) and keeps a receipt of its bytes; attached
  unchanged, the file skips the code-shape delivery check. Use it instead of downloading such a document
  yourself; the host owns the source list and the store keys: [docs/host-documents.md](docs/host-documents.md).)
  (`lib.site_logs` — the run's OWN website 404s aggregated by path, over the broker's `site_logs` mount: only in
  trusted website-editing runs whose project/tenant id has a site binding on the host (`internal/sitelogs`); no site,
  account or query parameter exists, so a run can never read another site's logs. Recipe: [docs/website-logs.md](docs/website-logs.md).)
  (`lib.apidocs` — a vendor's API docs in bounded slices while setting up a custom REST integration: `toc`/`section` of one page
  (Markdown twin or `llms.txt` entry first, else HTML converted; cached in `/tmp/apidocs/`) and `openapi list|show` with local
  `$ref`s resolved. Https only, 5 MB cap, no crawler. Host-approved custom connectors reach `lib.api` as `custom_<slug>` keys via
  `RC_EXTRA_MANIFESTS` (always brokered, empty base URL, GET-only; baked keys win).)
  (`lib.gsheets` — Google Sheets read/edit wrapper over `lib.api`; edits only on an Editor-shared file, host-verified.)
  (`lib.gdocs` — Google Docs read/edit wrapper over `lib.api`; same delegated-write rule.)

Never put `rp ...` (or legacy `rc ...`) command guidance in committed project-brain content. Describe the project-specific
evidence or decision; keep laptop-side control-plane steps in this kit's local skills/docs.

Do not repeat ReplyPen's generic production prompt in brain docs. `emailPreamble` and capability-gated
sections in `replypen/internal/agent/prompt.go` already own the generic support-engineer role,
draft/note split, read-only workspace, actions/preflight, PII, DB scoping, mirrors, and grounding
mandate. Persona settings own brand voice, language, formality, and signature at project, tenant, and
mailbox scope. Brain docs should add project business context, terminology, playbooks, source/KB
pointers, and action rules.

## Core Model

Read these before changing product-facing docs/skills:

- [docs/brain-model.md](docs/brain-model.md) — audience, brain-vs-external context, prompt boundary,
  `include_in` frontmatter (triage/grounding/agent), layout, refs, mounts, tenant/project model.
- [docs/run-trace-model.md](docs/run-trace-model.md) — how to read `rp run debug`.
- [docs/side-effects.md](docs/side-effects.md) — read-only vs explicit side effects.
- [docs/support-boundary.md](docs/support-boundary.md) — brain fix vs support escalation.
- [docs/ab-eval.md](docs/ab-eval.md) — old vs new for probabilistic changes: gates first, case = unit,
  blind both-order judge panel, null + planted calibration, pre-registered verdict (`brain-simulate` `ab.py`).
- [docs/mirrors.md](docs/mirrors.md) — source mirror freshness and local/prod gaps.
- [docs/secrets.md](docs/secrets.md) — public `rp` flow for adding/rotating grounding env and action
  credentials, and for [registering a new grounding
  database](docs/secrets.md#register-a-new-grounding-database) (there is no `rp project database add`:
  sealing the `<PROJECT>_<DBKEY>_DSN` key creates it, `rp project database set … description=…` surfaces
  it in `ls`).

## Canonical Skills

Only these are first-class:

- `local-brain-work` — local scripts/tests/projection/action checks; broad router.
- `brain-dream-cycle` — local consolidation from run feedback/sent deltas/patterns using public `rp`,
  including persona and triage setting updates.
- `brain-hygiene` — the monthly whole-brain pruning pass (the per-commit gate is `brain_hygiene.py`):
  read-only `inventory.py` (words, startup load, orphans, repeated text, history smells, duplicate and
  drifted Python per layer, `--compare` delta), then judge to intent, themed commits on a dev ref,
  replay against the baseline, publish, revert per theme.
- `brain-harvest` — local synthesis from a mailbox's harvested sent-history corpus using public `rp`:
  trigger export, download, per-topic subagent distillation, privacy/contract lint, brain/persona/triage
  homes.
- `brain-website-scout` — local broad public-site mapping and Firecrawl capture, then per-topic
  synthesis into a progressive-disclosure brain; raw pages stay gitignored.
- `website-kickstart` — moved to `replypen/replypen-skills` (tenant-site playbook + provisioning). Here only
  ReplyPen's `fleet.json` (hosting account per customer org, credit lines) and forwarding stubs that keep the old
  `scripts/kickstart_site.py` / `made_by.py` / `publish_report.py` commands (customers' self-service) working.
- `brain-ui-targets` — inventory of the project app's DOM targets for chat-widget "where to click"
  guidance: KB annotation mining, source map, local crawler, selector rules, minimal `data-rc-guide` hooks.
- `brain-kb-mirror` — local monthly re-pull of a third-party public help center into a committed
  Markdown + image snapshot under `knowledge/` (source profile in `_internal/kb-sources/`), sub-agent
  image alt text, candidate-tree validation, byte-identical no-op reruns.
- `source-routing` — question digest, trace-backed document usage, provider-neutral routing proposals,
  and reviewed prefer/avoid imports for large document sources.
- `brain-ask` — last-mile prod/test run validation with `rp ask`.
- `rp-debug` — one run/thread/session trace; inspect/propose/stop before edits.
- `brain-chat-debug` — one bad chat answer (share/run link, session id): case file, ownership
  decision, replay of the turn on a `dev/*` brain/mirror ref (`rp ask --replay-chat-run` when
  available, raw fallback), compare, widen to other tenants via devloop.
- `brain-chat-pulse` — a window of real chat conversations (e.g. twice a week): rank by risk, judge each,
  one HTML for the product owner with verdict + fix place per card; fixes go through `brain-chat-debug`.
- Mailbox review (was `rp-mailbox-cockpit`) moved to `pjmuller/skills` `mailbox-review-core`; projects carry a copy + a `mailbox-review` wrapper.
- `rp-health` — stale mirrors and dead-lettered runs.
- `rp-fleet` — recent fleet and recurring failure patterns.
- `brain-fleet-report` — the daily two-audience fleet report: Python collects a day of evidence;
  the model judges it into persisted owner/technical review queues.
- `brain-description-audit` — Haiku (local `claude -p`) judges KB article summaries and brain/mirror
  `description:` lines against their bodies, rewrites only bad ones, HTML report; docs applied in place,
  KB summaries via `rp project knowledge summaries apply` (body_hash-pinned, survives sync).
- `brain-triage-eval` — a linted, synthetic triage case corpus in the brain
  (`_internal/triage/cases/`) run through the real triage decision at a `dev/*` ref with
  `rp project triage eval --baseline HEAD`; false skips first, labels owner-approved.
- `brain-simulate` — replay representative real inbound cases through `rp ask --simulation`, grade
  each draft against the human's historical reply, render an HTML report with run links and
  copy-paste steering prompts; re-run with `--ref dev/<branch>` and diff. Fixture cases (synthetic,
  committed, seeded demo dossier, `expect` checks on draft + action proposals) prove a fix when the
  real thread or record is gone. `ab.py`: old-vs-new on real stored runs (email or chat), N reps per
  arm, blind both-order judge panel, null/planted calibration, pre-registered verdict ([docs/ab-eval.md](docs/ab-eval.md)).
- `brain-helpcenter-suggestions` — one window of real customer questions (email runs, in-app chat
  runs, Help Scout) held against the public help-centre inventory: Python collects the corpus and
  every article body, the model classifies in two passes and writes one small markdown file per
  suggestion, Python validates every quote and anchor and renders one `report.html` of ranked,
  anchored KB edits for the help-centre owner, with a bot-readable block per card.
- `brain-helpcenter-publish` — apply one approved suggestion to the live help-centre provider: dry-run, then
  `rp project knowledge article apply` (a live article changes only with `--publish`).
- `brain-grounding-intake` — a customer's code (source mirror or local clone) and grounding
  database, taken in together from the production run's chair: `context.py` writes what a run
  receives (database descriptions, mirrors, brain files), a bounded repo scan and a bounded schema
  probe on the box, a benchmark of the last window of real customer questions into grounded /
  ambiguous / missing / knowledge / human, safe data drills through a guarded `query.py`, a
  self-contained `report.html` questionnaire for the customer's developer (impact line per
  question, clickable cluster chips showing the real tickets, one copy-as-markdown button), and
  the answers written back as `skills/codebase/` and `skills/databases/<db>.md` plus routing rows
  and the database description line.
- `brain-helper-devloop` — the helper feedback loop: tickets → read-only verdict-first helper →
  `mirror-try`/`scope-check` → `rp ask` synthetic questions on a dev ref → `rp run debug` for
  unprompted pickup → DX fixes, never steering → `brain-publish` → live re-ask; plus `usage.py`:
  live helper launch counts per brain and repeated ad-hoc SQL over a window of production runs.
- `mirror-try` — compare staged mirror helpers and sibling imports on real scoped production data.
- `prod-console` — direct guarded production primitives through `rp dev console capabilities`,
  `rp dev console database`, `rp dev console bash`, and `rp dev console action`.
- `scope-check` — principal-scoped projects: the per-audience table/column visibility matrix
  (`scope_matrix.py`) and the per-audience helper smoke matrix run in real production sandboxes
  (`scope_smoke.py`). The closest-to-production tier for "for whom does this helper work".
- `rp-script-wrapper` — deterministic local Python/shell wrappers around `rp`, including complete
  exports, typed failures, parameters, and remote artifact fetches.
- `brain-dev-upgrade` — update kit and `rp`.
- `brain-git-sync` — safely reconcile local brain work with cross-computer `origin/main` and push.
- `brain-publish` — post-edit publish (`scripts/brain_publish.py`, one command)/support-request step.

Do not reintroduce aliases such as `brain-debug`, `observability`, `rc-inspect`, `rc-thread`,
`brain-source-intake`, or `brain-schema-intake`.

## Boundaries

Ships here:

- local brain engine: `brain_run.py`, `brain_test.py`, `brain_projection.py`, `brain_action.py`,
  `brain_dump.py`;
- the brain git gates: `brain_hygiene.py` behind the managed `pre-commit`/`pre-push` hooks and
  `brain_git_sync.py` (regression-only; [which gate runs what](docs/specs/brain-lint-gates.md));
- the fleet-report engine in `skills/brain-fleet-report/scripts/` (read-only collection over public
  `rp`, plus schema/validate and operator queue publication);
- the simulate engine in `skills/brain-simulate/scripts/` (case normalization, `rp ask --simulation`
  replay, judge bundles, HTML/markdown report);
- the help-centre engine in `skills/brain-helpcenter-suggestions/scripts/` (corpus normalisers,
  read-only collection over public `rp`, strict suggestion schema, HTML report);
- the grounding-intake engine in `skills/brain-grounding-intake/scripts/` (run context, bounded
  repo scan, remote schema probe and reduction, guarded read-only drill, question benchmark,
  validator over paths and tables and columns, HTML questionnaire);
- the hygiene inventory in `skills/brain-hygiene/scripts/inventory.py` (read-only, stdlib, git-tracked
  layers: brain + `[mirrors]`);
- the scope-check scripts in `skills/scope-check/scripts/` (per-audience `rp project database
  preview` matrix, per-audience `rp dev console bash run` smoke matrix);
- public-API skills over `rp`;
- `replypen-runtime` (`runtime/lib`);
- workspace Dockerfile/image.

Stays out:

- ReplyPen host/debug/operator mechanics;
- registry/River/raw SQL/debug scripts;
- secrets, credentials, private repo paths;
- fake publish/promote wrappers for capabilities not public yet.

Diagnosis is read-only by default. Exceptions must be explicit: `rp ask` creates runs, action confirm
executes writes, and `brain_action.py --commit` writes to whatever `.env.action` targets.

## Version Coherence

**Did you touch `runtime/lib/**`, `runtime/pyproject.toml`, or `runtime/requirements.lock`? Then you
owe a release — a bare merge/push does NOT reach prod.** The box installs the *pinned tag*, not `main`,
so unreleased lib bytes never ship. Close it out with `./refresh-brains.sh --release <patch|minor>`
(bumps, publishes main, tags/pushes the whole line below, then bumps + commits the sibling
**replypen** pin for you; `--relock` if deps changed) and **promote replypen** afterwards. Full
steps: [RELEASING.md](RELEASING.md). Three gates back this up: the release exits non-zero if the prod
bump did not land, replypen CI (`scripts/check_workspace_pin.py`) goes red on unconsumed drift, and
replypen's `promote.py` preflight **FAILs** while lib commits sit past the pin (even unpushed local
ones) — but don't rely on the gates; release as you go.

Installed clones follow releases on their own: `scripts/kit_update.py`. Primary: the daily
`brain-kit-refresh` t3-schedule job (06:45; `install.sh` arms it, and so does the usage path on machines
installed earlier) runs the newest verified tag's updater before T3 starts, relinks every brain (missing/stale
links, missing/outdated managed git hooks) and installs into unlinked brain checkouts; its cheap thread settles unless a
failure needs the user. Fallback: the managed pre-commit hook, `brain_run.py`/`brain_test.py`,
`brain_git_sync.py` (once a day). One lock in the clone's `.git`; no tag move while another brain is
mid-commit/rebase. Never touches a clone on a branch. Opt out: `install.sh --no-schedule`.

**Only signed release tags run.** `kit_update.verify_tag` (mirrored in `install.sh`) accepts a tag only
when it is SSH-signed by a key pinned in `ALLOWED_SIGNERS`; nothing checks out or executes `main` or an
unverified tag. An unverified newest tag blocks updates (fail closed, installed release keeps working,
the job surfaces FAILED with the fix). Signing, rotation, adding a releaser: [RELEASING.md](RELEASING.md#signed-releases).

Local scripts don't wait for the daily move: analysis/report entry points (`usage.py`, the fleet-report,
harvest, helpcenter-suggestions, grounding-intake and source-routing collectors) call
`scripts/kit_fresh.py` `ensure(__file__)` in their `__main__` block, which re-execs them from a snapshot
of the newest verified release tag when the installed clone is behind. A new entry point that reads
production data adds the same 3 lines.

One version line moves together:

- plugin manifests;
- `skills/local-brain-work/scripts/brain_env.py`;
- `runtime/pyproject.toml`;
- install docs;
- workspace image tag;
- `replypen/runtime/Dockerfile` pin.

Run `./check-release-coherence.sh` before trusting a release. Runtime dependency changes require
`runtime/requirements.lock` and the sibling `replypen/runtime/requirements.lock` to match.

## Default Close-Out

After focused checks pass, release and push by default.

Use `./refresh-brains.sh --release patch` for docs/skill changes too; local brains fetch tags, not
floating `main`. Releases must run on `main`; the publisher pushes `HEAD:main`, verifies
`origin/main == HEAD`, and only then pushes the version tag. `--no-push` changes neither remote ref.

The release runs from a throwaway worktree at committed `main`: uncommitted work (yours or a
colleague's) is never part of it and never blocks it, so land yours first (`git_land.py` from a shared
checkout). Hold instead only for concrete blockers: failing checks, missing image/runtime access,
secrets/irreversible effects, or explicit user instruction.

## Verification

Use the smallest checks that cover the change:

```bash
uv run --no-project python -m py_compile skills/local-brain-work/scripts/*.py
# PYTHONPATH is load-bearing here and in uv-mode children: `--with .` can serve a CACHED wheel of an
# unchanged version, so local runtime source must precede site-packages while iterating on runtime/lib.
cd runtime && PYTHONPATH=$(pwd) uv run --with '.[test]' --no-project pytest tests -q   # ~40s
uv run --no-project --with pytest pytest -q -p no:cacheprovider scripts/test_kit_*.py   # kit_fresh/kit_update
./scripts/test-skills.sh [skill…]   # skill engines, one pytest per skill (~95s all); a bare `pytest skills` collides
bash tests/test-refresh-brains-release.sh   # after refresh-brains.sh / brain_git_sync.py edits
./check-release-coherence.sh
```

For skill edits, validate each `skills/*/SKILL.md` with the skill-creator quick validator. For markdown
changes, scan relative links and stale private references.

## Tooling

- Python: `uv` only.
- Node/JS: `pnpm` only.
- Versions/env: `mise`.
- Shell search: prefer `rg`.
- Skill authoring: use the `skill-creator` skill.

## Legacy names kept

Pre-rebrand names that still work on purpose (installed brains, laptops and host contracts):

- `rc` CLI: alias of `rp`; scripts run `rp` when on PATH, else `rc`.
- `RC_*` env vars (`RC_BRAIN_KIT`, `RC_BRAIN_KIT_TAG`, runtime `RC_CONN_*` …): shared host/CLI/runtime contract.
- `.rootcause.toml`, `.rootcause/`: read next to `.replypen.toml`/`.replypen/` until every brain migrates; new writes use the new names.
- `~/.rootcause-brain-skills`: install.sh moves it to `~/.replypen-brain-skills` and leaves a symlink; old links/exclude block/hook stay installer-owned.
- `rootcause-brain-*` / `rootcause` checkout folders, `ROOTCAUSE_DIR`/`RC_ROOTCAUSE_DIR`: fallbacks until laptops rename local folders.
- `rootcause-runtime @ git+…rootcause-org/rootcause-brain-skills@vX` pin: coherence check still accepts it on an unmigrated host.
- `.rcignore`, `rc:branch`, `# rc: no-import-smoke`, `data-rc-guide`: markers committed in brains / customer apps.
- `lib.rc_client` and its names: public `lib` API imported by brain scripts.
- `rootcause-sites.workers.dev`, Cloudflare "Rootcause Sites": external infra names.
- `RootCause` model in brain-fleet-report: the diagnostic "root cause", not the brand.
