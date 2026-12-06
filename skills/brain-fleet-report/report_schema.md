# report.json v2 — judging guide

**Fields, enums, lengths and required-when rules live in `scripts/report_schema.py`** (pydantic:
`Report` → `Finding`, `Prompt`, `Evidence`, `Option`, `Prototype`; `Plane`/`FindingKind` literals).
`validate.py` names the failing path; hard errors block publish, `soft_warnings()` only steer.
Unknown keys and v1 reports fail.

What the code cannot judge for you:

- **Language.** Technical prose and prompts are English. `*_nl` fields are *owner-language* fields,
  not Dutch: `coverage.owner_lang`, or `coverage.owner_lang_by_tenant[scope.tenant]` for a
  tenant-scoped finding (host `persona.language`; overlay `[owner].lang` overrides).
- **Rank = array order.** No TLDR/actions/watch/regressions arrays or tenant sections. Headlines add
  context without repeating cards. Collector artifacts own counters, funnel and coverage: copy
  `kpis.json`/`manifest.json` into `kpis`/`coverage` verbatim.
- **No prose in `impact`/`root_cause`;** `root_cause.plane` names where the fix lives.
  `gone` never means resolved.

## Status and decision memory

`scripts/prior.py <OUT> [--dsn DSN]` prints the Postgres prior table (also appended to digest.md).
Active signatures are `changed` or `unchanged`, never `new`.

- `unchanged` inherits text/ask/prompt from the prior row (the code forbids restating them);
  counts alone are not a change. `changed` needs full fields plus an update saying what moved.
- Same-date retries do not increment occurrences; `new` may retry only when every relevant active row
  was last seen on the report date. A decided item's payload stays frozen; sightings still advance.
- Closed accepted/noise reopens only as `changed` with an update explaining how its retest trigger
  was met; "later" reopens strictly after the date in its instruction; applied re-sightings are
  regressions. A recreated signature archives the old row as `<signature>#archived:<id>`.
- Tests inject `prior={}` or a snapshot into `load_report`; they never connect to production.

## Owner cards

- Ask = one direct question or an imperative task naming each fill-in item. Options are owner verb
  phrases; admin options carry a fill-in template, decision options concrete policy text. Never
  "Done in dashboard" or bare Ja/Nee/Ok. Admin example: label "Prijzen invullen", instruction
  `- check-up: … EUR\n- X-ray: … EUR\n- cleaning: included / … EUR`.
- Placement (`scripts/publish.py`): tenant-scoped owner rows go to that tenant's open queue session;
  technical rows stay on project sessions labelled with the tenant slug. `both` creates linked rows;
  the technical twin waits for the owner decision.
- An owner card shows a prompt only for a `fix` on `brain_content`/`tenant_brain` whose every target
  resolves to a `replypen-brain-*` checkout (`owner_prompt_allowed`): resolving the path stops another
  repo being smuggled in via an absolute path or symlink. Otherwise only the human ask appears.

## Evidence excerpts

`drill.py --run` writes `details/excerpts-<uuid>.json` (or call `evidence_excerpts(run_id)` in
`scripts/evidence_excerpts.py`). Select short **verbatim** passages, dropping greetings/footers with
"…"; never paraphrase: the validator matches each passage against the collected originals
(`excerpt_matches`), so missing source text means drill or omit. `feedback` comes only from the
manual feedback feed, verbatim; auto-evaluation scores never qualify. Omit unavailable fields. Keep
`evidence.json` beside `report.json`.

Repair one entry on an open card: `scripts/evidence_update.py` from OUT (`--help`); it validates
against the same originals and never republishes or alters decisions.

## Prompt (technical hand-off)

`task_kind` sets the shape: **fix** = diagnosed edits per repo; **investigate** = checks, stop
condition, output path; **decide** = question + branches. `targets` are real checkout paths you
opened today; `run_refs` are canonical token-free run URLs. Give fixes a concrete `repro`. Hedged fix
wording ("locate", "consider", "either", "investigate whether") warns: if you do not know the fix, it
is an investigation. `scripts/prompt_compose.py` adds checkout, AGENTS.md and boundaries.

Near-duplicate titles of another prior signature warn: steering, not proof of identity.

## Compact example

```json
{
  "id": "F1", "signature": "policy_question:refund-window", "kind": "policy_question",
  "audience": "owner", "members": ["example"], "scope": {"level": "project"},
  "severity": "high", "status": "new", "title_nl": "Bevestig het terugbetalingsbeleid", "title": "Choose the refund window",
  "recurrence": {"first_seen": "2026-09-16", "last_seen": "2026-09-16",
    "focus_count": 1, "context_count": 0, "state": "new"},
  "evidence": {"run_ids": [], "run_urls": []}, "impact": {"runs": 1, "threads": 1},
  "root_cause": {"plane": "human_policy", "confidence": "high"},
  "text_nl": "De praktijk hanteert een andere termijn dan de huidige instructies.",
  "ask_nl": "Geldt de termijn van zeven of veertien dagen?", "ask_for": "Eigenaar",
  "options": [{"label": "Zeven dagen", "instruction": "Hanteer zeven dagen."},
              {"label": "Veertien dagen", "instruction": "Hanteer veertien dagen."}]
}
```

Full root examples: `fixtures/sample_report.json`, `fixtures/quiet_report.json` (their `/tmp`
targets only keep path validation portable; real reports name the checkout/files actually opened).
