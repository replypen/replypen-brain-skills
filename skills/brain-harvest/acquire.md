# Acquiring a harvest corpus (step 1 detail)

Provider branches for `brain-harvest` step 1. Command syntax: [`docs/rp-cli.md`](../../docs/rp-cli.md)
and `rp <cmd> --help`; side effects: [`docs/side-effects.md`](../../docs/side-effects.md). This file
carries only what the operator must *decide* per provider. `$SKILL`, `$SCRATCH`, `$PH`: as set in
[`SKILL.md`](SKILL.md#scratch-root).

Reuse a fresh export if one exists (`rp project corpus ls -o json`): `download` starts the ~48h
server-side eviction window, and re-fetching after it is a production operation.

## Hosted providers (Gmail / Microsoft / Intercom)

```bash
rp project mailbox harvest <mailbox-id> --max-threads 1000 --wait
rp project corpus download <export-id> --out "$SCRATCH/corpus/corpus.md"
```

Prefer `--out` (raw bytes): `prepare_harvest.py` parses corpus v1/v2/v3 itself, so `--split` is a
convenience, not a dependency. An existing `--split` directory from an older export can be passed to
`prepare` instead.

## Gmail: canned responses as a second export

```bash
rp project mailbox templates <mailbox-id>          # then corpus get until terminal
rp project corpus download <templates-export-id> --out "$SCRATCH/templates/export.json"
```

Authored voice and stock-phrasing reference (`templates/v1` JSON). It is **not interaction evidence**:
it never satisfies thread coverage, occurrence, era, skip, or durable-rule gates. Non-Gmail harvests
skip it.

## Intercom

Read-only export; it neither enables inbox processing nor writes to Intercom. The server drops bots,
automation, system events and unverified admins and counts them in the diagnostics: read
`diagnostics.md` (step 2) before trusting the mix. Never mix Help Center/KB content into a
conversation harvest.

## IMAP

Hosted IMAP harvest is a **shallow smoke path only** (server-capped refs). For a real run, export
locally from the sent folder (needs `rp project mailbox imap-env`; missing → `brain-dev-upgrade`):

```bash
rp project mailbox imap-env <mailbox-id> --out "$SCRATCH/imap.env"
git check-ignore "$SCRATCH/imap.env"
uv run "$SKILL/scripts/local_imap_harvest.py" --env "$SCRATCH/imap.env" --out "$SCRATCH/imap-export/"
$PH prepare --corpus "$SCRATCH/imap-export/corpus/" --scratch "$SCRATCH" --export-id "$EXPORT_ID" --holdout 0
```

The env file is secret: never print or commit it; step 12 cleanup removes it. Pass the `corpus/`
subdir, not the export root (the top-level `INDEX.md` is not a corpus). **Sent-folder only**: every
message is mailbox-authored, so there are no external-question holdouts (`--holdout 0`), and the corpus
proves only what the mailbox *sent*.
