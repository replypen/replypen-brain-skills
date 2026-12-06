---
name: brain-helpcenter-suggestions
description: "Turn a window of real customer questions (email runs, in-app chat runs, Help Scout) into a short, evidence-backed edit list for a public help centre, each edit anchored in the existing article and written in the help centre's own voice. Python collects the corpus and every article body from a brain checkout with public rp; you classify in a tsv and write one small markdown file per suggestion; Python validates every quote and anchor and renders report.html for the owner plus a bot-readable block per card. Use for 'help centre gaps', 'which articles are missing', 'KB suggestions for the owner', 'wat vragen klanten dat niet in de kennisbank staat'."
---

# brain-helpcenter-suggestions: what customers asked vs what the help centre says

**Python is the evidence, you are the judgement.** `collect.py` pulls conversations, the article
inventory and every article body; you classify, cluster, drill the few bodies that matter and write
small files; `validate.py` refuses anything not provable from the evidence and assembles
`suggestions.json`; `render.py` writes `report.html`.

North star: **five suggestions with proof beat forty guesses.** Each one is a concrete edit the
owner (a founder, not a developer) makes in minutes: why, in the customers' own words with a link
per conversation, then the exact text, placed unambiguously, in the owner's own voice. Zero
suggestions is a valid result. **One report = one help centre**: a tenant KB at `/kb/tenant/**`
gives a per-tenant report (`--tenant`); a project KB serves every tenant in one report.

Read-only: no `rp ask`, no brain or help-centre edits from here
([docs/side-effects.md](../../docs/side-effects.md)). Scratch stays under the gitignored
`.replypen/`: the report carries customer snippets and tokenized run links.

## Pipeline

```bash
cd ~/code/replypen/replypen-brain-<project>
HC="$PWD/.agents/skills/brain-helpcenter-suggestions"

uv run "$HC/scripts/collect.py" --days 60            # see --help: --tenant, --skip-tenant, --kind, --source
OUT="$PWD/.replypen/helpcenter/<window-end-date>[-<tenant>]"    # last line of the collect summary

cat "$OUT/conversations.tsv" "$OUT/articles.tsv"     # pass 1 reads both whole
# write $OUT/classification.tsv → uv run "$HC/scripts/validate.py" "$OUT"   (pass 1 checkpoint)

grep -A12 "^##### run:53ff0f29" "$OUT/digest.md"     # pass 2: one conversation in full, by id
cat "$OUT/raw/articles/A22.md"                       # the current body of an article you target
rg -n -i -w "cabine|toestel" "$OUT/raw/articles"     # prove absence over the whole KB, offline
# write $OUT/suggestions/S1.md … + headline.txt + learnings.md
uv run "$HC/scripts/validate.py" "$OUT"              # exit 1 + one line per problem, by file; fix that file
uv run "$HC/scripts/render.py" "$OUT/suggestions.json"
```

`digest.md` and `evidence.json` are drill tiers: grep by id, never read whole. `raw/` makes a
re-run offline. A re-collect changes the `evidence.json` sha that `classification.tsv` binds to on
its first line (the validator prints the current one).

## Where the questions come from

`collect.py:pick_source` chooses: runs (`email`, `chat`, `analysis` = support tickets) unless fewer
than 20 are in the window and a Help Scout mailbox exists; then Help Scout. Neither: exit 2, say so
in `learnings` (Intercom conversations and plain IMAP mailboxes have no recipe yet). A
`brain-harvest` dump is not a source: it has no conversation URLs.

Gotchas the code handles but you must read correctly:

- **Reply provenance.** Email: `human` only when a mailbox reply precedes the run, else `draft`.
  Chat and tickets: always `draft`. Help Scout: `human`, or `bot` when the mailbox AI answered.
- **Roles are derived, not trusted** (`corpus.py:build`). `is_inbound` is delivery direction, so a
  cc'd vendor also arrives inbound; a turn is `customer` only from the originating sender, else
  `agent` or `unknown`, and the validator refuses quotes from `unknown`. `first_message` is the
  first turn that looks like a question; the raw opener survives as `first_raw`.
- **Noise pre-tags** (`corpus.py:noise_reason`, `tag_noise`; support tickets of type feedback or
  request) are a *suggested* `not_kb`: override when the text says otherwise, never skip the line.
- **Merges.** Split chats and identical mails from one sender within an hour become one
  conversation (`tags: merged:<id>`).
- **`linked_articles`** are help-centre URLs a human pasted in a reply: the content exists and
  discoverability failed. That is the `wrong_title` signal, not proof of `answered`.
- **Inventory** (`collect.py:inventory`): every `INDEX.md` in scope, bodies in
  `raw/articles/<Aid>.md`, ids in path order. An empty inventory is a hard stop. The brain's own
  `knowledge/` is listed as `home: brain` and never gets a public-KB suggestion. Honour
  `audience:`: an internal article does not answer a customer.
- Some Help Scout Beacon chats arrive with a preview-truncated body ending in `(...)`: treat such
  a quote as suspect.

## Judge in two passes

**Pass 1, from the tsv only** (500 lines is about 25k tokens: that is the budget). One verdict per
conversation, with `topics[]` (first = primary). An opener that says nothing ("Hey.", "al
nieuws?") is read in the digest before it gets a verdict.

- `answered`: an article answers the question as asked.
- `partial`: an article covers the topic but misses the asked point (a condition, an exception).
- `missing`: no article; the human answered by hand.
- `wrong_title`: the content exists but title, keywords and aliases lack the customer's words.
  Propose those words as `add_alias` (`retitle` when the title misleads).
- `recipe`: the customer asked for data or an action they could have done themselves in the
  product, and no article teaches that path. The main gap on admin channels. A one-off data pull
  with no reusable path is `not_kb`; asking how it works too is `missing` or `partial`.
- `not_kb`: do-it-for-me, billing disputes, bugs, feature requests, wrong address, pricing,
  tests, acknowledgements.
- `uncertain`: not decidable from line and digest. Classify, never suggest from it.

**Pass 2, bodies for the clusters that matter.** Cluster by the product concept the answer hinges
on, not the symptom ("Eva double-books my two cabines" and "can I close a ruimte in use" are one
cluster). One suggestion per cluster; its slug goes in `topics[]` of every row and the
suggestion's `topic`.

0. **Twins first.** `articles.tsv` marks same-title articles (`dup`); diff them before targeting one.
1. **Cheapest edit first.** `add_alias` / `retitle` when the answer exists; `rewrite` when partial;
   `new` only when nothing covers it; `merge` only on visible confusion; `delete` only with a
   destination and a reason.
2. **Anchor every rewrite** in the current body: open `raw/articles/<Aid>.md` first (the index
   summary proves nothing) and copy anchor lines out of it, non-breaking spaces and all.
3. **Rank is computed**, never typed ([suggestions_schema.md](suggestions_schema.md#computed-for-you-never-typed)).
   One-conversation topics only warn.
4. **Seed from the human reply** (`seed_reply`) when it was good and reusable; the report shows it
   as "How <name> answered this". When the human explained the mechanism but not the menu path,
   still propose and leave `[[pad: …]]` for the owner.
5. **Quotes** are verbatim customer words, original language, PII-free by choice of substring.
6. **Contradictions count.** Two live articles that disagree are a `rewrite` with
   `flags: [contradiction]`; any conversation in the topic is evidence.
7. **Route** `brain` when the KB is fine and the agent ignored it: hand those to
   [`brain-dream-cycle`](../brain-dream-cycle/SKILL.md).

Stop drilling when more detail would not change the edit; 60 to 90 days should judge in under
30 minutes.

## Voice: write as the owner writes

`## Why` is one paragraph for the owner; never type the conversation count (the card prints it).

Every edit must be indistinguishable from the existing articles. Read the voice sources in this
order; the earlier wins on conflict:

1. **`notes/helpcenter-tone-of-voice.md`** at the brain root (project brain for a project KB,
   tenant brain for a tenant KB). A tenant brain without a repo (`rp dev brain status` →
   `remote_mode: none`) is read from `rp dev brain clone <project> --tenant <slug> --temp`
   ([docs/tenant-brain.md](../../docs/tenant-brain.md)). Keep it out of runs
   (`.replypenignore`): docs voice is not mail voice.
2. **The persona of the reported level**: `rp project settings behavior get -o json` (`persona.*`)
   or `rp project tenant settings get <slug>`. It describes mail: take vocabulary, je/u, forbidden
   words and product names, never length, greeting or sign-off.
3. **Two or three live articles**, read in full, always: je/u, sentence length, headings, steps or
   prose, bold UI labels, how menu paths are written.

Then these rules (the validator hard-fails the em dash; the rest is on you):

- No em dashes, no en dashes as connectors.
- No "it's not X, it's Y", no triads for rhythm, no summary closer, no hedging, no staged run-up.
- No emoji, no decorative arrows, no bold-label-colon lists, no title case. Menu paths follow the
  articles' own convention.
- Concrete over abstract: name the screen, button, field, number. Plain verbs (is, has, opens).
- What you do not know is `[[pad: …]]`; never invent a menu path.
- Markdown in the help-centre round-trip canon
  ([brain-helpcenter-publish](../brain-helpcenter-publish/SKILL.md#body-markdown-the-round-trip-canon));
  the validator warns on anything else.

## Data semantics

- **Creation-window bias.** Selection is on `created_at`; follow-ups on older threads are missing.
- **Pick the channel where the help centre should have been read.** An in-app chat can be a
  data-request channel that rarely needs the KB, while support tickets (`--kind analysis`) are
  where an admin should have found the article. Name the channel in the headline.
- **Trace payloads expire.** Email run headers older than about two weeks (chat: about a month)
  have no message text; collect drops them and prints `text only from <date> on`. That date, not
  `--days`, is the real horizon. Help Scout has no such limit.
- **A draft is not an answer**: use it to understand the question, never as ground truth.
- **Chat sessions** are short and multi-turn: read the later turns, look for `recipe` before
  `not_kb`.
- **Absence of questions proves nothing**: never `delete` from silence.
- **Coverage first.** A partial or unavailable feed goes into `headline.txt`; the `other_runs`
  coverage line (run kinds outside `--kind`) is for the operator, not the owner.

## Privacy

First names or handles only, no e-mail addresses or phone numbers: the collector strips them, keep
it that way when you quote. `evidence.json`, `raw/` and `report.html` stay local; deliver the report
where the owner already works, never by committing it.

## Meta-learning

`learnings.md` is never shown to the owner (format: [suggestions_schema.md](suggestions_schema.md#learningsmd)).
Promote reusable, anonymised lessons into this skill and the code; project quirks stay in the
brain's notes.

## More

[suggestions_schema.md](suggestions_schema.md) the files you write ·
[`brain-helpcenter-publish`](../brain-helpcenter-publish/SKILL.md) applies a card's bot block ·
[`brain-fleet-report`](../brain-fleet-report/SKILL.md) the same collect → judge → render pattern ·
[`rp-debug`](../rp-debug/SKILL.md) one run in full · [`prod-console`](../prod-console/SKILL.md)
`/kb` reads · [docs/knowledge-base.md](../../docs/knowledge-base.md).
