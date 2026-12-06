---
name: brain-grounding-intake
description: "Sit in the production run's chair once a customer's code (source mirror or local clone) and database become readable: gather what a run receives (brain, database descriptions, mirrors, schema), replay the last window of real customer questions against it, drill the code and the data within a safe budget, and turn every gap that only the developer can close into one closed question in a self-contained report.html whose answers you write back into the brain. Use for 'we got the source', 'we got the database', 'map the codebase or schema for the brain', 'which questions can we ground', 'questions for their dev'."
---

# brain-grounding-intake: from readable code and data to a brain that can ground answers

**Python is the evidence, you are the judgement.** `context.py` writes what a production run
receives, `scan.py` walks the repo(s) within a budget, `collect.py` probes the schema on the box,
`questions.py` pulls real customer questions, `query.py` is the guarded drill. You write the
proposed brain files, a benchmark and a questionnaire; `validate.py` refuses any path, table or
column that does not exist; `render.py` writes `report.html` for the developer.

Code and data are one intake: the code says what a column means, the data says which code path is
live, and the run reads both. One benchmark, one questionnaire, one report.

North star: **the run's chair, not an audit.** A future run gets the brain, the database
descriptions, the mirror trees and `lib.db`; it must answer "where would I look for X" in one hop
(which app, file, table, column) and know when to stop. Ask the developer only about what that run
would get wrong today. Every inference stays `(?)` until confirmed.

Read-only: metadata, bounded samples, file reads; no `rp ask`, no brain edits before step 4
([docs/side-effects.md](../../docs/side-effects.md)). Scratch lives in the gitignored `.replypen/`.

## When to use

- A source mirror or grounding database appeared (`rp dev console capabilities`), or the developer
  handed over a clone.
- The brain says "check your settings" where the code could name the setting or a row state the fact.
- Runs guess table names, read the wrong app, or explain behaviour that no longer runs.
- A rerun after answers landed: the benchmark measures progress. Worth it even on a mature brain;
  reruns keep finding brain claims the code contradicts.

Not for: code review, bug hunting, one run's query ([`prod-console`](../prod-console/SKILL.md)),
or documenting every column.

## Pipeline

```bash
cd ~/code/replypen/replypen-brain-<project>
GI="$PWD/.agents/skills/brain-grounding-intake"
OUT="$PWD/.replypen/grounding-intake/$(date +%F)"

uv run "$GI/scripts/context.py"                                  # context.md
uv run "$GI/scripts/collect.py" --db <key>                       # schema probe; key from `rp dev console database list`
uv run "$GI/scripts/scan.py" --repo app=~/code/customer/app      # local clone
# repo only readable as a production mirror: fetch a path listing through the console
rp dev console bash run 'mkdir -p /tmp/replypen-out; find /mirrors/app -type f -not -path "*/.git/*" > /tmp/replypen-out/listing.txt'
rp dev console file get /tmp/replypen-out/listing.txt --out /tmp/listing-app.txt
uv run "$GI/scripts/scan.py" --listing app=/tmp/listing-app.txt
uv run "$GI/scripts/questions.py" --days 60                      # or --from questions.txt

cat "$OUT/context.md" "$OUT/scan.md" "$OUT/schema.md" "$OUT/questions.tsv"   # the read-whole tier
uv run "$GI/scripts/query.py" --db <key> "select status, count(*) from t where id > 900000 group by status limit 20"

# write $OUT/proposal/**/*.md, benchmark.tsv, devquestions.tsv, headline.txt (intake_schema.md)
uv run "$GI/scripts/validate.py" "$OUT"                          # exit 1 + one line per problem, per file
uv run "$GI/scripts/render.py" "$OUT/intake.json"                # → report.html; hand over the file path
```

Either half may be absent (code without a database, or the reverse); say which in
`headline.txt`. A local clone beats a listing: line counts, manifests, the table mapping and file
ages need contents (a mirror carries no `.git`). A freshly sealed DSN can need one retry: console
sessions cache their env for about two minutes. Each script's `--help` lists its other flags.

## Step 0: sit in the chair

Read `context.md`, then the brain's `AGENTS.md` and the skills it routes to, as a run would. Note
what the run is told before opening anything: the database description line, the mirror names, the
routing rows. Half the gaps live in that first hop (a description naming eight tables of 172, a
routing row sending every mail question to the legacy app), and they are yours to fix in step 4,
not the developer's. The brain is a run's first hop far more often than the code.

## Step 1: orientation (bounded)

Budget: `scan.md` and `schema.md` whole, then **at most 40 code drills** (`head -80`,
`sed -n a,b p`, `rg -n -l`; never `cat` a file over 200 lines or read a whole directory) and **at
most 20 data drills** through `query.py`, each within [db-drills.md](db-drills.md). Sample two or
three files per area and stop when the pattern is clear. Whole-repo reads and table scans are the
failure modes this skill exists to prevent.

Settle one line each, `(?)` on every guess:

1. **Apps and boundaries**: which apps, how a request reaches each, which areas are in no mirror.
2. **Entry and routing**: front controllers, route files, URL → controller.
3. **Tenant and core entities**: the tenant key, tables lacking it, the ten tables a support answer
   touches with the model that owns each.
4. **Settings and flags**: where per-tenant settings live, which column is the switch customers ask about.
5. **Senders, jobs, queues, logs**: the row or log that proves a thing was sent, and its read cost.
6. **Integrations**: client class, config key name (never the value), vendor table.
7. **Conventions and oddities**: lying table names, undocumented status integers, soft deletes,
   timestamp styles, money units, dead directories still deployed.
8. **Ownership**: which tables the current app writes and which only the legacy one touches.

Write it as the brain files themselves under `proposal/` (layout and rules:
[intake_schema.md](intake_schema.md#proposal-the-brain-files-after-this-intake)),
paths in production shape `/mirrors/<name>/…:method`. Progressive disclosure: the index is read
first, an area file next, the code and data last.

## Step 2: the benchmark, from the chair

`questions.tsv` is about the last 100 real inbound questions, collected by
[`brain-helpcenter-suggestions`](../brain-helpcenter-suggestions/SKILL.md)'s collector. No corpus
yet: write 20 to 40 representative questions by hand and pass `--from`.

Cluster by the product concept the answer hinges on (booking visibility, reminder delivery). Then,
per question, be the run: with the brain, the context and your maps, where does it ground the
answer in one hop, and what does it not know? Statuses and row rules:
[intake_schema.md](intake_schema.md#benchmarktsv). Above about 60 questions, judge in parallel:
one shared brief (the chair, the evidence paths, the budget, the exact rows to return) and a slice
of clusters per sub-agent; you merge, cut and rank, sub-agents never write the questionnaire.

## Step 3: the questionnaire, only what moves the needle

Split what you found. **The code settles it** (a value the code names, a column it writes, a brain
claim it contradicts): straight into the proposal without `(?)`, no question spent. **Only the
developer settles it** (which of two live paths is intended, a codebase in no mirror, an unwritten
business rule): a question.

Every `ambiguous` and `missing` cluster yields one question; `(?)` guesses from step 1 become
questions with a `proposal` the developer confirms with one click. Then cut by `impact`: what a
run gets wrong today without the answer, in the customer's terms. No one-sentence impact, no
question; a question unblocking five tickets goes first; two about one mechanism merge.

- Concrete and closed: "Which column closes the online agenda: `settings.months_up_front` or the
  absence of `schedules_weeks` rows?" beats "How does the agenda work?".
- Say what you already checked in the question (the counts, the file lacking the call): a guess is
  corrected in ten seconds, a blank question earns an essay.
- 15 to 25 questions; the developer gives this fifteen minutes.

`report.html` is self-contained (file://): question cards, confirm/deny toggles, cluster chips, a
"Copy all as Markdown" button; answers persist in the browser until copied.

## Step 4: write the answers into the brain

Paste the copied markdown into this thread. Then, for the project brain:

1. Rewrite denied or corrected proposals; drop `(?)` on confirmed ones, keep it on the unanswered.
   Re-run `validate.py`.
2. Move `proposal/codebase/` and `proposal/databases/` into the brain's `skills/`. Add symptom →
   area rows to `AGENTS.md` routing, new words to `terminology.md`, `human` clusters to the
   escalation rules. Keep `description:` frontmatter on every file.
3. Fix the first hop: rewrite the database description with what a run needs before it reads
   anything (tenant table, the five tables a ticket touches, freshness, the expensive tables):
   `rp project database set <PROJECT>_<DBKEY>_DSN description="…"`
   ([docs/secrets.md](../../docs/secrets.md#register-a-new-grounding-database)).
4. Check against the brain alone: for three `grounded` questions and every answered one, can a run
   name the file or table and column without opening the code or `schema.md`? If not, a hop is missing.
5. [`brain-git-sync`](../brain-git-sync/SKILL.md), then [`brain-publish`](../brain-publish/SKILL.md);
   confirm with one [`brain-ask`](../brain-ask/SKILL.md) run on a formerly `ambiguous` question.

## What stays out of the brain

- Secrets, DSNs, keys, `.env` contents: name the key, never the value.
- Customer data: no row values beyond enum-like samples and counts, no names, no addresses
  ([db-drills.md](db-drills.md#what-never-leaves-the-drill)).
- File dumps, snippets, DDL, column-by-column dictionaries: a path and method, a table and column,
  is the whole reference.
- Framework tutorials: a run knows Laravel; it does not know that this Laravel serves `/v2/` only.
- Unconfirmed guesses without `(?)`, claims without a path or table behind them, code-quality
  judgements, anything the developer asked to keep out.

## Acceptance

A future run, given only the brain and the context, names the file or table and column for the
benchmark's `grounded` questions and knows which need the developer or a human. Record the tally
with a date in the brain's notes so the next intake measures progress.

## More

[intake_schema.md](intake_schema.md) files and validator rules · [db-drills.md](db-drills.md)
safe production-database drills · [docs/mirrors.md](../../docs/mirrors.md) ·
[docs/secrets.md](../../docs/secrets.md) · [docs/brain-model.md](../../docs/brain-model.md) ·
[`prod-console`](../prod-console/SKILL.md) · [`brain-website-scout`](../brain-website-scout/SKILL.md)
the same scout-then-synthesise shape for a website.
