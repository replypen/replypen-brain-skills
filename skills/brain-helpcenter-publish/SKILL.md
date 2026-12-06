---
name: brain-helpcenter-publish
description: "Apply one approved help-centre suggestion to the live provider (Help Scout Docs / Intercom / KnowledgeOwl) from a brain checkout: save the suggestion's `replypen: helpcenter/v1` block to a file, dry-run it, then `rp project knowledge article apply` writes the article as a draft and re-syncs /kb. Use for 'publiceer dit artikel in het helpcenter', 'apply this help-centre suggestion', 'update the Help Scout / Intercom / KnowledgeOwl article', 'create the KB article we agreed on'."
---

# brain-helpcenter-publish: the help-centre write path

The last mile of [`brain-helpcenter-suggestions`](../brain-helpcenter-suggestions/SKILL.md): each
card carries a `replypen: helpcenter/v1` block, and **that block is the input**: no retyping, no
provider UI. ReplyPen writes host-side (markdown → provider HTML), **never publishes silently**,
and re-syncs `/kb` so the next run grounds on what you wrote. Block format and scopes:
`rp project knowledge article apply --help`. Needs `rp` ≥ 1.26.0.

This is a **side effect** ([docs/side-effects.md](../../docs/side-effects.md)): `apply` without
`--dry-run` writes to the customer's live help centre. The owner decides *what* ships; you run only
what they approved.

## One-time write grant

The `/kb` read connector is not enough; the write path needs its own sealed credential, so write
authority is an explicit, revocable grant:

```bash
rp project connection add integration_key=helpscout_docs label=help-center tier=write token=<token>
rp project connection ls        # the row shows `tier: write`
```

| Provider | `integration_key` | Token |
|---|---|---|
| Help Scout Docs | `helpscout_docs` | Docs API key (Help Scout **Manage → API keys**, Docs, not Mailbox) |
| Intercom | `intercom` | Access token with **Articles write** |
| KnowledgeOwl | `knowledgeowl` | **Authoring** API key (KO **Settings → API**), not the read-only export key: with that one every write fails `PROVIDER_ERROR: … Invalid ID for article` (KO's wording for no write permission). Block `id` = KO's 24-hex `article_id`, never the slug |

Sealed like an action credential ([docs/secrets.md](../../docs/secrets.md)): write-tier rows are
host-only, never in the brain or a run workspace. Missing grant ⇒ `NO_WRITE_GRANT`, naming the
`connection add` line.

A real `apply` needs token scope `knowledge:write` (or an admin session); `--dry-run` and `get`
work with read. Outside a brain checkout pass `--profile <name>` / `RC_PROFILE`.

## Recipe

```bash
cd ~/code/replypen/replypen-brain-<project>
mkdir -p .replypen/helpcenter/apply
F=.replypen/helpcenter/apply/reminder-mail.md
pbpaste > "$F"                                            # the card's block verbatim; prose above the first `---` is ignored
rp project knowledge article apply --from "$F" --dry-run  # read the printed provider request
rp project knowledge article apply --from "$F"            # real write (draft on create)
rp project knowledge article get --provider helpscout --id <id> --out "$F"   # read back as a fresh `op: update` block
rp project knowledge article apply --from "$F" --publish  # only when the owner said go live
rp --tenant <slug> project knowledge article apply --from "$F" --dry-run   # tenant-scoped help centre
```

**Always dry-run first and read the request**: it is the only place the rendered HTML and target
url are visible before the write. `get` also builds an update block when there is no card. A body
still holding `[[pad: …]]` / `[[…]]` is refused on a real apply (dry-run only warns): the owner
fills them in first. Article text is customer-facing, not brain content: keep it under the
gitignored `.replypen/`, never commit it.

## What an op does per provider

| | Help Scout Docs | Intercom | KnowledgeOwl |
|---|---|---|---|
| `op: create` | draft (`notpublished`) | draft | draft, body under the version key its published siblings use (a KB keeping Dutch under `en` stays readable) |
| `op: update`, draft | updates the draft | updates the draft | updates the draft |
| `op: update`, **published** (KO: or `review`) | writes the **draft lane**, live untouched (`draft_saved: true`); `--publish` publishes | `PUBLISHED_ARTICLE` until `--publish` | same as Intercom: no draft lane, the edit IS the live change |
| no effective change | `changed: false`: nothing sent, no resync, no audit row | same | same |

Without a draft lane, `--dry-run` previews the `--publish` calls with "article is live"; that diff
is what the owner approves.

**Anchors** (update only, exactly one): `old:` replaces that verbatim block, `after:` / `before:`
splice around that verbatim line. Anchored edits splice the provider's stored HTML at byte level,
so call-outs, image sizing and untouched bytes survive, and `old:` with an empty body removes the
block. Only a whole-body block (no anchor) re-renders through markdown; dry-run warns when that
drops provider formatting. Matching is against the body as `/kb` renders it, after trimming
trailing whitespace and reading non-breaking spaces as spaces. **No fuzzy apply**: not found or
found twice is an error. No anchor + empty body = title/keywords-only edit. `create` with an
anchor is an error.

## Body markdown: the round-trip canon

The host renders the body to provider HTML and the next `/kb` sync renders it back, and anchors must
match *that* text. So write as `/kb` files look: `- ` bullets, `**bold**` / `*italic*`, ATX
headings, one line per paragraph, an image alone on its line. **Not supported** (lossy on the way
back, so never anchorable): GFM tables, `~~strikethrough~~`, raw HTML. **Intercom** stores the
top heading level you use as `#`; re-applying stays a no-op, but write Intercom bodies with `#` as
the top level so your block matches what `get` returns.

## Manual kinds

`op: manual` (or no `op`) is refused. Merge and delete are manual by design: they destroy or
redirect URLs, so the owner does them in the provider UI and the card is the instruction sheet.

## Where a write shows up

Every real write is an action: `rp fleet actions --action helpcenter.article.update` shows one row
per write (provider, article id, title, `changes[]`, run/audit link; the response's `audit_id`).
A changed write queues a `/kb` resync (`resync.queued`); confirm the text landed with
[`prod-console`](../prod-console/SKILL.md) (`rp dev console bash run 'rg -n "…" /kb'`) before
telling the owner grounding is current.

## Errors worth recognising

`INVALID_BLOCK` (one-line reason; an unknown front-matter key is a typo) · `ARTICLE_NOT_FOUND`
(wrong `id`/provider, or deleted) · `PUBLISHED_ARTICLE` (re-run with `--publish`) ·
`NO_WRITE_GRANT` (add the connection) · `PROVIDER_ERROR` (upstream: retry once, then report).

## Close-out

Report the article **url**, its **status** (draft / published, Help Scout draft lane or not), the
**changes**, the `rp fleet actions` row and whether the resync was queued. Distinguish dry-run
from real write, and draft from live.

## More

[`rp-fleet`](../rp-fleet/SKILL.md) write history · [docs/rp-cli.md](../../docs/rp-cli.md#help-centre-articles) ·
[docs/secrets.md](../../docs/secrets.md) · [docs/knowledge-base.md](../../docs/knowledge-base.md).
